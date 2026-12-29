import unittest
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from app.projects.project import new_step, read_json
from app.ui.components.widgets import Menu
from automation.runner import Runner
from test_feedback import StudioCase


class WayBackTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.case = self.project.create_case("Gidilen")
        log = lambda text: new_step("runtime.log", params={"message": text})
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "failure_policy": "continue",
                                      "steps": [log("a"), new_step("assert.equal", params={"expected": "a", "actual": "b"}), log("c")]})
        self.identifier = self.project.lookup("test_cases", self.case)[1]["id"]
        self.suite = self.project.create_suite("Hepsi")
        self.project.save(self.suite, {**self.project.lookup("test_suites", self.suite)[1], "cases": [self.identifier]})
        Runner(self.project, emit=lambda event: None, headless=True).run(suite_key=self.suite)
        self.studio.refresh_project()
        self.studio.show()

    def press_name(self, table, row):
        place = table.visualRect(table.model().index(row, 1))
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(place.left() + 30, place.center().y()))

    def test_a_failed_step_is_opened_in_its_test_and_the_run_comes_back(self):
        page = self.studio.results_page
        self.studio.go_to("results")
        page.refresh()
        page.list.selectRow(page.list.rowCount() - 1)
        row = next(index for index, (_, step) in enumerate(page.places) if step and step["status"] == "FAIL")
        run = page.record["id"]
        self.press_name(page.steps, row)
        editor = self.studio.current_editor()
        self.assertEqual((editor.relative, editor.steps.grid.currentRow(), editor.header.back_btn.isHidden()), (self.case, 1, False))
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        editor.header.back_btn.click()
        self.assertIs(self.studio.pages.currentWidget(), page)
        self.assertEqual((page.record["id"], page.steps.currentRow(), editor.header.back_btn.isHidden()), (run, row, True))
        shown = []
        with patch.object(Menu, "exec", lambda menu, *_: shown.append([action.text() for action in menu.actions()]) or menu.actions()[0].trigger()):
            page.step_menu(row, QPoint())
        self.assertEqual(shown[0][:2], ["Testte bu adıma git", "Sonucun ayrıntısı"])
        self.assertEqual(editor.steps.grid.currentRow(), 1)
        editor.begin()
        self.assertTrue(editor.header.back_btn.isHidden())

    def test_a_set_leads_to_the_step_and_back(self):
        suite = self.studio.open_editor(self.suite)
        suite.toggle(0)
        row = next(index for index, (_, step) in enumerate(suite.places) if step and step["status"] == "FAIL")
        suite.follow(row)
        editor = self.studio.current_editor()
        self.assertEqual((editor.relative, editor.steps.grid.currentRow(), editor.header.back_label), (self.case, 1, "Sete dön"))
        editor.header.back_btn.click()
        self.assertEqual((self.studio.current_editor().relative, suite.table.currentRow()), (self.suite, row))


del StudioCase

if __name__ == "__main__":
    unittest.main()
