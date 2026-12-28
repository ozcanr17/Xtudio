from dataclasses import dataclass
from app.language import tr
from automation.reporting import NOTHING_CHECKED


@dataclass(slots=True)
class WorkState:
    page: str = "objects"
    engine: str = "web"
    connected: bool = False
    objects: int = 0
    mode: str = ""
    selected: bool = False
    images: int = 0
    image: bool = False
    shelf: str = "images"
    results: int = 0
    result: bool = False
    empty: int = 0
    failed: bool = False
    outcome: str = ""
    unchecked: bool = False
    draft: int = 0
    moved: bool = False
    replaying: bool = False
    test: str = ""
    steps: int = 0
    runnable: bool = False
    running: bool = False
    paused: bool = False
    finished: bool = False
    code: bool = False
    suite: bool = False
    accept: str = ""
    broken: int = 0
    planning: bool = False
    planned: bool = False
    done: str = ""
    progress: str = ""


@dataclass(slots=True)
class Guide:
    status: str
    level: str
    hint: str
    owner: str = ""
    action: str = ""
    glyph: str = ""
    done: str = ""


def objects_step(state):
    if state.mode == "pick":
        return tr("Hedefte bir nesneye tıkla"), "", "", ""
    if state.mode == "collect":
        return tr("Seçimi bitir"), "footer", "end_collection", "stop"
    if state.engine == "windows":
        if not state.objects:
            return tr("Pencereyi seç ve Tara düğmesine bas"), "scan", "", ""
    elif not state.connected:
        return tr("Adresi yaz ve Aç düğmesine bas"), "open", "", ""
    elif not state.objects:
        return tr("Tara düğmesine bas"), "scan", "", ""
    if state.engine == "windows":
        return (tr("İşlemi seç ve teste ekle"), "", "", "") if state.selected else (tr("Listeden bir nesne seç"), "", "", "")
    return tr("Senaryoyu kaydet"), "footer", "show_recording", ""


def recording_step(state):
    if state.mode == "record":
        return tr("Senaryoyu bitirince kaydı durdur"), "", "", ""
    if state.replaying:
        return tr("Taslağın bitmesini bekle"), "", "", ""
    if state.empty:
        return tr("Boş adımın işlemini seç"), "", "", ""
    if state.moved:
        return tr("Yeni kaydı başlat veya testi aç"), "", "", ""
    if state.draft:
        return tr("Teste aktar"), "footer", "transfer", "arrow"
    return tr("Kaydı başlat"), "", "", ""


SHELVES = {"images": (tr("Ekrandan al düğmesine bas"), tr("Ekranda ara veya teste ekle")), "regions": (tr("Statik veya Dinamik ile bölge al"), tr("Ekranda gösterebilir veya adını değiştirebilirsin")),
           "sounds": (tr("Ses kaydet düğmesine bas"), tr("Dinle veya teste ekle"))}


def images_step(state):
    first, ready = SHELVES[state.shelf]
    return (ready if state.image else tr("Listeden birini seç")) if state.images else first, "", "", ""


def results_step(state):
    if state.running and not state.paused:
        return tr("Testi durdur"), "footer", "stop", "stop"
    if not state.results:
        return tr("Önce bir test çalıştır"), "footer", "show_tests", "arrow"
    return tr("Sonucu incele veya dışa aktar") if state.result else tr("Aramayı veya süzgeci değiştir"), "", "", ""


def help_step(state):
    return tr("Bir konu seç"), "", "", ""


def settings_step(state):
    return tr("Ayarı değiştir ve kaydet"), "", "", ""


def tests_step(state):
    if state.paused:
        return tr("Teste devam et"), "footer", "pause", "run"
    if state.running:
        return tr("Testi durdur"), "footer", "stop", "stop"
    if state.planning:
        return (tr("Şimdi çalıştır"), "footer", "run", "run") if state.planned else (tr("Yeni zamanlama ekle"), "", "", "")
    if not state.test:
        return tr("Bir test seç veya oluştur"), "", "", ""
    if state.accept:
        return state.accept, "footer", "accept", ""
    if state.broken:
        return tr("Kodda {}. satırı düzelt", state.broken), "", "", ""
    if state.empty:
        return tr("Boş adımın işlemini seç"), "", "", ""
    if not state.runnable:
        return tr("Sete test ekle") if state.suite else tr("İlk adımı ekle"), "", "", ""
    subject = tr("Seti") if state.suite else tr("Testi")
    return tr("{} yeniden çalıştır", subject) if state.finished else tr("{} çalıştır", subject), "footer", "run", "run"


def status(state):
    if state.page == "tests" and state.broken:
        return tr("Kodda {}. satır düzeltilmeli", state.broken), "error"
    if state.running:
        return "  ·  ".join(filter(None, (tr("Test duraklatıldı") if state.paused else tr("Test çalışıyor"), state.progress))), "running"
    if state.empty and state.page in {"recording", "tests"}:
        return tr("{} adım boş, çalıştırmadan önce işlemini seç", state.empty), "warning"
    if state.page == "recording":
        if state.mode == "record":
            return tr("Kayıt sürüyor, tarayıcıdaki işlemlerin adım oluyor"), "running"
        return tr("Taslak kendiliğinden saklanır") if state.draft else "", "muted"
    if state.page == "objects" and state.engine == "web":
        if not state.connected:
            return tr("Tarayıcı kapalı"), "muted"
        return tr("Tarayıcı açık, {} nesne listede", state.objects) if state.objects else tr("Tarayıcı açık"), "success"
    if state.page == "tests" and state.outcome in {"FAIL", "ERROR"}:
        return tr("Çalıştırma bitti, sonuçlar listede"), "muted"
    if state.unchecked:
        return NOTHING_CHECKED, "warning"
    if state.page == "tests" and state.outcome == "PASS":
        return tr("Son çalıştırma başarılı"), "success"
    return "", "muted"


def guide(state):
    steps = {"objects": objects_step, "images": images_step, "recording": recording_step, "tests": tests_step, "results": results_step,
             "help": help_step, "settings": settings_step}
    hint, owner, action, glyph = steps[state.page](state)
    return Guide(*status(state), hint, owner, action, glyph, state.done)
