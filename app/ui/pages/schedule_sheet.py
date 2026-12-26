import copy
import datetime as dt

from PySide6.QtCore import QDate, QDateTime, QTime
from PySide6.QtWidgets import QCheckBox, QDateEdit, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QTimeEdit, QWidget

from app.browser.browser_session import run_options
from app.language import tr
from app.projects import schedules, windows_tasks
from app.ui.components.placement import explain_with
from app.ui.components.sheet import Sheet, ask, text_label
from app.ui.components.theme import scaled
from app.ui.components.widgets import button, combo, heading, muted
from app.ui.objects.object_panel import line
from app.ui.pages.browser_preferences import browser_session_options
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS

REPEATS = ((tr("Her gün"), "every"), (tr("Hafta içi her gün"), "weekdays"), (tr("Seçtiğim günlerde"), "days"), (tr("Bir kez"), "once"))

SHORT_DAYS = (tr("Pt"), tr("Sa"), tr("Ça"), tr("Pe"), tr("Cu"), tr("Ct"), tr("Pz"))


def targets(project):
    found = [(relative, tr("Set: {}", data["name"])) for relative, data in project.catalog("test_suites")]
    return found + [(relative, data["name"]) for relative, data in project.catalog("test_cases")]


def store_plan(studio, plans, plan, former=None):
    project = studio.project
    plan = {**plan, "session": {**browser_session_options(studio, "test"), "keep_open": "", "connect": "own"}, "options": run_options(studio.settings)}

    def write():
        if former and former["windows"] and (not plan["windows"] or not plan["enabled"] or windows_tasks.task_name(former) != windows_tasks.task_name(plan)):
            windows_tasks.unregister(former)
        if plan["windows"] and plan["enabled"]:
            windows_tasks.register(project, plan)
        found = [plan if item["id"] == plan["id"] else item for item in plans] + ([] if former else [plan])
        schedules.save(project, found)
        return found

    plans = studio.call(write)
    studio.test_list.refresh()
    return plans


def edit_plan(studio, plan, parent=None):
    sheet = PlanSheet(parent or studio, studio.project, copy.deepcopy(plan), False)
    return bool(sheet.exec() and store_plan(studio, schedules.load(studio.project), sheet.result_plan(), plan))


def switch_plan(studio, plan, parent=None):
    return bool(store_plan(studio, schedules.load(studio.project), {**plan, "enabled": not plan["enabled"]}, plan))


def remove_plan(studio, plan, parent=None):
    if not ask(parent or studio, tr("Zamanlamayı sil"), tr("“{}” zamanlaması silinsin mi? Testin kendisi ve eski sonuçları kalır.", plan["name"]), tr("Sil"), tr("Vazgeç"), danger=True):
        return False

    def write():
        if plan["windows"]:
            windows_tasks.unregister(plan)
        schedules.save(studio.project, [item for item in schedules.load(studio.project) if item["id"] != plan["id"]])

    studio.call(write)
    studio.test_list.refresh()
    return True


def schedule_one(studio, target=""):
    sheet = PlanSheet(studio, studio.project, schedules.fresh(target), True)
    if not sheet.exec():
        return
    plan = sheet.result_plan()
    if store_plan(studio, schedules.load(studio.project), plan):
        studio.footer.message(tr("Zamanlandı: {} · {}", plan["name"], schedules.spoken(plan)), 12000, place=lambda: ScheduleSheet(studio).exec())


class PlanSheet(Sheet):
    def __init__(self, parent, project, plan, new):
        super().__init__(parent, tr("Yeni zamanlama") if new else tr("Zamanlamayı düzenle"), 520)
        self.plan = plan
        self.target = combo()
        for relative, name in targets(project):
            self.target.addItem(name, relative)
        self.target.setCurrentIndex(max(0, self.target.findData(plan["target"])))
        self.name = QLineEdit(plan["name"])
        self.name.setPlaceholderText(tr("Boş bırakırsan testin adı kullanılır"))
        self.repeat = combo()
        for label, value in REPEATS:
            self.repeat.addItem(label, value)
        days = sorted(plan["days"])
        chosen = "once" if plan["date"] else "every" if days == schedules.EVERY else "weekdays" if days == schedules.WEEKDAYS else "days"
        self.repeat.setCurrentIndex(self.repeat.findData(chosen))
        self.time = QTimeEdit(QTime.fromString(plan["time"], "HH:mm"))
        self.time.setDisplayFormat("HH:mm")
        self.date = QDateEdit(QDate.fromString(plan["date"], "yyyy-MM-dd") if plan["date"] else QDate.currentDate())
        self.date.setDisplayFormat("dd.MM.yyyy")
        self.days, day_row = QWidget(), QHBoxLayout()
        self.days.setLayout(day_row)
        day_row.setContentsMargins(0, 0, 0, 0)
        day_row.setSpacing(4)
        self.checks = []
        for index, name in enumerate(schedules.DAYS):
            check = button(SHORT_DAYS[index], lambda: None)
            check.setCheckable(True)
            check.setChecked(index in plan["days"])
            check.setProperty("day", True)
            check.setAutoDefault(False)
            check.setToolTip(name)
            check.setAccessibleName(name)
            self.checks.append(check)
            day_row.addWidget(check, 1)
        when, clock = QWidget(), QHBoxLayout()
        when.setLayout(clock)
        clock.setContentsMargins(0, 0, 0, 0)
        clock.setSpacing(8)
        clock.addWidget(self.date, 3)
        clock.addWidget(self.time, 2)
        self.date.setAccessibleName(tr("Tarih"))
        self.time.setAccessibleName(tr("Saat"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnMinimumWidth(0, scaled(110))
        grid.setColumnStretch(1, 1)
        self.captions = {}
        for row, (key, label, field) in enumerate((("target", tr("Test veya set"), self.target), ("name", tr("Ad"), self.name), ("repeat", tr("Tekrar"), self.repeat),
                                                   ("days", tr("Günler"), self.days), ("when", tr("Saat"), when))):
            caption = self.captions[key] = QLabel(label)
            caption.setBuddy(self.time if key == "when" else field)
            if key not in {"days", "when"}:
                field.setAccessibleName(label)
            grid.addWidget(caption, row, 0)
            grid.addWidget(field, row, 1)
        self.body.addLayout(grid)
        self.body.addSpacing(4)
        self.body.addWidget(line())
        self.body.addSpacing(2)
        self.body.addWidget(heading(tr("Nasıl çalışsın?")))
        self.hidden = QCheckBox(tr("Tarayıcıyı göstermeden çalıştır"))
        self.hidden.setChecked(plan["hidden"])
        explain_with(self.hidden, tr("Ekranı ve fareyi meşgul etmez. Görsel arayan veya Windows programı kullanan testlerde kapat."))
        self.windows = QCheckBox(tr("Xtudio kapalıyken de çalıştır"))
        self.windows.setChecked(plan["windows"])
        explain_with(self.windows, tr("Bu zamanlama Windows Görev Zamanlayıcı’ya eklenir. Bilgisayar açık ve Windows oturumun açık olmalı."))
        self.wake = QCheckBox(tr("Bilgisayar uykudaysa uyandır"))
        self.wake.setChecked(plan["wake"])
        inner = QHBoxLayout()
        inner.setContentsMargins(scaled(26), 0, 0, 0)
        inner.addWidget(self.wake)
        self.body.addWidget(self.hidden)
        self.body.addWidget(self.windows)
        self.body.addLayout(inner)
        self.note = text_label("")
        self.note.setProperty("muted", True)
        self.body.addWidget(self.note)
        self.save_btn = button(tr("Kaydet"), self.accept, primary=True)
        self.save_btn.setDefault(True)
        self.buttons(button(tr("Vazgeç"), self.reject), self.save_btn)
        self.repeat.currentIndexChanged.connect(self.changed_repeat)
        self.time.timeChanged.connect(self.show_fields)
        self.date.dateChanged.connect(self.show_fields)
        for control in (self.hidden, self.windows, self.wake, *self.checks):
            control.toggled.connect(self.show_fields)
        self.show_fields()

    def changed_repeat(self, *_):
        if self.repeat.currentData() == "once" and self.past():
            self.date.setDate(QDate.currentDate().addDays(int(self.time.time() <= QTime.currentTime())))
        self.show_fields()

    def past(self):
        return QDateTime(self.date.date(), self.time.time()) <= QDateTime.currentDateTime()

    def told(self, kind):
        if kind == "once" and self.past():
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

    def show_fields(self, *_):
        kind = self.repeat.currentData()
        self.days.setVisible(kind == "days")
        self.captions["days"].setVisible(kind == "days")
        self.date.setVisible(kind == "once")
        self.captions["when"].setText(tr("Tarih ve saat") if kind == "once" else tr("Saat"))
        self.wake.setEnabled(self.windows.isChecked())
        problem = self.told(kind)
        self.save_btn.setEnabled(not problem)
        self.note.setText(problem or "\n".join(self.notes()))
        if self.isVisible():
            self.fit()

    def result_plan(self):
        kind = self.repeat.currentData()
        days = {"every": schedules.EVERY, "weekdays": schedules.WEEKDAYS}.get(kind) or [index for index, check in enumerate(self.checks) if check.isChecked()]
        return {**self.plan, "target": self.target.currentData(), "name": self.name.text().strip() or self.target.currentText(), "days": days or schedules.EVERY,
                "date": self.date.date().toString("yyyy-MM-dd") if kind == "once" else "", "time": self.time.time().toString("HH:mm"),
                "hidden": self.hidden.isChecked(), "windows": self.windows.isChecked(), "wake": self.wake.isChecked() and self.windows.isChecked()}


class ScheduleSheet(Sheet):
    def __init__(self, studio):
        super().__init__(studio, tr("Zamanlanmış koşular"), 860, 460)
        self.studio, self.project = studio, studio.project
        self.plans = schedules.load(self.project)
        self.body.addWidget(text_label(tr("Testlerin ve test setlerin belirlediğin saatte kendiliğinden çalışır. Sonuçlar Koşum sayfasında “zamanlanmış” diye görünür.")))
        self.table = StepTable([tr("Zamanlama"), tr("Ne zaman"), tr("Sıradaki"), tr("Son sonuç")], (0, 0, 150, badge_width({look[0] for look in RESULTS.values()})), lines=2)
        self.table.locked, self.table.gutter = True, 14
        self.table.setAccessibleName(tr("Zamanlanmış koşular"))
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit())
        self.table.removal.connect(self.remove)
        self.table.setMinimumHeight(scaled(200))
        self.body.addWidget(self.table, 1)
        self.blank = muted(tr("Henüz zamanlama yok. Örneğin bütün testlerini her gece 02:00’de çalıştırabilirsin."))
        self.blank.setWordWrap(True)
        self.body.addWidget(self.blank)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.new_btn = button(tr("Yeni zamanlama"), self.create, primary=True, glyph="add")
        self.edit_btn = button(tr("Düzenle"), self.edit, glyph="pen")
        self.switch_btn = button(tr("Durdur"), self.switch)
        self.now_btn = button(tr("Şimdi çalıştır"), self.run_now, glyph="run")
        self.delete_btn = button(tr("Sil"), self.remove, glyph="trash")
        for control in (self.new_btn, self.edit_btn, self.switch_btn, self.now_btn, self.delete_btn):
            control.setAutoDefault(False)
            row.addWidget(control)
        row.addStretch()
        self.body.addLayout(row)
        self.refresh()

    def refresh(self, current=0):
        now, last, rows = dt.datetime.now(), schedules.outcomes(self.project), []
        known = dict(targets(self.project))
        for plan in self.plans:
            following, outcome = schedules.upcoming(plan, now), last.get(plan["id"], {})
            label, glyph, color, _, _, background = RESULTS.get(outcome.get("status"), RESULTS[""])
            place = tr("Windows başlatır") if plan["windows"] else tr("Xtudio açıkken")
            rows.append(((Cell(plan["name"], "calendar", strong=True, tone="focus" if plan["enabled"] else "faint", sub=known.get(plan["target"], tr("Test artık projede yok")), dim=not plan["enabled"]),
                          Cell(schedules.spoken(plan), sub=place, dim=not plan["enabled"]),
                          Cell(following.strftime("%d.%m.%Y %H:%M") if following else tr("Durduruldu") if not plan["enabled"] else "—", color="muted"),
                          Cell(label, glyph, color, badge=background) if outcome else Cell("")), None))
        self.table.set_rows(rows, min(current, len(rows) - 1))
        self.table.setVisible(bool(rows))
        self.blank.setVisible(not rows)
        self.update_buttons()

    def chosen(self):
        rows = self.table.rows()
        return rows[0] if rows and rows[0] < len(self.plans) else None

    def update_buttons(self):
        row = self.chosen()
        for control in (self.edit_btn, self.switch_btn, self.now_btn, self.delete_btn):
            control.setEnabled(row is not None)
        self.new_btn.setEnabled(bool(targets(self.project)))
        self.switch_btn.setText(tr("Durdur") if row is None or self.plans[row]["enabled"] else tr("Sürdür"))

    def reread(self, row):
        self.plans = schedules.load(self.project)
        self.refresh(max(0, min(row, len(self.plans) - 1)))

    def act(self, change):
        row = self.chosen()
        if row is not None and change(self.studio, self.plans[row], self):
            self.reread(row)

    def create(self):
        sheet = PlanSheet(self, self.project, schedules.fresh(), True)
        if sheet.exec():
            store_plan(self.studio, self.plans, sheet.result_plan())
            self.reread(len(self.plans))

    def edit(self):
        self.act(edit_plan)

    def switch(self):
        self.act(switch_plan)

    def run_now(self):
        row = self.chosen()
        if row is not None:
            self.studio.scheduler.start(self.plans[row])
            self.accept()

    def remove(self):
        self.act(remove_plan)
