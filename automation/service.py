import json
import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.language import tr
from .errors import StepError, TargetError

METHODS, LARGEST, SHOWN, PLAIN = ("GET", "POST", "PUT", "PATCH", "DELETE"), 20_000_000, 200, "%/:=&?~#+!$,;'@()*[]"


def headed(text):
    if isinstance(text, dict):
        return {str(key): str(value) for key, value in text.items()}
    found = {}
    for line in filter(str.strip, str(text or "").splitlines()):
        name, mark, value = line.partition(":")
        if not mark or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name.strip()):
            raise StepError(tr("Başlık “Ad: değer” biçiminde yazılmalı: {}", line.strip()))
        found[name.strip()] = value.strip()
    return found


def prepared(body, headers):
    if body in (None, ""):
        return None
    if not isinstance(body, str):
        body = json.dumps(body, ensure_ascii=False)
    if not any(name.lower() == "content-type" for name in headers):
        try:
            json.loads(body)
            headers["Content-Type"] = "application/json; charset=utf-8"
        except ValueError:
            headers["Content-Type"] = "application/x-www-form-urlencoded" if re.fullmatch(r"[^\s=&]+=[^\s]*", body) else "text/plain; charset=utf-8"
    return body.encode("utf-8")


def ask(url, timeout, method="GET", headers="", body=None):
    url, method = str(url).strip(), str(method or "GET").upper()
    if not url.startswith(("http://", "https://")):
        raise StepError(tr("Adresi https:// ile başlayarak yaz: {}", url))
    if method not in METHODS:
        raise StepError(tr("Yöntem {} olamaz. Şunlardan birini seç: {}", method, ", ".join(METHODS)))
    headers = headed(headers)
    data = prepared(body, headers)
    try:
        request = Request(quote(url, safe=PLAIN), data=data, headers={"Accept": "*/*", **headers}, method=method)
        with urlopen(request, timeout=timeout) as response:
            return response.status, read(response)
    except HTTPError as exc:
        with exc:
            return exc.code, read(exc)
    except (URLError, OSError, ValueError, HTTPException) as exc:
        raise TargetError(tr("Sunucuya ulaşılamadı: {}. Adresi ve bağlantıyı kontrol et.", url)) from exc


def read(response):
    raw = response.read(LARGEST)
    return raw.decode(response.headers.get_content_charset() or "utf-8", "replace")


def understood(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def picked(text, place):
    found = understood(text)
    if not str(place or "").strip():
        return found
    for part in filter(None, re.split(r"[.\[\]]+", str(place).strip())):
        try:
            found = found[int(part)] if isinstance(found, list) else found[part]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise TargetError(tr("Sunucunun yanıtında “{}” alanı yok. Alanın adını yanıta bakarak düzelt: {}", place, shown(text))) from exc
    return found


def shown(text):
    text = " ".join(str(text).split())
    return text[:SHOWN] + "…" * (len(text) > SHOWN) or tr("boş yanıt")


def written(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
