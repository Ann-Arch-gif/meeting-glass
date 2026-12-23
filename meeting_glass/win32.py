"""Windows helpers: always-on-top, no power throttling, global hotkeys."""

import ctypes
import threading

from PySide6.QtCore import QObject, Signal

from meeting_glass.config import IS_WIN

if IS_WIN:
    from ctypes import wintypes

    user32 = ctypes.windll.user32


def style_window(hwnd: int) -> None:
    """Keep the window on top and round its corners (Windows 11)."""
    if not IS_WIN:
        return
    # HWND_TOPMOST = -1; SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
    user32.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(-1), 0, 0, 0, 0, 0x0013)
    pref = ctypes.c_int(2)
    try:
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass


def disable_power_throttling() -> None:
    """Stop Windows 11 from slowing this app down while you work in another window."""
    if not IS_WIN:
        return

    class STATE(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    state = STATE(1, 0x1 | 0x4, 0)
    try:
        ctypes.windll.kernel32.SetProcessInformation(
            wintypes.HANDLE(-1), 4, ctypes.byref(state), ctypes.sizeof(state))
    except Exception:
        pass


class HotkeyListener(QObject):
    """Global Ctrl+Alt+<key> hotkeys. Uses M, R and S so Glass Gemini can keep G and A."""

    toggle = Signal()  # Ctrl+Alt+M: show / hide
    record = Signal()  # Ctrl+Alt+R: start / stop listening
    question = Signal()  # Ctrl+Alt+S: start / stop a question

    def start(self) -> None:
        if IS_WIN:
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        MODS, WM_HOTKEY = 0x1 | 0x2 | 0x4000, 0x0312  # ALT | CONTROL | NOREPEAT
        active = {}
        for hid, (key, sig) in {1: ("M", self.toggle), 2: ("R", self.record), 3: ("S", self.question)}.items():
            if user32.RegisterHotKey(None, hid, MODS, ord(key)):
                active[hid] = sig
            else:
                print(f"Ctrl+Alt+{key} is already used by another app, so that hotkey is off.")
        if not active:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in active:
                active[msg.wParam].emit()
