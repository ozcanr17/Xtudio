from dataclasses import dataclass
from app.language import tr


@dataclass(slots=True)
class WorkState:
    page: str = "objects"
    engine: str = "web"
    connected: bool = False
    objects: int = 0
    mode: str = ""
    page_name: str = ""
    selected: str = ""
    draft: int = 0
    replaying: bool = False
    test: str = ""
    steps: int = 0
    runnable: bool = False
    running: bool = False
    finished: bool = False
    code: bool = False
    suite: bool = False
    accept: str = ""
    broken: int = 0
    done: str = ""


@dataclass(slots=True)
class Guide:
    here: str
    selected: str
    hint: str
    owner: str = ""
    action: str = ""
    glyph: str = ""
    done: str = ""


PAGE_NAMES = {"objects": tr("Nesneler"), "recording": tr("Kayıt"), "tests": tr("Testler")}


def joined(*parts):
    return ", ".join(part for part in parts if part)


def objects_step(state):
    if state.mode == "pick":
        return tr("Hedefte bir nesneye tıkla"), "", "", ""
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
    if state.draft:
        return tr("Teste aktar"), "footer", "transfer", "arrow"
    return tr("Kaydı başlat"), "", "", ""


def tests_step(state):
    if state.running:
        return tr("Testi durdur"), "footer", "stop", "stop"
    if not state.test:
        return tr("Bir test seç veya oluştur"), "", "", ""
    if state.accept:
        return state.accept, "footer", "accept", ""
    if state.broken:
        return tr("Kodda {}. satırı düzelt", state.broken), "", "", ""
    if not state.runnable:
        return tr("Pakete test ekle") if state.suite else tr("İlk adımı ekle"), "", "", ""
    subject = tr("Paketi") if state.suite else tr("Testi")
    return tr("{} yeniden çalıştır", subject) if state.finished else tr("{} çalıştır", subject), "footer", "run", "run"


def guide(state):
    steps = {"objects": objects_step, "recording": recording_step, "tests": tests_step}
    detail = {"objects": state.page_name, "recording": tr("taslak") if state.draft else "",
              "tests": joined(state.test, tr("kod") if state.code else "")}
    hint, owner, action, glyph = steps[state.page](state)
    return Guide(joined(PAGE_NAMES[state.page], detail[state.page]), state.selected or tr("Yok"), hint, owner, action, glyph, state.done)
