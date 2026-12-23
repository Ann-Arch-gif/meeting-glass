"""Small widgets and the app icon."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QPlainTextEdit, QWidget


class InputBox(QPlainTextEdit):
    """Enter submits, Shift+Enter inserts a new line."""

    submitted = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.submitted.emit()
            return
        super().keyPressEvent(e)


class TitleBar(QWidget):
    """Drag to move the frameless window."""

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


class Meter(QWidget):
    """A small loudness bar, so you can see that the app really hears something."""

    def __init__(self, color: str):
        super().__init__()
        self.color, self.value = QColor(color), 0.0
        self.setFixedSize(46, 6)

    def set(self, v: float) -> None:
        self.value = max(min(v, 1.0) ** 0.5, self.value * 0.6) if v > 0.001 else 0.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(self.rect(), 3, 3)
        if self.value > 0:
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(0, 0, max(6, self.width() * self.value), self.height()), 3, 3)


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QRadialGradient(24, 20, 44)
    g.setColorAt(0, QColor("#8FE3C6"))
    g.setColorAt(1, QColor("#1F7A5C"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setBrush(QColor("white"))
    for x, h in ((20, 14), (29, 28), (38, 18)):  # sound bars
        p.drawRoundedRect(QRectF(x, 32 - h / 2, 6, h), 3, 3)
    p.end()
    return QIcon(pm)
