import re
import time
from pathlib import Path

from .colors import COLOR_NAMES, chromatic, color_key, color_name, hue_gap, spoken_color
from .errors import MissingTarget, StepError, TargetError
from .screen_text import folded
from .shapes import same_shape
from app.language import tr

READ = Path(__file__).with_name("listing.js").read_text(encoding="utf-8").strip()
SHOWN, NEARBY, REST = 4, 12, .15
NUMBERS = re.compile(r"[#%№]?\s*\d+(?:[.,:]\d+)*\s*%?")
FIND_PART = """(el, [controls, part]) => {
    const plain = text => String(text || '').trim().replace(/\\s+/g, ' ').toLocaleLowerCase('tr'), wanted = plain(part);
    const said = node => [node.innerText || node.textContent, ...['aria-label', 'title', 'value', 'alt'].map(key => node.getAttribute(key))].map(plain).filter(Boolean);
    const all = Array.from(el.querySelectorAll(controls));
    const found = all.find(node => said(node).includes(wanted)) || all.find(node => said(node).some(text => text.includes(wanted)));
    return found ? all.indexOf(found) : null;
}"""
COMPARED = {"some": lambda total, wanted: total > 0, "none": lambda total, wanted: total == 0, "exact": lambda total, wanted: total == wanted,
            "least": lambda total, wanted: total >= wanted, "most": lambda total, wanted: total <= wanted}
FREE_SPOT = """(el, controls) => {
    el.scrollIntoViewIfNeeded?.();
    const box = el.getBoundingClientRect(), root = el.getRootNode();
    const free = (x, y) => {
        const hit = root.elementFromPoint(box.left + x, box.top + y), control = hit && hit.closest(controls);
        return hit && (hit === el || el.contains(hit)) && !(control && control !== el && el.contains(control));
    };
    const spots = [];
    for (let row = 1; row < 8; row++) for (let column = 1; column < 24; column++) spots.push([box.width * column / 24, box.height * row / 8]);
    const away = ([x, y]) => Math.hypot(x - box.width / 2, y - box.height / 2);
    const found = [[box.width / 2, box.height / 2], ...spots.sort((one, two) => away(one) - away(two))].find(([x, y]) => free(x, y));
    return found ? {x:found[0], y:found[1]} : null;
}"""
WAYS = ("first", "last", "newest", "all")


def is_list(spec):
    return isinstance(spec, dict) and bool(spec.get("many"))


def words(text):
    return re.findall(r"\w+", folded(text))


def bare(text):
    return " ".join(NUMBERS.sub(" ", text).split()).strip(" ·-–:,") or text


def slot_of(items, known=None):
    found = {}
    for item in items:
        for key, value, rank in item["slots"]:
            if chromatic(value):
                kept = found.setdefault(key, {"names": [], "rank": rank, "turn": len(found)})
                kept["names"].append(color_name(value))
    enough = [key for key, kept in found.items() if len(kept["names"]) * 2 >= len(items)]
    best = lambda keys: min(keys, key=lambda key: (-len(found[key]["names"]), found[key]["rank"], found[key]["turn"]))
    if varied := [key for key in enough if len(set(found[key]["names"])) > 1]:
        return best(varied), True
    return (known if known in found else best(found) if found else None), False


def painted(items, known=None):
    slot, sure = slot_of(items, known)
    for item in items:
        slots = {key: value for key, value, _ in item["slots"]}
        own = min((entry for entry in item["slots"] if chromatic(entry[1])), key=lambda entry: entry[2], default=None)
        value = slots.get(slot) or own and own[1] or next(iter(slots.values()), None)
        item.update(rgb=value, color=color_name(value) if value else "")
        item.pop("slots")
    return items, slot if sure else known


def told(item):
    return " ".join(filter(None, (spoken_color(item["color"]), bare(item["name"])))) or tr("yazısız")


def fits(item, text="", color=""):
    said = set(words(item["text"]) + words(item["name"]))
    return all(word in said for word in words(text)) and (not color or same_color(item, color))


def same_color(item, color):
    key = color_key(color)
    if key.startswith("#"):
        value = [int(key[index:index + 2], 16) for index in (1, 3, 5)]
        return bool(item["rgb"]) and max(abs(one - two) for one, two in zip(item["rgb"], value)) <= 26
    return item["color"] == key


def wanted_name(text="", color=""):
    return " ".join(filter(None, (spoken_color(color_key(color)) if color else "", str(text).strip()))) or tr("nesne")


def listed(names):
    unique = list(dict.fromkeys(names))
    return ", ".join(unique[:SHOWN]) + (tr(" ve {} tane daha", len(unique) - SHOWN) if len(unique) > SHOWN else "")


def missing_note(items, text="", color=""):
    said = tr("“{}” yok.", wanted_name(text, color))
    if not items:
        return f'{said} {tr("Listede hiçbir şey yok.")}'
    near = [item for item in items if text and (fits(item, text) or any(word[:4] == other[:4] for word in words(text) for other in words(item["name"]) if len(word) > 3)) or color and fits(item, "", color)]
    return f'{said} {tr("Benzerleri: {}.", listed(map(told, near)))}' if near else f'{said} {tr("Listede şunlar var: {}.", listed(map(told, items)))}'


def counts(items):
    found = {}
    for item in items:
        found[item["color"]] = found.get(item["color"], 0) + 1
    return {key: found[key] for key in (*COLOR_NAMES, "") if key in found}


def counted_text(found):
    return ", ".join(f'{total} {spoken_color(key) or tr("renksiz")}' for key, total in found.items() if total) or "0"


def tallied(items, wanted):
    found = counts(items)
    for key in filter(lambda key: key.startswith("#"), wanted):
        found[key] = sum(same_color(item, key) for item in items)
        for item in filter(lambda item: same_color(item, key), items):
            found[item["color"]] = max(0, found.get(item["color"], 0) - 1)
    return {key: found[key] for key in (*wanted, *(key for key in found if key not in wanted)) if found.get(key)}


def differing(wanted, found):
    return ", ".join(tr("{} {} olmalıydı, {} var", spoken_color(key) or tr("renksiz"), wanted.get(key, 0), found.get(key, 0)) for key in dict.fromkeys((*wanted, *found)) if wanted.get(key, 0) != found.get(key, 0))


def parsed_counts(text):
    found = {}
    for part in filter(None, (piece.strip() for piece in re.split(r"[,;\n]|\s+(?:ve|and)\s+", str(text)))):
        match = re.fullmatch(r"(\d+)\s*(?:x|tane|adet)?\s*(.+)", part) or re.fullmatch(r"(.+?)\s*[:=]?\s*(\d+)", part)
        if not match:
            raise ValueError(tr("Sayıları şöyle yaz: 2 kırmızı, 1 yeşil, 4 mavi"))
        number, name = match.groups() if match[1].isdigit() else match.groups()[::-1]
        key = color_key(name)
        found[key] = found.get(key, 0) + int(number)
    if not found:
        raise ValueError(tr("Sayıları şöyle yaz: 2 kırmızı, 1 yeşil, 4 mavi"))
    return {key: found[key] for key in sorted(found, key=lambda key: [*COLOR_NAMES].index(key) if key in COLOR_NAMES else 99) if found[key]}


def alike(one, two, how):
    if how == "count":
        return True
    close = one["color"] == two["color"] or bool(one["rgb"] and two["rgb"]) and chromatic(one["rgb"]) and chromatic(two["rgb"]) and hue_gap(one["rgb"], two["rgb"]) <= NEARBY
    if how == "color" or not close:
        return close
    if how == "shape":
        return same_shape(one, two)
    first, second = set(words(bare(one["name"]))), set(words(bare(two["name"])))
    return first == second or bool(first and second) and (first <= second or second <= first)


def unmatched(left, right, how):
    keen = lambda one, two: (one["color"] != two["color"], set(words(bare(one["name"]))) != set(words(bare(two["name"]))))
    links = {index: sorted((place for place, other in enumerate(right) if alike(item, other, how)), key=lambda place: keen(item, right[place])) for index, item in enumerate(left)}
    taken = {}

    def settle(index, seen):
        for place in links[index]:
            if place not in seen:
                seen.add(place)
                if place not in taken or settle(taken[place], seen):
                    taken[place] = index
                    return True
        return False
    for index in links:
        settle(index, set())
    used = set(taken.values())
    return [item for index, item in enumerate(left) if index not in used], [item for place, item in enumerate(right) if place not in taken]


def read_list(web, specs, controls):
    spec = next((item for item in specs if is_list(item)), None)
    if spec is None:
        raise StepError(tr("Bu işlem bir benzerler grubu ister. Nesneler ekranında bir nesneyi seçip “Benzerleriyle grupla”ya bas."))
    items, slot = painted(web.locator(spec).evaluate_all(READ, controls), web.paints.get(spec["value"]))
    if slot:
        web.paints[spec["value"]] = slot
    return items, web.locator(spec)


def painted_box(web, spec, controls, outline):
    items, locator = read_list(web, [spec], controls)
    if not items:
        raise MissingTarget(tr("Bu gruptan sayfada şu anda hiçbir şey yok."))
    web.active().bring_to_front()
    locator.nth(items[0]["index"]).scroll_into_view_if_needed(timeout=1500)
    for item in items:
        outline(locator.nth(item["index"]))
    return locator.nth(items[0]["index"]).bounding_box(timeout=1500)


def pick(items, which):
    if which == "newest":
        if any(item["serial"] is None for item in items):
            raise StepError(tr("En yenisi anlaşılamadı, çünkü öğelerin numarası yok. “İlk sıradaki” veya “Son sıradaki”ni seç."))
        return [max(items, key=lambda item: item["serial"])]
    return {"first": items[:1], "last": items[-1:], "all": items}[which]


def click_list(web, specs, controls, deadline, *, text="", color="", which="first", absent="fail", part="", seconds=60):
    if which not in WAYS:
        raise StepError(tr("Şunlardan birini kullan: {}", ", ".join(WAYS)))
    if absent == "wait":
        deadline = time.monotonic() + float(seconds)
    while True:
        web.checkpoint()
        items, locator = read_list(web, specs, controls)
        if found := [item for item in items if fits(item, text, color)]:
            break
        if absent == "skip" or time.monotonic() >= deadline:
            if absent == "skip":
                web.tell(missing_note(items, text, color))
                return 0
            raise MissingTarget(missing_note(items, text, color))
        web.pulse(REST)
    handles = [(item, locator.nth(item["index"]).element_handle(timeout=1000)) for item in pick(found, which)]
    done = 0
    for item, handle in handles:
        if not handle.evaluate("el => el.isConnected"):
            continue
        aim = handle
        if part:
            index = handle.evaluate(FIND_PART, [controls, part])
            if index is None:
                raise MissingTarget(tr("“{}” içinde “{}” yok.", told(item), part))
            aim = handle.query_selector_all(controls)[index]
        web._outline(locator.nth(item["index"]), 400) if web.config.get("highlight") else None
        spot = None if part else handle.evaluate(FREE_SPOT, controls)
        aim.click(**({"position": spot} if spot else {}), timeout=max(300, (deadline - time.monotonic()) * 1000) if which != "all" else 3000)
        done += 1
    if not done:
        raise TargetError(tr("“{}” tıklanmadan önce listeden çıktı.", wanted_name(text, color)))
    return done
