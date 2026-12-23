"""App entry point: API key prompt, tray icon, global hotkeys."""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from dotenv import set_key
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu, QSystemTrayIcon

from meeting_glass import remote, store
from meeting_glass.brain import Brain
from meeting_glass.config import DATA_DIR, ENV_PATH, MODEL
from meeting_glass.engine import Engine
from meeting_glass.widgets import make_icon
from meeting_glass.win32 import HotkeyListener, disable_power_throttling
from meeting_glass.window import MeetingGlass


def get_api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if key:
        return key
    key, ok = QInputDialog.getText(
        None, "Gemini API key",
        "Paste your Gemini API key (get one at aistudio.google.com/apikey).\nIt is saved in this project's .env file.",
        QLineEdit.Password,
    )
    key = key.strip()
    if not ok or not key:
        return None
    ENV_PATH.touch(exist_ok=True)
    set_key(str(ENV_PATH), "GEMINI_API_KEY", key)
    return key


def start_log() -> None:
    """data/app.log: devices, loudness and errors. Never what people say."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(DATA_DIR / "app.log", maxBytes=500_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log = logging.getLogger("meeting_glass")
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    log.info("app started, model %s", MODEL)


def main() -> int:
    disable_power_throttling()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # "glass close" and friends: talk to the app that is already running, if there is one.
    command = sys.argv[1].lower() if len(sys.argv) > 1 else "open"
    if command not in remote.COMMANDS:
        command = "open"
    if remote.send(command) or command != "open":
        return 0

    icon = make_icon()
    app.setWindowIcon(icon)

    api_key = get_api_key()
    if not api_key:
        return 1

    start_log()
    store.init()
    store.close_stale()
    engine = Engine(Brain(api_key))
    win = MeetingGlass(engine)
    app.aboutToQuit.connect(engine.shutdown)

    hotkeys = HotkeyListener()
    hotkeys.toggle.connect(win.toggle)
    hotkeys.record.connect(win.toggle_record)
    hotkeys.question.connect(win.toggle_question)
    hotkeys.start()

    tray = QSystemTrayIcon(icon)
    tray.setToolTip("Meeting Glass (Ctrl+Alt+M show/hide, Ctrl+Alt+S question)")
    menu = QMenu()
    for text, slot in (("Show / Hide", win.toggle), ("Start / Stop question", win.toggle_question),
                       ("Listen to all / Stop", win.toggle_record), ("Quit", app.quit)):
        menu.addAction(QAction(text, menu, triggered=slot))
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: win.toggle() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    def on_command(name: str) -> None:
        if name == "open":
            win.show()
            win.raise_()
        elif name == "close":
            win.hide()  # still listening in the background
        else:
            app.quit()

    control = remote.Remote(app)
    control.received.connect(on_command)

    win.show()
    return app.exec()
