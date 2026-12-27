from PySide6.QtWidgets import QVBoxLayout, QWidget

from automation.errors import difference
from automation.messages import explain
from app.language import tr
from app.projects.run_history import FAILED
from app.ui.components.film_view import film_choice
from app.ui.components.picture_view import show_image
from app.ui.components.theme import scaled
from app.ui.components.widgets import muted
from app.ui.steps.result_sheet import found_values, page_info, show_result, told
from app.ui.steps.result_strip import ResultStrip
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS, decimal, opinion_note, shown_status


def duration(value):
    whole = round(float(value))
    return tr("{} dk {} sn", *divmod(whole, 60)) if whole >= 60 else tr("{} sn", decimal(round(float(value), 1)))


def result_badge(status):
    label, glyph, color, _, _, background = RESULTS.get(status, RESULTS[""])
    return Cell(label, glyph, color, badge=background)


def step_shot(project, step):
    path = project.path(step["screenshot"]) if step.get("screenshot") else None
    return str(path) if path and path.is_file() else ""


def step_row(project, step, level=0):
    note = explain(step["message"]) if step.get("message") and step["status"] != "SKIP" else ""
    if not note and step["status"] == "FAIL":
        note = difference(step.get("expected"), step.get("actual"))
    said = ((note, "error" if step["status"] in FAILED else "text"),) if note else opinion_note(step)
    level += step.get("level") or 0
    cells = (Cell(step.get("index") or "", level=level), Cell(step["description"], strong=bool(note), level=level), result_badge(shown_status(step)),
             Cell(duration(step["duration"]) if step.get("duration") is not None else ""), Cell("", picture=step_shot(project, step)))
    return cells, said


def show_step(parent, project, step, test, **options):
    return show_result(parent, step["description"], shown_status(step), number=step.get("index") or "", message=step.get("message") or "", values=found_values(step),
                test=test, seconds=step.get("duration"), info=page_info(step), **told(step, project), shot=step_shot(project, step), **options)


def trace_table():
    table = StepTable([tr("Sıra"), tr("Adım"), tr("Sonuç"), tr("Süre"), tr("Görüntü")], (84, 0, badge_width({look[0] for look in RESULTS.values()}), 86, 110))
    table.locked = table.inspectable = True
    table.setDragEnabled(False)
    table.setAccessibleName(tr("Çalışan adımlar"))
    return table


class StepTrace(QWidget):
    def __init__(self, project, name):
        super().__init__()
        self.project, self.name, self.steps, self.film = project, name, {}, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.table = trace_table()
        self.table.inspected.connect(self.inspect)
        self.table.opened.connect(self.open_shot)
        self.blank = muted(tr("Test çalışınca her satırın sonucu burada sırayla görünür."))
        self.blank.setContentsMargins(scaled(18), scaled(14), scaled(18), scaled(14))
        layout.addWidget(self.blank)
        layout.addWidget(self.table, 1)
        layout.addStretch()
        layout.addWidget(ResultStrip(self.table))
        self.show_steps()

    def clear(self):
        self.steps = {}
        self.show_steps()

    def mark(self, event):
        self.steps[event.get("id")] = event
        self.show_steps(len(self.steps) - 1)

    def load(self, results):
        self.steps = dict(sorted(results.items(), key=lambda item: item[1].get("index") or 0))
        failed = next((row for row, step in enumerate(self.listed()) if step["status"] in FAILED), 0)
        self.show_steps(failed)

    def listed(self):
        return list(self.steps.values())

    def counts(self):
        statuses = [step["status"] for step in self.steps.values()]
        return len(statuses), statuses.count("PASS"), sum(status in FAILED for status in statuses)

    def show_steps(self, current=0):
        steps = self.listed()
        self.blank.setVisible(not steps)
        self.table.setVisible(bool(steps))
        self.table.set_rows([step_row(self.project, step) for step in steps], current if steps else -1)
        self.table.setColumnHidden(4, not any(step.get("screenshot") for step in steps))
        if steps:
            self.table.scrollToItem(self.table.item(current, 0))

    def inspect(self, row):
        step = self.listed()[row]
        if show_step(self, self.project, step, self.name(), actions=film_choice(self, self.project, self.film, self.name(), step)):
            self.show_steps(row)

    def open_shot(self, row):
        step = self.listed()[row]
        if path := step_shot(self.project, step):
            show_image(self, path, tr("{}. adımın ekran görüntüsü", step.get("index") or row + 1))
