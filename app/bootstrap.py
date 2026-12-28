import atexit
import ctypes
import functools
import os
import shutil
import site
import sys
import tempfile
from importlib.machinery import ModuleSpec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM, BROWSERS_PATH = ROOT / "runtime/chromium", "PLAYWRIGHT_BROWSERS_PATH"
_DLL_DIRECTORIES = []
NETWORK_DRIVE, GENERATED = 4, "comtypes.gen"


def work_folder(name):
    for folder in (ROOT / name, Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "Xtudio" / name):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                return folder
        except OSError:
            continue
    return Path(tempfile.gettempdir())


@functools.cache
def on_network(path):
    if sys.platform != "win32":
        return False
    real = os.path.realpath(path).replace("\\\\?\\UNC\\", "\\\\").removeprefix("\\\\?\\")
    return real.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(real)[0] + "\\") == NETWORK_DRIVE


def local_folder(usual):
    choices = [Path(usual), Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "Xtudio", Path(tempfile.gettempdir()) / "Xtudio"]
    return next((folder for folder in choices if not on_network(folder)), choices[0])


class WindowsTypes:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name != GENERATED:
            return None
        folder = tempfile.mkdtemp(prefix="xtudio-com-")
        atexit.register(shutil.rmtree, folder, ignore_errors=True)
        spec = ModuleSpec(name, None, is_package=True)
        spec.submodule_search_locations = [folder]
        return spec


def prepare():
    if WindowsTypes not in sys.meta_path:
        sys.meta_path.insert(0, WindowsTypes)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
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
