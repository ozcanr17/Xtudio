import json
import os
import queue
import subprocess
import sys
import threading

from app.bootstrap import application_python, prepare

ROOM, FAREWELL = 500, 1


class Feeder:
    def __init__(self):
        self.lines, self.process = queue.Queue(ROOM), None
        self.thread = threading.Thread(target=self.feed, daemon=True)
        self.thread.start()

    def feed(self):
        try:
            self.process = subprocess.Popen([application_python(), "-m", "app.run_notice"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            while (event := self.lines.get()) is not None:
                self.process.stdin.write(json.dumps(event, ensure_ascii=True, default=str).encode("ascii") + b"\n")
                self.process.stdin.flush()
            self.process.stdin.close()
        except (OSError, ValueError, TypeError):
            self.process = None

    def tell(self, event):
        if event is not None and event.get("type") == "log":
            return
        try:
            self.lines.put_nowait(event)
        except queue.Full:
            return

    def close(self):
        self.tell(None)
        self.thread.join(FAREWELL)


def main():
    prepare()
    from PySide6.QtCore import QObject, QSettings, Signal
    from PySide6.QtWidgets import QApplication
    from app.identity import NAME
    from app.language import VARIABLE

    application = QApplication([sys.argv[0], "-platform", "windows:fontengine=freetype"])
    application.setApplicationName(NAME)
    application.setOrganizationName(NAME)
    settings = QSettings()
    os.environ[VARIABLE] = str(settings.value("language", "tr"))
    from app.browser.browser_session import flag
    from app.ui.components.run_card import RunCard
    from app.ui.components.theme import choose_font_size, load_typography

    if not flag(settings, "run_card"):
        return 0
    choose_font_size(settings.value("ui_size", 14))
    load_typography(application, settings.value("ui_font", "") or "")

    class Mouth(QObject):
        said = Signal(object)
        silent = Signal()

    mouth, card = Mouth(), RunCard(settings)

    def listen():
        for line in sys.stdin.buffer:
            try:
                mouth.said.emit(json.loads(line))
            except ValueError:
                continue
        mouth.silent.emit()

    mouth.said.connect(card.follow)
    mouth.silent.connect(lambda: (card.gone.connect(application.quit), card.finish()))
    card.begin()
    threading.Thread(target=listen, daemon=True).start()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
