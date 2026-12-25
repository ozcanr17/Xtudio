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


def right_monitor_bounds():
    if sys.platform != "win32":
        return None
    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("bounds", wintypes.RECT),
                    ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    user = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                      ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    get_info = user.GetMonitorInfoW
    get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    monitors = []

    @callback_type
    def collect(handle, _dc, _rect, _arg):
        info = MonitorInfo()
        info.size = ctypes.sizeof(MonitorInfo)
        if get_info(handle, ctypes.byref(info)):
            monitors.append((info.flags, info.work.left, info.work.top, info.work.right, info.work.bottom))
        return True

    user.EnumDisplayMonitors(0, None, collect, 0)
    primary = next((item for item in monitors if item[0] & 1), None)
    if primary is None:
        return None
    options = [item for item in monitors if item[1] >= primary[3] - 2]
    if not options:
        return None
    _, x, y, right, bottom = min(options, key=lambda item: item[1])
    return [x + 10, y + 10, min(right - x - 20, 1470), min(bottom - y - 20, 960)]
