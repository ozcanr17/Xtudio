import shutil
import tempfile
import time
from pathlib import Path

NAMES, DAY = ("rpa-browser-", "rpa-web-draft-", "rpa-inspect-", "rpa-image-", "xtudio-text-", "xtudio-indirme-", "xtudio-task-", "xtudio-com-"), 86400
GOING = ".siliniyor"


def left_behind(root, now):
    for name in NAMES:
        for folder in root.glob(name + "*"):
            try:
                if folder.is_dir() and not folder.is_symlink() and now - folder.stat().st_mtime > DAY:
                    yield folder
            except OSError:
                continue


def sweep(root=None, now=None):
    cleared = 0
    for folder in left_behind(Path(root or tempfile.gettempdir()), now or time.time()):
        going = folder if folder.name.endswith(GOING) else folder.with_name(folder.name + GOING)
        try:
            folder.rename(going)
        except OSError:
            continue
        shutil.rmtree(going, ignore_errors=True)
        cleared += not going.exists()
    return cleared
