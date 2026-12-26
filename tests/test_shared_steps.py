import unittest
from unittest.mock import patch

from app.bootstrap import prepare

prepare()

from PySide6.QtWidgets import QPushButton

from app.projects.project import ProjectError, new_step
from automation.names import CodeNames, relocated
from automation.reporting import all_steps, tally
from automation.runner import Runner
from automation.script import generate, parse, reconcile
import test_diagnosis
import test_feedback
import test_flow
from test_diagnosis import BUTTON, Site
from test_flow import note, step


def shared(key):
    return step(0, "flow.shared", shared=key)


class SharedRunTests(test_flow.FlowRunTests):
    def make(self, name, *steps):
        relative = self.project.create_case(name, folder="shared_steps")
        data = self.project.lookup("shared_steps", relative)[1]
        self.project.save(relative, {**data, "steps": list(steps)})
        return data["case_id"]

    def play(self, *steps):
        case = self.project.create_case("Deneme")
        self.project.save(case, {**self.project.lookup("test_cases", case)[1], "steps": list(steps)})
        events = []
        report, _ = Runner(self.project, headless=True, emit=events.append).run(cases=[case])
        return report["cases"][0], events

    def test_shared_steps_run_inside_a_test(self):
        key = self.make("Ortak hazırlık", step(0, "runtime.set", name="ad", value="Ali"), step(0, "flow.repeat", count=2), note(1, "${sira}"))
        self.assertEqual(self.project.validate(), [])
        case, events = self.play(note(0, "ilk"), shared(key), note(0, "${ad}"))
        self.assertEqual(case["status"], "PASS")
        self.assertEqual([item["index"] for item in case["steps"]], [1, 2, 3])
        self.assertEqual(case["steps"][1]["description"], "Ortak adımlar: Ortak hazırlık")
        self.assertEqual([item["index"] for item in all_steps(case)], [1, 2, "2.1", "2.2", "2.3", "2.3", 3])
        self.assertIn("6", tally(all_steps(case)))
        self.assertEqual(len([event for event in events if event["type"] == "step_end"]), 3)
        self.assertTrue(any(event["type"] == "log" and event["message"] == "Ali" for event in events))

    def test_a_failure_names_the_step_inside(self):
        inner = self.make("İç", note(0, "a"), step(0, "assert.equal", expected="1", actual="2"), note(0, "b"))
        outer = self.make("Dış", shared(inner))
        case, _ = self.play(shared(outer), note(0, "son"))
        failed = case["steps"][0]
        self.assertEqual((case["status"], failed["status"], len(case["steps"])), ("FAIL", "FAIL", 1))
        self.assertTrue(failed["inside"].startswith("1.1.2 "))
        self.assertEqual(failed["diagnosis"]["source"], "test")

    def test_shared_steps_cannot_call_themselves_or_disappear(self):
        key = self.make("Döngü")
        relative, data = self.project.lookup("shared_steps", key)
        self.project.save(relative, {**data, "steps": [shared(key)]})
        self.assertIn("kendini çağırıyor", self.play(shared(key))[0]["message"])
        self.assertIn("bulunamadı", self.play(shared("yok"))[0]["message"])
        with self.assertRaises(ProjectError):
            self.project.delete(relative)

    def test_shared_steps_run_alone_and_in_code(self):
        key = self.make("Tek", note(0, "x"))
        report, _ = Runner(self.project, headless=True).run(cases=["shared_steps/Tek.json"])
        self.assertEqual(report["status"], "PASS")
        names, steps = CodeNames(self.project), [shared(key)]
        source = generate("Test", steps, names)
        self.assertIn('ortak_adimlar("Tek")', source)
        statements, issues = parse(source, names)
        self.assertFalse(issues)
        self.assertEqual(reconcile(steps, statements, names, None, None), steps)


for name in [name for name in dir(test_flow.FlowRunTests) if name.startswith("test_")]:
    setattr(SharedRunTests, name, None)


class SharedPageTests(test_feedback.StudioCase):
    def test_steps_become_shared_and_start_other_tests(self):
        editor = self.studio.open_editor(self.case)
        self.assertTrue(self.studio.test_list.shared.isHidden())
        editor.steps.grid.selectRow(0)
        with patch("app.ui.steps.test_steps.prompt_text", return_value=("Hazırlık", True)):
            editor.steps.make_shared()
        first = editor.steps.steps[0]
        self.assertEqual((first["action"], len(editor.steps.steps)), ("flow.shared", 2))
        self.assertEqual((editor.steps.names.object(first), editor.steps.names.value(first)), ("Hazırlık", "1 adım"))
        self.assertFalse(self.studio.test_list.shared.isHidden())
        editor.steps.undo()
        self.assertEqual([item["action"] for item in editor.steps.steps], ["runtime.log"] * 2)
        other = self.project.create_case("Diğer")
        key = first["params"]["shared"]
        for _ in range(2):
            self.studio.prepend_shared([self.case, other], key)
        for relative in (self.case, other):
            steps = self.project.lookup("test_cases", relative)[1]["steps"]
            self.assertEqual([item["action"] for item in steps].count("flow.shared"), 1)
            self.assertEqual(steps[0]["params"], {"shared": key})
        opened = self.studio.open_editor("shared_steps/Hazırlık.json")
        opened.steps.add(note(0, "yeni"))
        again = self.studio.open_editor(self.case)
        self.studio.save_all()
        self.assertEqual(again.steps.names.value(again.steps.steps[0]), "2 adım")

    def test_a_similar_object_replaces_the_missing_one(self):
        editor = self.studio.open_editor(self.case)
        old, new = {"kind": "css", "value": "#eski"}, {"kind": "css", "value": "#yeni"}
        editor.steps.replace([new_step("object.click", {"engine": "web", "locator": old})])
        editor.steps.results = {editor.steps.steps[0]["id"]: {"status": "ERROR", "message": test_feedback.MISSING,
                                                             "repairs": [{"name": "Sepete at", "role": "button", "locators": [new]}]}}
        editor.steps.refresh()
        sheet = self.sheets(lambda: editor.steps.show_step_result(0))[0]
        next(control for control in sheet.findChildren(QPushButton) if control.text() == "Bunu kullan").click()
        self.assertEqual(editor.steps.steps[0]["target"], {"engine": "web", "locator": new, "alternatives": [old]})


class RepairTests(test_diagnosis.DiagnosisTests):
    def test_a_similar_object_is_offered(self):
        self.assertIsNone(self.run_case())
        Site.pages["/urun"] = (200, "<h1>Hoş geldin</h1><button>Favorile</button>" + BUTTON.format("al", "this.textContent='Tamam'", "Sepete at"))
        broken = self.run_case()
        self.assertEqual(broken["index"], 4)
        best = broken["repairs"][0]
        self.assertEqual(best["name"], "Sepete at")
        self.steps[3]["target"] = relocated(self.steps[3]["target"], *best["locators"])
        self.assertIsNone(self.run_case())


for name in [name for name in dir(test_diagnosis.DiagnosisTests) if name.startswith("test_")]:
    setattr(RepairTests, name, None)


if __name__ == "__main__":
    unittest.main()
