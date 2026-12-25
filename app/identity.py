import ctypes
import shutil
from pathlib import Path

NAME = "Xtudio"
APP_ID = "Xtudio.Desktop"
ICON = Path(__file__).with_name("assets") / "icons" / "xtudio.ico"
FORMER_NAME = "RPA Studio " + "X"
ADOPTED = "adopted_former_settings"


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


def own_taskbar_button():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass
