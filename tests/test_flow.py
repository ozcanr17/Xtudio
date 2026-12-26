import ast
import tempfile
import unittest
from pathlib import Path

from app.bootstrap import prepare
prepare()

from test_feedback import StudioCase
from unittest.mock import patch

from app.projects.draft import StepList
from app.projects.project import Project, new_id, new_step
from automation.flow import compared, load_rows, number, offered, value_list
from automation.names import CodeNames
from automation.runner import Runner
from automation.script import generate, parse, reconcile
from automation.steps import level_of, merged_status, orphans, settled


def step(level, action, **params):
    return {**new_step(action, params=params), **({"level": level} if level else {})}


def note(level, text):
    return step(level, "runtime.log", message=text)


def shape(steps):
    return [(item["action"].rpartition(".")[2], level_of(item)) for item in steps]


class FlowRunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "p")
        self.file = "resources/liste.csv"
        self.project.path(self.file).write_text("Ad;Yaş Sayı\nAli;5\nAyşe;12\n", encoding="cp1254")

    def run_steps(self, steps, mode="steps", **options):
        name = new_id()
        relative = f"test_cases/{name}.json"
        extra = {}
        if mode == "python":
            self.project.path(f"test_cases/{name}.py").write_text(steps, encoding="utf-8")
            extra, steps = {"script": f"test_cases/{name}.py"}, []
        self.project.save(relative, {"id": name, "name": "Deneme", "mode": mode, "steps": steps, **extra})
        events = []
        report, _ = Runner(self.project, headless=True, emit=events.append).run(cases=[relative], **options)
        self.logs = [event["message"] for event in events if event["type"] == "log" and event.get("level") == "INFO"]
        return report["cases"][0]

    def flow(self):
        return [step(0, "flow.each_row", file=self.file),
                step(1, "flow.if_value", left="${satir.Yaş_Sayı}", compare="greater", right="10"), note(2, "büyük ${satir.Ad}"),
                step(1, "flow.else"), note(2, "küçük ${satir.Ad}"),
                step(0, "flow.repeat", count=2), step(1, "flow.each_value", values="a, b"), note(2, "${sira}${deger}"), note(0, "son")]

    def test_rows_conditions_and_nested_repeats(self):
        result = self.run_steps(self.flow())
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["küçük Ali", "büyük Ayşe", "1a", "1b", "2a", "2b", "son"])
        self.assertEqual(result["remaining"], [])

    def test_code_of_the_steps_does_the_same(self):
        source = generate("Deneme", self.flow(), CodeNames(self.project))
        result = self.run_steps("from automation import *\n\n\n" + source + "\n\ntest_deneme()\n", "python")
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["küçük Ali", "büyük Ayşe", "1a", "1b", "2a", "2b", "son"])

    def test_a_failed_round_stops_or_goes_on(self):
        for choice, rounds in (("stop", [1]), ("next", [1, 2])):
            result = self.run_steps([step(0, "flow.repeat", count=2, on_error=choice), note(1, "${yok}"), note(1, "çalışmaz"), note(0, "son")])
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual([item["rounds"][0] for item in result["steps"] if item["status"] == "ERROR"], rounds)
            self.assertEqual(self.logs, ["son"] if choice == "next" else [])

    def test_partial_runs_keep_the_row(self):
        self.assertEqual(self.run_steps(self.flow(), selection=[2])["status"], "PASS")
        self.assertEqual(self.logs, ["büyük Ali", "büyük Ayşe"])
        self.run_steps(self.flow(), from_step=7)
        self.assertEqual(self.logs, ["1a", "1b", "2a", "2b", "son"])

    def test_disabled_blocks_and_a_lost_otherwise(self):
        steps = self.flow()
        steps[0]["enabled"] = steps[5]["enabled"] = False
        self.run_steps(steps)
        self.assertEqual(self.logs, ["son"])
        self.assertIn("Değilse", self.run_steps([note(0, "a"), step(0, "flow.else"), note(1, "b")])["message"])
        self.assertEqual(self.logs, [])

    def test_values_are_read_as_people_write_them(self):
        self.assertEqual([number(text) for text in ("1.250,50 TL", "1,250.50", "1.250", "3,5", "%12")], [1250.5, 1250.5, 1250, 3.5, 12])
        self.assertTrue(compared("İstanbul ", "equal", "istanbul"))
        self.assertTrue(compared(None, "empty"))
        self.assertEqual(value_list("a; b, c"), ["a", "b, c"])
        self.assertEqual(load_rows(self.project, self.file)[1]["Ad"], "Ayşe")
        steps = [{**step(0, "object.read_text"), "store": "fiyat"}, *self.flow()]
        self.assertEqual([reference for _, reference in offered(self.project, steps, 3)], ["${satir.Ad}", "${satir.Yaş_Sayı}", "${fiyat}"])
        self.assertEqual([merged_status(*item) for item in (("FAIL", "PASS", True), ("FAIL", "PASS", False), ("PASS", "SKIP", True), ("RUNNING", "PASS", True))],
                         ["FAIL", "PASS", "PASS", "PASS"])


class FlowEditingTests(unittest.TestCase):
    def test_blocks_move_and_go_together(self):
        model = StepList([note(0, "a"), step(0, "flow.if_text", expected="x"), note(1, "b"), step(0, "flow.else"), note(1, "c"), note(0, "d")])
        model.move(1, 2)
        self.assertEqual(shape(model.steps), [("log", 0), ("log", 0), ("if_text", 0), ("log", 1), ("else", 0), ("log", 1)])
        model.move(0, 2)
        self.assertEqual(shape(model.steps)[1:3], [("if_text", 0), ("log", 1)])
        model.remove(1)
        self.assertFalse([item for item in model.steps if level_of(item)])
        model.undo()
        model.insert_all(3, [step(0, "flow.repeat", count=2), note(1, "e")])
        self.assertEqual(shape(model.steps)[3:5], [("repeat", 1), ("log", 2)])
        self.assertEqual(orphans(model.steps), set())

    def test_code_and_list_stay_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            names = CodeNames(Project.create(Path(folder) / "p", "p"))
            steps = settled([step(0, "flow.if_text", expected="x", present=True, seconds=2), {**new_step("comment"), "description": "Not", "level": 1},
                             step(0, "flow.else"), step(1, "flow.repeat", count=2, on_error="stop", name="sira"), note(2, "a"), note(0, "b")])
            source = generate("T", steps, names)
            ast.parse(source)
            statements, issues = parse(source, names)
            self.assertEqual(issues, [])
            self.assertEqual(reconcile(steps, statements, names, new_id, None), steps)
            for wrong in ("def test_t():\n    degilse()\n", "def test_t():\n    for x in tekrarla(2):\n        pass\n", "def test_t():\n    if 1 > 2:\n        pass\n"):
                self.assertEqual(len(parse(wrong, names)[1]), 1)


class FlowPageTests(StudioCase):
    def test_steps_are_added_inside_and_deleted_as_asked(self):
        from app.ui.steps import step_list
        self.studio.open_editor(self.case)
        view = self.studio.current_editor().steps
        view.grid.selectRow(0)
        view.put(step(0, "flow.repeat", count=2))
        view.put(note(0, "iç"))
        self.assertEqual(shape(view.steps), [("log", 0), ("repeat", 0), ("log", 1), ("log", 0)])
        view.nest(-1)
        self.assertEqual(shape(view.steps)[2], ("log", 0))
        view.nest(1)
        self.assertEqual(shape(view.steps)[2], ("log", 1))
        for answer, left in ((None, 4), ("whole", 2), ("only", 3)):
            view.grid.selectRow(1)
            with patch.object(step_list, "choose", return_value=answer):
                view.delete()
            self.assertEqual(len(view.steps), left)
            if left < 4:
                view.undo()

    def test_draft_runs_conditions_and_repeats(self):
        page = self.studio.recording_page
        page.set_steps([step(0, "flow.repeat", count=2), step(1, "flow.if_value", left="${sira}", compare="equal", right="2"), note(2, "a"),
                        step(1, "flow.else"), note(2, "b"), note(0, "son")])
        sent = []
        with patch.object(self.studio.inspector, "send", side_effect=lambda command, payload=None: sent.append((command, payload))):
            page.play()
            page.received("replay_begin")
            for _ in range(200):
                self.app.processEvents()
                if not page.running:
                    break
                if sent and sent[-1][0] == "replay_step":
                    payload = sent[-1][1]
                    sent.append(("cevap", payload["action"]))
                    page.received("replay_step", {"flow.repeat": [1, 2], "flow.if_value": payload["bound"].get("sira") == 2, "flow.else": True}.get(payload["action"]))
                else:
                    page.timer.stop()
                    page.advance()
        self.assertFalse(page.running)
        messages = [(payload["params"]["message"], payload["bound"]) for command, payload in sent if command == "replay_step" and payload["action"] == "runtime.log"]
        self.assertEqual(messages, [("b", {"sira": 1}), ("a", {"sira": 2}), ("son", {})])
        self.assertEqual(set(page.results.values()), {"passed"})


if __name__ == "__main__":
    unittest.main()
