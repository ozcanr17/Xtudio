import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import ROOT
from app.projects.project import Project, new_step, read_json
from automation.audio import measure
from automation.errors import MissingTarget
from automation.runner import Runner
from automation.vision import Pattern, Vision, write_image
from automation.windows import Window, Windows


@unittest.skipUnless(sys.platform == "win32" and os.environ.get("RPA_INTERACTIVE_TESTS") == "1",
                     "Set RPA_INTERACTIVE_TESTS=1 to use an interactive Windows desktop")
class WindowsIntegrationTests(unittest.TestCase):
    title = "Xtudio Windows Demo"

    def setUp(self):
        self.native = Windows()
        self.window = Window(self.title)
        if self.window.exists():
            self.skipTest("A Windows demo is already open")
        self.native.launch(sys.executable, ["-m", "examples.demo_windows_app"], cwd=str(ROOT))
        self.addCleanup(self.native.close)
        for _ in range(100):
            if self.window.exists():
                return
            time.sleep(.05)
        self.fail("Windows demo did not open")

    def locator(self, name, kind):
        return {"window": self.title, "name": name, "control_type": kind}

    def test_native_capture_picker_controls_and_dynamic_regions(self):
        rows = self.native.inspect(self.title)
        operator = next(row for row in rows if row["name"] == "Operator" and row["tag"] == "Edit")
        self.assertTrue(operator["locators"])
        self.native.perform("write", operator["locators"], value="QA", timeout=2)
        self.assertEqual(self.native.perform("read_value", operator["locators"]), "QA")
        apply = [self.locator("Apply", "Button")]
        self.native.perform("click", apply, timeout=2)
        state = [self.locator("Operation status", "Edit")]
        for _ in range(20):
            actual = self.native.perform("read_value", state)
            if actual == "Active QA":
                break
            time.sleep(0.05)
        self.assertEqual(actual, "Active QA")
        self.assertFalse(self.native.perform("enabled", [self.locator("Disabled operation", "Button")]))
        self.assertEqual(self.native.validate(apply[0])["status"], "unique")
        self.window.focus()
        left, top, width, height = self.native.perform("bounds", apply)
        picked = self.native.pick(left + width // 2, top + height // 2)
        self.assertEqual(picked["name"], "Apply")
        original = self.window.bounds(client=True)
        self.window.move(110, 100)
        self.window.resize(700, 560)
        changed = self.window.bounds(client=True)
        self.assertNotEqual(changed, original)
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(folder, "Windows")
            project.save("regions/fixture.json", {"id": "fixture", "key": "fixture", "type": "client",
                                                 "window": self.title})
            vision = Vision(project, lambda: self.native)
            self.addCleanup(vision.close)
            self.assertEqual(vision.region("fixture"), changed)
            pixels = vision.screenshot(region=changed)
            self.assertEqual(pixels.shape[:2], (changed.height, changed.width))

    def test_hybrid_web_windows_vision_case(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(folder, "Hybrid")
            by_name = [self.locator("Apply", "Button")]
            key = project.capture_object("windows", "apply", by_name[0])
            button = read_json(project.path(key))["id"]
            self.window.focus()
            from automation.geometry import Region
            bounds = Region(*self.native.perform("bounds", by_name))
            vision = Vision(project, lambda: self.native)
            self.addCleanup(vision.close)
            write_image(project.path("images/button.png"), vision.screenshot(region=bounds))
            project.save("images/button.json", {"id":"button", "key":"button", "file":"images/button.png",
                                               "similarity":.82, "ambiguity":"best"})
            case = project.create_case("TC_hybrid")
            doc = read_json(project.path(case))
            doc["steps"] = [
                new_step("windows.window", self.title, {"operation":"focus"}),
                new_step("object.enabled", button),
                new_step("vision.find", "button", {"region":[bounds.x, bounds.y, bounds.width, bounds.height]}),
                new_step("web.open", params={"browser":"chrome"}),
                new_step("web.navigate", params={"url":"about:blank"}),
                new_step("assert.url", params={"expected":"about:blank"}),
            ]
            project.save(case, doc)
            report, _ = Runner(project, headless=True).run(cases=[case])
            self.assertEqual(report["status"], "PASS", report)

    def test_studio_caption_resize_and_pick_without_project(self):
        import ctypes
        from ctypes import wintypes
        from PySide6.QtCore import QSettings, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from app.ui.shell.studio import Studio

        store = tempfile.TemporaryDirectory()
        self.addCleanup(store.cleanup)
        app = QApplication.instance() or QApplication([])
        app.setApplicationName("Studio Native Test")
        app.setOrganizationName("Xtudio Tests")
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, store.name)
        studio = Studio()
        self.addCleanup(studio.close)
        studio.show()
        QTest.qWait(80)
        user = ctypes.windll.user32
        native_rect = wintypes.RECT()
        self.assertTrue(user.GetWindowRect(int(studio.winId()), ctypes.byref(native_rect)))
        send = user.SendMessageW
        send.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        send.restype = wintypes.LPARAM
        coordinates = ((native_rect.top + 1) & 0xffff) << 16 | ((native_rect.left + 1) & 0xffff)
        self.assertEqual(send(int(studio.winId()), 0x0084, 0, coordinates), 13)

        left, top, width, height = self.native.perform("bounds", [self.locator("Apply", "Button")])
        x, y = left + width // 2, top + height // 2

        def cursor_query(buffer):
            point = ctypes.cast(buffer, ctypes.POINTER(wintypes.POINT)).contents
            point.x, point.y = x, y
            return True

        inspector = studio.inspector
        inspector.engine_choice.setCurrentIndex(0)
        for _ in range(100):
            if not inspector.pending:
                break
            QTest.qWait(20)
        with patch.object(user, "GetAsyncKeyState", return_value=0x8000), patch.object(user, "GetCursorPos", cursor_query):
            QTest.mouseClick(inspector.pick_btn, Qt.MouseButton.LeftButton)
            for _ in range(100):
                if studio.isMinimized():
                    break
                QTest.qWait(20)
            self.assertTrue(studio.isMinimized(), inspector.status.text())
            self.window.focus()
            for _ in range(150):
                if inspector.entry():
                    break
                QTest.qWait(30)
        self.assertFalse(studio.isMinimized(), inspector.status.text())
        self.assertIsNone(studio.project)
        self.assertEqual(inspector.window_choice.currentText(), self.title)
        self.assertEqual(inspector.panel.title.text(), "Apply")
        studio.close()
