import os
import unittest
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import test_feedback
from app.projects.project import new_step, read_json
from app.ui.steps.step_dialog import StepDialog
from automation.keys import page_keys, shown_keys, windows_keys
from automation.operations import describe, registry
from automation.windows import Windows

SHIFT, CONTROL = Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.ControlModifier


class KeyTests(unittest.TestCase):
    def test_one_shortcut_works_everywhere(self):
        self.assertEqual(windows_keys("Control+D"), "{VK_CONTROL down}d{VK_CONTROL up}")
        self.assertEqual((windows_keys("Enter"), windows_keys("^d"), windows_keys("{F5}"), windows_keys("Meta")), ("{ENTER}", "^d", "{F5}", "{VK_LWIN}"))
        self.assertEqual(windows_keys("Control++"), "{VK_CONTROL down}{+ down}{+ up}{VK_CONTROL up}")
        self.assertEqual((page_keys("Control+D"), page_keys("Control+Shift+K"), page_keys("Enter")), ("Control+d", "Control+Shift+K", "Enter"))
        self.assertEqual((shown_keys("Control+Shift+K"), shown_keys("Escape")), ("Ctrl + Shift + K", "Esc"))


class FieldRuleTests(unittest.TestCase):
    def test_only_the_values_of_the_chosen_operation_are_kept(self):
        window = registry()["pencereyi_yonet"]
        self.assertEqual(window.build({"islem": "minimize", "yatay": 5})[1], {"operation": "minimize"})
        with self.assertRaisesRegex(ValueError, "Genişlik"):
            window.build({"islem": "resize"})
        self.assertEqual(describe("windows.clipboard", {"text": "a"})[1], {"metin": "a", "islem": "write"})
        self.assertEqual(registry()["panoyu_oku_veya_duzenle"].build({"metin": "a"})[1], {"text": "a", "operation": "write"})


class StepFieldTests(test_feedback.StudioCase):
    def open_steps(self, *steps):
        data = read_json(self.project.path(self.case))
        self.project.save(self.case, {**data, "steps": list(steps)})
        self.studio.refresh_project()
        editor = self.studio.open_editor(self.case)
        self.addCleanup(setattr, editor, "dirty", False)
        return editor

    def shown(self, panel):
        return [name for name, field in panel.form.fields.items() if not field.isHidden()]

    def test_fields_follow_the_chosen_operation(self):
        opened = [{"handle": 1, "title": "Hesap", "process": 0}, {"handle": 2, "title": "Xtudio", "process": os.getpid()}]
        with patch.object(Windows, "open_windows", return_value=opened):
            editor = self.open_steps(new_step("windows.window", "Hesap", {"operation": "minimize"}))
            editor.steps.grid.selectRow(0)
            panel = editor.panel
            self.assertEqual([panel.target.itemText(row) for row in range(panel.target.count())], ["Hesap"])
            self.assertEqual(self.shown(panel), ["islem", "pencere_adi_eslesmesi"])
            chosen = panel.form.fields["islem"].editor
            chosen.setCurrentIndex(chosen.findData("resize"))
            self.assertEqual(self.shown(panel), ["islem", "pencere_adi_eslesmesi", "genislik", "yukseklik"])
            for name, value in (("genislik", 800), ("yukseklik", 600)):
                panel.form.fields[name].set(value)
            self.assertEqual(panel.built()["params"], {"operation": "resize", "width": 800, "height": 600})
            chosen.setCurrentIndex(chosen.findData("bounds"))
            self.assertFalse(panel.store_box.isHidden())

    def test_a_small_window_keeps_the_test_name_readable(self):
        editor = self.open_steps(new_step("runtime.log", params={"message": "a"}))
        self.studio.offer_code(True)
        self.addCleanup(self.studio.offer_code, False)
        for width, status in ((1400, True), (1000, False), (1400, True)):
            self.studio.resize(width, 700)
            for _ in range(20):
                QTest.qWait(80)
                if editor.header.badge.isHidden() != status:
                    break
            if self.studio.width() < width:
                self.skipTest("Ekran dar")
            self.assertEqual(editor.header.title.text(), editor.header.title.full, width)
            self.assertEqual(not editor.header.badge.isHidden(), status, width)

    def test_every_window_width_settles(self):
        editor = self.open_steps(new_step("runtime.log", params={"message": "a"}))
        for width in (1000, 1100, 1040, 960, 900, 1400):
            self.studio.resize(width, 700)
            QTest.qWait(400)
            seen = set()
            for _ in range(30):
                QTest.qWait(10)
                seen.add((*editor.split.sizes(), editor.header.settings_btn.text(), editor.steps.add_btn.text(), editor.header.title.text()))
            self.assertEqual(len(seen), 1, (width, seen))

    def test_a_shortcut_is_pressed_instead_of_typed(self):
        editor = self.open_steps(new_step("windows.keyboard", params={"keys": "Enter"}))
        editor.steps.grid.selectRow(0)
        field = editor.panel.form.fields["tuslar"].editor
        QTest.mouseClick(field, Qt.MouseButton.LeftButton)
        self.assertTrue(field.listening)
        QTest.keyClick(field, Qt.Key.Key_Control, CONTROL)
        self.assertTrue(field.listening)
        QTest.keyClick(field, Qt.Key.Key_D, CONTROL)
        self.assertEqual((field.keys, field.text(), field.listening), ("Control+D", "Ctrl + D", False))
        self.assertEqual(editor.panel.built()["params"], {"keys": "Control+D"})
        QTest.mouseClick(field, Qt.MouseButton.LeftButton)
        QTest.keyClick(field, Qt.Key.Key_Tab, SHIFT)
        self.assertEqual(field.keys, "Shift+Tab")

    def test_a_picked_point_fills_both_values(self):
        editor = self.open_steps(new_step("windows.mouse", params={"operation": "click", "x": 1, "y": 2}))
        editor.steps.grid.selectRow(0)
        with patch("app.ui.steps.operation_form.pick_screen_point", return_value=(2100, 340)):
            editor.panel.form.fields["yatay"].point_btn.click()
        self.assertEqual(editor.panel.built()["params"], {"operation": "click", "x": 2100, "y": 340})

    def test_a_library_function_shows_its_own_values(self):
        self.project.path("libraries/araclar.py").write_text("def topla(a, b=2, *, kat=1):\n    return a\n", encoding="utf-8")
        editor = self.open_steps(new_step("library.call", "araclar.topla", {"args": [3], "kwargs": {"kat": 2}}))
        editor.steps.grid.selectRow(0)
        self.assertEqual(self.shown(editor.panel), ["a", "b", "kat"])
        editor.panel.form.fields["b"].set(7)
        self.assertEqual(editor.panel.built()["params"], {"args": [3, 7], "kwargs": {"kat": 2}})

    def test_the_full_editor_keeps_every_step_as_it_is(self):
        steps = [new_step("windows.window", "Hesap", {"operation": "move", "x": 1, "y": 2, "exact": False}), new_step("web.scroll_to", params={"point": [0, 600]}),
                 new_step("object.click", {"engine": "web", "locator": {"kind": "id", "value": "x"}}, {"must_change": True}), new_step("web.tab", params={"operation": "close"}),
                 new_step("assert.text", {"engine": "web", "locator": {"kind": "id", "value": "x"}}, {"expected": "5", "soft": True}),
                 new_step("vision.find", "images.yok", {"frames": 3}), new_step("runtime.wait", params={"seconds": 2, "until_next": True})]
        for step in steps:
            dialog = StepDialog(self.project, step, self.studio)
            dialog.confirm()
            self.assertIsNotNone(dialog.result_step, (step["action"], dialog.feedback.text()))
            self.assertEqual((dialog.result_step["action"], dialog.result_step["target"], dialog.result_step["params"]), (step["action"], step["target"], step["params"]))


if __name__ == "__main__":
    unittest.main()
