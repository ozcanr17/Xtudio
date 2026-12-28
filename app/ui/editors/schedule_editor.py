import datetime as dt

from PySide6.QtCore import QDate, QDateTime, QSignalBlocker, Qt, QTime, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QDateEdit, QFrame, QHBoxLayout, QLineEdit, QTimeEdit, QVBoxLayout, QWidget

from app.browser.browser_session import run_options
from app.language import tr
from app.projects import schedules, windows_tasks
from app.projects.project import TESTS
from app.ui.components.placement import explain_with
from app.ui.components.sheet import ask
from app.ui.components.waiting import waited
from app.ui.components.theme import scaled
from app.ui.components.widgets import Splitter, button, combo, glyph_button, heading, muted, set_flag
from app.ui.editors.editors import Editor
from app.ui.objects.object_panel import line, scroll_area
from app.ui.pages.browser_preferences import browser_session_options
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS

SCHEDULES = "schedules"
REPEATS = ((tr("Her gün"), "every"), (tr("Hafta içi her gün"), "weekdays"), (tr("Seçtiğim günlerde"), "days"), (tr("Bir kez"), "once"))
SHORT_DAYS = (tr("Pt"), tr("Sa"), tr("Ça"), tr("Pe"), tr("Cu"), tr("Ct"), tr("Pz"))
MISSING = tr("Test artık projede yok")


def targets(project):
    if project is None:
        return {}
    tests = {relative: data["name"] for relative, data in project.catalog(TESTS)}
    return {**({TESTS: tr("Tüm testler")} if tests else {}), **{relative: tr("Set: {}", data["name"]) for relative, data in project.catalog("test_suites")}, **tests}


def store_plan(studio, plans, plan, former=None):
    project = studio.project
    plan = {**plan, "session": browser_session_options(studio, "test"), "options": run_options(studio.settings)}

    def write():
        if former and former["windows"] and (not plan["windows"] or not plan["enabled"] or windows_tasks.task_name(former) != windows_tasks.task_name(plan)):
            windows_tasks.unregister(former)
        if plan["windows"] and plan["enabled"]:
            windows_tasks.register(project, plan)
        found = [plan if item["id"] == plan["id"] else item for item in plans] + ([] if former else [plan])
        schedules.save(project, found)
        return found

    saved = studio.call(lambda: waited(write)) if plan["windows"] or former and former["windows"] else studio.call(write)
    studio.test_list.refresh()
    return saved


def switch_plan(studio, plan):
    return bool(store_plan(studio, schedules.load(studio.project), {**plan, "enabled": not plan["enabled"]}, plan))


def remove_plan(studio, plan):
    if not ask(studio, tr("Zamanlamayı sil"), tr("“{}” zamanlaması silinsin mi? Testin kendisi ve eski sonuçları kalır.", plan["name"]), tr("Sil"), tr("Vazgeç"), danger=True):
        return False

    def write():
        if plan["windows"]:
            windows_tasks.unregister(plan)
        schedules.save(studio.project, [item for item in schedules.load(studio.project) if item["id"] != plan["id"]])

    studio.call((lambda: waited(write)) if plan["windows"] else write)
    studio.test_list.refresh()
    return True


class PlanForm(QWidget):
    edited = Signal()

    def __init__(self):
        super().__init__()
        self.plan, self.initial, self.holders = schedules.fresh(), None, {}
        self.enabled = QCheckBox(tr("Bu zamanlama açık"))
        self.target, self.name, self.repeat = combo(), QLineEdit(), combo()
        self.name.setPlaceholderText(tr("Boş bırakırsan testin adı kullanılır"))
        for label, value in REPEATS:
            self.repeat.addItem(label, value)
        self.date, self.time = QDateEdit(), QTimeEdit()
        self.date.setDisplayFormat("dd.MM.yyyy")
        self.time.setDisplayFormat("HH:mm")
        self.days, row = QWidget(), QHBoxLayout()
        self.days.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.checks = []
        for short, name in zip(SHORT_DAYS, schedules.DAYS):
            check = button(short, lambda: None)
            check.setCheckable(True)
            check.setProperty("day", True)
            check.setToolTip(name)
            check.setAccessibleName(name)
            self.checks.append(check)
            row.addWidget(check, 1)
        self.hidden = explain_with(QCheckBox(tr("Tarayıcıyı göstermeden çalıştır")),
                                   tr("Ekranı ve fareyi meşgul etmez. Görsel arayan veya Windows programı kullanan testlerde kapat."))
        self.windows = explain_with(QCheckBox(tr("Xtudio kapalıyken de çalıştır")),
                                    tr("Bu zamanlama Windows Görev Zamanlayıcı’ya eklenir. Bilgisayar açık ve Windows oturumun açık olmalı."))
        self.wake = QCheckBox(tr("Bilgisayar uykudaysa uyandır"))
        self.next, self.note = muted(""), muted("")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)
        layout.addWidget(self.enabled)
        for label, field in ((tr("Test veya set"), self.target), (tr("Ad"), self.name), (tr("Tekrar"), self.repeat), (tr("Günler"), self.days),
                             (tr("Tarih"), self.date), (tr("Saat"), self.time)):
            caption = muted(label)
            caption.setBuddy(field)
            field.setAccessibleName(label)
            holder = self.holders[field] = QWidget()
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 6, 0, 0)
            column.setSpacing(4)
            column.addWidget(caption)
            column.addWidget(field)
            layout.addWidget(holder)
        layout.addWidget(self.next)
        layout.addSpacing(8)
        layout.addWidget(line())
        layout.addSpacing(8)
        layout.addWidget(heading(tr("Nasıl çalışsın?")))
        layout.addWidget(self.hidden)
        layout.addWidget(self.windows)
        inner = QHBoxLayout()
        inner.setContentsMargins(scaled(26), 0, 0, 0)
        inner.addWidget(self.wake)
        layout.addLayout(inner)
        for label in (self.next, self.note):
            label.setWordWrap(True)
        layout.addSpacing(4)
        layout.addWidget(self.note)
        layout.addStretch()
        self.controls = (self.target, self.name, self.repeat, self.date, self.time, self.enabled, self.hidden, self.windows, self.wake, *self.checks)
        self.repeat.currentIndexChanged.connect(self.changed_repeat)
        self.target.currentIndexChanged.connect(self.changed)
        self.name.textEdited.connect(self.changed)
        self.time.timeChanged.connect(self.changed)
        self.date.dateChanged.connect(self.changed)
        for control in self.controls[5:]:
            control.toggled.connect(self.changed)

    def load(self, plan, known):
        blocked = [QSignalBlocker(control) for control in self.controls]
        self.plan, days = plan, sorted(plan["days"])
        self.target.clear()
        for relative, name in known.items():
            self.target.addItem(name, relative)
        if plan["target"] not in known:
            self.target.addItem(MISSING, plan["target"])
        self.target.setCurrentIndex(self.target.findData(plan["target"]))
        self.name.setText("" if plan["name"] == self.target.currentText() else plan["name"])
        kind = "once" if plan["date"] else "every" if days == schedules.EVERY else "weekdays" if days == schedules.WEEKDAYS else "days"
        self.repeat.setCurrentIndex(self.repeat.findData(kind))
        self.time.setTime(QTime.fromString(plan["time"], "HH:mm"))
        self.date.setDate(QDate.fromString(plan["date"], "yyyy-MM-dd") if plan["date"] else QDate.currentDate())
        for index, check in enumerate(self.checks):
            check.setChecked(index in days)
        for control, key in ((self.enabled, "enabled"), (self.hidden, "hidden"), (self.windows, "windows"), (self.wake, "wake")):
            control.setChecked(plan[key])
        del blocked
        self.initial = self.result()
        self.show_fields()

    @property
    def touched(self):
        return self.result() != self.initial

    def changed(self, *_):
        self.show_fields()
        self.edited.emit()

    def changed_repeat(self, *_):
        if self.repeat.currentData() == "once" and self.past():
            with QSignalBlocker(self.date):
                self.date.setDate(QDate.currentDate().addDays(int(self.time.time() <= QTime.currentTime())))
        self.changed()

    def past(self):
        return QDateTime(self.date.date(), self.time.time()) <= QDateTime.currentDateTime()

    def problem(self):
        kind = self.repeat.currentData()
        if self.target.currentText() == MISSING:
            return tr("Bu test artık projede yok. Başka bir test veya set seç.")
        if kind == "once" and self.enabled.isChecked() and self.past():
            return tr("Bu tarih ve saat geçti. İleri bir zaman seç.")
        if kind == "days" and not any(check.isChecked() for check in self.checks):
            return tr("En az bir gün seç.")
        return ""

    def notes(self):
        windows = self.windows.isChecked()
        yield tr("Windows bu testi zamanı gelince kendisi başlatır. Bilgisayar açık ve Windows oturumun açık olmalı, ekran kilitli olabilir.") if windows else tr(
            "Zamanı geldiğinde Xtudio açık ve proje yüklü olmalı. Sonuçlar Koşum sayfasına düşer.")
        if not self.hidden.isChecked():
            yield tr("Tarayıcı görünür açılır. Ekran kilitliyse görsel arayan adımlar çalışmaz.")
        if windows and self.wake.isChecked():
            yield tr("Bilgisayar uykudaysa uyanır, tamamen kapalıysa açılmaz.") if windows_tasks.can_wake() else tr(
                "Windows’un güç ayarlarında uyandırma zamanlayıcıları kapalı. Güç Seçenekleri, Uyku bölümünden açmazsan bilgisayar uyanmaz.")

    def show_fields(self):
        kind, problem = self.repeat.currentData(), self.problem()
        for field, shown in ((self.days, kind == "days"), (self.date, kind == "once")):
            self.holders[field].setVisible(shown)
        self.wake.setEnabled(self.windows.isChecked())
        following = schedules.upcoming(self.result(), dt.datetime.now())
        self.next.setText(problem or (tr("Sıradaki çalışma: {}", following.strftime("%d.%m.%Y %H:%M")) if following else tr("Durduruldu, kendiliğinden çalışmaz.")))
        set_flag(self.next, "error", bool(problem))
        self.note.setText("\n".join(self.notes()))

    def result(self):
        kind = self.repeat.currentData()
        days = {"every": schedules.EVERY, "weekdays": schedules.WEEKDAYS}.get(kind) or [index for index, check in enumerate(self.checks) if check.isChecked()]
        return {**self.plan, "target": self.target.currentData(), "name": self.name.text().strip() or self.target.currentText(), "days": days or schedules.EVERY,
                "date": self.date.date().toString("yyyy-MM-dd") if kind == "once" else "", "time": self.time.time().toString("HH:mm"), "enabled": self.enabled.isChecked(),
                "hidden": self.hidden.isChecked(), "windows": self.windows.isChecked(), "wake": self.wake.isChecked() and self.windows.isChecked()}


class ScheduleEditor(Editor):
    def __init__(self, studio):
        super().__init__(studio.project, SCHEDULES)
        self.studio, self.data = studio, {"name": tr("Zamanlı testler")}
        self.plans, self.draft, self.current, self.busy = [], None, "", False
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.split = Splitter()
        self.layout.addWidget(self.split)
        self.split.addWidget(self.build_list())
        self.split.addWidget(self.build_panel())
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([780, 390])
        studio.test_list.refreshed.connect(self.reread)
        self.reread()

    def build_list(self):
        middle = QFrame()
        middle.setProperty("panel", True)
        content = QVBoxLayout(middle)
        content.setContentsMargins(1, 1, 1, 1)
        content.setSpacing(0)
        row = QHBoxLayout()
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(8)
        title = heading(self.data["name"])
        title.setObjectName("caseTitle")
        self.count = muted("")
        self.delete_btn = glyph_button("trash", tr("Seçili zamanlamayı sil"), self.remove)
        self.delete_btn.setProperty("tool", True)
        self.new_btn = button(tr("Yeni zamanlama"), lambda: self.start_new(), outline=True, glyph="add")
        row.addWidget(title)
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(self.delete_btn)
        row.addWidget(self.new_btn)
        content.addLayout(row)
        content.addWidget(line())
        self.table = StepTable([tr("Test veya set"), tr("Ne zaman"), tr("Son sonuç")], (0, 0, badge_width({look[0] for look in RESULTS.values()})), lines=2)
        self.table.locked, self.table.stoppable, self.table.gutter = True, False, 14
        self.table.setAccessibleName(self.data["name"])
        self.table.itemSelectionChanged.connect(self.row_changed)
        self.table.removal.connect(self.remove)
        content.addWidget(self.table, 1)
        self.blank = muted(tr("Henüz zamanlama yok. Örneğin bütün testlerini her gece 02:00’de çalıştırabilirsin."))
        self.blank.setWordWrap(True)
        self.blank.setContentsMargins(24, 24, 24, 24)
        self.blank.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        content.addWidget(self.blank, 1)
        return middle

    def build_panel(self):
        self.panel = QFrame()
        self.panel.setProperty("panel", True)
        self.panel.setMinimumWidth(scaled(300))
        content = QVBoxLayout(self.panel)
        content.setContentsMargins(1, 1, 1, 1)
        content.setSpacing(0)
        self.title = heading("")
        self.title.setContentsMargins(16, 14, 16, 14)
        content.addWidget(self.title)
        content.addWidget(line())
        self.form = PlanForm()
        self.form.edited.connect(self.show_saving)
        content.addWidget(scroll_area(self.form), 1)
        self.save_bar = QWidget()
        saving = QVBoxLayout(self.save_bar)
        saving.setContentsMargins(0, 0, 0, 0)
        saving.setSpacing(0)
        saving.addWidget(line())
        inside = QVBoxLayout()
        inside.setContentsMargins(16, 12, 16, 14)
        inside.setSpacing(8)
        inside.addWidget(muted(tr("Değişiklik henüz kaydedilmedi")))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.save_btn = button(tr("Kaydet"), self.store, primary=True, glyph="check")
        self.discard_btn = button(tr("Geri al"), self.discard)
        row.addWidget(self.save_btn, 1)
        row.addWidget(self.discard_btn)
        inside.addLayout(row)
        saving.addLayout(inside)
        content.addWidget(self.save_bar)
        return self.panel

    def resizeEvent(self, event):
        super().resizeEvent(event)
        way = Qt.Orientation.Vertical if self.width() < scaled(760) else Qt.Orientation.Horizontal
        if way != self.split.orientation():
            self.split.setOrientation(way)
            self.count.setVisible(way == Qt.Orientation.Horizontal)
            self.split.setSizes([self.height() // 3, self.height() * 2 // 3] if way == Qt.Orientation.Vertical else [780, 390])
            QTimer.singleShot(0, self.table, lambda: self.table.scrollTo(self.table.currentIndex()))

    def hideEvent(self, event):
        super().hideEvent(event)
        if not event.spontaneous():
            QTimer.singleShot(0, self, self.leave)

    def leave(self):
        if not self.isVisible() and self.studio.project is self.project:
            self.commit()

    def listed(self):
        return [*self.plans, *([self.draft] if self.draft else [])]

    def plan(self):
        return next((plan for plan in self.listed() if plan["id"] == self.current), None)

    def reread(self):
        if self.busy or self.studio.project is not self.project:
            return
        self.plans = schedules.load(self.project)
        keep = self.plan() is not None and self.form.touched
        self.show_rows()
        if not keep:
            self.load()

    def show_rows(self):
        last, known, rows = schedules.outcomes(self.project), targets(self.project), []
        active = self.studio.scheduler.current(self.project)
        plans = self.listed()
        if plans and not self.plan():
            self.current = plans[0]["id"]
        for plan in plans:
            outcome = last.get(plan["id"], {})
            status = "RUNNING" if plan["id"] == active else outcome.get("status")
            label, glyph, color, _, _, background = RESULTS.get(status, RESULTS[""])
            subject, on = known.get(plan["target"], MISSING), plan["enabled"]
            place = tr("Henüz kaydedilmedi") if plan is self.draft else tr("Durduruldu") if not on else tr("Windows başlatır") if plan["windows"] else tr("Xtudio açıkken")
            rows.append(((Cell(plan["name"] or subject, "calendar" if on else "pause", color="text" if on else "muted", strong=True, tone="focus" if on else "faint",
                               sub=subject if plan["name"] not in {"", subject} else ""),
                          Cell(f"{plan['time']}  ·  {schedules.days_of(plan)}", color="text" if on else "muted", sub=place), Cell(label, glyph, color, badge=background) if status else Cell("")), None))
        with QSignalBlocker(self.table):
            self.table.set_rows(rows, next((row for row, plan in enumerate(plans) if plan["id"] == self.current), -1))
        self.table.setVisible(bool(rows))
        self.blank.setVisible(not rows)
        self.panel.setVisible(bool(rows))
        self.count.setText(tr("{} zamanlama", len(self.plans)) if self.plans else "")
        self.delete_btn.setVisible(bool(rows))
        self.new_btn.setEnabled(bool(known) and not self.draft)

    def load(self):
        plan = self.plan()
        self.relative = f"{SCHEDULES}/{plan['id']}" if plan else SCHEDULES
        if plan:
            self.form.load(plan, targets(self.project))
            self.title.setText(tr("Yeni zamanlama") if plan is self.draft else tr("Zamanlama ayarları"))
            self.discard_btn.setText(tr("Vazgeç") if plan is self.draft else tr("Geri al"))
        self.show_saving()
        if self.studio.current_editor() is self:
            self.studio.test_list.select(self.relative)

    def show_saving(self):
        self.save_bar.setVisible(self.plan() is not None and (self.plan() is self.draft or self.form.touched))
        self.save_btn.setEnabled(not self.form.problem())
        self.changed.emit()

    def row_changed(self):
        rows, plans = self.table.rows(), self.listed()
        if rows and rows[0] < len(plans):
            self.choose(plans[rows[0]]["id"])

    def choose(self, identifier):
        if identifier != self.current:
            if self.commit() and any(plan["id"] == identifier for plan in self.plans):
                self.current = identifier
                self.load()
            self.show_rows()
        self.studio.test_list.select(self.relative)

    def start_new(self, target=""):
        known = targets(self.project)
        if known and self.commit():
            self.draft = schedules.fresh(target if target in known else next(iter(known)))
            self.current = self.draft["id"]
            self.show_rows()
            self.load()

    def commit(self):
        plan = self.plan()
        if plan is None or not self.form.touched:
            return self.draft is None or self.discard()
        if problem := self.form.problem():
            self.studio.footer.message(tr("“{}” zamanlaması kaydedilmedi. {}", plan["name"] or self.form.result()["name"], problem), 8000, True)
            return self.discard()
        return self.store()

    def store(self, *_):
        plan, draft = self.form.result(), self.plan() is self.draft
        if self.form.problem():
            return False
        self.busy = True
        try:
            saved = store_plan(self.studio, self.plans, plan, None if draft else self.plan())
        finally:
            self.busy = False
        if saved is None:
            return False
        if draft:
            self.draft = None
        self.form.initial = plan
        self.reread()
        self.studio.footer.message(tr("Zamanlandı: {} · {}", plan["name"], schedules.spoken(plan)) if draft else tr("Kaydedildi: ") + plan["name"], 12000,
                                   place=lambda: self.studio.open_schedules(plan=plan["id"]))
        return True

    def discard(self, *_):
        if self.plan() is self.draft:
            self.draft = None
        self.show_rows()
        self.load()
        return True

    def remove(self):
        plan = self.plan()
        if plan is None:
            return
        if plan is self.draft:
            self.discard()
        elif remove_plan(self.studio, plan):
            self.studio.footer.message(tr("Zamanlama silindi: {}", plan["name"]))

    def run_now(self):
        if self.commit() and self.plan() and not self.studio.scheduler.current(self.project):
            self.studio.scheduler.start(self.plan())
