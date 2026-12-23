"""Lets a second start of the app control the one already running: open, close, quit.

Without this, running start.bat twice would open two apps that both listen.
"""

import getpass

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

COMMANDS = ("open", "close", "quit")
NAME = f"meeting-glass-{getpass.getuser()}"


def send(command: str) -> bool:
    """Pass a command to the running app. False if no app is running."""
    sock = QLocalSocket()
    sock.connectToServer(NAME)
    if not sock.waitForConnected(500):
        return False
    sock.write(command.encode())
    sock.waitForBytesWritten(1000)
    sock.waitForReadyRead(2000)  # the app answers "ok", so the message surely arrived
    sock.disconnectFromServer()
    return True


class Remote(QObject):
    received = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        QLocalServer.removeServer(NAME)  # left over after a crash (not needed on Windows)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self._accept)
        self.server.listen(NAME)

    def _accept(self) -> None:
        while sock := self.server.nextPendingConnection():
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(sock.deleteLater)
            if sock.bytesAvailable():
                self._read(sock)

    def _read(self, sock: QLocalSocket) -> None:
        command = bytes(sock.readAll().data()).decode(errors="ignore").strip()
        if command in COMMANDS:
            sock.write(b"ok")
            sock.flush()
            self.received.emit(command)
