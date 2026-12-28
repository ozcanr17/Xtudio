import contextlib
import ctypes
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "Xtudio"
VERSION = "0.7.2"
APP_ID = "Xtudio.Desktop"
LAUNCHER = f"{NAME}.exe"
ICON = Path(__file__).with_name("assets") / "icons" / "xtudio.ico"
MAIN = Path(__file__).resolve().parents[1] / "main.py"
FORMER_NAME = "RPA Studio " + "X"
ADOPTED, PLACES = "adopted_former_settings", "programs"


def adopt_former(settings, former, folder):
    if settings.value(ADOPTED, False, bool):
        return
    present = set(settings.allKeys())
    for key in former.allKeys():
        if key not in present:
            settings.setValue(key, former.value(key))
    settings.setValue(ADOPTED, True)
    folder = Path(folder)
    if folder.name != NAME or folder.parent.name != NAME:
        return
    source = folder.parents[1] / FORMER_NAME / FORMER_NAME / "draft.json"
    if source.is_file() and not (folder / source.name).exists():
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, folder / source.name)


def tell_place(settings, root):
    if (root / LAUNCHER).is_file():
        former = settings.value(PLACES, [], type=list)
        if former[:1] != [str(root)]:
            settings.setValue(PLACES, [str(root), *(place for place in former if place != str(root))][:8])


def start_command():
    window = Path(sys.executable).with_name("pythonw.exe")
    launcher = str(window if window.is_file() else sys.executable)
    if sys.platform == "win32":
        ready, portable = MAIN.parent / LAUNCHER, MAIN.parent / "runtime/python/pythonw.exe"
        if ready.is_file():
            return [str(ready)]
        found = shutil.which("pyw")
        if portable.is_file():
            launcher = str(portable)
        elif found:
            return [found, "-3.13", str(MAIN)]
    return [launcher, str(MAIN)]


def mark_window(handle):
    if sys.platform != "win32":
        return
    with contextlib.suppress(Exception):
        import pythoncom
        from win32com.propsys import propsys, pscon

        store = propsys.SHGetPropertyStoreForWindow(int(handle), propsys.IID_IPropertyStore)
        for key, value in ((pscon.PKEY_AppUserModel_ID, APP_ID),
                           (pscon.PKEY_AppUserModel_RelaunchCommand, subprocess.list2cmdline(start_command())),
                           (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, NAME),
                           (pscon.PKEY_AppUserModel_RelaunchIconResource, f"{ICON},0")):
            store.SetValue(key, propsys.PROPVARIANTType(value, pythoncom.VT_LPWSTR))
        store.Commit()


def own_taskbar_button():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass
