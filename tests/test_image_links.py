import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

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
                report = Runner(self.new, headless=True).run(cases=[relative])[0]
            failed = [step for step in report["cases"][0]["steps"] if step["status"] in {"FAIL", "ERROR"}]
            self.assertEqual((len(failed), report["cases"][0]["status"] in {"FAIL", "ERROR"}), (count, True))


    def test_report_uses_the_names_shown_in_the_test(self):
        relative = self.old.capture_object("web", "search", {"kind": "id", "value": "q"}, {"name": "Arama alanı"})
        self.old.save("configuration/web_catalog.json", {"version": 2, "entries": [{"id": "e1", "name": "q", "custom_name": "Arama kutusu", "locators": []}]})
        spoken = Runner(self.old)._spoken
        saved = read_json(self.old.path(relative))["id"]
        self.assertTrue(spoken(new_step("object.click", saved)).endswith("Arama alanı"))
        self.assertTrue(spoken({**new_step("object.click", {"engine": "web"}), "catalog_id": "e1", "object_name": "q"}).endswith("Arama kutusu"))
        self.assertTrue(spoken(new_step("object.click", "images.Eski_ad")).endswith("Eski ad"))

    def test_screenshots_can_cover_the_page_or_the_whole_screen(self):
        self.old.save("objects/dugme.json", {"id": "dugme", "name": "Dugme", "engine": "windows"})
        runner = Runner(self.old)
        self.assertTrue(runner._on_screen(self.step))
        self.assertTrue(runner._on_screen(new_step("object.click", "dugme")))
        self.assertFalse(runner._on_screen(new_step("web.navigate", params={"url": "https://a.test"})))
        for area, screen, expected in (("step", False, False), ("step", True, True), ("screen", False, True)):
            runner.options, runner.on_screen, runner.runtime, runner.report = {"shot_area": area, "screenshots": "all"}, screen, MagicMock(), {"cases": []}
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
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.show()
        self.studio.open_project(self.new.root)
        self.editor = self.studio.open_editor(relative)
        QTest.qWait(100)

    def test_missing_image_warns_first_and_can_be_brought(self):
        steps, footer = self.editor.steps, self.studio.footer
        self.assertTrue(any("projede bulunamadı" in notice.text for notice in footer.past))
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

    def test_every_project_keeps_its_own_draft(self):
        studio, page = self.studio, self.studio.recording_page
        self.assertFalse(studio.environment.isVisibleTo(studio.history))
        page.insert_steps([new_step("web.navigate", params={"url": "https://yeni.test/"})], 0)
        page.draft.begin()
        with patch.object(studio, "message") as warned:
            self.assertFalse(studio.close_project())
        self.assertIn("durdur", warned.call_args.args[0])
        page.draft.finish(None, 0)
        self.assertTrue(studio.close_project())
        self.assertEqual((page.steps, self.new.path(".studio/draft.json").is_file()), ([], True))
        general = page.path
        page.insert_steps([self.step], 0)
        studio.open_project(self.new.root)
        self.assertEqual([step["action"] for step in page.steps], ["web.navigate"])
        self.assertTrue(general.is_file())
        studio.open_project(self.old.root)
        studio.pages.setCurrentWidget(page)
        self.assertEqual((page.steps, page.loose_btn.isVisible()), ([], True))
        self.assertIn("1 adım", page.loose_btn.text())
        QTest.mouseClick(page.loose_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((page.steps[0]["id"], general.exists(), self.old.path(".studio/draft.json").is_file()), (self.step["id"], False, True))
        studio.open_project(self.new.root)
        self.assertEqual([step["action"] for step in page.steps], ["web.navigate"])
        labels = []
        with patch.object(Menu, "exec", lambda menu, *_: labels.extend(action.text() for action in menu.actions())):
            page.open_menu()
        self.assertIn("Taslağı sil", labels)
        page.clear()
        self.assertFalse(page.loose_btn.isVisibleTo(page))
        page.undo()
        self.assertEqual(len(page.steps), 1)

    def test_draft_without_a_project_follows_the_new_project_and_is_transferred(self):
        studio, page = self.studio, self.studio.recording_page
        for root, moved in ((Project.create(self.folder / "bos", "Bos").root, True), (self.old.root, False)):
            studio.close_project()
            if not moved:
                self.old.save(".studio/draft.json", {"version": 1, "steps": [new_step("runtime.wait")]})
            page.insert_steps([new_step("web.navigate", params={"url": "https://a.test/"})], 0)
            studio.ensure_project_for_objects = lambda root=root: studio.open_project(root) or True
            with patch("app.ui.pages.recording.TransferDialog") as dialog:
                dialog.return_value.exec.return_value = QDialog.DialogCode.Accepted
                dialog.return_value.target.currentData.return_value = None
                dialog.return_value.name.text.return_value = "Aktarılan"
                page.transfer()
            case = next(item for _, item in studio.project.catalog("test_cases") if item["name"] == "Aktarılan")
            self.assertEqual([step["action"] for step in case["steps"]], ["web.navigate"])
            self.assertEqual([step["action"] for step in page.steps], ["web.navigate" if moved else "runtime.wait"])

    def test_rare_browser_fields_wait_in_all_settings(self):
        form = self.editor.panel.form
        self.editor.steps.replace_steps([new_step("web.open", params={"browser": "chrome"}),
                                         new_step("web.open", params={"browser": "chrome", "endpoint": "http://127.0.0.1:9222"})])
        for row, shown in ((0, False), (1, True)):
            self.editor.steps.grid.selectRow(row)
            params = {field.field.param for field in form.fields.values()}
            self.assertEqual(("endpoint" in params, "profile" in params), (shown, False))


if __name__ == "__main__":
    unittest.main()
