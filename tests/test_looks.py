import unittest
import zipfile

import test_results as base

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app.projects.project import new_step, read_json
from app.projects.run_history import export_run, judge, report_of, runs
from automation.steps import rails

QUESTION = "Grafik doğru çizilmiş mi?"


class RailTests(unittest.TestCase):
    def test_a_closed_last_block_has_no_line_below_it(self):
        steps = [{"action": "flow.if_visible"}, {"action": "object.click", "level": 1}, {"action": "flow.else"}, {"action": "object.click", "level": 1}, {"action": "comment"}]
        self.assertEqual(rails(steps), [",", "|", "+", "L", ""])
        self.assertEqual(rails(steps, {3}), [",", "|", "'", "L", ""])
        self.assertEqual(rails(steps, {1, 3})[0:3:2], [",", "'"])
        self.assertEqual(rails(steps[:2], {1})[0], " ")
        nested = [{"action": "flow.repeat"}, {"action": "object.click", "level": 1}, {"action": "flow.if_visible", "level": 1}, {"action": "object.click", "level": 2}]
        self.assertEqual(rails(nested, {3})[:3], [",", "|", "L "])


@unittest.skipUnless(base.CHROME, "Installed Chrome is unavailable")
class LookTests(base.HistoryTests):
    test_runs_are_listed_exported_pruned_and_deleted = test_browser_steps_checks_and_pictures = None

    def pictures(self):
        heading = self.project.capture_object("web", "baslik", {"kind": "css", "value": "h1"}, {"name": "Başlık", "role": "heading", "tag": "h1"})
        return self.run_case("Görüntüler", [
            new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": base.PAGE.as_uri()}),
            new_step("web.screenshot", params={"full_page": True, "note": QUESTION}),
            new_step("web.screenshot", params={"path": "images/sayfa.jpg", "full_page": False}, store="yer"),
            new_step("object.screenshot", read_json(self.project.path(heading))["id"], params={"note": "Başlık düzgün mü?"}),
            new_step("runtime.log", params={"message": "Dosya: ${yer}"}, description="Kayıt"), new_step("web.close")])

    def test_pictures_are_kept_in_the_results_and_judged_by_a_person(self):
        report = self.pictures()
        steps = report["cases"][0]["steps"]
        self.assertEqual(report["status"], "PASS", steps)
        self.assertEqual([step.get("ask") for step in steps[2:6]], [QUESTION, "", "Başlık düzgün mü?", None])
        self.assertTrue(all(self.project.path(step["screenshot"]).stat().st_size > 500 for step in steps[2:5]))
        self.assertEqual(self.project.path("images/sayfa.jpg").read_bytes()[:2], b"\xff\xd8")
        self.assertEqual(steps[3]["actual"], "images/sayfa.jpg")
        self.assertFalse(steps[5].get("screenshot"))
        record = runs(self.project)[0]
        self.assertEqual((record["waiting"], record["flawed"]), (2, 0))
        judge(self.project, steps[2], True, "")
        judge(self.project, steps[4], False, "Harfler üst üste")
        record = runs(self.project)[0]
        self.assertEqual((record["waiting"], record["flawed"], record["status"]), (0, 1, "PASS"))
        self.assertEqual(read_json(report_of(self.project, steps[4]))["cases"][0]["steps"][4]["opinion"]["text"], "Harfler üst üste")
        text = export_run(self.project, record, self.folder / "r.html").read_text(encoding="utf-8")
        for part in (QUESTION, "Uygun", "Sorunlu", "Harfler üst üste"):
            self.assertIn(part, text)
        with zipfile.ZipFile(export_run(self.project, record, self.folder / "r.zip")) as bundle:
            self.assertEqual(sum(name.startswith("goruntuler/") for name in bundle.namelist()), 3)


@unittest.skipUnless(base.CHROME, "Installed Chrome is unavailable")
class LookPageTests(base.ResultsPageTests):
    test_questions_open_inside_the_window = test_results_are_filtered_run_again_and_deleted = None
    pictures = LookTests.pictures

    def answer(self, open_sheet, fine, text):
        seen = []

        def decide():
            sheet = QApplication.activeModalWidget()
            seen.append(sheet)
            sheet.look.choices[fine].click()
            sheet.look.text.setPlainText(text)
            sheet.accept()

        QTimer.singleShot(200, decide)
        open_sheet()
        return seen[0]

    def test_a_person_decides_in_the_results(self):
        self.pictures()
        page = self.page
        self.studio.go_to("results")
        page.refresh(runs(self.project)[0]["id"])
        texts = lambda: [page.steps.item(row, 2).text() for row in range(page.steps.rowCount())]
        self.assertEqual(texts()[2:5], ["Bakılacak", "Geçti", "Bakılacak"])
        page.kind.setCurrentIndex(page.kind.findData("review"))
        self.assertEqual(page.list.rowCount(), 1)
        page.kind.setCurrentIndex(0)
        self.answer(lambda: page.inspect(2), True, "")
        self.answer(lambda: page.inspect(4), False, "Yazı kaymış")
        self.assertEqual(texts()[2:5], ["Uygun", "Geçti", "Sorunlu"])
        case = page.report["cases"][0]
        page.show_in_test(case, case["steps"][4])
        editor = self.studio.current_editor()
        self.assertEqual(editor.steps.grid.item(4, 4).text(), "Sorunlu")
        self.answer(lambda: editor.steps.show_step_result(4), True, "Düzeldi")
        self.assertEqual(editor.steps.grid.item(4, 4).text(), "Uygun")
        self.assertEqual(runs(self.project)[0]["flawed"], 0)


if __name__ == "__main__":
    unittest.main()
