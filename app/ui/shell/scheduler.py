import datetime as dt

from PySide6.QtCore import QObject, QTimer

from app.bootstrap import work_folder
from app.language import tr
from app.projects import schedules
from app.ui.components.labels import status_label
from app.ui.components.sheet import notify
from automation.messages import explain

SHOWN = 10


class Scheduler(QObject):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio, self.since = studio, dt.datetime.now()
        self.waiting, self.active, self.begun = [], None, ""
        self.timer = QTimer(self, interval=15000)
        self.timer.timeout.connect(self.check)
        self.timer.start()

    def check(self, now=None):
        now = now or dt.datetime.now()
        if self.studio.project and self.studio.claim and self.studio.claim.held:
            for plan in schedules.due(schedules.load(self.studio.project), self.since, now):
                self.start(plan, asked=False)
        self.since = now

    def current(self, project):
        return self.active[1]["id"] if self.active and project and self.active[0].root == project.root else ""

    def told(self):
        self.studio.test_list.refresh()
        self.studio.update_guide()

    def start(self, plan, asked=True):
        self.waiting.append((self.studio.project, plan, asked))
        self.follow()

    def follow(self):
        if self.active or not self.waiting:
            return
        if self.studio.is_running() or self.studio.browser_taken():
            QTimer.singleShot(3000, self, self.follow)
            return
        project, plan, asked = self.waiting.pop(0)
        if not self.studio.project or self.studio.project.root != project.root:
            self.follow()
            return
        self.active, self.begun = (project, plan), dt.datetime.now().isoformat(timespec="seconds")
        self.studio.footer.message(tr("Zamanlanmış koşu başladı: {}", plan["name"]))
        self.studio.run_plan(plan, asked)
        self.told()

    def ended(self, stopped):
        if not self.active:
            return
        (project, plan), self.active = self.active, None
        outcome = schedules.outcomes(project).get(plan["id"], {})
        if outcome.get("started", "") < self.begun or outcome.get("cut"):
            outcome = {"started": self.begun, "status": "CANCELLED" if stopped else "ERROR", "run": "", "message": ""}
            schedules.note(project, plan["id"], outcome)
        self.told()
        if run := outcome.get("run", ""):
            failed = outcome["status"] in {"FAIL", "ERROR"}
            self.studio.footer.message(tr("Zamanlanmış koşu bitti: {} · {}", plan["name"], status_label(outcome["status"])), 12000,
                                       place=lambda: failed and self.studio.show_failed_step() or self.show(run))
        elif stopped:
            self.studio.footer.message(tr("Zamanlanmış koşu durduruldu: {}", plan["name"]))
        else:
            self.studio.footer.message(tr("Zamanlanmış koşu başlatılamadı: {}. {}", plan["name"], explain(outcome.get("message") or "")).strip(), 0, True)
        self.follow()

    def show(self, run):
        self.studio.results_page.show_run(run)
        self.studio.pages.setCurrentWidget(self.studio.results_page)
        return True

    def show_missed(self):
        place = work_folder("logs") / schedules.MISSED
        lines = place.read_text(encoding="utf-8", errors="replace").strip().splitlines() if place.is_file() else []
        if lines:
            self.studio.footer.message(tr("{} zamanlanmış koşu başlayamadı. Nedenini görmek için tıkla.", len(lines)), 0, True, place=lambda: self.tell_missed(place, lines))

    def tell_missed(self, place, lines):
        notify(self.studio, tr("Başlayamayan zamanlı koşular"), "\n".join(lines[-SHOWN:]), error=True)
        place.unlink(missing_ok=True)

    def shut(self):
        self.timer.stop()
        self.waiting.clear()
