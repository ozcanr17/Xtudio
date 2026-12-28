import re
from difflib import SequenceMatcher

from .inspection import WebInspector
from .kin import marks_of
from .screen_text import folded
from .wording import shared, worded

LIMIT, TRIED, SHOWN, ENOUGH, BESIDE = 4000, 12, 3, .6, .15
PRESSED = {"button", "tab", "menuitem", "switch"}
SCAN = "args => globalThis.__studioInspector.scan(...args)"
SAME = {"a": "link", "input": "textbox", "textarea": "textbox", "select": "combobox", "img": "image"}
NAMED = re.compile(r"(?:id|name|placeholder|title|alt|aria-label|data-testid)\s*=\s*[\"']([^\"']{3,})[\"']")
DISPOSE = "() => globalThis.__studioInspector?.dispose()"


def words_of(specs):
    texts, roles = [], set()
    for spec in filter(lambda item: isinstance(item, dict), specs):
        kind, value = spec.get("kind"), str(spec.get("value") or "")
        texts += [spec.get("expectedText"), spec.get("expectedName"), spec.get("expectedLabel"), spec.get("name") if kind == "role" else None]
        if kind in {"text", "label", "placeholder", "id", "name", "testid"}:
            texts.append(value)
        elif kind in {"css", "xpath"}:
            last = (re.split(r"/(?![^\[]*\])" if kind == "xpath" else r"[\s>]+(?![^\[]*\])", value.strip()) or [""])[-1]
            texts += re.findall(r"^[\w-]*#([\w-]{3,})", last) + NAMED.findall(last)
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


def places(web, specs):
    found, marks = set(), marks_of(specs)
    for spec in filter(lambda item: isinstance(item, dict) and item.get("fragile"), specs):
        try:
            locator = web.locator(spec)
            if locator.count() == 1 and not web._stray(marks, spec, locator):
                found.add(locator.evaluate("el => globalThis.__studioInspector?.objectId(el)", timeout=750))
        except Exception:
            continue
    return found - {None}


def lasting(web, specs, entry, name):
    former = next((spec["name"] for spec in specs if isinstance(spec, dict) and spec.get("kind") == "role" and spec.get("name")), None)
    base = next((spec for spec in entry["locators"] if spec.get("kind") == "role" and spec.get("name") == name), None)
    if not (base and (parts := shared(former, name)) and worded(parts).match(former)):
        return []
    spec = {**{key: value for key, value in base.items() if key != "name"}, "parts": parts}
    try:
        return [spec] if web.locator(spec).filter(visible=True).count() == 1 else []
    except Exception:
        return []


def similar(web, specs):
    texts, roles = words_of(specs)
    if not texts:
        return []
    inspector, ranked, found = WebInspector(web), [], []
    try:
        for frame, scope in inspector._frames(web.active()):
            try:
                inspector._prepare(frame)
                entries = frame.evaluate(SCAN, [LIMIT, None, False, True, False, False])["entries"]
            except Exception:
                continue
            here = places(web, specs)
            for entry in filter(lambda item: item.get("visible"), entries):
                value, still = score(entry, texts, roles), entry.get("token") in here
                if value >= ENOUGH or still and entry.get("role") in PRESSED & roles:
                    ranked.append((min(1, max(value, ENOUGH) + BESIDE * still), entry, scope, still and value < ENOUGH))
        for value, entry, scope, still in sorted(ranked, key=lambda item: -item[0])[:TRIED]:
            name = " ".join(str(entry.get("name") or entry.get("text") or "").split())[:80]
            if not name or any(name == item["name"] for item in found) or not inspector._resolve(entry, scope)["locators"]:
                continue
            found.append({"name": name, "role": entry.get("role") or entry.get("tag"), "locators": [*entry["locators"][:3], *lasting(web, specs, entry, name)], "score": round(value * 100), **({"place": True} if still else {})})
            if len(found) == SHOWN:
                break
    finally:
        for frame in web.active().frames:
            try:
                frame.evaluate(DISPOSE)
            except Exception:
                continue
    return found
