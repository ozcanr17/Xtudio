"""Windows UI Automation and physical desktop actions."""
from __future__ import annotations

import ctypes
import subprocess
import sys
import threading
import time
import warnings
from contextlib import contextmanager
from ctypes import wintypes

from app.language import tr
from .errors import AmbiguousTarget, AutomationError, MissingTarget
from .fields import refused
from .geometry import Region, offset
from .keys import MODIFIERS, windows_keys
from .passwords import Sealed
from .screen_text import folded

_COM_THREADS = threading.local()
SETTLE = 3
WHEEL = {"scroll_up": 1, "scroll_down": -1}
HOME_KEY, DOWN_KEY, ENTER_KEY = 0x24, 0x28, 0x0D
PRESSES = {"left": (2, 4), "right": (8, 16), "middle": (32, 64)}
BUTTONS = {"right_click": "right", "middle_click": "middle"}
USED = {"click", "double_click", "right_click", "middle_click", "write", "append", "clear", "check", "uncheck", "select", "press"}
LISTED, CHOICE_WAIT, STATE_WAIT = {"ListItem", "TreeItem", "DataItem", "TabItem", "MenuItem"}, 3, 1
WORDLESS = {"Button", "CheckBox", "RadioButton", "Text", "Image", "Hyperlink", "MenuItem", "TabItem", "List", "ListItem", "Tree", "TreeItem", "ProgressBar", "SplitButton"}
UNFIT = {"write": tr("Bu nesneye yazı yazılamıyor. Bir metin alanı seç."), "check": tr("Bu nesne işaretlenemiyor. Bir onay kutusu seç."),
         "select": tr("Bu nesnede seçenek yok. Bir liste seç.")}


def _windows_only():
    if sys.platform != "win32":
        raise AutomationError("Windows desktop automation requires a Windows session.")


def store_window(handle):
    hidden, name = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(handle), 14, ctypes.byref(hidden), ctypes.sizeof(hidden))
    ctypes.windll.user32.GetClassNameW(wintypes.HWND(handle), name, len(name))
    if name.value not in {"ApplicationFrameWindow", "Windows.UI.Core.CoreWindow"}:
        return ""
    return "closed" if hidden.value else "inner" if name.value == "Windows.UI.Core.CoreWindow" else "frame"


class Window:
    def __init__(self, title, *, exact=True, process=None):
        self.title, self.exact, self.process = title, exact, process

    def matches(self):
        hits = [entry for entry in Windows.list_windows() if
                (entry["title"] == self.title if self.exact else folded(self.title) in folded(entry["title"]))
                and (self.process is None or entry["process"] == self.process)]
        kinds = {entry["handle"]: store_window(entry["handle"]) for entry in hits}
        hits = [entry for entry in hits if kinds[entry["handle"]] != "closed"]
        return [entry for entry in hits if kinds[entry["handle"]] != "inner"] or hits

    def handle(self):
        hits = self.matches()
        if len(hits) != 1:
            raise (AmbiguousTarget if hits else MissingTarget)(f"Window {self.title!r}: found {len(hits)} matches.")
        Windows.seen = hits[0]["handle"]
        return Windows.seen

    def exists(self):
        return bool(self.matches())

    def wait(self, timeout, checkpoint=lambda: None, *, present=True):
        deadline = time.monotonic() + timeout
        while self.exists() != present and time.monotonic() < deadline:
            checkpoint()
            time.sleep(.1)
        return self.exists()

    def operate(self, operation, checkpoint=lambda: None, **options):
        user, handle = ctypes.windll.user32, self.handle()
        result = getattr(self, operation)(**options)
        reached = {"minimize": lambda: user.IsIconic(handle), "maximize": lambda: user.IsZoomed(handle),
                   "restore": lambda: not user.IsIconic(handle), "close": lambda: not user.IsWindow(handle) or not user.IsWindowVisible(handle),
                   "focus": lambda: user.GetForegroundWindow() == handle}.get(operation, lambda: True)
        deadline = time.monotonic() + SETTLE
        while not reached():
            if time.monotonic() >= deadline:
                if operation == "close":
                    break
                raise AutomationError(f"Window did not reach the requested state: {self.title}")
            checkpoint()
            time.sleep(.05)
        return result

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

    def ready(self):
        handle, user = self.handle(), ctypes.windll.user32
        if user.IsIconic(handle) or user.IsZoomed(handle):
            user.ShowWindow(handle, 9)
            time.sleep(.3)

    def move(self, x, y):
        self.ready()
        bounds = self.bounds()
        self._place(x, y, bounds.width, bounds.height)

    def resize(self, width, height):
        self.ready()
        bounds = self.bounds()
        self._place(bounds.x, bounds.y, width, height)

    def _place(self, x, y, width, height):
        if min(width, height) < 1:
            raise AutomationError(tr("Pencere en az 1 x 1 piksel olmalı."))
        handle, user = self.handle(), ctypes.windll.user32
        if not user.MoveWindow(handle, int(x), int(y), int(width), int(height), True):
            raise AutomationError("Cannot move or resize this window.")


def running_programs():
    names = {Windows.program_of(process) for process in {entry["process"] for entry in Windows.open_windows()}}
    return sorted((name for name in names if name), key=str.casefold)


class Windows:
    seen = 0

    def __init__(self, checkpoint=lambda: None):
        _windows_only()
        Windows.seen = 0
        self.checkpoint = checkpoint
        self.owned = []
        self.tapped = 0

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

        if not user.EnumWindows(collect, 0) and not handles and ctypes.windll.kernel32.GetLastError() == 5:
            raise AutomationError("Could not enumerate the desktop.")
        return handles

    @staticmethod
    def open_windows():
        user, hidden, found = ctypes.windll.user32, wintypes.DWORD(), []
        for entry in Windows.list_windows():
            handle = entry["handle"]
            ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(handle), 14, ctypes.byref(hidden), ctypes.sizeof(hidden))
            style = user.GetWindowLongW(wintypes.HWND(handle), -20)
            if not hidden.value and not style & 0x80 and entry["title"] != "Program Manager":
                found.append(entry)
        return found

    @staticmethod
    def program_of(process):
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = wintypes.HANDLE(kernel.OpenProcess(0x1000, False, process))
        if not handle:
            return ""
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        try:
            return path.value.rpartition("\\")[2] if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)) else ""
        finally:
            kernel.CloseHandle(handle)

    def window(self, title, **options):
        return Window(title, **options)

    def launch(self, executable, args=(), cwd=None):
        command = [executable, *map(str, args)] if isinstance(args, (list, tuple)) else f"{subprocess.list2cmdline([executable])} {args}"
        try:
            process = subprocess.Popen(command, cwd=cwd)
        except OSError as exc:
            raise AutomationError(tr("Bu program açılamadı: {}. Dosyanın yerini kontrol et.", executable)) from exc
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
        send_keys(windows_keys(keys), with_spaces=True)

    @contextmanager
    def holding(self, key):
        if not key:
            yield
            return
        self._desktop()
        from pywinauto.keyboard import send_keys
        send_keys(f"{{{MODIFIERS[key]} down}}")
        try:
            yield
        finally:
            send_keys(f"{{{MODIFIERS[key]} up}}")

    def type_text(self, text):
        self._desktop()
        from pywinauto.keyboard import send_keys
        send_keys("".join("{ENTER}" if letter == "\n" else f"{{{letter}}}" if letter in "+^%~(){}[]" else letter
                          for letter in str(text).replace("\r", "")), with_spaces=True, with_tabs=True)

    def mouse(self, operation, x, y, to_x=None, to_y=None, amount=3):
        x, y = int(x), int(y)
        if operation == "drag":
            return self.drag((x, y), (int(to_x), int(to_y)))
        self._desktop()
        from pywinauto import mouse
        if operation == "hover" or operation in WHEEL:
            self.point((x, y))
            return mouse.scroll(coords=(x, y), wheel_dist=WHEEL[operation] * int(amount)) if operation in WHEEL else mouse.move(coords=(x, y))
        if operation not in {"click", "double_click", *BUTTONS}:
            raise AutomationError(f"Unknown mouse operation: {operation}")
        return self.tap(BUTTONS.get(operation, "left"), (x, y), 2 if operation == "double_click" else 1)

    @staticmethod
    def point(spot):
        user, place = ctypes.windll.user32, wintypes.POINT()
        for _ in range(3):
            if user.SetCursorPos(*spot) and user.GetCursorPos(ctypes.byref(place)) and max(abs(place.x - spot[0]), abs(place.y - spot[1])) <= 1:
                return
            time.sleep(.05)
        raise AutomationError(tr("Fare {}, {} noktasına götürülemedi. Ekran kilitli olabilir veya nokta ekranın dışında kalıyor.", *spot))

    def tap(self, button, spot, times):
        user = ctypes.windll.user32
        if user.GetSystemMetrics(23):
            button = {"left": "right", "right": "left"}.get(button, button)
        time.sleep(max(0, self.tapped + user.GetDoubleClickTime() / 1000 + .05 - time.monotonic()))
        self.point(spot)
        time.sleep(.03)
        for _ in range(times):
            for flag in PRESSES[button]:
                user.mouse_event(flag, 0, 0, 0, 0)
                time.sleep(.02)
        self.tapped = time.monotonic()
        time.sleep(.07)

    def drag(self, start, destination):
        self._desktop()
        from pywinauto import mouse
        self.point(start)
        mouse.press(coords=start)
        try:
            for step in range(1, 13):
                mouse.move(coords=tuple(round(first + (last - first) * step / 12) for first, last in zip(start, destination)))
                time.sleep(.015)
        finally:
            mouse.release(coords=destination)

    def clipboard(self, text=None, operation=None):
        text = None if operation == "read" else text
        self._desktop()
        import win32clipboard
        for attempt in range(20):
            try:
                win32clipboard.OpenClipboard()
                break
            except win32clipboard.error as exc:
                if attempt == 19:
                    raise AutomationError(tr("Pano başka bir programda kilitli. O programı kapatıp yeniden dene.")) from exc
                time.sleep(.05)
        try:
            if text is None:
                return win32clipboard.GetClipboardData(13) if win32clipboard.IsClipboardFormatAvailable(13) else ""
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(str(text), 13)
        finally:
            win32clipboard.CloseClipboard()

    @staticmethod
    def highlight(bounds, *, fill=False):
        from .highlight import show
        show([(bounds, .5)], fill=fill)
        return bounds

    @staticmethod
    def _native_errors():
        from comtypes import COMError
        from pywinauto.uia_defines import NoPatternInterfaceError
        return COMError, NoPatternInterfaceError, AttributeError, OSError

    @staticmethod
    def _toggled(item):
        if hasattr(item, "get_toggle_state"):
            return item.get_toggle_state() == 1
        return bool(item.iface_selection_item.CurrentIsSelected)

    def _state(self, item, operation):
        if operation in {"visible", "enabled"}:
            return bool(getattr(item, f"is_{operation}")())
        try:
            return self._toggled(item) if operation == "checked" else bool(item.iface_selection_item.CurrentIsSelected)
        except self._native_errors() as exc:
            raise AutomationError(UNFIT["check"] if operation == "checked" else UNFIT["select"]) from exc

    def _settle(self, reached, seconds=STATE_WAIT):
        deadline = time.monotonic() + seconds
        while not reached():
            self.checkpoint()
            if time.monotonic() >= deadline:
                return False
            time.sleep(.04)
        return True

    def _check(self, item, wanted):
        if self._state(item, "checked") == wanted:
            return wanted
        if not hasattr(item, "toggle"):
            if not wanted:
                raise AutomationError(tr("Seçenek düğmesinin işareti kaldırılamaz. Aynı gruptan başka bir seçeneği işaretle."))
            item.iface_selection_item.Select()
        for _ in range(3 if hasattr(item, "toggle") else 1):
            if hasattr(item, "toggle"):
                item.toggle()
            if self._settle(lambda: self._state(item, "checked") == wanted):
                return wanted
        raise AutomationError(tr("Kutunun işareti istenen duruma gelmedi."))

    @staticmethod
    def _chosen(item):
        picked = item.iface_selection.GetCurrentSelection()
        return [picked.GetElement(index).CurrentName for index in range(picked.Length)]

    def _value(self, item):
        native = self._native_errors()
        if item.element_info.control_type in {"ComboBox", "List"}:
            for read in (lambda: ", ".join(self._chosen(item)), lambda: item.iface_value.CurrentValue):
                try:
                    if text := read():
                        return text
                except native:
                    continue
        try:
            return item.iface_value.CurrentValue
        except native:
            return item.window_text()

    @staticmethod
    def _listed(item):
        found = [child for child in item.descendants() if child.element_info.control_type in LISTED]
        return [child for child in found if child.element_info.name]

    @contextmanager
    def _choices(self, item):
        native, opened, found = self._native_errors(), False, self._listed(item)
        try:
            pull = item.iface_expand_collapse if item.element_info.control_type == "ComboBox" else None
        except native:
            pull = None
        try:
            if pull is not None and (not found or pull.CurrentExpandCollapseState == 0):
                deadline = time.monotonic() + CHOICE_WAIT
                while True:
                    if pull.CurrentExpandCollapseState == 0:
                        pull.Expand()
                        opened = True
                    if (found := self._listed(item) or self._popped(item)) or time.monotonic() >= deadline:
                        break
                    self.checkpoint()
                    time.sleep(.05)
            if not found:
                raise AutomationError(UNFIT["select"])
            yield found
        finally:
            if opened:
                try:
                    if pull.CurrentExpandCollapseState != 0:
                        pull.Collapse()
                except native:
                    pass

    def _popped(self, item):
        own = item.top_level_parent().element_info.handle
        for window in self._desktop().windows(process=item.element_info.process_id):
            if window.element_info.handle != own and (found := self._listed(window)):
                return found
        return []

    @staticmethod
    def _place_of(names, value, by):
        if by == "index":
            place = int(value)
            if not 0 <= place < len(names):
                raise MissingTarget(tr("Listede {} seçenek var, {}. sırada seçenek yok. İlk seçenek 0.", len(names), place))
            return place
        alike = [index for index, name in enumerate(names) if name == str(value)] or [index for index, name in enumerate(names) if folded(name) == folded(value)]
        if len(alike) != 1:
            raise (AmbiguousTarget if alike else MissingTarget)(tr("Seçenek benzersiz bulunamadı: {}", value))
        return alike[0]

    def _options(self, item):
        if (classic := self._classic(item)) and (names := classic.item_texts()):
            return names
        with self._choices(item) as choices:
            return [choice.element_info.name for choice in choices]

    def _select(self, item, value, by):
        if (classic := self._classic(item)) and (names := classic.item_texts()):
            place = self._place_of(names, value, by)
            classic.select(place)
            index = getattr(classic, "selected_index", None) or (lambda: classic.selected_indices()[0])
            if not self._settle(lambda: index() == place):
                raise AutomationError(tr("“{}” listede seçili duruma gelmedi.", names[place]))
            return names[place]
        with self._choices(item) as choices:
            names = [choice.element_info.name for choice in choices]
            place = self._place_of(names, value, by)
            choice, folding = choices[place], item.element_info.control_type == "ComboBox"
            held = lambda: self._value(item) == names[place] if folding else bool(choice.iface_selection_item.CurrentIsSelected)
            if folding and item.element_info.framework_id == "Qt":
                self._pick(choice, held, place, keys=True)
            else:
                try:
                    choice.iface_scroll_item.ScrollIntoView()
                except self._native_errors():
                    pass
                choice.iface_selection_item.Select()
        if not self._settle(held) and folding:
            with self._choices(item) as choices:
                self._pick(choices[place], held, place)
        if not self._settle(held):
            raise AutomationError(tr("“{}” listede seçili duruma gelmedi.", names[place]))
        return names[place]

    def _pick(self, choice, held, place, keys=False):
        native, user, area = self._native_errors(), ctypes.windll.user32, choice.rectangle()
        own = choice.top_level_parent().element_info.handle

        def enter():
            popup = next((window.element_info.handle for window in self._desktop().windows(process=choice.element_info.process_id) if window.element_info.handle != own), own)
            for key in (HOME_KEY, *[DOWN_KEY] * place, ENTER_KEY):
                for message in (0x100, 0x101):
                    user.PostMessageW(wintypes.HWND(popup), message, key, 0)

        press, touch = lambda: choice.iface_invoke.Invoke(), lambda: self.mouse("click", *Region(area.left, area.top, area.width(), area.height()).center)
        for way in (enter, press, touch) if keys else (press, enter, touch):
            try:
                way()
            except native:
                continue
            if self._settle(held, .5):
                return

    @staticmethod
    def _classic(item):
        from pywinauto.controls.win32_controls import ComboBoxWrapper, ListBoxWrapper
        info = item.element_info
        kind = str(info.class_name).casefold()
        wrapper = ComboBoxWrapper if "combobox" in kind else ListBoxWrapper if "listbox" in kind else None
        return wrapper(info.handle) if wrapper and info.handle else None

    def _write(self, item, text):
        native = self._native_errors()
        if item.element_info.control_type in WORDLESS:
            raise AutomationError(UNFIT["write"])
        try:
            value = item.iface_value
            locked = bool(value.CurrentIsReadOnly)
        except native:
            if hasattr(item, "set_edit_text"):
                return item.set_edit_text(text)
            raise AutomationError(UNFIT["write"]) from None
        if locked:
            raise AutomationError("element is not editable")
        value.SetValue(text)
        if self.sensitive(item):
            return None
        shown = lambda: item.iface_value.CurrentValue.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") == text.replace("\r\n", "\n").rstrip("\n")
        if not self._settle(shown):
            raise refused("text", text, item.iface_value.CurrentValue)
        return None

    def _write_sealed(self, item, sealed):
        if not self.sensitive(item):
            raise AutomationError(tr("Bu alan yazılanı gösteriyor, kayıtlı parola yazılmadı. Kayıtlı parola yalnız parola alanına yazılır."))
        password = sealed.open(self.program_of(item.element_info.process_id))
        try:
            item.iface_value.SetValue(password)
        except self._native_errors():
            raise AutomationError(tr("Parola bu alana yazılamadı. Program dışarıdan yazılmasına izin vermiyor.")) from None

    @staticmethod
    def sensitive(item):
        try:
            return bool(item.element_info.element.CurrentIsPassword)
        except (AttributeError, OSError):
            return False

    def perform(self, operation, specs, *, value=None, timeout=0, **options):
        native = self._native_errors()
        try:
            return self._perform(operation, specs, value=value, timeout=timeout, **options)
        except native as exc:
            raise AutomationError(UNFIT.get({"append": "write", "clear": "write", "uncheck": "check", "options": "select"}.get(operation, operation)) or
                                  tr("Bu işlem bu Windows nesnesinde yapılamadı. Nesneyi yeniden seç veya başka bir işlem dene.")) from exc

    def _find(self, specs):
        for spec in specs:
            try:
                if matches := self._matches(spec):
                    return matches
            except (MissingTarget, *self._native_errors()):
                continue
        return []

    def _perform(self, operation, specs, *, value=None, timeout=0, **options):
        deadline = time.monotonic() + timeout
        while True:
            self.checkpoint()
            matches = self._find(specs)
            if len(matches) > 1:
                raise AmbiguousTarget(f"Windows locator matched {len(matches)} controls.")
            item = matches[0] if matches else None
            if operation == "exists":
                return bool(item)
            if operation in {"visible", "enabled", "checked", "selected"}:
                return bool(item and self._state(item, operation))
            idle = bool(item) and operation in USED and not item.is_enabled()
            if operation in {"wait_hidden", "wait_detached"}:
                if not item or (operation == "wait_hidden" and not item.is_visible()):
                    return True
            elif item and not idle and (operation != "wait_visible" or item.is_visible()):
                break
            if time.monotonic() >= deadline:
                if idle:
                    raise AutomationError("element is not enabled")
                raise MissingTarget(f"Windows control did not reach requested state: {specs[0]}")
            time.sleep(0.1)
        if operation in {"wait_visible", "wait_exists"}:
            return True
        if operation in {"click", "double_click", "right_click", "middle_click", "hover", "bounds", "screenshot", "highlight"}:
            rect = item.rectangle()
            bounds = Region(rect.left, rect.top, rect.width(), rect.height())
            if operation == "bounds":
                return (bounds.x, bounds.y, bounds.width, bounds.height)
            if operation == "highlight":
                return self.highlight(bounds)
            held, across = options.get("held"), offset(options["at"]) if options.get("at") else (0, 0)
            if operation == "click" and not held and not any(across) and hasattr(item, "invoke"):
                item.invoke()
                return None
            with self.holding(held):
                return self.mouse(operation, *(round(middle + shift) for middle, shift in zip(bounds.center, across)))
        if operation in {"read_text", "read_value"}:
            return self._value(item) if operation == "read_value" else item.window_text()
        if operation in {"check", "uncheck"}:
            return self._check(item, operation == "check")
        if isinstance(value, Sealed):
            return self._write_sealed(item, value)
        if operation in {"write", "clear", "append"}:
            text = "" if operation == "clear" else str(value)
            return self._write(item, self._value(item) + text if operation == "append" else text)
        if operation == "focus":
            return item.set_focus()
        if operation == "press":
            item.set_focus()
            return self.keyboard(str(value))
        if operation == "select":
            return self._select(item, value, options.get("by"))
        if operation == "options":
            return self._options(item)
        raise AutomationError(f"Unsupported Windows operation: {operation}")
