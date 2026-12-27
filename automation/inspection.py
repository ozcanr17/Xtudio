"""Frame-aware DOM capture and event collection for an owned browser session."""
from __future__ import annotations

import keyword
import re
import time
import unicodedata
from collections import deque
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .errors import AutomationError, MissingTarget
from app.language import tr
from .site_facts import SiteFacts, brief as outlined
from .web import Web, beside

CROWD = 250
INSPECT_JS = Path(__file__).with_name("web_inspector.js")
SECRET_QUERY = re.compile(r"password|token|session|secret|signature|credential|passcode|auth|otp|api.?key", re.I)
FRAME_SELECTOR = """el => {
    const root = el.getRootNode(), tag = el.localName;
    for (const key of ['data-testid','id','name','src','title']) {
        const value = el.getAttribute(key);
        if (!value) continue;
        const css = tag + '[' + key + '=' + JSON.stringify(value) + ']';
        if (root.querySelectorAll(css).length === 1) return css;
    }
    const parts = [];
    for (let node = el; node; node = node.parentElement) {
        const peers = Array.from(node.parentNode?.children || []).filter(item => item.localName === node.localName);
        parts.unshift(node.localName + (peers.length > 1 ? ':nth-of-type('+(peers.indexOf(node)+1)+')' : ''));
        const css = parts.join(' > ');
        if (root.querySelectorAll(css).length === 1) return css;
    }
    return null;
}"""


def ascii_key(value, fallback="nesne"):
    value = str(value or "").translate(str.maketrans({"ı": "i", "İ": "I", "ß": "ss", "æ": "ae", "œ": "oe"}))
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub("[^a-z0-9_]+", "_", value.lower()).strip("_")[:64].rstrip("_")
    value = value or fallback
    if value[0].isdigit() or keyword.iskeyword(value):
        value = f"{fallback}_{value}"
    return value


TECHNICAL = re.compile(r"(?=.*_|.*-.*-)[A-Za-z0-9]+(?:[_-]+[A-Za-z0-9]+)+|[a-z]+(?:[A-Z][a-z0-9]+)+")


def brief(name, limit=60):
    name = " ".join(str(name or "").split())
    if len(name) <= limit:
        return name
    cut = next((match.start() for match in reversed(list(re.finditer(r"\s*[,;|(:]\s|\s+[-–—·]\s+", name[:limit]))) if match.start() >= 16), 0)
    if cut:
        return name[:cut].rstrip()
    return (name[:limit].rpartition(" ")[0] or name[:limit]).rstrip(" ,;:-–") + "…"


def spoken(name):
    name = str(name or "").strip()
    if not TECHNICAL.fullmatch(name):
        return name
    words = re.split(r"[_-]+|(?<=[a-z0-9])(?=[A-Z])", name)
    kept = [word for word in words if len(word) > 2 and not any(letter.isdigit() for letter in word)] if len(words) > 3 else words
    text = " ".join(kept).lower()
    return text[:1].upper() + text[1:] if text else name


def suggest_key(entry):
    raw = entry.get("technical_name") or entry.get("name") or entry.get("label") or entry.get("attributes", {}).get("data-testid")
    return ascii_key(raw or entry.get("text") or entry.get("role") or entry.get("tag"))


def safe_url(url):
    """Preserve normal navigations while removing credentials in addresses."""
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https", "file", "about"}:
        return ""
    if parsed.username or parsed.password:
        return ""
    keys = parse_qsl(parsed.query, keep_blank_values=True)
    if any(SECRET_QUERY.search(key) for key, _ in keys) or SECRET_QUERY.search(parsed.fragment):
        return ""
    return url


ZOOM_LEVELS = 25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500


class WebInspector:
    def __init__(self, web: Web, stopped=lambda: False):
        self.web = web
        self.stopped = stopped
        self.guest = False
        self.script = INSPECT_JS.read_text(encoding="utf-8")
        self.seen = {}
        self.active_mode = ""
        self.frame_scopes = {}
        self.frame_revisions = {}
        self.frame_objects = {}
        self.page_info = {}
        self.navigation = {}
        self.record_tabs = {}
        self.site_roots = {}
        self.activity = deque()
        self.auto_scripts = False
        self.shape = self.shape_session = None
        self.zooms, self.percents = {}, {}
        self.site, self.sites = SiteFacts(), []
        self.scan_total = 0
        self.scan_limit = 4500
        self.scan_details = True
        self.scan_hidden = False
        self.scan_frames = self.scan_dialogs = True
        self.scan_view = False

    def open(self, url, browser="chrome", endpoint=None, **options):
        self.close(leave=True)
        self.web.open(browser, endpoint=endpoint, **options)
        self._bootstrap()
        if url:
            self.web.navigate(url)
        return self._page_details(self.web.active())["page_url"] or self.web.active().url

    def join(self, folder, config, wanted, near):
        self.close()
        former, self.web.config = self.web.config, {**config, "keep_open": folder, "zoom": 100, "size": ""}
        if not self.web.resume():
            self.web.config = former
            return ""
        self.guest = True
        page = next((page for page in self._pages() if beside(page.url, wanted, near)), None) or self.web.active()
        self.web.page = page
        page.bring_to_front()
        self._bootstrap()
        return self._page_details(page)["page_url"] or page.url

    def close(self, leave=False):
        self.active_mode = ""
        leave = self.web.driver and (self.guest or leave and self.web.kept)
        if self.web.context and self.auto_scripts and (self.web.attached or leave):
            self.pause()
        self.web.disconnect() if leave else self.web.close()
        self.guest = False
        self.seen.clear()
        self.frame_scopes.clear()
        self.frame_revisions.clear()
        self.frame_objects.clear()
        self.page_info.clear()
        self.navigation.clear()
        self.record_tabs.clear()
        self.zooms.clear()
        self.percents.clear()
        self.shape = self.shape_session = None
        self.site_roots.clear()
        self.site.clear()
        self.activity.clear()
        self.auto_scripts = False

    def _pages(self):
        return self.web.pages if self.web.context else []

    def alive(self):
        from playwright.sync_api import Error as PlaywrightError

        if not self.web.context or self.web.browser and not self.web.browser.is_connected():
            return 0
        for page in reversed(self._pages()):
            try:
                page.evaluate("1")
                return len(self._pages())
            except PlaywrightError:
                if not page.is_closed() and (not self.web.browser or self.web.browser.is_connected()):
                    return len(self._pages())
        return 0

    def foreground_page(self):
        from playwright.sync_api import Error as PlaywrightError

        current = self.web.active()
        pages = self.web.context.pages
        if len(pages) < 2:
            return current
        visible = []
        for page in pages:
            try:
                state, focused = page.evaluate("() => [document.visibilityState, document.hasFocus()]")
            except PlaywrightError:
                if page.is_closed():
                    continue
                raise
            if focused:
                self.web.others.discard(page)
                return page
            if state == "visible":
                visible.append(page)
        chosen = current if current in visible or not visible else visible[-1]
        self.web.others.discard(chosen)
        return chosen

    def _scope_of(self, frame):
        scope, child = [], frame
        try:
            while child.parent_frame:
                selector = child.frame_element().evaluate(FRAME_SELECTOR)
                if not selector:
                    return None
                scope.insert(0, selector)
                child = child.parent_frame
        except Exception:
            if frame.is_detached():
                return None
            raise
        self.frame_scopes[frame] = scope
        return scope

    def _frames(self, page):
        for frame in page.frames:
            scope = self._scope_of(frame)
            if scope is not None:
                yield frame, scope

    def _place_late(self):
        for entry in self.activity:
            frame = entry.pop("late_frame", None)
            if frame is None:
                continue
            try:
                scope = self._scope_of(frame)
            except Exception:
                scope = None
            if scope is None:
                entry.update(type="unresolved", locators=[], candidates=[])
            else:
                self._resolve(entry, scope, immediate=True)

    @staticmethod
    def _frame_shown(page, frame):
        bounds = frame.frame_element().bounding_box()
        width, height = page.evaluate("() => [innerWidth, innerHeight]")
        return bool(bounds) and bounds["x"] < width and bounds["y"] < height and bounds["x"] + bounds["width"] > 0 and bounds["y"] + bounds["height"] > 0

    def _prepare(self, frame):
        frame.evaluate(self.script)

    def _page_details(self, page):
        url = safe_url(page.url)
        old = self.page_info.get(page)
        if old and old["page_url"] == url:
            return old
        try:
            title = page.title()
        except Exception:
            title = ""
        value = self._describe_page(page, url, title)
        self.page_info[page] = value
        return value

    def _describe_page(self, page, url, title):
        parsed = urlsplit(url)
        label = (title.strip() or parsed.netloc or parsed.path.rsplit("/", 1)[-1] or tr("Sayfa"))[:130]
        site = parsed.netloc.lower() or ("local" if parsed.scheme == "file" else "")
        root_url = parsed._replace(path="/", query="", fragment="").geturl() if parsed.netloc else url
        if site:
            self.site_roots.setdefault(site, (root_url, label if url == root_url else tr("Ana sayfa")))
        site_url, site_title = self.site_roots.get(site, (url, label))
        return {"page_id": id(page), "page_url": url, "page_title": label,
                "site_key": site, "site_url": site_url, "site_title": site_title}

    def page_for(self, scope, *, strict=True, navigate=False, timeout=None):
        candidates = self._pages()
        tab_key = scope.get("page_id")
        url = scope.get("page_url")
        if tab_key is None and not url:
            return self.web.active()
        same_tab = next((page for page in candidates if id(page) == tab_key), None)
        if same_tab is not None and (not url or safe_url(same_tab.url) == url or self.web.walked(same_tab, url)):
            return same_tab
        matching = [page for page in candidates if url and safe_url(page.url) == url]
        if len(matching) == 1:
            return matching[0]
        if not matching and (walked := [page for page in candidates if self.web.walked(page, url)]) and len(walked) == 1:
            return walked[0]
        if not matching and navigate and url:
            return self.web.open_target_page(url, timeout=timeout)
        if not strict:
            return self.web.active()
        raise MissingTarget(tr("Nesnenin ait olduğu sayfa açık değil veya birden fazla sekmede açık."))

    def _record_event(self, source, entry):
        if self.active_mode != "record":
            return
        frame, page = source["frame"], source["page"]
        late = frame not in self.frame_scopes and frame.parent_frame is not None
        scope = self.frame_scopes.get(frame, [])
        entry["frames"] = scope
        document_url = entry.pop("document_url", None)
        document_title = entry.pop("document_title", "")
        if document_url is not None:
            details = self._describe_page(page, safe_url(document_url), document_title)
        else:
            details = self.page_info.get(page) or self._describe_page(page, safe_url(page.url), "")
        entry.update(details)
        entry["index"] = self.record_tabs.setdefault(page, len(self.record_tabs))
        if len(self.activity) >= 8000:
            return
        if late:
            entry["late_frame"] = frame
        else:
            self._resolve(entry, scope, immediate=True)
        self.activity.append(entry)

    def _window_shape(self):
        from playwright.sync_api import Error as PlaywrightError

        try:
            page = self.web.active()
            if self.shape_session is None or self.shape_session[0] is not page:
                self.shape_session = page, self.web.context.new_cdp_session(page)
            bounds = self.shape_session[1].send("Browser.getWindowForTarget")["bounds"]
            return bounds.get("windowState", "normal"), (bounds.get("left"), bounds.get("top"))
        except (AutomationError, PlaywrightError):
            self.shape_session = None
            return None

    @staticmethod
    def _density(page):
        from playwright.sync_api import Error as PlaywrightError

        try:
            shown, density = page.evaluate("() => [document.visibilityState === 'visible', devicePixelRatio]")
            return density if shown else None
        except PlaywrightError:
            return None

    def _note(self, kind, page, **details):
        self.activity.append({"type": kind, "index": self.record_tabs.setdefault(page, len(self.record_tabs)),
                              "page_id": id(page), "time": round(time.time() * 1000), **details})

    def _watch_window(self):
        before, now = self.shape, self._window_shape()
        if now is None or now[0] == "minimized":
            return
        self.shape = now
        if before and before[0] != now[0]:
            self._note("window", self.web.active(), state=now[0])
        moved = before is None or before != now
        for page in self._pages():
            density = self._density(page)
            former = self.zooms.get(page)
            if density is None:
                continue
            if not former or moved:
                self.zooms[page] = density
            elif abs(density / former - 1) > .02:
                self.zooms[page] = density
                self.percents[page] = self.percents.get(page, 100) * density / former
                self._note("zoom", page, percent=min(ZOOM_LEVELS, key=lambda level: abs(level - self.percents[page])))

    def _page_closed(self, page):
        if self.active_mode == "record" and page in self.record_tabs and self._pages():
            self._note("tab_closed", page)

    def _observe_page(self, page):
        self.site.watch(page)
        page.on("close", lambda _: self._page_closed(page))
        page.on("framenavigated", lambda frame: self._on_navigation(page, frame))
        if self.active_mode == "record":
            self.navigation[page] = ""
            self.record_tabs.setdefault(page, len(self.record_tabs))

    def _on_navigation(self, page, frame):
        if frame.parent_frame:
            return
        self.page_info.pop(page, None)
        if self.active_mode != "record":
            return
        url = safe_url(frame.url)
        if not url or url == "about:blank":
            return
        previous = self.navigation.get(page, "")
        if previous == url:
            return
        kind = "navigation" if previous else "tab"
        self.navigation[page] = url
        pages = self._pages()
        if page in pages:
            self.activity.append({"type":kind, "url":url, "index":self.record_tabs.setdefault(page, len(self.record_tabs)),
                                  "page_id":id(page), "time":round(time.time() * 1000)})

    def _name_pages(self):
        from playwright.sync_api import Error as PlaywrightError

        for entry in self.activity:
            page = next((page for page in self._pages() if id(page) == entry.get("page_id")), None)
            if entry["type"] in {"tab", "navigation"} and page is not None and safe_url(page.url) == entry["url"]:
                try:
                    entry.update(page_url=entry["url"], page_title=page.title())
                except PlaywrightError:
                    continue

    def _bootstrap(self):
        if self.auto_scripts:
            return
        context = self.web.context
        context.expose_binding("__rpaStudioActiveMode", lambda _: self.active_mode)
        context.expose_binding("__rpaStudioRecordEvent", self._record_event)
        context.add_init_script(script=self.script + """
          (() => {
            const inspector = globalThis.__studioInspector;
            if (inspector) {
                inspector.mode = 'pending';
                const syncMode = () => {
                    if (inspector.mode !== 'pending') return;
                    if (typeof globalThis.__rpaStudioActiveMode !== 'function') {
                        setTimeout(syncMode, 10);
                        return;
                    }
                    globalThis.__rpaStudioActiveMode().then(mode => {
                        if (inspector.mode === 'pending') inspector.mode = mode;
                    }).catch(() => { if (inspector.mode === 'pending') inspector.mode = ''; });
                };
                syncMode();
            }
          })();
        """)
        for page in self._pages():
            self._observe_page(page)
        context.on("page", self._observe_page)
        self.auto_scripts = True

    def mode(self, value):
        if value not in {"", "pick", "collect", "record", "live"}:
            raise AutomationError(f"Unknown Inspector mode: {value}")
        from playwright.sync_api import Error as PlaywrightError

        self.web.page = self.foreground_page()
        self._bootstrap()
        self.active_mode = value
        if value in {"live", "pick", "collect"}:
            self.seen.clear()
            self.frame_revisions.clear()
        if value == "record":
            self.activity.clear()
            self.navigation = {page: page.url for page in self._pages()}
            self.record_tabs = {page: index for index, page in enumerate(self._pages())}
            self.shape = self._window_shape()
            self.zooms = {page: self._density(page) for page in self._pages()}
        for page in self._pages():
            self._page_details(page)
            for frame, _ in self._frames(page):
                try:
                    self._prepare(frame)
                    frame.evaluate("mode => globalThis.__studioInspector.mode = mode", value)
                except PlaywrightError:
                    if frame.parent_frame is None and not frame.is_detached():
                        raise
        return value

    def _resolve(self, entry, scope, immediate=False, crowded=False):
        entry["frames"] = scope
        entry["name"] = brief(entry.get("name"))
        locators = []
        for spec in entry.get("candidates", []):
            local, seen = spec.pop("_local", None), spec.pop("_seen", None)
            if scope:
                spec["frames"] = scope
            if local:
                verified = local["correct"]
                health = {"count":local["count"], "unique":verified, "visible": entry.get("visible", False)}
            elif not immediate and (not locators or spec["kind"] == "role" and entry.get("role") not in {
                "link", "img", "heading"
            }):
                if crowded and seen:
                    health = {"count": seen, "unique": seen == 1, "visible": entry.get("visible", False)}
                else:
                    health = self._verify(spec, entry)
            else:
                health = {"count":None, "unique":False, "status":"candidate"}
            health.setdefault("status", "unique" if health["unique"] else
                              "ambiguous" if health.get("count", 0) not in {0, 1, None} else "unverified")
            spec["health"] = health
            if health["unique"]:
                locators.append({key: value for key, value in spec.items() if key != "health"})
        entry["locators"] = locators
        if entry.get("reach"):
            entry["reach"] = [[{**{key: value for key, value in spec.items() if key != "_local"}, **({"frames": scope} if scope else {})}
                               for spec in specs] for specs in entry["reach"]]
        return entry

    def _verify(self, spec, entry):
        try:
            health = self.web.validate(spec)
            if health["unique"]:
                token = self.web.locator(spec).evaluate("el => globalThis.__studioInspector?.objectId(el)", timeout=750)
                health["unique"] = token == entry.get("token")
        except Exception:
            health = {"count": 0, "unique": False}
        return health

    def scan(self, limit=None, only_new=False, *, include_hidden=None, details=None):
        from playwright.sync_api import Error as PlaywrightError

        limit = self.scan_limit if limit is None else limit
        include_hidden = self.scan_hidden if include_hidden is None else include_hidden
        details_mode = self.scan_details if details is None else details
        captures, seen_total, self.sites, began = [], 0, [], time.monotonic()
        current = self.web.page
        pages = self._pages() if only_new else [self.foreground_page()]
        active_frames = set()
        try:
            for page in pages:
                self.web.page = page
                details, tally = self._page_details(page), {}
                for frame, scope in self._frames(page):
                    if only_new and self.stopped():
                        return []
                    if scope and not self.scan_frames:
                        tally[frame] = {"state": "off"}
                        continue
                    active_frames.add(frame)
                    try:
                        if scope and self.scan_view and not self._frame_shown(page, frame):
                            tally[frame] = {"state": "aside"}
                            continue
                        self._prepare(frame)
                        since = self.frame_revisions.get(frame) if only_new else None
                        snapshot = frame.evaluate(
                            "args => globalThis.__studioInspector.scan(...args)",
                            [limit, since, include_hidden, details_mode, only_new and not self.web.headless, self.scan_view])
                    except PlaywrightError as exc:
                        if frame.is_detached() or page.is_closed() or "Execution context was destroyed" in str(exc):
                            continue
                        tally[frame] = {"state": "failed", "problem": outlined(str(exc).splitlines()[0])}
                        if scope:
                            continue
                        if not only_new:
                            self._report(page, details, tally, limit, include_hidden, details_mode, began, only_new)
                        raise
                    self.frame_revisions[frame] = snapshot.get("revision")
                    tally[frame] = {"state": "ok", "objects": snapshot["total"], "hidden": snapshot.get("hidden", 0)}
                    seen_total += snapshot["total"]
                    if snapshot.get("unchanged"):
                        continue
                    if not self.scan_dialogs:
                        shown = [entry for entry in snapshot["entries"] if entry["role"] not in {"dialog", "alertdialog"}
                                 and not any(item.get("dialog") for item in entry["scopes"])]
                        seen_total -= len(snapshot["entries"]) - len(shown)
                        snapshot["entries"] = shown
                    current_records = {}
                    for entry in snapshot["entries"]:
                        key = (details["page_id"], details["page_url"], entry["token"])
                        current_records[key] = {**details, "token":entry["token"], "present":False}
                    previous_records = self.frame_objects.get(frame, {})
                    if snapshot["total"] <= limit and not self.scan_view:
                        for key in previous_records.keys() - current_records.keys():
                            self.seen.pop(key, None)
                            if key[1] == details["page_url"]:
                                captures.append(previous_records[key])
                    else:
                        current_records = {**previous_records, **current_records}
                    self.frame_objects[frame] = current_records
                    for entry in snapshot["entries"]:
                        key = (details["page_id"], details["page_url"], entry["token"])
                        signature = (tuple(scope), *(str(entry.get(item)) for item in (
                            "name", "text", "visible", "enabled", "value", "checked", "selected", "expanded",
                            "scopes", "attributes", "candidates")))
                        if only_new and self.seen.get(key) == signature:
                            continue
                        if only_new and self.stopped():
                            return []
                        self.seen[key] = signature
                        entry.update(details, present=True)
                        captures.append(self._resolve(entry, scope, crowded=len(snapshot["entries"]) > CROWD))
                self._report(page, details, tally, limit, include_hidden, details_mode, began, only_new)
            for frame in list(self.frame_objects):
                if frame not in active_frames and (only_new or frame.page in pages):
                    for key, entry in self.frame_objects.pop(frame).items():
                        self.seen.pop(key, None)
                        if not frame.page.is_closed() and safe_url(frame.page.url) == key[1]:
                            captures.append(entry)
                    self.frame_revisions.pop(frame, None)
                    self.frame_scopes.pop(frame, None)
        finally:
            self.web.page = current
        self.scan_total = seen_total
        return captures

    def _report(self, page, details, tally, limit, include_hidden, details_mode, began, live):
        if page.url.startswith("about:") or live and (not tally or not self.site.due(page, details["page_url"])):
            return
        totals = {key: sum(row.get(key, 0) for row in tally.values()) for key in ("objects", "hidden")}
        scan = {"found": min(totals["objects"], limit), "total": totals["objects"], "hidden": totals["hidden"], "limit": limit, "include_hidden": include_hidden,
                "frames": self.scan_frames, "dialogs": self.scan_dialogs, "view": self.scan_view, "details": details_mode, "live": live,
                "seconds": round(time.monotonic() - began, 2), "error": tally.get(page.main_frame, {}).get("problem", "")}
        self.sites.append({"page": details, "facts": self.site.collect(page, tally, scan, self.web)})

    def poll(self, *, stopping=False):
        from playwright.sync_api import Error as PlaywrightError

        activity = []
        current = self.web.page
        if self.active_mode not in {"", "live"}:
            for page in self._pages():
                self.web.page = page
                details = self._page_details(page)
                try:
                    for frame, scope in self._frames(page):
                        try:
                            events = frame.evaluate("""stopping => {
                                const inspector = globalThis.__studioInspector;
                                if (stopping) inspector?.flushScroll();
                                return inspector?.drain() || [];
                            }""", stopping)
                        except PlaywrightError as exc:
                            if frame.is_detached() or page.is_closed() or "Execution context was destroyed" in str(exc):
                                continue
                            raise
                        for entry in events:
                            if entry["type"] == "pick":
                                entry.update(details)
                                activity.append(self._resolve(entry, scope))
                            elif entry["type"] == "collect_end":
                                activity.append(entry)
                            elif self.active_mode == "record":
                                self._record_event({"frame": frame, "page": page}, entry)
                finally:
                    self.web.page = current
        if self.active_mode == "pick" and any(entry["type"] == "pick" for entry in activity):
            self.pause()
        if self.active_mode == "live":
            activity.extend({"type": "live", **item} for item in self.scan(only_new=True))
            activity.extend({"type": "site", **item} for item in self.sites)
        if self.active_mode == "record":
            self._watch_window()
            self._name_pages()
            self._place_late()
            activity.extend(self.activity)
            self.activity.clear()
            activity.sort(key=lambda entry: entry.get("time") or 0)
        return activity

    def pause(self):
        from playwright.sync_api import Error as PlaywrightError

        self.active_mode = ""
        if not self.web.context:
            return
        for page in self._pages():
            for frame, _ in self._frames(page):
                try:
                    frame.evaluate("() => { if (globalThis.__studioInspector) globalThis.__studioInspector.mode = ''; }")
                except PlaywrightError as exc:
                    if not (frame.is_detached() or page.is_closed() or "Execution context was destroyed" in str(exc)):
                        raise
