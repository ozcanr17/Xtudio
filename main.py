import argparse
import os
import sys
import threading
import traceback

from app.bootstrap import ROOT, prepare, work_folder


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?")
    parser.add_argument("--smoke", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--demo", action="store_true", help="Open the offline demo project")
    options = parser.parse_args(argv)
    prepare()
    from PySide6.QtCore import QLibraryInfo, QSettings, QStandardPaths, QTimer, QTranslator
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from app.identity import FORMER_NAME, ICON, NAME, adopt_former, own_taskbar_button, tell_place
    from app.language import VARIABLE, language
    from app.ui.components.theme import PLATFORM

    own_taskbar_button()
    application = QApplication([sys.argv[0], *PLATFORM])
    application.setWindowIcon(QIcon(str(ICON)))
    application.setApplicationName(NAME)
    application.setOrganizationName(NAME)
    adopt_former(QSettings(), QSettings(FORMER_NAME, FORMER_NAME),
                 QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    tell_place(QSettings(), ROOT)
    application.setStyle("Fusion")
    os.environ["RPA_STUDIO_OWNER"] = str(os.getpid())
    os.environ[VARIABLE] = str(QSettings().value("language", "tr"))
    from app.ui.components.keys import KeyNames
    from app import journal
    from app.ui.shell.studio import Studio
    from automation.leftovers import sweep

    translator = QTranslator(application)
    if translator.load(f"qtbase_{language()}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        application.installTranslator(translator)
    names = KeyNames(application)
    application.installTranslator(names)
    journal.start(work_folder("logs"))
    threading.Thread(target=sweep, daemon=True).start()
    studio = Studio()
    sys.excepthook = studio.unexpected
    if options.project:
        studio.open_project(options.project)
    elif options.demo:
        studio.demo_project()
    elif not options.smoke:
        studio.open_last()
    studio.show()
    studio.scheduler.show_missed()
    if options.smoke:
        QTimer.singleShot(400, studio.close)
    return application.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        (work_folder("logs") / "startup.log").write_text(traceback.format_exc(), encoding="utf-8")
        traceback.print_exc()
        raise SystemExit(2)
