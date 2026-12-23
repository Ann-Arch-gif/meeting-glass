"""The overlay window: live text on top, questions and answers below."""

import html
import time

import markdown
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QShortcut
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QSizeGrip, QSplitter,
    QTextBrowser, QVBoxLayout, QWidget,
)

from meeting_glass import store
from meeting_glass.config import ENGINES, ME, OPACITY, THEM
from meeting_glass.engine import Engine
from meeting_glass.styles import CSS, STYLE
from meeting_glass.widgets import InputBox, Meter, TitleBar
from meeting_glass.win32 import style_window

MD_EXT = ["fenced_code", "tables", "sane_lists", "nl2br"]
MAX_LINES = 200  # older lines stay in the database and the notes file
MODE_NAME = {"gemini": "Gemini", "claude": "Claude", "off": "Off"}
HINT = (
    '<p class="hint">1. In Claude, write <b>answer live</b>.</p>'
    '<p class="hint">2. Press <b>Start question</b> and speak, or let the other person speak.</p>'
    '<p class="hint">3. Press <b>Stop and answer</b>. The answer shows below.</p>'
    '<p class="hint">Please tell the other people first that you are using this.</p>'
    '<p class="hint">Ctrl+Alt+S start/stop question · Ctrl+Alt+M show/hide</p>'
)


_md = markdown.Markdown(extensions=MD_EXT)
_md.preprocessors.deregister("html_block")  # show HTML tags in answers as plain text
_md.inlinePatterns.deregister("html")


def md(text: str) -> str:
    return _md.reset().convert(text)


class MeetingGlass(QWidget):
    def __init__(self, engine: Engine):
        super().__init__()
        self.engine = engine
        self.started = self.asked = 0.0
        self.waiting = 0
        self.partial: dict[int, str] = {}  # question id -> answer while it streams
        self.shown = {}                    # pane -> last HTML, to skip useless redraws

        self.setWindowTitle("Meeting Glass")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(400, 320)
        self.resize(460, 600)
        self._build_ui()

        engine.changed.connect(self.refresh)
        engine.chunk.connect(self.on_chunk)
        engine.level.connect(lambda who, v: self.meters[who].set(v))
        engine.failed.connect(self.show_error)
        engine.pending.connect(self.on_pending)

        QShortcut(QKeySequence("Esc"), self, self.hide)
        QShortcut(QKeySequence("Ctrl+Q"), self, QApplication.quit)

        # Once a second: update the clock and pick up answers written by Claude Desktop.
        self.timer = QTimer(self, interval=1000, timeout=self.tick)
        self.timer.start()
        self.error_timer = QTimer(self, singleShot=True, interval=40_000)
        self.error_timer.timeout.connect(self.error.hide)

        self.refresh()
        self.tick()
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 24, geo.center().y() - self.height() // 2)

    def _build_ui(self) -> None:
        def button(text, tip, slot, name=""):
            b = QPushButton(text, toolTip=tip, clicked=slot)
            b.setObjectName(name)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            return b

        bar = TitleBar()
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(0, 0, 0, 0)
        hb.setSpacing(6)
        self.rec = button("Listen to all", "Write down the whole meeting (Ctrl+Alt+R)", self.toggle_record, "rec")
        self.status = QLabel("")
        self.status.setObjectName("status")
        self.mode = button("", "Who answers the questions. Click to change.", self.next_mode)
        hb.addWidget(self.rec)
        hb.addWidget(self.status, 1)
        hb.addWidget(self.mode)
        hb.addWidget(button("–", "Hide (Ctrl+Alt+M shows it again)", self.hide, "flat"))
        hb.addWidget(button("✕", "Quit (Ctrl+Q)", QApplication.quit, "flat"))

        row = QHBoxLayout()
        row.setSpacing(6)
        self.meters = {THEM: Meter("#8FD9C0"), ME: Meter("#A9C4FF")}
        for who, m in self.meters.items():
            cap = QLabel(who)
            cap.setObjectName("cap")
            row.addWidget(cap)
            row.addWidget(m)
            row.addSpacing(8)
        row.addStretch(1)
        self.wait_label = QLabel("")
        self.wait_label.setObjectName("cap")
        row.addWidget(self.wait_label)

        self.lines, self.answers = QTextBrowser(), QTextBrowser()
        for v in (self.lines, self.answers):
            v.setOpenExternalLinks(True)
            v.document().setDefaultStyleSheet(CSS)
        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(3)
        split.addWidget(self.lines)
        split.addWidget(self.answers)
        split.setSizes([220, 300])

        self.error = QLabel("", wordWrap=True)
        self.error.setObjectName("error")
        self.error.hide()

        self.ask_button = button("Start question", "Record one question (Ctrl+Alt+S)", self.toggle_question, "ask")

        self.input = InputBox()
        self.input.setPlaceholderText("Ask something about this meeting (Enter to send)")
        self.input.setFixedHeight(52)
        self.input.submitted.connect(self.ask)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(6)
        lay.addWidget(bar)
        lay.addLayout(row)
        lay.addWidget(split, 1)
        lay.addWidget(self.error)
        lay.addWidget(self.ask_button)
        lay.addWidget(self.input)
        self.grip = QSizeGrip(self)
        self.show_mode()

    # ----- window behaviour
    def resizeEvent(self, e):
        super().resizeEvent(e)
        g = self.grip.sizeHint()
        self.grip.move(self.width() - g.width(), self.height() - g.height())
        self.grip.raise_()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def showEvent(self, e):
        super().showEvent(e)
        style_window(int(self.winId()))
        self.refresh()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(0, 0, -1, -1), 8, 8)
        p.fillPath(path, QColor(20, 24, 32, round(255 * OPACITY)))
        p.setPen(QColor(255, 255, 255, 45))
        p.drawPath(path)

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()

    # ----- actions
    def toggle_record(self) -> None:
        if self.engine.live:
            self.engine.stop()
        else:
            self.started = time.monotonic()
            self.engine.start()
        live = self.engine.live
        self.rec.setText("Stop listening" if live else "Listen to all")
        self._mark(self.rec, live)
        self.tick()

    def toggle_question(self) -> None:
        if self.engine.asking:
            self.ask_button.setText("Writing the question…")
            self.ask_button.repaint()  # stopping takes a moment
            self.engine.stop_question()
        else:
            self.error.hide()
            self.asked = time.monotonic()
            self.engine.start_question()
        on = self.engine.asking
        self.ask_button.setText("Stop and answer" if on else "Start question")
        self._mark(self.ask_button, on)
        self.tick()

    @staticmethod
    def _mark(button: QPushButton, live: bool) -> None:
        button.setProperty("live", live)
        button.style().unpolish(button)
        button.style().polish(button)

    def next_mode(self) -> None:
        self.engine.set_mode(ENGINES[(ENGINES.index(self.engine.mode) + 1) % len(ENGINES)])
        self.show_mode()
        self.refresh()

    def show_mode(self) -> None:
        self.mode.setText(f"Answers: {MODE_NAME[self.engine.mode]}")

    def ask(self) -> None:
        text = self.input.toPlainText().strip()
        if text:
            self.input.clear()
            self.engine.ask(text)

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.show()
        self.error_timer.start()

    # ----- drawing
    def tick(self) -> None:
        if self.engine.asking:
            s = int(time.monotonic() - self.asked)
            self.status.setText(f"● Question {s // 60}:{s % 60:02}")
        elif self.engine.live:
            s = int(time.monotonic() - self.started)
            self.status.setText(f"● Listening {s // 3600}:{s // 60 % 60:02}:{s % 60:02}")
        else:
            self.status.setText("Ready")
        if self.isVisible():
            self.refresh()

    def on_pending(self, n: int) -> None:
        self.wait_label.setText("Writing text…" if n else "")

    def on_chunk(self, qid: int, text: str) -> None:
        self.partial[qid] = text
        self.refresh()

    def refresh(self) -> None:
        mid = self.engine.mid
        out = []
        for r in store.lines(mid)[-MAX_LINES:]:
            cls = "me" if r["speaker"] == ME else "them"
            out.append(f'<p><span class="time">{store.clock(r["ts"])[:5]}</span> '
                       f'<span class="{cls}">{r["speaker"]}</span> {html.escape(r["text"])}</p>')
        empty = '<p class="hint">Listening. Text shows a few seconds after someone speaks.</p>'
        self._set(self.lines, "".join(out) or (empty if self.engine.live else HINT))

        out = []
        for q in store.questions(mid):
            out.append(f'<p class="q">{html.escape(q["text"])}</p>')
            if q["status"] == "answered":
                self.partial.pop(q["id"], None)
                out.append(md(q["answer"]) + f'<p class="by">{html.escape(q["answered_by"])}</p>')
            elif q["status"] == "answering":
                out.append(md(self.partial.get(q["id"]) or "…"))
            elif q["status"] == "skipped":
                out.append('<p class="by">Answers are off</p>')
            else:
                out.append('<p class="by">Waiting for Claude… (write “answer live” in Claude)</p>')
        self._set(self.answers, "".join(out) or '<p class="hint">Questions and answers show here.</p>')

    def _set(self, view: QTextBrowser, body: str) -> None:
        if self.shown.get(view) == body:
            return
        self.shown[view] = body
        sb = view.verticalScrollBar()
        pos, at_end = sb.value(), sb.value() >= sb.maximum() - 20
        view.setHtml(body)
        sb.setValue(sb.maximum() if at_end else pos)  # don't jump if you scrolled up to read
