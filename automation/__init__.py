from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from app.bootstrap import prepare
from .errors import AutomationError, AssertionFailure
from .geometry import Region
from .objects import Durum, nesne
from .labels import action_label
from .names import record_name
from .runtime import current
from .steps import LOOPS
from .vision import Pattern, Match
from .windows import Window

prepare()


def subject(target):
    if isinstance(target, Pattern):
        return Path(str(target.file)).name
    try:
        return record_name(current().project.lookup("objects", target)[1]) if isinstance(target, str) and target else ""
    except (OSError, ValueError):
        return target


def told(key, named=True):
    def wrap(call):
        @wraps(call)
        def run(*arguments, **options):
            runtime = current()
            if runtime.python_step is None or runtime.telling:
                return call(*arguments, **options)
            first = arguments[0] if arguments else next(iter(options.values()), "")
            label = action_label(key or first)
            about = subject(arguments[1] if len(arguments) > 1 else options.get("target", "")) if not key else subject(first) if named else ""
            with runtime.python_step(": ".join(filter(None, (label, str(about))))):
                return call(*arguments, **options)
        return run
    return wrap


@told("web.open", False)
def open_browser(browser="chrome", **options):
    return current().action("web.open", params={"browser": browser, **options})


@told("web.navigate")
def navigate(url):
    return current().action("web.navigate", params={"url": url})


@told("object.click")
def click(target, **options):
    return current().operate("click", target, **options)


@told("object.write")
def write(target, value, *, timeout=None):
    return current().action("object.write", target, {"value": value}, timeout)


@told("object.select")
def select(target, value, *, by="label"):
    return current().operate("select", target, value=value, by=by)


@told("object.read_text")
def read_text(target):
    return current().operate("read_text", target)


@told("object.read_value")
def read_value(target):
    return current().operate("read_value", target)


@told("object.wait_visible")
def wait_visible(target, timeout=None):
    return current().operate("wait_visible", target, timeout=timeout)


@told("object.wait_hidden")
def wait_hidden(target, timeout=None):
    return current().operate("wait_hidden", target, timeout=timeout)


@told("object.exists")
def exists(target):
    return current().operate("exists", target)


@told("assert.visible")
def expect_visible(target, *, soft=False, timeout=None):
    return current().action("assert.visible", target, {"soft": soft}, timeout)


@told("assert.text")
def expect_text(target, expected, *, soft=False, timeout=None):
    return current().action("assert.text", target, {"expected": expected, "soft": soft}, timeout)


@told("assert.equal", False)
def expect_equal(expected, actual, *, soft=False):
    return current().assertion(expected, actual, soft=soft)


@told("web.window", False)
def maximize_window(title=None):
    if title:
        return Window(title).maximize()
    page = current().web.active()
    session = page.context.new_cdp_session(page)
    try:
        window = session.send("Browser.getWindowForTarget")
        return session.send("Browser.setWindowBounds", {
            "windowId": window["windowId"], "bounds": {"windowState": "maximized"}})
    finally:
        session.detach()


@told("web.zoom", False)
def set_zoom(percent=100):
    return current().web.zoom(percent)


@told("vision.find")
def find(pattern, *, region=None, timeout=0):
    return current().vision.perform("find", pattern, region=region, timeout=timeout)


def var(name):
    return current().lookup_variable(name)


def log(message):
    current().log(message)


@told("")
def action(name, /, target="", *, timeout=None, condition=False, **params):
    runtime = current()
    if condition:
        return runtime.meets(name, target, params, timeout)[0]
    result = runtime.action(name, target, params, timeout)
    return runtime.looping(name, params, result) if name in LOOPS else result


@told("runtime.library")
def library(name, *args, **kwargs):
    return current().library(name, args, kwargs)


@contextmanager
def step(description):
    runtime = current()
    if runtime.python_step is None:
        yield
    else:
        with runtime.python_step(description):
            yield


__all__ = ["Region", "Pattern", "Match", "Window", "open_browser", "navigate", "click", "write",
           "select", "read_text", "read_value", "exists", "wait_visible", "wait_hidden",
           "expect_visible", "expect_text", "expect_equal", "maximize_window", "set_zoom",
           "Durum", "nesne", "find", "var", "log", "step", "action", "library", "AutomationError", "AssertionFailure"]
