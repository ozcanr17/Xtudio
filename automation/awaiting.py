from app.language import tr

WAITS = (
    (("web.open", "windows.launch"), tr("Açılması bekleniyor")),
    (("web.navigate", "web.recorded_page", "web.wait_load", "web.history", "assert.url", "assert.title"), tr("Sayfanın açılması bekleniyor")),
    (("data.request", "assert.request", "assert.response"), tr("Sunucunun yanıtı bekleniyor")),
    (("audio.", "assert.audio", "assert.web_audio", "object.media_signal"), tr("Ses dinleniyor")),
    (("object.wait_hidden", "object.wait_detached", "assert.hidden", "assert.not_exists"), tr("Nesnenin kaybolması bekleniyor")),
    (("assert.page_text_absent",), tr("Yazının kaybolması bekleniyor")),
    (("web.wait_text", "assert.page_text", "flow.if_text", "vision.find_text", "vision.click_text", "vision.wait_text", "assert.ocr"), tr("Yazının görünmesi bekleniyor")),
    (("assert.window_exists", "windows.window"), tr("Pencerenin açılması bekleniyor")),
    (("vision.find", "assert.image", "assert.similarity"), tr("Görselin görünmesi bekleniyor")),
)
IMAGE, OBJECT = tr("Görselin görünmesi bekleniyor"), tr("Nesnenin görünmesi bekleniyor")
TIME, GONE, STATE = tr("Sürenin dolması bekleniyor"), tr("Yazının kaybolması bekleniyor"), tr("Koşulun sağlanması bekleniyor")
READY, CHANGE, FILE = tr("Nesnenin etkinleşmesi bekleniyor"), tr("Sayfanın değişmesi bekleniyor"), tr("Dosyanın inmesi bekleniyor")
HOLDS = {"object.hold", "object.media_seek"}


def awaited(step, image=False):
    action, target, params = str(step.get("action") or ""), step.get("target"), step.get("params") or {}
    if action == "runtime.wait":
        return OBJECT if params.get("until") else TIME
    if action in {"web.wait_text", "flow.if_text"} and params.get("present") is False:
        return GONE
    found = next((text for names, text in WAITS if action.startswith(names)), "")
    if found:
        return found
    if target:
        return IMAGE if image else OBJECT
    return STATE if action.startswith(("assert.", "flow.if_", "flow.first")) else ""


def patience(step, usual):
    params, action = step.get("params") or {}, str(step.get("action") or "")
    own = params.get("seconds") if action not in HOLDS else None
    try:
        return max(0, float(own if own not in (None, "") else usual))
    except (TypeError, ValueError):
        return 0
