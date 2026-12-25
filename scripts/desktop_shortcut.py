import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from app.bootstrap import prepare
    prepare()
    from win32com.client import Dispatch

    from app.identity import NAME, start_command

    target, *arguments = start_command()
    shell = Dispatch("WScript.Shell")
    path = Path(shell.SpecialFolders("Desktop")) / f"{NAME}.lnk"
    link = shell.CreateShortcut(str(path))
    link.TargetPath = target
    link.Arguments = subprocess.list2cmdline(arguments)
    link.WorkingDirectory = str(ROOT)
    link.IconLocation = f"{ROOT / 'app/assets/icons/xtudio.ico'},0"
    link.Description = NAME
    link.Save()
    print(path)


if __name__ == "__main__":
    main()
