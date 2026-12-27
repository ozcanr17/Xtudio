import re

from app.language import tr
from app.projects.project import ProjectError
from .errors import AutomationError
from .flow import number

DATE = re.compile(r"(\d{1,2})[./ -](\d{1,2})[./ -](\d{4})")
MONTH = re.compile(r"(\d{1,2})[./ -](\d{4})")
CLOCK = re.compile(r"(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?")
SAMPLES = {"date": "27.12.2026", "time": "14:30", "month": "12.2026", "datetime-local": "27.12.2026 14:30", "week": "2026-W52", "color": "#1A73E8"}
CHECKED = {"range", "color", *SAMPLES}


def clock(text):
    found = CLOCK.fullmatch(text)
    return f"{int(found[1]):02}:{found[2]}" + (f":{found[3]}" if found[3] else "") if found else text


def calendar(text):
    found = DATE.fullmatch(text)
    return f"{found[3]}-{int(found[2]):02}-{int(found[1]):02}" if found else text


def month(text):
    found = MONTH.fullmatch(text)
    return f"{found[2]}-{int(found[1]):02}" if found else text


def moment(text):
    day, _, hour = text.replace("T", " ").partition(" ")
    return f"{calendar(day)}T{clock(hour.strip())}" if hour else text


FORMS = {"date": calendar, "time": clock, "month": month, "datetime-local": moment}


def fitting(kind, value):
    text = "" if value is None else str(value)
    if kind in FORMS:
        return FORMS[kind](text.strip())
    if kind in {"number", "range"} and "," in text:
        try:
            return format(number(text), ".15g")
        except ProjectError:
            return text
    return text


def letters(text):
    return "".join(letter for letter in str(text).casefold() if letter.isalnum())


def same_number(first, second):
    try:
        return float(first) == float(second)
    except (TypeError, ValueError):
        return False


def kept(kind, wanted, actual):
    if wanted == actual or same_number(wanted, actual) and kind in {"number", "range"}:
        return True
    if kind in CHECKED:
        return str(wanted).casefold() == str(actual).casefold() or kind in {"time", "datetime-local"} and str(actual).startswith(str(wanted))
    if not str(wanted).strip():
        return not str(actual).strip()
    core = letters(wanted)
    return core in letters(actual) if core else str(wanted).strip() in str(actual)


def refused(kind, wanted, actual, secret=False):
    if kind in SAMPLES:
        return AutomationError(tr("“{}” bu alana yazılamadı. Örnek: {}", wanted, SAMPLES[kind]))
    if secret:
        return AutomationError(tr("Yazılan değer alanda kalmadı. Alan daha kısa bir değer kabul ediyor veya sayfa değeri siliyor."))
    if not str(actual).strip():
        return AutomationError(tr("“{}” yazıldı ama alan boş kaldı. Sayfa yazılanı siliyor olabilir.", wanted))
    return AutomationError(tr("“{}” yazıldı ama alanda “{}” kaldı.", wanted, actual))
