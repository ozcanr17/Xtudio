import ctypes
import re
import xml.etree.ElementTree as ET
import zipfile
from ctypes import wintypes
from datetime import datetime, timedelta
from posixpath import join, normpath

from app.language import tr
from app.projects.project import ProjectError
from .errors import ComputerError, StepError

READER, FILTER, STREAMED = "6c337b26-3e38-4f98-813b-fba18bab64f5", "89bcb740-6119-101a-bcb7-00dd010655af", "b824b49d-22ac-4161-ac8a-9916e8fa3f7f"
ABSENT, TEXT, ROOM = 0x80040154, 1, 4096
DATES, QUIET = {*range(14, 23), *range(45, 48)}, re.compile(r'"[^"]*"|\\.|\[[^\]]*\]|_.')
PLACE = re.compile(r"[A-Z]+")


class Chunk(ctypes.Structure):
    _fields_ = [("number", wintypes.ULONG), ("gap", ctypes.c_int), ("kind", ctypes.c_int), ("locale", wintypes.ULONG), ("owner", ctypes.c_ubyte * 16),
                ("spec", wintypes.ULONG), ("name", ctypes.c_void_p), ("source", wintypes.ULONG), ("start", wintypes.ULONG), ("length", wintypes.ULONG)]


def opened(path):
    from .video_writer import Unknown, guid, made
    door, stream, reader = None, None, Unknown()
    try:
        door = made(ctypes.WinDLL("ole32").CoCreateInstance, ctypes.byref(guid(READER)), None, wintypes.DWORD(1), ctypes.byref(guid(STREAMED)))
        stream = made(ctypes.WinDLL("shlwapi").SHCreateStreamOnFileEx, ctypes.c_wchar_p(str(path)), wintypes.DWORD(0x20), wintypes.DWORD(0), wintypes.BOOL(False), None)
        door.call(3, stream.pointer, wintypes.DWORD(0))
        door.call(0, ctypes.byref(guid(FILTER)), ctypes.byref(reader.pointer))
        reader.call(3, wintypes.ULONG(49), wintypes.ULONG(0), None, ctypes.byref(wintypes.ULONG()))
        return reader
    except OSError as exc:
        reader.release()
        if (exc.winerror or 0) & 0xFFFFFFFF == ABSENT:
            raise ComputerError(tr("Bu Windows\u2019ta PDF okuyucu bileşeni yok. Bu adımı başka bir bilgisayarda çalıştır veya PDF\u2019i ekranda açıp yazıyı görüntüden oku.")) from exc
        raise StepError(tr("{} okunamadı. Dosya bozuk veya parolalı olabilir. PDF\u2019i açıp kontrol et.", path.name)) from exc
    finally:
        for item in (stream, door):
            if item:
                item.release()


def pdf_text(path):
    ctypes.windll.ole32.CoInitializeEx(None, 0)
    reader, parts = opened(path), []
    try:
        while True:
            chunk = Chunk()
            try:
                reader.call(4, ctypes.byref(chunk))
            except OSError:
                break
            piece = ""
            while chunk.kind & TEXT:
                size, room = wintypes.ULONG(ROOM), ctypes.create_unicode_buffer(ROOM + 1)
                try:
                    reader.call(5, ctypes.byref(size), room)
                except OSError:
                    break
                piece += room[:size.value]
            parts.append(piece.strip())
    finally:
        reader.release()
    text = "\n".join(filter(None, parts))
    if not text:
        raise StepError(tr("{} içinde okunabilir yazı yok. Sayfalar taranmış resim olabilir. PDF\u2019i ekranda açıp yazıyı görüntüden oku.", path.name))
    return text


def column_of(place):
    number = 0
    for letter in PLACE.match(place).group():
        number = number * 26 + ord(letter) - 64
    return number - 1


def dated(form):
    return bool(re.search(r"[dmyhs]", QUIET.sub("", form).lower()))


def moment(serial, start):
    found = start + timedelta(days=float(serial))
    found = (found + timedelta(microseconds=500000)).replace(microsecond=0)
    if float(serial) < 1:
        return found.strftime("%H:%M")
    return found.strftime("%d.%m.%Y") + (found.strftime(" %H:%M") if found.hour or found.minute else "")


class Workbook:
    def __init__(self, book):
        self.book, self.names = book, set(book.namelist())
        root = self.read("xl/workbook.xml")
        self.start = datetime(1904, 1, 1) if (root.find("{*}workbookPr") is not None and root.find("{*}workbookPr").get("date1904") in {"1", "true"}) else datetime(1899, 12, 30)
        sheets = root.findall("{*}sheets/{*}sheet")
        chosen = next((sheet for sheet in sheets if sheet.get("state", "visible") == "visible"), sheets[0])
        link = next(value for key, value in chosen.attrib.items() if key.endswith("}id"))
        target = next(item.get("Target") for item in self.read("xl/_rels/workbook.xml.rels") if item.get("Id") == link)
        self.sheet = target.lstrip("/") if target.startswith("/") else normpath(join("xl", target))
        self.shared = [self.words(item) for item in self.read("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in self.names else []
        self.dates = self.dated_styles() if "xl/styles.xml" in self.names else set()

    def read(self, name):
        return ET.fromstring(self.book.read(name))

    @staticmethod
    def words(item):
        return "".join(part.text or "" for part in (*item.findall("{*}t"), *item.findall("{*}r/{*}t")))

    def dated_styles(self):
        root = self.read("xl/styles.xml")
        own = {int(item.get("numFmtId")) for item in root.findall("{*}numFmts/{*}numFmt") if dated(item.get("formatCode") or "")}
        return {str(index) for index, item in enumerate(root.findall("{*}cellXfs/{*}xf")) if int(item.get("numFmtId") or 0) in DATES | own}

    def value(self, cell):
        kind, text = cell.get("t", "n"), cell.findtext("{*}v")
        if kind == "inlineStr":
            return self.words(cell.find("{*}is"))
        if text is None:
            return ""
        if kind == "s":
            return self.shared[int(text)]
        if kind == "b":
            return text == "1"
        if kind != "n":
            return text
        return moment(text, self.start) if cell.get("s") in self.dates else format(float(text), ".15g")

    def lines(self):
        for row in self.read(self.sheet).findall("{*}sheetData/{*}row"):
            line = {}
            for place, cell in enumerate(row.findall("{*}c")):
                line[column_of(cell.get("r")) if cell.get("r") else place] = self.value(cell)
            if any(value != "" for value in line.values()):
                yield line


def sheet_rows(path):
    try:
        with zipfile.ZipFile(path) as book:
            lines = list(Workbook(book).lines())
    except PermissionError as exc:
        raise ProjectError(tr("{} okunamadı. Dosya Excel\u2019de açıksa kapatıp yeniden dene.", path.name)) from exc
    except (zipfile.BadZipFile, KeyError, IndexError, StopIteration, ValueError, AttributeError, OverflowError, ET.ParseError) as exc:
        raise ProjectError(tr("{} açılamadı. Dosya bozuk veya parolalı olabilir. Excel\u2019de açıp yeniden .xlsx olarak kaydet.", path.name)) from exc
    if not lines:
        return []
    heads = {place: str(name).strip() for place, name in lines[0].items() if str(name).strip()}
    return [{name: line.get(place, "") for place, name in heads.items()} for line in lines[1:]]
