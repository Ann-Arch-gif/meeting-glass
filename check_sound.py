"""Finds out why no text shows. Tests every microphone and speaker, then Gemini.

Writes the result to data/check.log. Run it with check-sound.bat.
"""

import os
import platform
import sys
import time
import traceback
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from meeting_glass.audio import RATE, Segmenter, FRAME, to_wav
from meeting_glass.config import DATA_DIR, MODEL

OUT = []


def say(text: str = "") -> None:
    OUT.append(text)
    print(text, flush=True)


def attempt(label: str, job):
    try:
        return job()
    except Exception as e:
        say(f"  {label}: FAILED - {type(e).__name__}: {e}")
        OUT.append(traceback.format_exc())
        return None


def record(dev, seconds: float, rate: int, channels: int | None) -> np.ndarray:
    with dev.recorder(samplerate=rate, channels=channels, blocksize=rate // 2) as rec:
        parts = [rec.record(numframes=rate // 20) for _ in range(int(seconds * 20))]
    return np.concatenate(parts).mean(axis=1).astype(np.float32)


def describe(label: str, x: np.ndarray | None) -> None:
    if x is None:
        return
    peak, rms = float(np.abs(x).max()), float(np.sqrt(np.mean(x * x)))
    verdict = "NO SOUND" if peak < 0.001 else "very quiet" if peak < 0.02 else "ok"
    say(f"  {label}: {verdict} (peak {peak:.4f}, average {rms:.4f})")


def clips(x: np.ndarray) -> int:
    seg, n = Segmenter(), 0
    for i in range(0, len(x) - FRAME + 1, FRAME):
        n += seg.feed(x[i : i + FRAME]) is not None
    return n + (seg.flush() is not None)


def try_wasapi_patch() -> None:
    import pyaudiowpatch as pa

    p = pa.PyAudio()
    try:
        for label, info in (("mic", p.get_default_wasapi_device(d_in=True)),
                            ("speaker", p.get_default_wasapi_loopback())):
            def job(info=info):
                rate, ch = int(info["defaultSampleRate"]), info["maxInputChannels"]
                got = []
                stream = p.open(format=pa.paFloat32, channels=ch, rate=rate, input=True,
                                input_device_index=info["index"], frames_per_buffer=rate // 20,
                                stream_callback=lambda d, *_: (got.append(d), (None, pa.paContinue))[1])
                time.sleep(4)
                stream.close()
                if not got:
                    return np.zeros(1, np.float32)
                return np.frombuffer(b"".join(got), np.float32).reshape(-1, ch).mean(axis=1)

            describe(f"{label}, {info['name']}", attempt(label, job))
    finally:
        p.terminate()


def main() -> None:
    say(f"Python {platform.python_version()}, {platform.platform()}, numpy {np.__version__}, model {MODEL}")
    print("\nPlay a YouTube video with speech, and keep talking until the test ends (about 1 minute).\n")
    time.sleep(3)
    import soundcard as sc

    mic = attempt("default microphone", sc.default_microphone)
    spk = attempt("default speaker", sc.default_speaker)
    say(f"Default microphone: {mic and mic.name}")
    say(f"Default speaker: {spk and spk.name}")

    say("\n1. The way the app records")
    heard = {}
    if mic:
        heard["mic"] = attempt("mic", lambda: record(mic, 8, RATE, 2))
        describe("mic", heard["mic"])
    if spk:
        loop = sc.get_microphone(spk.id, include_loopback=True)
        heard["speaker"] = attempt("speaker", lambda: record(loop, 8, RATE, 2))
        describe("speaker", heard["speaker"])

    say("\n2. Every microphone and speaker")
    for dev in attempt("list", lambda: sc.all_microphones(include_loopback=True)) or []:
        kind = "speaker" if dev.isloopback else "mic"
        label = f"{kind}, {attempt('name', lambda: dev.name)}"
        describe(label, attempt(label, lambda: record(dev, 3, 48_000, 2)))

    say("\n3. A second way to record")
    attempt("pyaudiowpatch", try_wasapi_patch)

    say("\n4. Gemini")
    from meeting_glass.brain import Brain

    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        say("  No API key found")
    for label, x in heard.items():
        if key and x is not None and np.abs(x).max() >= 0.001:
            say(f"  {label}: {clips(x)} speech clips found")
            began = time.monotonic()
            got = attempt(f"{label} to text", lambda: Brain(key).hear(to_wav(x), ""))
            if got:
                say(f"  {label} to text ({time.monotonic() - began:.1f} s): {got[0] or '(empty)'}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        say(traceback.format_exc())
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "check.log").write_text("\n".join(OUT), encoding="utf-8")
    print("\nFinished. Go back to Claude and write: check done")
