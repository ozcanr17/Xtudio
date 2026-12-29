import ctypes
import sys
import time
from contextlib import contextmanager

MARK, BLINK, PATIENCE, RETURN = "XtudioRunCard", 1.0, .15, 400
HIDE, SHOW_QUIETLY = 0, 8


def user():
    from ctypes import wintypes
    if not hasattr(user, "library"):
        library = ctypes.WinDLL("user32")
        library.GetPropW.restype, library.GetPropW.argtypes = wintypes.HANDLE, (wintypes.HWND, wintypes.LPCWSTR)
        library.SetPropW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE)
        library.ShowWindowAsync.argtypes = (wintypes.HWND, ctypes.c_int)
        library.IsWindowVisible.argtypes = (wintypes.HWND,)
        library.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        library.known = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        library.EnumWindows.argtypes = (library.known, wintypes.LPARAM)
        user.library = library
    return user.library


def clock():
    return ctypes.windll.kernel32.GetTickCount() & 0x3fffffff | 1


def stamp(handle):
    return bool(user().SetPropW(handle, MARK, clock()))


def come_back(handle):
    library = user()
    if not library.IsWindowVisible(handle) and (clock() - (library.GetPropW(handle, MARK) or 0)) & 0x3fffffff > RETURN:
        library.ShowWindowAsync(handle, SHOW_QUIETLY)


def put_away(handle):
    user().ShowWindowAsync(handle, HIDE)


def marked():
    library, found = user(), []

    def look(handle, _):
        if library.GetPropW(handle, MARK):
            found.append(handle)
        return True

    library.EnumWindows(library.known(look), 0)
    return found


def place(handle):
    from ctypes import wintypes
    rect = wintypes.RECT()
    return (rect.left, rect.top, rect.right, rect.bottom) if user().GetWindowRect(handle, ctypes.byref(rect)) else (0, 0, 0, 0)


def shared(area, bounds):
    left, top, right, bottom = max(area[0], bounds.x), max(area[1], bounds.y), min(area[2], bounds.x + bounds.width), min(area[3], bounds.y + bounds.height)
    return (left - bounds.x, top - bounds.y, right - bounds.x, bottom - bounds.y) if left < right and top < bottom else None


def settle():
    try:
        for _ in range(2):
            ctypes.WinDLL("dwmapi").DwmFlush()
    except OSError:
        time.sleep(.04)


class StepAside:
    def __init__(self):
        self.forget()

    def forget(self):
        self.last, self.painting, self.kept = 0, False, None

    @contextmanager
    def turn(self, patient):
        if not patient:
            yield
            return
        self.painting = time.monotonic() - self.last < BLINK
        self.kept = []
        if not self.painting:
            self.last = time.monotonic()
        try:
            yield
        finally:
            for handle in self.kept:
                user().ShowWindowAsync(handle, SHOW_QUIETLY)
            self.painting, self.kept = False, None

    def grab(self, take, bounds):
        if sys.platform != "win32":
            return take()
        try:
            areas = self.clear(bounds)
        except (OSError, AttributeError):
            areas = ()
        shot = take()
        for left, top, right, bottom in areas:
            shot[top:bottom, left:right] = 0
        return shot

    def clear(self, bounds):
        library, left_over, hidden = user(), [], []
        for handle in marked():
            covered = shared(place(handle), bounds)
            if covered is None:
                continue
            seen = library.IsWindowVisible(handle)
            if self.painting:
                left_over += [covered] if seen else []
                continue
            stamp(handle)
            if seen:
                library.ShowWindowAsync(handle, HIDE)
                hidden.append((handle, covered))
                if self.kept is not None:
                    self.kept.append(handle)
        limit = time.monotonic() + PATIENCE
        while any(library.IsWindowVisible(handle) for handle, _ in hidden) and time.monotonic() < limit:
            time.sleep(.004)
        if hidden:
            settle()
        return left_over + [covered for handle, covered in hidden if library.IsWindowVisible(handle)]
