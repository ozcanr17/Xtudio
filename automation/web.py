"""Lazy Playwright browser session. Keep all calls on its owning thread."""
from __future__ import annotations

import json
import re
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from .errors import AmbiguousTarget, AutomationError, MissingTarget

LOCATOR_KEYS = {"css", "xpath", "role", "testid", "label", "text", "id", "name", "placeholder"}
TARGET_MARKER = "data-rpa-studio-target"
BROWSER_CHANNELS = {"chrome", "chrome-beta", "chrome-dev", "msedge", "msedge-beta", "msedge-dev", "chromium"}
COOKIE_NOTICES = Path(__file__).with_name("cookie_notices.js")

_OUTLINE = """(el, duration) => {
    const property = '__rpaStudioOutline';
    if (!el[property]) {
        el[property] = ['outline', 'outline-offset', 'transition-property'].map(name =>
            [name, el.style.getPropertyValue(name), el.style.getPropertyPriority(name)]);
    }
    clearTimeout(el[property].timer);
    el.style.setProperty('transition-property', 'none', 'important');
    el.style.setProperty('outline', '1px solid #ffdb39', 'important');
    el.style.setProperty('outline-offset', '2px', 'important');
    el[property].timer = setTimeout(() => {
        for (const [name, value, priority] of el[property]) {
            if (value) el.style.setProperty(name, value, priority);
            else el.style.removeProperty(name);
        }
        delete el[property];
    }, duration);
}"""

_CUSTOM_OPTIONS = """(el) => {
    if (el instanceof HTMLSelectElement) return Array.from(el.options, o =>
        ({label:o.label,value:o.value,selected:o.selected,disabled:o.disabled}));
    const id = el.getAttribute('aria-controls') || el.getAttribute('aria-owns');
    const root = id ? el.getRootNode().getElementById(id) : el;
    return Array.from(root?.querySelectorAll('[role=option]') || [], o => ({
        label: o.getAttribute('aria-label') || o.innerText || o.textContent.trim(),
        value: o.getAttribute('data-value') ?? o.textContent.trim(),
        selected: o.getAttribute('aria-selected') === 'true',
        disabled: o.getAttribute('aria-disabled') === 'true'
    }));
}"""


_READ_COLOR = """(el, key) => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const paint = canvas.getContext('2d', {willReadFrequently:true});
    const channels = color => {
        paint.clearRect(0, 0, 1, 1); paint.fillStyle = color; paint.fillRect(0, 0, 1, 1);
        return Array.from(paint.getImageData(0, 0, 1, 1).data);
    };
    let node = el, result = channels(getComputedStyle(el).getPropertyValue(key));
    while (key === 'background-color' && result[3] === 0) {
        node = node.parentElement || node.getRootNode().host;
        if (!node) { result = [255, 255, 255, 255]; break; }
        result = channels(getComputedStyle(node).backgroundColor);
    }
    return '#' + result.slice(0, result[3] === 255 ? 3 : 4).map(v => v.toString(16).padStart(2, '0')).join('').toUpperCase();
}"""
_INFO = """(el, options) => {
    const color = """ + _READ_COLOR + """;
    const secret = el.type === 'password', media = el instanceof HTMLMediaElement;
    const text = (el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 500);
    const list = el instanceof HTMLSelectElement || ['combobox', 'listbox'].includes(el.getAttribute('role')) ?
        (""" + _CUSTOM_OPTIONS + """)(el) : null;
    const box = el.getBoundingClientRect(), source = el.currentSrc || el.src || '';
    return {
        value: secret ? null : el.value ?? (el.isContentEditable ? text : null), secret,
        placeholder: el.placeholder || '', enabled: !el.matches(':disabled,[aria-disabled=true]'),
        readonly: !!el.readOnly || el.getAttribute('aria-readonly') === 'true', required: !!el.required,
        text, color: color(el, 'color'), background: color(el, 'background-color'),
        href: el.href || '', new_tab: el.target === '_blank', checked: el.checked ?? (el.getAttribute('aria-checked') ?
            el.getAttribute('aria-checked') === 'true' : null), indeterminate: !!el.indeterminate,
        options: list, multiple: !!el.multiple, alt: el.alt || el.getAttribute('aria-label') || '',
        loaded: el instanceof HTMLImageElement ? el.complete && el.naturalWidth > 0 : null,
        natural: el.naturalWidth ? [el.naturalWidth, el.naturalHeight] : null, source: source.slice(0, 300),
        selected: el.getAttribute('aria-selected'), expanded: el.getAttribute('aria-expanded'),
        rows: el instanceof HTMLTableElement ? el.querySelectorAll('tbody tr').length : null,
        minimum: el.min || el.getAttribute('aria-valuemin') || '', maximum: el.max || el.getAttribute('aria-valuemax') || '',
        media: media ? {paused:el.paused, ended:el.ended, muted:el.muted, volume:el.volume, time:el.currentTime,
            duration:Number.isFinite(el.duration) ? el.duration : null, tracks:el.textTracks.length} : null,
        visible: el.checkVisibility ? el.checkVisibility({visibilityProperty:true}) && box.width > 0 : box.width > 0,
        bounds: [box.x, box.y, box.width, box.height]
    };
}"""
_SEEK = """(el, seconds) => new Promise((resolve, reject) => {
    if (!(el instanceof HTMLMediaElement)) return reject(new TypeError('Expected HTML media.'));
    const go = () => {
        const last = Number.isFinite(el.duration) ? el.duration : Infinity;
        if (seconds > last) return reject(new Error(`Medya ${last.toFixed(1)} saniye. Daha küçük bir süre yazın.`));
        if (Math.abs(el.currentTime - seconds) < .001) return resolve(el.currentTime);
        el.addEventListener('seeked', () => resolve(el.currentTime), {once:true});
        el.currentTime = seconds;
    };
    el.readyState ? go() : el.addEventListener('loadedmetadata', go, {once:true});
})"""


class Web:
    def __init__(self, *, headless=False, timeout=10, config=None, checkpoint=lambda: None):
        self.headless = headless
        self.timeout = timeout
        self.config = config or {}
        self.checkpoint = checkpoint
        self.driver = self.browser = self.context = self.page = None
        self.dialog_policy = "dismiss"
        self.dialog_text = ""
        self.dialog_reply = None
        self.dialogs = []
        self._wired = set()
        self._temporary_profile = None

    def open(self, browser=None, *, endpoint=None, profile=None, executable=None, offline=None,
             window_bounds=None, maximized=False):
        if self.driver is not None:
            raise AutomationError("A browser session is already open.")
        from playwright.sync_api import sync_playwright

        channel = browser or self.config.get("browser", "chrome")
        if channel not in BROWSER_CHANNELS:
            raise AutomationError(f"Unknown browser channel: {channel}")
        if endpoint and urlparse(endpoint).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise AutomationError("Use a local CDP endpoint for an explicitly prepared test profile.")
        self.driver = sync_playwright().start()
        try:
            options = {"headless": self.headless, "args": ["--disable-background-networking",
                        "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                        "--disable-sync", "--disable-default-apps"]}
            window_bounds = window_bounds or self.config.get("window_bounds")
            if window_bounds and not self.headless:
                x, y, width, height = map(int, window_bounds)
                options["args"].extend((f"--window-position={x},{y}",
                                        f"--window-size={max(480, width)},{max(360, height)}"))
            if maximized and not self.headless:
                options["args"].append("--start-maximized")
            quiet = self.config.get("quiet_prompts", False)
            if quiet:
                options["args"].extend(("--disable-notifications", "--disable-translate"))
            if quiet and not endpoint and not profile:
                self._temporary_profile = tempfile.TemporaryDirectory(prefix="rpa-browser-", ignore_cleanup_errors=True)
                profile = self._temporary_profile.name
                default = Path(profile) / "Default"
                default.mkdir()
                (default / "Preferences").write_text(json.dumps({
                    "credentials_enable_service": False,
                    "credentials_enable_autosignin": False,
                    "translate": {"enabled": False},
                    "profile": {"password_manager_enabled": False,
                                "default_content_setting_values": {"notifications": 2}},
                }), encoding="utf-8")
            viewport = {"no_viewport": True} if not self.headless and (window_bounds or maximized) else {}
            if executable:
                options["executable_path"] = str(executable)
            elif channel != "chromium":
                options["channel"] = channel
            if endpoint:
                self.browser = self.driver.chromium.connect_over_cdp(endpoint)
                contexts = self.browser.contexts
                if not contexts:
                    raise AutomationError("The CDP connection has no test context.")
                self.context = contexts[0]
            elif profile:
                self.context = self.driver.chromium.launch_persistent_context(
                    str(profile), accept_downloads=True, **viewport, **options)
                self.browser = self.context.browser
            else:
                self.browser = self.driver.chromium.launch(**options)
                self.context = self.browser.new_context(accept_downloads=True, **viewport)
            self.context.set_default_timeout(self.timeout * 1000)
            use_offline = self.config.get("offline", False) if offline is None else offline
            if use_offline:
                self.context.set_offline(True)
            self.context.on("page", self._wire)
            self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
            for page in self.context.pages:
                self._wire(page)
            self.attached = bool(endpoint)
            self.setup_cookie_notices()
            return channel
        except Exception:
            self.driver.stop()
            self.driver = self.browser = self.context = self.page = None
            if self._temporary_profile:
                self._temporary_profile.cleanup()
                self._temporary_profile = None
            raise

    def setup_cookie_notices(self):
        if not self.config.get("decline_cookie_notices", False):
            return
        script = COOKIE_NOTICES.read_text(encoding="utf-8")
        self.context.add_init_script(script=script)
        for page in self.context.pages:
            if not page.is_closed():
                page.evaluate(script)

    def _wire(self, page):
        if page not in self._wired:
            self._wired.add(page)
            page.on("dialog", self._dialog)
            page.on("close", lambda _: self._wired.discard(page))

    def _dialog(self, dialog):
        self.dialogs.append({"kind": dialog.type, "message": dialog.message})
        if self.dialog_policy == "accept":
            dialog.accept(self.dialog_reply)
        else:
            dialog.dismiss()
            if self.dialog_policy == "error":
                self.dialog_text = dialog.message or dialog.type

    def dialog(self, policy="dismiss", text=None):
        if policy not in {"accept", "dismiss", "error"}:
            raise AutomationError(f"Invalid dialog policy: {policy}")
        self.dialog_policy, self.dialog_reply = policy, text

    def close(self):
        if self.driver is None:
            return
        try:
            if not self.attached and self.browser and self.browser.is_connected():
                if self.context:
                    self.context.close()
                self.browser.close()
        finally:
            self.driver.stop()
            self.driver = self.browser = self.context = self.page = None
            self._wired.clear()
            if self._temporary_profile:
                self._temporary_profile.cleanup()
                self._temporary_profile = None

    def active(self):
        if (self.page is None or self.page.is_closed()) and self.context:
            pages = self.context.pages
            self.page = pages[-1] if pages else None
        if self.page is None or self.page.is_closed():
            raise AutomationError("No active page. Open a browser or switch to an available tab.")
        return self.page

    def navigate(self, url):
        self.active().goto(url, wait_until="domcontentloaded")
        return self.active().url

    def open_target_page(self, url, *, timeout=None):
        from playwright.sync_api import Error as PlaywrightError

        parsed = urlparse(url)
        allowed = parsed.scheme in {"http", "https", "file"} or url == "about:blank"
        if not allowed or parsed.username or parsed.password or self.context is None:
            raise MissingTarget("Nesnenin kayıtlı sayfası açılamıyor.")
        pages = self.context.pages
        if self.page in pages and self.page.url == url:
            return self.page
        matches = [page for page in pages if page.url == url]
        if len(matches) > 1:
            raise AmbiguousTarget("Nesnenin kayıtlı sayfası birden fazla sekmede açık.")
        if matches:
            self.page = matches[0]
            return self.page
        page = self.context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=max(1, (self.timeout if timeout is None else timeout) * 1000))
        except PlaywrightError as exc:
            if not page.is_closed():
                page.close()
            raise MissingTarget(f"Nesnenin kayıtlı sayfası açılamadı: {url}") from exc
        if page.url.rstrip("/") != url.rstrip("/"):
            page.close()
            raise MissingTarget(f"Nesnenin kayıtlı adresi başka bir sayfaya yönlendi: {url}")
        self.page = page
        return page

    def recorded_page(self, index, url=""):
        if self.context is None or type(index) is not int or index < 0:
            raise AutomationError("Kayıtlı sekmeye geçmek için tarayıcıyı açın.")
        pages = self.context.pages
        if index == len(pages) and url:
            return self.tab("open", url=url)
        if not 0 <= index < len(pages):
            raise MissingTarget(f"Kayıtlı sekme bulunamadı: {index + 1}")
        self.page = pages[index]
        self.page.bring_to_front()
        return self.navigate(url) if url and self.page.url != url else self.page.url

    def scroll_to(self, point):
        self.active().evaluate("point => window.scrollTo(...point)", point)

    def drag_by(self, locator, x, y, timeout):
        locator.scroll_into_view_if_needed(timeout=timeout * 1000)
        bounds = locator.bounding_box(timeout=timeout * 1000)
        if not bounds:
            raise MissingTarget("The drag target has no visible bounds.")
        source_x = bounds["x"] + bounds["width"] / 2
        source_y = bounds["y"] + bounds["height"] / 2
        mouse = self.active().mouse
        mouse.move(source_x, source_y)
        mouse.down()
        try:
            mouse.move(source_x + float(x), source_y + float(y), steps=12)
        finally:
            mouse.up()

    def tab(self, operation="list", index=0, url=None):
        self.active() if self.context is None else None
        if operation == "open":
            self.page = self.context.new_page()
            return self.navigate(url) if url else self.page.url
        if operation == "list":
            return [page.url for page in self.context.pages]
        if operation == "switch":
            pages = self.context.pages
            if not 0 <= index < len(pages):
                raise AutomationError(f"Tab index {index} is out of range.")
            self.page = pages[index]
            self.page.bring_to_front()
            return self.page.url
        if operation == "close":
            self.active().close()
            self.page = self.context.pages[-1] if self.context.pages else None
            return None
        raise AutomationError(f"Unknown tab operation: {operation}")

    def history(self, direction):
        page = self.active()
        operations = {"back": page.go_back, "forward": page.go_forward, "refresh": page.reload}
        operations[direction](wait_until="domcontentloaded")
        return page.url

    def viewport(self, width, height):
        self.active().set_viewport_size({"width": width, "height": height})

    def zoom(self, percent=100):
        if not 25 <= percent <= 500:
            raise AutomationError("Zoom must be between 25 and 500 percent.")
        self.active().evaluate("percent => document.documentElement.style.zoom = percent + '%'", percent)

    def screenshot(self, path, full_page=False):
        self.active().screenshot(path=str(path), full_page=full_page)

    def state(self, area, operation="read", key=None, value=None):
        if area == "cookies":
            if operation == "read":
                return self.context.cookies()
            if operation == "write":
                return self.context.add_cookies(value)
            if operation == "clear":
                return self.context.clear_cookies()
        if area not in {"local", "session"} or operation not in {"read", "write", "clear"}:
            raise AutomationError("Unknown browser storage operation.")
        return self.active().evaluate("""([area,op,k,v]) => {
            const s = area === 'local' ? localStorage : sessionStorage;
            if (op === 'write') return s.setItem(k, v);
            if (op === 'clear') return k === null ? s.clear() : s.removeItem(k);
            return k === null ? Object.fromEntries(Object.entries(s)) : s.getItem(k);
        }""", [area, operation, key, value])

    def locator(self, spec):
        if isinstance(spec, str):
            spec = {"kind": "css", "value": spec}
        if not isinstance(spec, dict) or spec.get("kind") not in LOCATOR_KEYS:
            raise AutomationError(f"Invalid web locator: {spec!r}")
        page = self.active()
        scope = page
        for frame in spec.get("frames", []):
            owner = scope.locator(frame)
            if owner.count() > 1:
                raise AmbiguousTarget(f"Frame selector is ambiguous: {frame}")
            scope = scope.frame_locator(frame)
        if spec.get("scope"):
            scope = scope.locator(spec["scope"])
        kind, value = spec["kind"], spec.get("value")
        if not isinstance(value, str) or not value:
            raise AutomationError(f"Missing value for {kind} locator.")
        if kind == "role":
            options = {"name": spec["name"], "exact": True} if "name" in spec else {}
            role = scope.get_by_role(value, **options)
            return role.and_(scope.locator(spec["shape"])) if spec.get("shape") else role
        if kind in {"label", "text", "placeholder"}:
            return getattr(scope, f"get_by_{kind}")(value, exact=True)
        if kind == "testid":
            return scope.get_by_test_id(value)
        if kind in {"id", "name"}:
            return scope.locator(f"[{kind}={json.dumps(value, ensure_ascii=False)}]")
        return scope.locator(f"xpath={value}" if kind == "xpath" else value)

    def validate(self, spec):
        locator = self.locator(spec)
        count = locator.count()
        valid = count == 1 and self._matches_evidence(spec, locator)
        status = "unique" if valid else "changed" if count == 1 else "ambiguous" if count > 1 else "missing"
        return {"count": count, "unique": valid,
                "visible": locator.is_visible() if valid else False, "status": status}

    def highlight(self, spec, *, alternatives=(), timeout=None):
        timeout = self.timeout if timeout is None else timeout
        deadline = time.monotonic() + timeout
        locator = self._locate([spec, *alternatives], timeout)
        locator = self._present(locator, deadline, duration=1800)
        return locator.bounding_box(timeout=max(1, (deadline - time.monotonic()) * 1000))

    def _outline(self, locator, duration=1300):
        locator.evaluate(_OUTLINE, duration, timeout=min(1200, self.timeout * 1000))

    def _present(self, locator, deadline, *, duration=1300):
        """Use the same DOM element for scrolling, outlining and performing an action."""
        token = uuid.uuid4().hex
        remaining = lambda: max(1, round((deadline - time.monotonic()) * 1000))
        locator.wait_for(state="visible", timeout=remaining())
        locator.evaluate("""(el, [name, token, ttl]) => {
            el.setAttribute(name, token);
            setTimeout(() => {
                if (el.getAttribute(name) === token) el.removeAttribute(name);
            }, ttl);
        }""", [TARGET_MARKER, token, remaining() + duration], timeout=remaining())
        bound = locator.locator(f'xpath=self::*[@{TARGET_MARKER}="{token}"]')
        self.active().bring_to_front()
        bound.scroll_into_view_if_needed(timeout=remaining())
        self._outline(bound, duration)
        if remaining() >= 90:
            # Let the browser paint the outline before a click can navigate away.
            self.active().wait_for_timeout(85)
        return bound

    @staticmethod
    def _matches_evidence(spec, locator):
        if not isinstance(spec, dict) or not spec.get("fragile"):
            return True
        return locator.evaluate(
            r"""(el, proof) => {
                const text = String(el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0,160);
                const url = el.href ? new URL(el.href, el.baseURI) : null;
                const labels = proof.expectedLabel ? Array.from(el.labels || [], label => {
                    const copy = label.cloneNode(true);
                    copy.querySelectorAll('input,select,textarea,button,output').forEach(child => child.remove());
                    return copy.textContent;
                }).join(' ').trim().replace(/\s+/g, ' ').slice(0,160) : '';
                return (!proof.expectedTag || el.localName === proof.expectedTag) &&
                    (!proof.expectedText || text === proof.expectedText) &&
                    (!proof.expectedName || (el.getAttribute('aria-label') || el.getAttribute('name')) === proof.expectedName) &&
                    Object.entries(proof.expectedAttributes || {}).every(([key, value]) => el.getAttribute(key) === value) &&
                    (!proof.expectedLabel || labels === proof.expectedLabel) &&
                    (!proof.expectedPath || url && url.pathname + url.hash === proof.expectedPath);
            }""", spec, timeout=750)

    def _locate(self, specs, timeout):
        alternatives = [self.locator(spec) for spec in specs]
        if not alternatives:
            raise MissingTarget("No locator is available.")
        deadline = time.monotonic() + timeout
        while True:
            self.checkpoint()
            for spec, locator in zip(specs, alternatives):
                count = locator.count()
                if count > 1:
                    raise AmbiguousTarget(f"Locator matched {count} elements: {locator}")
                if count == 1:
                    if self._matches_evidence(spec, locator):
                        return locator
            delay = deadline - time.monotonic()
            if delay <= 0:
                break
            time.sleep(min(0.08, delay))
        raise MissingTarget(f"Missing web target: {specs[0]}")

    def perform(self, operation, specs, *, value=None, timeout=None, highlight=None, **options):
        if highlight is None:
            highlight = self.config.get("highlight", False)
        timeout = self.timeout if timeout is None else timeout
        started = time.monotonic()
        deadline = started + timeout
        if operation == "media_signal":
            from .audio import web_signal
            locator = self._locate(specs, timeout)
            if highlight and locator.is_visible():
                locator = self._present(locator, deadline)
            return web_signal(locator, timeout=timeout, **options)
        if operation == "exists":
            try:
                locator = self._locate(specs, 0)
            except MissingTarget:
                return False
            if highlight and locator.is_visible():
                self._present(locator, deadline)
            return True
        if operation in {"visible", "enabled", "checked", "selected"}:
            try:
                locator = self._locate(specs, 0)
            except MissingTarget:
                return False
            if highlight and locator.is_visible():
                locator = self._present(locator, deadline)
            if operation == "selected":
                return locator.evaluate("el => !!el.selected || el.getAttribute('aria-selected') === 'true'")
            return getattr(locator, f"is_{operation}")()
        if operation in {"wait_hidden", "wait_detached"}:
            locator = self.locator(specs[0])
            if locator.count() > 1:
                raise AmbiguousTarget(f"Multiple matches for {specs[0]}")
            locator.wait_for(state="hidden" if operation == "wait_hidden" else "detached", timeout=max(1, timeout * 1000))
            return True
        locator = self._locate(specs, timeout)
        if highlight and (locator.is_visible() or operation in {
            "click", "double_click", "right_click", "write", "append", "clear", "select", "check",
            "uncheck", "press", "focus", "drag", "drag_by", "hover", "download", "wait_visible",
        }):
            locator = self._present(locator, deadline)
        remaining = max(0.001, timeout - (time.monotonic() - started))
        delay = {"timeout": max(1, remaining * 1000)}
        simple = {
            "click": locator.click, "double_click": locator.dblclick, "hover": locator.hover,
            "focus": locator.focus, "clear": locator.clear, "check": locator.check,
            "uncheck": locator.uncheck, "read_text": locator.inner_text,
            "scroll_into_view": locator.scroll_into_view_if_needed, "bounds": locator.bounding_box,
        }
        if operation in simple:
            result = simple[operation](**delay)
        elif operation == "right_click":
            result = locator.click(button="right", **delay)
        elif operation == "write":
            kind = locator.get_attribute("type", **delay)
            if kind == "range":
                result = locator.evaluate("""(el, value) => {
                    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, value);
                    el.dispatchEvent(new Event('input', {bubbles:true}));
                    el.dispatchEvent(new Event('change', {bubbles:true}));
                    return el.value;
                }""", str(value), **delay)
            else:
                result = locator.fill(str(value), **delay)
        elif operation == "read_value":
            result = locator.evaluate("""el => el.value ?? el.getAttribute('aria-valuetext') ??
                el.getAttribute('aria-valuenow') ?? el.innerText ?? ''""", **delay)
        elif operation == "append":
            locator.press("End", **delay)
            result = locator.press_sequentially(str(value), **delay)
        elif operation == "press":
            result = locator.press(str(value), **delay)
        elif operation == "read_attribute":
            result = locator.get_attribute(str(value), **delay)
        elif operation == "read_css":
            result = locator.evaluate("(el, key) => getComputedStyle(el).getPropertyValue(key)", str(value), **delay)
        elif operation == "read_color":
            if value not in {None, "color", "background-color"}:
                raise ValueError("Renk alanı olarak yazı veya arka plan seçin.")
            result = locator.evaluate(_READ_COLOR, value or "color", **delay)
        elif operation == "info":
            result = locator.evaluate(_INFO, **delay)
        elif operation == "media_seek":
            seconds = float(options["seconds"])
            if seconds < 0:
                raise ValueError("Saniye sıfır veya daha büyük olmalıdır.")
            result = locator.evaluate(_SEEK, seconds, **delay)
        elif operation == "media_volume":
            percent = float(options["percent"])
            if not 0 <= percent <= 100:
                raise ValueError("Ses düzeyi 0 ile 100 arasında olmalıdır.")
            result = locator.evaluate("""(el, volume) => {
                if (!(el instanceof HTMLMediaElement)) throw new TypeError('Expected HTML media.');
                el.volume = volume; return Math.round(el.volume * 100);
            }""", percent / 100, **delay)
        elif operation == "select":
            by = options.get("by", "label")
            if locator.evaluate("el => el instanceof HTMLSelectElement", **delay):
                convert = int if by == "index" else str
                value = [convert(item) for item in value] if isinstance(value, list) else convert(value)
                result = locator.select_option(**{by: value}, **delay)
            else:
                related = locator.get_attribute("aria-controls", **delay) or locator.get_attribute("aria-owns", **delay)
                if not related:
                    raise AutomationError("Bu özel seçim alanı seçenek listesini erişilebilir olarak bağlamıyor.")
                if locator.get_attribute("aria-expanded", **delay) != "true":
                    locator.click(**delay)
                frame = locator.evaluate_handle("el => el.getRootNode()", **delay)
                try:
                    clicked = frame.evaluate("""(root, [id, by, value]) => {
                        const options = Array.from(root.getElementById(id)?.querySelectorAll('[role=option]') || []);
                        const matches = by === 'index' ? options.slice(Number(value),Number(value)+1) :
                            options.filter(o => (by === 'value' ? o.getAttribute('data-value') :
                                o.getAttribute('aria-label') || o.textContent.trim()) === String(value));
                        return matches.length === 1 ? matches[0].getAttribute('data-value') ||
                            matches[0].getAttribute('aria-label') || matches[0].textContent.trim() : null;
                    }""", [related, by, value])
                finally:
                    frame.dispose()
                if clicked is None:
                    raise MissingTarget(f"Seçenek benzersiz bulunamadı: {value}")
                spec = dict(specs[0]) if isinstance(specs[0], dict) else {}
                child = self.locator({"kind":"css", "value":f"[id={json.dumps(related)}]",
                                      "frames":spec.get("frames", [])}).get_by_role("option")
                choice = child.nth(int(value)) if by == "index" else (
                    child.and_(self.locator({"kind":"css", "value":f"[data-value={json.dumps(str(value))}]",
                                            "frames":spec.get("frames", [])})) if by == "value"
                    else self.locator({"kind":"role", "value":"option", "name":str(value),
                                       "scope":f"[id={json.dumps(related)}]", "frames":spec.get("frames", [])}))
                if choice.count() != 1:
                    raise AmbiguousTarget(f"Seçenek benzersiz bulunamadı: {value}")
                if highlight:
                    choice = self._present(choice, deadline)
                choice.click(**delay)
                result = clicked
        elif operation == "options":
            result = locator.evaluate(_CUSTOM_OPTIONS, **delay)
        elif operation == "wait_visible":
            locator.wait_for(state="visible", **delay)
            result = True
        elif operation == "wait_exists":
            result = True
        elif operation in {"upload", "screenshot"}:
            result = (locator.set_input_files(value, **delay) if operation == "upload"
                      else locator.screenshot(path=value, **delay))
        elif operation == "download":
            with self.active().expect_download(**delay) as event:
                locator.click(**delay)
            event.value.save_as(value)
            result = value
        elif operation == "drag":
            result = locator.drag_to(self._locate(options["destination"], remaining), **delay)
        elif operation == "drag_by":
            result = self.drag_by(locator, options["x"], options["y"], remaining)
        elif operation == "scroll":
            result = locator.evaluate("(el, pixels) => el.scrollBy(0, pixels)", int(value))
        elif operation == "scroll_element_to":
            result = locator.evaluate("(el, point) => el.scrollTo(...point)", options["point"])
        elif operation == "row_count":
            result = locator.locator("tbody tr, [role=row]:has([role=gridcell])").count()
        elif operation == "cell":
            row, column = options["row"], options["column"]
            result = locator.locator("tbody tr, [role=row]:has([role=gridcell])").nth(row).locator(
                "td, [role=gridcell], [role=cell]").nth(column).inner_text(**delay)
        elif operation in {"media_play", "media_pause", "media_state"}:
            result = locator.evaluate("""async (el, method) => {
                if (!(el instanceof HTMLMediaElement)) throw new TypeError('Expected HTML media.');
                if (method === 'media_play') await el.play();
                if (method === 'media_pause') el.pause();
                return {paused:el.paused, muted:el.muted, volume:el.volume, time:el.currentTime,
                        ready:el.readyState, ended:el.ended};
            }""", operation, **delay)
        else:
            raise AutomationError(f"Unsupported web operation: {operation}")
        if self.dialog_text:
            message, self.dialog_text = self.dialog_text, ""
            raise AutomationError(f"Unexpected browser dialog: {message}")
        return result
