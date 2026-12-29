from functools import lru_cache

from .actions import ACTIONS, SPARABLE
from .app_sound import BROWSER, CODED
from .meanings import MEANINGS
from .capabilities import object_actions
from .colors import COLOR_NAMES, SIMILARITY
from .inspection import ascii_key
from .keys import shown_keys
from .labels import action_label, action_name, field_label, field_name
from app.language import tr

IMAGE_MATCH, IMAGE_TIMEOUT = 95, 2
USE, CHECK = tr("Kullan ve oku"), tr("Kontrol et")
REQUIRED = {
    "web.navigate": ("url",), "web.pdf": ("path",), "web.type": ("text",), "windows.type_text": ("text",), "assert.file": ("path",), "assert.pdf_text": ("path", "expected"), "data.pdf_text": ("path",), "data.request": ("url",), "assert.request": ("url",), "web.window": ("state",), "web.press": ("keys",), "web.history": ("direction",), "web.viewport": ("width", "height"),
    "web.storage": ("area",), "web.scroll_to": ("point",),
    "object.write": ("value",), "object.append": ("value",), "object.select": ("value",),
    "object.press": ("value",), "object.read_attribute": ("value",), "object.read_css": ("value",),
    "object.drag": ("destination",), "object.drag_by": ("x", "y"),
    "object.upload": ("value",), "object.download": ("value",),
    "object.scroll": ("value",), "object.scroll_element_to": ("point",), "object.cell": ("row", "column"),
    "object.media_seek": ("seconds",), "object.media_volume": ("percent",),
    "flow.shared": ("shared",), "flow.if_text": ("expected",), "flow.if_value": ("left",), "flow.if_variable": ("variable",), "flow.each_row": ("file",), "flow.each_value": ("values",), "flow.repeat": ("count",),
    "runtime.wait": ("seconds",), "runtime.set": ("name", "value"), "runtime.log": ("message",),
    "assert.equal": ("expected", "actual"), "assert.range": ("minimum", "maximum", "actual"),
    "assert.text": ("expected",), "assert.text_contains": ("expected",), "assert.value": ("expected",),
    "assert.value_contains": ("expected",), "assert.object_color": ("expected",), "assert.object_image": ("reference",),
    "assert.css": ("value", "expected"), "assert.attribute": ("value", "expected"),
    "assert.table_cell": ("row", "column", "expected"), "assert.table_rows": ("expected",),
    "assert.title": ("expected",), "assert.url": ("expected",), "assert.title_contains": ("expected",), "assert.url_contains": ("expected",),
    "assert.page_text": ("expected",), "assert.page_text_absent": ("expected",), "assert.color": ("expected",),
    "assert.ocr": ("expected",), "assert.screenshot": ("reference",), "assert.response": ("url",),
    "windows.launch": ("executable",), "windows.window": ("operation", "x", "y", "width", "height"), "windows.mouse": ("operation", "x", "y", "to_x", "to_y"), "windows.clipboard": ("operation",), "windows.keyboard": ("keys",),
    "vision.video_find": ("source",), "vision.compare": ("reference",), "vision.find_text": ("value",), "vision.click_text": ("value",),
    "vision.wait_text": ("value",),
}
BLANK_ALLOWED = {("object.write", "value"), ("object.append", "value"), ("assert.text", "expected"),
                 ("assert.value", "expected"), ("runtime.set", "value")}
YES_NO = ((True, tr("Evet"), True), (False, tr("Hayır"), False))
CHOICES = {
    "browser": (("chrome", "Chrome"), ("msedge", "Edge")), "direction": (("back", tr("Geri")), ("forward", tr("İleri")), ("refresh", tr("Yenile"))),
    "policy": (("dismiss", tr("Reddet")), ("accept", tr("Kabul et")), ("error", tr("Hata ver"))),
    "area": (("local", tr("Yerel depolama")), ("session", tr("Oturum depolaması")), ("cookies", tr("Çerezler"))),
}
OPERATION_CHOICES = {
    "web.tab": (("list", tr("Listele")), ("open", tr("Yeni aç")), ("switch", tr("Geç")), ("close", tr("Kapat")), ("close_others", tr("Diğerlerini kapat"))),
    "web.storage": (("read", tr("Oku")), ("write", tr("Yaz")), ("clear", tr("Temizle"))),
    "windows.window": (("focus", tr("Öne getir")), ("maximize", tr("Ekranı kapla")), ("minimize", tr("Simge durumuna küçült")),
                       ("restore", tr("Önceki boyuta dön")), ("move", tr("Taşı")), ("resize", tr("Boyutlandır")), ("close", tr("Kapat")),
                       ("bounds", tr("Konumunu oku")), ("exists", tr("Açık mı"))),
    "windows.mouse": (("click", tr("Tek tıklama")), ("double_click", tr("Çift tıklama")), ("right_click", tr("Sağ tıklama")),
                      ("middle_click", tr("Orta tuşla tıklama")), ("hover", tr("Fareyi götür")), ("drag", tr("Sürükle ve bırak")),
                      ("scroll_down", tr("Tekerleği aşağı çevir")), ("scroll_up", tr("Tekerleği yukarı çevir"))),
    "windows.clipboard": (("read", tr("Panodaki yazıyı oku")), ("write", tr("Panoya yaz"))),
}
WINDOW_VALUES = {"move": ("x", "y"), "resize": ("width", "height")}
READING = tr("Oku")
READS = {**dict.fromkeys(("web.url", "web.title", "web.dialog_text", "vision.color", "vision.ocr", "vision.find", "vision.find_all", "vision.find_text", "vision.compare",
                          "vision.video_find", "audio.signal", "audio.web_signal", "library.call", "object.read_attribute", "object.read_css",
                          "object.bounds", "object.media_state", "object.media_signal", "object.exists", "object.visible", "object.enabled",
                          "object.checked", "object.selected", "object.row_count", "object.list_count")),
         **dict.fromkeys(("data.part", "data.calculate", "data.make", "data.pdf_text", "data.request")), "windows.window": ("islem", ("bounds", "exists")), "windows.clipboard": ("islem", ("read",)),
         "web.tab": ("islem", ("list",)), "web.storage": ("islem", ("read",))}
SHORTCUTS = tuple((name, shown_keys(name)) for name in (
    "Enter", "Tab", "Escape", "Space", "Control+A", "Control+C", "Control+V", "Control+X", "Control+Z", "Control+S", "Alt+Tab", "Alt+F4",
    "Meta", "Meta+D", "Meta+E", "Meta+R", "Control+Shift+Escape", "PrintScreen"))
ATTRIBUTES = tuple((name, f"{name} · {label}") for name, label in (
    ("href", tr("bağlantı adresi")), ("src", tr("dosya adresi")), ("alt", tr("görsel açıklaması")), ("title", tr("ipucu yazısı")),
    ("placeholder", tr("alandaki soluk yazı")), ("value", tr("başlangıç değeri")), ("class", tr("sınıf")), ("id", tr("kimlik")),
    ("name", tr("alan adı")), ("type", tr("tür")), ("target", tr("nerede açılacağı")), ("aria-label", tr("ekran okuyucu adı"))))
STYLES = tuple((name, f"{name} · {label}") for name, label in (
    ("color", tr("yazı rengi")), ("background-color", tr("arka plan rengi")), ("font-size", tr("yazı boyutu")), ("font-weight", tr("yazı kalınlığı")),
    ("font-family", tr("yazı tipi")), ("text-align", tr("hizalama")), ("text-decoration-line", tr("altı veya üstü çizili")), ("display", tr("görünme biçimi")),
    ("visibility", tr("görünürlük")), ("opacity", tr("saydamlık")), ("width", tr("genişlik")), ("height", tr("yükseklik")),
    ("border-color", tr("kenarlık rengi")), ("cursor", tr("fare imleci"))))
HEARD_IN = ((CODED, tr("Testin tarayıcısı"), BROWSER),)
ANY_SOUND, OWN_SOUND = ("caliyor", "sessiz"), ("kayitli", "kayitsiz")
HEARD = (("caliyor", tr("Herhangi bir ses var"), True), ("sessiz", tr("Hiç ses yok"), False), ("kayitli", tr("Kaydettiğim ses çaldı"), "match"), ("kayitsiz", tr("Kaydettiğim ses çalmadı"), "no_match"))
SINCE = (("son_islem", tr("Son işlemden beri (tıklama, yazma…)"), "acted"), ("bu_adim", tr("Bu adım başlayınca"), "now"), ("test_basi", tr("Testin başından beri"), "test"))
ALIKE = {"label": tr("En az benzerlik (%)"), "kind": "number", "default": 95}
NEAR = {"label": tr("En az eşleşme (%)"), "kind": "number", "hint": tr("Boş bırakırsan görselin kendi yüzdesi")}
PLACE_HINT = tr("Örnek: 0, 600")
DETAILS = {
    ("runtime.set", "name"): {"hint": tr("Örnek: kullanici_adi")}, ("runtime.set", "value"): {"label": tr("Değeri")},
    ("windows.window", "x"): {"label": tr("Soldan uzaklık (piksel)"), "when": {"islem": ("move",)}},
    ("windows.window", "y"): {"label": tr("Üstten uzaklık (piksel)"), "when": {"islem": ("move",)}},
    ("windows.window", "width"): {"label": tr("Genişlik (piksel)"), "when": {"islem": ("resize",)}},
    ("windows.window", "height"): {"label": tr("Yükseklik (piksel)"), "when": {"islem": ("resize",)}},
    ("windows.keyboard", "keys"): {"label": tr("Kısayol"), "kind": "shortcut", "choices": SHORTCUTS},
    ("windows.mouse", "operation"): {"default": "click"},
    ("windows.mouse", "x"): {"label": tr("Soldan uzaklık (piksel)")}, ("windows.mouse", "y"): {"label": tr("Üstten uzaklık (piksel)")},
    ("windows.mouse", "to_x"): {"label": tr("Bırakılacak yer, soldan (piksel)"), "when": {"islem": ("drag",)}},
    ("windows.mouse", "to_y"): {"label": tr("Bırakılacak yer, üstten (piksel)"), "when": {"islem": ("drag",)}},
    ("windows.mouse", "amount"): {"label": tr("Tekerlek kaç kez dönsün?"), "default": 3, "when": {"islem": ("scroll_up", "scroll_down")}},
    ("windows.clipboard", "text"): {"label": tr("Panoya yazılacak metin"), "required": True, "blank": True, "when": {"islem": ("write",)}},
    ("windows.launch", "args"): {"label": tr("Açılış seçenekleri"), "hint": tr("İsteğe bağlı. Örnek: C:\\rapor.txt")},
    ("web.open", "offline"): {"hint": tr("Yalnız test edilen siteyi etkiler: sayfa, internet yokmuş gibi davranır. İnternetteki bir siteyi açacaksan işaretleme.")},
    ("web.scroll_to", "point"): {"label": tr("Nereye kaydırılsın?"), "kind": "point", "hint": PLACE_HINT,
                                 "choices": (("bas", tr("Sayfanın başı"), [0, 0]), ("son", tr("Sayfanın sonu"), [0, 9999999]))},
    ("object.scroll_element_to", "point"): {"label": tr("Nereye kaydırılsın?"), "kind": "point", "hint": PLACE_HINT,
                                            "choices": (("bas", tr("Nesnenin başı"), [0, 0]), ("son", tr("Nesnenin sonu"), [0, 9999999]))},
    ("object.scroll", "value"): {"label": tr("Kaç piksel kaydırılsın?"), "kind": "number", "default": 300, "hint": tr("Yukarı kaydırmak için eksi yaz")},
    ("web.tab", "operation"): {"default": "list"},
    ("web.tab", "index"): {"label": tr("Kaçıncı sekme? (ilk sekme 0)"), "when": {"islem": ("switch",)}},
    ("web.tab", "url"): {"hint": "https://", "when": {"islem": ("open",)}},
    ("web.tab", "match"): {"hint": tr("Sıra yerine adından bir bölüm de yazabilirsin"), "when": {"islem": ("switch",)}},
    ("web.storage", "area"): {"default": "local"}, ("web.storage", "operation"): {"default": "read"},
    ("web.storage", "key"): {"hint": tr("Boş bırakırsan hepsi"), "when": {"depolama_alani": ("local", "session")}},
    ("web.storage", "value"): {"when": {"islem": ("write",)}},
    ("web.dialog", "policy"): {"label": tr("Kutu çıkınca ne yapılsın?"), "default": "accept"},
    ("web.dialog", "text"): {"label": tr("Kutuya yazılacak metin"), "hint": tr("Kutu yazı istemiyorsa boş bırak"), "when": {"uyari_davranisi": ("accept",)}},
    ("web.viewport", "width"): {"label": tr("Genişlik (piksel)"), "default": 1280}, ("web.viewport", "height"): {"label": tr("Yükseklik (piksel)"), "default": 720},
    ("web.history", "direction"): {"default": "back"},
    ("audio.signal", "process"): {"label": tr("Hangi uygulama?"), "kind": "process", "choices": HEARD_IN, "hint": tr("Boş bırakırsan bilgisayardaki bütün sesler")},
    ("assert.similarity", "expected"): ALIKE, ("assert.screenshot", "expected"): ALIKE,
    ("assert.screenshot", "actual"): {"label": tr("Karşılaştırılacak görsel"), "kind": "reference", "hint": tr("Boş bırakırsan ekranın o anki hâli")},
    ("vision.compare", "actual"): {"label": tr("Karşılaştırılacak görsel"), "kind": "reference", "hint": tr("Boş bırakırsan ekranın o anki hâli")},
    ("assert.response", "url"): {"hint": "https://"},
    ("assert.response", "expected"): {"label": tr("Beklenen yanıt kodu"), "kind": "number", "default": 200, "hint": tr("200: sayfa sorunsuz açılıyor")},
    ("vision.find", "frames"): {"kind": "advanced"}, ("vision.find", "movement"): {"kind": "advanced"},
    ("vision.video_find", "frames"): {"kind": "advanced"}, ("vision.video_find", "movement"): {"kind": "advanced"}, ("vision.video_find", "stride"): {"kind": "advanced"},
    ("vision.find_text", "value"): {"label": tr("Aranan yazı"), "kind": "text"}, ("vision.wait_text", "value"): {"label": tr("Aranan yazı"), "kind": "text"},
    ("assert.ocr", "expected"): {"label": tr("Beklenen yazı"), "kind": "text"},
    ("object.read_attribute", "value"): {"kind": "editable", "choices": ATTRIBUTES}, ("assert.attribute", "value"): {"kind": "editable", "choices": ATTRIBUTES},
    ("object.read_css", "value"): {"kind": "editable", "choices": STYLES}, ("assert.css", "value"): {"kind": "editable", "choices": STYLES},
    ("assert.attribute", "expected"): {"kind": "text"}, ("assert.css", "expected"): {"kind": "text"},
    ("assert.table_cell", "expected"): {"kind": "text", "blank": True}, ("assert.table_rows", "expected"): {"label": tr("Beklenen satır sayısı"), "kind": "number"},
    ("assert.table_cell", "row"): {"label": tr("Hangi satır?"), "kind": "auto", "default": 0, "hint": tr("Satırda geçen bir yazı veya sırası. İlk satır 0.")},
    ("assert.table_cell", "column"): {"label": tr("Hangi sütun?"), "kind": "auto", "default": 0, "hint": tr("Sütunun başlığı veya sırası. İlk sütun 0.")},
    ("vision.find", "similarity"): NEAR, ("vision.find_all", "similarity"): NEAR, ("assert.image", "similarity"): NEAR,
    ("vision.video_find", "similarity"): NEAR,
    ("windows.window", "operation"): {"default": "focus"}, ("windows.clipboard", "operation"): {"default": "read"},
    ("object.read_color", "value"): {"default": "yazi"},
    ("web.navigate", "keep"): {"kind": "choice", "default": "yenile", "choices": (("yenile", tr("Adresi yeniden aç"), None), ("kalsin", tr("Olduğu gibi kalsın"), True))},
    ("object.drag_by", "at"): {"label": tr("Nesnenin neresinden?"), "hint": tr("Ortasından sağa ve aşağı kaç piksel. Örnek: 40, -25")},
    ("object.drag_by", "x"): {"label": tr("Sağa doğru (piksel)"), "hint": tr("Sola taşımak için eksi yaz")},
    ("object.drag_by", "y"): {"label": tr("Aşağı doğru (piksel)"), "hint": tr("Yukarı taşımak için eksi yaz")},
}
WINDOW_NAME = {"label": tr("Ad nasıl eşleşsin?"), "kind": "choice", "default": "tam",
               "choices": (("tam", tr("Tam olarak bu ad"), None), ("gecen", tr("Adında geçmesi yeter"), False))}
DETAILS.update({("windows.window", "exact"): WINDOW_NAME, ("assert.window_exists", "exact"): WINDOW_NAME})
LOUDNESS = (("kisik", tr("Çok kısık ses yeter"), .001), ("normal", tr("Normal ses"), .01), ("belirgin", tr("Belirgin ses olsun"), .05), ("yuksek", tr("Yüksek ses olsun"), .2))
LOUDNESS_LABEL = tr("Ne kadar ses yeterli?")
LOUDNESS_HINT = tr("Ses bu düzeye ulaşırsa “ses var” sayılır. Emin değilsen Normal kalsın. İstersen 0 ile 1 arasında bir sayı da yazabilirsin; 1 en yüksek sestir.")
NUMBERS = {"seconds", "threshold", "index", "width", "height", "percent", "minimum", "maximum", "tolerance", "row",
           "column", "x", "y", "frames", "movement", "stride", "similarity", "status"}
FLAGS = {"offline", "full_page"}
PATHS = {"path": "save", "source": "file", "reference": "reference", "executable": "program", "profile": "folder"}
TEXTS = {"url", "text", "message", "path", "executable", "keys", "destination", "lang", "reference", "endpoint",
         "profile", "name", "region", "by", "operation", "key", "match", "at"}


class Field:
    __slots__ = ("name", "label", "param", "kind", "default", "choices", "required", "blank", "hint", "when")

    def __init__(self, name, label, param=None, kind="text", default=None, choices=(), required=False, blank=False, hint="", when=None):
        self.name, self.label, self.param, self.kind = name, label, param, kind
        self.default, self.required, self.blank, self.hint = default, required, blank, hint
        self.when = when or {}
        self.choices = tuple((*choice, choice[0])[:3] for choice in choices)

    def to_param(self, value):
        if self.kind == "variable":
            return str(value).strip().removeprefix("${").removesuffix("}")
        return next((item[2] for item in self.choices if item[0] == value), value)

    def from_param(self, value):
        return next((item[0] for item in self.choices if item[2] == value and type(item[2]) is type(value)), value)


class Operation:
    __slots__ = ("name", "label", "group", "actions", "selector", "fields", "fixed", "topic", "description")

    def __init__(self, name, label, group, actions, fields=(), *, selector="", fixed=None, topic="", description=""):
        self.name, self.label, self.group = name, label, group
        self.actions = actions if isinstance(actions, dict) else {None: actions}
        self.selector, self.fields, self.fixed = selector, tuple(fields), fixed or {}
        self.topic, self.description = topic, description or MEANINGS.get(name) or label + "."

    def field(self, name):
        return next((field for field in self.fields if field.name == name), None)

    @property
    def visible_fields(self):
        return [field for field in self.fields if field.kind != "advanced"]

    @property
    def target_kind(self):
        return ACTIONS[next(iter(self.actions.values()))].target if next(iter(self.actions.values())) in ACTIONS else ""

    def active(self, field, values):
        chosen = {name: values.get(name, self.field(name).default) for name in field.when}
        return all(value in field.when[name] or isinstance(value, str) and "${" in value for name, value in chosen.items())

    def reads(self, values):
        action = next(iter(self.actions.values()))
        wanted = READS.get(action)
        return self.topic == READING or action in READS and (wanted is None or values.get(wanted[0]) in wanted[1])

    def defaults(self):
        return {field.name: field.default for field in self.fields if field.default is not None}

    def build(self, values):
        if self.actions.get(None) == "windows.clipboard" and values.get("islem") is None:
            values = {**values, "islem": "read" if values.get("metin") is None else "write"}
        variant = values.get(self.selector, self.field(self.selector).default) if self.selector else None
        if variant not in self.actions:
            choices = ", ".join(str(item) for item in self.actions)
            raise ValueError(tr("{} için şunlardan birini kullan: {}", self.field(self.selector).label, choices))
        params = dict(self.fixed)
        fields = [field for field in self.fields if self.active(field, values)]
        for field in fields:
            if field.param and values.get(field.name) is not None and not (field.kind == "switch" and not values[field.name]):
                value = field.to_param(values[field.name])
                if value is not None:
                    params[field.param] = value
        for field in fields:
            if field.required and field.param not in params:
                raise ValueError(tr("{} alanını doldur.", field.label))
        return self.actions[variant], params

    def read(self, action, params):
        variant = next((key for key, value in self.actions.items() if value == action), self)
        if variant is self or any(params.get(key) != value for key, value in self.fixed.items()):
            return None
        values = {self.selector: variant} if self.selector else {}
        for field in self.fields:
            if field.param in params:
                values[field.name] = field.from_param(params[field.param])
        if action == "windows.clipboard":
            values.setdefault("islem", "write" if "text" in params else "read")
        doubled = [field for field in self.fields if field.name in values and sum(other.param == field.param for other in self.fields) > 1]
        values = {name: value for name, value in values.items() if not any(field.name == name and not self.active(field, values) for field in doubled)}
        known = {field.param for field in self.fields} | set(self.fixed) | {"soft"}
        return values if not set(params) - known else None


WINDOW_STATES = (("fullscreen", tr("Tam ekran (F11)")), ("maximized", tr("Ekranı kapla")), ("normal", tr("Normal boyut")))
KEYBOARD = tuple((name, tr(label)) for name, label in (
    ("Enter", "Enter"), ("Tab", "Tab"), ("Escape", "Escape"), ("Space", "Boşluk"), ("PageDown", "Page Down"), ("PageUp", "Page Up"), ("End", "End"),
    ("Home", "Home"), ("Control+A", "Ctrl + A"), ("Control+C", "Ctrl + C"), ("Control+V", "Ctrl + V")))
APPEAR_LABEL = tr("En çok kaç saniye beklensin?")
OPTIONAL_CLICK = tr("Görünürse tıklar, görünmezse hata vermeden sonraki adıma geçer. Bazen çıkan pencereler için uygundur.")
HELD = Field("basili_tus", tr("Tıklarken basılı tutulacak tuş"), "held", "choice", "yok", choices=(
    ("yok", tr("Yok"), None), ("Control", "Ctrl"), ("Shift", "Shift"), ("Alt", "Alt")))
SPOT = Field("nokta", tr("Nesnenin neresine?"), "at", hint=tr("Ortasından sağa ve aşağı kaç piksel. Örnek: 40, -25"))
PRESSED = {"tek": "object.click", "cift": "object.double_click", "sag": "object.right_click", "orta": "object.middle_click"}
PRESSED_CHOICES = (("tek", tr("Tek tıklama")), ("cift", tr("Çift tıklama")), ("sag", tr("Sağ tıklama")), ("orta", tr("Orta tuşla tıklama")))
MATCH = (("icerir", tr("İçerir")), ("esit", tr("Eşittir")))
SEEN = Field("beklenen", tr("Koşul"), "visible", "choice", "gorunuyor", choices=(("gorunuyor", tr("Görünüyorsa"), True), ("gorunmuyor", tr("Görünmüyorsa"), False)))
IF_VISIBLE = tr("İçindeki adımlar yalnız koşul sağlanırsa çalışır. Sağlanmazsa atlanır, test hata vermez.")
ROUND_ERROR = Field("hata_olursa", tr("Bir turda hata olursa"), "on_error", "choice", "dur", choices=(
    ("dur", tr("Testi durdur"), "stop"), ("sonraki", tr("Sonraki turla sürdür"), "next")))
COMPARE = (("esit", tr("Eşitse"), "equal"), ("esit_degil", tr("Eşit değilse"), "different"), ("icerir", tr("İçeriyorsa"), "contains"),
           ("icermez", tr("İçermiyorsa"), "lacks"), ("buyuk", tr("Büyükse"), "greater"), ("kucuk", tr("Küçükse"), "less"),
           ("bos", tr("Boşsa"), "empty"), ("dolu", tr("Boş değilse"), "filled"))
ROW = Field("satir", tr("Hangi satır?"), "row", "auto", 0, required=True, hint=tr("Satırda geçen bir yazı veya sırası. İlk satır 0."))
COLUMN = Field("sutun", tr("Hangi sütun?"), "column", "auto", 0, required=True, hint=tr("Sütunun başlığı veya sırası. İlk sütun 0."))
LOOK = Field("soru", tr("Sonuçta neye bakacaksın?"), "note", hint=tr("İsteğe bağlı. Örnek: Grafik doğru çizilmiş mi?"))
LOOK_HINT = tr("Neye bakacağını yazarsan adım, sen bakana kadar Koşum’da “Bakılacak” görünür. Resme bakıp Uygun veya Sorunlu der, yorumunu yazarsın.")
KEPT = tr("Ayrıca dosyaya kaydet")
KEPT_HINT = tr("Boşsa görüntü yalnız sonuçlarda durur")
PDF_FILE = Field("dosya", tr("PDF dosyası"), "path", "pdf", required=True, hint=tr("Örnek: downloads/*.pdf"))
ASKED = (Field("adres", tr("Adres"), "url", required=True, hint="https://"),
         Field("yontem", tr("Ne yapılsın?"), "method", "choice", "GET", choices=(
             ("GET", tr("Bilgi al (GET)")), ("POST", tr("Yeni kayıt gönder (POST)")), ("PUT", tr("Kaydı değiştir (PUT)")),
             ("PATCH", tr("Kaydın bir bölümünü değiştir (PATCH)")), ("DELETE", tr("Kaydı sil (DELETE)")))),
         Field("veri", tr("Gönderilecek veri"), "body", "lines", hint='{"ad": "${ad}"}', when={"yontem": ("POST", "PUT", "PATCH", "DELETE")}))
ASKED_MORE = (Field("basliklar", tr("Başlıklar (her satıra bir tane)"), "headers", "lines", hint="Authorization: Bearer ${env:API_KEY}"),
              Field("kod", tr("Beklenen yanıt kodu"), "status", "number", hint=tr("Boş bırakırsan 200 ile 299 arası")))
DESCRIBED = Field("yazi", tr("Üzerinde yazan"), "text", hint=tr("Boşsa fark etmez. Örnek: Kamyon"))
TINTED = Field("renk", tr("Rengi"), "color", "editable", choices=tuple(COLOR_NAMES.items()), hint=tr("Boşsa fark etmez. Seç veya #E02020 yaz"))
SPECIFIC = (
    Operation("gorunuyorsa", tr("Nesne veya görsel görünüyorsa"), USE, "flow.if_visible", (
        SEEN, Field("saniye", APPEAR_LABEL, "seconds", "number", 2)), topic=tr("Koşul"), description=IF_VISIBLE),
    Operation("sayfada_yazi_varsa", tr("Sayfada yazı varsa"), USE, "flow.if_text", (
        Field("yazi", tr("Aranan yazı"), "expected", required=True),
        Field("beklenen", tr("Koşul"), "present", "choice", "var", choices=(("var", tr("Sayfada varsa"), True), ("yok", tr("Sayfada yoksa"), False))),
        Field("saniye", APPEAR_LABEL, "seconds", "number", 2)), topic=tr("Koşul"), description=IF_VISIBLE),
    Operation("deger_uyuyorsa", tr("Değer uyuyorsa"), USE, "flow.if_value", (
        Field("deger", tr("Karşılaştırılacak değer"), "left", required=True, blank=True, hint="${adet}"),
        Field("karsilastirma", tr("Koşul"), "compare", "choice", "esit", choices=COMPARE),
        Field("beklenen", tr("Şu değerle"), "right", blank=True, default="", when={"karsilastirma": tuple(key for key, *_ in COMPARE if key not in {"bos", "dolu"})})), topic=tr("Koşul"), description=IF_VISIBLE),
    Operation("degisken_varsa", tr("Değişken varsa"), USE, "flow.if_variable", (
        Field("degisken", tr("Değişkenin adı"), "variable", "variable", required=True, hint=tr("Örnek: fiyat")),
        Field("beklenen", tr("Koşul"), "present", "choice", "var", choices=(("var", tr("Değeri varsa"), True), ("yok", tr("Değeri yoksa"), False)))), topic=tr("Koşul"),
        description=tr("Değişkene daha önce bir değer verilmiş mi diye bakar. Hiç oluşmamış veya boş kalmış değişken yok sayılır.")),
    Operation("degilse", tr("Değilse (Else)"), USE, "flow.else", topic=tr("Koşul"),
              description=tr("Üstündeki koşul sağlanmazsa içindeki adımlar çalışır.")),
    Operation("ilk_uygun_olani_yap", tr("İlk uygun alternatifi yap (Switch)"), USE, "flow.first", (
        Field("saniye", tr("Birinin hazır olması için en çok kaç saniye?"), "seconds", "number", 5),
        Field("hicbiri", tr("Hiçbiri yapılamazsa"), "on_none", "choice", "hata", choices=(("hata", tr("Hata ver"), "fail"), ("gec", tr("Hata verme, sonraki adıma geç"), "next")))), topic=tr("Koşul"),
        description=tr("İçindeki alternatifleri yukarıdan aşağı dener. İlk yapılabileni yapar, kalanları atlar.")),
    Operation("yazinin_bir_bolumunu_al", tr("Yazının bir bölümünü al"), USE, "data.part", (
        Field("yazi", tr("Hangi yazıdan?"), "text", required=True, blank=True, hint="${yazi}"),
        Field("alinacak", tr("Ne alınsın?"), "how", "choice", "sayi", choices=(
            ("sayi", tr("İçindeki sayı"), "number"), ("sonrasi", tr("Bir yazıdan sonrası"), "after"), ("oncesi", tr("Bir yazıdan öncesi"), "before"),
            ("arasi", tr("İki yazının arası"), "between"), ("kelime", tr("Bir kelime"), "word"), ("satir", tr("Bir satır"), "line"))),
        Field("isaret", tr("Hangi yazı?"), "mark", required=True, hint=tr("Örnek: Toplam:"), when={"alinacak": ("sonrasi", "oncesi", "arasi")}),
        Field("bitis", tr("Nereye kadar?"), "end", required=True, hint=tr("Örnek: TL"), when={"alinacak": ("arasi",)}),
        Field("sira", tr("Kaçıncı? (sondan saymak için -1)"), "index", "number", 1, when={"alinacak": ("kelime", "satir")})), topic=READING,
        description=tr("Okunan bir yazının yalnız istediğin parçasını alır. Örnek: “Toplam: 1.249 TL” yazısından 1249.")),
    Operation("hesapla", tr("Hesapla"), USE, "data.calculate", (
        Field("sol", tr("Birinci sayı"), "left", required=True, hint="${fiyat}"),
        Field("isaret", tr("İşlem"), "sign", "choice", "topla", choices=(
            ("topla", tr("Topla (+)"), "add"), ("cikar", tr("Çıkar (−)"), "subtract"), ("carp", tr("Çarp (×)"), "multiply"), ("bol", tr("Böl (÷)"), "divide"))),
        Field("sag", tr("İkinci sayı"), "right", required=True, hint="${adet}")), topic=READING,
        description=tr("İki sayıyla işlem yapar. Örnek: fiyat × adet, sonra sepetteki toplamla karşılaştır.")),
    Operation("deger_uret", tr("Değer üret"), USE, "data.make", (
        Field("tur", tr("Ne üretilsin?"), "kind", "choice", "sayi", choices=(
            ("sayi", tr("Rastgele sayı"), "number"), ("yazi", tr("Rastgele yazı"), "text"), ("eposta", tr("Rastgele e-posta"), "email"),
            ("tarih", tr("Tarih"), "date"), ("saat", tr("Şu anki saat"), "time"))),
        Field("uzunluk", tr("Kaç karakter?"), "length", "number", 6, when={"tur": ("sayi", "yazi", "eposta")}),
        Field("gun", tr("Kaç gün sonra? (0 bugün, -1 dün)"), "days", "number", 0, when={"tur": ("tarih",)}),
        Field("bicim", tr("Yazılışı"), "form", "choice", "nokta", choices=(("nokta", "31.12.2026"), ("cizgi", "2026-12-31"), ("egik", "31/12/2026")), when={"tur": ("tarih",)})),
        topic=READING, description=tr("Her çalıştırmada yeni bir değer verir. Aynı kullanıcı adıyla ikinci kez kayıt olamama gibi sorunları önler.")),
    Operation("api_istegi_gonder", tr("API isteği gönder"), USE, "data.request", (
        *ASKED, Field("alan", tr("Yanıttan ne alınsın?"), "field", hint=tr("Boşsa yanıtın hepsi")), *ASKED_MORE), topic=READING,
        description=tr("Bir servise tarayıcı açmadan istek gönderir ve yanıtını verir. Yanıtı saklarsan ${yanit.alan} yazarak kullanabilirsin.")),
    Operation("api_yanitini_kontrol_et", tr("API yanıtını kontrol et"), CHECK, "assert.request", (
        *ASKED, Field("alan", tr("Yanıttaki alan"), "field", hint=tr("Örnek: siparis.durum")),
        Field("beklenen", tr("Beklenen değer"), "expected", hint=tr("Boş bırakırsan yalnız isteğin başarılı olduğuna bakılır")), *ASKED_MORE), topic=tr("Sunucu"),
        description=tr("Servise istek gönderir ve yanıtında beklenen değerin olup olmadığını doğrular.")),
    Operation("pdf_yazisini_oku", tr("PDF yazısını oku"), USE, "data.pdf_text", (PDF_FILE,), topic=tr("Dosya"),
        description=tr("PDF dosyasındaki bütün yazıyı verir. İçinden bir bölümünü almak için sonra Yazının bir bölümünü al adımını kullan.")),
    Operation("pdfte_yazi_var_mi", tr("PDF’te yazı var mı"), CHECK, "assert.pdf_text", (
        PDF_FILE, Field("beklenen", tr("Aranan yazı"), "expected", required=True)), topic=tr("Dosya"),
        description=tr("İndirilen faturanın veya raporun içinde beklenen yazının geçtiğini doğrular. Harf büyüklüğü ve boşluklar önemli değildir.")),
    Operation("dosyadaki_her_satir_icin", tr("Dosyadaki her satır için (For Each)"), USE, "flow.each_row", (
        Field("dosya", tr("Veri dosyası (Excel, CSV, JSON, TXT)"), "file", "table", required=True, hint=tr("Excel’de ilk sayfanın ilk satırı sütun adlarıdır")), ROUND_ERROR,
        Field("ad", tr("Satırın adı"), "name", "advanced", "satir")), topic=tr("Döngü"),
        description=tr("İçindeki adımları dosyadaki her satır için bir kez çalıştırır.")),
    Operation("listedeki_her_deger_icin", tr("Listedeki her değer için (For Each)"), USE, "flow.each_value", (
        Field("degerler", tr("Değerler"), "values", required=True, hint=tr("kalem, defter, silgi")), ROUND_ERROR,
        Field("ad", tr("Değerin adı"), "name", "advanced", "deger")), topic=tr("Döngü"),
        description=tr("İçindeki adımları yazdığın her değer için bir kez çalıştırır.")),
    Operation("tekrarla", tr("Tekrarla (For)"), USE, "flow.repeat", (
        Field("kac_kez", tr("Kaç kez"), "count", "number", 2, required=True), ROUND_ERROR,
        Field("ad", tr("Sıranın adı"), "name", "advanced", "sira")), topic=tr("Döngü"),
        description=tr("İçindeki adımları yazdığın sayı kadar çalıştırır.")),
    Operation("ortak_adimlar", tr("Adım setini çalıştır"), USE, "flow.shared", (
        Field("ad", tr("Hangi adım seti?"), "shared", required=True, hint=tr("Listeden seç")),), topic=tr("Adım setleri"),
        description=tr("Bir kez yazdığın adım setini bu testte çalıştırır. Seti değiştirince onu kullanan bütün testler değişir.")),
    Operation("yaz", tr("Yaz"), USE, {True: "object.write", False: "object.append"}, (
        Field("deger", tr("Yeni değer"), "value", required=True, blank=True),
        Field("once_temizle", tr("Önce alanı temizle"), kind="choice", default=True, choices=YES_NO)),
        selector="once_temizle", topic=tr("Kullan"), description=tr("Alana değer yazar.")),
    Operation("temizle", tr("Temizle"), USE, "object.clear", topic=tr("Kullan"), description=tr("Alanı boşaltır.")),
    Operation("degeri_oku", tr("Değeri oku"), USE, "object.read_value", topic=tr("Oku"), description=tr("Nesnenin güncel değerini okur.")),
    Operation("tus_gonder", tr("Tuş gönder"), USE, "object.press", (
        Field("tus", tr("Tuş"), "value", "shortcut", "Enter", choices=(
            ("Enter", "Enter"), ("Tab", "Tab"), ("Escape", "Esc"), ("Backspace", "Backspace"), ("Delete", "Delete"),
            ("ArrowDown", tr("Aşağı ok")), ("ArrowUp", tr("Yukarı ok")), ("Space", tr("Boşluk")), ("Control+A", "Ctrl + A")), required=True),),
        topic=tr("Kullan"), description=tr("Nesneye bir tuş veya kısayol gönderir.")),
    Operation("odaklan", tr("Odaklan"), USE, "object.focus", topic=tr("Kullan"), description=tr("Klavye odağını nesneye taşır.")),
    Operation("tikla", tr("Tıkla"), USE, PRESSED, (
        Field("tur", tr("Tıklama türü"), kind="choice", default="tek", choices=PRESSED_CHOICES),
        Field("sayfa_degismeli", tr("Tıkladıktan sonra sayfa değişmeli"), "must_change", "switch", choices=((True, tr("Evet")), (False, tr("Hayır"))),
              hint=tr("Hiçbir şey değişmezse adım hata verir. Böylece boşa giden tıklama hemen anlaşılır.")), SPOT, HELD),
        selector="tur", topic=tr("Kullan"), description=tr("Nesneye tıklar.")),
    Operation("basili_tut", tr("Basılı tut"), USE, "object.hold", (
        Field("saniye", tr("Kaç saniye?"), "seconds", "number", 1, required=True),), topic=tr("Kullan"),
        description=tr("Farenin sol tuşunu nesnenin üzerinde basılı tutar, süre dolunca bırakır.")),
    Operation("gorunurse_tikla", tr("Görünürse tıkla"), USE, "object.click_if_visible", (
        Field("saniye", APPEAR_LABEL, "seconds", "number", 2),
        Field("yazi", tr("Yalnız üzerinde şu yazı varken"), "caption", hint=tr("Boşsa her zaman. Örnek: göster"))), topic=tr("Kullan"),
        description=tr("Görünürse tıklar, görünmezse hata vermeden sonraki adıma geçer. Yazısı değişen bir düğmede, örneğin yalnız “göster” yazarken tıklar.")),
    Operation("ekrandaki_yaziya_tikla", tr("Ekrandaki yazıya tıkla"), USE, "vision.click_text", (
        Field("yazi", tr("Tıklanacak yazı"), "value", required=True),
        Field("tur", tr("Tıklama türü"), "operation", "choice", "tek", choices=(
            ("tek", tr("Tek tıklama"), "click"), ("cift", tr("Çift tıklama"), "double_click"), ("sag", tr("Sağ tıklama"), "right_click"))),
        Field("bolge", tr("Aranacak bölge"), "region"),
        Field("dil", tr("Dil"), "lang", "advanced")), topic=tr("Görsel"),
        description=tr("Yazıyı ekranda okuyarak bulur ve üzerine tıklar. Nesne veya görsel kaydetmek gerekmez.")),
    Operation("yeni_sekmede_ac", tr("Yeni sekmede aç"), USE, "object.open_tab", topic=tr("Kullan"),
              description=tr("Bağlantıyı yeni sekmede açar ve o sekmeye geçer.")),
    Operation("sekmeye_gec", tr("Başka sekmeye geç"), USE, "web.tab", (
        Field("sekme", tr("Sekme"), "match", "editable", "last", choices=(
            ("last", tr("Son açılan sekme")), ("previous", tr("Önceki sekme")), ("first", tr("İlk sekme"))), required=True,
            hint=tr("Seç veya sayfanın adından bir bölüm yaz")),), fixed={"operation": "switch"}, topic=tr("Sekme"),
        description=tr("Açık bir sekmeye geçer. Sonraki adımlar o sekmede çalışır.")),
    Operation("sayfanin_acilmasini_bekle", tr("Sayfa geçişini bekle"), USE, "web.recorded_page", (
        Field("adres", tr("Açılması beklenen adres"), "url", required=True, hint=tr("https:// adresi veya bir bölümü")),
        Field("acilmazsa", tr("Bu sürede açılmazsa"), "must_open", "choice", "ac", choices=(
            ("hata", tr("Hata ver"), True), ("ac", tr("Sayfayı aç ve sürdür"), None))),
        Field("sekme", tr("Sekme sırası"), "index", "hidden"),
        Field("izle", tr("Kendiliğinden açılmasını bekle"), "follow", "hidden")), topic=tr("Sayfa"),
        description=tr("Bir düğmeye bastıktan sonra doğru sayfanın açılmasını bekler ve adresini kontrol eder.")),
    Operation("sayfanin_yuklenmesini_bekle", tr("Sayfanın yüklenmesini bekle"), USE, "web.wait_load", (
        Field("ne_zaman", tr("Ne zaman tamam sayılsın?"), "calm", "choice", "yuklendi", choices=(
            ("yuklendi", tr("Sayfa yüklenince"), None), ("sakin", tr("Arkadan gelen veriler de bitince"), True))),), topic=tr("Sayfa"),
        description=tr("Açık sayfanın yüklenmesi bitene kadar bekler.")),
    Operation("sayfada_yazi_bekle", tr("Sayfada yazı bekle"), USE, "web.wait_text", (
        Field("yazi", tr("Beklenen yazı"), "expected", required=True),
        Field("beklenen", tr("Ne beklensin?"), "present", "choice", "gorunsun", choices=(
            ("gorunsun", tr("Yazı görünsün"), None), ("kaybolsun", tr("Yazı kaybolsun"), False)))), topic=tr("Sayfa"),
        description=tr("Yazı sayfada görünene veya sayfadan kaybolana kadar bekler. “Yükleniyor” yazısının gitmesini beklemek için de kullanılır.")),
    Operation("yeni_sekme_ac", tr("Yeni sekme aç"), USE, "web.tab", (
        Field("sayfa_adresi", tr("Sayfa adresi"), "url", hint="https://"),), fixed={"operation": "open"}, topic=tr("Sekme"),
        description=tr("Yeni bir sekme açar. Adres yazarsan sayfayı da yükler.")),
    Operation("sekmeyi_kapat", tr("Sekmeyi kapat"), USE, "web.tab", fixed={"operation": "close"}, topic=tr("Sekme"),
              description=tr("Açık sekmeyi kapatır ve önceki sekmeye döner.")),
    Operation("sayfayi_yenile", tr("Sayfayı yenile"), USE, "web.history", fixed={"direction": "refresh"}, topic=tr("Sayfa"),
              description=tr("Açık sayfayı yeniden yükler.")),
    Operation("onceki_sayfaya_don", tr("Önceki sayfaya dön"), USE, "web.history", fixed={"direction": "back"}, topic=tr("Sayfa"),
              description=tr("Tarayıcının geri düğmesine basar.")),
    Operation("sonraki_sayfaya_git", tr("Sonraki sayfaya git"), USE, "web.history", fixed={"direction": "forward"}, topic=tr("Sayfa"),
              description=tr("Tarayıcının ileri düğmesine basar.")),
    Operation("diger_sekmeleri_kapat", tr("Diğer sekmeleri kapat"), USE, "web.tab", fixed={"operation": "close_others"}, topic=tr("Sekme"),
              description=tr("Üzerinde çalışılan sekme dışında, testin açtığı bütün sekmeleri kapatır.")),
    Operation("klavyeden_yaz", tr("Klavyeden yaz"), USE, "web.type", (
        Field("metin", tr("Yazılacak metin"), "text", required=True),), topic=tr("Sayfa"),
        description=tr("Sayfada imleç neredeyse oraya harf harf yazar. Nesne seçmek gerekmez.")),
    Operation("fare_tekerlegini_cevir", tr("Fare tekerleğini çevir"), USE, "web.wheel", (
        Field("yon", tr("Yön"), "direction", "choice", "down", choices=(
            ("down", tr("Aşağı")), ("up", tr("Yukarı")), ("right", tr("Sağa")), ("left", tr("Sola")))),
        Field("miktar", tr("Kaç kez dönsün?"), "amount", "number", 3)), topic=tr("Sayfa"),
        description=tr("Farenin bulunduğu yerde tekerleği çevirir. Önce bir nesnenin üzerine gelirsen yalnız o alan kayar.")),
    Operation("sayfayi_pdf_olarak_kaydet", tr("Sayfayı PDF olarak kaydet"), USE, "web.pdf", (
        Field("dosya", tr("Dosya adı"), "path", "save", "resources/sayfa.pdf", required=True),), topic=tr("Sayfa"),
        description=tr("Açık sayfayı PDF dosyası olarak projeye kaydeder.")),
    Operation("tarayici_penceresini_ayarla", tr("Tarayıcı penceresini ayarla"), USE, "web.window", (
        Field("durum", tr("Pencere"), "state", "choice", "fullscreen", choices=WINDOW_STATES, required=True),), topic=tr("Tarayıcı"),
        description=tr("Tarayıcıyı tam ekran yapar, ekranı kaplatır veya eski boyutuna döndürür.")),
    Operation("sayfayi_yakinlastir", tr("Sayfayı yakınlaştır"), USE, "web.zoom", (
        Field("yuzde", tr("Yakınlaştırma (%)"), "percent", "number", 100, required=True),), topic=tr("Tarayıcı"),
        description=tr("Sayfayı yakınlaştırır. Sonra açılan sayfalarda da geçerli olur.")),
    Operation("cerezleri_temizle", tr("Çerezleri temizle"), USE, "web.storage", fixed={"area": "cookies", "operation": "clear"}, topic=tr("Tarayıcı"),
              description=tr("Tarayıcıdaki bütün çerezleri siler. Açık oturumlar kapanır.")),
    Operation("tusa_bas", tr("Klavye tuşuna bas"), USE, "web.press", (
        Field("tus", tr("Tuş"), "keys", "shortcut", "Enter", choices=KEYBOARD, required=True),), topic=tr("Sayfa"),
        description=tr("Tuşu sayfaya gönderir. Nesne seçmek gerekmez.")),
    Operation("sayfada_yaziyi_kontrol_et", tr("Sayfada yazı var mı"), CHECK, {"var": "assert.page_text", "yok": "assert.page_text_absent"}, (
        Field("beklenen", tr("Aranan yazı"), "expected", required=True),
        Field("sonuc", tr("Beklenen sonuç"), kind="choice", default="var", choices=(("var", tr("Sayfada var")), ("yok", tr("Sayfada yok"))))),
        selector="sonuc", topic=tr("Sayfa"), description=tr("Yazının sayfada görünüp görünmediğini doğrular.")),
    Operation("sayfa_adresini_dogrula", tr("Sayfa adresini kontrol et"), CHECK, {"icerir": "assert.url_contains", "esit": "assert.url"}, (
        Field("beklenen_deger", tr("Beklenen adres"), "expected", required=True),
        Field("karsilastirma", tr("Karşılaştırma"), kind="choice", default="esit", choices=MATCH)),
        selector="karsilastirma", topic=tr("Sayfa"), description=tr("Açık sayfanın adresini doğrular.")),
    Operation("sayfa_basligini_dogrula", tr("Sayfa başlığını kontrol et"), CHECK, {"icerir": "assert.title_contains", "esit": "assert.title"}, (
        Field("beklenen_deger", tr("Beklenen başlık"), "expected", required=True),
        Field("karsilastirma", tr("Karşılaştırma"), kind="choice", default="esit", choices=MATCH)),
        selector="karsilastirma", topic=tr("Sayfa"), description=tr("Açık sayfanın başlığını doğrular.")),
    Operation("uyari_kutusunu_kontrol_et", tr("Uyarı kutusunun yazısını kontrol et"), CHECK, "assert.dialog", (
        Field("beklenen", tr("Kutuda geçmesi gereken yazı"), "expected", required=True),), topic=tr("Sayfa"),
        description=tr("Sitenin çıkardığı son uyarı veya onay kutusundaki yazıyı doğrular. Kutu kapandıktan sonra da çalışır.")),
    Operation("dosyayi_kontrol_et", tr("Dosya var mı"), CHECK, "assert.file", (
        Field("dosya", tr("Dosya"), "path", "file", required=True, hint=tr("Örnek: downloads/*.pdf")),
        Field("beklenen", tr("Beklenen sonuç"), "expected", "choice", "var", choices=(("var", tr("Dosya var"), None), ("yok", tr("Dosya yok"), False)))),
        topic=tr("Dosya"), description=tr("Dosyanın proje klasöründe olup olmadığını doğrular. İndirilen dosyayı kontrol etmek için uygundur.")),
    Operation("uzerine_gel", tr("Üzerine gel"), USE, "object.hover", topic=tr("Kullan"), description=tr("Fareyi nesnenin üzerine getirir.")),
    Operation("metni_oku", tr("Metni oku"), USE, "object.read_text", topic=tr("Oku"), description=tr("Nesnede görünen metni okur.")),
    Operation("adresi_oku", tr("Adresi oku"), USE, "object.read_attribute", fixed={"value": "href"}, topic=tr("Oku"),
              description=tr("Bağlantının adresini okur.")),
    Operation("sec", tr("Seç"), USE, "object.select", (
        Field("secenek", tr("Seçenek"), "value", "options", required=True),
        Field("olcut", tr("Seçim ölçütü"), "by", "advanced", "label", choices=(
            ("label", tr("Görünen ad")), ("value", tr("Değer")), ("index", tr("Sıra"))))), topic=tr("Kullan"),
        description=tr("Listeden bir seçenek seçer.")),
    Operation("secili_degeri_oku", tr("Seçili değeri oku"), USE, "object.read_value", topic=tr("Oku"), description=tr("Seçili değeri okur.")),
    Operation("secenekleri_oku", tr("Seçenekleri oku"), USE, "object.options", topic=READING, description=tr("Listedeki seçenekleri okur.")),
    Operation("gorseli_kaydet", tr("Nesnenin görüntüsünü al"), USE, "object.screenshot", (
        LOOK, Field("dosya", KEPT, "value", "save", hint=KEPT_HINT)), topic=tr("Kullan"),
        description=tr("Yalnız bu nesnenin resmini çeker: bir grafik, harita, tablo veya kart gibi.") + " " + LOOK_HINT),
    Operation("sayfanin_goruntusunu_al", tr("Sayfanın görüntüsünü al"), USE, "web.screenshot", (
        Field("tum_sayfa", tr("Ne görünsün?"), "full_page", "choice", "gorunen", choices=(
            ("gorunen", tr("Ekranda görünen bölüm"), False), ("hepsi", tr("Sayfanın tamamı, en altına kadar"), True))),
        LOOK, Field("dosya_yolu", KEPT, "path", "save", hint=KEPT_HINT)), topic=tr("Görsel"),
        description=tr("Açık sayfanın resmini çeker.") + " " + LOOK_HINT),
    Operation("ekran_goruntusu_al", tr("Ekranın veya bir bölgenin görüntüsünü al"), USE, "vision.screenshot", (
        Field("ekran_bolgesi", tr("Ekran bölgesi"), "region"), LOOK, Field("dosya_yolu", KEPT, "path", "save", hint=KEPT_HINT)), topic=tr("Görsel"),
        description=tr("Ekranın tamamının veya çizdiğin bir bölgenin resmini çeker. Windows programları için uygundur.") + " " + LOOK_HINT),
    Operation("oynat", tr("Oynat"), USE, "object.media_play", topic=tr("Kullan"), description=tr("Medyayı başlatır.")),
    Operation("duraklat", tr("Duraklat"), USE, "object.media_pause", topic=tr("Kullan"), description=tr("Medyayı duraklatır.")),
    Operation("sureye_git", tr("Süreye git"), USE, "object.media_seek", (
        Field("saniye", tr("Saniye"), "seconds", "number", 10, required=True),), topic=tr("Kullan"), description=tr("Medyada verilen saniyeye gider.")),
    Operation("ses_duzeyini_ayarla", tr("Ses düzeyini ayarla"), USE, "object.media_volume", (
        Field("yuzde", tr("Ses düzeyi (%)"), "percent", "number", 50, required=True),), topic=tr("Kullan"),
        description=tr("Medyanın ses düzeyini ayarlar.")),
    Operation("isaretle", tr("İşaretle"), USE, "object.check", topic=tr("Kullan"), description=tr("Kutuyu işaretler.")),
    Operation("isareti_kaldir", tr("İşareti kaldır"), USE, "object.uncheck", topic=tr("Kullan"), description=tr("Kutunun işaretini kaldırır.")),
    Operation("dosya_yukle", tr("Dosya yükle"), USE, "object.upload", (
        Field("dosya", tr("Yüklenecek dosya"), "value", "file", required=True),), topic=tr("Kullan"), description=tr("Projedeki bir dosyayı yükler.")),
    Operation("dosya_indir", tr("Dosya indir"), USE, "object.download", (
        Field("dosya", tr("Kaydedilecek dosya"), "value", "save", required=True),), topic=tr("Kullan"),
        description=tr("Tıklayınca inen dosyayı projeye kaydeder.")),
    Operation("hucreyi_oku", tr("Hücreyi oku"), USE, "object.cell", (
        ROW, COLUMN), topic=tr("Oku"), description=tr("Tablodan bir hücre okur. Örnek: “Ayşe” yazan satırın “Tutar” sütunu.")),
    Operation("satirda_tikla", tr("Tablo satırında tıkla"), USE, "object.click_row", (
        Field("satir", tr("Hangi satır?"), "row", "auto", required=True, hint=tr("Satırda geçen bir yazı veya sırası. İlk satır 0.")),
        Field("neye", tr("Satırda neye tıklansın?"), "part", hint=tr("Düğmenin yazısı veya sütunun başlığı. Boşsa satırın kendisi."))), topic=tr("Kullan"),
        description=tr("Tablonun bir satırındaki düğmeye, kutuya veya hücreye tıklar. Örnek: “Ayşe” satırındaki “Sil” düğmesi.")),
    Operation("ac_kapat", tr("Aç veya kapat"), USE, "object.set_open", (
        Field("durum", tr("Hangi hâle gelsin?"), "open", "choice", "acik", choices=(("acik", tr("Açık"), True), ("kapali", tr("Kapalı"), False))),), topic=tr("Kullan"),
        description=tr("Paneli veya menüyü istediğin hâle getirir. Zaten o hâldeyse tıklamaz. Yazısı “göster” ve “gizle” diye değişen düğmelerde kullan.")),
    Operation("tarife_tikla", tr("Tarife uyana tıkla"), USE, "object.list_click", (
        DESCRIBED, TINTED,
        Field("hangisi", tr("Birden çoksa"), "which", "choice", "ilk", choices=(("ilk", tr("İlk sıradaki"), "first"), ("son", tr("Son sıradaki"), "last"),
              ("en_yeni", tr("En yeni, numarası en büyük olan"), "newest"), ("hepsi", tr("Hepsi, sırayla"), "all"))),
        Field("neye", tr("İçinde neye tıklansın?"), "part", hint=tr("Düğmenin yazısı. Boşsa öğenin kendisi.")),
        Field("yoksa", tr("Bulunamazsa"), "absent", "choice", "hata", choices=(("hata", tr("Hata ver"), "fail"), ("bekle", tr("Gelene kadar bekle"), "wait"), ("atla", tr("Tıklama, devam et"), "skip"))),
        Field("saniye", tr("En çok kaç saniye beklensin?"), "seconds", "number", 60, when={"yoksa": ("bekle",)})), topic=tr("Kullan"),
        description=tr("Gruptan yazısı ve rengi uyan öğeye tıklar. Uyan yoksa benzerine tıklamaz, neler olduğunu söyler.")),
    Operation("kac_tane_oku", tr("Kaç tane olduğunu oku"), USE, "object.list_count", (
        Field("neyi", tr("Ne okunsun?"), "value", "choice", "sayi", choices=(("sayi", tr("Kaç tane"), "count"), ("renkler", tr("Renklere göre sayısı"), "colors"), ("yazilar", tr("Yazıları"), "texts"))),
        DESCRIBED, TINTED), topic=READING, description=tr("Grupta şu an kaç öğe olduğunu veya renklere göre dağılımını okur.")),
    Operation("grubu_kontrol_et", tr("Var mı, kaç tane"), CHECK, "assert.list", (
        Field("beklenen", tr("Beklenen"), "compare", "choice", "var", choices=(("var", tr("Var"), "some"), ("yok", tr("Yok"), "none"), ("tam", tr("Tam şu kadar"), "exact"),
              ("en_az", tr("En az şu kadar"), "least"), ("en_cok", tr("En çok şu kadar"), "most"))),
        Field("sayi", tr("Kaç tane?"), "expected", "number", 1, required=True, when={"beklenen": ("tam", "en_az", "en_cok")}),
        DESCRIBED, TINTED), topic=tr("Kontrol"), description=tr("Yazısı ve rengi uyan öğe var mı, yok mu, kaç tane diye bakar. Süre dolana kadar gelmesini veya gitmesini bekler.")),
    Operation("renk_sayisini_kontrol_et", tr("Renklere göre sayısı"), CHECK, "assert.list_colors", (
        Field("beklenen", tr("Beklenen sayılar"), "expected", required=True, hint=tr("Örnek: 2 kırmızı, 1 yeşil, 4 mavi")),), topic=tr("Kontrol"),
        description=tr("Her renkten tam olarak yazdığın kadar olmalı. Yazmadığın bir renk varsa adım başarısız olur.")),
    Operation("grubu_karsilastir", tr("Başka bir grupla karşılaştır"), CHECK, "assert.list_same", (
        Field("diger", tr("Hangi grupla?"), "destination", "family", required=True),
        Field("neye_gore", tr("Ne aynı olmalı?"), "by", "choice", "renk", choices=(("sayi", tr("Yalnız sayısı"), "count"), ("renk", tr("Her renkten sayısı"), "color"), ("yazi", tr("Yazısı ve rengi"), "text"), ("sekil", tr("Simgesinin şekli ve rengi"), "shape")))),
        topic=tr("Kontrol"), description=tr("İki grubu yan yana koyar. Örneğin kameradaki her işaret listede aynı renkle var mı diye bakar, eksik ve fazla olanı söyler.")),
    Operation("dosyaya_yaz", tr("Dosyaya satır ekle"), USE, "data.line", (
        Field("yazi", tr("Yazılacak satır"), "text", required=True, blank=True, hint="${ad};${fiyat}"),
        Field("dosya", tr("Dosya"), "path", "save", "resources/sonuclar.csv", required=True),
        Field("nasil", tr("Nasıl yazılsın?"), "how", "choice", "sona", choices=(("sona", tr("Dosyanın sonuna ekle"), "add"), ("bastan", tr("Önce dosyayı boşalt"), "new")))),
        topic=tr("Dosya"), description=tr("Okuduğun değerleri dosyada biriktirir. CSV dosyası Excel’de açılır; sütunları noktalı virgülle ayır.")),
    Operation("bekle", tr("Bekle"), USE, "runtime.wait", (
        Field("sure", tr("Bekleme süresi (saniye)"), "seconds", "number", 1, required=True),
        Field("sonraki_nesneyi_bekle", tr("Sonraki nesne görünürse beklemeyi bitir"), "until_next", "choice", choices=YES_NO),
        Field("nesne", tr("Görünmesi beklenen nesne"), "until", "advanced")), topic=tr("Bekle"),
        description=tr("Verilen süre kadar bekler. İstersen sonraki nesne görününce beklemeyi erken bitirir.")),
    Operation("gorunmesini_bekle", tr("Görünmesini bekle"), USE, "object.wait_visible", topic=tr("Bekle"),
              description=tr("Nesne görünene kadar bekler.")),
    Operation("durumu_kontrol_et", tr("Durumu kontrol et"), CHECK, {
        "gorunur": "assert.visible", "etkin": "assert.enabled", "gizli": "assert.hidden", "devre_disi": "assert.disabled",
        "var": "assert.exists", "yok": "assert.not_exists"}, (
        Field("beklenen", tr("Beklenen durum"), kind="choice", default="gorunur", choices=(
            ("gorunur", tr("Görünür")), ("etkin", tr("Etkin")), ("gizli", tr("Gizli")), ("devre_disi", tr("Devre dışı")),
            ("var", tr("Sayfada var")), ("yok", tr("Sayfada yok")))),),
        selector="beklenen", topic="Durum", description=tr("Görünür, etkin, gizli veya devre dışı olduğunu doğrular.")),
    Operation("metni_kontrol_et", tr("Metni kontrol et"), CHECK, {"icerir": "assert.text_contains", "esit": "assert.text"}, (
        Field("beklenen", tr("Beklenen metin"), "expected", required=True, blank=True),
        Field("karsilastirma", tr("Karşılaştırma"), kind="choice", default="icerir", choices=MATCH)),
        selector="karsilastirma", topic=tr("Metin"), description=tr("Nesnede görünen metni beklenen metinle karşılaştırır.")),
    Operation("degeri_kontrol_et", tr("Değeri kontrol et"), CHECK, {"icerir": "assert.value_contains", "esit": "assert.value"}, (
        Field("beklenen", tr("Beklenen değer"), "expected", required=True, blank=True),
        Field("karsilastirma", tr("Karşılaştırma"), kind="choice", default="esit", choices=MATCH)),
        selector="karsilastirma", topic=tr("Değer"), description=tr("Alandaki değeri doğrular.")),
    Operation("rengi_kontrol_et", tr("Rengi kontrol et"), CHECK, "assert.object_color", (
        Field("beklenen", tr("Beklenen renk"), "expected", "color", required=True, hint="#1A1E2A"),
        Field("kontrol", tr("Kontrol edilecek renk"), "value", "choice", "yazi", choices=(
            ("yazi", tr("Yazı"), "color"), ("arka_plan", tr("Arka plan"), "background-color"))),
        Field("en_az_benzerlik", tr("En az benzerlik (%)"), "minimum", "number", SIMILARITY),
        Field("tolerans", tr("Tolerans (0–255)"), "tolerance", "advanced")), topic=tr("Renk"),
        description=tr("Yazı veya arka plan rengini doğrular.")),
    Operation("ekran_rengini_dogrula", tr("Ekran rengini kontrol et"), CHECK, "assert.color", (
        Field("beklenen_deger", tr("Beklenen renk"), "expected", "color", required=True, hint="#1A1E2A"),
        Field("ekran_bolgesi", tr("Ekran bölgesi"), "region"),
        Field("en_az_benzerlik", tr("En az benzerlik (%)"), "minimum", "number", SIMILARITY),
        Field("tolerans", tr("Tolerans (0–255)"), "tolerance", "advanced")), topic=tr("Renk"),
        description=tr("Ekrandaki bir bölgenin rengini doğrular.")),
    Operation("gorseli_karsilastir", tr("Görseli karşılaştır"), CHECK, "assert.object_image", (
        Field("referans", tr("Referans görsel"), "reference", "reference", required=True),
        Field("en_az_benzerlik", tr("En az benzerlik (%)"), "minimum", "number", 95)), topic=tr("Görsel"),
        description=tr("Nesnenin görüntüsünü referans görselle karşılaştırır.")),
    Operation("sesi_kontrol_et", tr("Sesi kontrol et"), CHECK, "assert.web_audio", (
        Field("beklenen", tr("Beklenen ses"), "expected", "choice", "caliyor", choices=(
            ("caliyor", tr("Çalıyor"), True), ("sessiz", tr("Sessiz"), False))),
        Field("dinleme_suresi", tr("Dinleme süresi (sn)"), "seconds", "number", 2),
        Field("esik", LOUDNESS_LABEL, "threshold", "advanced", "normal", choices=LOUDNESS, hint=LOUDNESS_HINT)), topic=tr("Ses"),
        description=tr("Medyanın ses çıkarıp çıkarmadığını doğrular.")),
    Operation("windows_sesini_dogrula", tr("Windows sesini kontrol et"), CHECK, "assert.audio", (
        Field("surec_adi_veya_pid", tr("Hangi uygulama?"), "process", "process", choices=HEARD_IN, hint=tr("Boş bırakırsan bilgisayardaki bütün sesler"), when={"beklenen_deger": (*ANY_SOUND, *OWN_SOUND)}),
        Field("sure", tr("Kaç saniye dinlensin?"), "seconds", "number", 2, when={"beklenen_deger": ANY_SOUND}),
        Field("sinyal_esigi", LOUDNESS_LABEL, "threshold", "editable", "normal", LOUDNESS, hint=LOUDNESS_HINT, when={"beklenen_deger": ANY_SOUND}),
        Field("beklenen_deger", tr("Beklenen ses"), "expected", "choice", "caliyor", choices=HEARD),
        Field("en_az_sure", tr("En az kaç saniye sürsün?"), "lasting", "number", hint=tr("Boşsa bir anlık ses de yeter. Örnek: 0,5"), when={"beklenen_deger": ("caliyor",)}),
        Field("ses", tr("Hangi ses?"), "sound", "sound", required=True, when={"beklenen_deger": OWN_SOUND}),
        Field("bekleme", tr("En çok kaç saniye beklensin?"), "seconds", "number", 10, when={"beklenen_deger": OWN_SOUND}),
        Field("benzerlik", tr("En az benzerlik (%)"), "similarity", "number", 80, when={"beklenen_deger": OWN_SOUND}),
        Field("ne_zamandan", tr("Ne zamandan beri?"), "since", "choice", "son_islem", choices=SINCE, when={"beklenen_deger": OWN_SOUND})),
        topic=tr("Kontrol"), description=tr("Bilgisayardan ses geliyor mu, kaydettiğin ses çaldı mı diye bakar. Mikrofonu dinlemez. Beklediğin gibi değilse adım başarısız olur.")),
    Operation("isareti_kontrol_et", tr("İşareti kontrol et"), CHECK, "assert.checked", (
        Field("beklenen", tr("Beklenen durum"), "expected", "choice", "isaretli", choices=(
            ("isaretli", tr("İşaretli"), True), ("bos", tr("İşaretsiz"), False))),), topic="Durum", description=tr("Kutunun işaretli olup olmadığını doğrular.")),
    Operation("secimi_kontrol_et", tr("Seçimi kontrol et"), CHECK, "assert.selected", (
        Field("beklenen", tr("Beklenen durum"), "expected", "choice", "secili", choices=(
            ("secili", tr("Seçili"), True), ("secili_degil", tr("Seçili değil"), False))),), topic="Durum",
        description=tr("Nesnenin seçili olup olmadığını doğrular.")),
)
SPARE = Field("yedek", tr("Bulunamazsa"), "fallback", "spare")
MATCHING = (Field("eslesme", tr("En az eşleşme (%)"), "similarity", "number", IMAGE_MATCH),
            Field("bolge", tr("Aranacak bölge"), "region"),
            Field("farkli_boyutlar", tr("Farklı boyutlarda da ara"), "any_size", "choice", "gorsel", choices=(
                ("gorsel", tr("Görselin ayarındaki gibi"), None), ("evet", tr("Evet"), True), ("hayir", tr("Hayır"), False))))
IMAGE_OPERATIONS = (
    Operation("gorsele_tikla", tr("Görsele tıkla"), USE, PRESSED, (
        Field("tur", tr("Tıklama türü"), kind="choice", default="tek", choices=PRESSED_CHOICES), *MATCHING, HELD),
        selector="tur", topic=tr("Görsel"), description=tr("Görseli ekranda bulur ve tıklama noktasına tıklar.")),
    Operation("gorsel_gorunurse_tikla", tr("Görünürse tıkla"), USE, "object.click_if_visible", (
        Field("saniye", APPEAR_LABEL, "seconds", "number", 2), *MATCHING), topic=tr("Görsel"), description=OPTIONAL_CLICK),
    Operation("gorsel_gorunuyorsa", tr("Görsel görünüyorsa"), USE, "flow.if_visible", (
        SEEN, Field("saniye", APPEAR_LABEL, "seconds", "number", 2), *MATCHING), topic=tr("Koşul"), description=IF_VISIBLE),
    Operation("gorsele_yaz", tr("Tıkla ve yaz"), USE, "object.write", (
        Field("deger", tr("Yazılacak metin"), "value", required=True, blank=True), *MATCHING), topic=tr("Görsel"),
        description=tr("Görseli bulur, tıklar ve metni klavyeden yazar.")),
    Operation("gorselin_uzerine_gel", tr("Üzerine gel"), USE, "object.hover", MATCHING, topic=tr("Görsel"),
              description=tr("Fareyi görselin tıklama noktasına götürür.")),
    Operation("gorseli_surukle", tr("Sürükle ve bırak"), USE, "object.drag", (
        Field("hedef_gorsel", tr("Bırakılacak görsel"), "destination", "image", required=True), *MATCHING), topic=tr("Görsel"),
        description=tr("Görseli tutar ve başka bir görselin üzerine bırakır.")),
    Operation("gorseli_bekle", tr("Görünmesini bekle"), USE, "object.wait_visible", MATCHING, topic=tr("Görsel"),
              description=tr("Görsel ekranda görünene kadar bekler.")),
    Operation("gorselin_kaybolmasini_bekle", tr("Kaybolmasını bekle"), USE, "object.wait_hidden", MATCHING, topic=tr("Görsel"),
              description=tr("Görsel ekrandan kaybolana kadar bekler.")),
    Operation("gorseldeki_yaziyi_oku", tr("Görseldeki yazıyı oku"), USE, "object.read_text", MATCHING, topic=tr("Görsel"),
              description=tr("Görseli ekranda bulur ve üzerindeki yazıyı okur. Okunan yazı değişkende saklanabilir.")),
    Operation("gorseldeki_yaziyi_kontrol_et", tr("Görselde bu yazı var mı"), CHECK, "assert.text_contains", (
        Field("beklenen", tr("Beklenen metin"), "expected", required=True), *MATCHING), topic=tr("Görsel"),
        description=tr("Görseli ekranda bulur ve üzerinde beklenen yazının geçtiğini doğrular.")),
    Operation("gorseli_kontrol_et", tr("Görsel ekranda var mı"), CHECK, {"var": "assert.visible", "yok": "assert.hidden"}, (
        Field("beklenen", tr("Beklenen sonuç"), kind="choice", default="var", choices=(
            ("var", tr("Ekranda var")), ("yok", tr("Ekranda yok")))), *MATCHING), selector="beklenen", topic=tr("Görsel"),
        description=tr("Görselin seçilen süre içinde, istenen eşleşme yüzdesiyle ekranda olup olmadığını doğrular.")),
)
SECTIONS = {
    "click": (tr("Tıkla ve seç"), "pick"), "write": (tr("Yaz ve tuşa bas"), "textbox"), "check": (tr("Kontrol et"), "check"), "wait": (tr("Bekle"), "clock"),
    "logic": (tr("Koşul ve döngü"), "tree"), "value": (tr("Oku, sakla ve hesapla"), "variable"), "page": (tr("Sayfa ve sekme"), "page"), "browser": (tr("Tarayıcı"), "browser"),
    "screen": (tr("Görsel ve ekran"), "image"), "media": (tr("Dosya, video ve ses"), "video"), "windows": (tr("Windows uygulaması"), "windows"),
    "shared": (tr("Adım setleri"), "group"), "library": (tr("Kütüphane"), "group"),
}
FAMILIES = {
    "wait": ("web.wait_", "object.wait_", "vision.wait_", "runtime.wait"), "check": ("assert.",),
    "write": ("object.write", "object.append", "object.clear", "object.press", "web.press", "web.type"),
    "media": ("assert.file", "assert.pdf_text", "data.pdf_text", "data.line", "web.pdf", "object.upload", "object.download", "object.media_", "audio."), "screen": ("object.screenshot", "object.highlight", "web.screenshot", "vision."),
    "value": ("object.exists", "object.visible", "object.enabled", "object.checked", "object.selected", "web.dialog_text", "object.read", "object.options", "object.cell", "object.bounds", "object.row_count", "object.list_count", "vision.ocr", "vision.color", "web.url", "web.title", "runtime.", "data."),
    "click": ("object.", "vision.click_text"), "shared": ("flow.shared",), "logic": ("flow.",), "page": ("web.",), "windows": ("windows.",), "library": ("library.",),
}
CROWDED = 20
SHELVES = {
    tr("Sayfa"): ("web.", "assert.url", "assert.title", "assert.page_text", "assert.dialog"),
    tr("Dosya ve servis"): ("assert.file", "assert.pdf_text", "assert.request", "assert.response", "data.request"),
    tr("Ekran, görsel ve ses"): ("vision.", "assert.color", "assert.audio", "assert.window", "assert.image", "assert.similarity", "assert.ocr", "assert.screenshot"),
}
KEYWORDS = {
    "tikla": "bas dokun dugme buton klik click", "gorsele_tikla": "bas dokun resim ikon click", "gorunurse_tikla": "varsa tikla cerez reklam", "yaz": "doldur gir form metin parola sifre type input",
    "gorsele_yaz": "doldur gir type input", "tus_gonder": "bas enter tab klavye kisayol key", "tusa_bas": "enter tab esc klavye kisayol key", "sec": "liste acilir menu dropdown select",
    "isaretle": "kutu onay tik checkbox", "isareti_kaldir": "kutu onay tik checkbox", "uzerine_gel": "fare mouse hover", "surukle_ve_birak": "tasi drag drop", "gorseli_surukle": "tasi drag drop",
    "sayfaya_git": "url link adres site ac navigate", "yeni_sekme_ac": "tab url site", "sayfayi_yenile": "refresh reload f5", "onceki_sayfaya_don": "geri back", "sayfayi_kaydir": "scroll asagi yukari",
    "kaydir": "scroll asagi yukari", "bekle": "sure saniye dur sleep wait", "gorunmesini_bekle": "yuklenmesini cikmasini wait", "sayfanin_acilmasini_bekle": "sayfanin acilmasini yuklenmesini gecis dogru sayfa mi web adresi url kontrol degisti yonlendi wait", "sayfa_adresini_dogrula": "url dogru sayfa mi link gecis", "sayfanin_yuklenmesini_bekle": "acilmasini wait load network",
    "sayfada_yazi_bekle": "gorunmesini kaybolmasini yukleniyor wait text", "sonraki_sayfaya_git": "ileri forward", "klavyeden_yaz": "type yazi gir", "fare_tekerlegini_cevir": "mouse scroll kaydir wheel", "basili_tut": "uzun bas long press hold",
    "sayfayi_pdf_olarak_kaydet": "yazdir print cikti", "uyari_kutusunu_kontrol_et": "alert confirm popup mesaj", "dosyayi_kontrol_et": "indi mi download indirilen", "pdf_yazisini_oku": "fatura belge dokuman metin al sakla", "pdfte_yazi_var_mi": "fatura belge dokuman metin dogrula",
    "api_istegi_gonder": "rest json servis http get post istek at web servisi", "api_yanitini_kontrol_et": "rest json servis http get post istek dogrula web servisi",
    "sayfada_yaziyi_kontrol_et": "dogrula metin assert text", "durumu_kontrol_et": "dogrula gorunur var yok etkin assert", "metni_kontrol_et": "dogrula yazi esit assert", "degeri_kontrol_et": "dogrula esit assert",
    "gorunuyorsa": "eger varsa yoksa if", "gorsel_gorunuyorsa": "eger varsa yoksa if", "sayfada_yazi_varsa": "eger yoksa if", "degisken_varsa": "eger varsa yoksa tanimli bos dolu if", "deger_uyuyorsa": "eger esitse buyukse kucukse degisken if",
    "degilse": "yoksa olmazsa eger else", "ilk_uygun_olani_yap": "secenek secenekler alternatif switch case hangisi varsa birinden biri veya ya da eger any alter", "tekrarla": "dongu kez loop for tekrar while", "dosyadaki_her_satir_icin": "dongu excel csv veri loop data tekrar foreach", "listedeki_her_deger_icin": "dongu loop tekrar foreach",
    "metni_oku": "yazi al kopyala cek sakla degisken get", "degeri_oku": "al kopyala cek sakla degisken get", "secili_degeri_oku": "liste sakla get", "hucreyi_oku": "tablo sakla get", "sayfa_adresini_oku": "url sakla", "degisken_ata": "sakla kaydet tanimla variable set",
    "dosyaya_yaz": "kaydet excel csv sakla biriktir rapor sonuc", "satirda_tikla": "tablo satir sil duzenle bas liste", "ac_kapat": "panel menu goster gizle daralt genislet open close show hide toggle switch", "tarife_tikla": "benzer liste kamera renk yazi satir isaret", "kac_tane_oku": "say sayi adet renk liste kamera count", "grubu_kontrol_et": "say sayi adet renk liste kamera bekle", "renk_sayisini_kontrol_et": "say adet liste kamera", "grubu_karsilastir": "liste kamera ayni esit renk sayi", "hesapla": "topla cikar carp bol matematik", "deger_uret": "rastgele tarih saat random eposta e-posta mail isim", "kutuphane_islevini_calistir": "python kod fonksiyon script javascript sql veritabani", "yazinin_bir_bolumunu_al": "ayikla kes sayi", "sayfanin_goruntusunu_al": "ekran goruntusu resim cek screenshot yorum bak", "gorseli_kaydet": "ekran goruntusu resim cek screenshot bolge yorum bak", "ekran_goruntusu_al": "ekran goruntusu resim cek screenshot bolge yorum bak",
    "gorseldeki_yaziyi_oku": "ocr metin al sakla", "gorseldeki_yaziyi_kontrol_et": "ocr metin dogrula", "ekrandaki_yaziyi_oku": "ocr", "ekrandaki_yaziya_tikla": "ocr bas", "dosya_yukle": "ekle upload", "dosya_indir": "kaydet download", "ortak_adimlar": "giris login tekrar kullan",
    "gizlenmesini_bekle": "kaybolmasini yukleniyor bitmesini hidden wait", "hucre_metnini_dogrula": "tablo satir sutun assert", "tarayici_gorunumunu_boyutlandir": "mobil telefon tablet responsive ekran",
    "tarayici_ac": "chrome edge baslat", "tarayiciyi_kapat": "bitir cik", "windows_uygulamasini_ac": "program exe baslat", "klavye_kisayolu_gonder": "ctrl alt tus",
}
BROWSER = ("tarayici_ac", "tarayiciyi_kapat", "tarayici_penceresini_ayarla", "sayfayi_yakinlastir", "tarayici_gorunumunu_boyutlandir",
           "tarayici_iletisim_kutusunu_yonet", "tarayici_depolamasini_yonet", "cerezleri_temizle")
REPLACED = {"sayfa_gecmisinde_gezin"}
ALSO = {"page": ("sayfanin_acilmasini_bekle", "sayfanin_yuklenmesini_bekle", "sayfada_yazi_bekle", "sayfa_adresini_dogrula", "sayfa_basligini_dogrula", "sayfada_yaziyi_kontrol_et"),
        "check": ("sayfanin_acilmasini_bekle", "dosyayi_kontrol_et", "pdfte_yazi_var_mi")}
PAGE_ORDER = ("sayfaya_git", "sayfanin_acilmasini_bekle", "sayfa_adresini_dogrula", "sayfa_basligini_dogrula", "sayfada_yaziyi_kontrol_et", "sayfanin_yuklenmesini_bekle", "sayfada_yazi_bekle",
              "sayfayi_yenile", "onceki_sayfaya_don", "sonraki_sayfaya_git", "sayfayi_kaydir", "fare_tekerlegini_cevir", "yeni_sekme_ac", "sekmeye_gec", "sekmeyi_kapat", "diger_sekmeleri_kapat")
WAITING = {"bekle", "sayfanin_acilmasini_bekle", "gorunmesini_bekle", "ekranda_yazi_gorunmesini_bekle", "gorseli_bekle", "gorselin_kaybolmasini_bekle"}
READERS = ("metni_oku", "degeri_oku", "secili_degeri_oku", "hucreyi_oku", "ekrandaki_yaziyi_oku", "gorseldeki_yaziyi_oku", "sayfa_adresini_oku", "sayfa_basligini_oku")
IMAGE_NAMES = {operation.name for operation in IMAGE_OPERATIONS}
TYPES = {
    "metin_alani": (tr("Metin alanı"), "textbox"), "dugme": (tr("Düğme"), "button"), "baglanti": (tr("Bağlantı"), "link"),
    "liste": (tr("Açılır liste"), "combobox"), "gorsel": (tr("Görsel"), "image"), "video": (tr("Video"), "video"), "ses": (tr("Ses"), "audio"),
    "metin": (tr("Metin"), "text"), "onay": (tr("Onay kutusu"), "checkbox"), "secenek": (tr("Seçenek"), "radio"), "tablo": (tr("Tablo"), "table"),
    "dosya": (tr("Dosya alanı"), "upload"), "sekme": (tr("Sekme"), "tab"), "kaydirici": (tr("Kaydırıcı"), "slider"),
    "grup": (tr("Liste"), "list"), "benzerler": (tr("Benzerler grubu"), "list"), "cerceve": (tr("Çerçeve"), "frame"), "pencere": (tr("Pencere"), "dialog"), "nesne": (tr("Nesne"), "object"),
}
ROLES = {
    "textbox": "metin_alani", "searchbox": "metin_alani", "edit": "metin_alani", "password": "metin_alani", "date": "metin_alani",
    "spinbutton": "metin_alani", "spinner": "metin_alani", "document": "metin_alani", "input": "metin_alani", "textarea": "metin_alani",
    "button": "dugme", "menuitem": "dugme", "splitbutton": "dugme", "link": "baglanti", "hyperlink": "baglanti", "a": "baglanti",
    "combobox": "liste", "select": "liste", "listbox": "liste", "img": "gorsel", "image": "gorsel", "svg": "gorsel", "canvas": "gorsel",
    "video": "video", "audio": "ses", "checkbox": "onay", "switch": "onay", "radio": "secenek", "radiobutton": "secenek",
    "table": "tablo", "grid": "tablo", "file": "dosya", "tab": "sekme", "tabitem": "sekme", "slider": "kaydirici",
    "family": "benzerler", "list": "grup", "tree": "grup", "ul": "grup", "ol": "grup", "menu": "grup", "iframe": "cerceve", "dialog": "pencere", "window": "pencere",
    "heading": "metin", "text": "metin", "status": "metin", "paragraph": "metin", "label": "metin", "output": "metin", "alert": "metin",
}
STATE, TEXT, VALUE, COLOR, IMAGE = ("durumu_kontrol_et", "metni_kontrol_et", "degeri_kontrol_et", "rengi_kontrol_et",
                                    "gorseli_karsilastir")
CLICKABLE = ("tikla", "gorunurse_tikla", "uzerine_gel", "metni_oku")
COMMON_CHECKS = (STATE, TEXT, COLOR, IMAGE)
MEDIA = (("oynat", "duraklat", "sureye_git", "ses_duzeyini_ayarla"), (STATE, "sesi_kontrol_et", IMAGE))
FREQUENT = {
    "metin_alani": (("yaz", "temizle", "degeri_oku", "tus_gonder", "odaklan"), (STATE, VALUE, COLOR, IMAGE)),
    "dugme": ((*CLICKABLE, "ac_kapat"), COMMON_CHECKS), "benzerler": (("tarife_tikla", "kac_tane_oku"), ("grubu_kontrol_et", "renk_sayisini_kontrol_et", "grubu_karsilastir")),
    "baglanti": (("tikla", "gorunurse_tikla", "yeni_sekmede_ac", "uzerine_gel", "metni_oku", "adresi_oku"), COMMON_CHECKS),
    "liste": (("sec", "secili_degeri_oku", "secenekleri_oku"), (STATE, VALUE, COLOR, IMAGE)),
    "gorsel": (("tikla", "uzerine_gel", "gorseli_kaydet"), (IMAGE, STATE)),
    "video": MEDIA, "ses": MEDIA, "metin": (("metni_oku",), COMMON_CHECKS),
    "onay": (("isaretle", "isareti_kaldir", "tikla"), ("isareti_kontrol_et", STATE, IMAGE)),
    "secenek": (("isaretle", "tikla"), ("isareti_kontrol_et", STATE, IMAGE)),
    "tablo": (("satirda_tikla", "hucreyi_oku", "satir_sayisini_oku", "metni_oku"), ("hucre_metnini_dogrula", "satir_sayisini_dogrula", STATE, IMAGE)),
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
    found = plain_field(action, param)
    for key, value in DETAILS.get((action, param), {}).items():
        setattr(found, key, tuple((*choice, choice[0])[:3] for choice in value) if key == "choices" else value)
    return found


def plain_field(action, param):
    label, required = field_label(param, action), param in REQUIRED.get(action, ())
    name = ascii_key(field_name(param, action).split(" (")[0], param)
    choices = OPERATION_CHOICES.get(action, ()) if param == "operation" else CHOICES.get(param, ())
    kind = "choice" if choices else "number" if param in NUMBERS else "text" if param in TEXTS else "auto"
    if param in FLAGS:
        kind, choices = "choice", YES_NO
    kind = PATHS.get(param, kind)
    if param == "value" and action in {"object.read_color", "assert.object_color"}:
        kind, choices = "choice", (("yazi", tr("Yazı"), "color"), ("arka_plan", tr("Arka plan"), "background-color"))
    if param == "lang":
        kind = "advanced"
    if param == "threshold":
        return Field(name, LOUDNESS_LABEL, param, "editable", "normal", LOUDNESS, hint=LOUDNESS_HINT)
    if param == "seconds" and "threshold" in ACTIONS[action].params:
        return Field(name, tr("Kaç saniye dinlensin?"), param, "number", 2)
    return Field(name, label, param, kind, choices=choices, required=required, blank=(action, param) in BLANK_ALLOWED)


@lru_cache(maxsize=1)
def registry():
    result = {operation.name: operation for operation in SPECIFIC}
    covered = {action for operation in SPECIFIC if not operation.fixed for action in operation.actions.values()}
    for action, definition in ACTIONS.items():
        if action in covered or action == "comment":
            continue
        label = action_label(action)
        name, used = ascii_key(action_name(action)), set()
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
                                 topic=tr("Kontrol") if action.startswith("assert.") else tr("Diğer"))
    result.update((operation.name, operation) for operation in IMAGE_OPERATIONS)
    for operation in result.values():
        if set(operation.actions.values()) & SPARABLE and SPARE not in operation.fields:
            operation.fields = (*operation.fields, SPARE)
    return result


class LibraryOperation(Operation):
    __slots__ = ("places",)

    def __init__(self, base, parameters, places):
        fields = [Field(name, name, name, "auto", required=needed, blank=True, hint=tr("Boş bırakırsan: {}", default) if default else "")
                  for name, needed, default in parameters]
        super().__init__(base.name, base.label, base.group, "library.call", fields, topic=base.topic, description=base.description)
        self.places = places

    def build(self, values):
        given = {field.name: values[field.name] for field in self.fields if values.get(field.name) is not None and (field.required or values[field.name] != "")}
        if missing := next((field for field in self.fields if field.required and field.name not in given), None):
            raise ValueError(tr("{} alanını doldur.", missing.label))
        args = []
        for field in self.fields[:self.places]:
            if field.name not in given:
                break
            args.append(given.pop(field.name))
        return "library.call", {**({"args": args} if args else {}), **({"kwargs": given} if given else {})}

    def read(self, action, params):
        args, kwargs = params.get("args") or [], params.get("kwargs") or {}
        names = [field.name for field in self.fields]
        if not isinstance(args, list) or not isinstance(kwargs, dict) or len(args) > self.places or set(kwargs) - set(names):
            return None
        return {**dict(zip(names, args)), **kwargs}


def supports(operation, actions):
    return [variant for variant, action in operation.actions.items() if action in actions]


def object_operations(engine, entry):
    if engine == "vision":
        return *([item for item in IMAGE_OPERATIONS if item.group == group] for group in (USE, CHECK)), []
    actions = set(object_actions(engine, entry))
    kind = element_type(entry)
    available = {name: operation for name, operation in registry().items() if supports(operation, actions)
                 and name not in IMAGE_NAMES and (name != "adresi_oku" or kind == "baglanti") and (name != "secili_degeri_oku" or kind == "liste")
                 and (name != "degeri_oku" or kind != "liste")}
    uses, checks = FREQUENT.get(kind, (CLICKABLE, COMMON_CHECKS))
    frequent = ([available[name] for name in uses if name in available], [available[name] for name in checks if name in available])
    shown = {operation.name for group in frequent for operation in group}
    return (*frequent, [operation for name, operation in available.items() if name not in shown])


def free_operations():
    return [operation for operation in registry().values() if operation.target_kind != "object" and operation.name not in REPLACED]


def section_of(operation):
    action = next(iter(operation.actions.values()))
    if operation.name in WAITING:
        return "wait"
    if operation.name in BROWSER:
        return "browser"
    return max(((len(prefix), key) for key, prefixes in FAMILIES.items() for prefix in prefixes if action.startswith(prefix)), default=(0, "value"))[1]


def sections(operations):
    found = {key: [] for key in SECTIONS}
    for operation in operations:
        for key in dict.fromkeys((section_of(operation), *(key for key, names in ALSO.items() if operation.name in names))):
            found[key].append(operation)
    order = {name: place for place, name in enumerate(dict.fromkeys((*BROWSER, *KEYWORDS)))}
    for items in found.values():
        items.sort(key=lambda item: order.get(item.name, len(order)))
    found["page"].sort(key=lambda item: PAGE_ORDER.index(item.name) if item.name in PAGE_ORDER else len(PAGE_ORDER))
    return [(key, *SECTIONS[key], items) for key, items in found.items() if items]


def shelves(items):
    found = {}
    for item in items:
        action = next(iter(item.actions.values()))
        known = next((title for title, prefixes in SHELVES.items() if action.startswith(prefixes)), tr("Değişken ve değer"))
        found.setdefault(tr("Nesne") if item.target_kind == "object" else known, []).append(item)
    return [*found.items()] if len(items) > CROWDED and len(found) > 1 else [("", items)]


def is_image(target):
    return isinstance(target, str) and target.startswith("images.")


def describe_step(step):
    return describe(step.get("action", ""), step.get("params"), IMAGE_NAMES if is_image(step.get("target")) else ())


@lru_cache(maxsize=1)
def by_action():
    found = {}
    for operation in registry().values():
        for action in dict.fromkeys(operation.actions.values()):
            found.setdefault(action, []).append(operation)
    return found


def describe(action, params, prefer=()):
    matches = [(operation, values) for operation in by_action().get(action, ())
               if (values := operation.read(action, params or {})) is not None]
    matches.sort(key=lambda match: (match[0].name not in prefer, not match[0].fixed))
    return matches[0] if matches else (None, None)
