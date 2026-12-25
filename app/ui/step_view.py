from pathlib import Path
from urllib.parse import urlsplit

from app.object_info import seconds as short_number
from app.web_catalog import display_name
from automation.colors import hex_color
from automation.labels import action_label
from automation.messages import explain
from automation.operations import describe
from app.language import tr
from .step_table import Cell
from .widgets import text_value

COLOR_CHECKS = {"assert.object_color", "assert.color"}
PICTURED = {"assert.object_image", "assert.screenshot", "vision.compare"}
SIMILAR = {"rengi_kontrol_et", "gorseli_karsilastir", "ekran_rengini_dogrula"}
KINDS = {
    "web.open": (tr("Tarayıcı"), "site"), "web.navigate": (tr("Sayfa geçişi"), "page"), "web.recorded_page": (tr("Sayfa geçişi"), "page"),
    "object.click": (tr("Tıklama"), "pick"), "object.double_click": (tr("Tıklama"), "pick"), "object.right_click": (tr("Tıklama"), "pick"),
    "object.write": (tr("Yazma"), "textbox"), "object.append": (tr("Yazma"), "textbox"), "object.clear": (tr("Yazma"), "textbox"),
    "object.select": (tr("Seçim"), "combobox"), "object.check": (tr("İşaretleme"), "check"), "object.uncheck": (tr("İşaretleme"), "check"),
    "object.press": (tr("Tuş"), "textbox"), "object.upload": (tr("Dosya"), "open"), "object.download": (tr("Dosya"), "open"),
    "object.drag": (tr("Sürükleme"), "pick"), "object.drag_by": (tr("Sürükleme"), "pick"), "web.scroll_to": (tr("Kaydırma"), "down"),
    "object.scroll_element_to": (tr("Kaydırma"), "down"), "runtime.wait": (tr("Bekleme"), "clock"), "comment": (tr("Not"), "text"),
}
FIXED = {"object.click": tr("Tek tıklama"), "object.double_click": tr("Çift tıklama"), "object.right_click": tr("Sağ tıklama"),
         "object.check": tr("İşaretle"), "object.uncheck": tr("İşareti kaldır"), "object.clear": tr("Temizle")}
BROWSERS = {"chrome": "Chrome", "msedge": "Edge"}


def kind(step):
    action = step.get("action", "")
    return KINDS.get(action) or ((tr("Kontrol"), "check") if action.startswith("assert.") else (action_label(action), "target"))


def decimal(value):
    return short_number(value).replace(".", ",") if isinstance(value, (int, float)) else str(value)


def short_url(url):
    parts = urlsplit(url)
    if parts.scheme in {"file", "project"}:
        name = url.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1]
        return name + ("?" + parts.query if parts.query else "") + ("#" + parts.fragment if parts.fragment else "")
    return url


def value_text(step):
    action, params = step.get("action", ""), step.get("params") or {}
    if action in FIXED:
        return FIXED[action]
    if action == "comment":
        return ""
    if action == "web.open":
        return BROWSERS.get(params.get("browser"), str(params.get("browser") or "Chrome"))
    if action in {"web.navigate", "web.recorded_page"}:
        return short_url(str(params.get("url", "")))
    if action == "runtime.wait":
        text = tr("{} saniye", decimal(params.get('seconds', 0)))
        return tr("En çok ") + text if params.get("until_next") else text
    if action in {"object.write", "object.append"}:
        value = str(params.get("value", ""))
        return tr("Gizli değer") if value.startswith("${env:") else f"“{value}”" if value else tr("Boş")
    operation, values = describe(action, params)
    if operation is None:
        return " · ".join(text_value(value) for value in params.values())
    shown = []
    for field in sorted(operation.fields, key=lambda field: field.name != "karsilastirma"):
        if field.name in values and (field.kind != "advanced" or not shown):
            value = values[field.name]
            if field.param == "minimum" and operation.name in SIMILAR:
                shown.append(tr("en az %{}", decimal(value)))
                continue
            label = next((choice[1] for choice in field.choices if choice[0] == value and type(choice[0]) is type(value)), None)
            shown.append(label or (", ".join(map(text_value, value)) if isinstance(value, list) else text_value(value)))
    separator = " " if operation.selector == "karsilastirma" else ", "
    return separator.join(text for text in shown if text)


def color_of(step):
    text = str((step.get("params") or {}).get("expected", ""))
    try:
        return hex_color(text) if step.get("action") in COLOR_CHECKS else ""
    except ValueError:
        return ""


def picture_of(step, project):
    if project is None:
        return ""
    target, params = step.get("target"), step.get("params") or {}
    try:
        path = params.get("reference") if step.get("action") in PICTURED else None
        if not path and isinstance(target, str) and target.startswith("images."):
            path = project.lookup("images", target.removeprefix("images."))[1].get("file")
        found = project.path(path) if path and "${" not in str(path) else None
        return str(found) if found and found.is_file() else ""
    except (OSError, ValueError):
        return ""


def value_cell(step, text, project=None, **style):
    swatch, picture = color_of(step), picture_of(step, project)
    if swatch and ", " in text:
        text = text.partition(", ")[2]
    elif swatch:
        text = ""
    if picture:
        text = text.replace(str((step.get("params") or {}).get("reference", "")), Path(picture).name)
    return Cell(text, swatch=swatch, picture=picture, **style)


RESULTS = {status: (label, glyph, color, False, "", background) for status, label, glyph, color, background in (
    ("RUNNING", tr("Çalışıyor"), "run", "focus", "selection"), ("PASS", tr("Geçti"), "check", "success", "success_bg"),
    ("FAIL", tr("Başarısız"), "close", "error", "error_bg"), ("ERROR", tr("Hata"), "close", "error", "error_bg"),
    ("CANCELLED", tr("Durduruldu"), "stop", "muted", "surface"), ("SKIP", tr("Atlandı"), "minimize", "muted", "surface"),
    ("DISABLED", tr("Kapalı"), "minimize", "muted", "surface"), ("", tr("Çalışmadı"), "minimize", "muted", "surface"))}
STATES = {"visible": (tr("Görünür"), tr("Gizli")), "enabled": (tr("Etkin"), tr("Devre dışı")), "exists": (tr("Sayfada var"), tr("Sayfada yok"))}
STATES.update(hidden=STATES["visible"], disabled=STATES["enabled"], not_exists=STATES["exists"])
UNTIMED = {"runtime.wait", "runtime.set", "runtime.log", "comment"}


def step_label(step):
    operation = describe(step["action"], step.get("params"))[0]
    return operation.label if operation else action_label(step["action"]) if step["action"] else tr("İşlem seçilmedi")


def actual_text(step, actual):
    name = step["action"].partition(".")[2]
    if name in STATES:
        return STATES[name][not actual]
    if actual is None:
        return tr("Nesne bulunamadı")
    operation, _ = describe(step["action"], step.get("params"))
    field = operation and next((field for field in operation.fields if field.param == "expected" and field.choices), None)
    if field:
        value = field.from_param(actual)
        return next((label for key, label, _ in field.choices if key == value), text_value(actual))
    if name == "object_image" and isinstance(actual, (int, float)):
        return tr("%{} benzer", decimal(actual))
    return text_value(actual) or tr("Boş")


def result_note(step, event):
    status, parts = event.get("status"), []
    if status == "FAIL" and "actual" in event:
        expected = value_text(step)
        if "${" in expected:
            expected = text_value(event.get("expected"))
        place = tr("Sayfada") if step["action"] not in {"assert.equal", "assert.range"} else tr("Bulunan")
        parts = [(tr("Beklenen: {}. {}: ", expected, place), "text"), (actual_text(step, event["actual"]), "strong")]
    elif status in {"FAIL", "ERROR"}:
        parts = [(explain(event.get("message") or ""), "error")]
    if parts and event.get("screenshot"):
        parts += [("   ", "text"), (tr("Ekran görüntüsünü aç"), "link")]
    return tuple(parts) or None


class StepNames:
    def __init__(self, inspector):
        catalog = inspector.catalog if inspector.engine == "web" else inspector.web_catalog
        self.objects = {item["id"]: item for item in catalog.items}
        self.pages = {inspector.replay_url(group["url"]): display_name(group) for group in catalog.groups.values()
                      if group.get("kind") == "page" and group.get("url")}
        self.catalog = catalog

    def object(self, step):
        action = step.get("action", "")
        if action in {"web.navigate", "web.recorded_page"}:
            url = str((step.get("params") or {}).get("url", ""))
            return self.pages.get(url) or short_url(url).split("?")[0] or tr("Sekme")
        if action == "web.open":
            return tr("Tarayıcıyı aç")
        if action == "runtime.wait":
            return step.get("description") or tr("Sonraki adımdan önce")
        if action == "comment":
            return step.get("description") or tr("Not")
        item = self.objects.get(step.get("catalog_id"))
        return display_name(item) if item else step.get("object_name") or step.get("description") or action_label(action)

    def page(self, steps, index):
        item = self.objects.get(steps[index].get("catalog_id"))
        if item:
            group = next((group for group in reversed(self.catalog.path_of(item)) if group["kind"] == "page"), None)
            if group:
                return display_name(group)
        for step in reversed(steps[:index + 1]):
            if step["action"] in {"web.navigate", "web.recorded_page"}:
                return self.object(step)
        return ""


class TestNames(StepNames):
    __test__ = False

    def __init__(self, project, inspector=None):
        if inspector:
            super().__init__(inspector)
        else:
            self.objects, self.pages, self.catalog = {}, {}, None
        self.saved, self.private = {}, set()
        for _, item in project.catalog("objects"):
            name = item.get("metadata", {}).get("name") or item.get("name") or item["key"]
            secret = item.get("metadata", {}).get("sensitive") or any(
                word in name.lower() for word in ("password", "secret", "token", "parola", "şifre"))
            for key in (item["id"], f'{item["engine"]}.{item["key"]}'):
                self.saved[key] = (name, item)
                if secret:
                    self.private.add(key)
        for _, item in project.catalog("images"):
            self.saved[f'images.{item["key"]}'] = (item.get("name") or item["key"], {**item, "engine": "vision"})

    def object(self, step):
        target = step.get("target")
        if isinstance(target, str) and target:
            return self.saved[target][0] if target in self.saved else target
        if isinstance(target, dict) and step.get("catalog_id") not in self.objects:
            return step.get("object_name") or step.get("description") or tr("Gömülü seçici")
        if step["action"] in {"web.navigate", "web.recorded_page", "comment"} or isinstance(target, dict):
            return super().object(step)
        return step.get("description", "")

    def value(self, step):
        target = step.get("target")
        if isinstance(target, str) and target in self.private and step["action"] in {"object.write", "object.append"}:
            return tr("Gizli değer")
        return value_text(step)
