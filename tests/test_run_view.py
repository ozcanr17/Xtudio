import json
import unittest
from unittest.mock import patch

from app.bootstrap import prepare

prepare()

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from app.projects import schedules
from app.projects.project import new_step
from app.projects.run_history import runs
from app.ui.components.picture_view import Lightbox
from app.ui.components.sheet import field_values
from app.ui.steps.result_sheet import ResultSheet
from app.ui.steps.step_view import compared
from test_feedback import StudioCase


class RunViewTests(StudioCase):
    def wait(self, ready):
        for _ in range(900):
            if ready():
                return
            QTest.qWait(20)
        self.fail(self.studio.console.toPlainText())

    def finish(self):
        self.wait(lambda: not self.studio.is_running())

    def save(self, name, steps):
        relative = self.project.create_case(name)
        self.project.save(relative, {**self.project.lookup("test_cases", relative)[1], "steps": steps})
        return relative

    def broken(self):
        return new_step("assert.equal", params={"expected": "a", "actual": "b"})

    def plan(self, target, name="Gece"):
        plan = schedules.fresh(target, name)
        schedules.save(self.project, [plan])
        self.studio.refresh_project()
        return plan

    def test_a_scheduled_failure_can_be_reached_every_time(self):
        case = self.save("Kalan", [new_step("runtime.log", params={"message": "a"}), self.broken()])
        plan = self.plan(case)
        for _ in range(2):
            self.studio.go_to("results")
            self.studio.scheduler.start(plan)
            self.assertTrue(self.studio.is_running())
            self.wait(lambda: self.studio.scheduler.active is None)
            self.studio.footer.follow(self.studio.footer.shown)
            editor = self.studio.current_editor()
            self.assertEqual((editor.relative, editor.steps.grid.currentRow()), (case, 1))
            self.assertEqual([item["status"] for item in editor.steps.results.values()], ["PASS", "FAIL"])
        self.assertEqual([record["plan"] for record in runs(self.project)], ["Gece", "Gece"])

    def test_a_scheduled_run_shows_its_place_and_can_be_stopped(self):
        case = self.save("Uzun", [new_step("runtime.log", params={"message": "a"}), new_step("runtime.wait", params={"seconds": 40})])
        plan = self.plan(case)
        self.studio.scheduler.start(plan)
        self.wait(lambda: "Adım 2 / 2" in self.studio.footer.guide.status)
        self.assertIn("Uzun", self.studio.footer.guide.status)
        self.assertTrue(self.studio.stop_action.isEnabled())
        self.studio.stop()
        self.wait(lambda: self.studio.scheduler.active is None)
        self.assertEqual(schedules.outcomes(self.project)[plan["id"]]["status"], "CANCELLED")

    def test_results_tell_what_a_run_belongs_to(self):
        good, bad = self.save("Bir", [new_step("runtime.log", params={"message": "a"})]), self.save("Kalan", [self.broken()])
        suite = self.project.create_suite("Hepsi")
        self.project.save(suite, {**self.project.lookup("test_suites", suite)[1], "cases": [self.project.lookup("test_cases", key)[1]["id"] for key in (good, bad)]})
        self.studio.refresh_project()
        self.studio.run(cases=[good])
        self.finish()
        self.studio.scheduler.start(self.plan(suite))
        self.wait(lambda: self.studio.scheduler.active is None)
        page = self.studio.results_page
        page.show_run(runs(self.project)[0]["id"])
        self.studio.go_to("results")
        cells = [page.line_cell(*line) for line in page.lines]
        self.assertEqual([(cell.text, cell.marks, cell.fold) for cell in cells], [("Hepsi", ("clock",), "closed"), ("Bir", (), "")])
        page.clicked(0)
        self.assertEqual([page.line_cell(*line).text for line in page.lines], ["Hepsi", "Bir", "Kalan", "Bir"])
        page.list.selectRow(2)
        self.assertEqual((page.title.full, [step["status"] for _, step in page.places], page.chosen()), ("Kalan", ["FAIL"], []))
        page.show_in_test(page.report["cases"][1], page.places[0][1])
        self.assertEqual((self.studio.current_editor().relative, self.studio.current_editor().steps.grid.currentRow()), (bad, 0))

    def test_python_test_lists_what_it_did(self):
        case = self.project.create_case("Kodlu", "python")
        data = self.project.lookup("test_cases", case)[1]
        editor = self.studio.open_editor(case)
        self.project.path(data["script"]).write_text("", encoding="utf-8")
        script = self.project.path(data["script"])
        script.write_text("from automation import *\naction('runtime.set', name='x', value='a')\nexpect_equal('a', 'a')\nexpect_equal('a', 'b')\n", encoding="utf-8")
        editor.script.setPlainText(script.read_text(encoding="utf-8"))
        self.studio.run()
        self.finish()
        self.assertEqual([step["status"] for step in editor.trace.listed()], ["PASS", "PASS", "FAIL"], editor.trace.listed())
        self.assertIs(editor.pages.currentWidget(), editor.trace)
        self.assertEqual(editor.trace.table.rowCount(), 3)

    def test_the_list_and_the_panel_show_the_same_step_after_a_run(self):
        note = [new_step("comment", params={"text": str(number)}) for number in range(3)]
        checks = [new_step("assert.equal", params={"expected": "a", "actual": "a"}) for _ in range(3)]
        editor = self.studio.open_editor(self.save("Uzun", [*note, *checks]))
        editor.steps.grid.selectRow(1)
        self.assertEqual(editor.panel.saved["id"], note[1]["id"])
        self.studio.run()
        self.finish()
        self.assertEqual((editor.outcome["status"], editor.steps.current(), editor.panel.saved["id"]), ("PASS", 1, note[1]["id"]))

    def test_a_check_tells_what_was_read(self):
        step = new_step("assert.pdf_text", params={"path": "a.pdf", "expected": "9"})
        values = compared(step, {"status": "FAIL", "expected": "“9” PDF’te var", "actual": "“9” PDF’te yok"})
        self.assertEqual([text for _, text in values], ["“9” PDF’te var", "“9” PDF’te yok"])
        for message, wanted in (("“9” PDF’te yok. Okunan yazı: Fatura 8", "Fatura 8"), ("Beklenen: 9. Bulunan: 8", None)):
            sheet = ResultSheet(self.studio, "Adım", "FAIL", message=message, values=values)
            self.addCleanup(sheet.deleteLater)
            self.assertEqual(bool(sheet.detail), bool(wanted))
            self.assertTrue(not wanted or wanted in sheet.detail.toPlainText())

    def test_the_result_window_closes_after_its_picture_was_seen(self):
        shot = self.picture(self.project.path("screenshots/a.png"))
        sheet = ResultSheet(self.studio, "Adım", "FAIL", message="Element is not enabled", shot=str(shot))
        sheet.show()
        before = field_values(sheet)
        with patch.object(Lightbox, "exec", lambda box: box.show()):
            sheet.preview.opened.emit()
        self.assertEqual(field_values(sheet), before)
        QTest.mouseClick(sheet, Qt.MouseButton.LeftButton, pos=QPointF(4, 4).toPoint())
        self.assertFalse(sheet.isVisible())

    def test_the_picture_leaves_room_around_it(self):
        shot = self.picture(self.project.path("screenshots/a.png"))
        box = Lightbox(self.studio, str(shot), "a")
        box.show()
        QTest.qWait(30)
        self.assertLess(box.view.width(), box.width() * .8)
        self.assertLess(box.view.height(), box.height() * .8)
        box.close()

    def test_unsaved_changes_are_asked_before_leaving(self):
        self.studio.settings.setValue("autosave", False)
        editor = self.studio.open_editor(self.case)
        editor.steps.insert_steps([new_step("runtime.log", params={"message": "c"})])
        self.assertTrue(editor.dirty)
        index = self.studio.tabs.indexOf(editor)
        with patch("app.ui.shell.studio.unsaved", return_value=None):
            self.studio.close_editor(index)
            self.assertGreaterEqual(self.studio.tabs.indexOf(editor), 0)
        with patch("app.ui.shell.studio.unsaved", return_value="drop"):
            self.studio.close_editor(index)
        self.assertEqual(self.studio.tabs.indexOf(editor), -1)
        self.assertEqual(len(json.loads(self.project.path(self.case).read_text(encoding="utf-8"))["steps"]), 2)
        self.assertEqual([control.text() for control in self.studio.findChildren(QPushButton) if control.text() == "yok"], [])


if __name__ == "__main__":
    unittest.main()
