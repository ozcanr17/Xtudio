"""Discover Chromium-family installations and map test windows to a monitor."""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path


def browsers():
    roots = [Path(value) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
             if (value := os.environ.get(name))]
    candidates = (
        ("chrome", "Google Chrome", "Google/Chrome/Application/chrome.exe"),
        ("msedge", "Microsoft Edge", "Microsoft/Edge/Application/msedge.exe"),
        ("chrome-beta", "Google Chrome Beta", "Google/Chrome Beta/Application/chrome.exe"),
        ("msedge-beta", "Microsoft Edge Beta", "Microsoft/Edge Beta/Application/msedge.exe"),
        ("chrome-dev", "Google Chrome Dev", "Google/Chrome Dev/Application/chrome.exe"),
        ("msedge-dev", "Microsoft Edge Dev", "Microsoft/Edge Dev/Application/msedge.exe"),
    )
    found = [(key, label) for key, label, relative in candidates if any((root / relative).is_file() for root in roots)]
    browser_cache = Path(os.environ.get("LOCALAPPDATA", ".")) / "ms-playwright"
    if any(browser_cache.glob("chromium-*/chrome-win*/chrome.exe")):
        found.append(("chromium", "Chromium"))
    return found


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


def placement(config):
    testing = os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1"
    monitor = right_monitor() if testing else next((item for item in monitors() if item["device"] == config.get("screen")), None)
    size = config.get("size") or ""
    maximized, fullscreen = size == "maximized", size == "fullscreen"
    dimensions = tuple(map(int, size.split("x"))) if "x" in size and size[0].isdigit() else None
    if monitor is None and dimensions:
        monitor = next((item for item in monitors() if item["primary"]), None)
    bounds = window_bounds(monitor, *(dimensions or ())) if monitor else None
    return {"window_bounds": bounds, "maximized": maximized, "fullscreen": fullscreen, "dimensions": dimensions}
