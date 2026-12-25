"""Add or edit one test step with only its relevant controls."""
from __future__ import annotations

import copy
import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from app.project import new_step
from automation.actions import ACTIONS
from .labels import action_label, field_label
from .widgets import button, combo, heading, muted, scalar, text_value

FAMILIES = (
    ("Sık kullanılanlar", ("object.click", "object.write", "assert.visible", "assert.text",
                           "object.wait_visible", "web.navigate", "runtime.wait", "assert.equal")),
    ("Tüm işlemler", ()),
    ("Nesne işlemleri", "object."), ("Tarayıcı", "web."), ("Doğrulama", "assert."),
    ("Windows", "windows."), ("Görsel ve video", "vision."), ("Ses", "audio."),
    ("Kütüphane ve akış", ("library.call", "runtime.set", "runtime.wait", "runtime.log", "comment")),
)
REQUIRED = {
    "web.navigate": ("url",), "web.history": ("direction",), "web.viewport": ("width", "height"),
    "web.storage": ("area",), "web.screenshot": ("path",),
    "object.write": ("value",), "object.append": ("value",), "object.select": ("value",),
    "object.press": ("value",), "object.read_attribute": ("value",), "object.read_css": ("value",),
    "object.drag": ("destination",), "object.drag_by": ("x", "y"),
    "object.upload": ("value",), "object.download": ("value",), "object.screenshot": ("value",),
    "object.scroll": ("value",), "object.scroll_element_to": ("point",), "object.cell": ("row", "column"),
    "runtime.wait": ("seconds",), "runtime.set": ("name", "value"), "runtime.log": ("message",),
    "assert.equal": ("expected", "actual"), "assert.range": ("minimum", "maximum", "actual"),
    "assert.text": ("expected",), "assert.text_contains": ("expected",), "assert.value": ("expected",),
    "assert.css": ("value", "expected"), "assert.attribute": ("value", "expected"),
    "assert.title": ("expected",), "assert.url": ("expected",), "assert.color": ("expected",),
    "windows.launch": ("executable",), "windows.window": ("operation",), "windows.keyboard": ("keys",),
    "vision.video_find": ("source",), "vision.compare": ("reference",),
}
TEXT_FIELDS = {
    "url", "browser", "text", "message", "operation", "direction", "policy", "path", "executable",
    "keys", "by", "region", "destination", "lang", "area", "reference", "endpoint", "profile", "name",
}


def field_value(action, key, value):
    if key in TEXT_FIELDS or (key == "value" and action in {
        "object.write", "object.append", "object.press", "object.read_attribute", "object.read_css",
        "object.upload", "object.download", "object.screenshot", "assert.css", "assert.attribute",
    }):
        return value
    return scalar(value)


def target_options(project, kind):
    if kind == "object":
        rows = [(f'{item.get("name") or item["key"]}  ·  {item["engine"]}', item["id"])
                for _, item in project.catalog("objects")]
        return rows + target_options(project, "pattern")
    if kind == "pattern":
        return [(f'{item.get("name") or item["key"]}  ·  Görsel', f'images.{item["key"]}')
                for _, item in project.catalog("images")]
    if kind == "function":
        from app.libraries import functions
        return [(f"{name}({parameters})", name) for name, parameters, _ in functions(project)]
    if kind == "window":
        return [(item["window"], item["window"]) for _, item in project.catalog("regions") if item.get("window")]
    return []


class StepDialog(QDialog):
    def __init__(self, project, original, parent, *, preferred_action="", preferred_target=""):
        super().__init__(parent)
        self.setWindowTitle("Adımı düzenle" if original else "Adım ekle")
        self.resize(530, 505)
        self.project = project
        self.original = copy.deepcopy(original)
        self.preferred_target = preferred_target
        self.result_step = None
        self.last_action = ""
        self.fields = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)
        layout.addWidget(heading(self.windowTitle()))
        controls = QFormLayout()
        controls.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.category = combo([name for name, _ in FAMILIES])
        self.action = combo(editable=True)
        self.action.lineEdit().setReadOnly(False)
        self.action.lineEdit().setPlaceholderText("İşlem ara veya listeden seç")
        controls.addRow("İşlem grubu", self.category)
        controls.addRow("1   İşlem", self.action)
        layout.addLayout(controls)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        contents = QVBoxLayout(body)
        contents.setContentsMargins(0, 3, 8, 3)
        self.fields_heading = heading("2  Hedef ve değerler")
        contents.addWidget(self.fields_heading)
        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        contents.addLayout(self.form)
        self.description = QLineEdit((self.original or {}).get("description", ""))
        self.description.setPlaceholderText("İsteğe bağlı")
        naming = QFormLayout()
        naming.addRow("Adım açıklaması", self.description)
        contents.addLayout(naming)
        self.advanced_switch = QCheckBox("Gelişmiş ayarları göster")
        contents.addWidget(self.advanced_switch)
        self.advanced = QWidget()
        advanced_form = QFormLayout(self.advanced)
        advanced_form.setContentsMargins(0, 2, 0, 0)
        self.advanced_values = {}
        for key, label in (("timeout", "Zaman aşımı (sn)"), ("retries", "Yeniden deneme"),
                           ("store", "Sonucu değişkene kaydet"), ("group", "Adım grubu"),
                           ("expected", "Beklenen sonuç (not)")):
            value = QLineEdit(text_value((self.original or {}).get(key, "")))
            advanced_form.addRow(label, value)
            self.advanced_values[key] = value
        self.failure = combo(["Durdur", "Devam et"])
        self.failure.setCurrentIndex(int((self.original or {}).get("on_failure") == "continue"))
        advanced_form.addRow("Hata durumunda", self.failure)
        for key, label, default in (
            ("enabled", "Adım etkin", True), ("breakpoint", "Kesme noktası", False),
            ("retry_unsafe", "Yan etkili işlemlere yeniden deneme izni ver", False),
        ):
            field = QCheckBox(label)
            field.setChecked((self.original or {}).get(key, default))
            advanced_form.addRow(field)
            self.advanced_values[key] = field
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
        bar.addWidget(button("Vazgeç", self.reject))
        self.apply_btn = button("Adımı kaydet" if original else "Adımı ekle", self.confirm, primary=True)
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
        if key == self.last_action and self.form.rowCount():
            return
        self.last_action = key
        while self.form.rowCount():
            self.form.removeRow(0)
        self.fields.clear()
        self.target = None
        self.fields_heading.setVisible(bool(key and key != "comment"))
        self.apply_btn.setEnabled(bool(key))
        self.feedback.setText("")
        if not key or key not in ACTIONS:
            return
        action = ACTIONS[key]
        previous = self.original or {}
        if action.target:
            self.target = combo(editable=True)
            self.target.addItem("", "")
            for name, value in target_options(self.project, action.target):
                self.target.addItem(name, value)
            target = previous.get("target", self.preferred_target)
            index = self.target.findData(target) if isinstance(target, str) else -1
            if index >= 0:
                self.target.setCurrentIndex(index)
            elif target:
                label = "Gömülü seçici" if isinstance(target, dict) else target
                self.target.addItem(label, target)
                self.target.setCurrentIndex(self.target.count() - 1)
            self.target.lineEdit().setPlaceholderText("Kayıtlı öğe seçin veya hedefi yazın")
            self.form.addRow("Hedef", self.target)
        for name in action.params:
            params = previous.get("params", {})
            if key == "object.select" and name == "by":
                value = combo()
                for label, method in (("Görünen etiket", "label"), ("HTML değeri", "value"), ("Sıra (0’dan başlar)", "index")):
                    value.addItem(label, method)
                value.setCurrentIndex(max(0, value.findData(params.get(name, "label"))))
                self.fields[name] = value
                self.form.addRow(field_label(name, key), value)
                continue
            value = QLineEdit(text_value(params.get(name, "")))
            value.setPlaceholderText("Gerekli" if name in REQUIRED.get(key, ()) else "İsteğe bağlı")
            if key == "object.write" and "password" in str(previous.get("target", "")).lower():
                value.setEchoMode(QLineEdit.EchoMode.Password)
            self.fields[name] = value
            self.form.addRow(field_label(name, key), value)

    def confirm(self):
        key = self.action.currentData()
        if not key:
            return
        if self.action.currentText() != self.action.itemText(self.action.currentIndex()):
            self.feedback.setText("Listeden bir işlem seçin.")
            self.action.setFocus()
            return
        step = copy.deepcopy(self.original) if self.original is not None else new_step(key)
        params = step.get("params", {}) if key == step.get("action") else {}
        params = dict(params)
        target = ""
        if self.target:
            text = self.target.currentText().strip()
            target = self.target.currentData() if self.target.currentText() == self.target.itemText(
                self.target.currentIndex()) else text
            if not target:
                self.feedback.setText("Bu işlem için bir hedef seçin.")
                self.target.setFocus()
                return
        for name, field in self.fields.items():
            text = field.currentData() if key == "object.select" and name == "by" else field.text()
            if text:
                params[name] = field_value(key, name, text)
            elif name in REQUIRED.get(key, ()) and not (name == "value" and key in {"object.write", "object.append"}):
                self.feedback.setText(f"{field_label(name, key)} alanını doldurun.")
                field.setFocus()
                return
            elif name == "value" and key in {"object.write", "object.append"}:
                params[name] = ""
            else:
                params.pop(name, None)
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
                    self.feedback.setText("Pozitif bir süre ve 0–20 arasında tam sayı yeniden deneme girin.")
                    field.setFocus()
                    return
                step[name] = value
            else:
                step[name] = text
        if "on_failure" in step or self.failure.currentIndex():
            step["on_failure"] = "continue" if self.failure.currentIndex() else "stop"
        self.result_step = step
        self.accept()
