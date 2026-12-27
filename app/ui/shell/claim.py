import ctypes
import hashlib
import os
import sys

from PySide6.QtCore import QSharedMemory

SIZE = 64


class Claim:
    def __init__(self, root):
        name = hashlib.sha1(os.path.normcase(str(root)).encode("utf-8")).hexdigest()
        self.memory, self.held = QSharedMemory(f"xtudio-{name}"), False

    def take(self, window):
        if self.memory.create(SIZE):
            mark = f"{os.getpid()}:{int(window)}".encode("ascii")
            self.memory.data()[:len(mark)] = mark
            self.held = True
            return None
        if self.memory.error() != QSharedMemory.SharedMemoryError.AlreadyExists or not self.memory.attach(QSharedMemory.AccessMode.ReadOnly):
            return None
        try:
            process, window = map(int, bytes(self.memory.data()).rstrip(b"\0").split(b":"))
        except ValueError:
            process, window = 0, 0
        self.memory.detach()
        return window if process != os.getpid() else None

    def release(self):
        if self.held:
            self.memory.detach()
            self.held = False


def bring_forward(window):
    if sys.platform == "win32" and window:
        screen = ctypes.windll.user32
        if screen.IsIconic(window):
            screen.ShowWindow(window, 9)
        screen.SetForegroundWindow(window)
