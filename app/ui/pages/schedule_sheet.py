import copy
import datetime as dt

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import QCheckBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QTimeEdit, QWidget

from app.browser.browser_session import run_options
from app.language import tr
from app.projects import schedules, windows_tasks
from app.ui.components.placement import explain_with
from app.ui.components.sheet import Sheet, ask, text_label
from app.ui.components.theme import scaled
from app.ui.components.widgets import button, combo, muted
from app.ui.pages.browser_preferences import browser_session_options
from app.ui.steps.operation_form import FlowLayout
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS

REPEATS = ((tr("Her gün"), "every"), (tr("Hafta içi her gün"), "weekdays"), (tr("Seçtiğim günlerde"), "days"), (tr("Bir kez"), "once"))


def targets(project):
    found = [(relative, tr("Set: {}", data["name"])) for relative, data in project.catalog("test_suites")]
    return found + [(relative, data["name"]) for relative, data in project.catalog("test_cases")]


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
        for label, field in ((tr("Çalışacak test veya set"), self.target), (tr("Ad"), self.name), (tr("Ne sıklıkla"), self.repeat),
                             (tr("Tarih"), self.date), (tr("Saat"), self.time)):
            row, caption = QHBoxLayout(), QLabel(label)
            caption.setBuddy(field)
            field.setAccessibleName(label)
            row.addWidget(caption, 2)
            row.addWidget(field, 3)
            self.body.addLayout(row)
            if field is self.date:
                self.date_caption = caption
        self.days, flow = QWidget(), FlowLayout()
        self.days.setLayout(flow)
        self.checks = []
        for index, name in enumerate(schedules.DAYS):
            check = QCheckBox(name)
            check.setChecked(index in plan["days"])
            self.checks.append(check)
            flow.addWidget(check)
        self.body.addWidget(self.days)
        self.hidden = QCheckBox(tr("Tarayıcıyı göstermeden çalıştır"))
        self.hidden.setChecked(plan["hidden"])
        explain_with(self.hidden, tr("Ekranı ve fareyi meşgul etmez. Görsel arayan veya Windows programı kullanan testlerde kapat."))
        self.windows = QCheckBox(tr("Xtudio kapalıyken de çalıştır"))
        self.windows.setChecked(plan["windows"])
        explain_with(self.windows, tr("Bu zamanlama Windows Görev Zamanlayıcı’ya eklenir. Bilgisayar açık ve Windows oturumun açık olmalı."))
        self.wake = QCheckBox(tr("Bilgisayar uykudaysa uyandır"))
        self.wake.setChecked(plan["wake"])
        for control in (self.hidden, self.windows, self.wake):
            self.body.addWidget(control)
        self.note = text_label("")
        self.note.setProperty("muted", True)
        self.body.addWidget(self.note)
        done = button(tr("Kaydet"), self.accept, primary=True)
        done.setDefault(True)
        self.buttons(button(tr("Vazgeç"), self.reject), done)
        self.repeat.currentIndexChanged.connect(self.show_fields)
        self.windows.toggled.connect(self.show_fields)
        self.show_fields()

    def show_fields(self, *_):
        kind = self.repeat.currentData()
        self.days.setVisible(kind == "days")
        self.date.setVisible(kind == "once")
        self.date_caption.setVisible(kind == "once")
        self.wake.setEnabled(self.windows.isChecked())
        self.note.setText(tr("Windows bu testi zamanı gelince kendisi başlatır.") if self.windows.isChecked() else
                          tr("Zamanı geldiğinde Xtudio açık ve proje yüklü olmalı. Sonuçlar Koşum sayfasına düşer."))
        self.adjustSize()

    def result_plan(self):
        kind = self.repeat.currentData()
        days = {"every": schedules.EVERY, "weekdays": schedules.WEEKDAYS}.get(kind) or [index for index, check in enumerate(self.checks) if check.isChecked()]
        return {**self.plan, "target": self.target.currentData(), "name": self.name.text().strip() or self.target.currentText(), "days": days or schedules.EVERY,
                "date": self.date.date().toString("yyyy-MM-dd") if kind == "once" else "", "time": self.time.time().toString("HH:mm"),
                "hidden": self.hidden.isChecked(), "windows": self.windows.isChecked(), "wake": self.wake.isChecked() and self.windows.isChecked()}


class ScheduleSheet(Sheet):
    def __init__(self, studio, target=""):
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
        self.new_btn = button(tr("Yeni zamanlama"), lambda: self.create(), primary=True, glyph="add")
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

    def store(self, plan, former=None):
        plan = {**plan, "session": {**browser_session_options(self.studio, "test"), "keep_open": "", "connect": "own"}, "options": run_options(self.studio.settings)}

        def write():
            if former and former["windows"] and (not plan["windows"] or not plan["enabled"] or windows_tasks.task_name(former) != windows_tasks.task_name(plan)):
                windows_tasks.unregister(former)
            if plan["windows"] and plan["enabled"]:
                windows_tasks.register(self.project, plan)
            plans = [plan if item["id"] == plan["id"] else item for item in self.plans]
            plans += [] if former else [plan]
            schedules.save(self.project, plans)
            self.plans = plans
            return True

        done = self.studio.call(write)
        self.refresh(next((row for row, item in enumerate(self.plans) if item["id"] == plan["id"]), 0))
        return done

    def create(self, target=""):
        sheet = PlanSheet(self, self.project, schedules.fresh(target), True)
        if sheet.exec():
            self.store(sheet.result_plan())

    def edit(self):
        row = self.chosen()
        if row is not None:
            former = copy.deepcopy(self.plans[row])
            sheet = PlanSheet(self, self.project, copy.deepcopy(former), False)
            if sheet.exec():
                self.store(sheet.result_plan(), former)

    def switch(self):
        row = self.chosen()
        if row is not None:
            former = self.plans[row]
            self.store({**former, "enabled": not former["enabled"]}, former)

    def run_now(self):
        row = self.chosen()
        if row is not None:
            self.studio.scheduler.start(self.plans[row])
            self.accept()

    def remove(self):
        row = self.chosen()
        if row is None or not ask(self, tr("Zamanlamayı sil"), tr("“{}” zamanlaması silinsin mi? Testin kendisi ve eski sonuçları kalır.", self.plans[row]["name"]),
                                  tr("Sil"), tr("Vazgeç"), danger=True):
            return
        former = self.plans[row]

        def write():
            if former["windows"]:
                windows_tasks.unregister(former)
            plans = [plan for plan in self.plans if plan is not former]
            schedules.save(self.project, plans)
            self.plans = plans

        self.studio.call(write)
        self.refresh(max(0, row - 1))
