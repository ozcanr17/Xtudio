"""Windows UI Automation and physical desktop actions."""
from __future__ import annotations

import ctypes
import subprocess
import sys
import threading
import time
import warnings
from ctypes import wintypes

from .errors import AmbiguousTarget, AutomationError, MissingTarget
from .geometry import Region

_COM_THREADS = threading.local()


def _windows_only():
    if sys.platform != "win32":
        raise AutomationError("Windows desktop automation requires a Windows session.")


class Window:
    def __init__(self, title, *, exact=True, process=None):
        self.title, self.exact, self.process = title, exact, process

    def handle(self):
        hits = [entry for entry in Windows.list_windows() if
                (entry["title"] == self.title if self.exact else self.title.casefold() in entry["title"].casefold())
                and (self.process is None or entry["process"] == self.process)]
        if len(hits) != 1:
            raise (AmbiguousTarget if hits else MissingTarget)(f"Window {self.title!r}: found {len(hits)} matches.")
        return hits[0]["handle"]

    def exists(self):
        try:
            self.handle()
        except MissingTarget:
            return False
        return True

    def _wrapper(self):
        return Windows._desktop().window(handle=self.handle()).wrapper_object()

    def focus(self):
        self._wrapper().set_focus()

    def maximize(self):
        ctypes.windll.user32.ShowWindow(self.handle(), 3)

    def minimize(self):
        ctypes.windll.user32.ShowWindow(self.handle(), 6)

    def restore(self):
        ctypes.windll.user32.ShowWindow(self.handle(), 9)

    def close(self):
        ctypes.windll.user32.PostMessageW(self.handle(), 0x10, 0, 0)

    def bounds(self, *, client=False):
        handle = self.handle()
        rect = wintypes.RECT()
        user = ctypes.windll.user32
        if client:
            origin = wintypes.POINT()
            if not user.GetClientRect(handle, ctypes.byref(rect)) or not user.ClientToScreen(handle, ctypes.byref(origin)):
                raise AutomationError("Could not determine client bounds.")
            return Region(origin.x, origin.y, rect.right, rect.bottom)
        if not user.GetWindowRect(handle, ctypes.byref(rect)):
            raise AutomationError("Could not determine window bounds.")
        return Region(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)

    def frame(self):
        handle, rect = self.handle(), wintypes.RECT()
        if ctypes.windll.user32.IsIconic(handle):
            raise AutomationError(f"Window is minimized: {self.title}")
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(handle, 9, ctypes.byref(rect), ctypes.sizeof(rect)):
            return self.bounds()
        return Region(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)

    def raise_up(self):
        handle, user = self.handle(), ctypes.windll.user32
        if user.IsIconic(handle):
            user.ShowWindow(handle, 9)
        user.SetForegroundWindow(handle)

    def region(self):
        return self.bounds()

    def move(self, x, y):
        bounds = self.bounds()
        self._place(x, y, bounds.width, bounds.height)

    def resize(self, width, height):
        bounds = self.bounds()
        self._place(bounds.x, bounds.y, width, height)

    def _place(self, x, y, width, height):
        if min(width, height) < 1:
            raise ValueError("Window dimensions must be positive.")
        if not ctypes.windll.user32.MoveWindow(self.handle(), x, y, width, height, True):
            raise AutomationError("Cannot move or resize this window.")


class Windows:
    def __init__(self, checkpoint=lambda: None):
        _windows_only()
        self.checkpoint = checkpoint
        self.owned = []

    @staticmethod
    def _desktop():
        _windows_only()
        if not getattr(_COM_THREADS, "ready", False):
            # A GUI host or the provider may have initialized this thread as STA already.
            result = ctypes.windll.ole32.CoInitializeEx(None, 0)
            if result < 0 and result != -2147417850:
                raise AutomationError(f"Could not initialize COM for UI Automation: {result:#x}")
            _COM_THREADS.ready = True
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Revert to STA COM threading mode")
            from pywinauto import Desktop
        return Desktop(backend="uia")

    @staticmethod
    def list_windows():
        _windows_only()
        handles = []
        user = ctypes.windll.user32
        enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @enum_proc
        def collect(handle, parameter):
            if user.IsWindowVisible(handle):
                length = user.GetWindowTextLengthW(handle)
                if length:
                    title = ctypes.create_unicode_buffer(length + 1)
                    user.GetWindowTextW(handle, title, len(title))
                    process = wintypes.DWORD()
                    user.GetWindowThreadProcessId(handle, ctypes.byref(process))
                    handles.append({"handle": handle, "title": title.value, "process": process.value})
            return True

        if not user.EnumWindows(collect, 0):
            raise AutomationError("Could not enumerate the desktop.")
        return handles

    def window(self, title, **options):
        return Window(title, **options)

    def launch(self, executable, args=(), cwd=None):
        process = subprocess.Popen([executable, *args], cwd=cwd)
        self.owned.append(process)
        return process.pid

    def close(self):
        for process in self.owned:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
        self.owned.clear()

    def _matches(self, spec):
        if not isinstance(spec, dict) or not spec.get("window"):
            raise AutomationError("A Windows locator requires a window title.")
        root = self.window(spec["window"], exact=spec.get("exact", True))._wrapper()
        filters = {"auto_id": "automation_id", "class_name": "class_name", "name": "name"}
        if not any(key in spec for key in (*filters, "control_type")):
            raise AutomationError("A Windows locator requires control criteria.")
        criteria = {"control_type": spec["control_type"]} if spec.get("control_type") else {}
        matches = [item for item in root.descendants(**criteria)
                   if all(getattr(item.element_info, attr, None) == spec[key]
                          for key, attr in filters.items() if key in spec)]
        if spec.get("parent"):
            def parent_matches(item):
                parent = item.parent()
                return parent and all(getattr(parent.element_info, key, None) == value
                                      for key, value in spec["parent"].items())
            matches = [item for item in matches if parent_matches(item)]
        return matches

    def validate(self, spec):
        try:
            matches = self._matches(spec)
        except MissingTarget:
            matches = []
        count = len(matches)
        return {"count": count, "unique": count == 1,
                "visible": count == 1 and matches[0].is_visible(),
                "status": {0: "missing", 1: "unique"}.get(count, "ambiguous")}

    def _describe(self, item, window):
        info = item.element_info
        bounds = info.rectangle
        metadata = {
            "window": window, "name": info.name, "tag": info.control_type,
            "role": info.control_type, "handle": info.handle, "process": info.process_id,
            "class_name": info.class_name, "automation_id": info.automation_id,
            "bounds": [bounds.left, bounds.top, bounds.width(), bounds.height()],
            "visible": item.is_visible(), "enabled": item.is_enabled(),
        }
        try:
            metadata["sensitive"] = bool(info.element.CurrentIsPassword)
        except (AttributeError, OSError):
            metadata["sensitive"] = False
        parent = item.parent()
        ancestry = []
        while parent is not None and len(ancestry) < 12:
            ancestor = parent.element_info
            ancestry.insert(0, ancestor.name or ancestor.control_type)
            if ancestor.name == window:
                break
            parent = parent.parent()
        metadata["hierarchy"] = ancestry
        metadata["patterns"] = [name for name in ("invoke", "value", "toggle", "selection_item",
                                                   "expand_collapse") if hasattr(type(item), f"iface_{name}")]
        return metadata

    def inspect(self, title, limit=250):
        root = self.window(title)._wrapper()
        candidates = root.descendants()
        described = [self._describe(item, title) for item in candidates[:limit]]
        for row in described:
            self._add_locators(row, candidates)
        return described

    def _add_locators(self, row, candidates):
        base = {"window": row["window"], "control_type": row["tag"]}
        specs = []
        if row["automation_id"]:
            specs.append({**base, "auto_id": row["automation_id"]})
        if row["name"]:
            specs.append({**base, "name": row["name"]})
        if row["automation_id"] and row["name"]:
            specs.append({**base, "auto_id": row["automation_id"], "name": row["name"]})
        result = []
        for spec in specs:
            count = sum(1 for item in candidates if item.element_info.control_type == row["tag"]
                        and ("auto_id" not in spec or item.element_info.automation_id == spec["auto_id"])
                        and ("name" not in spec or item.element_info.name == spec["name"]))
            result.append({**spec, "health": {"count": count, "unique": count == 1}})
        row["candidates"] = result
        row["locators"] = [{key: value for key, value in spec.items() if key != "health"}
                           for spec in result if spec["health"]["unique"]]

    def pick(self, x, y):
        desktop = self._desktop()
        item = desktop.from_point(x, y)
        root = item.top_level_parent()
        title = root.window_text()
        row = self._describe(item, title)
        self._add_locators(row, root.descendants())
        return row

    def keyboard(self, keys):
        self._desktop()
        from pywinauto.keyboard import send_keys
        send_keys(keys, with_spaces=True)

    def type_text(self, text):
        self.keyboard("".join("{ENTER}" if letter == "\n" else f"{{{letter}}}" if letter in "+^%~(){}[]" else letter
                              for letter in text.replace("\r", "")))

    def mouse(self, operation, x, y):
        self._desktop()
        from pywinauto import mouse
        if operation == "hover":
            return mouse.move(coords=(x, y))
        if operation == "double_click":
            return mouse.double_click(coords=(x, y))
        return mouse.click(button="right" if operation == "right_click" else "left", coords=(x, y))

    def drag(self, start, destination):
        self._desktop()
        from pywinauto import mouse
        mouse.press(coords=start)
        try:
            mouse.move(coords=destination)
        finally:
            mouse.release(coords=destination)

    def clipboard(self, text=None):
        self._desktop()
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            if text is None:
                return win32clipboard.GetClipboardData(13)
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(str(text), 13)
        finally:
            win32clipboard.CloseClipboard()

    @staticmethod
    def highlight(bounds, *, fill=False):
        from .highlight import show
        show([(bounds, .5)], fill=fill)
        return bounds

    def perform(self, operation, specs, *, value=None, timeout=0, **options):
        deadline = time.monotonic() + timeout
        while True:
            self.checkpoint()
            matches = []
            for spec in specs:
                try:
                    matches = self._matches(spec)
                except MissingTarget:
                    continue
                if matches:
                    break
            if len(matches) > 1:
                raise AmbiguousTarget(f"Windows locator matched {len(matches)} controls.")
            item = matches[0] if matches else None
            if operation == "exists":
                return bool(item)
            if operation in {"visible", "enabled", "checked", "selected"}:
                method = {"checked": "get_toggle_state", "selected": "is_selected"}.get(operation, f"is_{operation}")
                return bool(item and getattr(item, method)())
            if operation in {"wait_hidden", "wait_detached"}:
                if not item or (operation == "wait_hidden" and not item.is_visible()):
                    return True
            elif item and (operation != "wait_visible" or item.is_visible()):
                break
            if time.monotonic() >= deadline:
                raise MissingTarget(f"Windows control did not reach requested state: {specs[0]}")
            time.sleep(0.1)
        if operation in {"wait_visible", "wait_exists"}:
            return True
        if operation in {"click", "double_click", "right_click", "hover", "bounds", "screenshot", "highlight"}:
            rect = item.rectangle()
            bounds = Region(rect.left, rect.top, rect.width(), rect.height())
            if operation == "bounds":
                return (bounds.x, bounds.y, bounds.width, bounds.height)
            if operation == "highlight":
                return self.highlight(bounds)
            if operation == "click" and hasattr(item, "invoke"):
                item.invoke()
                return None
            return self.mouse(operation, *bounds.center)
        if operation in {"read_text", "read_value"}:
            return item.get_value() if operation == "read_value" and hasattr(item, "get_value") else item.window_text()
        if operation in {"check", "uncheck"}:
            wanted = operation == "check"
            for _ in range(3):
                if item.get_toggle_state() == int(wanted):
                    return wanted
                item.toggle()
            raise AutomationError("The control did not reach the requested toggle state.")
        if operation in {"write", "clear", "append"}:
            text = "" if operation == "clear" else str(value)
            if operation == "append":
                text = item.get_value() + text
            return item.set_edit_text(text)
        if operation == "focus":
            return item.set_focus()
        if operation == "press":
            item.set_focus()
            return self.keyboard(str(value))
        if operation == "select":
            return item.select(int(value) if options.get("by") == "index" else value)
        if operation == "options":
            return item.item_texts()
        raise AutomationError(f"Unsupported Windows operation: {operation}")
