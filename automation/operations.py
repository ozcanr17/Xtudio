from functools import lru_cache

from .actions import ACTIONS
from .capabilities import object_actions
from .colors import SIMILARITY
from .inspection import ascii_key
from .labels import action_label, field_label

USE, CHECK = "Kullan ve oku", "Kontrol et"
REQUIRED = {
    "web.navigate": ("url",), "web.history": ("direction",), "web.viewport": ("width", "height"),
    "web.storage": ("area",), "web.screenshot": ("path",), "web.scroll_to": ("point",),
    "object.write": ("value",), "object.append": ("value",), "object.select": ("value",),
    "object.press": ("value",), "object.read_attribute": ("value",), "object.read_css": ("value",),
    "object.drag": ("destination",), "object.drag_by": ("x", "y"),
    "object.upload": ("value",), "object.download": ("value",), "object.screenshot": ("value",),
    "object.scroll": ("value",), "object.scroll_element_to": ("point",), "object.cell": ("row", "column"),
    "object.media_seek": ("seconds",), "object.media_volume": ("percent",),
    "runtime.wait": ("seconds",), "runtime.set": ("name", "value"), "runtime.log": ("message",),
    "assert.equal": ("expected", "actual"), "assert.range": ("minimum", "maximum", "actual"),
    "assert.text": ("expected",), "assert.text_contains": ("expected",), "assert.value": ("expected",),
    "assert.value_contains": ("expected",), "assert.object_color": ("expected",), "assert.object_image": ("reference",),
    "assert.css": ("value", "expected"), "assert.attribute": ("value", "expected"),
    "assert.table_cell": ("row", "column", "expected"), "assert.table_rows": ("expected",),
    "assert.title": ("expected",), "assert.url": ("expected",), "assert.color": ("expected",),
    "assert.ocr": ("expected",), "assert.screenshot": ("reference",), "assert.response": ("url",),
    "windows.launch": ("executable",), "windows.window": ("operation",), "windows.keyboard": ("keys",),
    "vision.video_find": ("source",), "vision.compare": ("reference",), "vision.find_text": ("value",),
    "vision.wait_text": ("value",), "vision.screenshot": ("path",),
}
BLANK_ALLOWED = {("object.write", "value"), ("object.append", "value"), ("assert.text", "expected"),
                 ("assert.value", "expected"), ("runtime.set", "value")}
YES_NO = ((True, "Evet", True), (False, "Hayır", False))
CHOICES = {
    "browser": (("chrome", "Chrome"), ("msedge", "Edge")), "direction": (("back", "Geri"), ("forward", "İleri"), ("refresh", "Yenile")),
    "policy": (("dismiss", "Reddet"), ("accept", "Kabul et"), ("error", "Hata ver")),
    "area": (("local", "Yerel depolama"), ("session", "Oturum depolaması"), ("cookies", "Çerezler")),
}
OPERATION_CHOICES = {
    "web.tab": (("list", "Listele"), ("open", "Yeni aç"), ("switch", "Geç"), ("close", "Kapat")),
    "web.storage": (("read", "Oku"), ("write", "Yaz"), ("clear", "Temizle")),
    "windows.window": (("focus", "Öne getir"), ("maximize", "Ekranı kapla"), ("minimize", "Simge durumuna küçült"),
                       ("restore", "Önceki boyuta dön"), ("move", "Taşı"), ("resize", "Boyutlandır"), ("close", "Kapat"),
                       ("bounds", "Konumunu oku"), ("exists", "Açık mı")),
}
NUMBERS = {"seconds", "threshold", "index", "width", "height", "percent", "minimum", "maximum", "tolerance", "row",
           "column", "x", "y", "frames", "movement", "stride", "similarity"}
FLAGS = {"offline", "full_page"}
PATHS = {"path": "save", "source": "file", "reference": "reference", "executable": "program", "profile": "folder"}
TEXTS = {"url", "text", "message", "path", "executable", "keys", "destination", "lang", "reference", "endpoint",
         "profile", "name", "region", "by", "operation", "key"}


class Field:
    __slots__ = ("name", "label", "param", "kind", "default", "choices", "required", "blank", "hint")

    def __init__(self, name, label, param=None, kind="text", default=None, choices=(), required=False, blank=False, hint=""):
        self.name, self.label, self.param, self.kind = name, label, param, kind
        self.default, self.required, self.blank, self.hint = default, required, blank, hint
        self.choices = tuple((*choice, choice[0])[:3] for choice in choices)

    def to_param(self, value):
        return next((item[2] for item in self.choices if item[0] == value), value)

    def from_param(self, value):
        return next((item[0] for item in self.choices if item[2] == value and type(item[2]) is type(value)), value)


class Operation:
    __slots__ = ("name", "label", "group", "actions", "selector", "fields", "fixed", "topic", "description")

    def __init__(self, name, label, group, actions, fields=(), *, selector="", fixed=None, topic="", description=""):
        self.name, self.label, self.group = name, label, group
        self.actions = actions if isinstance(actions, dict) else {None: actions}
        self.selector, self.fields, self.fixed = selector, tuple(fields), fixed or {}
        self.topic, self.description = topic, description or label + "."

    def field(self, name):
        return next((field for field in self.fields if field.name == name), None)

    @property
    def visible_fields(self):
        return [field for field in self.fields if field.kind != "advanced"]

    @property
    def target_kind(self):
        return ACTIONS[next(iter(self.actions.values()))].target if next(iter(self.actions.values())) in ACTIONS else ""

    def defaults(self):
        return {field.name: field.default for field in self.fields if field.default is not None}

    def build(self, values):
        variant = values.get(self.selector, self.field(self.selector).default) if self.selector else None
        if variant not in self.actions:
            choices = ", ".join(str(item) for item in self.actions)
            raise ValueError(f"{self.field(self.selector).label} için şunlardan birini kullanın: {choices}")
        params = dict(self.fixed)
        for field in self.fields:
            if field.param and field.name in values and values[field.name] is not None:
                params[field.param] = field.to_param(values[field.name])
        for field in self.fields:
            if field.required and field.param not in params:
                raise ValueError(f"{field.label} alanını doldurun.")
        return self.actions[variant], params

    def read(self, action, params):
        variant = next((key for key, value in self.actions.items() if value == action), self)
        if variant is self or any(params.get(key) != value for key, value in self.fixed.items()):
            return None
        values = {self.selector: variant} if self.selector else {}
        for field in self.fields:
            if field.param in params:
                values[field.name] = field.from_param(params[field.param])
        known = {field.param for field in self.fields} | set(self.fixed) | {"soft"}
        return values if not set(params) - known else None


MATCH = (("icerir", "İçerir"), ("esit", "Eşittir"))
SPECIFIC = (
    Operation("yaz", "Yaz", USE, {True: "object.write", False: "object.append"}, (
        Field("deger", "Yeni değer", "value", required=True, blank=True),
        Field("once_temizle", "Önce alanı temizle", kind="choice", default=True, choices=YES_NO)),
        selector="once_temizle", topic="Kullan", description="Alana değer yazar."),
    Operation("temizle", "Temizle", USE, "object.clear", topic="Kullan", description="Alanı boşaltır."),
    Operation("degeri_oku", "Değeri oku", USE, "object.read_value", topic="Oku", description="Nesnenin güncel değerini okur."),
    Operation("tus_gonder", "Tuş gönder", USE, "object.press", (
        Field("tus", "Tuş", "value", "editable", "Enter", choices=(
            ("Enter", "Enter"), ("Tab", "Tab"), ("Escape", "Escape"), ("Backspace", "Backspace"), ("Delete", "Delete"),
            ("ArrowDown", "Aşağı ok"), ("ArrowUp", "Yukarı ok"), ("Space", "Boşluk"), ("Control+A", "Control+A")), required=True),),
        topic="Kullan", description="Nesneye bir tuş veya kısayol gönderir."),
    Operation("odaklan", "Odaklan", USE, "object.focus", topic="Kullan", description="Klavye odağını nesneye taşır."),
    Operation("tikla", "Tıkla", USE, {"tek": "object.click", "cift": "object.double_click", "sag": "object.right_click"}, (
        Field("tur", "Tıklama türü", kind="choice", default="tek", choices=(
            ("tek", "Tek tıklama"), ("cift", "Çift tıklama"), ("sag", "Sağ tıklama"))),),
        selector="tur", topic="Kullan", description="Nesneye tıklar."),
    Operation("uzerine_gel", "Üzerine gel", USE, "object.hover", topic="Kullan", description="Fareyi nesnenin üzerine getirir."),
    Operation("metni_oku", "Metni oku", USE, "object.read_text", topic="Oku", description="Nesnede görünen metni okur."),
    Operation("adresi_oku", "Adresi oku", USE, "object.read_attribute", fixed={"value": "href"}, topic="Oku",
              description="Bağlantının adresini okur."),
    Operation("sec", "Seç", USE, "object.select", (
        Field("secenek", "Seçenek", "value", "options", required=True),
        Field("olcut", "Seçim ölçütü", "by", "advanced", "label", choices=(
            ("label", "Görünen ad"), ("value", "Değer"), ("index", "Sıra")))), topic="Kullan",
        description="Listeden bir seçenek seçer."),
    Operation("secili_degeri_oku", "Seçili değeri oku", USE, "object.read_value", topic="Oku", description="Seçili değeri okur."),
    Operation("secenekleri_oku", "Seçenekleri oku", USE, "object.options", topic="Oku", description="Listedeki seçenekleri okur."),
    Operation("gorseli_kaydet", "Görseli kaydet", USE, "object.screenshot", (
        Field("dosya", "Dosya adı", "value", "save", "screenshots/gorsel.png", required=True),), topic="Kullan",
        description="Nesnenin görüntüsünü projeye kaydeder."),
    Operation("oynat", "Oynat", USE, "object.media_play", topic="Kullan", description="Medyayı başlatır."),
    Operation("duraklat", "Duraklat", USE, "object.media_pause", topic="Kullan", description="Medyayı duraklatır."),
    Operation("sureye_git", "Süreye git", USE, "object.media_seek", (
        Field("saniye", "Saniye", "seconds", "number", 10, required=True),), topic="Kullan", description="Medyada verilen saniyeye gider."),
    Operation("ses_duzeyini_ayarla", "Ses düzeyini ayarla", USE, "object.media_volume", (
        Field("yuzde", "Ses düzeyi (%)", "percent", "number", 50, required=True),), topic="Kullan",
        description="Medyanın ses düzeyini ayarlar."),
    Operation("isaretle", "İşaretle", USE, "object.check", topic="Kullan", description="Kutuyu işaretler."),
    Operation("isareti_kaldir", "İşareti kaldır", USE, "object.uncheck", topic="Kullan", description="Kutunun işaretini kaldırır."),
    Operation("dosya_yukle", "Dosya yükle", USE, "object.upload", (
        Field("dosya", "Yüklenecek dosya", "value", "file", required=True),), topic="Kullan", description="Projedeki bir dosyayı yükler."),
    Operation("dosya_indir", "Dosya indir", USE, "object.download", (
        Field("dosya", "Kaydedilecek dosya", "value", "save", required=True),), topic="Kullan",
        description="Tıklayınca inen dosyayı projeye kaydeder."),
    Operation("hucreyi_oku", "Hücreyi oku", USE, "object.cell", (
        Field("satir", "Satır (0’dan başlar)", "row", "number", 0, required=True),
        Field("sutun", "Sütun (0’dan başlar)", "column", "number", 0, required=True)), topic="Oku", description="Tablodan bir hücre okur."),
    Operation("bekle", "Bekle", USE, "runtime.wait", (
        Field("sure", "Bekleme süresi (saniye)", "seconds", "number", 1, required=True),
        Field("sonraki_nesneyi_bekle", "Sonraki nesne görünürse beklemeyi bitir", "until_next", "choice", choices=YES_NO),
        Field("nesne", "Görünmesi beklenen nesne", "until", "advanced")), topic="Bekle",
        description="Verilen süre kadar bekler. İstersen sonraki nesne görününce beklemeyi erken bitirir."),
    Operation("gorunmesini_bekle", "Görünmesini bekle", USE, "object.wait_visible", topic="Bekle",
              description="Nesne görünene kadar bekler."),
    Operation("durumu_kontrol_et", "Durumu kontrol et", CHECK, {
        "gorunur": "assert.visible", "etkin": "assert.enabled", "gizli": "assert.hidden", "devre_disi": "assert.disabled",
        "var": "assert.exists", "yok": "assert.not_exists"}, (
        Field("beklenen", "Beklenen durum", kind="choice", default="gorunur", choices=(
            ("gorunur", "Görünür"), ("etkin", "Etkin"), ("gizli", "Gizli"), ("devre_disi", "Devre dışı"),
            ("var", "Sayfada var"), ("yok", "Sayfada yok"))),),
        selector="beklenen", topic="Durum", description="Görünür, etkin, gizli veya devre dışı olduğunu doğrular."),
    Operation("metni_kontrol_et", "Metni kontrol et", CHECK, {"icerir": "assert.text_contains", "esit": "assert.text"}, (
        Field("beklenen", "Beklenen metin", "expected", required=True, blank=True),
        Field("karsilastirma", "Karşılaştırma", kind="choice", default="icerir", choices=MATCH)),
        selector="karsilastirma", topic="Metin", description="Nesnede görünen metni beklenen metinle karşılaştırır."),
    Operation("degeri_kontrol_et", "Değeri kontrol et", CHECK, {"icerir": "assert.value_contains", "esit": "assert.value"}, (
        Field("beklenen", "Beklenen değer", "expected", required=True, blank=True),
        Field("karsilastirma", "Karşılaştırma", kind="choice", default="esit", choices=MATCH)),
        selector="karsilastirma", topic="Değer", description="Alandaki değeri doğrular."),
    Operation("rengi_kontrol_et", "Rengi kontrol et", CHECK, "assert.object_color", (
        Field("beklenen", "Beklenen renk", "expected", "color", required=True, hint="#1A1E2A"),
        Field("kontrol", "Kontrol edilecek renk", "value", "choice", "yazi", choices=(
            ("yazi", "Yazı", "color"), ("arka_plan", "Arka plan", "background-color"))),
        Field("en_az_benzerlik", "En az benzerlik (%)", "minimum", "number", SIMILARITY),
        Field("tolerans", "Tolerans (0–255)", "tolerance", "advanced")), topic="Renk",
        description="Yazı veya arka plan rengini doğrular."),
    Operation("ekran_rengini_dogrula", "Ekran rengini doğrula", CHECK, "assert.color", (
        Field("beklenen_deger", "Beklenen renk", "expected", "color", required=True, hint="#1A1E2A"),
        Field("ekran_bolgesi", "Ekran bölgesi", "region"),
        Field("en_az_benzerlik", "En az benzerlik (%)", "minimum", "number", SIMILARITY),
        Field("tolerans", "Tolerans (0–255)", "tolerance", "advanced")), topic="Renk",
        description="Ekrandaki bir bölgenin rengini doğrular."),
    Operation("gorseli_karsilastir", "Görseli karşılaştır", CHECK, "assert.object_image", (
        Field("referans", "Referans görsel", "reference", "reference", required=True),
        Field("en_az_benzerlik", "En az benzerlik (%)", "minimum", "number", 95)), topic="Görsel",
        description="Nesnenin görüntüsünü referans görselle karşılaştırır."),
    Operation("sesi_kontrol_et", "Sesi kontrol et", CHECK, "assert.web_audio", (
        Field("beklenen", "Beklenen ses", "expected", "choice", "caliyor", choices=(
            ("caliyor", "Çalıyor", True), ("sessiz", "Sessiz", False))),
        Field("dinleme_suresi", "Dinleme süresi (sn)", "seconds", "number", 2),
        Field("esik", "Sinyal eşiği", "threshold", "advanced", .01)), topic="Ses",
        description="Medyanın ses çıkarıp çıkarmadığını doğrular."),
    Operation("isareti_kontrol_et", "İşareti kontrol et", CHECK, "assert.checked", (
        Field("beklenen", "Beklenen durum", "expected", "choice", "isaretli", choices=(
            ("isaretli", "İşaretli", True), ("bos", "İşaretsiz", False))),), topic="Durum", description="Kutunun işaretli olup olmadığını doğrular."),
    Operation("secimi_kontrol_et", "Seçimi kontrol et", CHECK, "assert.selected", (
        Field("beklenen", "Beklenen durum", "expected", "choice", "secili", choices=(
            ("secili", "Seçili", True), ("secili_degil", "Seçili değil", False))),), topic="Durum",
        description="Nesnenin seçili olup olmadığını doğrular."),
)
TYPES = {
    "metin_alani": ("Metin alanı", "textbox"), "dugme": ("Düğme", "button"), "baglanti": ("Bağlantı", "link"),
    "liste": ("Açılır liste", "combobox"), "gorsel": ("Görsel", "image"), "video": ("Video", "video"), "ses": ("Ses", "live"),
    "metin": ("Metin", "text"), "onay": ("Onay kutusu", "check"), "secenek": ("Seçenek", "record"), "tablo": ("Tablo", "group"),
    "dosya": ("Dosya alanı", "open"), "sekme": ("Sekme", "button"), "kaydirici": ("Kaydırıcı", "textbox"),
    "grup": ("Liste", "group"), "cerceve": ("Çerçeve", "dialog"), "pencere": ("Pencere", "dialog"), "nesne": ("Nesne", "target"),
}
ROLES = {
    "textbox": "metin_alani", "searchbox": "metin_alani", "edit": "metin_alani", "password": "metin_alani", "date": "metin_alani",
    "spinbutton": "metin_alani", "spinner": "metin_alani", "document": "metin_alani", "input": "metin_alani", "textarea": "metin_alani",
    "button": "dugme", "menuitem": "dugme", "splitbutton": "dugme", "link": "baglanti", "hyperlink": "baglanti", "a": "baglanti",
    "combobox": "liste", "select": "liste", "listbox": "liste", "img": "gorsel", "image": "gorsel", "svg": "gorsel", "canvas": "gorsel",
    "video": "video", "audio": "ses", "checkbox": "onay", "switch": "onay", "radio": "secenek", "radiobutton": "secenek",
    "table": "tablo", "grid": "tablo", "file": "dosya", "tab": "sekme", "tabitem": "sekme", "slider": "kaydirici",
    "list": "grup", "tree": "grup", "ul": "grup", "ol": "grup", "menu": "grup", "iframe": "cerceve", "dialog": "pencere", "window": "pencere",
    "heading": "metin", "text": "metin", "status": "metin", "paragraph": "metin", "label": "metin", "output": "metin", "alert": "metin",
}
STATE, TEXT, VALUE, COLOR, IMAGE = ("durumu_kontrol_et", "metni_kontrol_et", "degeri_kontrol_et", "rengi_kontrol_et",
                                    "gorseli_karsilastir")
CLICKABLE = ("tikla", "uzerine_gel", "metni_oku")
COMMON_CHECKS = (STATE, TEXT, COLOR, IMAGE)
MEDIA = (("oynat", "duraklat", "sureye_git", "ses_duzeyini_ayarla"), (STATE, "sesi_kontrol_et", IMAGE))
FREQUENT = {
    "metin_alani": (("yaz", "temizle", "degeri_oku", "tus_gonder", "odaklan"), (STATE, VALUE, COLOR, IMAGE)),
    "dugme": (CLICKABLE, COMMON_CHECKS), "baglanti": ((*CLICKABLE, "adresi_oku"), COMMON_CHECKS),
    "liste": (("sec", "secili_degeri_oku", "secenekleri_oku"), (STATE, VALUE, COLOR, IMAGE)),
    "gorsel": (("tikla", "uzerine_gel", "gorseli_kaydet"), (IMAGE, STATE)),
    "video": MEDIA, "ses": MEDIA, "metin": (("metni_oku",), COMMON_CHECKS),
    "onay": (("isaretle", "isareti_kaldir", "tikla"), ("isareti_kontrol_et", STATE, IMAGE)),
    "secenek": (("isaretle", "tikla"), ("isareti_kontrol_et", STATE, IMAGE)),
    "tablo": (("satir_sayisini_oku", "hucreyi_oku", "metni_oku"), (STATE, "satir_sayisini_dogrula", IMAGE)),
    "dosya": (("dosya_yukle",), (STATE, IMAGE)), "sekme": (CLICKABLE, ("secimi_kontrol_et", STATE, IMAGE)),
    "kaydirici": (("yaz", "degeri_oku", "tus_gonder"), (STATE, VALUE, IMAGE)),
}


def element_type(entry):
    attributes = entry.get("attributes") or {}
    tag, role = str(entry.get("tag") or "").lower(), str(entry.get("role") or "").lower()
    if attributes.get("type") == "file":
        return "dosya"
    if tag in {"audio", "video"}:
        return ROLES[tag]
    return ROLES.get(role) or ROLES.get(tag) or "nesne"


def type_label(entry):
    return TYPES[element_type(entry)][0]


def generic_field(action, param):
    label, required = field_label(param, action), param in REQUIRED.get(action, ())
    name = ascii_key(label.split(" (")[0], param)
    choices = OPERATION_CHOICES.get(action, ()) if param == "operation" else CHOICES.get(param, ())
    kind = "choice" if choices else "number" if param in NUMBERS else "text" if param in TEXTS else "auto"
    if param in FLAGS:
        kind, choices = "choice", YES_NO
    kind = PATHS.get(param, kind)
    if param == "value" and action in {"object.read_color", "assert.object_color"}:
        kind, choices = "choice", (("yazi", "Yazı", "color"), ("arka_plan", "Arka plan", "background-color"))
    return Field(name, label, param, kind, choices=choices, required=required, blank=(action, param) in BLANK_ALLOWED)


@lru_cache(maxsize=1)
def registry():
    result = {operation.name: operation for operation in SPECIFIC}
    covered = {action for operation in SPECIFIC if not operation.fixed for action in operation.actions.values()}
    for action, definition in ACTIONS.items():
        if action in covered or action == "comment":
            continue
        label = action_label(action)
        name, used = ascii_key(label), set()
        if name in result:
            name = ascii_key(action.replace(".", "_"))
        fields = []
        for param in definition.params:
            if param == "soft":
                continue
            field = generic_field(action, param)
            if field.name in used:
                field.name = param
            used.add(field.name)
            fields.append(field)
        result[name] = Operation(name, label, CHECK if action.startswith("assert.") else USE, action, fields,
                                 topic="Kontrol" if action.startswith("assert.") else "Diğer")
    return result


def supports(operation, actions):
    return [variant for variant, action in operation.actions.items() if action in actions]


def object_operations(engine, entry):
    actions = set(object_actions(engine, entry))
    kind = element_type(entry)
    available = {name: operation for name, operation in registry().items() if supports(operation, actions)
                 and (name != "adresi_oku" or kind == "baglanti") and (name != "secili_degeri_oku" or kind == "liste")
                 and (name != "degeri_oku" or kind != "liste")}
    uses, checks = FREQUENT.get(kind, (CLICKABLE, COMMON_CHECKS))
    frequent = ([available[name] for name in uses if name in available], [available[name] for name in checks if name in available])
    shown = {operation.name for group in frequent for operation in group}
    return (*frequent, [operation for name, operation in available.items() if name not in shown])


def free_operations():
    return [operation for operation in registry().values() if operation.target_kind != "object"]


def describe(action, params, prefer=()):
    matches = [(operation, values) for operation in registry().values()
               if (values := operation.read(action, params or {})) is not None]
    matches.sort(key=lambda match: (match[0].name not in prefer, not match[0].fixed))
    return matches[0] if matches else (None, None)
