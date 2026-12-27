import random
import re
import string
from datetime import datetime, timedelta

from app.language import tr
from app.projects.project import ProjectError
from .errors import Mismatch
from .flow import number, tidy

DATES = {"nokta": "%d.%m.%Y", "cizgi": "%Y-%m-%d", "egik": "%d/%m/%Y"}
LONGEST = 200
SEALED = {".xlsx", ".xlsm", ".xls", ".pdf", ".docx"}


def place(text, mark):
    text, mark = str(text), str(mark)
    if not mark:
        raise ProjectError(tr("Aranacak yazı boş."))
    exact = text.find(mark)
    if exact >= 0:
        return exact, exact + len(mark)
    found = re.search(r"\s+".join(map(re.escape, mark.split())), text, re.IGNORECASE)
    if not found:
        raise Mismatch(tr("“{}” okunan yazıda yok. Yazı: “{}”", mark, text[:80]))
    return found.span()


def part(text, how="number", mark="", end="", index=1):
    text = str(text)
    if how == "number":
        try:
            return tidy(number(text))
        except ProjectError:
            raise Mismatch(tr("Okunan yazıda sayı yok. Yazı: “{}”", text[:80])) from None
    if how == "after":
        return text[place(text, mark)[1]:].strip()
    if how == "before":
        return text[:place(text, mark)[0]].strip()
    if how == "between":
        rest = text[place(text, mark)[1]:]
        return rest[:place(rest, end)[0]].strip()
    pieces = text.split() if how == "word" else [line.strip() for line in text.splitlines() if line.strip()]
    index = int(number(index))
    if not 1 <= abs(index) <= len(pieces):
        raise Mismatch(tr("Yazıda {} parça var, {}. parça yok.", len(pieces), index))
    return pieces[index - 1 if index > 0 else index]


def calculate(left, sign, right):
    left, right = number(left), number(right)
    if sign == "divide" and not right:
        raise ProjectError(tr("Sıfıra bölünemez."))
    return tidy({"add": left + right, "subtract": left - right, "multiply": left * right}[sign] if sign != "divide" else left / right)


def make(kind="number", length=6, days=0, form="nokta"):
    now, size = datetime.now(), int(number(length))
    if kind == "date":
        return (now + timedelta(days=int(number(days)))).strftime(DATES.get(form, DATES["nokta"]))
    if kind == "time":
        return now.strftime("%H:%M")
    if not 1 <= size <= LONGEST:
        raise ProjectError(tr("Uzunluk 1 ile {} arasında olmalı.", LONGEST))
    if kind == "number":
        return random.choice("123456789") + "".join(random.choices(string.digits, k=size - 1))
    text = "".join(random.choices(string.ascii_lowercase, k=size))
    return f"deneme.{text}@example.com" if kind == "email" else text


def line(path, text, how="add"):
    path, fresh = path if path.suffix else path.with_suffix(".csv"), how == "new"
    if path.suffix.lower() in SEALED:
        raise ProjectError(tr("{} dosyasına satır eklenemez. Adını .csv ile bitir, o dosya da Excel’de açılır.", path.name))
    path.parent.mkdir(parents=True, exist_ok=True)
    start = fresh or not path.exists() or not path.stat().st_size
    coding, before = ("utf-8", b"\xef\xbb\xbf" if path.suffix.lower() == ".csv" else b"") if start else ending(path)
    with path.open("wb" if start else "ab") as stream:
        stream.write(before + str(text).encode(coding, "replace") + b"\r\n")
    return path.name


def ending(path):
    raw = path.read_bytes()
    try:
        raw.decode("utf-8")
        coding = "utf-8"
    except UnicodeDecodeError:
        coding = "utf-16-le" if raw.startswith(b"\xff\xfe") else "cp1254"
    if coding == "utf-16-le":
        raise ProjectError(tr("{} dosyası UTF-16 ile kaydedilmiş. Dosyayı UTF-8 olarak kaydedip yeniden dene.", path.name))
    return coding, b"" if raw.endswith((b"\n", b"\r")) else b"\r\n"
