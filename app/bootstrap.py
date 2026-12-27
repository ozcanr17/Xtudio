"""Initialize project-local dependencies without installing anything."""
import ctypes
import os
import site
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM, BROWSERS_PATH = ROOT / "runtime/chromium", "PLAYWRIGHT_BROWSERS_PATH"
_DLL_DIRECTORIES = []


def work_folder(name):
    for folder in (ROOT / name, Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "Xtudio" / name):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                return folder
        except OSError:
            continue
    return Path(tempfile.gettempdir())


def prepare():
    if CHROMIUM.is_dir():
        os.environ.setdefault(BROWSERS_PATH, str(CHROMIUM))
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


def application_python():
    python = Path(sys.executable)
    console = python.with_name("python.exe")
    return str(console if python.name == "pythonw.exe" and console.is_file() else python)
