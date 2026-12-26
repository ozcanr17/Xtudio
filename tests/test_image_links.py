import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.projects.image_links import SOURCE, bring, lack, picture_for, stamp
from app.projects.project import Project, new_step, read_json
from app.ui.components.widgets import Menu
from automation.runner import Runner
from test_images import drawing


class Workspaces(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.old, self.new = (Project.create(self.folder / name, name) for name in ("Eski", "Yeni"))
        drawing(self.folder / "Giris.png")
        self.record = read_json(self.old.path(self.old.import_image(self.folder / "Giris.png")))
        self.step = new_step("object.click", f"images.{self.record['key']}")


class ImageLinkTests(Workspaces):
    def test_step_keeps_its_picture_outside_its_project(self):
        stamp(self.old, [self.step])
        self.assertEqual(self.step[SOURCE]["id"], self.record["id"])
        self.assertTrue(picture_for(self.new, self.step))
        self.assertIn("Eski", lack(self.new, self.step))
        self.assertEqual(lack(self.old, self.step), "")
        moved = bring(self.new, self.step)
        self.assertNotIn(SOURCE, moved)
        self.assertEqual(lack(self.new, moved), "")
        self.assertEqual(bring(self.new, self.step)["target"], moved["target"])
        self.assertEqual(len(list(self.new.documents("images"))), 1)

    def test_same_name_in_another_project_is_not_mistaken(self):
        stamp(self.old, [self.step])
        drawing(self.folder / "Giris.png", "#FF0000")
        other = read_json(self.new.path(self.new.import_image(self.folder / "Giris.png")))
        self.assertEqual(other["key"], self.record["key"])
        self.assertIn(str(self.old.root), str(picture_for(self.new, self.step)))
        self.assertNotEqual(bring(self.new, self.step)["target"], self.step["target"])

    def test_lost_reference_is_found_in_recent_projects(self):
        self.assertIn("bulunamadı", lack(self.new, self.step))
        self.assertEqual(lack(self.new, bring(self.new, self.step, [str(self.folder / "yok"), str(self.old.root)])), "")

    def test_run_option_decides_what_happens_after_a_failure(self):
        relative = self.new.create_case("Hata")
        data = read_json(self.new.path(relative))
        wrong = new_step("assert.equal", params={"actual": "1", "expected": "2"})
        for options, own, count in (("{}", None, 1), ('{"on_failure": "continue"}', None, 2), ('{"on_failure": "continue"}', "stop", 1)):
            first = {**wrong, **({"on_failure": own} if own else {})}
            self.new.save(relative, {**data, "steps": [first, new_step("comment", params={"text": "a"}), {**wrong, "id": "son"}]})
            with patch.dict(os.environ, {"RPA_STUDIO_RUN_OPTIONS": options}):
                report = Runner(self.new).run(cases=[relative])[0]
            failed = [step for step in report["cases"][0]["steps"] if step["status"] in {"FAIL", "ERROR"}]
            self.assertEqual((len(failed), report["cases"][0]["status"] in {"FAIL", "ERROR"}), (count, True))


    def test_screenshots_can_cover_the_page_or_the_whole_screen(self):
        self.old.save("objects/dugme.json", {"id": "dugme", "name": "Dugme", "engine": "windows"})
        runner = Runner(self.old)
        self.assertTrue(runner._on_screen(self.step))
        self.assertTrue(runner._on_screen(new_step("object.click", "dugme")))
        self.assertFalse(runner._on_screen(new_step("web.navigate", params={"url": "https://a.test"})))
        for area, screen, expected in (("step", False, False), ("step", True, True), ("screen", False, True)):
            runner.options, runner.on_screen, runner.runtime, runner.report = {"shot_area": area, "screenshots": "all"}, screen, Mock(), {"cases": []}
            runner.runtime.config.return_value = {}
            runner._screenshot(1, True)
            self.assertEqual(runner.runtime.screenshot_failure.call_args.kwargs, {"screen": expected})


class ImageWarningTests(Workspaces):
    def setUp(self):
        super().setUp()
        from app.ui.shell.studio import Studio

        self.app = QApplication.instance() or QApplication([])
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(self.folder))
        QSettings().setValue("recent", [str(self.old.root)])
        relative = self.new.create_case("Görselli")
        data = read_json(self.new.path(relative))
        self.new.save(relative, {**data, "steps": [self.step]})
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.show()
        self.studio.open_project(self.new.root)
        self.editor = self.studio.open_editor(relative)
        QTest.qWait(100)

    def test_missing_image_warns_first_and_can_be_brought(self):
        steps, footer = self.editor.steps, self.studio.footer
        self.assertTrue(any("projede yok" in notice.text for notice in footer.past))
        self.assertEqual((len(footer.problems), footer.problems[0].warning), (1, True))
        self.assertIn("1. adım", footer.past_btn.text())
        labels = []
        with patch.object(Menu, "exec", lambda menu, *_: labels.extend(action.text() for action in menu.actions())):
            footer.open_past()
        self.assertIn("Eksik görselleri projeye getir", labels)
        with patch("app.ui.shell.studio.choose", return_value=None) as asked, patch.object(self.studio.worker, "start") as started:
            self.studio.run()
        self.assertTrue(asked.called)
        self.assertFalse(started.called)
        with patch("app.ui.shell.studio.ask", return_value=True):
            (label, bring_all), = self.studio.problem_remedies()
            bring_all()
        self.assertEqual((steps.lacking(), footer.problems), ([], []))
        steps.grid.selectRow(0)
        self.assertNotIn("images.", self.editor.panel.chosen.full)
        self.assertTrue(steps.grid.picture_of(0))

    def test_click_elsewhere_drops_the_focus_and_project_name_is_plain(self):
        control = self.editor.steps.add_btn
        self.studio.activateWindow()
        control.setFocus()
        if QApplication.focusWidget() is not control:
            self.skipTest("window is not active")
        handle = self.studio.windowHandle()
        QTest.mouseClick(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, self.studio.footer.mapTo(self.studio, QPoint(200, 10)))
        self.assertIsNot(QApplication.focusWidget(), control)
        with patch.object(self.studio, "rename_project") as renamed:
            QTest.mouseClick(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             self.studio.caption.project.mapTo(self.studio, self.studio.caption.project.rect().center()))
        self.assertFalse(renamed.called)


if __name__ == "__main__":
    unittest.main()
