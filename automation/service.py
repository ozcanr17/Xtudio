import json
import re
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.language import tr
from .errors import StepError, TargetError

METHODS, LARGEST, SHOWN, PLAIN = ("GET", "POST", "PUT", "PATCH", "DELETE"), 20_000_000, 200, "%/:=&?~#+!$,;'@()*[]"


def trusted(former, later):
    former, later = urlsplit(former), urlsplit(later)
    safer = (former.scheme, former.port, later.scheme, later.port) == ("http", None, "https", None)
    return former.hostname == later.hostname and (safer or (former.scheme, former.port) == (later.scheme, later.port))


class SamePlace(HTTPRedirectHandler):
    def redirect_request(self, request, *found):
        following = super().redirect_request(request, *found)
        if following and not trusted(request.full_url, following.full_url):
            following.headers = {"Accept": "*/*"}
        return following


def reachable(url):
    parts = urlsplit(url)
    return quote(parts._replace(netloc=parts.netloc.encode("idna").decode()).geturl(), safe=PLAIN)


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
        request = Request(reachable(url), data=data, headers={"Accept": "*/*", **headers}, method=method)
        with build_opener(SamePlace).open(request, timeout=timeout) as response:
            return response.status, read(response)
    except HTTPError as exc:
        with exc:
            return exc.code, read(exc)
    except (URLError, OSError, ValueError, HTTPException) as exc:
        raise TargetError(tr("Sunucuya ulaşılamadı: {}. Adresi ve bağlantıyı kontrol et.", url)) from exc


def read(response):
    raw = response.read(LARGEST)
    try:
        return raw.decode(response.headers.get_content_charset() or "utf-8", "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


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
