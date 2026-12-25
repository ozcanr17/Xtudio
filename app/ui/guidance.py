from dataclasses import dataclass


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


PAGE_NAMES = {"objects": "Nesneler", "recording": "Kayıt", "tests": "Testler"}


def joined(*parts):
    return ", ".join(part for part in parts if part)


def objects_step(state):
    if state.mode == "pick":
        return "Hedefte bir nesneye tıkla", "", "", ""
    if state.engine == "windows":
        if not state.objects:
            return "Pencereyi seç ve Tara düğmesine bas", "scan", "", ""
    elif not state.connected:
        return "Adresi yaz ve Aç düğmesine bas", "open", "", ""
    elif not state.objects:
        return "Tara düğmesine bas", "scan", "", ""
    if state.engine == "windows":
        return ("İşlemi seç ve teste ekle", "", "", "") if state.selected else ("Listeden bir nesne seç", "", "", "")
    return "Senaryoyu kaydet", "footer", "show_recording", ""


def recording_step(state):
    if state.mode == "record":
        return "Senaryoyu bitirince kaydı durdur", "", "", ""
    if state.replaying:
        return "Taslağın bitmesini bekle", "", "", ""
    if state.draft:
        return "Teste aktar", "footer", "transfer", "arrow"
    return "Kaydı başlat", "", "", ""


def tests_step(state):
    if state.running:
        return "Testi durdur", "footer", "stop", "stop"
    if not state.test:
        return "Bir test seç veya oluştur", "", "", ""
    if state.accept:
        return state.accept, "footer", "accept", ""
    if state.broken:
        return f"Kodda {state.broken}. satırı düzelt", "", "", ""
    if not state.runnable:
        return "Pakete test ekle" if state.suite else "İlk adımı ekle", "", "", ""
    subject = "Paketi" if state.suite else "Testi"
    return f"{subject} yeniden çalıştır" if state.finished else f"{subject} çalıştır", "footer", "run", "run"


def guide(state):
    steps = {"objects": objects_step, "recording": recording_step, "tests": tests_step}
    detail = {"objects": state.page_name, "recording": "taslak" if state.draft else "",
              "tests": joined(state.test, "kod" if state.code else "")}
    hint, owner, action, glyph = steps[state.page](state)
    return Guide(joined(PAGE_NAMES[state.page], detail[state.page]), state.selected or "Yok", hint, owner, action, glyph, state.done)
