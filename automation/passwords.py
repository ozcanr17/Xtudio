import base64
import ctypes
import hashlib
import os
import re
import tempfile
import time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

from app.language import tr
from app.projects.project import ProjectError, read_json, set_aside, write_json
from .errors import AutomationError
from .privacy import HIDDEN, string_values

MARK, FOLDER, PLAIN_PORTS = "parola:", "RPA_STUDIO_PASSWORDS", {"http": 80, "https": 443}
ALONE = re.compile(r"\$\{\s*parola:\s*([^{}$\n]+?)\s*}")
UNSET = "${env:RPA_TEST_PASSWORD}"
ONLY = tr("Kayıtlı parola yalnız bir parola alanına, tek başına yazılabilir.")


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


class Sealed:
    __slots__ = ("name", "told")

    def __init__(self, name, told):
        self.name, self.told = name, told

    def __repr__(self):
        return HIDDEN

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError(HIDDEN)

    def open(self, address):
        password = reveal(self.name, address)
        self.told(password)
        return password


def crypt(work, data, binding):
    if not hasattr(ctypes, "windll"):
        raise OSError("DPAPI")
    given, bound, answer = (Blob(len(item), ctypes.cast(ctypes.create_string_buffer(item, len(item)), ctypes.POINTER(ctypes.c_char))) for item in (data, binding, b"\0"))
    if not getattr(ctypes.windll.crypt32, work)(ctypes.byref(given), None, ctypes.byref(bound), None, None, 1, ctypes.byref(answer)):
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(answer.data, answer.size)
    finally:
        ctypes.memset(answer.data, 0, answer.size)
        ctypes.windll.kernel32.LocalFree(answer.data)


def binding(name, place):
    return hashlib.sha256("\n".join(("Xtudio", name, place)).encode("utf-8")).digest()


def store():
    return Path(os.environ.get(FOLDER) or Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "Xtudio") / "passwords.json"


def records():
    path = store()
    try:
        found = read_json(path) if path.is_file() else {}
    except ProjectError:
        return {}
    return {name: item for name, item in found.items() if isinstance(item, dict) and item.get("place") and item.get("data")} if isinstance(found, dict) else {}


def place_of(address):
    text = str(address or "").strip()
    try:
        parts = urlsplit(text)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return ""
    if parts.scheme in PLAIN_PORTS and host:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
        return f"{parts.scheme}://{f'[{host}]' if ':' in host else host}" + (f":{port}" if port and port != PLAIN_PORTS[parts.scheme] else "")
    if parts.scheme == "file":
        return text.partition("#")[0].partition("?")[0]
    program = text.replace("/", "\\").rpartition("\\")[2].casefold()
    return program if program.endswith(".exe") else ""


def cleaned(name):
    return " ".join(re.sub(r"[{}$]", " ", str(name)).split())


def keep(name, address, password):
    name, place = cleaned(name), place_of(address)
    if not name:
        raise ValueError(tr("Parolaya bir ad ver."))
    if not place:
        raise ValueError(tr("Parolanın yazılacağı siteyi veya programı belirt. Örnek: https://giris.ornek.com"))
    if not password:
        raise ValueError(tr("Parolayı yaz."))
    try:
        data = crypt("CryptProtectData", password.encode("utf-8"), binding(name, place))
    except OSError as exc:
        raise ValueError(tr("Windows parolayı şifreleyemedi, parola kaydedilmedi.")) from exc
    path, kept = store(), records()
    if path.is_file() and not kept:
        set_aside(path)
    kept[name] = {"place": place, "saved": time.strftime("%Y-%m-%dT%H:%M:%S"), "data": base64.b64encode(data).decode("ascii")}
    write_json(path, dict(sorted(kept.items())))
    return name


def forget(name):
    kept = records()
    if kept.pop(name, None):
        write_json(store(), kept)


def reveal(name, address):
    record, here = records().get(name), place_of(address)
    if record is None:
        raise AutomationError(tr("“{}” parolası bu bilgisayarda kayıtlı değil. Adımı aç ve parolayı kaydet.", name))
    if here != record["place"]:
        raise AutomationError(tr("“{}” parolası {} için kayıtlı, burası {}. Parola yazılmadı.", name, record["place"], here or address))
    try:
        return crypt("CryptUnprotectData", base64.b64decode(record["data"]), binding(name, record["place"])).decode("utf-8")
    except (OSError, ValueError) as exc:
        raise AutomationError(tr("“{}” parolası açılamadı. Kayıtlı parola yalnız onu kaydeden Windows hesabında açılır. Parolayı yeniden kaydet.", name)) from exc


def reference(name):
    return f"${{{MARK}{name}}}"


def asked(value):
    found = ALONE.fullmatch(value.strip()) if isinstance(value, str) else None
    return found[1] if found else ""


def mentions(value):
    return any(ALONE.search(text) for text in string_values(value))


def fitting(address):
    place = place_of(address)
    return [name for name, record in records().items() if place and record["place"] == place]


def lacking(step):
    value = (step.get("params") or {}).get("value")
    if step.get("action") not in {"object.write", "object.append"} or not isinstance(value, str):
        return ""
    if value == UNSET and UNSET[6:-1] not in os.environ:
        return tr("Parola seçilmedi. Adımı aç, kayıtlı bir parola seç veya yeni parola kaydet.")
    name = asked(value)
    return tr("“{}” parolası bu bilgisayarda kayıtlı değil. Adımı aç ve parolayı kaydet.", name) if name and name not in records() else ""
