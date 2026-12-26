import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QWidget

from app.language import tr
from app.projects.image_links import image_key, lack
from app.projects.project import new_id, new_step
from automation.operations import free_operations, sections
from automation.steps import wait_params
from app.ui.steps.step_clipboard import can_paste, copy_steps, pasted_steps
from app.ui.components.picture_view import show_image
from app.ui.steps.result_sheet import show_result
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS, compared, decimal, kind, step_label, value_cell
from app.ui.components.widgets import Menu, button, glyph_button, heading, muted, set_flag

HEADERS = (tr("Sıra"), tr("Tür"), tr("Nesne veya sayfa"), tr("Ne yapılacak"), tr("Sonuç"), tr("Görüntü"))
WIDTHS = (70, 142, 0, 0, badge_width({look[0] for look in RESULTS.values()}), 92)
RESULT, SHOT = 4, 5
MARKS = {
    "breakpoint": (tr("Durak: test seçili adımdan sonra bekler, sen Devam et deyince sürer"), tr("Altına durak koy"), tr("Alttaki durağı kaldır")),
    "finish": (tr("Bitiş: test seçili adımdan sonra biter, kalan adımlar çalışmaz"), tr("Testi bu adımdan sonra bitir"), tr("Bitişi kaldır")),
}


def step_cells(step, index, names, project, status="", shot=""):
    label, glyph = kind(step)
    empty = not step.get("action")
    color, dim = "faint" if empty else "text", not step.get("enabled", True)
    lost = "warning" if image_key(step) and lack(project, step) else None
    return (Cell(index + 1, color="muted", dim=dim), Cell(label, glyph, "muted", dim=dim),
            Cell(names.object(step), lost, tone="next", color=color, strong=not empty, dim=dim), value_cell(step, names.value(step), project, color=color, dim=dim),
            Cell(*RESULTS[status]) if status and status != "NOT_RUN" else Cell(""), Cell("", picture=shot))


class StepCommands:
    def build_grid(self, name):
        self.grid = StepTable(HEADERS, WIDTHS)
        self.grid.setAccessibleName(name)
        self.grid.inspectable, self.grid.shot_column = True, SHOT
        self.grid.inspected.connect(self.show_step_result)
        self.grid.opened.connect(self.open_shot)
        self.grid.setSelectionMode(self.grid.SelectionMode.ExtendedSelection)
        self.grid.moved.connect(self.drag)
        self.grid.shifted.connect(self.move)
        self.grid.removal.connect(self.delete)
        self.grid.copied.connect(self.copy)
        self.grid.cut.connect(self.cut)
        self.grid.pasted.connect(self.paste)
        self.grid.mark_toggled.connect(lambda row: self.toggle_mark("breakpoint", row))
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.step_menu)
        return self.grid

    def build_bar(self, title):
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(15, 8, 10, 8)
        row.setSpacing(4)
        row.addWidget(heading(title))
        row.addSpacing(6)
        self.count = muted("")
        row.addWidget(self.count)
        row.addStretch()
        self.up_btn = glyph_button("up", tr("Yukarı taşı"), lambda: self.move(-1))
        self.down_btn = glyph_button("down", tr("Aşağı taşı"), lambda: self.move(1))
        self.delete_btn = glyph_button("trash", tr("Adımı sil"), self.delete)
        self.pause_btn, self.end_btn = (glyph_button(glyph, MARKS[key][0], lambda _=False, key=key: self.toggle_mark(key, self.mark_row()))
                                        for glyph, key in (("halt", "breakpoint"), ("flag", "finish")))
        for control in (self.pause_btn, self.end_btn, self.up_btn, self.down_btn, self.delete_btn):
            control.setProperty("tool", True)
            row.addWidget(control)
            if control is self.end_btn:
                row.addSpacing(8)
        row.addSpacing(8)
        self.add_btn = button(tr("Adım ekle"), lambda: self.add_step(), outline=True, glyph="add")
        self.add_btn.setToolTip(tr("Seçili adımın altına boş bir adım ekler. Ne yapacağını sağdaki panelden seçersin."))
        self.more_btn = glyph_button("expand", tr("Diğer ekleme seçenekleri"), self.open_add_menu)
        self.more_btn.setProperty("tool", True)
        row.addWidget(self.add_btn)
        row.addWidget(self.more_btn)
        return bar

    def update_bar(self):
        rows, free = self.grid.rows(), self.editable
        self.up_btn.setEnabled(free and bool(rows) and rows[0] > 0)
        self.down_btn.setEnabled(free and bool(rows) and rows[-1] < len(self.steps) - 1)
        self.delete_btn.setEnabled(free and bool(rows))
        for control, key in ((self.pause_btn, "breakpoint"), (self.end_btn, "finish")):
            marked = self.marked(key)
            control.setEnabled(self.can_mark(key))
            control.setToolTip(MARKS[key][2 if marked else 0])
            set_flag(control, "active", marked)
        self.add_btn.setEnabled(free)
        self.more_btn.setEnabled(free)
        self.count.setText(tr("{} adım", len(self.steps)) if self.steps else "")

    def step_form(self):
        return None

    def current_id(self):
        row = self.grid.currentRow()
        return self.steps[row]["id"] if 0 <= row < len(self.steps) else ""

    def reveal(self, identifier):
        row = next((index for index, step in enumerate(self.steps) if step["id"] == identifier), None)
        if row is None:
            return False
        self.grid.selectRow(row)
        self.grid.scrollToItem(self.grid.item(row, 0))
        self.grid.setFocus()
        return True

    def settle(self, drop=False):
        form = self.step_form()
        if form is None or not form.dirty:
            return True
        number, step = form.number, form.saved["id"]
        if form.save():
            self.notify(tr("{}. adımdaki değişiklik kaydedildi. Geri al düğmesiyle eski haline dönebilirsin.", number), step)
            return True
        self.notify(tr("{}. adımdaki değer eksik veya hatalı, bu yüzden kaydedilmedi.", number), step)
        if drop:
            form.discard()
        return drop

    def guarded(self):
        form = self.step_form()
        if form is None or not form.dirty:
            return False
        row, target = next((index for index, step in enumerate(self.steps) if step["id"] == form.saved["id"]), None), self.grid.currentRow()
        if row is None:
            form.discard()
            return False
        if row == target and row in self.grid.rows():
            return False
        self.grid.blockSignals(True)
        self.grid.selectRow(row)
        self.grid.blockSignals(False)
        QTimer.singleShot(0, self, lambda: self.leave(target))
        return True

    def leave(self, target):
        if self.settle():
            self.grid.selectRow(target)

    def drop_edits(self, rows):
        form = self.step_form()
        if form and form.dirty and form.saved["id"] in [self.steps[row]["id"] for row in rows]:
            form.discard()
        return self.settle()

    def insertion_row(self, above=False):
        rows = self.grid.rows()
        return len(self.steps) if not rows else rows[0] if above else rows[-1] + 1

    def add_step(self, above=False):
        self.insert_steps([new_step("")], self.insertion_row(above))

    def add_wait(self, above=False):
        self.insert_steps([new_step("runtime.wait", params=wait_params())], self.insertion_row(above))

    def add_note(self, above=False):
        self.insert_steps([new_step("comment", description=tr("Not"))], self.insertion_row(above))

    def duplicate(self):
        if not self.settle():
            return
        rows = self.grid.rows()
        self.insert_steps([{**copy.deepcopy(self.steps[row]), "id": new_id()} for row in rows])

    def copy(self):
        names, rows = self.step_names(), self.grid.rows()
        if rows and self.settle():
            copy_steps([self.steps[row] for row in rows],
                       [f"{row + 1}. {kind(self.steps[row])[0]}: {names.object(self.steps[row])}" for row in rows], self.step_project())
            self.notify(tr("{} adım kopyalandı. Taslağa veya bir teste yapıştırabilirsin.", len(rows)))

    def cut(self):
        if self.grid.rows() and self.editable and self.settle():
            self.copy()
            self.delete()

    def paste(self):
        self.insert_steps(pasted_steps(self.paste_project()))

    def move(self, direction):
        row = self.grid.currentRow()
        self.drag(row, row + direction)

    def toggle(self, key, row=None):
        row = self.grid.currentRow() if row is None else row
        if self.editable and 0 <= row < len(self.steps) and self.settle():
            self.replace_step(row, {**self.steps[row], key: not self.steps[row].get(key, key == "enabled")})

    def show_results_column(self):
        self.grid.setColumnHidden(RESULT, not self.results and all(step.get("enabled", True) for step in self.steps))
        self.grid.setColumnHidden(SHOT, not any(self.shot(step) for step in self.steps))

    def open_shot(self, row):
        if 0 <= row < len(self.steps) and (path := self.shot(self.steps[row])):
            show_image(self, path, tr("{}. adımın ekran görüntüsü", row + 1))

    def show_step_result(self, row):
        if not 0 <= row < len(self.steps):
            return
        step, names = self.steps[row], self.step_names()
        event = self.outcome(step)
        name = "  ·  ".join(part for part in dict.fromkeys((step_label(step), names.object(step))) if part)
        facts = tr("Süre: {} sn", decimal(round(event["duration"], 1))) if event.get("duration") is not None else ""
        show_result(self, name, event.get("status") or "", number=row + 1, message=event.get("message") or "",
                    values=compared(step, event), facts=facts, shot=self.shot(step))

    def result_commands(self):
        row = self.grid.currentRow()
        step = self.steps[row] if 0 <= row < len(self.steps) and self.grid.rows() else {}
        result = [(tr("Sonucun ayrıntısı"), lambda: self.show_step_result(row), True)] if step and self.outcome(step).get("status") else []
        return [*result, *([(tr("Ekran görüntüsünü aç"), lambda: self.open_shot(row), True)] if step and self.shot(step) else [])]

    def mark_row(self):
        rows = self.grid.rows()
        return rows[-1] + 1 if rows else 0

    def marked(self, key):
        return self.mark_row() in self.grid.marks(key)

    def can_mark(self, key):
        return self.editable and self.grid.markable(self.mark_row(), key)

    def toggle_mark(self, key, row):
        bar = self.grid.verticalScrollBar()
        place = bar.value()
        self.toggle(key, row - (key == "finish"))
        bar.setValue(place)

    def lacking(self):
        return [(index, text) for index, step in enumerate(self.steps) if (text := lack(self.step_project(), step))]

    def lack_note(self, step):
        text = lack(self.step_project(), step)
        return ((text, "warning"),) if text else None

    def fill_add_menu(self, menu, free=True):
        chosen = bool(self.grid.rows())
        entries = ((tr("Altına adım ekle") if chosen else tr("Adım ekle"), self.add_step, "add", False),
                   (tr("Üstüne adım ekle"), self.add_step, "up", True),
                   (tr("Altına bekleme ekle") if chosen else tr("Bekleme ekle"), self.add_wait, "clock", False),
                   (tr("Altına not ekle") if chosen else tr("Not ekle"), self.add_note, "text", False))
        for label, callback, glyph, above in entries:
            if chosen or not above:
                menu.addAction(self.action_icon(glyph), label, lambda callback=callback, above=above: callback(above)).setEnabled(free)
        return menu

    def add_action_menu(self, menu, free=True):
        branch = menu.addMenu(tr("Aksiyon ekle"))
        branch.setIcon(self.action_icon("run"))
        branch.setEnabled(free)
        self.fill_ready_menu(branch)
        return menu

    def add_operation(self, operation):
        try:
            action, params = operation.build(operation.defaults())
            ready = operation.target_kind == ""
        except ValueError:
            ready = False
        if ready:
            self.insert_steps([new_step(action, params=params)], self.insertion_row())
            return
        self.add_step()
        form = self.step_form()
        if form and form.step and not form.step.get("action"):
            form.choose(operation.name)

    def fill_ready_menu(self, menu):
        for _, title, glyph, items in sections(free_operations()):
            branch = menu.addMenu(title)
            branch.setIcon(self.action_icon(glyph))
            for operation in items:
                branch.addAction(operation.label, lambda operation=operation: self.add_operation(operation)).setToolTip(operation.description)

    @staticmethod
    def action_icon(glyph):
        from app.ui.components.theme import colors, icon
        return icon(glyph, colors()["muted"])

    def open_add_menu(self):
        menu = self.add_action_menu(self.fill_add_menu(Menu(parent=self)))
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def extra_commands(self):
        return ()

    def run_commands(self):
        return ()

    def step_menu(self, position):
        rows, free = self.grid.rows(), self.editable
        chosen, menu = bool(rows), Menu(parent=self)
        step = self.steps[rows[0]] if chosen else {}
        extra = [*self.extra_commands()]
        if chosen and self.grid.picture_of(rows[0]):
            extra.append((tr("Görseli büyüt"), lambda: self.grid.show_picture(rows[0]), True))
        for label, callback, enabled in extra:
            menu.addAction(label, callback).setEnabled(bool(enabled))
        if extra:
            menu.addSeparator()
        more = menu.addMenu(tr("Ekle"))
        more.setIcon(self.action_icon("add"))
        more.setEnabled(free)
        self.fill_add_menu(more, free)
        self.add_action_menu(menu, free)
        menu.addSeparator()
        for label, callback, enabled, *keys in (
                *self.run_commands(), (None, None, None),
                (tr("Kopyala"), self.copy, chosen, "Ctrl+C"), (tr("Kes"), self.cut, chosen and free, "Ctrl+X"),
                (tr("Yapıştır"), self.paste, free and can_paste(), "Ctrl+V"), (tr("Çoğalt"), self.duplicate, chosen and free),
                (None, None, None),
                (tr("Adımı etkinleştir") if step.get("enabled") is False else tr("Adımı devre dışı bırak"), lambda: self.toggle("enabled", rows[0]), chosen and free),
                (MARKS["breakpoint"][2 if self.marked("breakpoint") else 1], lambda: self.toggle_mark("breakpoint", self.mark_row()), self.can_mark("breakpoint")),
                (None, None, None), (tr("Sil"), self.delete, chosen and free, "Delete")):
            if label is None:
                menu.addSeparator()
                continue
            action = menu.addAction(label, callback)
            action.setEnabled(bool(enabled))
            if keys:
                action.setShortcut(QKeySequence(keys[0]))
        menu.exec(self.grid.viewport().mapToGlobal(position))

    def empty_steps(self):
        return [index for index, step in enumerate(self.steps) if not step.get("action") and step.get("enabled", True)]
