import re
from difflib import SequenceMatcher

from .inspection import WebInspector
from .screen_text import folded

LIMIT, SHOWN, ENOUGH = 800, 3, .5
SAME = {"a": "link", "input": "textbox", "textarea": "textbox", "select": "combobox", "img": "image"}
DISPOSE = "() => globalThis.__studioInspector?.dispose()"


def words_of(specs):
    texts, roles = [], set()
    for spec in filter(lambda item: isinstance(item, dict), specs):
        kind, value = spec.get("kind"), str(spec.get("value") or "")
        texts += [spec.get("expectedText"), spec.get("expectedName"), spec.get("expectedLabel"), spec.get("name") if kind == "role" else None]
        if kind in {"text", "label", "placeholder", "id", "name", "testid"}:
            texts.append(value)
        elif kind in {"css", "xpath"}:
            texts += re.findall(r"#([\w-]{3,})", value) + re.findall(r"=\s*[\"']([^\"']{3,})[\"']", value)
        roles |= {SAME.get(role, role) for role in (value if kind == "role" else "", spec.get("role") or "", spec.get("expectedTag") or "") if role}
    return list(dict.fromkeys(filter(None, (folded(text) for text in texts if text)))), roles


def traits(entry):
    attributes = entry.get("attributes") or {}
    texts = (entry.get("name"), entry.get("text"), entry.get("label"), *(attributes.get(key) for key in ("id", "name", "aria-label", "placeholder", "title", "data-testid")))
    return {folded(text)[:160] for text in texts if text}


def likeness(wanted, found):
    if not wanted or not found:
        return 0
    if wanted == found:
        return 1
    left, right = set(re.findall(r"\w+", wanted)), set(re.findall(r"\w+", found))
    shared = 2 * len(left & right) / (len(left) + len(right)) if left and right else 0
    return max(SequenceMatcher(None, wanted, found).ratio(), shared)


def score(entry, texts, roles):
    alike = max((likeness(wanted, found) for wanted in texts for found in traits(entry)), default=0)
    same = not roles or bool({entry.get("role"), SAME.get(entry.get("tag"), entry.get("tag"))} & roles)
    return alike * (1 if same else .75)


def similar(web, specs):
    texts, roles = words_of(specs)
    if not texts:
        return []
    inspector = WebInspector(web)
    try:
        entries = inspector.scan(LIMIT, include_hidden=False, details=True)
    finally:
        for frame in web.active().frames:
            try:
                frame.evaluate(DISPOSE)
            except Exception:
                continue
    ranked = sorted(((score(entry, texts, roles), entry) for entry in entries if entry.get("visible") and entry.get("locators")), key=lambda item: -item[0])
    found = []
    for value, entry in ranked:
        name = " ".join(str(entry.get("name") or entry.get("text") or "").split())[:80]
        if value < ENOUGH or len(found) == SHOWN:
            break
        if name and all(name != item["name"] for item in found):
            found.append({"name": name, "role": entry.get("role") or entry.get("tag"), "locators": entry["locators"][:4], "score": round(value * 100)})
    return found
