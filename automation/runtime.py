"""The independent automation session used by structured and Python tests."""
from __future__ import annotations

import contextvars
import importlib.util
import json
import os
import re
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
from pathlib import Path
from urllib.request import urlopen

from app.projects.project import ProjectError, browser_url, read_json
from . import values as made
from .actions import ACTIONS, PICTURES
from .aim import screen_mark, stamp, web_mark
from .colors import color_test, hex_color
from .errors import AutomationError, AssertionFailure, Cancelled, MissingTarget, NoPage
from .flow import compared, number, rounds
from .operations import IMAGE_TIMEOUT, WINDOW_VALUES, is_image
from .run_profile import browser_config
from .screen_text import contains
from .steps import CONDITIONS, SHARED, loop_name, patience, reach_of
from app.language import tr

_ACTIVE = contextvars.ContextVar("rpa_studio_runtime")
_REFERENCE = re.compile(r"\$\{([\w.:-]+)}")
SAME_PAGE_WAIT = 2
MISTAKES = (Cancelled, ProjectError, NoPage, AttributeError, NameError, TypeError, ImportError)
_SECRET_WORDS = re.compile(r"secret|password|(?:^|[_.-])pwd(?:$|[_.-])|token|credential|api[_-]?key|parola|[sş]ifre", re.I)


def current():
    try:
        return _ACTIVE.get()
    except LookupError as exc:
        raise AutomationError("Run this script inside a Studio automation session.") from exc


def percent(value):
    value = 95 if value is True or value is None else float(value)
    return value * 100 if value <= 1 else value


def string_values(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (tuple, list)):
        for child in value:
            yield from string_values(child)
    elif isinstance(value, dict):
        for child in value.values():
            yield from string_values(child)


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
        self.secrets = set()
        self._engines = {}
        if web_session is not None:
            self._engines["web"] = web_session
        self._libraries = {}
        self.more = self.telling = False
        self.soft_failures = []
        self.python_step = None
        self.names = self.healing = self.include = self.picture_place = None
        self.asked = ""
        self.staying = False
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

    def close(self):
        for engine in reversed(list(self._engines.values())):
            try:
                getattr(engine, "release", engine.close)()
            except Exception as exc:
                self.emit({"type": "log", "level": "WARNING", "message": self.redact(str(exc))})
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
            for name in ("quiet_prompts", "decline_cookie_notices"):
                if key := os.environ.get("RPA_STUDIO_WEB_" + name.upper()):
                    config[name] = key == "1"
            self._engines["web"] = Web(headless=self.headless, timeout=self.timeout, config=config,
                                       checkpoint=self.checkpoint)
        return self._engines["web"]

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

    def redact(self, value):
        if is_dataclass(value):
            return self.redact(asdict(value))
        if isinstance(value, bytes):
            return f"<{len(value)} bytes>"
        if isinstance(value, str):
            for secret in sorted(self.secrets, key=len, reverse=True):
                if len(secret) < 3:
                    if value == secret:
                        return "***"
                else:
                    value = value.replace(secret, "***")
            return value
        if isinstance(value, dict):
            return {str(key): "***" if _SECRET_WORDS.search(str(key)) else self.redact(item)
                    for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [self.redact(item) for item in value[:1000]]
        if value is None or type(value) in {bool, int, float}:
            return value
        if hasattr(value, "shape"):
            return f"<image {value.shape}>"
        return self.redact(str(value))

    def keep(self, name, value):
        self.variables[name] = value
        if _SECRET_WORDS.search(name):
            self.secrets.update(item for item in string_values(value) if item)

    def lookup_variable(self, key):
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
        if _SECRET_WORDS.search(key):
            self.secrets.update(item for item in string_values(value) if item)
        return value

    def expand(self, item):
        if isinstance(item, str):
            match = _REFERENCE.fullmatch(item)
            if match:
                return self.lookup_variable(match.group(1))
            return _REFERENCE.sub(lambda hit: str(self.lookup_variable(hit.group(1))), item)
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

    def appears(self, target, seconds, wanted=True, **params):
        try:
            self.operate("wait_visible" if wanted else "wait_hidden", target, timeout=max(.05, float(seconds)), stay=True, **params)
        except Exception as exc:
            if isinstance(exc, MissingTarget) or type(exc).__name__ == "TimeoutError":
                return False
            raise
        return True

    def decide(self, name, target, params):
        if name == "if_visible":
            return self.appears(target, params.pop("seconds", 2), params.pop("visible", True), **params)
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
        if not str(params.get("name") or "x").isidentifier():
            raise ProjectError(tr("Tekrarın adında yalnız harf, rakam ve alt çizgi olabilir: {}", params["name"]))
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
        except MISTAKES:
            raise
        except Exception as exc:
            if isinstance(exc, ValueError) and action != "library.call":
                raise
            return False, None, str(exc)
        finally:
            self.staying = former
        refused = output is False or isinstance(output, dict) and (output.get("passed") is False or output.get("active") is False)
        return not refused, output, ""

    def looping(self, action, params, items):
        name = loop_name(action, params)
        for item in items:
            self.variables[name] = item
            yield item
        self.variables.pop(name, None)

    def click_if_visible(self, target, *, timeout=None, seconds=2, **params):
        if not self.appears(target, seconds, **params):
            return False
        self.operate("click", target, timeout=timeout, stay=True, **params)
        return True

    def operate(self, name, target, *, timeout=None, stay=False, **params):
        if name == "click_if_visible":
            return self.click_if_visible(target, timeout=timeout, **params)
        definition, stay = self.resolve(target), stay or self.staying
        engine = definition["engine"]
        timeout = definition.get("timeout", self.timeout) if timeout is None else timeout
        if engine == "vision":
            params.pop("must_change", None)
            params.setdefault("region", definition.get("region"))
            return self.vision.perform(name, definition["locator"], timeout=timeout, **params)
        if engine not in {"web", "windows"}:
            raise AutomationError(f"Unknown object engine: {engine}")
        binding = self.web if engine == "web" else self.windows
        if engine == "web":
            binding.spot, binding.reach = definition.get("place"), reach_of(definition).get("reach", [])
            self.healing = None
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
                raise AutomationError("Both drag targets must use the same engine.")
            route = destination.get("metadata", {}).get("page_url")
            if route and not self.web.stands(browser_url(self.project, route), [destination["locator"], *destination.get("alternatives", [])], SAME_PAGE_WAIT):
                raise AutomationError(tr("Sürükleme hedefleri aynı web sayfasında olmalıdır."))
            params["destination"] = [destination["locator"], *destination.get("alternatives", [])]
        try:
            result = binding.perform(name, locators, timeout=timeout, **params)
            if engine == "web" and binding.healed:
                binding.healed, self.healing = False, binding.moved
                self.emit({"type": "log", "level": "WARNING", "message": tr("Nesnenin sayfadaki yeri değişmiş. Metninden ve adresinden yeniden bulundu.")})
            return result
        except MissingTarget:
            if not definition.get("fallback"):
                raise
            fallback_params = {key: value for key, value in params.items() if key != "region"}
            return self.vision.perform(name, definition["fallback"], region=definition.get("region"),
                                       timeout=timeout, **fallback_params)

    def log(self, message):
        self.emit({"type": "log", "level": "INFO", "message": self.redact(str(message))})

    def assertion(self, expected, actual, *, comparison="equal", soft=False):
        successful = {
            "equal": lambda: actual == expected,
            "contains": lambda: str(expected) in str(actual),
            "range": lambda: expected[0] <= actual <= expected[1],
            "minimum": lambda: actual >= expected,
        }[comparison]()
        if not successful:
            error = AssertionFailure(expected, actual)
            if not soft:
                raise error
            self.soft_failures.append(error)
        return {"expected": expected, "actual": actual, "passed": successful, "soft": soft}

    def _assert_action(self, name, target, timeout, params):
        soft = params.pop("soft", False)
        expected = params.pop("expected", True)
        comparison = "equal"
        if name == "equal":
            actual = params["actual"]
            if type(actual) is not type(expected) and isinstance(actual, (str, int, float)) and str(actual).strip() == str(expected).strip():
                actual = expected
        elif name == "range":
            expected = [number(params["minimum"]), number(params["maximum"])]
            actual, comparison = number(params["actual"]), "range"
        elif name in {"url", "title", "url_contains", "title_contains", "page_text"}:
            read = {"url": lambda _: self.web.active().url, "title": lambda _: self.web.active().title(),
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
            actual = self._until(timeout, lambda _: self.web.dialog_text(), lambda text: wanted in text) or tr("Kutu çıkmadı")
        elif name == "file":
            wanted, expected = self.project.path(params["path"]), bool(expected)
            present = lambda _: next((True for found in wanted.parent.glob(wanted.name) if found.is_file()), False)
            actual = self._until(timeout, present, lambda found: found == expected)
        elif name == "window_exists":
            actual = self.windows.window(target, **params).wait(timeout, self.checkpoint)
        elif name == "image":
            actual = self._until(timeout, lambda _: self.vision.perform("exists", target, **params), bool)
        elif name == "similarity":
            expected, comparison = percent(expected), "minimum"
            actual = round(self.vision.perform("similarity", target, timeout=timeout, similarity=min(expected, 50), **params) * 100, 1)
        elif name == "ocr":
            wanted = str(expected)
            read = self._until(timeout, lambda _: self.vision.ocr(**params), lambda text: contains(text, wanted))
            actual, comparison = wanted if contains(read, wanted) else read, "contains"
        elif name == "screenshot":
            expected, comparison = percent(expected), "minimum"
            actual = self._until(timeout, lambda _: round(self.compare_images(**params) * 100, 1), lambda score: score >= expected)
        elif name in {"audio", "web_audio"}:
            actual = self._audio("signal" if name == "audio" else "web_signal", target, timeout, params)["active"]
        elif name == "object_color":
            return self._object_color(target, timeout, expected, soft, **params)
        elif name == "object_image":
            return self._object_image(target, timeout, soft, **params)
        elif name == "color":
            matches = color_test(expected, params.get("tolerance"), params.get("minimum"))
            actual = self._until(timeout, lambda _: self.vision.color(params.get("region")), matches)
            if matches(actual):
                return {"expected": expected, "actual": actual, "passed": True, "soft": soft}
        elif name == "response":
            from urllib.error import HTTPError
            expected = 200 if expected is True else int(expected)
            try:
                with urlopen(params["url"], timeout=timeout) as response:
                    actual = response.status
            except HTTPError as exc:
                actual = exc.code
                exc.close()
        else:
            methods = {"not_exists": "exists", "hidden": "visible", "disabled": "enabled",
                       "text": "read_text", "text_contains": "read_text", "value": "read_value", "value_contains": "read_value",
                       "attribute": "read_attribute", "css": "read_css", "table_rows": "row_count", "table_cell": "cell"}
            if name in {"not_exists", "hidden", "disabled"}:
                expected = False
            if name in {"text_contains", "value_contains"}:
                comparison = "contains"
            operation = methods.get(name, name)
            deadline = time.monotonic() + timeout
            while True:
                remaining = max(0.25, deadline - time.monotonic())
                try:
                    actual = self.operate(operation, target, timeout=remaining, **params)
                    if actual is False and name in {"disabled", "checked", "selected"} and not self.operate("exists", target, timeout=remaining):
                        actual = None
                except MissingTarget:
                    actual = None
                if name == "table_rows":
                    expected = int(expected)
                if name in {"value", "attribute", "css", "table_cell"} and isinstance(actual, str):
                    expected = str(expected)
                same = str(expected) in str(actual) if comparison == "contains" else actual == expected
                if same or time.monotonic() >= deadline:
                    break
                self.wait(min(0.1, remaining))
        return self.assertion(expected, actual, comparison=comparison, soft=soft)

    def _until(self, timeout, observe, matches):
        deadline = time.monotonic() + timeout
        while True:
            remaining = max(0.25, deadline - time.monotonic())
            actual = observe(remaining)
            if matches(actual) or time.monotonic() >= deadline:
                return actual
            self.wait(min(0.1, remaining))

    def _object_color(self, target, timeout, expected, soft, value="color", tolerance=None, minimum=None):
        expected = hex_color(expected)
        matches = color_test(expected, tolerance, minimum)
        if self.resolve(target)["engine"] != "web":
            raise AutomationError(tr("Nesne rengi yalnızca web nesnelerinde okunabilir. Ekran rengi kontrolünü kullan."))
        actual = self._until(timeout, lambda remaining: self.operate("read_color", target, timeout=remaining, value=value),
                             matches)
        if matches(actual):
            return {"expected": expected, "actual": actual, "passed": True, "soft": soft}
        return self.assertion(expected, actual, soft=soft)

    def _object_image(self, target, timeout, soft, reference, minimum=95):
        import tempfile
        from .vision import _bgr, closest_agreement, read_image
        minimum = float(minimum)
        if not 0 < minimum <= 100:
            raise ValueError(tr("En az benzerlik 0 ile 100 arasında olmalıdır."))
        path = self.project.path(reference)
        if not path.is_file():
            raise AutomationError(tr("Referans görsel yok. Önce nesnenin şu anki hâlini referans yap."))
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
            return measure(checkpoint=self.checkpoint, **params)
        definition = self.resolve(target)
        if definition["engine"] != "web":
            raise ProjectError("Select a web media object.")
        return self.operate("media_signal", definition, timeout=timeout, **params)

    def compare_images(self, reference, actual=None, region=None):
        import cv2
        import numpy as np
        from .vision import _bgr, read_image
        origin = _bgr(read_image(self.project.path(reference)))
        observed = (_bgr(read_image(self.project.path(actual))) if actual else self.vision.screenshot(region=region))
        if origin.shape != observed.shape:
            return 0.0
        return 1.0 - float(np.mean(cv2.absdiff(origin, observed))) / 255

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

    def visible_now(self, target):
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
            if url and browser_url(self.project, url) != self.web.active().url:
                return False
            return bool(self.web.perform("visible", locators, timeout=.2, highlight=False))
        except (Cancelled, KeyboardInterrupt):
            raise
        except Exception:
            return False

    def wait(self, seconds, until_next=False, until=None):
        if seconds < 0:
            raise AutomationError("Wait duration cannot be negative.")
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.checkpoint()
            if until and self.visible_now(until):
                break
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        self.forget_aim()

    def forget_aim(self):
        for name in {"web", "vision"}.intersection(self._engines):
            self._engines[name].forget_aim()

    def action(self, action, target="", params=None, timeout=None):
        self.checkpoint()
        if not action:
            raise ProjectError(tr("Bu adım boş. İşlemini seç veya adımı sil."))
        if action not in ACTIONS:
            raise ProjectError(f"Unknown automation action: {action}")
        params = self.expand(params or {})
        target = self.expand(target)
        domain, name = action.split(".", 1)
        self.forget_aim()
        timeout = (IMAGE_TIMEOUT if is_image(target) else self.timeout) if timeout is None else float(timeout)
        if timeout <= 0:
            raise ProjectError("Action timeout must be positive.")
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
                params["value"] = resolved if isinstance(supplied, list) else resolved[0]
            if name in {"write", "append"} and isinstance(target, str) and _SECRET_WORDS.search(target):
                self.secrets.add(str(params["value"]))
            return self.operate(name, target, timeout=timeout, **params)
        if domain == "web":
            if name == "open":
                if params.get("profile"):
                    params["profile"] = self.project.path(params["profile"])
                opened = self.web.open(**params)
                if self.profile.get("start"):
                    self.web.navigate(browser_url(self.project, str(self.expand(self.profile["start"]))))
                return opened
            if name == "url":
                return self.web.active().url
            if name == "title":
                return self.web.active().title()
            if name == "pdf":
                params["path"] = self.project.path(params["path"])
            if name in {"navigate", "recorded_page", "tab"} and params.get("url"):
                params["url"] = browser_url(self.project, params["url"])
            if self.web.context is not None:
                if name == "close" and self.more and self.web.kept:
                    return self.web.retire()
                self.web.context.set_default_timeout(timeout * 1000)
                if name in {"recorded_page", "wait_load", "wait_text"}:
                    params["timeout"] = timeout
                try:
                    return getattr(self.web, name)(**params)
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
                raise AutomationError(tr("Ortak adımlar yalnız bir testin içinde çalışır."))
            return self.include(params["shared"])
        if domain == "flow":
            return self.decide(name, target, params)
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
