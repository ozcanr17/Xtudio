"""Initialize project-local dependencies without installing anything."""
import ctypes
import os
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DLL_DIRECTORIES = []


def prepare():
    for directory in (ROOT / "dependencies", ROOT / ".dev"):
        if directory.is_dir():
            site.addsitedir(str(directory))
            if sys.platform == "win32":
                win32 = directory / "pywin32_system32"
                if win32.is_dir():
                    _DLL_DIRECTORIES.append(os.add_dll_directory(str(win32)))
    if sys.platform == "win32":
        user = ctypes.windll.user32
        try:
            user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
