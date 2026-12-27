import threading

from PySide6.QtCore import QEventLoop, QObject, Signal


class Waiting(QObject):
    ended = Signal()

    def __call__(self, work):
        loop, answer = QEventLoop(), {}
        self.ended.connect(loop.quit)

        def run():
            try:
                answer["value"] = work()
            except Exception as exc:
                answer["error"] = exc
            self.ended.emit()

        threading.Thread(target=run, daemon=True).start()
        loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        if "error" in answer:
            raise answer["error"]
        return answer["value"]


def waited(work):
    return Waiting()(work)
