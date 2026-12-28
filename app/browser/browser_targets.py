import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from app.bootstrap import BROWSERS_PATH


CHANNELS = (
    ("chrome", "Google Chrome", "Google/Chrome"), ("msedge", "Microsoft Edge", "Microsoft/Edge"),
    ("chrome-beta", "Google Chrome Beta", "Google/Chrome Beta"), ("msedge-beta", "Microsoft Edge Beta", "Microsoft/Edge Beta"),
    ("chrome-dev", "Google Chrome Dev", "Google/Chrome Dev"), ("msedge-dev", "Microsoft Edge Dev", "Microsoft/Edge Dev"),
)


def executable(channel):
    if channel == "chromium":
        cache = Path(os.environ.get(BROWSERS_PATH) or Path(os.environ.get("LOCALAPPDATA", ".")) / "ms-playwright")
        return max(cache.glob("chromium-*/chrome-win*/chrome.exe"), default=None)
    folder = next((folder for key, _, folder in CHANNELS if key == channel), None)
    roots = [Path(value) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if (value := os.environ.get(name))]
    program = "msedge.exe" if channel.startswith("msedge") else "chrome.exe"
    return next((path for root in roots if folder and (path := root / folder / "Application" / program).is_file()), None)


def version(channel):
    program = executable(channel)
    try:
        import win32api

        return win32api.HIWORD(win32api.GetFileVersionInfo(str(program), "\\")["FileVersionMS"]) if program else 0
    except Exception:
        return 0


def available(channel):
    return channel if executable(channel) else next((key for key, _ in browsers()), channel)


def user_folder(channel):
    folder = next((folder for key, _, folder in CHANNELS if key == channel), None)
    return Path(os.environ.get("LOCALAPPDATA", ".")) / folder / "User Data" if folder else None


def browsers():
    return [(key, label) for key, label in (*((key, label) for key, label, _ in CHANNELS), ("chromium", "Chromium")) if executable(key)]


def monitors():
    if sys.platform != "win32":
        return []

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("bounds", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD), ("device", wintypes.WCHAR * 32)]

    user = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                      ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    get_info = user.GetMonitorInfoW
    get_info.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    found = []

    @callback_type
    def collect(handle, _dc, _rect, _arg):
        info = MonitorInfo()
        info.size = ctypes.sizeof(MonitorInfo)
        if get_info(handle, ctypes.byref(info)):
            work = info.work
            digits = "".join(char for char in info.device if char.isdigit())
            found.append({"device": info.device, "number": int(digits or len(found) + 1), "primary": bool(info.flags & 1),
                          "work": [work.left, work.top, work.right - work.left, work.bottom - work.top]})
        return True

    user.EnumDisplayMonitors(0, None, collect, 0)
    return sorted(found, key=lambda item: item["number"])


def right_monitor():
    found = monitors()
    primary = next((item for item in found if item["primary"]), None)
    if primary is None:
        return None
    edge = primary["work"][0] + primary["work"][2] - 2
    return min((item for item in found if item["work"][0] >= edge), key=lambda item: item["work"][0], default=None)


def right_monitor_bounds():
    found = right_monitor()
    return window_bounds(found) if found else None


def window_bounds(monitor, width=1470, height=960):
    x, y, available, tall = monitor["work"]
    return [x + 10, y + 10, min(available - 20, width), min(tall - 20, height)]


def page_size(config):
    place, size = placement(config), config.get("size")
    if place["dimensions"]:
        return place["dimensions"]
    if size in {"fullscreen", "maximized"}:
        found = monitors()
        monitor = next((item for item in found if item["device"] == config.get("screen")), None) or next((item for item in found if item["primary"]), None)
        return tuple(monitor["work"][2:]) if monitor else None
    return tuple(place["window_bounds"][2:]) if place["window_bounds"] else None


def placement(config):
    testing = os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1"
    monitor = right_monitor() if testing else next((item for item in monitors() if item["device"] == config.get("screen")), None)
    size = config.get("size") or ""
    maximized, fullscreen = size == "maximized", size == "fullscreen"
    dimensions = tuple(map(int, size.split("x"))) if "x" in size and size[0].isdigit() else None
    half = size in {"left", "right"}
    if monitor is None and (dimensions or half):
        monitor = next((item for item in monitors() if item["primary"]), None)
    bounds = window_bounds(monitor, *(dimensions or ())) if monitor else None
    if half and monitor:
        x, y, width, height = monitor["work"]
        bounds = [x + (width // 2 if size == "right" else 0), y, width // 2, height]
    return {"window_bounds": bounds, "maximized": maximized, "fullscreen": fullscreen, "dimensions": dimensions}
