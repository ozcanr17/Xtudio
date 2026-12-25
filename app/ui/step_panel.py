import copy

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.project import new_step
from app.web_catalog import display_name
from automation.operations import CHECK, TYPES, USE, describe, element_type, free_operations, object_operations, registry, type_label
from automation.steps import wait_params
from app.language import tr
from .delegates import RowTree, TreeDelegate
from .footer import ElidedLabel
from .object_panel import line, scroll_area
from .operation_form import FlowLayout, OperationForm, read_timeout
from .object_actions import SECRET
from .step_clipboard import embedded
from .step_dialog import target_options
from .step_view import UNTIMED, decimal
from .theme import colors, icon_pixmap
from .widgets import Menu, button, combo, glyph_button, heading, muted, set_flag, set_glyph

ROLE = Qt.ItemDataRole.UserRole
FREE = ("bekle", "sayfaya_git", "degisken_ata", "ekranda_gorsel_bul", "kutuphane_islevini_calistir", "sayfa_basligini_dogrula")
RARE = {"uzerine_gel", "odaklan", "tus_gonder"}
TARGETS = {"pattern": tr("Görsel"), "function": tr("Kütüphane işlevi"), "window": tr("Pencere")}
FAMILIES = ((tr("Kontrol et"), ("assert.",)), (tr("Nesne"), ("object.",)), (tr("Tarayıcı"), ("web.",)), (tr("Windows"), ("windows.",)),
            (tr("Görsel ve video"), ("vision.",)), (tr("Ses"), ("audio.",)), (tr("Akış ve değişken"), ("runtime.", "library.")))
NEW, OLD = tr("Yeni adım ekle"), tr("Seçili adım: {}")


class Choice:
    __slots__ = ("key", "label", "kind", "engine", "entry", "target", "url")

    def __init__(self, key, label, kind, engine="", entry=None, target="", url=""):
        self.key, self.label, self.kind, self.engine = key, label, kind, engine
        self.entry, self.target, self.url = entry, target, url


def section(title):
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 15, 16, 17)
    layout.setSpacing(11)
    top = QHBoxLayout()
    top.addWidget(heading(title), 1)
    layout.addLayout(top)
    return box, layout, top


class StepPanel(QFrame):
    applied = Signal(dict)
    created = Signal(dict)
    dialog_requested = Signal()
    choice_changed = Signal()
    closed = Signal()

    def __init__(self, project, inspector=None, *, add_label=tr("Adımı ekle"), only_new=False, embed=False):
        super().__init__()
        self.setProperty("panel", True)
        self.project, self.inspector, self.only_new, self.embed = project, inspector, only_new, embed
        self.step = None
        self.fresh = only_new
        self.choices, self.items = {}, {}
        self.choice = self.operation = None
        self.operations = {}
        self.setMinimumWidth(290)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(16, 9, 14, 9)
        self.title = heading("")
        self.title.setMinimumHeight(30)
        top.addWidget(self.title, 1)
        self.new_btn = button(tr("Yeni adım"), self.start_new)
        self.new_btn.setVisible(not only_new)
        top.addWidget(self.new_btn)
        self.close_btn = glyph_button("close", tr("Paneli kapat"), self.closed.emit)
        self.close_btn.hide()
        top.addWidget(self.close_btn)
        outer.addLayout(top)
        outer.addWidget(line())
        self.body = QWidget()
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.build_objects(layout)
        self.build_operations(layout)
        self.build_parameters(layout)
        layout.addStretch()
        outer.addWidget(scroll_area(self.body), 1)
        self.build_footer(outer, add_label)
        if inspector:
            inspector.catalog_changed.connect(self.refresh)
            inspector.resources_changed.connect(self.refresh)
            inspector.picking_changed.connect(self.show_picking)
        self.refresh()
        if only_new:
            self.start_new()
        else:
            self.show_step(None)

    def build_objects(self, layout):
        box, content, _ = section(tr("Nesne"))
        row = QHBoxLayout()
        row.setSpacing(9)
        self.chosen_icon = QLabel()
        row.addWidget(self.chosen_icon)
        self.chosen = ElidedLabel("")
        self.chosen.setProperty("strong", True)
        self.chosen_kind = muted("")
        row.addWidget(self.chosen, 1)
        row.addWidget(self.chosen_kind)
        content.addLayout(row)
        choose = QHBoxLayout()
        choose.setSpacing(8)
        self.pick_btn = button(tr("Tıklayarak seç"), self.pick, outline=True, glyph="pick")
        self.pick_btn.setToolTip(tr("Tarayıcıda bir öğeye tıkla. Yeni adımda işlem kendiliğinden eklenir."))
        self.pick_btn.setVisible(self.inspector is not None)
        self.list_btn = button(tr("Listeden seç"), self.toggle_list, glyph="expand")
        choose.addWidget(self.pick_btn, 1)
        choose.addWidget(self.list_btn, 1)
        content.addLayout(choose)
        self.catalog_box = QWidget(self, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.catalog_box.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.catalog_box.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        frame = QFrame()
        frame.setProperty("popup", True)
        holder = QVBoxLayout(self.catalog_box)
        holder.setContentsMargins(0, 0, 0, 0)
        holder.addWidget(frame)
        content = QVBoxLayout(frame)
        content.setContentsMargins(12, 12, 12, 12)
        content.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Katalogda ara"))
        self.search.setAccessibleName(tr("Katalogda ara"))
        self.search.textChanged.connect(self.filter)
        content.addWidget(self.search)
        self.list = RowTree()
        self.list.setAccessibleName(tr("Nesne kataloğu"))
        self.list.setHeaderHidden(True)
        self.list.setColumnCount(2)
        self.list.setRootIsDecorated(False)
        self.list.setIndentation(0)
        self.list.setUniformRowHeights(True)
        self.list.setItemDelegate(TreeDelegate(self.list))
        self.list.setProperty("framed", True)
        self.list.header().setStretchLastSection(False)
        self.list.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.list.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setProperty("roomy", True)
        self.list.itemClicked.connect(lambda *_: self.catalog_box.hide())
        self.list.itemActivated.connect(lambda *_: self.catalog_box.hide())
        self.list.currentItemChanged.connect(self.picked)
        content.addWidget(self.list)
        self.empty = muted(tr("Bu adla nesne yok. Nesneler ekranından ekleyebilirsin."))
        self.empty.setWordWrap(True)
        self.empty.hide()
        content.addWidget(self.empty)
        layout.addWidget(box)
        layout.addWidget(line())

    def build_operations(self, layout):
        box, content, _ = section(tr("İşlem"))
        holder = QWidget()
        self.flow = FlowLayout(9, 2)
        holder.setLayout(self.flow)
        content.addWidget(holder)
        self.group = QButtonGroup(self)
        layout.addWidget(box)
        layout.addWidget(line())

    def build_parameters(self, layout):
        self.settings_box, content, _ = section(tr("Değerler"))
        box = self.settings_box
        self.target_box = QWidget()
        target = QVBoxLayout(self.target_box)
        target.setContentsMargins(0, 0, 0, 0)
        target.setSpacing(5)
        self.target_label = muted("")
        target.addWidget(self.target_label)
        self.target = combo(editable=True)
        self.target.currentTextChanged.connect(lambda *_: self.commit())
        target.addWidget(self.target)
        content.addWidget(self.target_box)
        self.timeout_box = QWidget()
        timing = QVBoxLayout(self.timeout_box)
        timing.setContentsMargins(0, 0, 0, 0)
        timing.setSpacing(5)
        timing.addWidget(muted(tr("Zaman aşımı (sn)")))
        self.timeout = QLineEdit()
        self.timeout.setAccessibleName(tr("Zaman aşımı (sn)"))
        self.timeout.textEdited.connect(lambda *_: self.commit())
        timing.addWidget(self.timeout)
        self.form = OperationForm()
        self.form.changed.connect(self.commit)
        content.addWidget(self.form)
        layout.addWidget(box)
        layout.addWidget(line())
        more = QWidget()
        extra = QVBoxLayout(more)
        extra.setContentsMargins(8, 8, 16, 12)
        extra.setSpacing(6)
        self.more_btn = button(tr("Diğer ayarlar"), self.toggle_more, quiet=True, glyph="right")
        self.more_btn.setCheckable(True)
        extra.addWidget(self.more_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.more_box = QWidget()
        hidden = QVBoxLayout(self.more_box)
        hidden.setContentsMargins(8, 0, 0, 0)
        hidden.setSpacing(8)
        hidden.addWidget(self.timeout_box)
        self.dialog_btn = button(tr("Tüm ayarlar…"), self.dialog_requested.emit)
        self.dialog_btn.setToolTip(tr("Yeniden deneme, sonucu değişkene kaydetme, açıklama ve hata davranışı"))
        hidden.addWidget(self.dialog_btn, 0, Qt.AlignmentFlag.AlignLeft)
        extra.addWidget(self.more_box)
        self.more_box.hide()
        self.more_area = more
        layout.addWidget(more)

    def build_footer(self, layout, add_label):
        self.footer = QWidget()
        outer = QVBoxLayout(self.footer)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(line())
        content = QVBoxLayout()
        outer.addLayout(content)
        content.setContentsMargins(16, 12, 16, 14)
        content.setSpacing(8)
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        content.addWidget(self.error)
        self.add_btn = button(add_label, self.add, primary=True, glyph="add")
        content.addWidget(self.add_btn)
        self.note = muted("")
        self.note.setWordWrap(True)
        content.addWidget(self.note)
        layout.addWidget(self.footer)

    def toggle_list(self, *_):
        self.search.clear()
        width = self.width() - 28
        height = min(400, 90 + 29 * max(4, len(self.items)))
        corner = self.list_btn.mapToGlobal(self.list_btn.rect().bottomRight())
        area = self.screen().availableGeometry()
        self.catalog_box.setGeometry(corner.x() - width + 1, min(corner.y() + 6, area.bottom() - height), width, height)
        self.catalog_box.show()
        self.search.setFocus()

    def toggle_more(self, *_):
        self.show_more(self.more_box.isHidden())

    def show_more(self, shown):
        self.more_box.setVisible(shown)
        self.more_btn.setChecked(shown)
        set_glyph(self.more_btn, "expand" if shown else "right")

    def show_picking(self):
        active = self.inspector.picking_for == self
        self.pick_btn.setText(tr("Seçmeyi bırak") if active else tr("Tıklayarak seç"))
        set_flag(self.pick_btn, "active", active)

    def pick(self):
        if self.embed and self.inspector.engine != "web":
            self.inspector.engine_choice.setCurrentIndex(1)
        self.inspector.pick_for(self)

    def receive_pick(self, entry):
        self.refresh()
        choice = next((item for item in self.choices.values() if item.entry and
                       entry["id"] in {item.key, item.entry.get("id")}), None)
        choice = choice or next((item for item in self.choices.values() if item.key and item.key == entry.get("project_id")), None)
        if choice is None and entry.get("locators"):
            choice = Choice(entry["id"], display_name(entry), type_label(entry), self.inspector.engine, entry)
        if choice is None:
            self.show_error(tr("Bu öğe için benzersiz bir seçici bulunamadı. Yakınındaki başka bir öğeyi dene."))
            return
        self.choice = None if self.fresh else self.choice
        self.choose_object(choice)
        if self.fresh:
            self.add()

    def catalog(self, kind):
        return self.project.catalog(kind) if self.project else []

    def collect(self):
        result = [Choice("", tr("Nesne gerekmiyor"), tr("Genel"))]
        saved = set()
        catalog = self.inspector.web_catalog if self.inspector else None
        if catalog:
            for group in catalog.groups.values():
                if group.get("kind") == "page" and group.get("url"):
                    result.append(Choice("page:" + group["id"], display_name(group), tr("Sayfa"), url=self.inspector.replay_url(group["url"])))
        try:
            objects = self.catalog("objects")
            images = self.catalog("images")
        except ValueError:
            objects = images = []
        entries = []
        for _, item in objects:
            if item["engine"] in {"web", "windows"}:
                entry = item.get("metadata") or {}
                saved.add(item["id"])
                entries.append(Choice(item["id"], entry.get("name") or item.get("name") or item["key"], type_label(entry),
                                      item["engine"], entry, item["id"]))
        for entry in catalog.items if catalog else ():
            if entry.get("locators") and entry.get("project_id") not in saved:
                entries.append(Choice(entry["id"], display_name(entry), type_label(entry), "web", entry))
        entries += [Choice(f'images.{item["key"]}', item.get("name") or item["key"], tr("Görsel deseni"), "vision", {}, f'images.{item["key"]}')
                    for _, item in images]
        return result + sorted(entries, key=lambda choice: choice.label.casefold())

    def refresh(self):
        try:
            choices = self.collect()
        except RuntimeError:
            return
        self.aliases = {}
        for _, item in self.catalog("objects"):
            self.aliases[f'{item["engine"]}.{item["key"]}'] = item["id"]
        with QSignalBlocker(self.list):
            self.list.clear()
            self.choices = {choice.key: choice for choice in choices}
            self.items = {}
            for choice in choices:
                item = QTreeWidgetItem([choice.label, choice.kind])
                item.setData(0, ROLE, choice.key)
                item.setToolTip(0, choice.label)
                self.items[choice.key] = item
            self.list.addTopLevelItems(list(self.items.values()))
            if self.choice:
                key = self.choice.key if self.choice.key in self.choices else (self.choice.entry or {}).get("project_id", "")
                self.choice = self.choices.get(key, self.choice)
                self.mark_choice()
        self.filter()

    def filter(self, *_):
        words = self.search.text().casefold().split()
        found = 0
        for key, item in self.items.items():
            choice = self.choices[key]
            text = f"{choice.label} {choice.kind} {(choice.entry or {}).get('variable', '')}".casefold()
            visible = all(word in text for word in words)
            item.setHidden(not visible)
            found += visible
        self.empty.setVisible(not found)

    def mark_choice(self):
        with QSignalBlocker(self.list):
            item = self.items.get(self.choice.key) if self.choice else None
            self.list.setCurrentItem(item)
            if item:
                self.list.scrollToItem(item)
        label, kind = (self.choice.label, self.choice.kind) if self.choice and self.choice.key else (tr("Nesne seçilmedi"), "")
        self.chosen.set_text(label)
        self.chosen_kind.setText(kind)
        name = "page" if self.choice and self.choice.url else TYPES[element_type(self.choice.entry or {})][1] if kind else "target"
        self.chosen_icon.setPixmap(icon_pixmap(name, colors()["focus" if kind else "faint"], 17))

    def resolve(self, step):
        target, action = step.get("target"), step["action"]
        if isinstance(target, dict) and target:
            key = step.get("catalog_id")
            if key in self.choices:
                return self.choices[key]
            linked = next((choice for choice in self.choices.values() if (choice.entry or {}).get("id") == key and key), None)
            return linked or Choice("embedded", step.get("object_name") or tr("Gömülü seçici"), tr("Nesne"), target.get("engine", "web"), {}, target)
        if isinstance(target, str) and target and (operation := describe(action, step.get("params"))[0]) and operation.target_kind == "object":
            key = self.aliases.get(target, target)
            return self.choices.get(key) or Choice("missing", target, tr("Projede yok"), "web", {}, target)
        if action == "web.navigate":
            url = step["params"].get("url")
            return next((choice for choice in self.choices.values() if choice.url and choice.url == url), self.choices[""])
        return self.choices[""]

    def show_step(self, step, number=0):
        self.fresh, self.step = False, copy.deepcopy(step)
        self.title.setText(OLD.format(number) if step else tr("Adım seçilmedi"))
        self.body.setVisible(step is not None)
        self.add_btn.hide()
        self.dialog_btn.show()
        self.new_btn.setVisible(not self.only_new)
        self.more_area.setVisible(step is not None)
        self.footer.hide()
        if step is None:
            self.choice = None
            return
        self.choice = self.resolve(step)
        operation, values = describe(step["action"], step.get("params"))
        self.show_choice(operation, values)
        if operation and operation.target_kind in TARGETS:
            with QSignalBlocker(self.target):
                index = self.target.findData(step.get("target"))
                self.target.setCurrentIndex(index)
                if index < 0:
                    self.target.setEditText(str(step.get("target") or ""))
        self.timeout.setText("" if step.get("timeout") is None else decimal(step["timeout"]))
        self.show_more(step.get("timeout") is not None)

    def start_new(self):
        previous = self.choice
        self.fresh, self.step = True, None
        self.title.setText(NEW)
        self.body.show()
        self.footer.show()
        self.more_area.show()
        self.add_btn.show()
        self.dialog_btn.hide()
        self.new_btn.hide()
        self.show_more(False)
        self.choice = previous if previous and previous.key in self.choices else self.choices[""]
        self.timeout.clear()
        self.show_choice()
        self.choice_changed.emit()

    def available(self):
        choice = self.choice
        if choice.entry is None:
            names = registry()
            uses = [names[name] for name in (("sayfaya_git",) if choice.url else FREE) if name in names]
            return uses, [item for item in free_operations() if item not in uses]
        uses, checks, others = object_operations(choice.engine, choice.entry)
        if choice.engine != "vision" and element_type(choice.entry) == "nesne":
            known = {item.name for item in (*uses, *checks, *others)}
            others = others + [item for item in registry().values() if item.target_kind == "object" and item.name not in known]
        rare = [item for item in uses if item.topic == tr("Oku") or item.name in RARE]
        frequent = [item for item in uses + checks if item not in rare] or uses
        return frequent, others + [item for item in rare if item not in frequent]

    def show_choice(self, operation=None, values=None):
        self.mark_choice()
        frequent, self.others = self.available()
        self.operations = {item.name: item for item in (*frequent, *self.others)}
        shown = list(frequent)
        if operation:
            self.operations.setdefault(operation.name, operation)
            if operation not in shown:
                shown.append(operation)
        for control in self.group.buttons():
            self.group.removeButton(control)
        self.flow.clear()
        groups = [[item for item in shown if item.group == group] for group in (USE, CHECK)]
        for title, items in zip((tr("Yap"), tr("Kontrol et")), groups):
            if items and all(groups):
                caption = muted(title)
                caption.setProperty("fullRow", True)
                self.flow.addWidget(caption)
            for item in items:
                self.add_chip(item)
        if self.others:
            self.others_btn = button(tr("Tüm işlemler…"), self.open_others, quiet=True)
            self.others_btn.setProperty("chip", True)
            self.others_btn.setProperty("fullRow", True)
            self.others_btn.setAccessibleName(tr("Diğer işlemler"))
            self.flow.addWidget(self.others_btn)
        if operation is None and self.step is None:
            operation = shown[0] if shown else None
        self.show_operation(operation, values)

    def add_chip(self, operation):
        control = button(operation.label, lambda _=False, name=operation.name: self.choose(name))
        control.setCheckable(True)
        control.setProperty("chip", True)
        control.setProperty("operationName", operation.name)
        self.group.addButton(control)
        self.flow.addWidget(control)
        return control

    def chip(self, name):
        return next((control for control in self.group.buttons() if control.property("operationName") == name), None)

    def show_operation(self, operation, values=None):
        self.operation = operation
        self.show_error("")
        entry = self.choice.entry or {}
        if operation:
            (self.chip(operation.name) or self.add_chip(operation)).setChecked(True)
            if values is None and operation.name == "sayfaya_git" and self.choice.url:
                values = {"sayfa_adresi": self.choice.url}
            elif values is None and operation.name == "bekle":
                values = operation.read("runtime.wait", wait_params())
            elif values is None and entry.get("sensitive") and operation.name == "yaz":
                values = {"deger": SECRET}
        self.form.show_operation(operation, values, options=entry.get("options") or (), secret=bool(entry.get("sensitive")), project=self.project)
        kind = operation.target_kind if operation else ""
        self.target_box.setVisible(kind in TARGETS)
        self.settings_box.setVisible(kind in TARGETS or bool(self.form.fields))
        if kind in TARGETS:
            self.target_label.setText(TARGETS[kind])
            self.target.setAccessibleName(TARGETS[kind])
            with QSignalBlocker(self.target):
                self.target.clear()
                for label, value in target_options(self.project, kind):
                    self.target.addItem(label, value)
                self.target.setCurrentIndex(-1)
                self.target.setEditText("")
        actions = set(operation.actions.values()) if operation else {self.step["action"]} if self.step else set()
        self.timeout_box.setVisible(not actions & UNTIMED)
        try:
            self.timeout.setPlaceholderText(decimal(self.default_timeout()))
        except (OSError, ValueError):
            self.timeout.setPlaceholderText("10")
        if operation is None and self.step and self.step["action"] == "comment":
            self.note.setText(tr("Not adımı çalıştırılmaz. Metnini Diğer ayarlar altındaki Tüm ayarlar penceresinden değiştirebilirsin."))
            self.show_more(True)
        elif operation is None:
            self.note.setText(tr("Bu adımın değerleri Diğer ayarlar altındaki Tüm ayarlar penceresinden düzenlenir."))
            self.show_more(True)
        else:
            self.note.clear()
        self.note.setVisible(bool(self.note.text()))
        self.fit_footer()

    def default_timeout(self):
        from app.project import read_json
        if self.project is None:
            return 10
        path = self.project.path("configuration/execution.json")
        return (read_json(path) if path.is_file() else {}).get("timeout", 10)

    def picked(self, item, _=None):
        if item is None:
            return
        self.choose_object(self.choices[item.data(0, ROLE)])

    def choose_object(self, choice):
        if choice is self.choice:
            return
        self.choice = choice
        frequent, others = self.available()
        keep = self.operation if self.operation and self.operation.name in {item.name for item in (*frequent, *others)} else None
        values = None
        if keep:
            try:
                values = self.form.values(focus=False)
            except ValueError:
                values = None
            if choice.url or self.fresh or (choice.entry or {}).get("sensitive"):
                values = None
        self.show_choice(keep or (frequent or others)[0], values)
        self.commit()
        self.choice_changed.emit()

    def choose(self, name):
        if self.operation is None or self.operation.name != name:
            self.show_operation(self.operations[name])
            self.commit()

    def open_others(self):
        menu = Menu(parent=self)
        for title, prefixes in FAMILIES:
            items = sorted((item for item in self.others if next(iter(item.actions.values())).startswith(prefixes)), key=lambda item: item.label)
            if items:
                branch = menu.addMenu(title) if len(self.others) > 8 else menu
                for operation in items:
                    branch.addAction(operation.label, lambda key=operation.name: self.choose(key))
        menu.exec(self.others_btn.mapToGlobal(self.others_btn.rect().bottomLeft()))

    def fit_footer(self):
        self.footer.setVisible(self.fresh or bool(self.note.text() or self.error.text()))

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        self.fit_footer()
        invalid = tr("Zaman aşımı") in message
        set_flag(self.timeout, "invalid", invalid)
        if invalid:
            self.show_more(True)

    def step_target(self):
        kind = self.operation.target_kind
        if kind == "object":
            if self.step and self.resolve(self.step).key == self.choice.key and self.step.get("target"):
                return self.step["target"]
            if self.choice.entry is None:
                raise ValueError(tr("Önce bir nesne seç."))
            if self.embed:
                return self.embedded_target()["target"]
            if not self.choice.target:
                stored = self.inspector.add_catalog_target(self.choice.entry, self.choice.engine)
                return stored["id"]
            return self.choice.target
        if kind in TARGETS:
            index = self.target.currentIndex()
            text = self.target.currentText().strip()
            value = self.target.itemData(index) if index >= 0 and self.target.itemText(index) == text else text
            if not value:
                raise ValueError(tr("{} seç.", TARGETS[kind]))
            return value
        return ""

    def embedded_target(self):
        choice = self.choice
        if choice.target:
            return embedded(self.project, {"target": choice.target})
        first, *others = choice.entry["locators"]
        return {"target": {"engine": choice.engine, "locator": first, "alternatives": others},
                "catalog_id": choice.entry["id"], "object_name": choice.label}

    def built(self, *, focus=False):
        if self.operation is None:
            raise ValueError(tr("Önce bir işlem seç."))
        action, params = self.operation.build(self.form.values(focus=focus))
        timeout = None if self.timeout_box.isHidden() else read_timeout(self.timeout.text())
        if (self.choice.entry or {}).get("sensitive") and action in {"object.write", "object.append"}:
            before = (self.step or {}).get("params", {}).get("value")
            if params["value"] != before and not str(params["value"]).startswith("${"):
                raise ValueError(tr("Parolayı teste yazma. Bunun yerine ${env:RPA_TEST_PASSWORD} gibi bir ortam değişkeni kullan."))
        step = copy.deepcopy(self.step) if self.step else new_step(action)
        target = self.step_target()
        if step.get("target") != target:
            for key in ("catalog_id", "object_name"):
                step.pop(key, None)
        if (step.get("params") or {}).get("soft") is not None and action.startswith("assert."):
            params["soft"] = step["params"]["soft"]
        step.update(action=action, target=target, params=params)
        step.pop("timeout", None)
        if timeout is not None:
            step["timeout"] = timeout
        if self.embed and self.operation.target_kind == "object":
            step.update({key: value for key, value in self.embedded_target().items() if key != "copied_from"})
        return step

    def commit(self):
        if self.fresh or self.step is None:
            self.show_error("")
            return
        try:
            step = self.built()
        except (OSError, ValueError) as exc:
            shown = any(not editor.error.isHidden() for editor in self.form.fields.values())
            self.show_error("" if shown else str(exc))
            return
        self.show_error("")
        if step != self.step:
            self.step = copy.deepcopy(step)
            self.applied.emit(step)

    def add(self):
        try:
            step = self.built(focus=True)
        except (OSError, ValueError) as exc:
            shown = any(not editor.error.isHidden() for editor in self.form.fields.values())
            self.show_error("" if shown else str(exc))
            return
        self.show_error("")
        self.created.emit(step)
