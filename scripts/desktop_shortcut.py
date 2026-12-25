import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from app.bootstrap import prepare
    prepare()
    from win32com.client import Dispatch

    from app.identity import NAME

    portable = ROOT / "runtime/python/pythonw.exe"
    launcher = shutil.which("pyw")
    target, version = (portable, "") if portable.is_file() else (launcher, "-3.13 ") if launcher else (
        Path(sys.executable).with_name("pythonw.exe"), "")
    shell = Dispatch("WScript.Shell")
    path = Path(shell.SpecialFolders("Desktop")) / f"{NAME}.lnk"
    link = shell.CreateShortcut(str(path))
    link.TargetPath = str(target)
    link.Arguments = f'{version}"{ROOT / "main.py"}"'
    link.WorkingDirectory = str(ROOT)
    link.IconLocation = f"{ROOT / 'app/assets/icons/xtudio.ico'},0"
    link.Description = NAME
    link.Save()
    print(path)


if __name__ == "__main__":
    main()
