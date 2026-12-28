import re
import time
from collections import deque
from urllib.parse import urlsplit

from .screen_text import folded

RECENT, KEPT = 30, 8
STATE = """() => ({ready: document.readyState, size: [innerWidth, innerHeight], text: (document.body?.innerText || '').slice(0, 60000),
    labels: Array.from(document.querySelectorAll('[placeholder],[aria-label],[title],[alt],input[type=submit],input[type=button]')).slice(0, 3000)
        .flatMap(el => ['placeholder', 'aria-label', 'title', 'alt', 'value'].map(name => el.getAttribute(name))).filter(Boolean).join(' ').slice(0, 60000),
    login: Array.from(document.querySelectorAll('input[type=password]')).some(el => el.getClientRects().length > 0),
    items: Array.from(document.querySelectorAll('input,button,select,textarea,img,svg,canvas,video,iframe')).some(el => el.getClientRects().length > 0)})"""
OBJECT = """el => { const box = el.getBoundingClientRect(); return {
    visible: el.checkVisibility({visibilityProperty: true}) && box.width > 0 && box.height > 0,
    options: el.localName === 'select' ? Array.from(el.options, option => option.label.trim()).filter(Boolean).slice(0, 200) : null}; }"""
GATE = ("captcha", "robot olmad", "not a robot", "are you human", "verify you are", "insan olduğunuzu", "olağan dışı trafik", "unusual traffic", "just a moment")
REST = """async el => {
    const root = el.ownerDocument, end = performance.now() + 800;
    const frame = () => Promise.race([new Promise(done => requestAnimationFrame(done)), new Promise(done => setTimeout(done, 100))]);
    let moved = false;
    const scrolled = () => { moved = true; };
    root.addEventListener('scroll', scrolled, true);
    el.scrollIntoViewIfNeeded?.();
    do { moved = false; await frame(); await frame(); await frame(); } while (moved && performance.now() < end);
    root.removeEventListener('scroll', scrolled, true);
}"""
FILE = """el => { const link = el.closest('a[download][href]'); return !!link && link.origin === location.origin && link.protocol.startsWith('http'); }"""
ECHO = """el => {
    const root = el.ownerDocument, state = {changes: 0}, stop = new AbortController();
    window.__xtudioEcho?.();
    const own = item => item.type === 'attributes' && (item.attributeName === 'data-rpa-studio-target' || item.target === el && item.attributeName === 'style');
    const watcher = new MutationObserver(list => { state.changes += list.filter(item => !own(item)).length; });
    for (const place of new Set([root, el.getRootNode()])) watcher.observe(place, {subtree: true, childList: true, attributes: true, characterData: true});
    const left = event => event.type === 'change' && event.target !== el && event.target.matches?.('textarea,input:not([type=checkbox],[type=radio],[type=file])');
    for (const name of ['input', 'change', 'submit', 'scroll', 'play', 'pause', 'toggle']) root.addEventListener(name, event => { if (!left(event)) state.changes++; }, {capture: true, signal: stop.signal});
    window.__xtudioEcho = () => { watcher.disconnect(); stop.abort(); };
    return state;
}"""


def plain(url):
    parts = urlsplit(str(url))
    return f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.netloc else f"{parts.scheme}:{parts.path}" if parts.scheme else parts.path


def site(url):
    return ".".join((urlsplit(str(url)).hostname or "").split(".")[-2:])


class Trail:
    __slots__ = ("events", "answers", "sent", "echo", "clicked", "going", "files")

    def __init__(self):
        self.events, self.answers, self.sent, self.echo = deque(maxlen=60), {}, 0, None
        self.clicked, self.going, self.files = 0, set(), 0

    def watch(self, page):
        page.on("request", self.requested)
        page.on("response", self.answered)
        page.on("requestfailed", self.failed)
        page.on("pageerror", lambda error: self.add("error", str(error)))
        page.on("console", lambda message: self.add("console", message.text) if message.type == "error" else None)

    def add(self, kind, text, **facts):
        self.events.append({"kind": kind, "text": re.sub(r"(https?://[^\s?#\"']+)[?#][^\s\"')]*", r"\1", str(text))[:300], "time": time.monotonic(), **facts})

    def requested(self, request):
        self.sent += 1
        try:
            if request.is_navigation_request() and request.frame.parent_frame is None:
                self.going.add(request)
        except Exception:
            return

    @staticmethod
    def alive(request):
        try:
            return not request.frame.page.is_closed()
        except Exception:
            return False

    def awaited(self):
        self.going = {request for request in self.going if self.alive(request)}
        return bool(self.going or self.files)

    def expect(self, locator):
        try:
            self.files += locator.evaluate(FILE, timeout=1000)
        except Exception:
            return

    def landed(self):
        self.files = max(0, self.files - 1)

    def answered(self, response):
        try:
            self.going.discard(response.request)
            if response.request.is_navigation_request() and response.frame.parent_frame is None and not 300 <= response.status < 400:
                self.answers[plain(response.url)] = response.status
            elif response.status >= 400:
                self.add("request", plain(response.url), status=response.status)
        except Exception:
            return

    def failed(self, request):
        self.going.discard(request)
        reason = request.failure or ""
        if "ERR_ABORTED" not in reason:
            self.add("request", plain(request.url), reason=reason)

    def listen(self, web, locator, rest=False):
        self.clicked, self.echo = time.monotonic(), None
        if rest:
            try:
                locator.evaluate(REST, timeout=1500)
            except Exception:
                pass
        for _ in range(2):
            try:
                self.echo = locator.evaluate_handle(ECHO, timeout=1000), web.active(), web.active().url, len(web.context.pages), self.sent, len(web.dialogs)
                return
            except Exception:
                continue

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
            text, labels = folded(state.pop("text")), folded(state.pop("labels"))
            found.update(state, title=page.title()[:200], text=text[:400], empty=len(text) < 3 and not state.pop("items"), gate=any(folded(word) in text for word in GATE))
            words = next((word for word in wanted if word), "")
            found.update(wanted=words, present=folded(words) in text or folded(words) in labels if words else None)
        except Exception:
            found["ready"] = "unavailable"
        since, here = time.monotonic() - RECENT, site(url)
        events = [event for event in self.events if event["time"] >= since]
        found["broken"] = next((event["text"] for event in events if event["kind"] == "error" and event["time"] >= self.clicked > 0), "")
        found["problems"] = [{**{key: value for key, value in event.items() if key != "time"}, **({"own": site(event["text"]) == here} if event["kind"] == "request" else {})}
                             for event in events][-KEPT:]
        return found


def object_state(web, specs):
    for spec in specs:
        if spec.get("fragile"):
            continue
        try:
            locator = web.locator(spec)
            if locator.count() == 1:
                return locator.evaluate(OBJECT, timeout=1000)
        except Exception:
            continue
    return None


def wanted_texts(specs):
    return [spec.get(key) for spec in specs if isinstance(spec, dict) for key in ("expectedText", "expectedName", "name", "value")
            if key not in {"name", "value"} or spec.get("kind") in {"role", "text", "label"}]
