from urllib.parse import urlsplit

from app.object_info import seconds as short_number
from app.web_catalog import display_name
from automation.labels import action_label
from automation.operations import describe
from .widgets import text_value

KINDS = {
    "web.open": ("Tarayıcı", "site"), "web.navigate": ("Sayfa geçişi", "page"), "web.recorded_page": ("Sayfa geçişi", "page"),
    "object.click": ("Tıklama", "pick"), "object.double_click": ("Tıklama", "pick"), "object.right_click": ("Tıklama", "pick"),
    "object.write": ("Yazma", "textbox"), "object.append": ("Yazma", "textbox"), "object.clear": ("Yazma", "textbox"),
    "object.select": ("Seçim", "combobox"), "object.check": ("İşaretleme", "check"), "object.uncheck": ("İşaretleme", "check"),
    "object.press": ("Tuş", "textbox"), "object.upload": ("Dosya", "open"), "object.download": ("Dosya", "open"),
    "object.drag": ("Sürükleme", "pick"), "object.drag_by": ("Sürükleme", "pick"), "web.scroll_to": ("Kaydırma", "down"),
    "object.scroll_element_to": ("Kaydırma", "down"), "runtime.wait": ("Bekleme", "clock"), "comment": ("Not", "text"),
}
FIXED = {"object.click": "Tek tıklama", "object.double_click": "Çift tıklama", "object.right_click": "Sağ tıklama",
         "object.check": "İşaretle", "object.uncheck": "İşareti kaldır", "object.clear": "Temizle"}
BROWSERS = {"chrome": "Chrome", "msedge": "Edge"}


def kind(step):
    action = step.get("action", "")
    return KINDS.get(action) or (("Kontrol", "check") if action.startswith("assert.") else (action_label(action), "target"))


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
        text = f"{decimal(params.get('seconds', 0))} saniye"
        return "En çok " + text if params.get("until_next") else text
    if action in {"object.write", "object.append"}:
        value = str(params.get("value", ""))
        return "Gizli değer" if value.startswith("${env:") else f"“{value}”" if value else "Boş"
    operation, values = describe(action, params)
    if operation is None:
        return " · ".join(text_value(value) for value in params.values())
    shown = []
    for field in operation.fields:
        if field.name in values and (field.kind != "advanced" or not shown):
            value = values[field.name]
            label = next((choice[1] for choice in field.choices if choice[0] == value and type(choice[0]) is type(value)), None)
            shown.append(label or (", ".join(map(text_value, value)) if isinstance(value, list) else text_value(value)))
    return ", ".join(text for text in shown if text)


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
            return self.pages.get(url) or short_url(url).split("?")[0] or "Sekme"
        if action == "web.open":
            return "Tarayıcıyı aç"
        if action == "runtime.wait":
            return step.get("description") or "Sonraki adımdan önce"
        if action == "comment":
            return step.get("description") or "Not"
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
