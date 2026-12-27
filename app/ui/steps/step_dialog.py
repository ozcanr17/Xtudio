"""Add or edit one test step with only its relevant controls."""
from __future__ import annotations

import copy
import math
import os

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from app.projects.libraries import parameters
from app.projects.project import new_step
from automation.actions import ACTIONS
from app.language import tr
from app.ui.components.labels import action_label
from app.ui.components.passwords import home_of
from app.ui.steps.operation_form import OperationForm
from automation.operations import IMAGE_NAMES, LibraryOperation, describe, is_image, registry
from automation.privacy import secret_object
from automation.windows import Windows
from app.ui.components.sheet import Sheet
from app.ui.components.widgets import button, combo, heading, muted, scalar, text_value

FAMILIES = (
    (tr("Sık kullanılanlar"), ("object.click", "object.write", "assert.visible", "assert.text",
                           "object.wait_visible", "web.navigate", "runtime.wait", "assert.equal")),
    (tr("Tüm işlemler"), ()),
    (tr("Nesne işlemleri"), "object."), (tr("Tarayıcı"), "web."), (tr("Doğrulama"), "assert."),
    (tr("Windows"), "windows."), (tr("Görsel ve video"), "vision."), (tr("Ses"), "audio."),
    (tr("Koşul ve tekrar"), "flow."),
    (tr("Kütüphane ve akış"), ("library.call", "runtime.set", "data.part", "data.calculate", "data.make", "runtime.wait", "runtime.log", "comment")),
)

def target_options(project, kind):
    if kind == "object":
        rows = [(f'{item.get("name") or item["key"]}  ·  {item["engine"]}', item["id"])
                for _, item in project.catalog("objects")]
        return rows + target_options(project, "pattern")
    if kind == "pattern":
        return [(tr("{}  ·  Görsel", item.get("name") or item["key"]), f'images.{item["key"]}')
                for _, item in project.catalog("images")]
    if kind == "function":
        from app.projects.libraries import functions
        return [(f"{name}({parameters})", name) for name, parameters, _ in functions(project)]
    if kind == "window":
        names = [entry["title"] for entry in Windows.open_windows() if entry["process"] != os.getpid()]
        names += [item["window"] for _, item in project.catalog("regions") if item.get("window")]
        return [(name, name) for name in dict.fromkeys(names)]
    return []


def called(project, operation, target):
    found = parameters(project, target) if operation.target_kind == "function" and isinstance(target, str) else None
    return LibraryOperation(operation, *found) if found else operation


def operation_of(action, params, target):
    image = is_image(target)
    found = describe(action, params, IMAGE_NAMES if image else ())[0]
    if found and params and not found.fixed:
        return found
    choices = [item for item in registry().values() if action in item.actions.values() and not item.fixed]
    return next((item for item in choices if (item.name in IMAGE_NAMES) == image), choices[0] if choices else found)


FAILURES = (None, "stop", "continue")


class StepDialog(Sheet):
    careful = True

    def __init__(self, project, original, parent, *, preferred_action="", preferred_target=""):
        super().__init__(parent, tr("Adımı düzenle") if original else tr("Adım ekle"), 560, 540)
        self.project = project
        self.original = copy.deepcopy(original)
        self.preferred_target = preferred_target
        self.result_step = None
        self.last_action = ""
        layout = self.body
        controls = QFormLayout()
        controls.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.category = combo([name for name, _ in FAMILIES])
        self.action = combo(editable=True)
        self.action.lineEdit().setReadOnly(False)
        self.action.lineEdit().setPlaceholderText(tr("İşlem ara veya listeden seç"))
        controls.addRow(tr("İşlem grubu"), self.category)
        controls.addRow(tr("İşlem"), self.action)
        controls.setContentsMargins(0, 0, 8, 0)
        layout.addLayout(controls)
        self.forms = [controls]

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        contents = QVBoxLayout(body)
        contents.setContentsMargins(0, 3, 8, 3)
        self.fields_heading = heading(tr("Hedef ve değerler"))
        contents.addWidget(self.fields_heading)
        self.target_form = QFormLayout()
        self.target_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        contents.addLayout(self.target_form)
        self.form = OperationForm(2)
        contents.addWidget(self.form)
        self.description = QLineEdit((self.original or {}).get("description", ""))
        self.description.setPlaceholderText(tr("İsteğe bağlı"))
        naming = QFormLayout()
        naming.addRow(tr("Adım açıklaması"), self.description)
        contents.addLayout(naming)
        self.advanced_switch = QCheckBox(tr("Gelişmiş ayarları göster"))
        contents.addWidget(self.advanced_switch)
        self.advanced = QWidget()
        advanced_form = QFormLayout(self.advanced)
        advanced_form.setContentsMargins(0, 2, 0, 0)
        self.advanced_values = {}
        for key, label in (("timeout", tr("Zaman aşımı (sn)")), ("retries", tr("Yeniden deneme")),
                           ("store", tr("Sonucu değişkene kaydet")), ("group", tr("Adım grubu")),
                           ("expected", tr("Beklenen sonuç (not)"))):
            value = QLineEdit(text_value((self.original or {}).get(key, "")))
            advanced_form.addRow(label, value)
            self.advanced_values[key] = value
        self.failure = combo([tr("Genel ayara uy"), tr("Hatada dur"), tr("Hatada devam et")])
        self.failure.setCurrentIndex(FAILURES.index((self.original or {}).get("on_failure")) if (self.original or {}).get("on_failure") in FAILURES else 0)
        advanced_form.addRow(tr("Hata durumunda"), self.failure)
        for key, label, default in (
            ("enabled", tr("Adım etkin"), True), ("breakpoint", tr("Bu adımdan önce dur ve bekle"), False),
            ("finish", tr("Testi bu adımdan sonra bitir"), False),
            ("retry_unsafe", tr("Yan etkili işlemlere yeniden deneme izni ver"), False),
        ):
            field = QCheckBox(label)
            field.setChecked((self.original or {}).get(key, default))
            advanced_form.addRow(field)
            self.advanced_values[key] = field
        self.forms += [self.target_form, naming, advanced_form]
        for form in self.forms:
            form.setHorizontalSpacing(12)
        contents.addWidget(self.advanced)
        contents.addStretch()
        self.advanced.hide()
        self.advanced_switch.toggled.connect(self.advanced.setVisible)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        self.feedback = muted("")
        self.feedback.setWordWrap(True)
        self.feedback.setProperty("error", True)
        layout.addWidget(self.feedback)
        bar = QHBoxLayout()
        bar.addStretch()
        bar.addWidget(button(tr("Vazgeç"), self.reject))
        self.apply_btn = button(tr("Adımı kaydet") if original else tr("Adımı ekle"), self.confirm, primary=True)
        self.apply_btn.setDefault(True)
        bar.addWidget(self.apply_btn)
        layout.addLayout(bar)
        self.category.currentIndexChanged.connect(self.populate_actions)
        self.action.currentIndexChanged.connect(self.rebuild)
        self.populate_actions(preferred=(self.original or {}).get("action", preferred_action))
        self.action.setFocus()

    def populate_actions(self, *_args, preferred=""):
        selected = preferred or self.action.currentData()
        group = FAMILIES[self.category.currentIndex()][1]
        if preferred and preferred not in group and self.category.currentIndex() == 0:
            self.category.blockSignals(True)
            self.category.setCurrentIndex(1)
            self.category.blockSignals(False)
            group = ()
        keys = ([key for key in ACTIONS if key.startswith(group)] if isinstance(group, str)
                else list(group or (*ACTIONS, "comment")))
        if group != FAMILIES[0][1]:
            keys.sort(key=action_label)
        if selected and selected not in keys and preferred:
            keys.append(selected)
        self.action.blockSignals(True)
        self.action.clear()
        self.action.addItem("", "")
        for key in keys:
            self.action.addItem(action_label(key), key)
        self.action.setCurrentIndex(max(0, self.action.findData(selected)))
        self.action.blockSignals(False)
        self.rebuild()

    def rebuild(self, *_):
        key = self.action.currentData() or ""
        if key == self.last_action:
            return
        QTimer.singleShot(0, self, self.level_labels)
        self.last_action = key
        while self.target_form.rowCount():
            self.target_form.removeRow(0)
        self.target = None
        self.fields_heading.setVisible(bool(key and key != "comment"))
        self.apply_btn.setEnabled(bool(key))
        self.feedback.setText("")
        if key in ACTIONS and ACTIONS[key].target:
            self.show_target(ACTIONS[key].target)
        self.show_fields()

    def show_target(self, kind):
        self.target = combo(editable=True)
        self.target.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.target.setMinimumContentsLength(10)
        self.fill_target(kind, (self.original or {}).get("target", self.preferred_target))
        if kind == "window":
            self.target.before_popup = lambda: self.fill_target(kind, self.chosen_target())
        self.target.lineEdit().setPlaceholderText(tr("Listeden seç"))
        if kind == "function":
            self.target.currentTextChanged.connect(lambda *_: self.show_fields())
        self.target_form.addRow({"window": tr("Pencere"), "function": tr("Kütüphane işlevi"), "pattern": tr("Görsel")}.get(kind, tr("Nesne")), self.target)

    def fill_target(self, kind, target):
        with QSignalBlocker(self.target):
            self.target.clear()
            self.target.addItem("", "")
            for name, value in target_options(self.project, kind):
                self.target.addItem(name, value)
            index = self.target.findData(target) if isinstance(target, str) else -1
            if index < 0 and target:
                self.target.addItem(tr("Gömülü seçici") if isinstance(target, dict) else target, target)
                index = self.target.count() - 1
            self.target.setCurrentIndex(max(0, index))

    def chosen_target(self):
        index, text = self.target.currentIndex(), self.target.currentText().strip()
        return self.target.itemData(index) if index >= 0 and self.target.itemText(index).strip() == text else text

    def show_fields(self):
        key, previous = self.last_action, self.original or {}
        same = key == previous.get("action")
        params = {name: value for name, value in (previous.get("params") or {}).items() if name != "soft"} if same else {}
        target = self.chosen_target() if self.target else ""
        self.variant, self.kept = None, {}
        if key not in ACTIONS:
            self.form.show_operation(None)
            return
        operation = operation_of(key, params, target)
        if operation is None:
            self.form.show_operation(None)
            return
        operation = called(self.project, operation, target)
        values = operation.read(key, params)
        if values is None:
            values = {field.name: field.from_param(params[field.param]) for field in operation.fields if field.param in params}
            self.kept = {name: value for name, value in params.items() if name not in {field.param for field in operation.fields}}
        self.variant = next((name for name, action in operation.actions.items() if action == key), None)
        self.form.show_operation(operation, values if same else None, project=self.project, complete=True, hidden=(operation.selector,) if operation.selector else (),
                                 secret=self.private(target) and key in {"object.write", "object.append"})

    def private(self, target):
        try:
            item = self.project.lookup("objects", target)[1] if isinstance(target, str) and target and not is_image(target) else {}
        except (OSError, ValueError):
            return False
        self.form.address = home_of(self.project, item.get("engine"), item.get("metadata"))
        return secret_object(item)

    def level_labels(self):
        labels = [item.widget() for form in self.forms for row in range(form.rowCount())
                  if (item := form.itemAt(row, QFormLayout.ItemRole.LabelRole)) and item.widget()]
        width = max(label.sizeHint().width() for label in labels)
        for label in labels:
            label.setFixedWidth(width)

    def confirm(self):
        key = self.action.currentData()
        if not key:
            return
        if self.action.currentText() != self.action.itemText(self.action.currentIndex()):
            self.feedback.setText(tr("Listeden bir işlem seç."))
            self.action.setFocus()
            return
        step = copy.deepcopy(self.original) if self.original is not None else new_step(key)
        target = ""
        if self.target:
            target = self.chosen_target()
            if not target:
                self.feedback.setText(tr("Bu işlem için bir hedef seç."))
                self.target.setFocus()
                return
        params = {}
        if operation := self.form.operation:
            try:
                values = self.form.values()
                params = operation.build({**values, operation.selector: self.variant} if operation.selector else values)[1]
            except ValueError as exc:
                self.feedback.setText(str(exc))
                return
        soft = {"soft": True} if key.startswith("assert.") and ((self.original or {}).get("params") or {}).get("soft") else {}
        params = {**self.kept, **params, **soft}
        step.update(action=key, target=target, params=params, description=self.description.text().strip())
        for name, field in self.advanced_values.items():
            if isinstance(field, QCheckBox):
                default = name == "enabled"
                if name in step or field.isChecked() != default:
                    step[name] = field.isChecked()
                continue
            text = field.text().strip()
            if not text:
                step.pop(name, None)
                continue
            if name in {"timeout", "retries"}:
                value = scalar(text)
                if (type(value) not in (int, float) or not math.isfinite(value)
                        or (name == "timeout" and value <= 0)
                        or (name == "retries" and (type(value) is not int or not 0 <= value <= 20))):
                    self.advanced_switch.setChecked(True)
                    self.feedback.setText(tr("Pozitif bir süre ve 0–20 arasında tam sayı yeniden deneme gir."))
                    field.setFocus()
                    return
                step[name] = value
            else:
                step[name] = text
        step.pop("on_failure", None)
        if self.failure.currentIndex():
            step["on_failure"] = FAILURES[self.failure.currentIndex()]
        self.result_step = step
        self.accept()
