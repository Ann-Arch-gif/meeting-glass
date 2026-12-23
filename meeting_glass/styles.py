"""Qt stylesheet for the window and CSS for the two text panes."""

STYLE = """
QWidget { color: #FFFFFF; font-family: 'Segoe UI', 'Leelawadee UI', 'Khmer UI'; font-size: 10pt; }
QLabel#status { font-weight: 600; padding-left: 2px; }
QLabel#error  { color: #FFB4A8; font-size: 9pt; }
QLabel#cap    { color: #B9C2D0; font-size: 9pt; }
QTextBrowser, QPlainTextEdit {
    background: transparent; border: none; padding: 4px;
    selection-background-color: rgba(138,180,255,120);
}
QPlainTextEdit { border-top: 1px solid rgba(255,255,255,40); }
QPushButton {
    background: rgba(255,255,255,22); border: none; border-radius: 6px; padding: 4px 10px;
}
QPushButton:hover { background: rgba(255,255,255,45); }
QPushButton#ask { background: #1F7A5C; font-weight: 600; font-size: 11pt; padding: 9px; }
QPushButton#ask:hover { background: #26936F; }
QPushButton#ask[live="true"] { background: #B3372B; }
QPushButton#ask[live="true"]:hover { background: #C9473A; }
QPushButton#rec[live="true"] { background: #B3372B; }
QPushButton#rec[live="true"]:hover { background: #C9473A; }
QPushButton#flat { background: transparent; padding: 4px 8px; }
QPushButton#flat:hover { background: rgba(255,255,255,30); }
QSplitter::handle { background: rgba(255,255,255,40); }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,60); border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
"""

CSS = """
body  { color: #FFFFFF; }
p     { margin-top: 0; margin-bottom: 4px; }
.them { color: #8FD9C0; font-weight: 600; }
.me   { color: #A9C4FF; font-weight: 600; }
.time { color: #97A1B2; font-size: 8pt; }
.q    { color: #FFFFFF; font-weight: 600; margin-top: 12px; margin-bottom: 3px; }
.hint { color: #C5CCD8; }
.by   { color: #97A1B2; font-size: 8pt; }
pre   { background-color: #1C1C26; font-family: Consolas; font-size: 9.5pt; }
code  { background-color: #2A2A38; font-family: Consolas; }
a     { color: #8AB4FF; }
"""
