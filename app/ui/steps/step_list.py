import copy

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QDialog, QWidget

from app.language import alphabetic, tr
from app.projects.draft import copies
from app.projects.image_links import lack
from app.projects.project import new_id, new_step, read_json
from automation.flow import strangers
from automation.messages import explain
from automation.operations import free_operations, registry, sections
from automation.steps import (FIRST, LOOPS, OTHERWISE, SHARED, block_end, chain_end, condition_of, enclosed, expanded, is_condition, is_header, level_after, level_of, leveled, options_of, nested, owner_of,
                              owners, rails, settled, shifted, spare_waits, wait_params)
from app.ui.steps.step_clipboard import can_paste, copy_steps, pasted_steps
from app.ui.components.picture_view import show_image
from app.ui.components.sheet import choose, prompt_text
from app.ui.steps.operation_picker import favourites, plain_name
from app.ui.steps.result_sheet import page_info, show_result, told
from app.ui.steps.step_dialog import StepDialog
from app.ui.steps.step_table import Cell, StepTable, badge_width
from app.ui.steps.step_view import RESULTS, compared, kind, read_value, shown_status, step_label, target_cell, value_cell
from app.ui.components.widgets import GlideRow, Menu, button, glyph_button, heading, least_width, muted, set_flag

HEADERS = (tr("Sıra"), tr("Tür"), tr("Neyin üzerinde"), tr("Ne yapılacak"), tr("Sonuç"), tr("Görüntü"))
WIDTHS = (70, 142, 0, 0, badge_width({look[0] for look in RESULTS.values()}), 92)
RESULT, SHOT = 4, 5
MARKS = {
    "breakpoint": (tr("Durak: test seçili adımdan sonra bekler, sen Devam et deyince sürer"), tr("Alttaki durağı kaldır")),
    "finish": (tr("Bitiş: test seçili adımdan sonra biter, kalan adımlar çalışmaz"), tr("Bitişi kaldır")),
}


def step_cells(step, index, names, project, status="", shot="", off=False, found=""):
    label, glyph = kind(step)
    empty = not step.get("action")
    color, dim = "faint" if empty else "text", off or not step.get("enabled", True)
    level = min(level_of(step), 5)
    return (Cell(index + 1, color="muted", dim=dim), Cell(label, glyph, "muted", dim=dim, level=level),
            target_cell(step, names, project, color=color, dim=dim, level=level),
            value_cell(step, f"→  {found}" if found else names.value(step), project, names.default_timeout, color=color, strong=not empty and step.get("action") != OTHERWISE, dim=dim),
            Cell(*RESULTS[status]) if status and status != "NOT_RUN" else Cell(""), Cell("", picture=shot))


class CommandBar(QWidget):
    resized = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class StepCommands:
    def build_grid(self, name):
        self.grid = StepTable(HEADERS, WIDTHS)
        self.grid.setAccessibleName(name)
        self.grid.inspectable, self.grid.shot_column, self.grid.tree_column = True, SHOT, 1
        self.closed, self.peeked, self.strange = set(), set(), {}
        self.grid.folded.connect(self.toggle_fold)
        self.grid.buried.connect(self.open_blocks)
        self.grid.inspected.connect(self.show_step_result)
        self.grid.opened.connect(self.open_shot)
        self.grid.setSelectionMode(self.grid.SelectionMode.ExtendedSelection)
        self.grid.moved.connect(self.drag)
        self.grid.shifted.connect(self.move)
        self.grid.nested.connect(self.nest)
        self.grid.removal.connect(self.delete)
        self.grid.copied.connect(self.copy)
        self.grid.cut.connect(self.cut)
        self.grid.pasted.connect(self.paste)
        self.grid.mark_toggled.connect(lambda row: self.toggle_mark("breakpoint", row))
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.step_menu)
        return self.grid

    def build_bar(self, title):
        bar = CommandBar()
        row = GlideRow(bar)
        row.setContentsMargins(15, 8, 10, 8)
        row.setSpacing(4)
        self.bar_title = heading(title)
        row.addWidget(self.bar_title)
        row.addSpacing(6)
        self.count = muted("")
        row.addWidget(self.count)
        row.addStretch()
        self.up_btn = glyph_button("up", tr("Yukarı taşı"), lambda: self.move(-1))
        self.down_btn = glyph_button("down", tr("Aşağı taşı"), lambda: self.move(1))
        self.out_btn = glyph_button("left", tr("Dışarı çıkar: adımı içinde olduğu koşulun veya döngünün altına alır (Alt+Sol)"), lambda: self.nest(-1))
        self.in_btn = glyph_button("right", tr("İçeri al: adımı üstündeki koşulun veya döngünün içine alır (Alt+Sağ)"), lambda: self.nest(1))
        self.delete_btn = glyph_button("trash", tr("Adımı sil"), self.delete)
        self.pause_btn, self.end_btn = (glyph_button(glyph, MARKS[key][0], lambda _=False, key=key: self.toggle_mark(key, self.mark_row()))
                                        for glyph, key in (("halt", "breakpoint"), ("flag", "finish")))
        for control in (self.pause_btn, self.end_btn, self.out_btn, self.in_btn, self.up_btn, self.down_btn, self.delete_btn):
            control.setProperty("tool", True)
            row.addWidget(control)
            if control is self.end_btn:
                row.addSpacing(8)
        row.addSpacing(8)
        self.add_btn = button(tr("Adım ekle"), lambda: self.add_step(), outline=True, glyph="add")
        self.add_btn.setToolTip(tr("Seçili adımın altına boş bir adım ekler. Ne yapacağını sağdaki panelden seçersin."))
        self.more_btn = glyph_button("expand", tr("Diğer ekleme seçenekleri"), self.open_add_menu)
        self.more_btn.setProperty("tool", True)
        self.when_btn = button(tr("Koşul ekle"), self.add_condition, glyph="tree")
        self.when_btn.setToolTip(tr("Koşul (If / Else): şu olursa bunları, olmazsa şunları yap. Tıklama, görsel arama, kontrol: her işlem koşul olabilir."))
        row.addWidget(self.when_btn)
        row.addSpacing(4)
        row.addWidget(self.add_btn)
        row.addWidget(self.more_btn)
        self.bar = bar
        bar.resized.connect(self.fit_bar)
        return bar

    def fit_bar(self):
        row = self.bar.layout()
        for condition, action, counted, titled in ((tr("Koşul ekle"), tr("Adım ekle"), True, True), (tr("Koşul"), tr("Adım"), True, True),
                                                   (tr("Koşul"), tr("Adım"), False, True), (tr("Koşul"), tr("Adım"), False, False), ("", "", False, False)):
            self.when_btn.setText(condition)
            self.add_btn.setText(action)
            self.count.setVisible(counted)
            self.bar_title.setVisible(titled)
            if least_width(row) <= self.bar.width():
                break
        small = self.delete_btn.sizeHint().width()
        self.bar.setMinimumWidth(least_width(row, {self.bar_title: 0, self.count: 0, self.when_btn: small, self.add_btn: small}))

    def update_bar(self):
        rows, free = self.grid.rows(), self.editable
        self.up_btn.setEnabled(free and bool(rows) and rows[0] > 0)
        self.down_btn.setEnabled(free and bool(rows) and rows[-1] < len(self.steps) - 1)
        self.delete_btn.setEnabled(free and bool(rows))
        blocks = any(map(is_header, self.steps))
        for control, change in ((self.out_btn, -1), (self.in_btn, 1)):
            control.setVisible(blocks)
            control.setEnabled(free and blocks and nested(self.steps, rows, change) is not None)
        self.fit_bar()
        for control, key in ((self.pause_btn, "breakpoint"), (self.end_btn, "finish")):
            marked = self.marked(key)
            control.setEnabled(self.can_mark(key))
            control.setToolTip(MARKS[key][int(marked)])
            set_flag(control, "active", marked)
        self.add_btn.setEnabled(free)
        self.more_btn.setEnabled(free)
        self.when_btn.setEnabled(free)
        self.count.setText(tr("{} adım", len(self.steps)) if self.steps else "")

    def bind_panel(self, panel):
        panel.inside_requested.connect(self.add_inside)
        panel.take_requested.connect(self.take_next)
        panel.read_requested.connect(self.read_first)
        panel.otherwise_requested.connect(lambda: self.add_otherwise(self.grid.currentRow()))

    def add_inside(self):
        if self.editable and self.settle():
            row = self.grid.currentRow()
            self.insert_steps([new_step("")], block_end(self.steps, row), level_of(self.steps[row]) + 1)

    def read_first(self):
        if not self.editable:
            return
        form, row = self.step_form(), self.grid.currentRow()
        if form and form.dirty and not form.save():
            form.discard()
        self.insert_steps([new_step("")], row, level_of(self.steps[row]) + (self.steps[row].get("action") == OTHERWISE))
        if form and form.step and not form.step.get("action"):
            form.choose("metni_oku")

    def take_next(self):
        if self.editable and self.settle():
            row = self.grid.currentRow()
            end = block_end(self.steps, row)
            if end < len(self.steps) and (steps := nested(self.steps, [end], 1)):
                self.closed.discard(self.steps[row]["id"])
                self.replace_steps(steps)

    def folded(self, rows):
        self.grid.inner = {}
        guides = self.guides()
        for index, (cells, note) in enumerate(rows):
            if guides:
                self.fold_cells(index, cells, guides[index])
            yield cells, note

    def guides(self):
        layered = any(map(is_header, self.steps)) or any(map(self.steps_inside, self.steps))
        return rails(self.steps, self.hidden_rows()) if layered else None

    def fold_cells(self, index, cells, guide):
        step, fold = self.steps[index], "plain"
        cells[1].guide = cells[2].guide = guide
        if step.get("action") == OTHERWISE and (owner := owner_of(self.steps, index)) is not None:
            cells[2].text = tr("{}. adımdaki koşul sağlanmazsa", owner + 1)
        if is_header(step):
            size = block_end(self.steps, index) - index - 1
            fold = "empty" if not size else "closed" if step["id"] in self.closed else "open"
            told_size = tr("içi boş") if not size else tr("{} alternatif", len(list(options_of(self.steps, index)))) if step.get("action") == FIRST else tr("içinde {} adım", size)
            cells[3].text = " · ".join(filter(None, (cells[3].text, told_size)))
        if inside := self.steps_inside(step):
            fold = self.fold_state(step)
            if fold == "open":
                cells[1].guide = cells[2].guide = self.peek(index, step, inside, guide)
        cells[1].fold = cells[2].fold = fold

    def shared_sets(self):
        return {}

    def open_shared(self, key):
        return None

    def shared_saved(self, relative):
        return None

    def stored(self, steps):
        return steps

    def steps_inside(self, step):
        return self.shared_sets().get((step.get("params") or {}).get("shared"), ("", 0, ()))[2] if step.get("action") == SHARED else ()

    def fold_state(self, step):
        return ("open" if step["id"] in self.peeked else "closed") if step.get("action") == SHARED else "closed" if step["id"] in self.closed else "open"

    def peek(self, index, step, inside, guide):
        level, names, lines = level_of(step), self.step_names(), []
        inside = settled(inside)
        own, *marks = rails([{"action": "flow.if_visible"}, *(leveled(item, level_of(item) + 1) for item in inside)])
        around = "".join("|" if mark in "|+," else " " for mark in guide)
        for place, (item, mark) in enumerate(zip(inside, marks)):
            cells = step_cells(leveled(item, level_of(item) + level + 1), place, names, self.step_project())
            cells[0].text = f"{index + 1}.{place + 1}"
            for cell in cells:
                cell.color, cell.strong = "muted", False
            cells[1].guide = cells[2].guide = around + mark
            cells[1].fold = cells[2].fold = "plain"
            lines.append(cells)
        self.grid.inner[index] = lines
        return guide + own

    def hidden_rows(self):
        return {child for row, step in enumerate(self.steps) if step["id"] in self.closed for child in range(row + 1, block_end(self.steps, row))}

    def hide_folded(self):
        hidden = self.hidden_rows()
        for row in range(self.grid.rowCount()):
            self.grid.setRowHidden(row, row in hidden)

    def unfold(self, row):
        if 0 <= row < len(self.steps):
            self.closed -= {self.steps[owner]["id"] for owner in owners(self.steps, row)}

    def open_blocks(self, row):
        self.unfold(row)
        self.hide_folded()
        for row, (step, guide) in enumerate(zip(self.steps, rails(self.steps, self.hidden_rows()))):
            self.grid.set_fold(row, self.fold_state(step), guide)

    def toggle_fold(self, row):
        step = self.steps[row]
        if step.get("action") == SHARED:
            self.peeked ^= {step["id"]}
        elif step["id"] in self.closed:
            self.closed.discard(step["id"])
        else:
            inside = range(row + 1, block_end(self.steps, row))
            if self.grid.currentRow() in inside or set(self.grid.rows()) & set(inside):
                if not self.settle():
                    return
                self.grid.selectRow(row)
            self.closed.add(step["id"])
        self.refresh()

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

    def put(self, step, above=False, *inner):
        rows = self.grid.rows()
        row = self.insertion_row(above)
        level = None if not rows else level_of(self.steps[row]) + (self.steps[row].get("action") == OTHERWISE) if above else level_after(self.steps, row)
        self.insert_steps([step, *inner], row, level)

    def nest(self, change):
        rows = self.grid.rows()
        if not self.editable or not rows or not self.settle():
            return
        if steps := nested(self.steps, rows, change):
            chosen = {self.steps[row]["id"] for row in rows}
            self.replace_steps(steps)
            places = [row for row, step in enumerate(self.steps) if step["id"] in chosen]
            self.grid.selectRow(places[0])
            self.grid.select_rows(places[0], places[-1])
            self.update_bar()

    def add_otherwise(self, row):
        if not self.editable or not self.settle():
            return
        end, level = block_end(self.steps, row), level_of(self.steps[row])
        if chain_end(self.steps, row) != end:
            self.closed.discard(self.steps[end]["id"])
            self.insert_steps([new_step("")], chain_end(self.steps, row), level + 1)
            return
        inner = new_step("")
        self.insert_steps([new_step(OTHERWISE), {**inner, "level": 1}], end, level)
        self.grid.selectRow(self.place_of(inner["id"]))

    def add_condition(self, *_):
        self.put(new_step("", condition=True))

    def choices(self):
        return new_step(FIRST, params={"seconds": 5, "on_none": "fail"})

    def add_choices(self, above=False):
        inner = new_step("")
        self.put(self.choices(), above, {**inner, "level": 1})
        self.grid.selectRow(self.place_of(inner["id"]))

    def option_row(self, row):
        chain = [row, *owners(self.steps, row)]
        return next((option for option, owner in zip(chain, chain[1:]) if self.steps[owner].get("action") == FIRST), None)

    def add_option(self, option):
        if self.editable and self.settle():
            self.insert_steps([new_step("")], chain_end(self.steps, option), level_of(self.steps[option]))

    def enclose(self, _=False, head=None):
        if self.editable and self.settle():
            head = head or new_step("", condition=True)
            if steps := enclosed(self.steps, self.grid.rows(), head):
                self.replace_steps(steps)
                self.grid.selectRow(self.place_of(head["id"]))

    def rows_to_delete(self):
        rows = self.grid.rows()
        whole = expanded(self.steps, rows)
        if not rows or not self.editable or whole == rows:
            return rows
        kinds = {self.steps[row]["action"] for row in rows}
        looping, count = bool(kinds & set(LOOPS)), len(whole) - len(rows)
        if FIRST in kinds:
            answer = choose(self, tr("Adımı sil"), tr("Bu adımın içinde {} alternatif var. Onlar da silinsin mi?", count),
                            (("whole", tr("Hepsini sil")), ("only", tr("Yalnız bu adımı sil")), ("", tr("Vazgeç"))),
                            detail=tr("Yalnız bu adımı silersen alternatifler listede kalır ve hepsi sırayla çalışır."), glyph="warning", role="logo", risky="whole")
            return whole if answer == "whole" else rows if answer == "only" else []
        answer = choose(self, tr("Adımı sil"), tr("Bu döngünün içinde {} adım var. Onlar da silinsin mi?", count) if looping else
                        tr("Bu koşula bağlı {} adım var. Onlar da silinsin mi?", count),
                        (("whole", tr("Hepsini sil")), ("only", tr("Yalnız bu adımı sil")), ("", tr("Vazgeç"))),
                        detail=tr("Yalnız bu adımı silersen içindeki adımlar listede kalır ve koşulsuz, bir kez çalışır."), glyph="warning", role="logo", risky="whole")
        return whole if answer == "whole" else rows if answer == "only" else []

    def add_step(self, above=False):
        self.put(new_step(""), above)

    def add_wait(self, above=False):
        self.put(new_step("runtime.wait", params=wait_params()), above)

    def add_note(self, above=False):
        self.put(new_step("comment", description=tr("Not")), above)

    def duplicate(self):
        if not self.settle():
            return
        rows = expanded(self.steps, self.grid.rows())
        if rows:
            self.insert_steps([{**copy.deepcopy(self.steps[row]), "id": new_id()} for row in rows], rows[-1] + 1, min(level_of(self.steps[row]) for row in rows))

    def copy(self):
        names, rows = self.step_names(), expanded(self.steps, self.grid.rows())
        if rows and self.settle():
            copy_steps([self.steps[row] for row in rows],
                       [f"{row + 1}. {kind(self.steps[row])[0]}: {names.object(self.steps[row])}" for row in rows], self.step_project())
            self.notify(tr("{} adım kopyalandı. Taslağa veya bir teste yapıştırabilirsin.", len(rows)))

    def cut(self):
        if self.grid.rows() and self.editable and self.settle():
            self.copy()
            self.delete(expanded(self.steps, self.grid.rows()))

    def paste(self):
        steps = pasted_steps(self.paste_project())
        self.insert_steps(steps, None, level_after(self.steps, self.insertion_row()) if self.grid.rows() else None)

    def move(self, direction):
        row = self.grid.currentRow()
        self.drag(row, row + direction)

    def place_of(self, identifier):
        return next((index for index, step in enumerate(self.steps) if step["id"] == identifier), -1)

    def toggle(self, key, row=None):
        row = self.grid.currentRow() if row is None else row
        if self.editable and 0 <= row < len(self.steps) and self.settle():
            self.replace_step(row, {**self.steps[row], key: not self.steps[row].get(key, key == "enabled")})

    def show_results_column(self):
        self.grid.setColumnHidden(RESULT, not self.results and all(step.get("enabled", True) for step in self.steps))
        self.grid.setColumnHidden(SHOT, not any(self.shot(step) for step in self.steps))

    def open_shot(self, row):
        if 0 <= row < len(self.steps) and (path := self.shot(self.steps[row])):
            names = self.step_names()
            shots = [(found, " · ".join(dict.fromkeys(filter(None, (tr("{}. adım", index + 1), names.object(step), step_label(step))))))
                     for index, step in enumerate(self.steps) if (found := self.shot(step))]
            show_image(self, path, tr("{}. adımın ekran görüntüsü", row + 1), shots)

    def show_step_result(self, row):
        if not 0 <= row < len(self.steps):
            return
        step, names = self.steps[row], self.step_names()
        event = self.outcome(step)
        name, act = names.object(step) or step_label(step), step_label(step)
        said = names.value(step)
        why = ((tr("Neden"), explain(event["why"])),) if event.get("why") else ()
        found = ((tr("Değişken"), read_value(step, event)),) if read_value(step, event) else ()
        renamed = ((tr("Yazısı değişmiş"), "“{}” → “{}”".format(*event["renamed"])),) if event.get("renamed") else ()
        spared = ((tr("Yedek"), tr("Asıl hedef bulunamadı, yedeği kullanıldı.") if event["spare"] == "used" else tr("Asıl hedef de yedeği de bulunamadı.")),) if event.get("spare") else ()
        info = (*why, *found, *renamed, *spared, *(((tr("Nesne"), name),) if name != act else ()), *(((tr("Ayrıntı"), said),) if said and said not in {name, act} else ()), *page_info(event))
        changed = show_result(self, name, shown_status(event), number=row + 1, message=event.get("message") or "",
                    values=compared(step, event), test=self.test_name(), act=act if act != name else "", seconds=event.get("duration"), info=info, shot=self.shot(step), healed=self.healer(row, event), adopt=self.repairer(row), actions=self.result_actions(row, event), **told(event, self.step_project()))
        if changed:
            self.results[step["id"]] = {**self.results[step["id"]], "opinion": event["opinion"]}
            self.refresh()

    def test_name(self):
        return ""

    def healer(self, row, event):
        return None

    def repairer(self, row):
        return None

    def result_actions(self, row, event):
        return ()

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

    def find_strangers(self, known=()):
        found = strangers(self.step_project(), self.steps, known)
        self.strange = {self.steps[row]["id"]: name for row, name in found.items()}

    def lack_note(self, step):
        if not step.get("action"):
            return ((tr("Bu adım boş. Ne yapacağını seç veya adımı sil."), "empty"),) if step.get("enabled", True) else None
        text = lack(self.step_project(), step)
        if not text and (name := self.strange.get(step["id"])):
            text = tr("“{}” değişkenine bu adımdan önce değer verilmiyor. Önce onu okuyan veya atayan bir adım ekle.", name)
        return ((text, "warning"),) if text else None

    def fill_add_menu(self, menu, free=True):
        chosen = bool(self.grid.rows())
        entries = ((tr("Altına adım ekle") if chosen else tr("Adım ekle"), self.add_step, "add", False),
                   (tr("Üstüne adım ekle"), self.add_step, "up", True),
                   (tr("Altına koşul ekle") if chosen else tr("Koşul ekle"), self.add_condition, "tree", False),
                   (tr("Altına alternatifler ekle (Switch)") if chosen else tr("Alternatifler ekle (Switch)"), self.add_choices, "tree", False),
                   (tr("Altına bekleme ekle") if chosen else tr("Bekleme ekle"), self.add_wait, "clock", False),
                   (tr("Altına not ekle") if chosen else tr("Not ekle"), self.add_note, "text", False))
        for label, callback, glyph, above in entries:
            if chosen or not above:
                menu.addAction(self.action_icon(glyph), label, lambda callback=callback, above=above: callback(above)).setEnabled(free)
        if branch := self.fill_shared_menu(menu, tr("Altına adım seti ekle") if chosen else tr("Adım seti ekle"), "group"):
            branch.setEnabled(free)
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
        if ready and action == OTHERWISE:
            row = condition_of(self.steps, self.grid.currentRow() if self.grid.rows() else -1)
            if row is None:
                self.notify(tr("“Değilse (Else)” bir koşula eklenir. Önce listeden bir koşul veya içindeki bir adımı seç."))
            else:
                self.add_otherwise(row)
            return
        if ready:
            self.put(new_step(action, params=params))
            return
        self.add_step()
        form = self.step_form()
        if form and form.step and not form.step.get("action"):
            form.choose(operation.name)

    def fill_ready_menu(self, menu):
        if chosen := favourites(registry().values()):
            for operation in chosen:
                if operation.name == plain_name(operation.name):
                    menu.addAction(self.action_icon("star"), operation.label, lambda operation=operation: self.add_operation(operation)).setToolTip(operation.description)
            menu.addSeparator()
        for key, title, glyph, items in sections(free_operations()):
            if key == "shared":
                continue
            branch = menu.addMenu(title)
            branch.setIcon(self.action_icon(glyph))
            for operation in items:
                branch.addAction(operation.label, lambda operation=operation: self.add_operation(operation)).setToolTip(operation.description)

    def fill_shared_menu(self, menu, title, glyph):
        branch = menu.addMenu(title)
        branch.setIcon(self.action_icon(glyph))
        for key, (name, *_) in sorted(self.shared_sets().items(), key=lambda item: alphabetic(item[1][0])):
            branch.addAction(name, lambda key=key: self.put(new_step(SHARED, params={"shared": key})))
        if not self.shared_sets():
            branch.addAction(tr("Henüz adım seti yok")).setEnabled(False)
        return branch

    def make_shared(self):
        rows = expanded(self.steps, self.grid.rows())
        if not rows or not self.settle():
            return
        if rows != list(range(rows[0], rows[-1] + 1)) or self.steps[rows[0]].get("action") == OTHERWISE:
            self.notify(tr("Yalnız art arda duran adımlar adım setine dönüşebilir."))
            return
        name, accepted = prompt_text(self, tr("Adım setine dönüştür"), tr("Adım setinin adı"), "")
        if not accepted or not name.strip():
            return
        project = self.step_project()
        block, level = self.steps[rows[0]:rows[-1] + 1], level_of(self.steps[rows[0]])
        try:
            relative = project.create_case(name.strip(), folder="shared_steps")
            data = read_json(project.path(relative))
            project.save(relative, {**data, "steps": copies(self.stored(shifted(block, 0)))})
        except (OSError, ValueError) as exc:
            self.notify(explain(exc))
            return
        call = {**new_step(SHARED, params={"shared": data["case_id"]}), **({"level": level} if level else {})}
        self.replace_steps(settled([*self.steps[:rows[0]], call, *self.steps[rows[-1] + 1:]]))
        self.grid.selectRow(rows[0])
        self.shared_saved(relative)
        self.notify(tr("“{}” adım setlerine eklendi. Başka bir teste eklemek için o testte Adım ekle’nin yanındaki oka bas.", name.strip()), call["id"])

    @staticmethod
    def action_icon(glyph):
        from app.ui.components.theme import colors, icon
        return icon(glyph, colors()["muted"])

    def open_add_menu(self):
        menu = self.add_action_menu(self.fill_add_menu(Menu(parent=self)))
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def extra_commands(self):
        rows = self.grid.rows()
        row = self.grid.currentRow() if self.grid.currentRow() in rows else rows[0] if rows else None
        key = (self.steps[row].get("params") or {}).get("shared") if row is not None and self.steps[row].get("action") == SHARED else ""
        shared = [(tr("Adım setini aç"), lambda: self.open_shared(key), key in self.shared_sets())] if key else [
            (tr("Adım setine dönüştür…"), self.make_shared, row is not None and self.editable)]
        return [*self.result_commands(), *shared, (tr("Tüm ayarlar…"), self.edit_selected, row is not None and self.editable and self.steps[row].get("action"))]

    def edit_selected(self, *_):
        rows = self.grid.rows()
        row = self.grid.currentRow() if self.grid.currentRow() in rows else rows[0] if rows else None
        if row is None or not self.editable or not self.settle() or not self.steps[row].get("action"):
            return
        dialog = StepDialog(self.step_project(), self.steps[row], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.replace_step(row, dialog.result_step)

    def run_part(self, partial):
        return None

    def run_commands(self):
        ready = bool(self.grid.rows()) and self.editable
        return ((tr("Buradan başlat"), lambda: self.run_part("from"), ready),
                (tr("Yalnız seçili adımları çalıştır"), lambda: self.run_part("selection"), ready))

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
        if chosen and is_condition(step):
            menu.addAction(self.action_icon("tree"), tr("Sağlanırsa (Then): adım ekle"), self.add_inside).setEnabled(free)
            menu.addAction(self.action_icon("tree"), tr("Değilse (Else): adım ekle"), lambda: self.add_otherwise(rows[0])).setEnabled(free)
        elif chosen and is_header(step):
            menu.addAction(self.action_icon("tree"), tr("Alternatif ekle (Case)") if step["action"] == FIRST else tr("İçine adım ekle"), self.add_inside).setEnabled(free)
        option = self.option_row(rows[0]) if chosen else None
        if option is not None:
            menu.addAction(self.action_icon("tree"), tr("Altına alternatif ekle (Case)"), lambda: self.add_option(option)).setEnabled(free)
        if chosen and not is_condition(step) and step.get("action") != OTHERWISE:
            fits = free and enclosed(self.steps, rows, step) is not None
            menu.addAction(self.action_icon("tree"), tr("Bir koşula bağla (If)"), self.enclose).setEnabled(fits)
            if option is None and step.get("action") != FIRST:
                menu.addAction(self.action_icon("tree"), tr("Alternatiflere bağla (Switch)"), lambda: self.enclose(head=self.choices())).setEnabled(fits)
        waits = spare_waits(self.steps)
        if chosen and rows[0] in waits:
            menu.addAction(self.action_icon("clock"), tr("Kayıttan gelen ara beklemeleri sil ({})", len(waits)), lambda: self.delete(waits)).setEnabled(free)
        menu.addSeparator()
        for label, callback, enabled, *keys in (
                *self.run_commands(), (None, None, None),
                (tr("Kopyala"), self.copy, chosen, "Ctrl+C"), (tr("Kes"), self.cut, chosen and free, "Ctrl+X"),
                (tr("Yapıştır"), self.paste, free and can_paste(), "Ctrl+V"), (tr("Çoğalt"), self.duplicate, chosen and free),
                (None, None, None),
                (tr("Adımı etkinleştir") if step.get("enabled") is False else tr("Adımı devre dışı bırak"), lambda: self.toggle("enabled", rows[0]), chosen and free and step.get("action") != OTHERWISE),
                *(((None, None, None), (tr("İçeri al"), lambda: self.nest(1), self.in_btn.isEnabled(), "Alt+Right"),
                   (tr("Dışarı çıkar"), lambda: self.nest(-1), self.out_btn.isEnabled(), "Alt+Left")) if any(map(is_header, self.steps)) else ()),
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

    def refuse_empty(self, active=None):
        if empty := [row for row in self.empty_steps() if active is None or row in active]:
            self.grid.selectRow(empty[0])
            self.grid.scrollToItem(self.grid.item(empty[0], 0))
            self.grid.ask()
        return empty
