import os
import sys
from pathlib import Path


def isolate(folder):
    from PySide6.QtCore import QSettings, QStandardPaths
    import app.identity
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(folder))
    real = QStandardPaths.writableLocation
    QStandardPaths.writableLocation = staticmethod(lambda kind: str(Path(folder) / kind.name) if kind.name in {"AppDataLocation", "DownloadLocation", "DocumentsLocation"} else real(kind))
    app.identity.adopt_former = lambda *_: None


def dismiss(folder):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel
    window = QApplication.activeModalWidget()
    if window:
        with open(Path(folder) / "told.txt", "a", encoding="utf-8") as stream:
            stream.write("\n".join(label.text() for label in window.findChildren(QLabel)) + "\n")
        window.close()
    QTimer.singleShot(100, lambda: dismiss(folder))


if __name__ == "__main__":
    from app.bootstrap import prepare
    prepare()
    os.environ["RPA_STUDIO_PASSWORDS"] = sys.argv[1]
    isolate(sys.argv[1])
    from PySide6.QtCore import QTimer
    from app.ui.shell.studio import Studio
    ready = Studio.__init__
    Studio.__init__ = lambda studio: (ready(studio), QTimer.singleShot(100, lambda: dismiss(sys.argv[1])))[0]
    import main
    raise SystemExit(main.main(sys.argv[2:]))
