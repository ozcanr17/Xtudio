import os
import sys
import time

BROKEN_PIPE, PAUSE = 109, .015


def waiting(handle, kernel):
    import ctypes
    size = ctypes.c_ulong()
    if kernel.PeekNamedPipe(handle, None, 0, None, ctypes.byref(size), None):
        return size.value
    return -1 if ctypes.get_last_error() == BROKEN_PIPE else None


def piped(descriptor):
    import ctypes
    import msvcrt
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle, buffer = ctypes.c_void_p(msvcrt.get_osfhandle(descriptor)), b""
    while (size := waiting(handle, kernel)) is not None and size >= 0:
        if not size:
            time.sleep(PAUSE)
            continue
        buffer += os.read(descriptor, size)
        *lines, buffer = buffer.split(b"\n")
        for line in lines:
            yield line.decode("utf-8", errors="replace")
    if size is None:
        yield from sys.stdin


def incoming():
    if sys.platform == "win32":
        yield from piped(sys.stdin.fileno())
    else:
        yield from sys.stdin
