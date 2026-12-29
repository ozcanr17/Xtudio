import base64
import json
import math
import os
import re
import shutil
import tempfile
import time
import uuid
from functools import partial
from pathlib import Path
from urllib.parse import urlparse, urlsplit

from app.browser.browser_targets import available, page_size, placement
from . import browser_host, highlight as marker
from .awaiting import CHANGE, FILE, READY
from .aim import container_of
from .geometry import offset
from .hush import owner_of
from .kin import LOOK, OTHER, marks_of, named, names_of, other_language, same_place, strayed
from .keys import lone_letter, page_keys, unknown_keys
from .errors import AmbiguousTarget, AssertionFailure, ComputerError, Mismatch, MissingTarget, NoPage, shifting, StepError, StillThere, TargetError
from .fields import fitting, kept, refused
from .listing import click_list, is_list, painted_box, read_list
from .shapes import with_shapes
from .passwords import Sealed
from .screen_text import folded
from .trail import Trail
from .wording import counted, opened, worded
from app.language import tr

LOCATOR_KEYS = {"css", "xpath", "role", "testid", "label", "text", "id", "name", "placeholder"}
TARGET_MARKER = "data-rpa-studio-target"
PHONE_WIDTH = 600
TAB_WAIT, FOLLOW_REST = 4, 7
TAB_WORDS = {"last", "first", "previous"}
DOWNLOAD_GRACE, DOWNLOAD_ANSWER, DOWNLOAD_LIMIT, STEADY_LIMIT, SMALLEST_VIEW, LAST_TRY = 250, 10, 120, 5, 50, .6
FIELD = """el => ({kind: el instanceof HTMLInputElement ? el.type : el instanceof HTMLTextAreaElement ? 'textarea' : 'other',
    value: el.value ?? el.innerText ?? '', known: 'value' in el || el.isContentEditable})"""
DEPARTING = {"click", "list_click", "set_open", "click_row", "double_click", "press", "write", "select", "check", "uncheck"}
PERMISSION_SETTINGS = {"allow": "granted", "deny": "denied", "ask": "prompt"}
BROWSER_CHANNELS = {"chrome", "chrome-beta", "chrome-dev", "msedge", "msedge-beta", "msedge-dev", "chromium"}
COOKIE_NOTICES, QUIET_PAGE, PASSWORD_GUARD = (Path(__file__).with_name(name) for name in ("cookie_notices.js", "quiet_page.js", "password_guard.js"))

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
    const bare = value => String(value ?? '').replace(/\d+(?:[.,:]\d+)*/g, '#');
    const same = (found, wanted) => proof.loose ? bare(found) === bare(wanted) : found === wanted;
    return (!proof.expectedTag || el.localName === proof.expectedTag) &&
        (!under || String(above?.textContent || '').trim().replace(/\s+/g, ' ') === under.title) &&
        (!proof.expectedText || same(text, proof.expectedText)) &&
        (!proof.expectedName || same(el.getAttribute('aria-label') || el.getAttribute('name'), proof.expectedName)) &&
        Object.entries(proof.expectedAttributes || {}).every(([key, value]) => same(el.getAttribute(key), value)) &&
        (proof.expectedClasses || []).every(name => el.classList.contains(name)) &&
        (!proof.expectedLabel || labels === proof.expectedLabel) &&
        (!proof.expectedPath || url && url.pathname + url.hash === proof.expectedPath);
}"""
_ALIKE = f"(els, proof) => els.flatMap((el, index) => el.getClientRects().length && ({_PROOF})(el, proof) ? [index] : [])"
_RECOUNTED = f"""(els, proof) => {{
    const limit = (proof.expectedText || '').length * 4 + 200;
    const alike = els.filter(el => el.textContent.length < limit && el.getClientRects().length && ({_PROOF})(el, proof));
    return alike.filter(el => !alike.some(other => other !== el && el.contains(other))).map(el => els.indexOf(el));
}}"""
_CAPTION = "el => (el.getAttribute('aria-label') || el.innerText || el.value || el.title || '').trim().replace(/\\s+/g, ' ').slice(0, 160)"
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
_OPEN = """el => {
    for (const name of ['aria-expanded', 'aria-pressed', 'aria-checked']) {
        const value = el.getAttribute(name);
        if (value === 'true' || value === 'false') return value === 'true';
    }
    return el.localName === 'summary' && el.parentElement?.localName === 'details' ? el.parentElement.open : null;
}"""
CLICKS = {"click", "double_click", "right_click", "middle_click"}
ROWS = "tbody tr, table > tr:has(> td), [role=row]:has([role=gridcell], [role=cell])"
CELLS = "td, [role=gridcell], [role=cell]"
CONTROLS = "a[href], button, input, select, summary, [role=button], [role=link], [role=checkbox], [role=switch], [onclick]"
ROW_PLACE = """(el, [rowsAre, cellsAre, controlsAre, row, column, part]) => {
    const plain = text => String(text ?? '').trim().replace(/\\s+/g, ' ').toLocaleLowerCase('tr');
    const said = node => plain(node.innerText || node.textContent);
    const named = node => [said(node), ...['aria-label','title','value','alt'].map(key => plain(node.getAttribute(key))),
        ...Array.from(node.querySelectorAll('img[alt]'), image => plain(image.alt))].filter(Boolean);
    const turn = (value, total) => /^\\d+$/.test(String(value).trim()) && Number(value) < total ? Number(value) : -1;
    const closest = (nodes, wanted, read) => {
        const same = nodes.filter(node => read(node).includes(wanted));
        return same.length ? same : nodes.filter(node => read(node).some(text => text.includes(wanted)));
    };
    const rows = Array.from(el.querySelectorAll(rowsAre));
    let at = turn(row, rows.length);
    if (at < 0) {
        const found = closest(rows, plain(row), node => Array.from(node.querySelectorAll(cellsAre + ',th'), said));
        if (found.length !== 1) return {missing:'row', count:found.length};
        at = rows.indexOf(found[0]);
    }
    const cells = Array.from(rows[at].querySelectorAll(cellsAre));
    const heads = Array.from(el.querySelectorAll('thead th, thead td, [role=columnheader]'));
    const top = heads.length ? heads : Array.from(el.querySelector('tr:has(th):not(:has(td))')?.children || []);
    const under = wanted => {
        const found = closest(top, plain(wanted), node => [said(node)]);
        if (found.length !== 1) return {count:found.length, cell:-1};
        const place = found[0].cellIndex ?? top.indexOf(found[0]);
        return {count:1, cell:cells.findIndex((cell, index) => (cell.cellIndex ?? index) === place)};
    };
    if (part === null) {
        const place = turn(column, cells.length);
        if (place >= 0) return {row:at, cell:place};
        const found = under(column);
        return found.cell < 0 ? {missing:'column', count:found.count} : {row:at, cell:found.cell};
    }
    if (!plain(part)) return {row:at};
    const controls = Array.from(rows[at].querySelectorAll(controlsAre));
    const found = closest(controls, plain(part), named);
    if (found.length === 1) return {row:at, control:controls.indexOf(found[0])};
    if (found.length) return {missing:'part', count:found.length};
    const wide = under(part), cell = cells[wide.cell] || closest(cells, plain(part), node => [said(node)])[0];
    if (!cell) return {missing:'part', count:0};
    const own = controls.filter(node => cell.contains(node));
    return own.length === 1 ? {row:at, control:controls.indexOf(own[0])} : {row:at, cell:cells.indexOf(cell)};
}"""
FOOTING = """el => {
    if (!(el instanceof SVGGeometryElement) && !(el instanceof SVGGElement)) return null;
    el.scrollIntoViewIfNeeded?.();
    const box = el.getBoundingClientRect(), root = el.getRootNode(), steps = 12;
    const owns = (x, y) => { const hit = root.elementFromPoint(box.left + x, box.top + y); return hit === el || el.contains(hit); };
    if (owns(box.width / 2, box.height / 2)) return null;
    let best = null;
    for (let row = 0; row <= steps; row++) for (let column = 0; column <= steps; column++) {
        const x = box.width * column / steps, y = box.height * row / steps, away = Math.hypot(x - box.width / 2, y - box.height / 2);
        const room = [[-2, 0], [2, 0], [0, -2], [0, 2], [0, 0]].filter(([dx, dy]) => owns(x + dx, y + dy)).length;
        if (room && owns(x, y) && (!best || room > best.room || room === best.room && away < best.away)) best = {x, y, room, away};
    }
    return best && {x:best.x, y:best.y};
}"""
STILL = "el => el.ownerDocument.defaultView.addEventListener('mousedown', event => { if (event.button === 1) event.preventDefault(); }, {once: true})"
TURNS = {"down": (0, 1), "up": (0, -1), "right": (1, 0), "left": (-1, 0)}
WHEEL_STEP, NOTICE_MOVE = 100, 250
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
PLACE = """(el, value) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, value);
    el.dispatchEvent(new Event('input', {bubbles:true}));
    el.dispatchEvent(new Event('change', {bubbles:true}));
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
WINDOW_STATES = {"fullscreen", "maximized", "normal"}
DEFAULT_WINDOW = 1296, 816
ATTACH_LIMIT, SETTLE, HEAL = 60, 2, 1
REVEAL_AFTER, REVEAL_TRIES, REVEAL_STEPS, STOP_WAIT, POPUP_TIME = 1.2, 2, 6, .3, .6
POINTED = {"click", "double_click", "right_click", "middle_click", "hold", "hover", "write", "append", "clear", "select", "check", "uncheck", "press", "focus", "download", "open_tab", "drag_by"}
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
        self.lenient, self.stateful, self.renamed, self.recounted = True, False, None, set()
        self.checkpoint = checkpoint
        self.driver = self.browser = self.context = self.page = None
        self.dialog_policy = self.config.get("dialogs", "dismiss")
        self.attached = self.kept = self.visiting = self.retired = False
        self.origins, self.others, self.base, self.channel = set(), set(), None, ""
        self.expecting_download = False
        self.saving, self.claimed, self.lost = 0, set(), []
        self.processes, self.heard, self.door = [], 0, {}
        self.tell = self.waits = lambda message: None
        self.departure = ""
        self.walks, self.paints = {}, {}
        self.filming, self.frames = False, {}
        self._policy = None
        self._owner = {}
        self.dialog_note = ""
        self.dialog_reply = None
        self.dialogs = []
        self._wired = set()
        self._temporary_profile = self.hushing = None
        self.scripts = []
        self.left = self.steered = None
        self.forget_aim()

    def forget_aim(self):
        self.touched = self.sought = self.spot = self.look = None
        self.reach, self.pointed = [], False

    def open(self, browser=None, *, endpoint=None, profile=None, executable=None, offline=None,
             window_bounds=None, maximized=False):
        if self.driver is not None:
            raise StepError("A browser session is already open.")
        from playwright.sync_api import sync_playwright

        self.retired = False
        channel = self.config.get("chosen_browser") or browser or self.config.get("browser", "chrome")
        if channel not in BROWSER_CHANNELS:
            raise StepError(f"Unknown browser channel: {channel}")
        channel = self.channel = channel if executable else available(channel)
        connect = self.config.get("connect", "own")
        if not endpoint and not profile and not self.headless and connect != "own":
            endpoint = self.config.get("endpoint") if connect == "address" else browser_host.user_endpoint(channel, self.config.get("open_folder"), self.checkpoint)
            if not endpoint:
                raise StepError(browser_host.not_allowed(channel))
        if self.config.get("keep_open") and not (endpoint or profile or executable) and not self.phone():
            return self.open_kept(channel, offline)
        if not endpoint and not profile and self.config.get("kept_profile"):
            profile = Path(self.config["kept_profile"]) / channel
        if endpoint and urlparse(endpoint).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ComputerError("Use a local CDP endpoint for an explicitly prepared test profile.")
        self.driver = sync_playwright().start()
        try:
            options = {"headless": self.headless, "chromium_sandbox": True, "args": ["--disable-background-networking", *browser_host.QUIET]}
            if self.headless and self.config.get("audible"):
                options["ignore_default_args"] = ["--mute-audio"]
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
            else:
                options["channel"] = channel
            if endpoint:
                self.attach(endpoint, ATTACH_LIMIT)
                self.visiting = True
                if self.config.get("quiet_prompts") and not self.headless:
                    self.hushing = browser_host.hush(browser_host.open_address(channel) if connect == "running" else endpoint)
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
                raise ComputerError(tr("Saklanan tarayıcı oturumu başka bir pencerede açık. O tarayıcı penceresini kapatıp yeniden dene.")) from exc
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
            raise ComputerError(tr("Açık tarayıcıya bağlanılamadı. Tarayıcının açık olduğunu ve bağlantı iznini verdiğini kontrol et.")) from exc
        if not self.browser.contexts:
            raise ComputerError("The CDP connection has no test context.")
        self.context = self.browser.contexts[0]

    def open_kept(self, channel, offline=None, resume=False):
        from playwright.sync_api import sync_playwright

        folder, place = Path(self.config["keep_open"]), self.place()
        lasting = self.config.get("kept_profile")
        denied = self.config.get("permissions", "deny") == "deny"
        arguments = [*self.window_arguments(place), *(["--headless=new"] if self.headless else []), *(["--deny-permission-prompts"] if denied else [])]
        if locale := self.config.get("locale"):
            arguments.extend((f"--lang={locale}", f"--accept-lang={locale}"))
        quiet = self.config.get("quiet_prompts", False)
        signature = [channel, bool(lasting), quiet, browser_host.VERSION, *arguments]
        former = browser_host.running(folder)
        if former and not resume and former.get("signature") != signature:
            self.attach_and_quit(former, folder)
            former = {}
        if former:
            endpoint, profile = former["endpoint"], former["profile"]
        else:
            browser_host.clear_profiles(folder)
            profile = Path(lasting) / channel if lasting else browser_host.fresh_profile(folder)
            self.write_preferences(profile / "Default" / "Preferences", quiet, self.asks_downloads(), denied)
            endpoint = browser_host.launch(channel, profile, [*arguments, *(["--disable-translate"] if quiet else [])])
        self.origins = set(former.get("origins") or ())
        self.state = {"profile": str(profile), "channel": channel, "signature": former["signature"] if former else signature}
        browser_host.write_state(folder, self.state)
        self.driver = sync_playwright().start()
        try:
            self.attach(endpoint)
            self.kept = True
            if former and not resume and not self.config.get("carry_on"):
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
        self.page = page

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
        if self.driver is None and not self.retired and not self.headless and self.config.get("connect", "own") != "own":
            self.open()
            return True
        if self.driver is not None or self.retired or not folder or not (former := browser_host.running(folder)):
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
        content.setdefault("signin", {}).update(allowed=False, allowed_on_next_startup=False)
        content.setdefault("sync", {})["requested"] = False
        content.setdefault("profile", {}).update(exit_type="Normal", exited_cleanly=True)
        if quiet:
            content.update(credentials_enable_service=False, credentials_enable_autosignin=False)
            content.setdefault("translate", {})["enabled"] = False
            content.setdefault("browser", {}).update(has_seen_welcome_page=True, show_hub_apps_tower=False)
            content.update(edge_shopping_assistant_enabled=False)
            content.setdefault("autofill", {}).update(profile_enabled=False, credit_card_enabled=False)
            profile = content["profile"]
            profile.update(password_manager_enabled=False, password_manager_leak_detection=False)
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
        self.base = self.former_tab() if self.attached and self.config.get("one_tab") else None
        self.page = self.base or self.front() if self.attached or self.kept else self.context.pages[0] if self.context.pages else self.context.new_page()
        self.others = {page for page in self.context.pages if page is not self.page} if self.attached else set()
        for page in self.context.pages:
            self._wire(page)
        self.processes = self._own_processes()
        self.apply_permissions()
        self.setup_page_scripts()
        if not self.attached:
            if not resume or self.config.get("chosen_window"):
                self.fit_window(resume)
            if (percent := int(self.config.get("zoom") or 100)) != 100 or self.kept and self.config.get("chosen_zoom"):
                self.zoom(percent)

    def _own_processes(self):
        from playwright.sync_api import Error as PlaywrightError

        if self.driver is None:
            return []
        found = [getattr(getattr(self.driver._impl_obj._connection, "_transport", None), "_proc", None)]
        found = [process.pid for process in found if process]
        if self.attached or not self.browser:
            return found
        try:
            session = self.browser.new_browser_cdp_session()
            listed = session.send("SystemInfo.getProcessInfo")["processInfo"]
            session.detach()
            return [*(item["id"] for item in listed if item["type"] == "browser"), *found]
        except PlaywrightError:
            return found

    def owners(self):
        found = list(self.processes)
        if self.visiting:
            address = browser_host.open_address(self.channel) if self.config.get("connect") == "running" else self.config.get("endpoint")
            if address and address not in self.door:
                self.door[address] = owner_of(urlsplit(address).port)
            found.append(self.door.get(address))
        return [owner for owner in found if owner]

    def break_free(self):
        for process in self.processes:
            browser_host.end(process)

    def pulse(self, seconds=.001):
        from playwright.sync_api import Error as PlaywrightError

        pages = [self.page, *self.context.pages] if self.context else []
        page = next((page for page in pages if page and not page.is_closed()), None)
        if page is None:
            return False
        try:
            page.wait_for_timeout(max(1, seconds * 1000))
        except PlaywrightError:
            return False
        return True

    def now(self):
        page = self.active()
        self.pulse()
        return page

    def steady(self, read, limit=STEADY_LIMIT):
        from playwright.sync_api import Error as PlaywrightError

        deadline = time.monotonic() + limit
        while True:
            try:
                return read(self.active())
            except PlaywrightError as exc:
                if not shifting(exc) or time.monotonic() >= deadline:
                    raise
            self.checkpoint()
            self.pulse(.05)

    def blank(self):
        return self.page is None or self.page.is_closed() or self.page.url in BLANK_PAGES

    def apply_permissions(self):
        policy = self.config.get("permissions")
        asking = self.asks_downloads()
        if self.attached or policy not in PERMISSION_SETTINGS and not asking and not self.kept:
            return
        session = self._policy = self.context.new_cdp_session(self.page)
        identity = session.send("Target.getTargetInfo")["targetInfo"].get("browserContextId")
        self._owner = {"browserContextId": identity} if identity in self.separate_contexts() else {}
        if policy in PERMISSION_SETTINGS:
            setting = PERMISSION_SETTINGS["deny" if policy == "ask" and self.headless else policy]
            for name in ("geolocation", "notifications"):
                session.send("Browser.setPermission", {"permission": {"name": name}, "setting": setting, **self._owner})
        if asking or self.kept and self.config.get("downloads") == "block":
            session.send("Browser.setDownloadBehavior", {"behavior": "default" if asking else "deny", **self._owner})

    def separate_contexts(self):
        if not self.context.browser:
            return []
        session = self.context.browser.new_browser_cdp_session()
        try:
            return session.send("Target.getBrowserContexts")["browserContextIds"]
        finally:
            session.detach()

    def asks_downloads(self):
        return self.config.get("downloads") == "ask" and not self.headless and not self.attached

    def keeps_downloads(self):
        return bool(self.config.get("download_folder")) and not self.attached and self.config.get("downloads", "project") != "block" and not self.asks_downloads()

    def _download(self, download):
        folder = self.config.get("download_folder")
        if self.expecting_download or not self.keeps_downloads():
            return
        self.trail.landed()
        folder, name = Path(folder), Path(download.suggested_filename or "dosya").name
        target, index = folder / name, 2
        while target.exists() or target in self.claimed:
            target, index = folder / f"{Path(name).stem} ({index}){Path(name).suffix}", index + 1
        self.claimed.add(target)
        self.saving += 1
        try:
            folder.mkdir(parents=True, exist_ok=True)
            download.save_as(str(target))
        except Exception:
            self.lost.append(name)
        finally:
            self.saving -= 1

    def download_to(self, locator, value, timeout):
        if self.config.get("downloads") == "block" and not self.attached:
            raise StepError(tr("Dosya indirme engelli. Ayarlar > Açılır istemler bölümünden izin ver."))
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
                        raise TargetError(tr("Dosya süresi içinde indirilemedi."))
                    self.active().wait_for_timeout(50)
                done = next(key for key, state in states.items() if state == "completed")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(folder) / done, target)
            finally:
                listener.detach()
                self._policy.send("Browser.setDownloadBehavior", {"behavior": "default", **self._owner})

    def finish_downloads(self, checkpoint=lambda: None):
        if self.attached or not self.config.get("download_folder") or not self.page or self.page.is_closed():
            return
        self.pulse(DOWNLOAD_GRACE / 1000)
        answer = time.monotonic() + DOWNLOAD_ANSWER
        if self.saving or self.trail.awaited():
            self.waits(FILE)
        if self.trail.awaited():
            while self.trail.awaited() and time.monotonic() < answer:
                checkpoint()
                if not self.pulse(.05):
                    break
            self.pulse(DOWNLOAD_GRACE / 1000)
        if self.trail.files:
            self.trail.files = 0
            self.tell(tr("İndirme bağlantısına tıklandı ama dosya gelmedi."))
        limit = float(self.config.get("download_wait") or DOWNLOAD_LIMIT)
        deadline = time.monotonic() + limit
        while self.saving:
            checkpoint()
            if time.monotonic() >= deadline:
                raise TargetError(tr("{} dosyanın indirilmesi {} saniyede bitmedi, dosya kaydedilmedi.", self.saving, f"{limit:g}"))
            if not self.pulse(.05):
                break
        lost, self.lost = self.lost, []
        if lost:
            raise TargetError(tr("Dosya indirilemedi: {}", ", ".join(lost)))

    def setup_page_scripts(self):
        scripts = self.scripts = []
        if self.config.get("quiet_prompts"):
            deny = self.attached and self.config.get("permissions", "deny") == "deny"
            scripts.append(f"{QUIET_PAGE.read_text(encoding='utf-8').strip()}({json.dumps(deny)})")
        if self.config.get("decline_cookie_notices"):
            scripts.append(COOKIE_NOTICES.read_text(encoding="utf-8"))
        if not scripts:
            return
        if self.attached:
            self.context.on("page", lambda page: self.dress_page(page, scripts))
        else:
            for script in scripts:
                self.context.add_init_script(script=script)
        for page in self.pages:
            self.dress_page(page, scripts, self.attached)

    @staticmethod
    def dress_page(page, scripts, lasting=True):
        from playwright.sync_api import Error as PlaywrightError

        try:
            for script in scripts:
                if lasting:
                    page.add_init_script(script=script)
                page.evaluate(f"() => {{ {script} }}")
        except PlaywrightError:
            pass

    def _wire(self, page):
        if page not in self._wired:
            self._wired.add(page)
            self.walks[page] = {page.url}
            page.on("framenavigated", lambda frame: self.walks.setdefault(page, set()).add(frame.url) if frame == page.main_frame else None)
            page.on("domcontentloaded", lambda _: self.walks.update({page: {page.url}}))
            self.trail.watch(page)
            page.on("dialog", self._dialog)
            page.on("download", self._download)
            page.on("close", lambda _: (self._wired.discard(page), self.walks.pop(page, None), self.frames.pop(page, None)))
            if self.filming:
                self.film(page)
            if self.kept:
                self.dress(page)

    def film_pages(self):
        if not self.filming:
            self.filming = True
            for page in tuple(self._wired):
                self.film(page)

    def film(self, page):
        from playwright.sync_api import Error as PlaywrightError

        def shown(event):
            self.frames[page] = event["data"]
            try:
                session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
            except PlaywrightError:
                pass

        try:
            session = self.context.new_cdp_session(page)
            session.on("Page.screencastFrame", shown)
            session.send("Page.startScreencast", {"format": "jpeg", "quality": 80, "maxWidth": 1920, "maxHeight": 1920})
        except PlaywrightError as exc:
            self.tell(exc)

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
                self.dialog_note = dialog.message or dialog.type

    def dialog(self, policy="dismiss", text=None):
        if policy not in {"accept", "dismiss", "error"}:
            raise StepError(tr("Kutuya verilecek yanıt geçersiz: {}. Kabul et, Reddet veya Hata ver seç.", policy))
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
            self.state["origins"] = sorted(self.origins - {""})
            browser_host.write_state(self.config["keep_open"], self.state)
            if self.browser.is_connected():
                self.browser.new_browser_cdp_session().send("Browser.setDownloadBehavior", {"behavior": "default"})
        except PlaywrightError:
            pass
        finally:
            self.disconnect()

    def retire(self):
        self.release()
        self.retired = True

    def vanished(self):
        from playwright.sync_api import Error as PlaywrightError

        if self.context is None:
            return False
        if self.page and not self.page.is_closed():
            try:
                self.page.wait_for_timeout(1)
            except PlaywrightError:
                pass
        return bool(self.browser and not self.browser.is_connected()) or not self.pages and (self.page is None or self.page.is_closed())

    def quit_kept(self):
        from playwright.sync_api import Error as PlaywrightError

        try:
            if self.browser and self.browser.is_connected():
                self.browser.new_browser_cdp_session().send("Browser.close")
                deadline = time.monotonic() + 5
                while self.browser.is_connected() and time.monotonic() < deadline:
                    self.page.wait_for_timeout(50) if self.page and not self.page.is_closed() else time.sleep(.05)
        except PlaywrightError:
            pass
        finally:
            self.disconnect()
            browser_host.forget(self.config["keep_open"])

    def speak(self):
        if self.hushing:
            self.hushing.stdin.close()
            self.hushing = None

    def disconnect(self):
        self.speak()
        if self.driver:
            self._halt()
        self.driver = self.browser = self.context = self.page = self.base = self._policy = None
        self.kept = self.visiting = False
        self._wired.clear()
        self.walks.clear()

    def close(self):
        if self.driver is None:
            return
        if self.kept:
            self.quit_kept()
            return
        try:
            self.keep_tab()
            if not self.attached and self.browser and self.browser.is_connected():
                for part in (self.context, self.browser):
                    if part:
                        self._shut(part)
        finally:
            self.speak()
            self._halt()
            self.driver = self.browser = self.context = self.page = self.base = None
            self._wired.clear()
            self.walks.clear()
            if self._temporary_profile:
                self._temporary_profile.cleanup()
                self._temporary_profile = None

    def _halt(self):
        try:
            self.driver.stop()
        except Exception:
            self.break_free()

    @staticmethod
    def _shut(part):
        from playwright.sync_api import Error as PlaywrightError

        try:
            part.close()
        except PlaywrightError as exc:
            if "closed" not in str(exc):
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

    def walked(self, page, url):
        return page.url == url or url in self.walks.get(page, ())

    def stands(self, url, specs, limit):
        page = self.now()
        if page.url == url:
            return True
        apart = any(other.url == url for other in self.context.pages)
        known = self.walked(page, url)
        if known and not apart:
            return True
        near = plain_address(page.url).split("?")[0] == plain_address(url).split("?")[0] or len(self.walks.get(page, ())) > 1 and origin(page.url) == origin(url)
        return (known or near) and self._waits_for(specs, 0 if apart else limit) is not None

    def navigate(self, url, keep=False):
        if self.visiting and self.visit(url):
            return self.page.url
        if keep and self.walked(self.active(), url):
            return self.page.url
        self.active().goto(url, wait_until="domcontentloaded")
        return self.active().url

    def visit(self, url):
        self.visiting = False
        pages, wanted = [self.active(), *self.context.pages], plain_address(url)
        found = self.base or next((page for page in pages if plain_address(page.url) == wanted), None)
        if found is None and self.config.get("one_tab"):
            found = next((page for page in pages if origin(url) and origin(page.url) == origin(url)), None)
        if found or self.page.url not in BLANK_PAGES:
            self.others.add(self.page)
            self.page = found or self.context.new_page()
            self.others.discard(self.page)
            if found and found is not pages[0]:
                self.dress_page(found, self.scripts)
            self.page.bring_to_front()
        self.base = self.page
        self.keep_tab()
        return plain_address(self.page.url) == wanted

    def tab_identity(self, page):
        session = self.context.new_cdp_session(page)
        try:
            return session.send("Target.getTargetInfo")["targetInfo"]["targetId"]
        finally:
            session.detach()

    def former_tab(self):
        from playwright.sync_api import Error as PlaywrightError

        try:
            wanted = browser_host.tab_file(self.config.get("open_folder"), self.channel).read_text(encoding="utf-8")
            return next((page for page in self.context.pages if self.tab_identity(page) == wanted), None)
        except (OSError, PlaywrightError):
            return None

    def keep_tab(self):
        from playwright.sync_api import Error as PlaywrightError

        if not self.attached or self.base is None or self.base.is_closed() or not self.config.get("open_folder"):
            return
        try:
            path = browser_host.tab_file(self.config["open_folder"], self.channel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.tab_identity(self.base), encoding="utf-8")
        except (OSError, PlaywrightError):
            return

    def open_target_page(self, url, *, timeout=None):
        from playwright.sync_api import Error as PlaywrightError

        parsed = urlparse(url)
        allowed = parsed.scheme in {"http", "https", "file"} or url == "about:blank"
        if not allowed or parsed.username or parsed.password or self.context is None:
            raise MissingTarget(tr("Nesnenin kayıtlı sayfası açılamıyor."))
        alone = self.config.get("one_tab")
        if alone and self.visiting:
            self.visit(url)
        pages = self.context.pages
        if self.page in pages and self.page.url == url:
            return self.page
        matches = [page for page in pages if page.url == url]
        if len(matches) > 1:
            raise AmbiguousTarget(tr("Nesnenin kayıtlı sayfası birden fazla sekmede açık."))
        if matches:
            self.page = matches[0]
            return self.page
        page = self.active() if alone and pages else self.context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=max(1, (self.timeout if timeout is None else timeout) * 1000))
        except PlaywrightError as exc:
            if not alone and not page.is_closed():
                page.close()
            raise MissingTarget(tr("Nesnenin kayıtlı sayfası açılamadı: {}", url)) from exc
        if page.url.rstrip("/") != url.rstrip("/"):
            if not alone:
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
        self.pulse()
        while len(self.pages) <= index and time.monotonic() < deadline:
            self.checkpoint()
            self.active().wait_for_timeout(40)

    def await_address(self, url, strict, limit):
        wanted, deadline = url.split("#")[0], time.monotonic() + limit
        while True:
            self.checkpoint()
            for page in dict.fromkeys((self.active(), *self.pages)):
                current = page.url.split("#")[0]
                if plain_address(current) == plain_address(wanted) or (wanted.casefold() in current.casefold() if strict else
                                                                        current != self.departure and current.split("?")[0] == wanted.split("?")[0]):
                    self.show_page(page)
                    page.wait_for_load_state("domcontentloaded")
                    return page.url
            if time.monotonic() >= deadline:
                break
            self.active().wait_for_timeout(40)
        if strict:
            raise AssertionFailure(url, self.active().url)
        return self.settle(url)

    def recorded_page(self, index=None, url="", follow=False, must_open=False, timeout=10):
        if self.context is not None and url and (must_open or follow and index is None):
            return self.await_address(url, must_open, timeout if must_open else max(min(3, timeout), timeout - FOLLOW_REST))
        if index is None and self.context is not None:
            index = self.pages.index(self.active())
        if self.context is None or type(index) is not int or index < 0:
            raise StepError(tr("Kayıtlı sekmeye geçmek için tarayıcıyı aç."))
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
        return self.settle(url) if url and not self.walked(self.page, url) else self.page.url

    def settle(self, url):
        page = self.active()
        moved = page.url.split("#")[0] != self.departure and self.departure in {seen.split("#")[0] for seen in self.walks.get(page, ())}
        return page.url if self.departure and moved and origin(page.url) == origin(url) else self.navigate(url)

    def wait_load(self, calm=False, timeout=10):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        page, deadline = self.active(), time.monotonic() + timeout
        page.wait_for_timeout(min(NOTICE_MOVE, timeout * 1000))
        try:
            for state in ("load", *(("networkidle",) if calm else ())):
                page.wait_for_load_state(state, timeout=max(1, (deadline - time.monotonic()) * 1000))
        except PlaywrightTimeout as exc:
            raise TargetError(tr("Sayfa {} saniyede tam yüklenmedi.", f"{timeout:g}")) from exc
        return page.url

    def wait_text(self, expected, present=True, timeout=10):
        deadline, wanted = time.monotonic() + timeout, str(expected)
        while (wanted in self.page_text()) != present:
            self.checkpoint()
            if time.monotonic() >= deadline:
                raise MissingTarget(tr("“{}” sayfada görünmedi.", wanted) if present else tr("“{}” sayfadan kaybolmadı.", wanted))
            self.active().wait_for_timeout(80)
        return True

    def wheel(self, direction="down", amount=3):
        if direction not in TURNS:
            raise StepError(tr("Tekerleğin yönü geçersiz: {}. Aşağı, yukarı, sağa veya sola seç.", direction))
        page, (across, along) = self.active(), TURNS[direction]
        if self.steered is not page:
            page.mouse.move(*page.evaluate("() => [innerWidth / 2, innerHeight / 2]"))
            self.steered = page
        for _ in range(max(1, int(amount))):
            page.mouse.wheel(across * WHEEL_STEP, along * WHEEL_STEP)
            page.wait_for_timeout(30)

    def type(self, text):
        self.active().keyboard.type(str(text))

    def pdf(self, path):
        session = self.context.new_cdp_session(self.active())
        try:
            data = session.send("Page.printToPDF", {"printBackground": True, "preferCSSPageSize": True})["data"]
        finally:
            session.detach()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(data))

    def dialog_text(self, fresh=False):
        self.pulse()
        return next((entry["message"] for entry in reversed(self.dialogs[self.heard if fresh else 0:])), "")

    def stir(self):
        self.pulse()
        self.heard = len(self.dialogs)

    def scroll_to(self, point):
        self.active().evaluate(SCROLL_WHEN_READY, [point, SCROLL_WAIT])

    def point_in(self, locator, at, timeout):
        across, down = offset(at)
        locator.scroll_into_view_if_needed(timeout=timeout * 1000)
        bounds = locator.bounding_box(timeout=timeout * 1000)
        if not bounds:
            raise MissingTarget("The target has no visible bounds.")
        spot = {"x": bounds["width"] / 2 + across, "y": bounds["height"] / 2 + down}
        if not (0 <= spot["x"] <= bounds["width"] and 0 <= spot["y"] <= bounds["height"]):
            raise Mismatch(tr("Tıklanacak nokta nesnenin dışında kalıyor. Nesne {} x {} piksel.", round(bounds["width"]), round(bounds["height"])))
        return spot

    def drag_by(self, locator, x, y, timeout, at=None):
        spot = self.point_in(locator, at, timeout) if at else None
        locator.scroll_into_view_if_needed(timeout=timeout * 1000)
        bounds = locator.bounding_box(timeout=timeout * 1000)
        if not bounds:
            raise MissingTarget("The drag target has no visible bounds.")
        source_x = bounds["x"] + (spot["x"] if spot else bounds["width"] / 2)
        source_y = bounds["y"] + (spot["y"] if spot else bounds["height"] / 2)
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
        return next((item for item in (*others, *pages) if wanted in item.url.casefold() or folded(match) in folded(item.title())), None)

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
                raise StepError(tr("Bu öğe yeni sekmede açılmıyor. Bağlantısı olan bir öğe seç.")) from exc
            fresh = self.context.new_page()
            fresh.goto(address, wait_until="domcontentloaded")
        self.show_page(fresh)
        fresh.wait_for_load_state("domcontentloaded")
        return fresh.url

    def tab(self, operation="list", index=0, url=None, match=None, timeout=None):
        self.active() if self.context is None else None
        if operation == "open":
            self.show_page(self.context.new_page())
            return self.navigate(url) if url else self.page.url
        if operation == "list":
            self.pulse()
            return [page.url for page in self.pages]
        if operation == "switch" and match:
            return self.switch_to(match)
        if operation == "switch":
            if index >= 0:
                self.await_page(index, min(TAB_WAIT, timeout or TAB_WAIT))
            pages = self.pages
            if not 0 <= index < len(pages):
                raise StepError(f"Tab index {index} is out of range.")
            return self.show_page(pages[index])
        if operation == "close_others":
            kept = self.active()
            for page in self.pages:
                if page is not kept:
                    page.close()
            return kept.url
        if operation == "close":
            closing = self.active()
            following = self.find_tab("previous")
            closing.close()
            self.page = None
            return self.show_page(following) if following else None
        raise StepError(tr("Sekme için geçersiz işlem: {}", operation))

    def history(self, direction):
        page = self.active()
        if direction == "refresh":
            page.reload(wait_until="domcontentloaded")
            return page.url
        session = self.context.new_cdp_session(page)
        try:
            trail = session.send("Page.getNavigationHistory")
        finally:
            session.detach()
        place = trail["currentIndex"] + (1 if direction == "forward" else -1)
        if not 0 <= place < len(trail["entries"]) or trail["entries"][place]["url"] == "about:blank":
            raise StepError(tr("Gidilecek sonraki sayfa yok.") if direction == "forward" else tr("Geri dönülecek sayfa yok."))
        (page.go_forward if direction == "forward" else page.go_back)(wait_until="commit")
        page.wait_for_function("document.readyState !== 'loading'")
        return page.url

    def viewport(self, width, height):
        if min(width, height) < SMALLEST_VIEW:
            raise StepError(tr("Görünüm en az {} x {} piksel olmalı.", SMALLEST_VIEW, SMALLEST_VIEW))
        self.active().set_viewport_size({"width": width, "height": height})

    def zoom(self, percent=100):
        if not 25 <= percent <= 500:
            raise StepError(tr("Yakınlaştırma yüzde 25 ile 500 arasında olmalı."))
        self.active().evaluate(f"({_ZOOM})({percent})")
        self.context.add_init_script(f"({_ZOOM})({percent})")

    def window(self, state="fullscreen"):
        if state not in WINDOW_STATES:
            raise StepError(tr("Tarayıcı penceresi için geçersiz durum: {}", state))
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
        self._strike(self.active().keyboard.press, keys)

    def _strike(self, press, keys, **options):
        from playwright.sync_api import Error as PlaywrightError

        if lone_letter(keys):
            return self.active().keyboard.insert_text(str(keys))
        try:
            return press(page_keys(keys), **options)
        except PlaywrightError as exc:
            if "Unknown key" in str(exc):
                raise unknown_keys(keys) from exc
            raise

    def page_text(self):
        return self.steady(lambda page: page.evaluate("() => document.body ? document.body.innerText : ''"))

    def title(self):
        return self.steady(lambda page: page.title())

    def screenshot(self, path, full_page=False):
        if full_page or not self._still(path):
            self.active().screenshot(path=str(path), full_page=full_page)

    def _still(self, path, area=None, view=None):
        import cv2
        import numpy as np
        from .vision import write_image
        session = None
        try:
            session = self.context.new_cdp_session(self.active())
            data = base64.b64decode(session.send("Page.captureScreenshot", {"format": "png"}, timeout=4000)["data"])
            if area is None and Path(path).suffix.lower() == ".png":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_bytes(data)
                return True
            image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if area is not None:
                across, down = image.shape[1] / view[0], image.shape[0] / view[1]
                left, top, right, bottom = area
                if abs(across - down) > .02 or left < 0 or top < 0 or right > view[0] or bottom > view[1]:
                    return False
                image = image[round(top * down):round(bottom * down), round(left * across):round(right * across)]
            write_image(path, image)
            return True
        except Exception:
            return False
        finally:
            if session is not None:
                try:
                    session.detach()
                except Exception:
                    pass

    def _picture_of(self, locator, path, timeout):
        deadline = time.monotonic() + timeout
        left = lambda: max(1, (deadline - time.monotonic()) * 1000)
        locator.wait_for(state="visible", timeout=left())
        locator.scroll_into_view_if_needed(timeout=left())
        bounds = locator.bounding_box(timeout=left())
        view = self.active().evaluate("[innerWidth, innerHeight]")
        if bounds:
            x, y = bounds["x"], bounds["y"]
            area = math.floor(x + .001), math.floor(y + .001), math.ceil(x + bounds["width"] - .001), math.ceil(y + bounds["height"] - .001)
        if not bounds or not self._still(path, area, view):
            locator.screenshot(path=path, timeout=left())

    def storage(self, area, operation="read", key=None, value=None):
        if area == "cookies":
            if operation == "read":
                return self.context.cookies()
            if operation == "write":
                return self.context.add_cookies(value)
            if operation == "clear":
                return self.context.clear_cookies()
        if area not in {"local", "session"} or operation not in {"read", "write", "clear"}:
            raise StepError(tr("Tarayıcı deposu için geçersiz seçim. Yerel depolama, Oturum depolaması veya Çerezler seç."))
        if operation == "write" and not key:
            raise StepError(tr("Saklanacak değer için bir anahtar yaz."))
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
            raise StepError(f"Invalid web locator: {spec!r}")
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
            raise StepError(f"Missing value for {kind} locator.")
        if kind == "role":
            options = {"name": worded(spec["parts"])} if spec.get("parts") else {"name": spec["name"], **({} if isinstance(spec["name"], re.Pattern) else {"exact": True})} if "name" in spec else {}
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
        if is_list(spec):
            count = len(read_list(self, [spec], CONTROLS)[0])
            return {"count": count, "unique": count > 0, "visible": count > 0, "status": "unique" if count else "missing"}
        count = locator.count()
        valid = count == 1 and self._matches_evidence(spec, locator)
        status = "unique" if valid else "changed" if count == 1 else "ambiguous" if count > 1 else "missing"
        return {"count": count, "unique": valid,
                "visible": locator.is_visible() if valid else False, "status": status}

    def highlight(self, spec, *, alternatives=(), timeout=None):
        timeout = self.timeout if timeout is None else timeout
        deadline = time.monotonic() + timeout
        if is_list(spec):
            return painted_box(self, spec, CONTROLS, lambda item: self._outline(item, round(marker.seconds() * 1000)))
        locator = self._locate([spec, *alternatives], timeout)
        locator = self._present(locator, deadline)
        return locator.bounding_box(timeout=max(1, (deadline - time.monotonic()) * 1000))

    def _outline(self, locator, duration):
        locator.evaluate(_OUTLINE, [duration, marker.color()], timeout=min(1200, self.timeout * 1000))

    def _present(self, locator, deadline):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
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
        while True:
            try:
                bound.scroll_into_view_if_needed(timeout=min(remaining(), 1500))
                self.touched = bound, self.active().url
                self._outline(bound, duration)
                break
            except PlaywrightTimeout:
                if time.monotonic() >= deadline:
                    raise
                if not bound.count():
                    return self._present(locator, deadline)
        if remaining() >= 90:
            self.active().wait_for_timeout(85)
        return bound if bound.count() else locator

    @staticmethod
    def _matches_evidence(spec, locator):
        if not isinstance(spec, dict) or not spec.get("fragile"):
            return True
        return locator.evaluate(_PROOF, spec, timeout=750)

    def _stray(self, marks, spec, locator, sure=True):
        return bool(marks and strayed(marks, spec) and locator.evaluate(OTHER, [marks, sure], timeout=750))

    def _apart(self, specs, marks, spec, locator):
        return isinstance(spec, dict) and (spec is not specs[0] or bool(spec.get("fragile"))) and not named(spec) and self._stray(marks, spec, locator, bool(spec.get("fragile")))

    def _place(self, specs):
        spec = self.look and next((item for item in specs if isinstance(item, dict) and item.get("fragile") and item.get("value") == self.look["path"]), None)
        found = self.locator(spec) if spec else None
        if found is None or found.count() != 1 or self._stray(marks_of(specs), spec, found):
            return None
        now = found.evaluate(LOOK, timeout=750)
        return (found, now, found.evaluate(_CAPTION, timeout=750)) if same_place(self.look, now) else None

    def _known_place(self, specs):
        names = names_of(specs)
        if len(names) < 2 or len(set(map(opened, names))) < 2 or not (place := self._place(specs)):
            return None
        return place[0] if place[2] in names else None

    def _turned(self, specs, spec, locator):
        former = opened(spec.get("name") if spec.get("kind") == "role" else spec.get("value")) if isinstance(spec, dict) and not spec.get("fragile") else None
        if former is None or not (place := self._place(specs)) or opened(place[2]) in {None, former}:
            return False
        return not locator.evaluate("(el, place) => el === place", place[0].element_handle(timeout=750))

    def _translated(self, specs):
        if not (place := self._place(specs)):
            return None
        found, now, caption = place
        former = next(iter(names_of(specs)), "")
        before, after = opened(former), opened(caption)
        if self.stateful and None not in {before, after}:
            pass
        elif before != after or not other_language(self.look, now) or self.look["icon"] != now["icon"]:
            return None
        self.renamed = former, caption
        self.recounted.add(json.dumps(specs[0], sort_keys=True))
        return found

    def _healed(self, specs):
        marks = marks_of(specs)
        for find in (self._moved, self._recounted):
            if (found := find(specs)) is not None:
                if not self._stray(marks, {} if find == self._recounted else self.linked, found, find != self._recounted):
                    return found
                self.healed, self.moved, self.renamed = False, None, None
                self.recounted.discard(json.dumps(specs[0], sort_keys=True))
        return self._translated(specs)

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
                    self.healed, self.linked, moved = True, spec, found.nth(alike[0])
                    place = moved.evaluate(_ADDRESS)
                    self.moved = {**spec, "kind": "css", "value": place} if place else None
                    return moved
        return None

    def _recounted(self, specs):
        if not self.lenient:
            return None
        for spec in filter(lambda item: isinstance(item, dict), specs):
            former = spec.get("name") if spec["kind"] == "role" and not spec.get("parts") else spec.get("fragile") and (spec.get("expectedText") or spec.get("expectedName"))
            if not (pattern := counted(former)):
                continue
            if spec["kind"] == "role":
                found = self.locator({**spec, "name": pattern}).filter(visible=True)
                places = range(found.count())
            else:
                found = self.locator({"kind": "css", "value": f"body {spec['expectedTag']}", "frames": spec.get("frames", [])})
                places = found.evaluate_all(_RECOUNTED, {**spec, "loose": True})
            if len(places) == 1:
                match = found.nth(places[0])
                self.renamed = former, match.evaluate(_CAPTION, timeout=750)
                self.recounted.add(json.dumps(specs[0], sort_keys=True))
                return match
            if places:
                return None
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
        self.touched, self.sought, self.healed, self.moved, self.renamed = None, (specs, self.spot), False, None, None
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
                if not shifting(exc) or time.monotonic() >= deadline:
                    raise
                self.checkpoint()
                self.pulse(.1)

    def _look(self, specs, timeout):
        alternatives = [self.locator(spec) for spec in specs]
        if not alternatives:
            raise MissingTarget("No locator is available.")
        deadline = time.monotonic() + timeout
        known, marks = json.dumps(specs[0], sort_keys=True) in self.recounted, marks_of(specs)
        apart = partial(self._apart, specs, marks)
        while True:
            self.checkpoint()
            if (placed := self._known_place(specs)) is not None:
                return placed
            crowded = []
            for spec, locator in zip(specs, alternatives):
                count = locator.count()
                if count > 1:
                    if isinstance(spec, dict) and spec.get("parts"):
                        continue
                    crowded.append((count, spec, locator))
                elif count == 1 and self._matches_evidence(spec, locator) and not apart(spec, locator) and not self._turned(specs, spec, locator):
                    return locator
            for _, spec, locator in crowded:
                shown = locator.filter(visible=True)
                if shown.count() == 1 and self._matches_evidence(spec, shown) and not apart(spec, shown):
                    return shown
                if isinstance(spec, dict) and (spec.get("expectedText") or spec.get("expectedName")):
                    alike = locator.evaluate_all(_ALIKE, spec)
                    if len(alike) == 1 and not apart(spec, locator.nth(alike[0])):
                        return locator.nth(alike[0])
            if crowded and time.monotonic() >= min(deadline, deadline - timeout + SETTLE):
                if moved := self._healed(specs):
                    return moved
                raise AmbiguousTarget(f"Locator matched {crowded[0][0]} elements: {crowded[0][2]}")
            if not crowded and (known or time.monotonic() >= min(deadline, deadline - timeout + HEAL)) and (moved := self._healed(specs)):
                return moved
            delay = deadline - time.monotonic()
            if delay <= 0:
                break
            if not self.pulse(min(0.08, delay)):
                time.sleep(min(0.08, delay))
        raise MissingTarget(f"Missing web target: {specs[0]}")

    def _ready(self, locator, deadline):
        from playwright.sync_api import Error as PlaywrightError

        told = False
        while time.monotonic() < deadline - LAST_TRY:
            try:
                if locator.is_visible() and locator.is_enabled(timeout=500):
                    return
            except PlaywrightError:
                return
            if not told:
                told = True
                self.waits(READY)
            self.checkpoint()
            self.pulse(.08)

    def _remains(self, specs, seen):
        marks = marks_of(specs)
        for spec in specs:
            locator = self.locator(spec)
            found = locator.filter(visible=True) if seen else locator
            count = found.count()
            if not count:
                continue
            if not isinstance(spec, dict):
                return True
            proven = found.evaluate_all(f"(els, proof) => els.flatMap((el, index) => ({_PROOF})(el, proof) ? [index] : [])", spec) if spec.get("fragile") else range(count)
            if any(not self._apart(specs, marks, spec, found.nth(index)) for index in proven):
                return True
        return False

    def wait_gone(self, specs, seen, deadline):
        while self._remains(specs, seen):
            self.checkpoint()
            if time.monotonic() >= deadline:
                raise StillThere(tr("Nesne hâlâ sayfada görünüyor") if seen else tr("Nesne hâlâ sayfada duruyor"))
            self.pulse(.08)
        return True

    def _fill_sealed(self, locator, sealed, **delay):
        address = locator.evaluate(PASSWORD_GUARD.read_text(encoding="utf-8"), **delay)
        if address is None:
            raise StepError(tr("Bu alan yazılanı gösteriyor, kayıtlı parola yazılmadı. Kayıtlı parola yalnız parola alanına yazılır."))
        password = sealed.open(address)
        locator.fill(password, **delay)
        self.confirm(locator, "password", password, "", True)
        if locator.count() and locator.evaluate("el => el.type", timeout=1000) != "password":
            raise TargetError(tr("Sayfa parola alanını görünür yazıya çevirdi, yazılan parola silindi."))

    def _fill(self, locator, value, secret, **delay):
        from playwright.sync_api import Error as PlaywrightError

        if isinstance(value, Sealed):
            return self._fill_sealed(locator, value, **delay)
        field = locator.evaluate(FIELD, **delay)
        kind, text = field["kind"], str(value)
        wanted = fitting(kind, text)
        if kind in {"range", "color"}:
            locator.evaluate(PLACE, wanted, **delay)
        else:
            try:
                locator.fill(wanted, **delay)
            except PlaywrightError as exc:
                if "Malformed value" in str(exc) or "input[type=number]" in str(exc):
                    raise refused(kind, value, "") from exc
                raise
        self.confirm(locator, kind, wanted, text, secret or kind == "password")

    def confirm(self, locator, kind, wanted, text, secret):
        from playwright.sync_api import Error as PlaywrightError

        address = self.active().url
        for wait in (0, .06):
            self.pulse(wait)
            try:
                field = locator.evaluate(FIELD, timeout=1000)
            except PlaywrightError:
                return
            if not field["known"] or self.active().url != address or field["kind"] != kind:
                return
            if not kept(kind, wanted, field["value"]):
                raise refused(kind, text, field["value"], secret)

    def is_open(self, element):
        state = element.evaluate(_OPEN)
        return opened(element.evaluate(_CAPTION)) if state is None else state

    def set_open(self, specs, wanted, deadline):
        from playwright.sync_api import Error as PlaywrightError

        left = lambda: max(.1, deadline - time.monotonic())
        self.pointed = self.stateful = True
        try:
            locator = self._reachable(specs, left())
            element = locator.element_handle(timeout=left() * 1000)
            now = self.is_open(element)
            if now is None:
                raise TargetError(tr("“{}” açık mı kapalı mı anlaşılamadı. Yazısında aç, kapat, göster veya gizle geçen düğmelerde kullan.", element.evaluate(_CAPTION)))
            if now == wanted:
                return False
            self.steered = self.active()
            self._ready(locator, deadline)
            locator.click(timeout=left() * 1000)
            while True:
                self.checkpoint()
                try:
                    if self.is_open(element if element.evaluate("el => el.isConnected") else self._look(specs, 0).element_handle(timeout=500)) == wanted:
                        return True
                except (PlaywrightError, MissingTarget, AmbiguousTarget):
                    pass
                if time.monotonic() >= deadline:
                    raise TargetError(tr("Düğmeye tıklandı ama panel açılmadı.") if wanted else tr("Düğmeye tıklandı ama panel kapanmadı."))
                self.pulse(.08)
        finally:
            self.pointed = self.stateful = False

    def wait_change(self, deadline):
        self.waits(CHANGE)
        while self.trail.silent(self):
            self.checkpoint()
            if time.monotonic() >= deadline:
                raise TargetError(tr("Tıklamadan sonra sayfada bir değişiklik olmadı."))
            self.active().wait_for_timeout(80)

    def in_row(self, table, row, deadline, column=0, part=None):
        while True:
            found = table.evaluate(ROW_PLACE, [ROWS, CELLS, CONTROLS, str(row), str(column), part])
            if "missing" not in found:
                line = table.locator(ROWS).nth(found["row"])
                return line.locator(CONTROLS).nth(found["control"]) if "control" in found else line.locator(CELLS).nth(found["cell"]) if "cell" in found else line
            if time.monotonic() >= deadline:
                break
            self.active().wait_for_timeout(100)
        wanted, count = {"row": row, "column": column, "part": part}[found["missing"]], found["count"]
        if count:
            raise AmbiguousTarget(tr("“{}” tabloda {} yerde geçiyor. Yalnız istediğin yerde olan bir yazı yaz.", wanted, count))
        raise MissingTarget({"row": tr("Tabloda “{}” yazan satır yok.", wanted), "column": tr("Tabloda “{}” başlıklı sütun yok.", wanted),
                             "part": tr("Satırda “{}” yok.", wanted)}[found["missing"]])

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
        if operation == "list_items":
            items, locator = read_list(self, specs, CONTROLS)
            return with_shapes(locator, items, CONTROLS) if options.get("shapes") else items
        if operation == "list_click":
            self.steered = self.active()
            return click_list(self, specs, CONTROLS, deadline, **options)
        if operation == "info" and is_list(specs[0]):
            return {"list": read_list(self, specs, CONTROLS)[0]}
        if operation == "set_open":
            return self.set_open(specs, options["open"], deadline)
        if operation == "caption":
            return self._locate(specs, timeout).evaluate(_CAPTION)
        if operation in {"wait_hidden", "wait_detached"}:
            return self.steady(lambda _: self.wait_gone(specs, operation == "wait_hidden", deadline), timeout)
        self.pointed = operation in POINTED
        try:
            locator = (self._reachable if self.pointed else self._locate)(specs, timeout)
        finally:
            self.pointed = False
        if highlight and (locator.is_visible() or operation in {
            "click", "double_click", "right_click", "middle_click", "hold", "write", "append", "clear", "select", "check",
            "uncheck", "press", "focus", "drag", "drag_by", "hover", "download", "wait_visible",
        }):
            locator = self._present(locator, deadline)
        if operation in POINTED:
            self.steered = self.active()
            if operation not in {"hover", "focus", "download"}:
                self._ready(locator, deadline)
        if operation in {"click", "double_click"} and self.keeps_downloads():
            self.trail.expect(locator)
        if operation in CLICKS:
            self.trail.listen(self, locator, bool(options.get("must_change")))
            if options.get("must_change") and self.trail.echo is None:
                self.tell(tr("Tıklamadan sonra sayfanın değişip değişmediği denetlenemedi."))
        remaining = max(0.001, timeout - (time.monotonic() - started))
        delay = {"timeout": max(1, remaining * 1000)}
        if operation == "middle_click":
            locator.evaluate(STILL, **delay)
        held = {"modifiers": [options["held"]]} if options.get("held") else {}
        if options.get("at") and operation in CLICKS:
            held["position"] = self.point_in(locator, options["at"], remaining)
        elif operation in CLICKS and (spot := locator.evaluate(FOOTING, **delay)):
            held["position"] = spot
        simple = {
            "click": partial(locator.click, **held), "double_click": partial(locator.dblclick, **held),
            "right_click": partial(locator.click, button="right", **held), "middle_click": partial(locator.click, button="middle", **held),
            "hold": partial(locator.click, delay=float(options.get("seconds", 1)) * 1000), "hover": locator.hover,
            "focus": locator.focus, "clear": locator.clear, "check": locator.check,
            "uncheck": locator.uncheck, "read_text": locator.inner_text,
            "scroll_into_view": locator.scroll_into_view_if_needed, "bounds": locator.bounding_box,
        }
        if operation in simple:
            result = simple[operation](**delay)
        if operation in CLICKS:
            if options.get("must_change"):
                self.wait_change(deadline)
        elif operation in simple:
            pass
        elif operation == "write":
            result = self._fill(locator, value, options.get("secret", False), **delay)
        elif operation == "read_value":
            result = locator.evaluate("""el => el.__xtudioSealed ? '***' : el.value ?? el.getAttribute('aria-valuetext') ??
                el.getAttribute('aria-valuenow') ?? el.innerText ?? ''""", **delay)
        elif operation == "append":
            field = locator.evaluate(FIELD, **delay)
            locator.press("Control+End", **delay)
            result = locator.press_sequentially(str(value), **delay)
            self.confirm(locator, field["kind"], f"{field['value']}{value}", str(value), options.get("secret", False) or field["kind"] == "password")
        elif operation == "press":
            if lone_letter(value):
                locator.focus(**delay)
            result = self._strike(locator.press, value, **delay)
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
                raise ValueError(tr("Saniye sıfır veya daha büyük olmalı."))
            result = locator.evaluate(_SEEK, seconds, **delay)
        elif operation == "media_volume":
            percent = float(options["percent"])
            if not 0 <= percent <= 100:
                raise ValueError(tr("Ses düzeyi 0 ile 100 arasında olmalı."))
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
                    raise TargetError(tr("Bu özel seçim alanı seçenek listesini erişilebilir olarak bağlamıyor."))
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
                      else self._picture_of(locator, value, remaining))
        elif operation == "download":
            self.download_to(locator, value, remaining)
            result = value
        elif operation == "open_tab":
            result = self.open_in_tab(locator, remaining)
        elif operation == "drag":
            result = locator.drag_to(self._locate(options["destination"], remaining), **delay)
        elif operation == "drag_by":
            result = self.drag_by(locator, options["x"], options["y"], remaining, options.get("at"))
        elif operation == "scroll":
            result = locator.evaluate("(el, pixels) => el.scrollBy(0, pixels)", int(value))
        elif operation == "scroll_element_to":
            result = locator.evaluate("(el, point) => el.scrollTo(...point)", options["point"])
        elif operation == "row_count":
            result = locator.locator(ROWS).count()
        elif operation == "cell":
            result = self.in_row(locator, options["row"], deadline, column=options["column"]).inner_text(**delay)
        elif operation == "click_row":
            result = self.in_row(locator, options["row"], deadline, part=str(options.get("part") or "")).click(**delay)
        elif operation in {"media_play", "media_pause", "media_state"}:
            result = locator.evaluate("""async (el, method) => {
                if (!(el instanceof HTMLMediaElement)) throw new TypeError('Expected HTML media.');
                if (method === 'media_play') await el.play();
                if (method === 'media_pause') el.pause();
                return {paused:el.paused, muted:el.muted, volume:el.volume, time:el.currentTime,
                        ready:el.readyState, ended:el.ended};
            }""", operation, **delay)
        else:
            raise StepError(f"Unsupported web operation: {operation}")
        if self.dialog_note:
            message, self.dialog_note = self.dialog_note, ""
            raise TargetError(f"Unexpected browser dialog: {message}")
        return result
