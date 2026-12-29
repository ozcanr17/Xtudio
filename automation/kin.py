import re
from pathlib import Path

LOOK = Path(__file__).with_name("page_look.js").read_text(encoding="utf-8").strip()
MARK = re.compile(r"""\[@?([\w-]+)=(?:"((?:[^"\\]|\\.)*)"|'([^']*)')\]""")
NAMING = re.compile(r"id|data-(?:[\w-]*-)?(?:id|testid|key|sku|asin|code)")
KINDS = {"id": "id", "testid": "data-testid"}
OTHER = r"""(el, [marks, sure]) => {
    const stem = value => value.replace(/\d+/g, '#');
    const wanted = new Map();
    for (const [name, value] of marks) {
        const key = name + ' ' + stem(value);
        wanted.set(key, [...(wanted.get(key) || []), value]);
    }
    for (const [key, values] of wanted) {
        const name = key.split(' ')[0], shape = key.slice(name.length + 1);
        const fits = node => stem(node.getAttribute(name) || '') === shape;
        let node = el;
        while (node && !(node.getAttribute(name) && fits(node))) node = node.parentElement || node.getRootNode().host;
        if (!node || values.includes(node.getAttribute(name))) continue;
        if (sure || Array.from(node.parentElement?.children || []).some(item => item !== node && item.localName === node.localName && fits(item))) return true;
    }
    return false;
}"""


def marks_of(specs):
    found = []
    for spec in filter(lambda item: isinstance(item, dict), specs):
        kind, value = spec.get("kind"), str(spec.get("value") or "")
        pairs = [(KINDS[kind], value)] if kind in KINDS else [(name, one or two) for name, one, two in MARK.findall(value)] if kind in {"css", "xpath"} else []
        found += [[name, value] for name, value in pairs if NAMING.fullmatch(name) and re.search(r"\d", value)]
    return [mark for index, mark in enumerate(found) if mark not in found[:index]]


def names_of(specs):
    found = []
    for spec in filter(lambda item: isinstance(item, dict), specs):
        found += [spec.get("name") if spec.get("kind") == "role" else None, spec.get("expectedText"), spec.get("expectedName")]
    return list(dict.fromkeys(filter(None, found)))


def named(spec):
    kind = spec.get("kind")
    return not spec.get("parts") and bool(spec.get("name") if kind == "role" else spec.get("value") if kind in {"label", "name", "placeholder", "text"} else "")


def strayed(marks, spec):
    return marks and not (spec.get("fragile") and len(spec.get("expectedPath") or "") > 1)


def other_language(before, now):
    lang, speech = ((before.get(key), now.get(key)) for key in ("lang", "speech"))
    return all(lang) and lang[0] != lang[1] or all(speech) and speech[0] != speech[1]


def same_place(before, now):
    return all(before.get(key) == now.get(key) for key in ("tag", "role", "classes", "turn", "total"))
