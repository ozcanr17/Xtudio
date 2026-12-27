import csv
import io
import math
import operator
import re

from app.language import tr
from app.projects.project import ProjectError, read_json
from .screen_text import folded
from .steps import LOOPS, SHARED, ensured, loop_name, owners

LIMIT = 10_000
REFERENCE = re.compile(r"\$\{\s*(\w[^{}$\n]*?)\s*}")
THOUSANDS = re.compile(r"[-+]?[1-9]\d{0,2}(?:([.,])\d{3})(?:\1\d{3})*")
GROUPS = re.compile(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))")


def read_text(file):
    raw = file.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1254", errors="replace")


def load_rows(project, path):
    file = project.path(path)
    if not file.is_file():
        raise ProjectError(tr("Veri dosyası bulunamadı: {}", path))
    kind = file.suffix.lower()
    if kind == ".json":
        source = read_json(file)
        return source if isinstance(source, list) else [source]
    if kind == ".csv":
        text = read_text(file)
        first = text.partition("\n")[0]
        mark = max((",", ";", "\t"), key=first.count)
        return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=mark, restval=""))
    if kind == ".txt":
        return read_text(file).splitlines()
    if kind in {".xlsx", ".xlsm"}:
        from .documents import sheet_rows
        return sheet_rows(file)
    if kind in {".xls", ".xlsb"}:
        raise ProjectError(tr("{} eski bir Excel biçiminde. Excel’de açıp .xlsx olarak kaydet.", file.name))
    raise ProjectError(tr("Veri dosyası Excel, CSV, JSON veya TXT olmalı."))


def column_key(name):
    return re.sub(r"[^\w-]+", "_", str(name).strip()).strip("_")


def reachable(row):
    return {**{column_key(key): value for key, value in row.items() if key}, **row} if isinstance(row, dict) else row


def columns(project, path):
    try:
        rows = load_rows(project, path)
    except (OSError, ValueError, AttributeError):
        return []
    return [column_key(key) for key in rows[0] if key] if rows and isinstance(rows[0], dict) else []


def offered(project, steps, index):
    result = []
    for row in reversed(owners(steps, index)):
        step, params = steps[row], steps[row].get("params") or {}
        if step.get("action") not in LOOPS:
            continue
        name = loop_name(step["action"], params)
        found = columns(project, params.get("file")) if project and step["action"] == "flow.each_row" else []
        if found:
            result += [(tr("Satırdan: {}", key), f"${{{name}.{key}}}") for key in found]
        else:
            result.append(({"flow.each_row": tr("Sıradaki satır"), "flow.each_value": tr("Sıradaki değer")}.get(step["action"]) or tr("Kaçıncı tur"), f"${{{name}}}"))
    stored = dict.fromkeys(name for step in steps[:index] for name in assigned(project, step))
    return result + [(name, f"${{{name}}}") for name in [*reversed(stored), *(name for name in project_names(project) if name not in stored)]]


def assigned(project, step, seen=()):
    params = step.get("params") or {}
    if step.get("store"):
        yield step["store"]
    if step.get("action") == "runtime.set" and params.get("name"):
        yield str(params["name"])
    key = params.get("shared")
    if project and step.get("action") == SHARED and key not in seen:
        for _, data in project.catalog("shared_steps"):
            if data.get("case_id") == key:
                for inner in data.get("steps", []):
                    yield from assigned(project, inner, (*seen, key))


def project_names(project):
    if project is None:
        return []
    names = dict.fromkeys(project.metadata.get("variables") or {})
    for _, suite in project.catalog("test_suites"):
        names.update(dict.fromkeys(suite.get("variables") or {}))
    for file in (project.path("variables/global.json"), *sorted(project.path("variables/environments").glob("*.json"))):
        try:
            names.update(dict.fromkeys(read_json(file)))
        except (OSError, ValueError, TypeError):
            continue
    return list(names)


def references(value):
    if isinstance(value, str):
        yield from REFERENCE.findall(value)
    elif isinstance(value, dict):
        for item in value.values():
            yield from references(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from references(item)


def strangers(project, steps, known=()):
    result, names = {}, None
    for index, step in enumerate(steps):
        if not step.get("enabled", True):
            continue
        for name in references(step.get("params")):
            root = name.partition(".")[0]
            if name.startswith(("env:", "parola:")) or root in {"data", "data_index"}:
                continue
            if names is None:
                names = {*project_names(project), *known}
            inside = {loop_name(steps[row]["action"], steps[row].get("params")) for row in owners(steps, index) if steps[row].get("action") in LOOPS}
            before = {given for former in steps[:index] for given in (*assigned(project, former), *(former.get("variables") or {}))}
            if not {name, root} & (names | inside | before | set(step.get("variables") or {}) | set(ensured(steps, index))):
                result.setdefault(index, name)
    return result


def value_list(values):
    if isinstance(values, (list, tuple)):
        return list(values)
    text = str(values)
    parts = text.splitlines() if "\n" in text else text.split(";" if ";" in text else ",")
    return [part.strip() for part in parts if part.strip()]


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    found = re.search(r"[-+]?\d[\d.,]*", GROUPS.sub("", str(value)))
    text = found.group().rstrip(".,") if found else ""
    if not text:
        raise ProjectError(tr("“{}” bir sayı değil.", value))
    if "." in text and "," in text:
        text = text.replace("." if text.rfind(",") > text.rfind(".") else ",", "")
    elif THOUSANDS.fullmatch(text):
        text = text.replace(".", "").replace(",", "")
    try:
        return float(text.replace(",", "."))
    except ValueError:
        raise ProjectError(tr("“{}” bir sayı değil.", value)) from None


def tidy(value):
    value = round(value, 10)
    return int(value) if math.isfinite(value) and float(value).is_integer() else value


def measured(value):
    if isinstance(value, bool):
        raise ProjectError(tr("“{}” bir sayı değil.", value))
    return value if isinstance(value, (int, float)) else tidy(number(value))


def ordered(left, right):
    try:
        return number(left), number(right)
    except ProjectError as exc:
        raise ProjectError(tr("{} Büyük veya küçük diye yalnız sayılar karşılaştırılabilir.", exc)) from None


COMPARISONS = {
    "equal": lambda left, right: folded(left) == folded(right),
    "different": lambda left, right: folded(left) != folded(right),
    "contains": lambda left, right: folded(right) in folded(left),
    "lacks": lambda left, right: folded(right) not in folded(left),
    "greater": lambda left, right: operator.gt(*ordered(left, right)),
    "less": lambda left, right: operator.lt(*ordered(left, right)),
    "empty": lambda left, right: not folded(left),
    "filled": lambda left, right: bool(folded(left)),
}


def compared(left, compare, right=""):
    if compare not in COMPARISONS:
        raise ProjectError(tr("Bilinmeyen karşılaştırma: {}", compare))
    return COMPARISONS[compare]("" if left is None else left, "" if right is None else right)


def rounds(project, name, params):
    if name == "each_row":
        items = [reachable(row) for row in load_rows(project, params["file"])]
    elif name == "each_value":
        items = value_list(params["values"])
    else:
        try:
            count = int(number(params["count"]))
        except (OverflowError, ValueError) as exc:
            raise ProjectError(str(exc)) from exc
        if count < 0:
            raise ProjectError(tr("Tekrar sayısı sıfırdan küçük olamaz."))
        items = range(1, min(count, LIMIT + 1) + 1)
    if len(items) > LIMIT:
        raise ProjectError(tr("Bir tekrar en çok {} kez çalışabilir.", LIMIT))
    return list(items)
