import csv
import io
import re

from app.language import tr
from app.projects.project import ProjectError, read_json
from .screen_text import folded
from .steps import LOOPS, loop_name, owners

LIMIT = 10_000
THOUSANDS = re.compile(r"[-+]?\d{1,3}(?:[.,]\d{3})+")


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
        return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=mark))
    if kind == ".txt":
        return read_text(file).splitlines()
    raise ProjectError(tr("Veri dosyası CSV, JSON veya TXT olmalı."))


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
    stored = dict.fromkeys(step["store"] for step in steps[:index] if step.get("store"))
    return result + [(tr("Saklanan: {}", name), f"${{{name}}}") for name in stored]


def value_list(values):
    if isinstance(values, (list, tuple)):
        return list(values)
    text = str(values)
    parts = text.splitlines() if "\n" in text else text.split(";" if ";" in text else ",")
    return [part.strip() for part in parts if part.strip()]


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    found = re.search(r"[-+]?\d[\d.,]*", str(value).replace("\u00a0", "").replace(" ", ""))
    text = found.group().rstrip(".,") if found else ""
    if not text:
        raise ProjectError(tr("“{}” bir sayı değil, büyük veya küçük diye karşılaştırılamaz.", value))
    if "." in text and "," in text:
        text = text.replace("." if text.rfind(",") > text.rfind(".") else ",", "")
    elif THOUSANDS.fullmatch(text):
        text = text.replace(".", "").replace(",", "")
    try:
        return float(text.replace(",", "."))
    except ValueError:
        raise ProjectError(tr("“{}” bir sayı değil, büyük veya küçük diye karşılaştırılamaz.", value)) from None


COMPARISONS = {
    "equal": lambda left, right: folded(left) == folded(right),
    "different": lambda left, right: folded(left) != folded(right),
    "contains": lambda left, right: folded(right) in folded(left),
    "lacks": lambda left, right: folded(right) not in folded(left),
    "greater": lambda left, right: number(left) > number(right),
    "less": lambda left, right: number(left) < number(right),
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
