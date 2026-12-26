import re
import time
from collections import deque
from urllib.parse import urlsplit

from .screen_text import folded

RECENT, KEPT = 30, 8
STATE = """() => ({ready: document.readyState, size: [innerWidth, innerHeight], text: (document.body?.innerText || '').slice(0, 60000),
    login: Array.from(document.querySelectorAll('input[type=password]')).some(el => el.getClientRects().length > 0),
    items: Array.from(document.querySelectorAll('input,button,select,textarea,img,svg,canvas,video,iframe')).some(el => el.getClientRects().length > 0)})"""
GATE = ("captcha", "robot olmad", "not a robot", "are you human", "verify you are", "insan olduğunuzu", "olağan dışı trafik", "unusual traffic", "just a moment")
ECHO = """el => {
    const root = el.ownerDocument, state = {changes: 0}, stop = new AbortController();
    window.__xtudioEcho?.();
    const own = item => item.type === 'attributes' && (item.attributeName === 'data-rpa-studio-target' || item.target === el && item.attributeName === 'style');
    const watcher = new MutationObserver(list => { state.changes += list.filter(item => !own(item)).length; });
    for (const place of new Set([root, el.getRootNode()])) watcher.observe(place, {subtree: true, childList: true, attributes: true, characterData: true});
    for (const name of ['input', 'change', 'submit', 'scroll', 'play', 'pause', 'toggle']) root.addEventListener(name, () => state.changes++, {capture: true, signal: stop.signal});
    window.__xtudioEcho = () => { watcher.disconnect(); stop.abort(); };
    return state;
}"""


def plain(url):
    parts = urlsplit(str(url))
    return f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.netloc else f"{parts.scheme}:{parts.path}" if parts.scheme else parts.path


def site(url):
    return ".".join((urlsplit(str(url)).hostname or "").split(".")[-2:])


class Trail:
    __slots__ = ("events", "answers", "sent", "echo")

    def __init__(self):
        self.events, self.answers, self.sent, self.echo = deque(maxlen=60), {}, 0, None

    def watch(self, page):
        page.on("request", self.requested)
        page.on("response", self.answered)
        page.on("requestfailed", self.failed)
        page.on("pageerror", lambda error: self.add("error", str(error)))
        page.on("console", lambda message: self.add("console", message.text) if message.type == "error" else None)

    def add(self, kind, text, **facts):
        self.events.append({"kind": kind, "text": re.sub(r"(https?://[^\s?#\"']+)[?#][^\s\"')]*", r"\1", str(text))[:300], "time": time.monotonic(), **facts})

    def requested(self, _):
        self.sent += 1

    def answered(self, response):
        try:
            if response.request.is_navigation_request() and response.frame.parent_frame is None and not 300 <= response.status < 400:
                self.answers[plain(response.url)] = response.status
            elif response.status >= 400:
                self.add("request", plain(response.url), status=response.status)
        except Exception:
            return

    def failed(self, request):
        reason = request.failure or ""
        if "ERR_ABORTED" not in reason:
            self.add("request", plain(request.url), reason=reason)

    def listen(self, web, locator):
        try:
            self.echo = locator.evaluate_handle(ECHO, timeout=1000), web.active(), web.active().url, len(web.context.pages), self.sent, len(web.dialogs)
        except Exception:
            self.echo = None

    def silent(self, web):
        if self.echo is None:
            return False
        state, page, url, pages, sent, dialogs = self.echo
        try:
            return web.active() is page and page.url == url and len(web.context.pages) == pages and self.sent == sent and len(web.dialogs) == dialogs \
                and state.evaluate("state => state.changes") == 0
        except Exception:
            return False

    def snapshot(self, web, wanted=()):
        page = web.active()
        url, silent = plain(page.url), self.silent(web)
        found = {"url": url, "status": self.answers.get(url), "silent": silent}
        try:
            state = page.evaluate(STATE)
            text = folded(state.pop("text"))
            found.update(state, title=page.title()[:200], text=text[:400], empty=len(text) < 3 and not state.pop("items"), gate=any(folded(word) in text for word in GATE))
            words = next((word for word in wanted if word), "")
            found.update(wanted=words, present=folded(words) in text if words else None)
        except Exception:
            found["ready"] = "unavailable"
        since, here = time.monotonic() - RECENT, site(url)
        events = [event for event in self.events if event["time"] >= since]
        found["problems"] = [{**{key: value for key, value in event.items() if key != "time"}, **({"own": site(event["text"]) == here} if event["kind"] == "request" else {})}
                             for event in events][-KEPT:]
        return found


def wanted_texts(specs):
    return [spec.get(key) for spec in specs if isinstance(spec, dict) for key in ("expectedText", "expectedName", "name", "value")
            if key not in {"name", "value"} or spec.get("kind") in {"role", "text", "label"}]
