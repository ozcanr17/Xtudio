from pathlib import Path
from urllib.parse import urlsplit

from app.browser.object_info import seconds as short_number
from app.projects.project import read_json
from app.browser.web_catalog import display_name, page_label, short_text, step_page
from automation import passwords
from automation.colors import hex_color
from automation.keys import shown_keys
from automation.labels import action_label
from automation.messages import explain
from automation.names import record_name
from automation.privacy import secret_object
from automation.operations import IMAGE_TIMEOUT, describe_step, is_image
from automation.reporting import waits_look
from automation.steps import CONDITIONS, FIRST, HEADERS, LOOPS, OTHERWISE, SHARED, is_condition, patience

from app.language import tr
from app.projects.image_links import picture_for
from app.projects.image_store import screen_label
from automation.vision import monitor_number
from app.ui.steps.step_table import Cell
from app.ui.components.widgets import text_value

COLOR_CHECKS = {"assert.object_color", "assert.color"}
PICTURED = {"assert.object_image", "assert.screenshot", "vision.compare"}
SIMILAR = {"rengi_kontrol_et", "gorseli_karsilastir", "ekran_rengini_dogrula"}
PAGES = {"web.navigate": tr("Sayfayı aç"), "web.recorded_page": tr("Açılana kadar bekle")}
MUST_OPEN = tr("Açılmalı")
KINDS = {
    "web.open": (tr("Tarayıcı"), "browser"), "web.navigate": (tr("Sayfa geçişi"), "page"), "web.recorded_page": (tr("Sayfa geçişi"), "page"),
    "object.click": (tr("Tıklama"), "pick"), "object.double_click": (tr("Tıklama"), "pick"), "object.right_click": (tr("Tıklama"), "pick"), "object.middle_click": (tr("Tıklama"), "pick"), "object.hold": (tr("Tıklama"), "pick"),
    "object.write": (tr("Yazma"), "textbox"), "object.append": (tr("Yazma"), "textbox"), "object.clear": (tr("Yazma"), "textbox"),
    "web.tab": (tr("Sekme"), "tabs"), "object.open_tab": (tr("Yeni sekme"), "tabs"),
    "object.select": (tr("Seçim"), "combobox"), "object.check": (tr("İşaretleme"), "checkbox"), "object.uncheck": (tr("İşaretleme"), "checkbox"),
    "object.press": (tr("Tuş"), "textbox"), "object.upload": (tr("Dosya"), "upload"), "object.download": (tr("Dosya"), "download"),
    "object.drag": (tr("Sürükleme"), "pick"), "object.drag_by": (tr("Sürükleme"), "pick"), "web.scroll_to": (tr("Kaydırma"), "down"),
    "object.click_row": (tr("Tıklama"), "pick"), "data.line": (tr("Dosya"), "download"), "data.pdf_text": (tr("Okuma"), "text"), "data.request": ("API", "link"), "object.cell": (tr("Okuma"), "table"), "object.row_count": (tr("Okuma"), "table"),
    "object.scroll_element_to": (tr("Kaydırma"), "down"), "runtime.wait": (tr("Bekleme"), "clock"), "comment": (tr("Not"), "text"),
    "object.wait_visible": (tr("Bekleme"), "clock"), "object.wait_hidden": (tr("Bekleme"), "clock"), "object.hover": (tr("Üzerine gelme"), "pick"),
    "library.call": (tr("Kütüphane"), "group"), "web.close": (tr("Tarayıcı"), "browser"), "web.window": (tr("Tarayıcı"), "browser"),
    "web.zoom": (tr("Tarayıcı"), "browser"), "web.viewport": (tr("Tarayıcı"), "browser"), "web.dialog": (tr("Tarayıcı"), "browser"),
    "web.storage": (tr("Tarayıcı"), "browser"), "web.history": (tr("Sayfa geçişi"), "page"), "web.press": (tr("Tuş"), "textbox"),
    "web.type": (tr("Yazma"), "textbox"), "web.wheel": (tr("Kaydırma"), "down"), "web.wait_load": (tr("Bekleme"), "clock"), "web.wait_text": (tr("Bekleme"), "clock"),
    "web.pdf": (tr("Dosya"), "download"), "web.dialog_text": (tr("Okuma"), "text"), "windows.type_text": (tr("Yazma"), "textbox"),
    "web.screenshot": (tr("Görüntü"), "image"), "web.url": (tr("Okuma"), "text"), "web.title": (tr("Okuma"), "text"),
    SHARED: (tr("Adım seti"), "group"), **{action: (tr("Değişken"), "variable") for action in ("runtime.set", "data.part", "data.calculate", "data.make")}, "runtime.log": (tr("Günlük"), "text"),
    **{action: (tr("Koşul (If)"), "tree") for action in CONDITIONS}, OTHERWISE: (tr("Değilse (Else)"), "tree"), FIRST: (tr("Alternatifler"), "tree"), **{action: (tr("Döngü (Loop)"), "refresh") for action in LOOPS},
}
FAMILIES = (("assert.", (tr("Kontrol"), "check")), ("vision.click_text", (tr("Tıklama"), "pick")), ("vision.", (tr("Görsel"), "image")), ("audio.", (tr("Ses"), "audio")),
            ("windows.", (tr("Windows"), "windows")), ("web.", (tr("Tarayıcı"), "browser")), ("object.read", (tr("Okuma"), "text")))
FIXED = {"object.click": tr("Tek tıklama"), "object.double_click": tr("Çift tıklama"), "object.right_click": tr("Sağ tıklama"), "object.middle_click": tr("Orta tuşla tıklama"),
         "object.check": tr("İşaretle"), "object.uncheck": tr("İşareti kaldır"), "object.clear": tr("Temizle")}
SPOKEN = {"", "web.open", "web.navigate", "web.recorded_page", "runtime.wait", "comment"}
BROWSERS = {"chrome": "Chrome", "msedge": "Edge"}


def kind(step):
    action = step.get("action", "")
    if is_condition(step):
        return KINDS["flow.if_visible"]
    if not action:
        return tr("Boş adım"), "target"
    return KINDS.get(action) or next((look for prefix, look in FAMILIES if action.startswith(prefix)), (action_label(action), "target"))


def decimal(value):
    return short_number(value).replace(".", ",") if isinstance(value, (int, float)) else str(value)


def short_url(url):
    parts = urlsplit(url)
    if parts.scheme in {"file", "project"}:
        name = url.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1]
        return name + ("?" + parts.query if parts.query else "") + ("#" + parts.fragment if parts.fragment else "")
    return url


def longest(step, default):
    seconds = step.get("timeout") or (IMAGE_TIMEOUT if is_image(step.get("target")) else default)
    return tr("max. {} sn", decimal(seconds))


SIGNS = {"equal": "=", "different": "≠", "contains": tr("içerir"), "lacks": tr("içermez"), "greater": ">", "less": "<", "empty": tr("boş"), "filled": tr("boş değil")}


def flow_text(action, params):
    if action == "flow.if_visible":
        return tr("Görünüyorsa") if params.get("visible", True) else tr("Görünmüyorsa")
    if action == "flow.if_text":
        return tr("“{}” varsa", params.get("expected", "")) if params.get("present", True) else tr("“{}” yoksa", params.get("expected", ""))
    if action == "flow.if_variable":
        return tr("“{}” varsa", params.get("variable", "")) if params.get("present", True) else tr("“{}” yoksa", params.get("variable", ""))
    if action == "flow.if_value":
        compare = params.get("compare", "equal")
        right = "" if compare in {"empty", "filled"} else text_value(params.get("right", "")) or tr("boş")
        return " ".join(part for part in (text_value(params.get("left", "")), SIGNS.get(compare, compare), right) if part)
    if action == FIRST:
        return tr("Hiçbiri olmazsa geç") if params.get("on_none") == "next" else ""
    if action == "flow.each_row":
        return Path(str(params.get("file", ""))).name
    if action == "flow.each_value":
        return text_value(params.get("values", "")).replace("\n", ", ")
    return tr("{} kez", text_value(params.get("count", ""))) if action == "flow.repeat" else ""


def value_text(step, default=10):
    if (step.get("params") or {}).get("fallback"):
        return tr("{}  ·  yedeği var", value_text({**step, "params": {key: value for key, value in step["params"].items() if key != "fallback"}}, default))
    if step.get("store"):
        plain = value_text({key: value for key, value in step.items() if key != "store"}, default)
        if step.get("target"):
            return f"{plain or step_label(step)}  →  {step['store']}"
        return f"→  {step['store']}" + (f"  ·  {plain}" if plain and plain != step_label(step) else "")
    if step.get("condition") and step.get("action") and step["action"] not in HEADERS:
        plain, label = value_text({**step, "condition": False}, patience(step, default)), step_label(step)
        return plain if step["action"] in FIXED or plain and not step.get("target") or plain.startswith(label) else f"{label}: {plain}" if plain else label
    action, params = step.get("action", ""), step.get("params") or {}
    if not action:
        return tr("Sağdaki panelden seç")
    if action in HEADERS:
        return flow_text(action, params)
    if action in PAGES:
        return f"{MUST_OPEN if params.get('must_open') else PAGES[action]}, {longest(step, default)}"
    if is_image(step.get("target")):
        return f"{operation_text(step)}, {longest(step, default)}"
    if action in FIXED:
        return f"{FIXED[action]}, {tr('seçilen noktaya')}" if params.get("at") else FIXED[action]
    if action == "comment":
        return ""
    if action in {"web.wait_text", "assert.page_text", "assert.page_text_absent"}:
        shown = action != "assert.page_text_absent" and params.get("present", True) is not False
        words = text_value(params.get("expected", ""))
        if action == "web.wait_text":
            return f"{tr('“{}” görünsün', words) if shown else tr('“{}” kaybolsun', words)}, {longest(step, default)}"
        return tr("“{}” görünmeli", words) if shown else tr("“{}” görünmemeli", words)
    if action in {"data.request", "assert.request"}:
        asked = f"{params.get('method') or 'GET'}  {page_label(params['url']) if str(params.get('url') or '').startswith('http') else params.get('url') or ''}"
        wanted = " = ".join(filter(None, (text_value(params.get("field") or ""), text_value(params.get("expected") or ""))))
        return f"{asked}  ·  {wanted}" if wanted else asked
    if action in {"data.pdf_text", "assert.pdf_text"}:
        name, words = Path(str(params.get("path") or "")).name, text_value(params.get("expected") or "")
        return f"{name}  ·  {tr('“{}” geçmeli', words)}" if words else name
    if action == "web.wait_load":
        return f"{tr('Arkadan gelen veriler de bitince') if params.get('calm') else tr('Sayfa yüklenince')}, {longest(step, default)}"
    if action == "web.open":
        return BROWSERS.get(params.get("browser"), str(params.get("browser") or "Chrome"))
    if action == "runtime.wait":
        seconds = decimal(params.get("seconds", 0))
        return tr("max. {} sn", seconds) if params.get("until_next") else tr("{} sn", seconds)
    if action in {"object.write", "object.append"}:
        value = str(params.get("value", ""))
        if name := passwords.asked(value):
            return tr("Kayıtlı parola: {}", name)
        return tr("Gizli değer") if value.startswith("${env:") else f"“{value}”" if value else tr("Boş")
    return operation_text(step)


def operation_text(step):
    params = step.get("params") or {}
    operation, values = describe_step(step)
    if operation is None:
        return " · ".join(text_value(value) for value in params.values())
    shown = []
    for field in sorted(operation.fields, key=lambda field: (field.name != "karsilastirma", bool(field.when))):
        if field.name in values and (field.kind != "advanced" or not shown):
            value = values[field.name]
            if field.param == "region":
                number = monitor_number(value)
                shown.append(screen_label(number) if number else tr("bölge: {}", Path(str(value)).stem))
                continue
            if field.param == "sound":
                shown.append(f"“{Path(str(value)).stem}”")
                continue
            if step.get("action") == "assert.audio" and field.kind == "number" and field.param != "similarity":
                shown.append(tr("en az {} sn", decimal(value)) if field.param == "lasting" else tr("max. {} sn", decimal(value)))
                continue
            if field.param == "since":
                continue
            if field.param == "any_size":
                shown.append(tr("farklı boyutlarda")) if value == "evet" else None
                continue
            if field.param == "similarity" or field.param == "minimum" and operation.name in SIMILAR:
                shown.append(tr("en az %{}", decimal(value)))
                continue
            if field.kind == "shortcut":
                shown.append(shown_keys(value))
                continue
            if field.param == "exact":
                continue
            label = next((choice[1] for choice in field.choices if choice[0] == value and type(choice[0]) is type(value)), None)
            shown.append(label or (", ".join(map(text_value, value)) if isinstance(value, list) else page_label(value) if str(value).startswith(("http://", "https://")) else text_value(value)))
    if is_image(step.get("target")) and not operation.selector:
        shown.insert(0, operation.label)
    separator = " " if operation.selector == "karsilastirma" else ", "
    return separator.join(text for text in shown if text) or (operation.label if operation.target_kind == "object" else "")


def color_of(step):
    text = str((step.get("params") or {}).get("expected", ""))
    try:
        return hex_color(text) if step.get("action") in COLOR_CHECKS else ""
    except ValueError:
        return ""


def picture_of(step, project):
    params = step.get("params") or {}
    try:
        path = params.get("reference") if step.get("action") in PICTURED else None
        if not path:
            return picture_for(project, step)
        found = project.path(path) if project and "${" not in str(path) else None
        return str(found) if found and found.is_file() else ""
    except (OSError, ValueError):
        return ""


TOLD = {"", *HEADERS, *PAGES, "web.wait_text", "assert.page_text", "assert.page_text_absent", "web.wait_load"}


def action_and_detail(step, detail):
    if step.get("action", "") in TOLD or step.get("condition"):
        return "", detail
    label = step_label(step)
    rest = detail[len(label):].lstrip(" ,:") if detail.startswith(label) else detail
    said = short_text(step.get("description") or "", 90) if not step.get("target") else ""
    return said or (tr("Not") if step["action"] == "comment" else label), rest


def target_cell(step, names, project=None, **style):
    target = step.get("target")
    if step.get("action") == "web.open":
        return Cell(value_text(step), **style)
    if target or step.get("action") in {*PAGES, SHARED}:
        picture = picture_of(step, project) if is_image(target) else ""
        return Cell(names.object(step), picture=picture, beside=True, **style)
    operation = describe_step(step)[0] if step.get("action") else None
    return Cell(tr("Henüz seçilmedi") if operation and operation.target_kind == "object" else "", **style)


def timed(step, text, default):
    if step.get("action") == "runtime.wait":
        return "", text
    waited = longest(step, patience(step, default) if step.get("condition") else default)
    if text.endswith(f", {waited}"):
        return text[:-len(waited) - 2], waited
    return text, waited if step.get("timeout") and step.get("action") not in UNTIMED else ""


def value_cell(step, text, project=None, default=10, **style):
    swatch, picture = color_of(step), "" if is_image(step.get("target")) else picture_of(step, project)
    if swatch and ", " in text:
        text = text.partition(", ")[2]
    elif swatch:
        text = ""
    if picture:
        text = text.replace(str((step.get("params") or {}).get("reference", "")), Path(picture).name)
    text, wait = timed(step, "" if step.get("action") == "web.open" else text, default)
    lead, text = action_and_detail(step, text)
    return Cell(text, lead=lead, swatch=swatch, picture=picture, wait=wait, **style)


RESULTS = {status: (label, glyph, color, False, "", background) for status, label, glyph, color, background in (
    ("RUNNING", tr("Çalışıyor"), "run", "focus", "selection"), ("PASS", tr("Geçti"), "check", "success", "success_bg"),
    ("MET", tr("Sağlandı"), "check", "success", "success_bg"), ("UNMET", tr("Sağlanmadı"), "minimize", "muted", "surface"),
    ("PAUSED", tr("Bekliyor"), "pause", "next", "surface"),
    ("REVIEW", tr("Bakılacak"), "image", "next", "surface"), ("FINE", tr("Uygun"), "check", "success", "success_bg"), ("FLAWED", tr("Sorunlu"), "warning", "error", "error_bg"),
    ("FAIL", tr("Başarısız"), "close", "error", "error_bg"), ("ERROR", tr("Hata"), "close", "error", "error_bg"),
    ("HEALED", tr("Yeri değişmiş"), "warning", "next", "surface"),
    ("NOT_RUN", tr("Çalışmadı"), "minimize", "muted", "surface"), ("CANCELLED", tr("Durduruldu"), "stop", "muted", "surface"), ("SKIP", tr("Atlandı"), "minimize", "muted", "surface"),
    ("DISABLED", tr("Devre dışı"), "minimize", "muted", "surface"), ("", tr("Çalışmadı"), "minimize", "muted", "surface"))}
STATES = {"visible": (tr("Görünür"), tr("Gizli")), "enabled": (tr("Etkin"), tr("Devre dışı")), "exists": (tr("Sayfada var"), tr("Sayfada yok"))}
STATES.update(hidden=STATES["visible"], disabled=STATES["enabled"], not_exists=STATES["exists"])
UNTIMED = {*HEADERS, SHARED, "runtime.wait", "runtime.set", "data.part", "data.calculate", "data.make", "runtime.log", "data.line", "comment", "library.call", "assert.equal", "assert.range", "assert.audio", "audio.signal",
           "windows.launch", "windows.keyboard", "windows.type_text", "web.type", "web.wheel", "web.pdf", "web.dialog_text", "windows.mouse", "windows.clipboard", "vision.color", "vision.ocr", "vision.find_all", "vision.screenshot", "vision.compare",
           "web.close", "web.url", "web.title", "web.zoom", "web.window", "web.press", "web.dialog", "web.storage", "web.scroll_to", "web.viewport"}


def shown_status(event):
    status, fine = event.get("status") or "", (event.get("opinion") or {}).get("fine")
    if status != "PASS":
        return status
    if "met" in event:
        return "MET" if event["met"] else "UNMET"
    return "PASS" if "ask" not in event else "REVIEW" if waits_look(event) else "PASS" if fine is None else "FINE" if fine else "FLAWED"


def opinion_note(event):
    said, fine = (event.get("opinion") or {}).get("text"), (event.get("opinion") or {}).get("fine")
    if not said and fine is not False:
        return None
    return ((tr("Yorumun: {}", said) if said else tr("Görüntü sorunlu bulundu."), "error" if fine is False else "text"),)


def step_label(step):
    operation = describe_step(step)[0]
    return operation.label if operation else action_label(step["action"]) if step["action"] else tr("İşlem seçilmedi")


def actual_text(step, actual):
    name = step["action"].partition(".")[2]
    if name in STATES:
        return STATES[name][not actual]
    if actual is None:
        return tr("Nesne bulunamadı")
    operation, _ = describe_step(step)
    field = operation and next((field for field in operation.fields if field.param == "expected" and field.choices), None)
    if field:
        value = field.from_param(actual)
        return next((label for key, label, _ in field.choices if key == value), text_value(actual))
    if name == "object_image" and isinstance(actual, (int, float)):
        return tr("%{} benzer", decimal(actual))
    return text_value(actual) or tr("Boş")


def read_value(step, event):
    if event.get("status") != "PASS" or not step.get("store") or "actual" not in event or "met" in event:
        return ""
    return f"{step['store']} = {short_text(text_value(event['actual']).replace(chr(10), ' '), 90) or tr('boş')}"


def compared(step, event):
    if event.get("status") != "FAIL" or "actual" not in event:
        return ()
    expected = value_text(step)
    if "${" in expected or step.get("action") == "assert.pdf_text":
        expected = text_value(event.get("expected"))
    return (tr("Beklenen"), expected), (tr("Bulunan"), actual_text(step, event["actual"]))


def result_note(step, event):
    status, parts = event.get("status"), []
    if values := compared(step, event):
        (_, expected), (_, found) = values
        parts = [(tr("Beklenen: {}. Bulunan: ", expected), "text"), (found, "strong")]
    elif status in {"FAIL", "ERROR"}:
        parts = [(explain(event.get("message") or ""), "error")]
    elif note := opinion_note(event):
        return note
    elif event.get("healed"):
        return ((tr("Nesnenin yeri değişmiş, yine de bulundu. Yeni yerini kaydetmek için Yeri değişmiş yazısına tıkla."), "warning"),)
    if parts and event.get("screenshot"):
        parts += [("   ", "text"), (tr("Ekran görüntüsünü aç"), "link")]
    return tuple(parts) or None


class StepNames:
    default_timeout = 10

    def __init__(self, inspector, project=None):
        self.shared = shared_names(project)
        catalog = inspector.catalog
        self.objects = {item["id"]: item for item in catalog.items}
        self.pages = {inspector.replay_url(group["url"]): group.get("custom_name") or step_page(display_name(group), group["url"]) for group in catalog.groups.values()
                      if group.get("kind") == "page" and group.get("url")}
        self.catalog, self.apart = catalog, catalog.told_apart(True)

    def object(self, step):
        action = step.get("action", "")
        if action == SHARED:
            key = (step.get("params") or {}).get("shared", "")
            return self.shared[key][0] if key in self.shared else key or tr("Henüz seçilmedi")
        if not action:
            return tr("Henüz seçilmedi")
        if action in PAGES:
            url = str((step.get("params") or {}).get("url", ""))
            return self.pages.get(url) or (step_page(step["page_title"], url) if step.get("page_title") else "") or page_label(url) or tr("Sekme")
        if action == "web.open":
            return tr("Tarayıcıyı aç")
        if action == "web.tab":
            return step_label(step)
        if action == "runtime.wait":
            return step.get("description") or tr("Sonraki adımdan önce")
        if action == "comment":
            return short_text(step.get("description") or tr("Not"), 90)
        target = step.get("target")
        if isinstance(target, str) and target.startswith("images."):
            return step.get("object_name") or target.removeprefix("images.").replace("_", " ").capitalize()
        item = self.objects.get(step.get("catalog_id"))
        return self.apart.get(item["id"]) or display_name(item) if item else short_text(step.get("object_name") or "") or step.get("description") or action_label(action)

    def page(self, steps, index):
        item = self.objects.get(steps[index].get("catalog_id"))
        if item:
            group = next((group for group in reversed(self.catalog.path_of(item)) if group["kind"] == "page"), None)
            if group:
                return display_name(group)
        for step in reversed(steps[:index + 1]):
            if step["action"] in PAGES:
                return self.object(step)
        return ""

    def value(self, step):
        if step.get("action") == SHARED:
            key = (step.get("params") or {}).get("shared", "")
            return tr("{} adım", self.shared[key][1]) if key in self.shared else tr("Projede yok")
        return value_text(step, self.default_timeout)


def default_timeout(project):
    try:
        path = project.path("configuration/execution.json") if project else None
        return (read_json(path) if path and path.is_file() else {}).get("timeout", 10)
    except (OSError, ValueError):
        return 10


def shared_names(project):
    return {data["case_id"]: (data["name"], len(data.get("steps", [])), data.get("steps", [])) for _, data in project.catalog("shared_steps")} if project else {}


class TestNames(StepNames):
    __test__ = False

    def __init__(self, project, inspector=None):
        if inspector:
            super().__init__(inspector)
        else:
            self.objects, self.pages, self.catalog, self.apart = {}, {}, None, {}
        self.saved, self.private, self.shared = {}, set(), shared_names(project)
        self.default_timeout = default_timeout(project)
        apart = {item["project_id"]: self.apart[key] for key, item in self.objects.items() if key in self.apart and item.get("project_id")}
        for _, item in project.catalog("objects"):
            name = apart.get(item["id"]) or short_text(record_name(item))
            secret = secret_object({**item, "name": name})
            for key in (item["id"], f'{item["engine"]}.{item["key"]}'):
                self.saved[key] = (name, item)
                if secret:
                    self.private.add(key)
        for _, item in project.catalog("images"):
            self.saved[f'images.{item["key"]}'] = (item.get("name") or item["key"], {**item, "engine": "vision"})

    def object(self, step):
        if step.get("action") == SHARED:
            return super().object(step)
        target = step.get("target")
        if isinstance(target, str) and target:
            return self.saved[target][0] if target in self.saved else super().object(step) if is_image(target) else target
        if target and isinstance(target, dict) and step.get("catalog_id") not in self.objects:
            return short_text(step.get("object_name") or "") or step.get("description") or tr("Adsız nesne")
        if step["action"] in SPOKEN or isinstance(target, dict):
            return super().object(step)
        return step.get("description") or step_label(step)

    def value(self, step):
        if step.get("action") == SHARED:
            return super().value(step)
        target = step.get("target")
        if isinstance(target, str) and target in self.private and step["action"] in {"object.write", "object.append"} and not passwords.asked((step.get("params") or {}).get("value")):
            return tr("Gizli değer")
        return super().value(step)
