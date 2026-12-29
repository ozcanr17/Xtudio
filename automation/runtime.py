import contextvars
import glob
import importlib.util
import json
import math
import os
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
from pathlib import Path

from app.projects.project import ProjectError, browser_url, read_json
from . import passwords, service, values as made
from .actions import ACTIONS, PICTURES
from .aim import screen_mark, stamp, web_mark
from .colors import color_test, hex_color
from .errors import AmbiguousTarget, AssertionFailure, AutomationError, Cancelled, Frozen, MissingTarget, NoPage, shifting, StepError, StillThere, TargetError
from .flow import REFERENCE, compared, measured, number, rounds
from .operations import IMAGE_TIMEOUT, WINDOW_VALUES, is_image
from .privacy import HIDDEN, secret_header, secret_name, secret_object, string_values
from .reporting import lasted
from .run_profile import browser_config
from .screen_text import contains, folded, squeezed
from .shapes import unread
from .listing import COMPARED, counted_text, counts, differing, fits, listed, missing_note, parsed_counts, tallied, told, unmatched, wanted_name
from .steps import CONDITIONS, SHARED, VERDICT, finding, loop_name, patience, reach_of
from app.language import tr

_ACTIVE = contextvars.ContextVar("rpa_studio_runtime")
SAME_PAGE_WAIT = 2
SPARE_WAIT, LEAST_LEFT = 1.5, .3
SPARE_PARAMS = {"value", "held", "seconds"}
MISTAKES = (Cancelled, ProjectError, NoPage, Frozen, AttributeError, NameError, TypeError, ImportError)
MEASURES = {"seconds", "threshold", "index", "width", "height", "percent", "x", "y", "to_x", "to_y", "amount", "frames", "movement", "stride", "similarity", "tolerance", "status", "lasting"}
COUNTS = {"index", "width", "height", "amount", "frames", "stride", "x", "y", "to_x", "to_y", "status"}
MEASURED = {("object.scroll", "value"), ("assert.response", "expected"), ("assert.table_rows", "expected"), ("assert.similarity", "expected"), ("assert.screenshot", "expected"),
            ("assert.object_image", "minimum"), ("assert.object_color", "minimum"), ("assert.color", "minimum")}
WATCHED = {"exists", "visible", "enabled", "checked", "selected", "wait_visible", "wait_hidden", "wait_exists", "wait_detached", "list_items"}
EXACT = {"exists", "not_exists", "visible", "hidden"}
STIRRING = {"click", "list_click", "set_open", "click_if_visible", "click_row", "double_click", "right_click", "middle_click", "hold", "press", "select", "check", "uncheck", "drag", "drag_by", "open", "navigate", "history", "recorded_page",
            "upload", "download", "open_tab", "keyboard", "mouse", "click_text", "type"}
STILL = ("read", "wait", "exists", "visible", "enabled", "checked", "selected", "find", "compare", "similarity", "screenshot", "highlight", "url", "title", "bounds", "row_count", "list_count", "media_state", "media_signal", "dialog_text", "color", "ocr")
WEB_ENGINES = {"web", "object", "assert", "audio", "flow"}
RESPONSE_LIMIT, STOP_LIMIT, SAVING_LIMIT, GUARD_BEAT, LONGEST_LIST = 20, 3, 120, .25, 1000
SEALED_ENGINES, LONG_PASSWORD = {"web", "windows"}, 8


def current():
    try:
        return _ACTIVE.get()
    except LookupError as exc:
        raise StepError("Run this script inside a Studio automation session.") from exc


def percent(value):
    value = 95 if value is True or value is None else float(value)
    return value * 100 if value <= 1 else value


def operation_reads(name):
    return name in {"value", "value_contains", "attribute", "text", "text_contains"}


class Runtime:
    def __init__(self, project, *, headless=False, checkpoint=lambda: None, emit=lambda event: None,
                 web_session=None):
        self.project = project
        self.headless = headless
        self.profile = {}
        self.checkpoint = checkpoint
        self.acquire_desktop = lambda: None
        self.emit = emit
        self.variables = {}
        self.secrets, self.opened = set(), set()
        self._engines = {}
        if web_session is not None:
            self._engines["web"] = web_session
        self._libraries = {}
        self.ears, self.audible, self.acted = {}, False, time.perf_counter()
        self.more = self.telling = False
        self.soft_failures = []
        self.python_step = None
        self.names = self.healing = self.renamed = self.include = self.picture_place = None
        self.spared = ""
        self.asked = ""
        self.staying = False
        self.halted = self.resting = lambda: False
        self.guarded = self.guard = None
        self.froze = self.filming = False
        self.usual_timeout = self.timeout = float(self.config("execution").get("timeout", 10))
        if self.timeout <= 0:
            raise ProjectError("Execution timeout must be positive.")

    def use_profile(self, profile, headless):
        self.profile, self.headless = profile, headless
        self.timeout = float(profile.get("wait", self.usual_timeout))

    def config(self, name):
        path = self.project.path(f"configuration/{name}.json")
        data = read_json(path) if path.is_file() else {}
        if not isinstance(data, dict):
            raise ProjectError(f"Configuration {name} requires a JSON object.")
        return data

    @contextmanager
    def activate(self):
        token = _ACTIVE.set(self)
        try:
            yield self
        finally:
            try:
                self.close()
            finally:
                _ACTIVE.reset(token)

    def finish(self):
        web = self._engines.get("web")
        if web and web.context is not None and not web.vanished():
            web.finish_downloads(self.checkpoint)

    def listen(self, process=""):
        from .hearing import Ear
        if process not in self.ears:
            self.ears[process] = Ear(process, self.browser_owners)
        return self.ears[process]

    def browser_owners(self):
        web = self._engines.get("web")
        return web.owners() if web and web.context else ()

    def deafen(self):
        while self.ears:
            self.ears.popitem()[1].close()

    def close(self):
        self.guarded = None
        self.deafen()
        for engine in reversed(list(self._engines.values())):
            try:
                getattr(engine, "release", engine.close)()
            except Exception as exc:
                self.warn(exc)
        self._engines.clear()
        self._libraries.clear()

    @property
    def web(self):
        if "web" not in self._engines:
            from .web import Web
            config = self.config("browser")
            if not self.headless and os.environ.get("RPA_STUDIO_HIGHLIGHT") == "1":
                config = {**config, "highlight": True}
            if os.environ.get("RPA_STUDIO_WEB_SESSION"):
                config = {**config, **json.loads(os.environ["RPA_STUDIO_WEB_SESSION"])}
            config = browser_config(config, self.profile)
            if self.headless:
                config.pop("keep_open", None)
            config["audible"] = self.audible
            for name in ("quiet_prompts", "decline_cookie_notices"):
                if key := os.environ.get("RPA_STUDIO_WEB_" + name.upper()):
                    config[name] = key == "1"
            self._engines["web"] = Web(headless=self.headless, timeout=self.timeout, config=config,
                                       checkpoint=self.checkpoint)
            self._engines["web"].tell, self._engines["web"].waits = self.warn, self.waits
            self._engines["web"].filming = self.headless and self.filming
        return self._engines["web"]

    def waits(self, text):
        self.emit({"type": "waiting", "awaits": text})

    def warn(self, message):
        self.emit({"type": "log", "level": "WARNING", "message": self.redact(str(message))})

    @property
    def windows(self):
        if "windows" not in self._engines:
            self.acquire_desktop()
            from .windows import Windows
            self._engines["windows"] = Windows(self.checkpoint)
        return self._engines["windows"]

    @property
    def vision(self):
        if "vision" not in self._engines:
            from .vision import Vision
            self._engines["vision"] = Vision(self.project, lambda: self.windows, self.checkpoint,
                                             lambda: self.web, self.acquire_desktop)
        return self._engines["vision"]

    def _watch(self):
        while True:
            time.sleep(GUARD_BEAT)
            job, moment = self.guarded, time.monotonic()
            if job is None or self.resting():
                if job is not None:
                    job["until"] += GUARD_BEAT
                continue
            if self.halted():
                job["until"] = min(job["until"], moment + STOP_LIMIT)
            elif job["saving"] > 0 and getattr(job["web"], "saving", 0):
                job["until"], job["saving"] = job["until"] + GUARD_BEAT, job["saving"] - GUARD_BEAT
            if moment >= job["until"] and not job["broken"]:
                job["broken"] = self.froze = True
                job["web"].break_free()

    @contextmanager
    def guarding(self, domain, timeout, params, grace=None):
        web = self._engines.get("web")
        if self.guarded or domain not in WEB_ENGINES or web is None or web.context is None or not hasattr(web, "break_free"):
            yield
            return
        spent = sum(float(params[key]) for key in ("seconds",) if isinstance(params.get(key), (int, float)))
        job = self.guarded = {"web": web, "saving": SAVING_LIMIT, "until": time.monotonic() + timeout + spent + (RESPONSE_LIMIT if grace is None else grace), "broken": False}
        if self.guard is None:
            self.guard = threading.Thread(target=self._watch, daemon=True)
            self.guard.start()
        try:
            yield
        except Exception as exc:
            if not job["broken"]:
                raise
            if self.halted():
                raise Cancelled("Execution stopped.") from exc
            raise Frozen() from exc
        finally:
            self.guarded = None

    def redact(self, value):
        if is_dataclass(value):
            return self.redact(asdict(value))
        if isinstance(value, bytes):
            return f"<{len(value)} bytes>"
        if isinstance(value, str):
            for secret in sorted(self.secrets, key=len, reverse=True):
                if len(secret) < 3:
                    if value == secret:
                        return HIDDEN
                else:
                    value = value.replace(secret, HIDDEN)
            return value.encode("utf-8", "replace").decode("utf-8")
        if isinstance(value, dict):
            return {self.redact(str(key)): HIDDEN if secret_name(key) and not isinstance(item, (bool, int, float, dict, list, type(None))) else self.redact(item)
                    for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [self.redact(item) for item in value[:LONGEST_LIST]] + ([tr("… {} öğe daha", len(value) - LONGEST_LIST)] if len(value) > LONGEST_LIST else [])
        if type(value) is float and not math.isfinite(value):
            return str(value)
        if value is None or type(value) in {bool, int, float}:
            return value
        if hasattr(value, "shape"):
            return f"<image {value.shape}>"
        return self.redact(str(value))

    def keep(self, name, output):
        value = finding(output)
        for part in VERDICT:
            self.variables.pop(f"{name}.{part}", None)
        if value is not output:
            self.variables.update({f"{name}.{part}": output[part] for part in VERDICT})
        self.variables[name] = value
        if secret_name(name):
            self.hide(output)
            self.hide(value)

    def hide(self, value):
        self.secrets.update(item for item in string_values(value) if item)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            self.secrets.add(str(value))

    def learn(self, password):
        self.opened.add(password)
        self.hide(password)

    def concealed(self, value):
        if not self.opened:
            return value
        if isinstance(value, str):
            for password in self.opened:
                value = value.replace(password, HIDDEN) if len(password) >= LONG_PASSWORD else HIDDEN if value == password else value
            return value
        if isinstance(value, (list, tuple)) and not hasattr(value, "_fields"):
            return type(value)(map(self.concealed, value))
        return {key: self.concealed(item) for key, item in value.items()} if isinstance(value, dict) else value

    def check_passwords(self, *values):
        if passwords.mentions(values):
            raise StepError(passwords.ONLY)
        if any(password in text for password in self.opened if len(password) >= LONG_PASSWORD for text in string_values(values)):
            raise StepError(tr("Kayıtlı bir parola başka bir yere yazılamaz veya gönderilemez."))

    def lookup_variable(self, key):
        if key.startswith(passwords.MARK):
            return passwords.reference(key.removeprefix(passwords.MARK).strip())
        if key.startswith("env:"):
            name = key.removeprefix("env:")
            if name not in os.environ:
                raise ProjectError(f"Environment variable is not defined: {name}")
            value = os.environ[name]
            if value:
                self.secrets.add(value)
            return value
        if key in self.variables:
            value = self.variables[key]
        else:
            value = self.variables
            for part in key.split("."):
                try:
                    value = getattr(value, part) if is_dataclass(value) and not part.startswith("_") else value[int(part)] if isinstance(value, (list, tuple)) else value[part]
                except (AttributeError, KeyError, IndexError, ValueError, TypeError) as exc:
                    raise ProjectError(f"Variable is not defined: {key}") from exc
        if secret_name(key):
            self.hide(value)
        return value

    def expand(self, item):
        if isinstance(item, str):
            given = lambda name: "" if (value := self.lookup_variable(name)) is None else value
            match = REFERENCE.fullmatch(item)
            return given(match.group(1)) if match else REFERENCE.sub(lambda hit: str(given(hit.group(1))), item)
        if isinstance(item, list):
            return [self.expand(value) for value in item]
        if isinstance(item, dict):
            return {key: self.expand(value) for key, value in item.items()}
        return item

    def resolve(self, target):
        from .vision import Pattern
        if isinstance(target, Pattern) or (isinstance(target, str) and target.startswith("images.")):
            return {"engine": "vision", "locator": target}
        if isinstance(target, dict) and "engine" in target:
            return target
        if not isinstance(target, str) or not target:
            raise ProjectError("Select an object from the project repository.")
        _, item = self.project.lookup("objects", target)
        return item

    def open_object_page(self, definition, timeout):
        url = definition.get("metadata", {}).get("page_url")
        if not url:
            return timeout
        started, route = time.monotonic(), browser_url(self.project, url)
        if self.web.context is None and not self.web.resume():
            self.web.open()
        if not self.web.stands(route, [definition["locator"], *definition.get("alternatives", [])], min(SAME_PAGE_WAIT, timeout / 2)):
            self.web.open_target_page(route, timeout=max(0.001, timeout - (time.monotonic() - started)))
        remaining = timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise MissingTarget(tr("Nesnenin sayfasını açarken işlem süresi doldu."))
        return remaining

    def appears(self, target, seconds, wanted=True, *, exact=False, **params):
        try:
            self.operate("wait_visible" if wanted else "wait_hidden", target, timeout=max(.05, float(seconds)), stay=True, exact=exact, **params)
        except Exception as exc:
            if isinstance(exc, (MissingTarget, StillThere)) or type(exc).__name__ == "TimeoutError":
                return False
            raise
        return True

    def decide(self, name, target, params):
        if name == "if_visible":
            return self.appears(target, params.pop("seconds", 2), params.pop("visible", True), exact=True, **params)
        if name == "if_text":
            wanted, present = str(params["expected"]), params.get("present", True)
            return (wanted in self._until(float(params.get("seconds", 2)), lambda _: self.web.page_text(), lambda text: (wanted in text) == present)) == present
        if name == "if_variable":
            try:
                value = self.lookup_variable(params["variable"])
            except ProjectError:
                value = None
            return (value is not None and value != "") == params.get("present", True)
        if name == "if_value":
            return compared(params["left"], params.get("compare", "equal"), params.get("right", ""))
        if name == "else":
            return True
        if name == "first":
            if params.get("missed"):
                raise MissingTarget(tr("Alternatiflerin hiçbiri yapılamadı. Ekran görüntüsünde hangisinin olması gerektiğine bak, geç geliyorsa bu adımın bekleme süresini artır."))
            options = params.get("options") or []
            if any(options):
                self._until(float(params.get("seconds", 5)), lambda _: any(map(self.offers, filter(None, options))), bool)
            return options
        if not str(params.get("name") or "x").isidentifier():
            raise ProjectError(tr("Döngünün adında yalnız harf, rakam ve alt çizgi olabilir: {}", params["name"]))
        return rounds(self.project, name, params)

    def meets(self, action, target="", params=None, timeout=None):
        if action in CONDITIONS:
            output = self.action(action, target, params, timeout)
            return bool(output), output, ""
        usual = IMAGE_TIMEOUT if is_image(target) else self.timeout
        limit = patience({"action": action, "condition": True}, usual) if timeout is None else timeout
        former, self.staying = self.staying, True
        try:
            output = self.action(action, target, {key: value for key, value in (params or {}).items() if key != "soft"}, limit)
        except Exception as exc:
            if not (isinstance(exc, (MissingTarget, StillThere, AssertionFailure)) or type(exc).__name__ == "TimeoutError" or action == "library.call" and not isinstance(exc, MISTAKES)):
                raise
            return False, None, str(exc)
        finally:
            self.staying = former
        refused = output is False or isinstance(output, dict) and (output.get("passed") is False or output.get("active") is False)
        return not refused, output, ""

    def looping(self, action, params, items):
        name = loop_name(action, params)
        former = {name: self.variables[name]} if name in self.variables else {}
        for item in items:
            self.variables[name] = item
            yield item
        self.variables.pop(name, None)
        self.variables.update(former)

    def click_if_visible(self, target, *, timeout=None, seconds=2, caption="", **params):
        if not self.appears(target, seconds, **params):
            return False
        if caption and folded(caption) not in self._until(float(seconds), lambda _: self.caption_of(target), lambda text: folded(caption) in text):
            return False
        self.operate("click", target, timeout=timeout, stay=True, **params)
        return True

    def caption_of(self, target):
        return folded(self.operate("caption" if self.resolve(target)["engine"] == "web" else "read_text", target, stay=True))

    def operate(self, name, target, *, timeout=None, stay=False, exact=False, **params):
        if name == "list_count":
            return self.list_count(target, timeout=timeout, **params)
        if name == "click_if_visible":
            return self.click_if_visible(target, timeout=timeout, **params)
        definition, stay = self.resolve(target), stay or self.staying
        engine = definition["engine"]
        timeout = definition.get("timeout", self.timeout) if timeout is None else timeout
        if name == "write" and engine in SEALED_ENGINES and (key := passwords.asked(params.get("value"))):
            params["value"] = passwords.Sealed(key, self.learn)
        self.check_passwords(params)
        if engine == "vision":
            params.pop("must_change", None)
            params.setdefault("region", definition.get("region"))
            return self.vision.perform("write" if name == "append" else name, definition["locator"], timeout=timeout, **params)
        if engine not in {"web", "windows"}:
            raise StepError(f"Unknown object engine: {engine}")
        binding = self.web if engine == "web" else self.windows
        if engine == "web":
            ways = reach_of(definition)
            binding.spot, binding.reach, binding.look = definition.get("place"), ways.get("reach", []), ways.get("look")
            self.healing, binding.lenient, binding.renamed = None, not exact, None
            params["secret"] = secret_object(definition) if name in {"write", "append"} else None
            params = {key: value for key, value in params.items() if key != "secret" or value}
            stay = stay or name in WATCHED and self.web.context is not None and not self.web.blank()
            timeout = timeout if stay and self.web.context is not None else self.open_object_page(definition, timeout)
        else:
            params.pop("must_change", None)
        locators = [definition["locator"], *definition.get("alternatives", [])]
        if name == "highlight":
            if engine == "web":
                return binding.highlight(locators[0], alternatives=locators[1:], timeout=timeout)
            from .geometry import Region
            bounds = binding.perform("bounds", locators, timeout=timeout)
            return binding.highlight(Region(*bounds))
        if name == "screenshot" and engine == "windows":
            from .geometry import Region
            bounds = binding.perform("bounds", locators, timeout=timeout)
            self.vision.screenshot(params["value"], Region(*bounds))
            return params["value"]
        if name == "drag" and engine == "web":
            destination = self.resolve(params["destination"])
            if destination["engine"] != "web":
                raise StepError("Both drag targets must use the same engine.")
            route = destination.get("metadata", {}).get("page_url")
            if route and not self.web.stands(browser_url(self.project, route), [destination["locator"], *destination.get("alternatives", [])], SAME_PAGE_WAIT):
                raise StepError(tr("Sürükleme hedefleri aynı web sayfasında olmalı."))
            params["destination"] = [destination["locator"], *destination.get("alternatives", [])]
        try:
            result = binding.perform(name, locators, timeout=timeout, **params)
            if engine == "web" and binding.healed:
                binding.healed, self.healing = False, binding.moved
                self.warn(tr("Nesnenin sayfadaki yeri değişmiş. Metninden ve adresinden yeniden bulundu."))
            if engine == "web" and binding.renamed:
                self.renamed = binding.renamed
            return self.concealed(result)
        except MissingTarget:
            if not definition.get("fallback") or isinstance(params.get("value"), passwords.Sealed):
                raise
            fallback_params = {key: value for key, value in params.items() if key != "region"}
            return self.vision.perform(name, definition["fallback"], region=definition.get("region"),
                                       timeout=timeout, **fallback_params)

    def elsewhere(self, target):
        try:
            definition = self.resolve(target)
            url = (definition.get("metadata") or {}).get("page_url")
            if definition["engine"] != "web" or not url or self.web.context is None:
                return ""
            route = browser_url(self.project, url)
            if self.web.stands(route, [definition["locator"], *definition.get("alternatives", [])], 0):
                return ""
            return tr("Nesnenin sayfası açık değil. Beklenen: {}. Açık olan: {}. Önce o sayfaya giden bir adım ekle.", route.split("?")[0], self.web.active().url.split("?")[0])
        except (AutomationError, ProjectError):
            return ""

    def log(self, message):
        self.emit({"type": "log", "level": "INFO", "message": self.redact(str(message))})

    def assertion(self, expected, actual, *, comparison="equal", soft=False, note=""):
        successful = {
            "equal": lambda: actual == expected,
            "contains": lambda: str(expected) in str(actual),
            "range": lambda: expected[0] <= actual <= expected[1],
            "minimum": lambda: actual >= expected,
        }[comparison]()
        if not successful:
            error = AssertionFailure(expected, actual, note)
            if not soft:
                raise error
            self.soft_failures.append(error)
        return {"expected": expected, "actual": actual, "passed": successful, "soft": soft, **({"note": note} if note and not successful else {})}

    def _assert_action(self, name, target, timeout, params):
        soft = params.pop("soft", False)
        expected = params.pop("expected", True)
        comparison, note = "equal", ""
        if name == "equal":
            actual = params["actual"]
            if type(actual) is not type(expected) and isinstance(actual, (str, int, float)) and str(actual).strip() == str(expected).strip():
                actual = expected
        elif name == "range":
            expected = [number(params["minimum"]), number(params["maximum"])]
            actual, comparison = number(params["actual"]), "range"
        elif name in {"url", "title", "url_contains", "title_contains", "page_text"}:
            read = {"url": lambda _: self.web.now().url, "title": lambda _: self.web.title(),
                    "page_text": lambda _: self.web.page_text()}[name.removesuffix("_contains")]
            comparison = "equal" if name in {"url", "title"} else "contains"
            wanted = str(expected)
            actual = self._until(timeout, read, lambda text: wanted in text if comparison == "contains" else text == expected)
            if name == "page_text":
                actual = wanted if wanted in actual else tr("Yazı sayfada yok")
        elif name == "page_text_absent":
            wanted = str(expected)
            found = wanted in self._until(timeout, lambda _: self.web.page_text(), lambda text: wanted not in text)
            expected, actual = tr("“{}” görünmüyor", wanted), tr("“{}” görünüyor", wanted) if found else tr("“{}” görünmüyor", wanted)
        elif name == "dialog":
            wanted, comparison = str(expected), "contains"
            actual = self._until(timeout, lambda _: self.web.dialog_text(fresh=True), lambda text: bool(text) and wanted in text) or tr("Kutu çıkmadı")
        elif name == "file":
            expected = bool(expected)
            actual = self._until(timeout, lambda _: self._newest(params["path"]) is not None, lambda found: found == expected)
            note = tr("“{}” dosyası yok.", params["path"]) if expected else tr("“{}” dosyası hâlâ duruyor.", params["path"])
        elif name == "pdf_text":
            wanted, read = str(expected), self._pdf(params["path"], timeout)
            found = squeezed(wanted) in squeezed(read)
            expected, actual = tr("“{}” PDF’te var", wanted), tr("“{}” PDF’te var", wanted) if found else tr("“{}” PDF’te yok", wanted)
            note = tr("“{}” PDF’te yok. Okunan yazı: {}", wanted, service.shown(read))
        elif name == "request":
            return self._answer(params, timeout, expected, soft)
        elif name == "window_exists":
            actual = self.windows.window(target, **params).wait(timeout, self.checkpoint)
        elif name == "image":
            actual = self._until(timeout, lambda _: self.vision.perform("exists", target, **params), bool)
        elif name == "similarity":
            expected, comparison = percent(expected), "minimum"
            actual = round(self.vision.perform("similarity", target, timeout=timeout, similarity=min(expected, 50), **params) * 100, 1)
        elif name == "ocr":
            wanted = str(expected)
            read = self._until(timeout, lambda _: self.vision.says(wanted, **params), lambda text: contains(text, wanted))
            actual, comparison = wanted if contains(read, wanted) else read, "contains"
        elif name == "screenshot":
            expected, comparison = percent(expected), "minimum"
            actual = self._until(timeout, lambda _: round(self.compare_images(**params) * 100, 1), lambda score: score >= expected)
        elif name == "audio" and expected in {"match", "no_match"}:
            return self._heard(expected == "match", soft, **params)
        elif name == "audio":
            heard = self._audio("signal", target, timeout, params)
            told = tr("Ses var") if heard["active"] else tr("Ses yok") if heard["after"] is None else tr("Kısa bir ses var")
            found = [heard["source"], tr("{} saniye sonra", lasted(heard["after"]))] if heard["after"] is not None else ()
            actual = f"{told} ({', '.join(filter(None, found))})" if found else told
            return self.assertion(actual if heard["active"] == bool(expected) else tr("Ses var") if expected else tr("Ses yok"), actual, soft=soft)
        elif name == "web_audio":
            actual = self._audio("web_signal", target, timeout, params)["active"]
        elif name == "object_color":
            return self._object_color(target, timeout, expected, soft, **params)
        elif name == "object_image":
            return self._object_image(target, timeout, soft, **params)
        elif name in {"list", "list_colors", "list_same"}:
            return getattr(self, f"_{name}")(target, timeout, expected, soft, **params)
        elif name == "color":
            matches = color_test(expected, params.get("tolerance"), params.get("minimum"))
            actual = self._until(timeout, lambda _: self.vision.color(params.get("region")), matches)
            if matches(actual):
                return {"expected": expected, "actual": actual, "passed": True, "soft": soft}
        elif name == "response":
            expected = 200 if expected is True else int(expected)
            actual = self._answer_code(str(params["url"]), timeout)
        else:
            methods = {"not_exists": "exists", "hidden": "visible", "disabled": "enabled",
                       "text": "read_text", "text_contains": "read_text", "value": "read_value", "value_contains": "read_value",
                       "attribute": "read_attribute", "css": "read_css", "table_rows": "row_count", "table_cell": "cell"}
            if name in {"not_exists", "hidden", "disabled"}:
                expected = False
            if name in {"text_contains", "value_contains"}:
                comparison = "contains"
            operation, hidden = methods.get(name, name), operation_reads(name) and secret_object(self.resolve(target))
            deadline = time.monotonic() + timeout
            while True:
                remaining = max(0.25, deadline - time.monotonic())
                late = time.monotonic() >= deadline
                try:
                    actual = self.operate(operation, target, timeout=remaining, stay=self._standing(), exact=name in EXACT, **params)
                    if actual is False and name in {"disabled", "checked", "selected"} and not self.operate("exists", target, timeout=remaining):
                        actual = None
                except MissingTarget:
                    actual = None
                except Exception as exc:
                    if late or not (shifting(exc) or isinstance(exc, AmbiguousTarget)):
                        raise
                    self.wait(min(0.1, remaining))
                    continue
                if hidden and isinstance(actual, str):
                    self.hide(actual)
                if name == "table_rows":
                    expected = int(expected)
                if name in {"text", "value", "attribute", "css", "table_cell"} and isinstance(actual, str):
                    expected = str(expected)
                if comparison == "contains" and is_image(target) and actual and contains(actual, str(expected)):
                    actual = str(expected)
                same = str(expected) in str(actual) if comparison == "contains" else actual == expected
                if same or time.monotonic() >= deadline:
                    break
                self.wait(min(0.1, remaining))
            note = "" if same else self.elsewhere(target)
        return self.assertion(expected, actual, comparison=comparison, soft=soft, note=note)

    def _standing(self):
        web = self._engines.get("web")
        return bool(web and web.context is not None and not web.blank())

    def _newest(self, path):
        wanted = self.project.path(path)
        if wanted.is_file():
            return wanted
        found = [item for item in wanted.parent.glob(glob.escape(wanted.name).replace("[*]", "*").replace("[?]", "?")) if item.is_file()]
        return max(found, key=lambda item: item.stat().st_mtime, default=None)

    def _pdf(self, path, timeout):
        from .documents import pdf_text
        file = self._until(timeout, lambda _: self._newest(path), bool)
        if file is None:
            raise StepError(tr("PDF dosyası bulunamadı: {}", path))
        return pdf_text(file)

    def _request(self, params, timeout):
        wanted, place = params.pop("status", None), params.pop("field", "")
        headers = params["headers"] = service.headed(params.get("headers"))
        self.hide([part for name, value in headers.items() if secret_header(name) for part in {value, value.split()[-1] if value.split() else ""}])
        code, text = service.ask(timeout=timeout, **params)
        fine = code == int(wanted) if wanted not in (None, "") else 200 <= code < 300
        return code, text, place, fine, str(int(wanted)) if wanted not in (None, "") else "200–299"

    def _ask(self, params, timeout):
        code, text, place, fine, wanted = self._request(params, timeout)
        if not fine:
            raise TargetError(tr("Sunucu {} kodunu gönderdi, beklenen {}. Yanıt: {}", code, wanted, service.shown(text)))
        found = service.picked(text, place)
        if secret_name(place):
            self.hide(found)
        return found

    def _answer(self, params, timeout, expected, soft):
        code, text, place, fine, wanted = self._request(params, timeout)
        if not fine:
            return self.assertion(wanted, code, soft=soft, note=tr("Sunucu {} kodunu gönderdi, beklenen {}. Yanıt: {}", code, wanted, service.shown(text)))
        if expected in (True, None, "") and not place:
            return {"expected": wanted, "actual": code, "passed": True, "soft": soft}
        found = service.picked(text, place)
        if secret_name(place):
            self.hide(found)
        if expected in (True, None, ""):
            return {"expected": place, "actual": service.written(found), "passed": True, "soft": soft}
        said, asked = service.written(found), service.written(expected)
        if isinstance(found, (dict, list)) or not place:
            return self.assertion(asked, asked if asked in said or asked in text else service.shown(said), soft=soft)
        return self.assertion(asked, asked if said.strip() == asked.strip() or isinstance(found, bool) and said == asked.strip().lower() else said, soft=soft)

    @staticmethod
    def _answer_code(url, timeout):
        return service.ask(url, timeout)[0]

    def _until(self, timeout, observe, matches):
        deadline = time.monotonic() + timeout
        while True:
            remaining, late = max(0.25, deadline - time.monotonic()), time.monotonic() >= deadline
            try:
                actual = observe(remaining)
            except Exception as exc:
                if late or not (shifting(exc) or isinstance(exc, AmbiguousTarget)):
                    raise
                self.wait(min(0.1, remaining))
                continue
            if matches(actual) or time.monotonic() >= deadline:
                return actual
            self.wait(min(0.1, remaining))

    def _object_color(self, target, timeout, expected, soft, value="color", tolerance=None, minimum=None):
        expected = hex_color(expected)
        matches = color_test(expected, tolerance, minimum)
        if self.resolve(target)["engine"] != "web":
            raise StepError(tr("Nesne rengi yalnızca web nesnelerinde okunabilir. Ekran rengi kontrolünü kullan."))
        actual = self._until(timeout, lambda remaining: self.operate("read_color", target, timeout=remaining, value=value),
                             matches)
        if matches(actual):
            return {"expected": expected, "actual": actual, "passed": True, "soft": soft}
        return self.assertion(expected, actual, soft=soft)

    def _items(self, target, timeout=None, shapes=False):
        return self.operate("list_items", target, timeout=timeout, **({"shapes": True} if shapes else {}))

    def list_count(self, target, *, timeout=None, value="count", text="", color=""):
        items = [item for item in self._items(target, timeout) if fits(item, text, color)]
        return {"count": lambda: len(items), "colors": lambda: counted_text(counts(items)), "texts": lambda: [item["text"] for item in items]}[value]()

    def _settled(self, timeout, observe, matches, firm):
        former = []

        def twice(found):
            former.append(matches(found))
            return former[-1] and (not firm or former[-2:] == [True, True])
        found = self._until(timeout, observe, twice)
        return found, former[-1]

    def _list(self, target, timeout, expected, soft, text="", color="", compare="some"):
        if compare not in COMPARED:
            raise StepError(tr("Şunlardan birini kullan: {}", ", ".join(COMPARED)))
        wanted = {"some": 1, "none": 0}.get(compare)
        wanted = int(number(expected)) if wanted is None else wanted
        matches = lambda items: COMPARED[compare](sum(fits(item, text, color) for item in items), wanted)
        items, passed = self._settled(timeout, lambda remaining: self._items(target, remaining), matches, compare not in {"some", "least"})
        total, name = sum(fits(item, text, color) for item in items), wanted_name(text, color)
        asked = {"some": tr("“{}” var", name), "none": tr("“{}” yok", name), "exact": tr("{} tane “{}”", wanted, name), "least": tr("en az {} tane “{}”", wanted, name), "most": tr("en çok {} tane “{}”", wanted, name)}[compare]
        found = tr("{} tane “{}”", total, name) if total else tr("“{}” yok", name)
        if passed:
            return {"expected": asked, "actual": found, "passed": True, "soft": soft}
        return self.assertion(asked, found, soft=soft, note=missing_note(items, text, color) if not total else tr("Listede {} tane “{}” var: {}.", total, name, listed(told(item) for item in items if fits(item, text, color))))

    def _list_colors(self, target, timeout, expected, soft):
        wanted = parsed_counts(expected)
        items, passed = self._settled(timeout, lambda remaining: self._items(target, remaining), lambda items: tallied(items, wanted) == wanted, True)
        found = tallied(items, wanted)
        if passed:
            return {"expected": counted_text(wanted), "actual": counted_text(found), "passed": True, "soft": soft}
        return self.assertion(counted_text(wanted), counted_text(found), soft=soft, note=tr("Renk sayıları tutmuyor: {}.", differing(wanted, found)))

    def _list_same(self, target, timeout, expected, soft, destination=None, by="color"):
        if by not in {"count", "color", "text", "shape"}:
            raise StepError(tr("Şunlardan birini kullan: {}", "count, color, text, shape"))
        pair = lambda remaining: (self._items(target, remaining, by == "shape"), self._items(destination, remaining, by == "shape"))
        (here, there), passed = self._settled(timeout, pair, lambda found: unmatched(*found, by) == ([], []), True)
        shown = lambda items: tr("{} tane", len(items)) if by == "count" else counted_text(counts(items)) if by == "color" else listed(map(told, items)) or "0"
        if passed:
            return {"expected": shown(there), "actual": shown(here), "passed": True, "soft": soft}
        spare, lacking = unmatched(here, there, by)
        placed = (lambda item: tr("{} ({}. sırada)", told(item), item["index"] + 1)) if by == "shape" else told
        note = " ".join(filter(None, (tr("Yalnız bu grupta olan: {}.", listed(map(placed, spare))) if spare else "", tr("Yalnız öbür grupta olan: {}.", listed(map(placed, lacking))) if lacking else "", unread([*here, *there]) if by == "shape" else "")))
        return self.assertion(shown(there), shown(here) + (tr(" (sayılar aynı, öğeler farklı)") if shown(there) == shown(here) else ""), soft=soft, note=note)

    def _object_image(self, target, timeout, soft, reference, minimum=95):
        import tempfile
        from .vision import _bgr, closest_agreement, read_image
        minimum = float(minimum)
        if not 0 < minimum <= 100:
            raise ValueError(tr("En az benzerlik 0 ile 100 arasında olmalı."))
        path = self.project.path(reference)
        if not path.is_file():
            raise StepError(tr("Referans görsel yok. Önce nesnenin şu anki hâlini referans yap."))
        origin = _bgr(read_image(path))
        size = lambda image: tr("{} × {} px", image.shape[1], image.shape[0])
        options = {"highlight": False} if self.resolve(target)["engine"] == "web" else {}
        with tempfile.TemporaryDirectory(prefix="rpa-image-") as folder:
            capture = str(Path(folder) / "object.png")

            def observe(remaining):
                self.operate("screenshot", target, timeout=max(remaining, 1), value=capture, **options)
                image = _bgr(read_image(capture))
                return size(image), closest_agreement(origin, image)

            dimensions, score = self._until(timeout, observe, lambda found: found[1] is not None and found[1] >= minimum)
        if score is None:
            return self.assertion(tr("{} boyutunda görsel", size(origin)), tr("{} boyutunda görsel", dimensions), soft=soft)
        if score >= minimum:
            return {"expected": tr("en az %{}", format(minimum, "g")), "actual": f"%{score:.1f}", "passed": True, "soft": soft}
        return self.assertion(tr("en az %{} benzerlik", format(minimum, "g")), tr("%{} benzerlik", format(score, ".1f")), soft=soft)

    def _audio(self, name, target, timeout, params):
        from .audio import measure
        if name == "signal":
            return measure(checkpoint=self.checkpoint, owners=self.browser_owners, **params)
        definition = self.resolve(target)
        if definition["engine"] != "web":
            raise ProjectError("Select a web media object.")
        return self.operate("media_signal", definition, timeout=timeout, **params)

    def _heard(self, wanted, soft, sound, seconds=10, similarity=80, since="acted", process=None):
        from .app_sound import shown_app
        from .hearing import RATE, recorded
        record, voice = recorded(self.project, str(sound))
        ear, minimum = self.listen(process or ""), percent(similarity)
        if not 1 <= minimum <= 100:
            raise ValueError(tr("En az benzerlik 1 ile 100 arasında olmalı."))
        if self.guarded:
            self.guarded["until"] += voice.length / RATE
        start = {"now": None, "test": ear.began}.get(since, self.acted)
        found = ear.hunt(voice, ear.index(start), float(seconds), minimum / 100, self.checkpoint)
        name, score = record.get("name") or record["key"], int(found["score"] * 100)
        played, matched = tr("“{}” çaldı", name), found["score"] >= minimum / 100
        result = tr("{}, benzerlik %{}", played, score) if matched else tr("“{}” çalmadı", name)
        if matched == wanted:
            return {"expected": played if wanted else result, "actual": result, "passed": True, "soft": soft}
        note = tr("“{}” bu sürede çaldı, benzerlik %{}.", name, score) if matched else tr("“{}” çalmadı. En çok benzeyen ses %{}, istenen en az %{}.", name, score, format(minimum, "g")) if found["loud"] else tr("“{}” çalmadı. Bu sürede hiç ses duyulmadı: {}.", name, shown_app(process)) if process else tr("“{}” çalmadı. Bu sürede bilgisayardan hiç ses çıkmadı.", name)
        return self.assertion(played if wanted else tr("“{}” çalmadı", name), result, soft=soft, note=note)

    def compare_images(self, reference, actual=None, region=None):
        from .vision import _bgr, image_agreement, read_image
        origin = _bgr(read_image(self.project.path(reference)))
        observed = (_bgr(read_image(self.project.path(actual))) if actual else self.vision.screenshot(region=region))
        if origin.shape != observed.shape:
            return 0.0
        return image_agreement(origin, observed) / 100

    def library(self, target, args=(), kwargs=None):
        module, dot, name = target.partition(".")
        if not dot or not module.isidentifier() or not name.isidentifier() or name.startswith("_"):
            raise ProjectError("Use library_name.function_name.")
        if module not in self._libraries:
            path = self.project.path(f"libraries/{module}.py")
            spec = importlib.util.spec_from_file_location(f"_studio_library_{module}", path)
            if not path.is_file() or spec is None or spec.loader is None:
                raise ProjectError(f"Library not found: {module}")
            loaded = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = loaded
            try:
                spec.loader.exec_module(loaded)
            finally:
                sys.modules.pop(spec.name, None)
            self._libraries[module] = loaded
        action = getattr(self._libraries[module], name, None)
        if not callable(action):
            raise ProjectError(f"Library function not found: {target}")
        return action(*args, **(kwargs or {}))

    def offers(self, option):
        if "target" in option:
            return self.visible_now(option["target"])
        return "web" in self._engines and self.web.context is not None and str(option["text"]) in self.web.page_text()

    def either(self, target, spare, timeout, params):
        started, seen = time.monotonic(), None
        timeout = min(timeout, float(params.get("seconds", timeout)))
        engines = [self.resolve(place)["engine"] for place in (target, spare)]
        if engines[0] == "web" and not (self.staying and self.web.context is not None):
            self.open_object_page(self.resolve(target), timeout)
        while True:
            self.checkpoint()
            left = started + timeout - time.monotonic()
            if self.visible_now(target, here=True):
                return target, max(LEAST_LEFT, left), params
            if self.visible_now(spare, here=True):
                seen = seen or time.monotonic()
                if left <= 0 or time.monotonic() - seen >= SPARE_WAIT:
                    self.spared = "used"
                    self.log(tr("Asıl hedef bulunamadı, yedeği kullanıldı."))
                    return spare, max(LEAST_LEFT, left), params if engines[0] == engines[1] != "vision" else {key: value for key, value in params.items() if key in SPARE_PARAMS}
            if left <= 0:
                self.spared = "missing"
                return target, LEAST_LEFT, {**params, **({"seconds": LEAST_LEFT} if "seconds" in params else {})}
            self.rest(.1)

    def visible_now(self, target, here=False):
        definition = self.resolve(target)
        engine, locators = definition["engine"], [definition["locator"], *definition.get("alternatives", [])]
        try:
            if engine == "vision":
                return bool(self.vision.perform("exists", definition["locator"], timeout=0, region=definition.get("region")))
            if engine == "windows":
                return bool(self.windows.perform("visible", locators, timeout=0))
            if self.web.context is None and not self.web.resume():
                return False
            url = definition.get("metadata", {}).get("page_url")
            if url and not here and browser_url(self.project, url) != self.web.active().url:
                return False
            self.web.lenient = True
            return bool(self.web.perform("visible", locators, timeout=.2, highlight=False))
        except (Cancelled, KeyboardInterrupt):
            raise
        except Exception:
            return False

    def wait(self, seconds, until_next=False, until=None):
        if seconds < 0:
            raise StepError("Wait duration cannot be negative.")
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.checkpoint()
            if until and self.visible_now(until):
                break
            self.rest(min(0.05, max(0, deadline - time.monotonic())))
        self.forget_aim()

    def rest(self, seconds):
        web = self._engines.get("web")
        if not (web and hasattr(web, "pulse") and web.pulse(seconds)):
            time.sleep(max(0, seconds))

    def forget_aim(self):
        for name in {"web", "vision"}.intersection(self._engines):
            self._engines[name].forget_aim()

    def action(self, action, target="", params=None, timeout=None):
        self.checkpoint()
        if not action:
            raise ProjectError(tr("Bu adım boş. İşlemini seç veya adımı sil."))
        if action not in ACTIONS:
            raise ProjectError(f"Unknown automation action: {action}")
        params = self.measured(action, self.expand(params or {}))
        target = self.expand(target)
        domain, name = action.split(".", 1)
        spare, self.spared = params.pop("fallback", None), ""
        self.check_passwords(target, params if action != "object.write" else {key: value for key, value in params.items() if key != "value"})
        self.forget_aim()
        timeout = (IMAGE_TIMEOUT if is_image(target) else self.timeout) if timeout is None else float(measured(timeout))
        if timeout <= 0:
            raise ProjectError("Action timeout must be positive.")
        if domain in {"web", "object", "vision", "windows"} and not name.startswith(STILL):
            self.acted = time.perf_counter()
        with self.guarding(domain, timeout, params):
            if spare:
                target, timeout, params = self.either(target, spare, timeout, params)
            if name in STIRRING and domain != "assert" and "web" in self._engines and hasattr(self.web, "stir"):
                self.web.stir()
            return self.concealed(self._act(action, domain, name, target, timeout, params))

    @staticmethod
    def measured(action, params):
        result = dict(params)
        for key, value in params.items():
            if isinstance(value, str) and value.strip() and (key in MEASURES and action != "assert.range" or (action, key) in MEASURED):
                result[key] = measured(value)
            if key in COUNTS and isinstance(result[key], float) and result[key].is_integer():
                result[key] = int(result[key])
        return result

    def _act(self, action, domain, name, target, timeout, params):
        if action in PICTURES:
            return self.picture(action, target, timeout, params)
        if domain == "assert":
            return self._assert_action(name, target, timeout, params)
        if domain == "audio":
            return self._audio(name, target, timeout, params)
        if domain == "object":
            if name in {"download", "upload"}:
                supplied = params["value"]
                values = supplied if isinstance(supplied, list) else [supplied]
                resolved = [str(self.project.path(value)) for value in values]
                if name == "upload" and (absent := next((value for value, path in zip(values, resolved) if not Path(path).is_file()), None)):
                    raise StepError(tr("Yüklenecek dosya bulunamadı: {}", absent))
                params["value"] = resolved if isinstance(supplied, list) else resolved[0]
            private = name in {"write", "append", "read_value", "read_attribute", "read_text"} and secret_object(self.resolve(target))
            if private and "value" in params and name in {"write", "append"}:
                self.hide(str(params["value"]))
            result = self.operate(name, target, timeout=timeout, **params)
            if private and isinstance(result, str) and name != "read_text":
                self.hide(result)
            return result
        if domain == "web":
            if name == "open":
                if params.get("profile"):
                    params["profile"] = self.project.path(params["profile"])
                opened = self.web.open(**params)
                if self.profile.get("start"):
                    self.web.navigate(browser_url(self.project, str(self.expand(self.profile["start"]))))
                return opened
            if name == "url":
                return self.web.now().url
            if name == "pdf":
                params["path"] = self.project.path(params["path"])
            if name in {"navigate", "recorded_page", "tab"} and params.get("url"):
                params["url"] = browser_url(self.project, params["url"])
            if name == "close":
                self.finish()
            if self.web.context is not None:
                if name == "close" and self.more and self.web.kept:
                    return self.web.retire()
                self.web.context.set_default_timeout(timeout * 1000)
                if name in {"recorded_page", "wait_load", "wait_text", "tab"}:
                    params["timeout"] = timeout
                try:
                    result = getattr(self.web, name)(**params)
                    if name == "storage":
                        self._hide_stored(params, result)
                    return result
                finally:
                    if self.web.context is not None:
                        self.web.context.set_default_timeout(self.timeout * 1000)
            return getattr(self.web, name)(**params)
        if domain == "vision":
            if name in {"ocr", "color"}:
                return getattr(self.vision, name)(**params)
            if name == "video_find":
                return self.vision.video_find(target, timeout=timeout, **params)
            if name == "compare":
                return round(self.compare_images(**params) * 100, 1)
            if name == "click_text":
                params["how"] = params.pop("operation", "click")
            return self.vision.perform(name, target, timeout=timeout, **params)
        if domain == "windows":
            if name == "window":
                options = {key: params.pop(key) for key in ("exact", "process") if key in params}
                window = self.windows.window(target, **options)
                operation = params.pop("operation")
                params = {key: value for key, value in params.items() if key in WINDOW_VALUES.get(operation, ())}
                if operation not in {"move", "resize", "maximize", "minimize", "restore", "focus", "close", "bounds", "exists"}:
                    raise ProjectError(f"Unknown window operation: {operation}")
                if operation == "exists":
                    return window.exists()
                window.wait(timeout, self.checkpoint)
                return window.operate(operation, self.checkpoint, **params)
            if name == "launch" and str(params["executable"]).startswith("project:"):
                params["executable"] = str(self.project.path(params["executable"].removeprefix("project:")))
            return getattr(self.windows, name)(**params)
        if action == SHARED:
            if self.include is None:
                raise StepError(tr("Adım seti yalnız bir testin içinde çalışır."))
            return self.include(params["shared"])
        if domain == "flow":
            return self.decide(name, target, params)
        if name == "pdf_text":
            return self._pdf(params["path"], timeout)
        if name == "request":
            return self._ask(params, timeout)
        if name == "line":
            return made.line(self.project.path(params.pop("path")), **params)
        if domain == "data":
            return getattr(made, name)(**params)
        if domain == "library":
            return self.library(target, **params)
        if name == "log":
            return self.log(**params)
        if name == "wait":
            return self.wait(**params)
        self.variables[params["name"]] = params["value"]
        return params["value"]

    def _hide_stored(self, params, result):
        if params.get("area") == "cookies" and isinstance(result, list):
            self.hide([item.get("value") for item in result if isinstance(item, dict) and len(str(item.get("value") or "")) >= 6])
        elif isinstance(result, str) and secret_name(params.get("key") or ""):
            self.hide(result)

    def picture(self, action, target, timeout, params):
        kept, self.asked = (str(params.pop(key, None) or "").strip() for key in (PICTURES[action], "note"))
        kept = kept if not kept or Path(kept).suffix else f"{kept}.png"
        final = self.project.path(kept) if kept else None
        usual = f"screenshots/{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10 ** 9}.png"
        place = self.picture_place or (final if final and final.suffix.lower() == ".png" else self.project.path(usual))
        place.parent.mkdir(parents=True, exist_ok=True)
        if action == "object.screenshot":
            self.operate("screenshot", target, timeout=timeout, value=str(place), **params)
        else:
            (self.web if action == "web.screenshot" else self.vision).screenshot(place, **params)
        if final and final != place:
            from .vision import read_image, write_image
            write_image(final, read_image(place))
            if not self.picture_place:
                place.unlink()
        return kept or (self.project.relative(place) if place.is_relative_to(self.project.root) else "")

    def screenshot_failure(self, relative, screen=False):
        return relative if self.shoot(relative, screen) else None

    def shoot(self, place, screen=False):
        try:
            if not screen and "web" in self._engines and self.web.page and not self.web.page.is_closed():
                path, source, find = place if isinstance(place, Path) else self.project.path(place), self.web, web_mark
            elif screen or {"windows", "vision"}.intersection(self._engines):
                path, source, find = place if isinstance(place, Path) else self.project.path(place), self.vision, screen_mark
            else:
                return False
            source.screenshot(path)
            try:
                stamp(path, find(source))
            except Exception as exc:
                self.log(f"Mark unavailable: {exc}")
        except Exception as exc:
            self.log(f"Screenshot unavailable: {exc}")
            return False
        return True
