"""Convenience API for Python automation scripts and project libraries."""
from __future__ import annotations

from contextlib import contextmanager

from app.bootstrap import prepare
from .errors import AutomationError, AssertionFailure
from .geometry import Region
from .objects import Durum, nesne
from .runtime import current
from .steps import LOOPS
from .vision import Pattern, Match
from .windows import Window

prepare()


def open_browser(browser: str = "chrome", **options):
    """Open an isolated browser session using an installed browser."""
    return current().action("web.open", params={"browser": browser, **options})


def navigate(url: str):
    """Navigate to a URL or a project-relative project: URI."""
    return current().action("web.navigate", params={"url": url})


def click(target, **options):
    """Click a unique logical object or image pattern."""
    return current().operate("click", target, **options)


def write(target, value: str, *, timeout: float | None = None):
    """Replace the target field value."""
    return current().action("object.write", target, {"value": value}, timeout)


def select(target, value, *, by: str = "label"):
    """Select a dropdown option by label, value or index."""
    return current().operate("select", target, value=value, by=by)


def read_text(target):
    return current().operate("read_text", target)


def read_value(target):
    return current().operate("read_value", target)


def wait_visible(target, timeout: float | None = None):
    return current().operate("wait_visible", target, timeout=timeout)


def wait_hidden(target, timeout: float | None = None):
    return current().operate("wait_hidden", target, timeout=timeout)


def exists(target) -> bool:
    return current().operate("exists", target)


def expect_visible(target, *, soft: bool = False, timeout: float | None = None):
    return current().action("assert.visible", target, {"soft": soft}, timeout)


def expect_text(target, expected: str, *, soft: bool = False, timeout: float | None = None):
    return current().action("assert.text", target, {"expected": expected, "soft": soft}, timeout)


def expect_equal(expected, actual, *, soft: bool = False):
    return current().assertion(expected, actual, soft=soft)


def maximize_window(title: str | None = None):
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


def set_zoom(percent: int = 100):
    return current().web.zoom(percent)


def find(pattern, *, region=None, timeout: float = 0) -> Match:
    return current().vision.perform("find", pattern, region=region, timeout=timeout)


def var(name: str):
    """Get a scoped or env: variable."""
    return current().lookup_variable(name)


def log(message):
    current().log(message)


def action(name: str, target="", *, timeout: float | None = None, condition: bool = False, **params):
    """Call any registered action from a Python test."""
    runtime = current()
    if condition:
        return runtime.meets(name, target, params, timeout)[0]
    result = runtime.action(name, target, params, timeout)
    return runtime.looping(name, params, result) if name in LOOPS else result


def library(name: str, *args, **kwargs):
    return current().library(name, args, kwargs)


@contextmanager
def step(description: str):
    """Write a structured Python step to the active test report."""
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
