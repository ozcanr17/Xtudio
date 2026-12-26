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
        self.assertEqual(self.studio.test_list.groups["shared_steps"].childCount(), 0)
        editor.steps.grid.selectRow(0)
        with patch("app.ui.steps.test_steps.prompt_text", return_value=("Hazırlık", True)):
            editor.steps.make_shared()
        first = editor.steps.steps[0]
        self.assertEqual((first["action"], len(editor.steps.steps)), ("flow.shared", 2))
        self.assertEqual((editor.steps.names.object(first), editor.steps.names.value(first)), ("Hazırlık", "1 adım"))
        self.assertEqual(self.studio.test_list.groups["shared_steps"].childCount(), 1)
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

    def broken(self, button, **changes):
        self.healthy()
        self.steps[3] = {**self.steps[3], **changes}
        self.assertIsNone(self.run_case())
        Site.pages["/urun"] = (200, "<h1>Hoş geldin</h1>" + button)
        return self.run_case()

    def test_each_trouble_gets_its_own_answer(self):
        sepet = BUTTON.format("sepet", "this.textContent='Eklendi'", "Sepete ekle")
        hidden = self.broken(sepet.replace("<button", "<button hidden"))
        self.assertEqual((hidden["diagnosis"]["source"], hidden.get("repairs")), ("hidden", None))
        late = self.broken(f"<i id=s></i><script>setTimeout(()=>{{s.outerHTML=`{sepet}`}},2500)</script>")
        self.assertEqual(late["diagnosis"]["source"], "slow")
        self.assertRegex(late["diagnosis"]["advice"][0], r"[5-7] sn")
        dead = self.broken(BUTTON.format("sepet", "yok.ekle()", "Sepete ekle"), params={"must_change": True})
        self.assertEqual((dead["index"], dead["diagnosis"]["source"]), (4, "site"))
        self.assertIn("tepki vermedi", dead["diagnosis"]["text"])

    def test_fields_and_lists_explain_themselves(self):
        page = "<h1>Hoş geldin</h1><input id=not {}><select id=renk><option>Siyah</option>{}</select>"
        self.steps = [self.steps[0], new_step("web.navigate", params={"url": self.root + "/urun"}),
                      {**new_step("object.select", {"engine": "web", "locator": {"kind": "id", "value": "renk"}}, {"value": "Beyaz"}), "timeout": 1},
                      {**new_step("object.write", {"engine": "web", "locator": {"kind": "id", "value": "not"}}, {"value": "x"}), "timeout": 1},
                      {**new_step("assert.text", {"engine": "web", "locator": {"kind": "id", "value": "yok"}}, {"expected": "x"}), "timeout": 1}]
        Site.pages["/urun"] = (200, page.format("", "<option>Beyaz</option>"))
        gone = self.run_case()
        self.assertEqual((gone["index"], gone["status"]), (5, "FAIL"))
        self.assertNotEqual(gone["diagnosis"]["source"], "value")
        Site.pages["/urun"] = (200, page.format("readonly", "<option>Beyaz</option>"))
        self.assertEqual(self.run_case()["diagnosis"]["source"], "busy")
        Site.pages["/urun"] = (200, page.format("", ""))
        self.assertIn("Listede şunlar var: Siyah.", self.run_case()["diagnosis"]["text"])

    def test_a_typo_in_a_new_test_is_named(self):
        Site.pages["/"] = (200, BUTTON.format("a", "", "Hesabımı görüntüle"))
        self.steps = [*self.steps[:2], {**new_step("object.click", {"engine": "web", "locator": {"kind": "role", "value": "button", "name": "Hesabımı görüntle"}}), "timeout": 1}]
        step = self.run_case()
        self.assertEqual((step["diagnosis"]["source"], step["repairs"][0]["name"]), ("test", "Hesabımı görüntüle"))


for name in [name for name in dir(test_diagnosis.DiagnosisTests) if name.startswith("test_")]:
    setattr(RepairTests, name, None)


if __name__ == "__main__":
    unittest.main()
