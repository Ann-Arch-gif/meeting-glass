"""Connects everything: capture threads -> transcribe thread -> answer thread -> window."""

import logging
import queue
import threading
import time
from difflib import SequenceMatcher

import numpy as np
from PySide6.QtCore import QObject, Signal

from meeting_glass import store
from meeting_glass.audio import RATE, Capture, Tape, louder, sources, speech_seconds, to_wav
from meeting_glass.config import ANSWER_MINE, AUDIO, ENGINE, ME, THEM

log = logging.getLogger("meeting_glass")

ECHO_WINDOW = 25  # s
NEW_SESSION_AFTER = 30 * 60  # s without speech: the next Start begins a new meeting
TRANSCRIPT_CHARS = 12_000


def friendly(e: Exception) -> str:
    s = str(e)
    if "429" in s or "RESOURCE_EXHAUSTED" in s:
        return "Gemini limit reached (too many requests). Wait a little, or check your plan in AI Studio."
    if "API key" in s or "API_KEY" in s:
        return "Gemini refused the API key. Check GEMINI_API_KEY in your .env file."
    return s[:300] or type(e).__name__


def same_words(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return SequenceMatcher(None, a, b, autojunk=False).ratio() > 0.8


class Engine(QObject):
    changed = Signal()             # transcript or questions changed in the database
    chunk = Signal(int, str)       # question id, answer so far
    level = Signal(str, float)     # speaker, loudness
    failed = Signal(str)
    pending = Signal(int)          # clips waiting to become text

    def __init__(self, brain):
        super().__init__()
        self.brain = brain
        self.mode = ENGINE
        # One meeting per app start. It stays open until you quit, so Claude keeps waiting.
        self.mid: int = store.start_meeting()
        self.live = False       # listening to the whole meeting
        self.asking = False     # recording one question
        self.takes: dict[str, list] = {}
        self.question_captures: list[Capture] = []
        self.captures: list[Capture] = []
        self.clips: queue.Queue = queue.Queue()
        self.asks: queue.Queue = queue.Queue()
        threading.Thread(target=self._hear_loop, daemon=True).start()
        threading.Thread(target=self._answer_loop, daemon=True).start()

    # ----- called by the window
    def start(self) -> None:
        if self.live:
            return
        said = store.lines(self.mid)
        if said and time.time() - said[-1]["ts"] > NEW_SESSION_AFTER:
            store.end_meeting(self.mid)
            self.mid = store.start_meeting()
        mid = self.mid
        self.live = True
        self.captures = [
            Capture(s, lambda who, ts, clip, m=mid: self._on_clip(m, who, ts, clip),
                    self.level.emit, self.failed.emit)
            for s in sources(AUDIO)
        ]
        for c in self.captures:
            c.start()
        self.changed.emit()

    def stop(self) -> None:
        if not self.live:
            return
        self.live = False
        for c in self.captures:
            c.stop()
        for c in self.captures:
            c.join(timeout=1.5)  # lets the last sentence into the queue
        self.captures = []
        self.save_notes(self.mid)
        self.changed.emit()

    def start_question(self) -> None:
        """Record one question, from your mic and from the meeting, until stop_question()."""
        if self.asking:
            return
        self.asking = True
        self.takes = {}
        self.question_captures = [
            Capture(s, lambda who, ts, clip: self.takes.setdefault(who, []).append(clip),
                    self.level.emit, self.failed.emit, seg=Tape())
            for s in sources(AUDIO)
        ]
        for c in self.question_captures:
            c.start()

    def stop_question(self) -> None:
        if not self.asking:
            return
        self.asking = False
        for c in self.question_captures:
            c.stop()
        for c in self.question_captures:
            c.join(timeout=2)
        self.question_captures = []
        takes = {who: np.concatenate(parts) for who, parts in self.takes.items()}
        talk = {who: speech_seconds(x) for who, x in takes.items()}
        log.info("question: %s", {w: (round(talk[w], 1), round(float(np.abs(x).max()), 4)) for w, x in takes.items()})
        # Your teacher is on the speakers, you are on the mic: use the one that talks most.
        best = max(talk, key=lambda who: talk[who] * (1.2 if who == THEM else 1), default=None)
        if best is None or talk[best] < 0.3:
            self.failed.emit("I heard no voice in that question. Check your microphone, or run check-sound.bat.")
            return
        self.clips.put((self.mid, best, time.time() - len(takes[best]) / RATE, louder(takes[best]), True))
        self.pending.emit(self.clips.qsize())

    def shutdown(self, wait: float = 10) -> None:
        """Stop, then give the last sentences a moment to become text."""
        self.stop()
        self.stop_question()
        end = time.monotonic() + wait
        while self.clips.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.1)
        store.end_meeting(self.mid)
        store.drop_if_empty(self.mid)

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        if mode == "gemini":  # pick up anything still waiting
            for q in store.questions(self.mid, "open"):
                self.asks.put(q["id"])

    def ask(self, text: str) -> None:
        """A question you typed. It waits for Claude, also when answers are off."""
        self._new_question(self.mid, time.time(), ME, text, typed=True)
        self.save_notes(self.mid)

    def save_notes(self, mid: int) -> None:
        if not self.live or mid != self.mid:
            try:
                store.export(mid)
            except OSError as e:
                self.failed.emit(f"Could not save the notes file: {e}")

    # ----- worker side
    def _on_clip(self, mid, speaker, ts, clip) -> None:
        self.clips.put((mid, speaker, ts, clip, False))
        self.pending.emit(self.clips.qsize())

    def _hear_loop(self) -> None:
        while True:
            mid, speaker, ts, clip, asked = self.clips.get()
            try:
                recent = store.transcript_text(mid)[-1500:]
                began = time.monotonic()
                text, questions = self.brain.hear(to_wav(clip), recent)
                log.info("%s: Gemini wrote %d letters, %d questions, %.1f s",
                         speaker, len(text), len(questions), time.monotonic() - began)
                if asked and not text:
                    self.failed.emit("Gemini heard no words in that question. Please say it again, closer to the mic.")
                elif asked:
                    store.add_line(mid, ts, speaker, text)
                    self._new_question(mid, ts, speaker, " ".join(questions) or text, typed=True)
                    self.save_notes(mid)
                elif text:
                    self._add_text(mid, speaker, ts, text, questions)
            except Exception as e:
                log.exception("transcribe failed")
                store.add_line(mid, ts, speaker, "[could not turn this part into text]")
                self.failed.emit(friendly(e))
                self.changed.emit()
            finally:
                self.clips.task_done()
            self.pending.emit(self.clips.qsize())

    def _add_text(self, mid, speaker, ts, text, questions) -> None:
        # Without headphones, the mic also hears the speakers. Keep one copy, marked "Them".
        for old in store.lines(mid, since=ts - ECHO_WINDOW):
            if old["speaker"] != speaker and abs(old["ts"] - ts) < ECHO_WINDOW and same_words(old["text"], text):
                if speaker == THEM:
                    store.set_speaker(old["id"], THEM)
                    self._new_questions(mid, THEM, ts, questions)
                    self.changed.emit()
                return
        store.add_line(mid, ts, speaker, text)
        self._new_questions(mid, speaker, ts, questions)
        self.save_notes(mid)
        self.changed.emit()

    def _new_questions(self, mid, speaker, ts, questions) -> None:
        if speaker == ME and not ANSWER_MINE:
            return
        for q in questions:
            self._new_question(mid, ts, speaker, q)

    def _new_question(self, mid, ts, speaker, text, typed=False) -> None:
        if not typed and any(same_words(q["text"], text) for q in store.questions(mid)[-6:]):
            return
        qid = store.add_question(mid, ts, speaker, text)
        if self.mode == "gemini":
            self.asks.put(qid)
        elif self.mode == "off" and not typed:
            store.set_status(qid, "skipped")
        self.changed.emit()

    def _answer_loop(self) -> None:
        while True:
            qid = self.asks.get()
            if not store.claim(qid):
                continue
            q = store.question(qid)
            self.changed.emit()
            try:
                text = ""
                for part in self.brain.answer(q["text"], store.transcript_text(q["meeting_id"])[-TRANSCRIPT_CHARS:]):
                    text += part
                    self.chunk.emit(qid, text)
                if not text.strip():
                    raise RuntimeError("Gemini sent back an empty answer.")
                store.save_answer(qid, text.strip(), "Gemini", replace=False)
            except Exception as e:
                log.exception("answer failed")
                store.set_status(qid, "open")  # Claude, or a mode switch, can still answer it
                self.failed.emit(friendly(e))
            self.save_notes(q["meeting_id"])
            self.changed.emit()
