"""Open Xtudio from source or the portable folder."""
from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

from app.bootstrap import ROOT, prepare


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?")
    parser.add_argument("--smoke", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--demo", action="store_true", help="Open the offline demo project")
    options = parser.parse_args(argv)
    prepare()
    from PySide6.QtCore import QSettings, QStandardPaths, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from app.identity import FORMER_NAME, ICON, NAME, adopt_former, own_taskbar_button
    from app.ui.studio import Studio

    own_taskbar_button()
    application = QApplication([sys.argv[0]])
    application.setWindowIcon(QIcon(str(ICON)))
    application.setApplicationName(NAME)
    application.setOrganizationName(NAME)
    adopt_former(QSettings(), QSettings(FORMER_NAME, FORMER_NAME),
                 QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    application.setStyle("Fusion")
    studio = Studio()
    if options.project:
        studio.open_project(options.project)
    if options.demo:
        studio.demo_project()
    studio.show()
    if options.smoke:
        QTimer.singleShot(400, studio.close)
    return application.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        log_dir = ROOT / "logs"
        log_dir.mkdir(exist_ok=True)
        (log_dir / "startup.log").write_text(traceback.format_exc(), encoding="utf-8")
        traceback.print_exc()
        raise SystemExit(2)
