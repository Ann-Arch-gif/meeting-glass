"""Record the mic and the speakers, and cut the sound into short speech clips.

"Loopback" means recording what your speakers play, so the app hears the other
people in Zoom / Meet / Teams without any plug-in in those apps.
"""

import ctypes
import io
import logging
import threading
import time
import wave
from collections import deque

import numpy as np

from meeting_glass.config import IS_WIN, ME, THEM

log = logging.getLogger("meeting_glass")

RATE = 16_000
FRAME = RATE // 20  # 50 ms
FRAME_S = FRAME / RATE


class Segmenter:
    """Loudness-based speech detector. Feed 50 ms frames, get back finished clips."""

    MIN_LEVEL = 0.004   # never treat anything quieter than this as speech
    MAX_LEVEL = 0.05
    PREROLL = 6         # frames kept from before the speech starts (0.3 s)
    END_PAUSE = 14      # a 0.7 s pause ends the clip
    SHORT_PAUSE = 5     # after SOFT_MAX, a 0.25 s pause is enough
    MIN_SPEECH = 6      # ignore clicks shorter than 0.3 s
    SOFT_MAX = 200      # 10 s
    HARD_MAX = 360      # 18 s

    def __init__(self):
        self.levels = deque(maxlen=200)  # last 10 s, used to learn the background noise
        self.pre = deque(maxlen=self.PREROLL)
        self.clip: list[np.ndarray] = []
        self.voiced = self.silent = 0

    def threshold(self) -> float:
        floor = float(np.percentile(self.levels, 10)) if len(self.levels) >= 20 else 0.0
        return min(max(floor * 3, self.MIN_LEVEL), self.MAX_LEVEL)

    def feed(self, frame: np.ndarray) -> np.ndarray | None:
        level = float(np.sqrt(np.mean(frame * frame)))
        speech = level > self.threshold()
        self.levels.append(level)

        if not self.clip:
            if not speech:
                self.pre.append(frame)
                return None
            self.clip = list(self.pre)
            self.pre.clear()

        self.clip.append(frame)
        if speech:
            self.voiced += 1
            self.silent = 0
        else:
            self.silent += 1
        n = len(self.clip)
        if self.silent >= self.END_PAUSE or n >= self.HARD_MAX or (
            n >= self.SOFT_MAX and self.silent >= self.SHORT_PAUSE
        ):
            return self.flush()
        return None

    def flush(self) -> np.ndarray | None:
        clip, voiced = self.clip, self.voiced
        self.clip, self.voiced, self.silent = [], 0, 0
        return np.concatenate(clip) if voiced >= self.MIN_SPEECH else None


class Tape:
    """Keeps everything, for a question you start and stop yourself. Used like a Segmenter."""

    MAX_FRAMES = 1800  # 90 s

    def __init__(self):
        self.frames: list[np.ndarray] = []

    def threshold(self) -> float:
        return 0.0

    def feed(self, frame: np.ndarray) -> None:
        if len(self.frames) < self.MAX_FRAMES:
            self.frames.append(frame)

    def flush(self) -> np.ndarray | None:
        frames, self.frames = self.frames, []
        return np.concatenate(frames) if frames else None


def speech_seconds(samples: np.ndarray) -> float:
    """Roughly how long someone talks in this recording, also when it is quiet."""
    frames = samples[: len(samples) // FRAME * FRAME].reshape(-1, FRAME)
    if not len(frames):
        return 0.0
    levels = np.sqrt((frames * frames).mean(axis=1))
    noise, top = float(np.percentile(levels, 10)), float(levels.max())
    limit = max(min(noise * 3, top * 0.5), top * 0.15, 0.0005)  # also right with no pauses at all
    return float((levels > limit).sum() * FRAME_S)


def louder(samples: np.ndarray) -> np.ndarray:
    """Bring a quiet recording up to a normal level."""
    peak = float(np.abs(samples).max(initial=0))
    return samples * min(0.9 / peak, 40.0) if peak > 0 else samples


def to_wav(samples: np.ndarray) -> bytes:
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


_thread = threading.local()


def load_soundcard():
    """Import soundcard and make Windows COM ready on this thread. The order matters.

    soundcard sets up COM itself on the thread that first imports it, and it fails if COM is
    already set up there. Every other thread must do it after the import. It must also not be
    imported on the Qt (window) thread, which needs a different COM mode.
    """
    import soundcard

    if IS_WIN and not getattr(_thread, "ready", False):
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        _thread.ready = True
    return soundcard


def open_device(speaker: str):
    """The current default device. Returns (id, device)."""
    sc = load_soundcard()
    if speaker == ME:
        dev = sc.default_microphone()
    else:
        dev = sc.get_microphone(sc.default_speaker().id, include_loopback=True)
    return dev.id, dev


class Capture(threading.Thread):
    """Records one source until stop(). Follows you if you change headphones mid-meeting."""

    CHECK_DEVICE = 5.0  # seconds
    QUIET_AFTER = 12.0  # say so if there has been no sound at all for this long
    SILENCE = 0.001

    def __init__(self, speaker: str, on_clip, on_level, on_error, seg=None):
        super().__init__(daemon=True, name=f"capture-{speaker}")
        self.speaker = speaker
        self.on_clip, self.on_level, self.on_error = on_clip, on_level, on_error
        self.stopping = threading.Event()
        self.seg = seg or Segmenter()
        self.what = "microphone" if speaker == ME else "speaker sound"

    def stop(self) -> None:
        self.stopping.set()

    def run(self) -> None:
        reported = False
        while not self.stopping.is_set():
            try:
                self._record()
                reported = False
            except Exception as e:  # device unplugged, blocked, busy...
                if not reported:
                    log.exception("%s: cannot record", self.speaker)
                    self.on_error(f"Cannot record the {self.what}: {str(e) or type(e).__name__}. Trying again...")
                    reported = True
                self._emit(self.seg.flush())
                self.stopping.wait(3)
        self._emit(self.seg.flush())
        self.on_level(self.speaker, 0.0)

    def _record(self) -> None:
        dev_id, dev = open_device(self.speaker)
        name = dev.name
        log.info("%s: opening %s", self.speaker, name)
        checked = shown = began = logged = time.monotonic()
        peak = loudest = recent = 0.0
        warned = False
        # Two channels, then averaged: soundcard can record garbage in mono on Windows.
        with dev.recorder(samplerate=RATE, channels=2, blocksize=RATE // 2) as rec:
            while not self.stopping.is_set():
                frame = rec.record(numframes=FRAME).mean(axis=1)
                self._emit(self.seg.feed(frame))
                now_peak = float(np.abs(frame).max())
                peak, loudest, recent = max(peak, now_peak), max(loudest, now_peak), max(recent, now_peak)
                now = time.monotonic()
                if now - shown > 0.15:
                    self.on_level(self.speaker, peak)
                    shown, peak = now, 0.0
                if now - logged > 10:
                    log.info("%s: loudest %.4f, speech limit %.4f", self.speaker, recent, self.seg.threshold())
                    logged, recent = now, 0.0
                if not warned and loudest < self.SILENCE and now - began > self.QUIET_AFTER:
                    warned = True
                    self.on_error(f"No sound yet from your {self.what} ({name}).")
                if now - checked > self.CHECK_DEVICE:
                    checked = now
                    if open_device(self.speaker)[0] != dev_id:
                        return  # default device changed: open the new one

    def _emit(self, clip) -> None:
        if clip is not None:
            log.info("%s: clip of %.1f s", self.speaker, len(clip) / RATE)
            self.on_clip(self.speaker, time.time() - len(clip) / RATE, clip)


def sources(mode: str) -> list[str]:
    return {"speaker": [THEM], "mic": [ME]}.get(mode, [THEM, ME])
