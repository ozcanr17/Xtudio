import copy

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.project import new_step
from app.web_catalog import display_name
from automation.operations import CHECK, USE, describe, element_type, free_operations, object_operations, registry, type_label
from .delegates import TreeDelegate
from .object_panel import line, scroll_area
from .operation_form import FlowLayout, OperationForm, read_timeout
from .step_dialog import target_options
from .step_view import UNTIMED, decimal
from .theme import scaled
from .widgets import button, combo, glyph_button, heading, muted, set_flag

ROLE = Qt.ItemDataRole.UserRole
FREE = ("bekle", "sayfaya_git", "degisken_ata", "kutuphane_islevini_calistir", "ekranda_gorsel_bul", "sayfa_basligini_dogrula")
RARE = {"uzerine_gel", "odaklan", "tus_gonder"}
TARGETS = {"pattern": "Görsel", "function": "Kütüphane işlevi", "window": "Pencere"}
NEW, OLD = "Yeni adım ekle", "Seçili adım: {}"


class Choice:
    __slots__ = ("key", "label", "kind", "engine", "entry", "target", "url")

    def __init__(self, key, label, kind, engine="", entry=None, target="", url=""):
        self.key, self.label, self.kind, self.engine = key, label, kind, engine
        self.entry, self.target, self.url = entry, target, url


def section(title):
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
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

    def __init__(self, project, inspector=None, *, add_label="Adımı ekle", only_new=False):
        super().__init__()
        self.setProperty("panel", True)
        self.project, self.inspector, self.only_new = project, inspector, only_new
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
        top.setContentsMargins(15, 9, 12, 9)
        self.title = heading("")
        top.addWidget(self.title, 1)
        self.new_btn = button("Yeni adım", self.start_new)
        self.new_btn.setVisible(not only_new)
        top.addWidget(self.new_btn)
        self.close_btn = glyph_button("close", "Paneli kapat", self.closed.emit)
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
        self.build_parameters(layout, add_label)
        layout.addStretch()
        outer.addWidget(scroll_area(self.body), 1)
        if inspector:
            inspector.catalog_changed.connect(self.refresh)
            inspector.resources_changed.connect(self.refresh)
        self.refresh()
        if only_new:
            self.start_new()
        else:
            self.show_step(None)

    def build_objects(self, layout):
        box, content, top = section("Nesneyi seç")
        self.chosen = muted("")
        top.addWidget(self.chosen)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Katalogda ara")
        self.search.setAccessibleName("Katalogda ara")
        self.search.textChanged.connect(self.filter)
        content.addWidget(self.search)
        self.list = QTreeWidget()
        self.list.setAccessibleName("Nesne kataloğu")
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
        self.list.setFixedHeight(scaled(176))
        self.list.currentItemChanged.connect(self.picked)
        content.addWidget(self.list)
        self.empty = muted("Bu adla nesne yok. Nesneler ekranından ekleyebilirsin.")
        self.empty.setWordWrap(True)
        self.empty.hide()
        content.addWidget(self.empty)
        layout.addWidget(box)
        layout.addWidget(line())

    def build_operations(self, layout):
        box, content, _ = section("İşlemi seç")
        holder = QWidget()
        self.flow = FlowLayout()
        holder.setLayout(self.flow)
        content.addWidget(holder)
        self.group = QButtonGroup(self)
        layout.addWidget(box)
        layout.addWidget(line())

    def build_parameters(self, layout, add_label):
        box, content, _ = section("Parametreleri gir")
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
        timing.addWidget(muted("Zaman aşımı (sn)"))
        self.timeout = QLineEdit()
        self.timeout.setAccessibleName("Zaman aşımı (sn)")
        self.timeout.textEdited.connect(lambda *_: self.commit())
        timing.addWidget(self.timeout)
        self.form = OperationForm(2, self.timeout_box)
        self.form.changed.connect(self.commit)
        content.addWidget(self.form)
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        content.addWidget(self.error)
        self.add_btn = button(add_label, self.add, outline=True)
        content.addWidget(self.add_btn)
        self.note = muted("")
        self.note.setWordWrap(True)
        content.addWidget(self.note)
        self.dialog_btn = button("Gelişmiş adım ayarları…", self.dialog_requested.emit, quiet=True)
        content.addWidget(self.dialog_btn, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(box)

    def collect(self):
        result = [Choice("", "Nesne gerekmiyor", "Genel")]
        saved = set()
        catalog = self.inspector.web_catalog if self.inspector else None
        if catalog:
            for group in catalog.groups.values():
                if group.get("kind") == "page" and group.get("url"):
                    result.append(Choice("page:" + group["id"], display_name(group), "Sayfa", url=self.inspector.replay_url(group["url"])))
        try:
            objects = self.project.catalog("objects")
            images = self.project.catalog("images")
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
        entries += [Choice(f'images.{item["key"]}', item.get("name") or item["key"], "Görsel deseni", "vision", {}, f'images.{item["key"]}')
                    for _, item in images]
        return result + sorted(entries, key=lambda choice: choice.label.casefold())

    def refresh(self):
        try:
            choices = self.collect()
        except RuntimeError:
            return
        self.aliases = {}
        for _, item in self.project.catalog("objects"):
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
        self.chosen.setText(self.choice.label if self.choice else "")

    def resolve(self, step):
        target, action = step.get("target"), step["action"]
        if isinstance(target, dict) and target:
            key = step.get("catalog_id")
            if key in self.choices:
                return self.choices[key]
            linked = next((choice for choice in self.choices.values() if (choice.entry or {}).get("id") == key and key), None)
            return linked or Choice("embedded", step.get("object_name") or "Gömülü seçici", "Nesne", target.get("engine", "web"), {}, target)
        if isinstance(target, str) and target and (operation := describe(action, step.get("params"))[0]) and operation.target_kind == "object":
            key = self.aliases.get(target, target)
            return self.choices.get(key) or Choice("missing", target, "Projede yok", "web", {}, target)
        if action == "web.navigate":
            url = step["params"].get("url")
            return next((choice for choice in self.choices.values() if choice.url and choice.url == url), self.choices[""])
        return self.choices[""]

    def show_step(self, step, number=0):
        self.fresh, self.step = False, copy.deepcopy(step)
        self.title.setText(OLD.format(number) if step else "Adım seçilmedi")
        self.body.setVisible(step is not None)
        self.add_btn.hide()
        self.dialog_btn.show()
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

    def start_new(self):
        previous = self.choice
        self.fresh, self.step = True, None
        self.title.setText(NEW)
        self.body.show()
        self.add_btn.show()
        self.dialog_btn.hide()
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
        rare = [item for item in uses if item.topic == "Oku" or item.name in RARE]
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
        for item in shown:
            self.add_chip(item)
        if self.others:
            self.others_btn = button("Diğer…", self.open_others, quiet=True)
            self.others_btn.setProperty("chip", True)
            self.others_btn.setAccessibleName("Diğer işlemler")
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
        self.form.show_operation(operation, values, options=entry.get("options") or (), secret=bool(entry.get("sensitive")), project=self.project)
        kind = operation.target_kind if operation else ""
        self.target_box.setVisible(kind in TARGETS)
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
            self.note.setText("Not adımı çalıştırılmaz. Metnini gelişmiş ayarlardan değiştirebilirsin.")
        elif operation is None:
            self.note.setText("Bu adımın değerleri gelişmiş ayarlardan düzenlenir.")
        else:
            self.note.setText("Değişiklikler seçili adıma hemen işlenir." if not self.fresh else "")
        self.note.setVisible(bool(self.note.text()))

    def default_timeout(self):
        from app.project import read_json
        path = self.project.path("configuration/execution.json")
        return (read_json(path) if path.is_file() else {}).get("timeout", 10)

    def picked(self, item, _=None):
        if item is None:
            return
        choice = self.choices[item.data(0, ROLE)]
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
            if choice.url:
                values = None
        self.show_choice(keep or (frequent or others)[0], values)
        self.commit()
        self.choice_changed.emit()

    def choose(self, name):
        if self.operation is None or self.operation.name != name:
            self.show_operation(self.operations[name])
            self.commit()

    def open_others(self):
        menu = QMenu(self)
        for group in (USE, CHECK):
            menu.addSection(group)
            for operation in sorted((item for item in self.others if item.group == group), key=lambda item: item.label):
                menu.addAction(operation.label, lambda key=operation.name: self.choose(key))
        menu.exec(self.others_btn.mapToGlobal(self.others_btn.rect().bottomLeft()))

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        set_flag(self.timeout, "invalid", "Zaman aşımı" in message)

    def step_target(self):
        kind = self.operation.target_kind
        if kind == "object":
            if self.step and self.resolve(self.step).key == self.choice.key and self.step.get("target"):
                return self.step["target"]
            if self.choice.entry is None:
                raise ValueError("Önce bir nesne seç.")
            if not self.choice.target:
                stored = self.inspector.add_catalog_target(self.choice.entry)
                return stored["id"]
            return self.choice.target
        if kind in TARGETS:
            index = self.target.currentIndex()
            text = self.target.currentText().strip()
            value = self.target.itemData(index) if index >= 0 and self.target.itemText(index) == text else text
            if not value:
                raise ValueError(f"{TARGETS[kind]} seç.")
            return value
        return ""

    def built(self, *, focus=False):
        if self.operation is None:
            raise ValueError("Önce bir işlem seç.")
        action, params = self.operation.build(self.form.values(focus=focus))
        timeout = None if self.timeout_box.isHidden() else read_timeout(self.timeout.text())
        if (self.choice.entry or {}).get("sensitive") and action in {"object.write", "object.append"}:
            before = (self.step or {}).get("params", {}).get("value")
            if params["value"] != before and not str(params["value"]).startswith("${"):
                raise ValueError("Parolayı teste yazma. Bunun yerine ${env:RPA_TEST_PASSWORD} gibi bir ortam değişkeni kullan.")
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
