import datetime as dt

from PySide6.QtCore import QObject, QProcess, QTimer

from app.bootstrap import ROOT, application_python
from app.language import tr
from app.projects import schedules
from app.ui.components.labels import status_label
from automation.messages import explain


class Scheduler(QObject):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio, self.since = studio, dt.datetime.now()
        self.waiting, self.active = [], None
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(ROOT))
        self.process.finished.connect(self.finished)
        self.timer = QTimer(self, interval=15000)
        self.timer.timeout.connect(self.check)
        self.timer.start()

    def check(self, now=None):
        now = now or dt.datetime.now()
        if self.studio.project:
            for plan in schedules.due(schedules.load(self.studio.project), self.since, now):
                self.start(plan)
        self.since = now

    def current(self, project):
        return self.active[1]["id"] if self.active and project and self.active[0].root == project.root else ""

    def told(self):
        self.studio.test_list.refresh()
        self.studio.update_guide()

    def start(self, plan):
        self.waiting.append((self.studio.project, plan))
        self.follow()

    def follow(self):
        if self.active or not self.waiting:
            return
        if self.studio.is_running():
            QTimer.singleShot(3000, self, self.follow)
            return
        self.active = self.waiting.pop(0)
        project, plan = self.active
        self.studio.footer.message(tr("Zamanlanmış koşu başladı: {}", plan["name"]))
        self.process.start(application_python(), ["-m", "app.scheduled", str(project.root), plan["id"]])
        self.told()

    def finished(self, *_):
        (project, plan), self.active = self.active, None
        outcome = schedules.outcomes(project).get(plan["id"], {})
        if self.studio.project and self.studio.project.root == project.root:
            self.studio.results_page.refresh()
            self.told()
        run = outcome.get("run", "")
        if not run:
            self.studio.footer.message(tr("Zamanlanmış koşu başlatılamadı: {}. {}", plan["name"], explain(outcome.get("message") or "")).strip(), 0, True)
            self.follow()
            return
        self.studio.footer.message(tr("Zamanlanmış koşu bitti: {} · {}", plan["name"], status_label(outcome["status"])), 12000,
                                   place=lambda: self.show(run))
        self.follow()

    def show(self, run):
        self.studio.results_page.show_run(run)
        self.studio.pages.setCurrentWidget(self.studio.results_page)

    def shut(self):
        self.timer.stop()
        self.waiting.clear()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.finished.disconnect(self.finished)
            self.process.kill()
            self.process.waitForFinished(2000)
