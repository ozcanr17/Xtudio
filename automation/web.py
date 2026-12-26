"""Lazy Playwright browser session. Keep all calls on its owning thread."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from app.browser.browser_targets import page_size, placement
from . import browser_host, highlight as marker
from .aim import container_of
from .keys import page_keys
from .errors import AmbiguousTarget, AutomationError, MissingTarget, NoPage
from .trail import Trail
from app.language import tr

LOCATOR_KEYS = {"css", "xpath", "role", "testid", "label", "text", "id", "name", "placeholder"}
TARGET_MARKER = "data-rpa-studio-target"
PHONE_WIDTH = 600
TAB_WAIT, FOLLOW_REST = 4, 7
TAB_WORDS = {"last", "first", "previous"}
DOWNLOAD_GRACE = 250
DEPARTING = {"click", "double_click", "press", "write", "select", "check", "uncheck"}
PERMISSION_SETTINGS = {"allow": "granted", "deny": "denied", "ask": "prompt"}
BROWSER_CHANNELS = {"chrome", "chrome-beta", "chrome-dev", "msedge", "msedge-beta", "msedge-dev", "chromium"}
COOKIE_NOTICES = Path(__file__).with_name("cookie_notices.js")

_OUTLINE = """(el, [duration, color]) => {
    const property = '__rpaStudioOutline';
    if (!el[property]) {
        el[property] = ['outline', 'outline-offset', 'transition-property'].map(name =>
            [name, el.style.getPropertyValue(name), el.style.getPropertyPriority(name)]);
    }
    clearTimeout(el[property].timer);
    el.style.setProperty('transition-property', 'none', 'important');
    el.style.setProperty('outline', `2px solid ${color}`, 'important');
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


_PROOF = r"""(el, proof) => {
    const text = String(el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0,160);
    const url = el.href ? new URL(el.href, el.baseURI) : null;
    const labels = proof.expectedLabel ? Array.from(el.labels || [], label => {
        const copy = label.cloneNode(true);
        copy.querySelectorAll('input,select,textarea,button,output,style,script,noscript,template').forEach(child => child.remove());
        return copy.textContent;
    }).join(' ').trim().replace(/\s+/g, ' ').slice(0,160) : '';
    const under = proof.expectedUnder;
    const above = under ? Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6,legend,dt')).filter(head =>
        !head.contains(el) && head.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING).at(-under.back) : null;
    return (!proof.expectedTag || el.localName === proof.expectedTag) &&
        (!under || String(above?.textContent || '').trim().replace(/\s+/g, ' ') === under.title) &&
        (!proof.expectedText || text === proof.expectedText) &&
        (!proof.expectedName || (el.getAttribute('aria-label') || el.getAttribute('name')) === proof.expectedName) &&
        Object.entries(proof.expectedAttributes || {}).every(([key, value]) => el.getAttribute(key) === value) &&
        (proof.expectedClasses || []).every(name => el.classList.contains(name)) &&
        (!proof.expectedLabel || labels === proof.expectedLabel) &&
        (!proof.expectedPath || url && url.pathname + url.hash === proof.expectedPath);
}"""
_ALIKE = f"(els, proof) => els.flatMap((el, index) => el.getClientRects().length && ({_PROOF})(el, proof) ? [index] : [])"
_ADDRESS = """el => {
    const parts = [];
    for (let node = el; node && node !== document.documentElement; node = node.parentElement) {
        for (const name of ['id', 'data-testid']) {
            const value = node.getAttribute(name);
            if (node !== el && value && document.querySelectorAll(`[${name}=${JSON.stringify(value)}]`).length === 1)
                return [`[${name}=${JSON.stringify(value)}]`, ...parts].join(' > ');
        }
        const alike = Array.from(node.parentElement?.children || []).filter(item => item.localName === node.localName);
        parts.unshift(node.localName + (alike.length > 1 ? `:nth-of-type(${alike.indexOf(node) + 1})` : ''));
    }
    const path = parts.join(' > '), found = document.querySelectorAll(path);
    return found.length === 1 && found[0] === el ? path : '';
}"""
CLICKS = {"click", "double_click", "right_click"}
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
        if (seconds > last) return reject(new Error(`Media is ${last.toFixed(1)} seconds long`));
        if (Math.abs(el.currentTime - seconds) < .001) return resolve(el.currentTime);
        el.addEventListener('seeked', () => resolve(el.currentTime), {once:true});
        el.currentTime = seconds;
    };
    el.readyState ? go() : el.addEventListener('loadedmetadata', go, {once:true});
})"""


_ZOOM = """percent => {
    if (window.top !== window) return;
    const apply = () => {
        if (!document.documentElement) return false;
        document.documentElement.style.zoom = percent === 100 ? '' : percent + '%';
        return true;
    };
    if (!apply()) new MutationObserver((_, watcher) => apply() && watcher.disconnect()).observe(document, {childList:true});
}"""
SHIFTING = ("Execution context was destroyed", "Cannot find context with specified id", "Frame was detached", "Element is not attached")
WINDOW_STATES = {"fullscreen", "maximized", "normal"}
DEFAULT_WINDOW = 1296, 816
ALLOW_LIMIT, SETTLE, HEAL = 60, 2, 1
REVEAL_AFTER, REVEAL_TRIES, REVEAL_STEPS, STOP_WAIT, POPUP_TIME = 1.2, 2, 6, .3, .6
POINTED = {"click", "double_click", "right_click", "hover", "write", "append", "clear", "select", "check", "uncheck", "press", "focus", "download", "open_tab", "drag_by"}
SAME_ADDRESS = "(els, picks) => new Set(picks.map(index => els[index].href)).size === 1"
_HOLDER = """(el, tried) => {
    const parent = node => node.parentElement || node.getRootNode().host;
    for (let node = parent(el); node; node = parent(node)) {
        if (tried.includes(node) || node === document.documentElement) continue;
        if (node === document.body) return null;
        const box = node.getBoundingClientRect();
        if (box.width > 1 && box.height > 1 && node.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})) return node;
    }
    return null;
}"""
POPUP_WAIT, SCROLL_WAIT = 4, 2000
SCROLL_WHEN_READY = """async ([point, limit]) => {
    const until = performance.now() + limit;
    const room = () => document.documentElement.scrollHeight - innerHeight + 1;
    while (room() < point[1] && performance.now() < until) await new Promise(done => setTimeout(done, 50));
    scrollTo(...point);
}"""
BLANK_PAGES = {"", "about:blank", "chrome://newtab/", "chrome://new-tab-page/", "edge://newtab/"}


def origin(url):
    parts = urlparse(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme in {"http", "https"} and parts.netloc else ""


def plain_address(url):
    return url.split("#")[0].rstrip("/")


def beside(current, wanted, near):
    return plain_address(current) == plain_address(wanted) or bool(near and origin(current) == origin(wanted)) if wanted else bool(near)


class Web:
    def __init__(self, *, headless=False, timeout=10, config=None, checkpoint=lambda: None):
        self.headless = headless
        self.timeout = timeout
        self.config = config or {}
        self.healed, self.moved, self.trail = False, None, Trail()
        self.checkpoint = checkpoint
        self.driver = self.browser = self.context = self.page = None
        self.dialog_policy = self.config.get("dialogs", "dismiss")
        self.attached = self.kept = self.visiting = False
        self.origins, self.others = set(), set()
        self.expecting_download = False
        self.saving = 0
        self.departure = ""
        self._policy = None
        self._owner = {}
        self.dialog_text = ""
        self.dialog_reply = None
        self.dialogs = []
        self._wired = set()
        self._temporary_profile = None
        self.left = None
        self.forget_aim()

    def forget_aim(self):
        self.touched = self.sought = self.spot = None
        self.reach, self.pointed = [], False

    def open(self, browser=None, *, endpoint=None, profile=None, executable=None, offline=None,
             window_bounds=None, maximized=False):
        if self.driver is not None:
            raise AutomationError("A browser session is already open.")
        from playwright.sync_api import sync_playwright

        channel = self.config.get("chosen_browser") or browser or self.config.get("browser", "chrome")
        if channel not in BROWSER_CHANNELS:
            raise AutomationError(f"Unknown browser channel: {channel}")
        connect = self.config.get("connect", "own")
        if not endpoint and not profile and not self.headless and connect != "own":
            endpoint = self.config.get("endpoint") if connect == "address" else browser_host.open_address(channel)
            if not endpoint:
                raise AutomationError(tr("Açık tarayıcına bağlanılamadı. Tarayıcında chrome://inspect/#remote-debugging sayfasını açıp uzaktan hata ayıklamaya izin ver, sonra yeniden dene."))
        if self.config.get("keep_open") and not (endpoint or profile or executable) and not self.phone():
            return self.open_kept(channel, offline)
        if not endpoint and not profile and self.config.get("kept_profile"):
            profile = Path(self.config["kept_profile"]) / channel
        if endpoint and urlparse(endpoint).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise AutomationError("Use a local CDP endpoint for an explicitly prepared test profile.")
        self.driver = sync_playwright().start()
        try:
            options = {"headless": self.headless, "chromium_sandbox": True, "args": ["--disable-background-networking",
                        "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                        "--disable-sync", "--disable-default-apps"]}
            place = self.place()
            options["args"].extend(self.window_arguments(place, window_bounds, maximized))
            quiet = self.config.get("quiet_prompts", False)
            if quiet:
                options["args"].append("--disable-translate")
            asking = not endpoint and self.asks_downloads()
            if (quiet or asking) and not endpoint and not profile:
                self._temporary_profile = tempfile.TemporaryDirectory(prefix="rpa-browser-", ignore_cleanup_errors=True)
                profile = self._temporary_profile.name
            if profile and not endpoint:
                self.write_preferences(Path(profile) / "Default" / "Preferences", quiet, asking,
                                       self.config.get("permissions", "deny") == "deny")
            viewport = self.context_options(page_size(self.config) or DEFAULT_WINDOW if self.headless else place.get("dimensions"))
            if executable:
                options["executable_path"] = str(executable)
            elif channel != "chromium":
                options["channel"] = channel
            if endpoint:
                self.attach(endpoint, ALLOW_LIMIT)
                self.visiting = True
            elif profile:
                self.context = self.driver.chromium.launch_persistent_context(
                    str(profile), **viewport, **options)
                self.browser = self.context.browser
            else:
                self.browser = self.driver.chromium.launch(**options)
                self.context = self.browser.new_context(**viewport)
            self.attached = bool(endpoint)
            use_offline = self.config.get("offline", False) if offline is None else offline
            if use_offline:
                self.context.set_offline(True)
            self.prepare_context()
            return channel
        except Exception as exc:
            self.driver.stop()
            self.driver = self.browser = self.context = self.page = None
            if self._temporary_profile:
                self._temporary_profile.cleanup()
                self._temporary_profile = None
            if profile and self.config.get("kept_profile") and "existing browser session" in str(exc):
                raise AutomationError(tr("Saklanan tarayıcı oturumu başka bir pencerede açık. O tarayıcı penceresini kapatıp yeniden dene.")) from exc
            raise

    def phone(self):
        width = str(self.config.get("size") or "").partition("x")[0]
        return width.isdigit() and int(width) < PHONE_WIDTH

    def place(self):
        wanted = {"screen", "size"} & set(self.config) or os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1"
        return placement(self.config) if wanted else {}

    def window_arguments(self, place, bounds=None, maximized=False):
        if self.headless:
            return ["--window-size={},{}".format(*page_size(self.config) or DEFAULT_WINDOW)]
        bounds = bounds or self.config.get("window_bounds") or place.get("window_bounds")
        if bounds:
            x, y, width, height = map(int, bounds)
            result = [f"--window-position={x},{y}", f"--window-size={max(480, width)},{max(360, height)}"]
        else:
            result = [f"--window-size={DEFAULT_WINDOW[0]},{DEFAULT_WINDOW[1]}"]
        return [*result, "--start-maximized"] if maximized or place.get("maximized") else result

    def attach(self, endpoint, limit=30):
        from playwright.sync_api import Error as PlaywrightError

        try:
            self.browser = self.driver.chromium.connect_over_cdp(endpoint, timeout=limit * 1000)
        except PlaywrightError as exc:
            raise AutomationError(tr("Açık tarayıcıya bağlanılamadı. Tarayıcının açık olduğunu ve bağlantı iznini verdiğini kontrol et.")) from exc
        if not self.browser.contexts:
            raise AutomationError("The CDP connection has no test context.")
        self.context = self.browser.contexts[0]

    def open_kept(self, channel, offline=None, resume=False):
        from playwright.sync_api import sync_playwright

        folder, place = Path(self.config["keep_open"]), self.place()
        lasting = self.config.get("kept_profile")
        arguments = [*self.window_arguments(place), *(["--headless=new"] if self.headless else [])]
        if locale := self.config.get("locale"):
            arguments.extend((f"--lang={locale}", f"--accept-lang={locale}"))
        quiet = self.config.get("quiet_prompts", False)
        signature = [channel, bool(lasting), quiet, *arguments]
        former = browser_host.running(folder)
        if former and not resume and former.get("signature") != signature:
            self.attach_and_quit(former, folder)
            former = {}
        if former:
            endpoint, profile = former["endpoint"], former["profile"]
        else:
            browser_host.clear_profiles(folder)
            profile = Path(lasting) / channel if lasting else browser_host.fresh_profile(folder)
            self.write_preferences(profile / "Default" / "Preferences", quiet, self.asks_downloads(), self.config.get("permissions", "deny") == "deny")
            endpoint = browser_host.launch(channel, profile, [*arguments, *(["--disable-translate"] if quiet else [])])
        self.origins = set(former.get("origins") or ())
        self.state = {"profile": str(profile), "channel": channel, "signature": former["signature"] if former else signature}
        browser_host.write_state(folder, self.state)
        self.driver = sync_playwright().start()
        try:
            self.attach(endpoint)
            self.kept = True
            if former and not resume:
                self.start_over(clean=not lasting)
            if self.config.get("offline", False) if offline is None else offline:
                self.context.set_offline(True)
            self.prepare_context(resume=resume)
            return channel
        except Exception:
            self.disconnect()
            raise

    def attach_and_quit(self, former, folder):
        from playwright.sync_api import sync_playwright

        self.driver, self.kept = sync_playwright().start(), True
        try:
            self.attach(former["endpoint"])
        finally:
            self.close()

    def start_over(self, clean):
        page = self.front()
        for other in self.context.pages:
            if other is not page:
                other.close()
        if clean:
            origins = {*self.origins, *map(origin, (frame.url for frame in page.frames))} - {""}
            page.goto("about:blank")
            session = self.context.new_cdp_session(page)
            for address in origins:
                session.send("Storage.clearDataForOrigin", {"origin": address, "storageTypes": "all"})
            session.detach()
            self.context.clear_cookies()
            self.origins.clear()

    def front(self):
        from playwright.sync_api import Error as PlaywrightError

        pages = self.context.pages
        for page in reversed(pages):
            try:
                if page.evaluate("() => document.visibilityState") == "visible":
                    return page
            except PlaywrightError:
                continue
        return pages[-1] if pages else self.context.new_page()

    def resume(self):
        folder = self.config.get("keep_open")
        if self.driver is not None or not folder or not (former := browser_host.running(folder)):
            return False
        self.open_kept(former["channel"], resume=True)
        return True

    @staticmethod
    def write_preferences(path, quiet, asking, denied):
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            content = {}
        content.setdefault("download", {})["prompt_for_download"] = asking
        if quiet:
            content.update(credentials_enable_service=False, credentials_enable_autosignin=False)
            content.setdefault("translate", {})["enabled"] = False
            profile = content.setdefault("profile", {})
            profile["password_manager_enabled"] = False
            if denied:
                profile.setdefault("default_content_setting_values", {})["notifications"] = 2
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content), encoding="utf-8")

    def context_options(self, dimensions=None):
        options = {"accept_downloads": self.config.get("downloads") != "block"}
        options.update({name: self.config[name] for name in ("locale", "color_scheme") if self.config.get(name)})
        if self.config.get("ignore_https_errors"):
            options["ignore_https_errors"] = True
        phone = dimensions and dimensions[0] < PHONE_WIDTH
        if dimensions and (phone or self.headless):
            options["viewport"] = {"width": dimensions[0], "height": dimensions[1]}
            if phone:
                options.update(is_mobile=True, has_touch=True)
        elif not self.headless:
            options["no_viewport"] = True
        return options

    def prepare_context(self, resume=False):
        self.context.set_default_timeout(self.timeout * 1000)
        self.context.on("page", self._wire)
        self.page = self.front() if self.attached or self.kept else self.context.pages[0] if self.context.pages else self.context.new_page()
        self.others = {page for page in self.context.pages if page is not self.page} if self.attached else set()
        for page in self.context.pages:
            self._wire(page)
        self.apply_permissions()
        self.setup_cookie_notices()
        if not self.attached:
            if not resume or self.config.get("chosen_window"):
                self.fit_window(resume)
            if (percent := int(self.config.get("zoom") or 100)) != 100 or self.kept and self.config.get("chosen_zoom"):
                self.zoom(percent)

    def apply_permissions(self):
        policy = self.config.get("permissions")
        asking = self.asks_downloads()
        if self.attached or policy not in PERMISSION_SETTINGS and not asking and not self.kept:
            return
        session = self._policy = self.context.new_cdp_session(self.page)
        identity = session.send("Target.getTargetInfo")["targetInfo"].get("browserContextId")
        self._owner = {"browserContextId": identity} if identity else {}
        if policy in PERMISSION_SETTINGS:
            setting = PERMISSION_SETTINGS["deny" if policy == "ask" and self.headless else policy]
            for name in ("geolocation", "notifications"):
                session.send("Browser.setPermission", {"permission": {"name": name}, "setting": setting, **self._owner})
        if asking or self.kept and self.config.get("downloads") == "block":
            session.send("Browser.setDownloadBehavior", {"behavior": "default" if asking else "deny", **self._owner})

    def asks_downloads(self):
        return self.config.get("downloads") == "ask" and not self.headless and not self.attached

    def _download(self, download):
        folder = self.config.get("download_folder")
        policy = self.config.get("downloads", "project")
        if not folder or self.expecting_download or self.attached or policy == "block" or self.asks_downloads():
            return
        folder, name = Path(folder), Path(download.suggested_filename or "dosya").name
        target, index = folder / name, 2
        while target.exists():
            target, index = folder / f"{Path(name).stem} ({index}){Path(name).suffix}", index + 1
        self.saving += 1
        try:
            folder.mkdir(parents=True, exist_ok=True)
            download.save_as(str(target))
        except Exception as exc:
            self.dialogs.append({"kind": "download", "message": str(exc)})
        finally:
            self.saving -= 1

    def download_to(self, locator, value, timeout):
        if self.config.get("downloads") == "block" and not self.attached:
            raise AutomationError(tr("Dosya indirme engelli. Ayarlar > Açılır istemler bölümünden izin ver."))
        self.expecting_download = True
        try:
            if self.asks_downloads():
                self._collect_download(locator, Path(value), timeout)
                return
            with self.active().expect_download(timeout=timeout * 1000) as event:
                locator.click(timeout=timeout * 1000)
            event.value.save_as(value)
        finally:
            self.expecting_download = False

    def _collect_download(self, locator, target, timeout):
        states = {}
        listener = self.context.new_cdp_session(self.active())
        listener.on("Browser.downloadProgress", lambda event: states.__setitem__(event["guid"], event["state"]))
        with tempfile.TemporaryDirectory(prefix="xtudio-indirme-", ignore_cleanup_errors=True) as folder:
            try:
                listener.send("Browser.setDownloadBehavior", {"behavior": "allowAndName", "downloadPath": folder,
                                                              "eventsEnabled": True, **self._owner})
                locator.click(timeout=timeout * 1000)
                deadline = time.monotonic() + timeout
                while "completed" not in states.values():
                    if "canceled" in states.values() or time.monotonic() > deadline:
                        raise AutomationError(tr("Dosya süresi içinde indirilemedi."))
                    self.active().wait_for_timeout(50)
                done = next(key for key, state in states.items() if state == "completed")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(folder) / done, target)
            finally:
                listener.detach()
                self._policy.send("Browser.setDownloadBehavior", {"behavior": "default", **self._owner})

    def finish_downloads(self, limit=10):
        if self.attached or not self.config.get("download_folder") or not self.page or self.page.is_closed():
            return
        self.page.wait_for_timeout(DOWNLOAD_GRACE)
        deadline = time.monotonic() + limit
        while self.saving and self.page and not self.page.is_closed() and time.monotonic() < deadline:
            self.page.wait_for_timeout(50)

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
            self.trail.watch(page)
            page.on("dialog", self._dialog)
            page.on("download", self._download)
            page.on("close", lambda _: self._wired.discard(page))
            if self.kept:
                self.dress(page)

    def dress(self, page):
        page.on("framenavigated", lambda frame: self.origins.add(origin(frame.url)))
        if scheme := self.config.get("color_scheme"):
            page.emulate_media(color_scheme=scheme)
        if self.config.get("ignore_https_errors"):
            self.context.new_cdp_session(page).send("Security.setIgnoreCertificateErrors", {"ignore": True})

    def _dialog(self, dialog):
        self.dialogs.append({"kind": dialog.type, "message": dialog.message})
        if self.dialog_policy == "ask" and not self.headless:
            return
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

    @property
    def pages(self):
        return [page for page in self.context.pages if page not in self.others or page is self.page]

    def release(self):
        if self.driver is None or not self.kept:
            self.close()
            return
        from playwright.sync_api import Error as PlaywrightError

        try:
            self.finish_downloads()
            self.state["origins"] = sorted(self.origins - {""})
            browser_host.write_state(self.config["keep_open"], self.state)
            if self.browser.is_connected():
                self.browser.new_browser_cdp_session().send("Browser.setDownloadBehavior", {"behavior": "default"})
        except PlaywrightError:
            pass
        finally:
            self.disconnect()

    def quit_kept(self):
        from playwright.sync_api import Error as PlaywrightError

        try:
            if self.browser and self.browser.is_connected():
                self.finish_downloads()
                self.browser.new_browser_cdp_session().send("Browser.close")
                deadline = time.monotonic() + 5
                while self.browser.is_connected() and time.monotonic() < deadline:
                    self.page.wait_for_timeout(50) if self.page and not self.page.is_closed() else time.sleep(.05)
        except PlaywrightError:
            pass
        finally:
            self.disconnect()
            browser_host.forget(self.config["keep_open"])

    def disconnect(self):
        self.driver.stop()
        self.driver = self.browser = self.context = self.page = self._policy = None
        self.kept = self.visiting = False
        self._wired.clear()

    def close(self):
        if self.driver is None:
            return
        if self.kept:
            self.quit_kept()
            return
        try:
            self.finish_downloads()
            if not self.attached and self.browser and self.browser.is_connected():
                for part in (self.context, self.browser):
                    if part:
                        self._shut(part)
        finally:
            self.driver.stop()
            self.driver = self.browser = self.context = self.page = None
            self._wired.clear()
            if self._temporary_profile:
                self._temporary_profile.cleanup()
                self._temporary_profile = None

    @staticmethod
    def _shut(part):
        from playwright.sync_api import Error as PlaywrightError

        try:
            part.close()
        except PlaywrightError as exc:
            if "has been closed" not in str(exc):
                raise

    def active(self):
        if self.driver is None:
            self.resume()
        if (self.page is None or self.page.is_closed()) and self.context:
            pages = self.pages
            self.page = pages[-1] if pages else None
        if self.page is None or self.page.is_closed():
            raise NoPage("No active page. Open a browser or switch to an available tab.")
        return self.page

    def navigate(self, url):
        if self.visiting and self.visit(url):
            return self.page.url
        self.active().goto(url, wait_until="domcontentloaded")
        return self.active().url

    def visit(self, url):
        self.visiting = False
        found = next((page for page in self.context.pages if plain_address(page.url) == plain_address(url)), None)
        if found or self.active().url not in BLANK_PAGES:
            self.others.add(self.page)
            self.page = found or self.context.new_page()
            self.others.discard(self.page)
            self.page.bring_to_front()
        return found is not None

    def open_target_page(self, url, *, timeout=None):
        from playwright.sync_api import Error as PlaywrightError

        parsed = urlparse(url)
        allowed = parsed.scheme in {"http", "https", "file"} or url == "about:blank"
        if not allowed or parsed.username or parsed.password or self.context is None:
            raise MissingTarget(tr("Nesnenin kayıtlı sayfası açılamıyor."))
        pages = self.context.pages
        if self.page in pages and self.page.url == url:
            return self.page
        matches = [page for page in pages if page.url == url]
        if len(matches) > 1:
            raise AmbiguousTarget(tr("Nesnenin kayıtlı sayfası birden fazla sekmede açık."))
        if matches:
            self.page = matches[0]
            return self.page
        page = self.context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=max(1, (self.timeout if timeout is None else timeout) * 1000))
        except PlaywrightError as exc:
            if not page.is_closed():
                page.close()
            raise MissingTarget(tr("Nesnenin kayıtlı sayfası açılamadı: {}", url)) from exc
        if page.url.rstrip("/") != url.rstrip("/"):
            page.close()
            raise MissingTarget(tr("Nesnenin kayıtlı adresi başka bir sayfaya yönlendi: {}", url))
        self.page = page
        return page

    def follow_page(self, url, limit):
        page, wanted = self.active(), url.split("#")[0]
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            self.checkpoint()
            current = page.url.split("#")[0]
            if current == wanted or current != self.departure and current.split("?")[0] == wanted.split("?")[0]:
                page.wait_for_load_state("domcontentloaded")
                return page.url
            page.wait_for_timeout(40)
        return ""

    def await_page(self, index, limit):
        deadline = time.monotonic() + limit
        while len(self.pages) <= index and time.monotonic() < deadline:
            self.checkpoint()
            self.active().wait_for_timeout(40)

    def recorded_page(self, index=None, url="", follow=False, timeout=10):
        if index is None and self.context is not None:
            index = self.pages.index(self.active())
        if self.context is None or type(index) is not int or index < 0:
            raise AutomationError(tr("Kayıtlı sekmeye geçmek için tarayıcıyı aç."))
        if follow and url and index == len(self.pages):
            self.await_page(index, min(POPUP_WAIT, timeout))
        pages = self.pages
        if index == len(pages) and url:
            return self.tab("open", url=url)
        if not 0 <= index < len(pages):
            raise MissingTarget(tr("Kayıtlı sekme bulunamadı: {}", index + 1))
        self.show_page(pages[index])
        if follow and url and (reached := self.follow_page(url, max(min(3, timeout), timeout - FOLLOW_REST))):
            return reached
        return self.navigate(url) if url and self.page.url != url else self.page.url

    def scroll_to(self, point):
        self.active().evaluate(SCROLL_WHEN_READY, [point, SCROLL_WAIT])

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

    def show_page(self, page):
        if self.page is not page:
            self.left = self.page
        self.page = page
        page.bring_to_front()
        return page.url

    def find_tab(self, match):
        page = self.page
        pages = [item for item in self.context.pages if not item.is_closed()]
        others = [item for item in pages if item is not page]
        if match == "last":
            return pages[-1] if pages and pages[-1] is not page else None
        if match == "first":
            return pages[0] if pages else None
        if match == "previous":
            return self.left if self.left in others else others[-1] if others else None
        wanted = str(match).casefold()
        return next((item for item in (*others, *pages) if wanted in item.url.casefold() or wanted in item.title().casefold()), None)

    def switch_to(self, match):
        waiter, deadline = self.active(), time.monotonic() + (TAB_WAIT if match in TAB_WORDS else self.timeout)
        while (found := self.find_tab(match)) is None and time.monotonic() < deadline:
            self.checkpoint()
            waiter.wait_for_timeout(50)
        if found is None and match == "last":
            return self.active().url
        if found is None:
            raise MissingTarget(tr("Açık sekmelerde bulunamadı: {}", tr("Önceki sekme") if match in TAB_WORDS else match))
        self.show_page(found)
        found.wait_for_load_state("domcontentloaded")
        return found.url

    def open_in_tab(self, locator, timeout):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        page = self.active()
        try:
            with self.context.expect_page(timeout=min(timeout, TAB_WAIT) * 1000) as opened:
                locator.click(modifiers=["ControlOrMeta"], timeout=timeout * 1000)
            fresh = opened.value
        except PlaywrightTimeout as exc:
            address = locator.evaluate("el => (el.closest('a[href]') || el.querySelector('a[href]'))?.href || ''") if page.url else ""
            if not address:
                raise AutomationError(tr("Bu öğe yeni sekmede açılmıyor. Bağlantısı olan bir öğe seç.")) from exc
            fresh = self.context.new_page()
            fresh.goto(address, wait_until="domcontentloaded")
        self.show_page(fresh)
        fresh.wait_for_load_state("domcontentloaded")
        return fresh.url

    def tab(self, operation="list", index=0, url=None, match=None):
        self.active() if self.context is None else None
        if operation == "open":
            self.show_page(self.context.new_page())
            return self.navigate(url) if url else self.page.url
        if operation == "list":
            return [page.url for page in self.pages]
        if operation == "switch" and match:
            return self.switch_to(match)
        if operation == "switch":
            pages = self.pages
            if not 0 <= index < len(pages):
                raise AutomationError(f"Tab index {index} is out of range.")
            return self.show_page(pages[index])
        if operation == "close":
            closing = self.active()
            following = self.find_tab("previous")
            closing.close()
            self.page = None
            return self.show_page(following) if following else None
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
            raise AutomationError(tr("Yakınlaştırma yüzde 25 ile 500 arasında olmalı."))
        self.active().evaluate(f"({_ZOOM})({percent})")
        self.context.add_init_script(f"({_ZOOM})({percent})")

    def window(self, state="fullscreen"):
        if state not in WINDOW_STATES:
            raise AutomationError(tr("Tarayıcı penceresi için geçersiz durum: {}", state))
        page = self.active()
        if self.headless:
            return state
        session = self.context.new_cdp_session(page)
        try:
            found = session.send("Browser.getWindowForTarget")
            number, present = found["windowId"], found["bounds"].get("windowState")
            for wanted in dict.fromkeys(("normal", state)) if present != state else ():
                session.send("Browser.setWindowBounds", {"windowId": number, "bounds": {"windowState": wanted}})
        finally:
            session.detach()
        return state

    def fit_window(self, resume):
        size = self.config.get("size")
        if size in WINDOW_STATES:
            self.window(size)
        elif self.kept:
            self.window("normal")
            if resume and not self.headless and (bounds := self.place().get("window_bounds")):
                page = self.active()
                session = self.context.new_cdp_session(page)
                try:
                    number = session.send("Browser.getWindowForTarget")["windowId"]
                    session.send("Browser.setWindowBounds", {"windowId": number, "bounds": dict(zip(("left", "top", "width", "height"), bounds))})
                finally:
                    session.detach()

    def press(self, keys):
        self.active().keyboard.press(page_keys(keys))

    def page_text(self):
        return self.active().evaluate("() => document.body ? document.body.innerText : ''")

    def screenshot(self, path, full_page=False):
        self.active().screenshot(path=str(path), full_page=full_page)

    def storage(self, area, operation="read", key=None, value=None):
        if area == "cookies":
            if operation == "read":
                return self.context.cookies()
            if operation == "write":
                return self.context.add_cookies(value)
            if operation == "clear":
                return self.context.clear_cookies()
        if area not in {"local", "session"} or operation not in {"read", "write", "clear"}:
            raise AutomationError("Unknown browser storage operation.")
        if operation == "write" and not key:
            raise AutomationError(tr("Saklanacak değer için bir anahtar yaz."))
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
            role = scope.get_by_role(value, include_hidden=bool(spec.get("unseen")), **options)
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
        locator = self._present(locator, deadline)
        return locator.bounding_box(timeout=max(1, (deadline - time.monotonic()) * 1000))

    def _outline(self, locator, duration):
        locator.evaluate(_OUTLINE, [duration, marker.color()], timeout=min(1200, self.timeout * 1000))

    def _present(self, locator, deadline):
        """Use the same DOM element for scrolling, outlining and performing an action."""
        duration = round(marker.seconds() * 1000)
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
        self.touched = bound, self.active().url
        self._outline(bound, duration)
        if remaining() >= 90:
            # Let the browser paint the outline before a click can navigate away.
            self.active().wait_for_timeout(85)
        return bound if bound.count() else locator

    @staticmethod
    def _matches_evidence(spec, locator):
        if not isinstance(spec, dict) or not spec.get("fragile"):
            return True
        return locator.evaluate(_PROOF, spec, timeout=750)

    def _moved(self, specs):
        for spec in specs:
            if not isinstance(spec, dict) or not spec.get("fragile"):
                continue
            linked = len(spec.get("expectedPath") or "") > 1
            if not linked and not (self.pointed and spec.get("expectedAlone")):
                continue
            for scope in filter(None, (container_of(spec), "body")):
                found = self.locator({"kind": "css", "value": f"{scope} {spec['expectedTag']}", "frames": spec.get("frames", [])})
                alike = found.evaluate_all(_ALIKE, spec)
                if len(alike) == 1 or alike and linked and found.evaluate_all(SAME_ADDRESS, alike):
                    self.healed, moved = True, found.nth(alike[0])
                    place = moved.evaluate(_ADDRESS)
                    self.moved = {**spec, "kind": "css", "value": place} if place else None
                    return moved
        return None

    def _shown(self, specs, locator=None):
        from playwright.sync_api import Error as PlaywrightError

        try:
            locator = locator or self._look(specs, 0)
            return locator if locator.is_visible() else None
        except (MissingTarget, AmbiguousTarget, PlaywrightError):
            return None

    def _waits_for(self, specs, seconds):
        deadline = time.monotonic() + seconds
        while not (locator := self._shown(specs)) and time.monotonic() < deadline:
            self.checkpoint()
            self.active().wait_for_timeout(40)
        return locator

    def _reveal(self, specs, locator, deadline):
        from playwright.sync_api import Error as PlaywrightError

        for stop in self.reach:
            if time.monotonic() >= deadline:
                return None
            try:
                self._look(stop, STOP_WAIT).hover(timeout=round(POPUP_TIME * 1000))
            except (MissingTarget, AmbiguousTarget, PlaywrightError):
                continue
            if found := self._waits_for(specs, STOP_WAIT):
                return found
        if self.reach and (found := self._waits_for(specs, POPUP_TIME)):
            return found
        tried = []
        for _ in range(REVEAL_STEPS if locator is not None else 0):
            if time.monotonic() >= deadline:
                break
            try:
                holder = locator.evaluate_handle(_HOLDER, tried, timeout=round(POPUP_TIME * 1000)).as_element()
                if holder is None:
                    break
                tried.append(holder)
                holder.hover(timeout=round(POPUP_TIME * 1000))
            except PlaywrightError:
                continue
            if found := self._waits_for(specs, POPUP_TIME):
                return found
        return None

    def _unseen(self, specs):
        for spec in specs:
            if isinstance(spec, dict) and spec.get("kind") == "role":
                locator = self.locator({**spec, "unseen": True})
                if locator.count() == 1:
                    return locator
        return None

    def _reachable(self, specs, timeout):
        deadline, left = time.monotonic() + timeout, lambda: max(0, deadline - time.monotonic())
        for _ in range(REVEAL_TRIES):
            try:
                locator = self._locate(specs, min(left(), REVEAL_AFTER))
                if found := self._shown(specs, locator) or self._waits_for(specs, min(left(), REVEAL_AFTER)):
                    return found
            except (MissingTarget, AmbiguousTarget) as problem:
                locator = None if isinstance(problem, AmbiguousTarget) else self._unseen(specs)
                if not left():
                    raise
                if isinstance(problem, AmbiguousTarget) or locator is None and not self.reach:
                    break
            if not left():
                break
            if found := self._reveal(specs, locator, deadline):
                self.touched = found, self.active().url
                return found
        return self._locate(specs, left())

    def _locate(self, specs, timeout):
        self.touched, self.sought, self.healed, self.moved = None, (specs, self.spot), False, None
        locator = self._search(specs, timeout)
        self.touched = locator, self.active().url
        return locator

    def _search(self, specs, timeout):
        from playwright.sync_api import Error as PlaywrightError

        deadline = time.monotonic() + timeout
        while True:
            try:
                return self._look(specs, max(0, deadline - time.monotonic()))
            except PlaywrightError as exc:
                if not any(sign in str(exc) for sign in SHIFTING) or time.monotonic() >= deadline:
                    raise
                self.checkpoint()
                time.sleep(.1)

    def _look(self, specs, timeout):
        alternatives = [self.locator(spec) for spec in specs]
        if not alternatives:
            raise MissingTarget("No locator is available.")
        deadline = time.monotonic() + timeout
        while True:
            self.checkpoint()
            crowded = []
            for spec, locator in zip(specs, alternatives):
                count = locator.count()
                if count > 1:
                    crowded.append((count, spec, locator))
                elif count == 1 and self._matches_evidence(spec, locator):
                    return locator
            for _, spec, locator in crowded:
                shown = locator.filter(visible=True)
                if shown.count() == 1 and self._matches_evidence(spec, shown):
                    return shown
                if isinstance(spec, dict) and (spec.get("expectedText") or spec.get("expectedName")):
                    alike = locator.evaluate_all(_ALIKE, spec)
                    if len(alike) == 1:
                        return locator.nth(alike[0])
            if crowded and time.monotonic() >= min(deadline, deadline - timeout + SETTLE):
                if moved := self._moved(specs):
                    return moved
                raise AmbiguousTarget(f"Locator matched {crowded[0][0]} elements: {crowded[0][2]}")
            if not crowded and time.monotonic() >= min(deadline, deadline - timeout + HEAL) and (moved := self._moved(specs)):
                return moved
            delay = deadline - time.monotonic()
            if delay <= 0:
                break
            time.sleep(min(0.08, delay))
        raise MissingTarget(f"Missing web target: {specs[0]}")

    def wait_change(self, deadline):
        while self.trail.silent(self):
            self.checkpoint()
            if time.monotonic() >= deadline:
                raise AutomationError(tr("Tıklamadan sonra sayfada bir değişiklik olmadı."))
            self.active().wait_for_timeout(80)

    def perform(self, operation, specs, *, value=None, timeout=None, highlight=None, **options):
        if highlight is None:
            highlight = self.config.get("highlight", False)
        timeout = self.timeout if timeout is None else timeout
        started = time.monotonic()
        deadline = started + timeout
        if operation in DEPARTING and self.context is not None:
            self.departure = self.active().url.split("#")[0]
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
        self.pointed = operation in POINTED
        try:
            locator = (self._reachable if self.pointed else self._locate)(specs, timeout)
        finally:
            self.pointed = False
        if highlight and (locator.is_visible() or operation in {
            "click", "double_click", "right_click", "write", "append", "clear", "select", "check",
            "uncheck", "press", "focus", "drag", "drag_by", "hover", "download", "wait_visible",
        }):
            locator = self._present(locator, deadline)
        if operation in CLICKS:
            self.trail.listen(self, locator)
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
        if operation in CLICKS:
            if options.get("must_change"):
                self.wait_change(deadline)
        elif operation in simple:
            pass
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
            result = locator.press(page_keys(value), **delay)
        elif operation == "read_attribute":
            result = locator.get_attribute(str(value), **delay)
        elif operation == "read_css":
            result = locator.evaluate("(el, key) => getComputedStyle(el).getPropertyValue(key)", str(value), **delay)
        elif operation == "read_color":
            if value not in {None, "color", "background-color"}:
                raise ValueError(tr("Renk alanı olarak yazı veya arka plan seç."))
            result = locator.evaluate(_READ_COLOR, value or "color", **delay)
        elif operation == "info":
            result = locator.evaluate(_INFO, **delay)
        elif operation == "media_seek":
            seconds = float(options["seconds"])
            if seconds < 0:
                raise ValueError(tr("Saniye sıfır veya daha büyük olmalıdır."))
            result = locator.evaluate(_SEEK, seconds, **delay)
        elif operation == "media_volume":
            percent = float(options["percent"])
            if not 0 <= percent <= 100:
                raise ValueError(tr("Ses düzeyi 0 ile 100 arasında olmalıdır."))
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
                    raise AutomationError(tr("Bu özel seçim alanı seçenek listesini erişilebilir olarak bağlamıyor."))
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
                    raise MissingTarget(tr("Seçenek benzersiz bulunamadı: {}", value))
                spec = dict(specs[0]) if isinstance(specs[0], dict) else {}
                child = self.locator({"kind":"css", "value":f"[id={json.dumps(related)}]",
                                      "frames":spec.get("frames", [])}).get_by_role("option")
                choice = child.nth(int(value)) if by == "index" else (
                    child.and_(self.locator({"kind":"css", "value":f"[data-value={json.dumps(str(value))}]",
                                            "frames":spec.get("frames", [])})) if by == "value"
                    else self.locator({"kind":"role", "value":"option", "name":str(value),
                                       "scope":f"[id={json.dumps(related)}]", "frames":spec.get("frames", [])}))
                if choice.count() != 1:
                    raise AmbiguousTarget(tr("Seçenek benzersiz bulunamadı: {}", value))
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
            self.download_to(locator, value, remaining)
            result = value
        elif operation == "open_tab":
            result = self.open_in_tab(locator, remaining)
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
