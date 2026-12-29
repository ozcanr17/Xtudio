import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from app.browser.web_catalog import WebCatalog
from app.browser.web_recording import python_script
from app.projects.conversion import convert
from app.projects.project import Project, new_id, new_step, read_json
from app.language import tr
from automation.messages import describe
from automation.names import CodeNames
from automation.runner import Runner
from automation.script import generate, parse, reconcile
from automation.steps import FIRST, NOT_NOW, OTHERWISE, Walk, level_of, lowered, running, settled
from test_feedback import StudioCase
from test_flow import note, shape, step

PAGE = """<!doctype html><meta charset=utf-8><title>Seçenekler</title><style>button{padding:8px;margin:4px}</style>
<button id=b onclick="son.textContent+='b'">B</button><button id=c onclick="son.textContent+='c'">C</button><button id=kapali disabled>Kapalı</button>
<p id=son></p><script>setTimeout(()=>{const d=document.createElement('button');d.id='gec';d.textContent='Geç';d.onclick=()=>son.textContent+='g';document.body.append(d)},900)</script>"""


def click(name, level=1, **extra):
    return {**new_step("object.click", {"engine": "web", "locator": {"kind": "id", "value": name}}), "level": level, **extra}


def said(text):
    return new_step("assert.text", {"engine": "web", "locator": {"kind": "id", "value": "son"}}, {"expected": text})


def first(level=0, **params):
    return step(level, FIRST, **params)


class ChoiceOrderTests(unittest.TestCase):
    def visited(self, steps, answers):
        walk, reply, seen = Walk(steps, running(steps)), None, []
        visits = walk.visits()
        while True:
            try:
                index, live = visits.send(reply)
            except StopIteration:
                return seen
            seen.append((index, walk.phase or "live") if live else (index, "skip"))
            reply = (answers.get(index, True), "") if live else None

    def test_only_the_first_possible_choice_runs(self):
        steps = [first(), note(1, "a"), note(1, "b"), note(1, "c"), note(0, "son")]
        self.assertEqual(self.visited(steps, {1: False}), [(0, "live"), (1, "option"), (2, "option"), (3, "skip"), (4, "live")])
        self.assertEqual(self.visited(steps, {1: False, 2: False, 3: False}), [(0, "live"), (1, "option"), (2, "option"), (3, "option"), (0, "missed"), (4, "live")])
        steps[0]["params"]["on_none"] = "next"
        self.assertEqual(self.visited(steps, {1: False, 2: False, 3: False})[-1], (4, "live"))

    def test_a_condition_is_a_choice_with_its_own_steps(self):
        steps = [first(), step(1, "flow.if_value", left="1", right="2"), note(2, "x"), note(2, "y"), note(1, "b"), note(0, "son")]
        self.assertEqual(self.visited(steps, {1: False}), [(0, "live"), (1, "live"), (2, "skip"), (3, "skip"), (4, "option"), (5, "live")])
        self.assertEqual(self.visited(steps, {}), [(0, "live"), (1, "live"), (2, "live"), (3, "live"), (4, "skip"), (5, "live")])
        steps.insert(4, step(1, OTHERWISE))
        steps.insert(5, note(2, "z"))
        self.assertEqual(self.visited(steps, {1: False}), [(0, "live"), (1, "live"), (2, "skip"), (3, "skip"), (4, "live"), (5, "live"), (6, "skip"), (7, "live")])

    def test_choices_become_plain_conditions(self):
        steps = [first(), note(1, "a"), step(1, "flow.if_value", left="1", right="2"), note(2, "x"), note(1, "c"), note(0, "son")]
        plain = lowered(steps)
        self.assertEqual(plain, settled(plain))
        self.assertEqual([(item["action"].partition(".")[2], level_of(item), bool(item.get("condition"))) for item in plain],
                         [("log", 0, True), ("else", 0, False), ("if_value", 1, False), ("log", 2, False), ("else", 1, False), ("log", 2, True), ("else", 2, False), ("first", 3, False), ("log", 0, False)])
        steps[0]["params"]["on_none"] = "next"
        self.assertEqual([item["action"].partition(".")[2] for item in lowered(steps)], ["log", "else", "if_value", "log", "else", "log", "log"])


class ChoiceRunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "p")
        page = Path(folder.name) / "sayfa.html"
        page.write_text(PAGE, encoding="utf-8")
        self.opening = [new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": page.as_uri()})]

    def run_steps(self, *steps):
        case = new_id()
        relative = f"test_cases/{case}.json"
        self.data = {"id": case, "case_id": case, "name": "Deneme", "mode": "steps", "steps": [*self.opening, *steps]}
        self.project.save(relative, self.data)
        report = Runner(self.project, headless=True).run(cases=[relative])[0]["cases"][0]
        return report, report["steps"][2:]

    def test_the_first_ready_button_is_pressed_and_the_test_goes_on(self):
        report, steps = self.run_steps(first(), click("a"), click("kapali"), click("b"), click("c"), said("b"))
        self.assertEqual(report["status"], "PASS", steps)
        self.assertEqual([item["status"] for item in steps], ["PASS", "SKIP", "SKIP", "PASS", "SKIP", "PASS"])
        self.assertEqual((steps[1]["message"], steps[0]["actual"]), (NOT_NOW, tr("{} alternatif", 4)))

    def test_a_late_choice_is_waited_for(self):
        report, steps = self.run_steps(first(seconds=6), click("a"), click("gec"), said("g"))
        self.assertEqual(report["status"], "PASS", steps)
        self.assertLess(steps[0]["duration"], 4)

    def test_no_choice_is_an_error_unless_allowed(self):
        report, steps = self.run_steps(first(seconds=.5), click("a", timeout=.3), click("z", timeout=.3), said(""))
        self.assertIn(report["status"], {"FAIL", "ERROR"})
        self.assertEqual((steps[3]["id"], describe(steps[3]["message"]).cause), (steps[0]["id"], "Alternatiflerin hiçbiri yapılamadı."))
        self.assertEqual(steps[3]["diagnosis"]["source"], "test")
        report, steps = self.run_steps(first(seconds=.5, on_none="next"), click("a", timeout=.3), click("z", timeout=.3), click("b", 0))
        self.assertEqual(report["status"], "PASS", steps)

    def test_a_missed_choice_does_not_finish_the_test(self):
        report, steps = self.run_steps(first(), click("a", timeout=.3, finish=True), click("b"), said("b"))
        self.assertEqual([item["status"] for item in steps], ["PASS", "SKIP", "PASS", "PASS"])

    def test_the_code_reads_back_and_the_python_copy_runs(self):
        for name in ("a", "b", "c"):
            self.project.capture_object("web", name, {"kind": "id", "value": name})
        keys = {item["key"]: item["id"] for _, item in self.project.catalog("objects")}
        steps = [*self.opening, first(seconds=1), *({**click(name, timeout=.5), "target": keys[name]} for name in ("a", "b", "c")), said("b")]
        names = CodeNames(self.project)
        source = generate("Deneme", steps, names)
        self.assertIn("with ilk_uygun_olani_yap(saniye=1):", source)
        statements, issues = parse(source, names)
        self.assertEqual(issues, [])
        again = reconcile(steps, statements, names, new_id, lambda source: None)
        self.assertEqual([(item["action"], item["params"], level_of(item)) for item in again], [(item["action"], item["params"], level_of(item)) for item in steps])
        self.run_steps()
        relative = convert(self.project, self.data, source, names, lambda source: None)
        self.assertNotIn("ilk_uygun", self.project.path(read_json(self.project.path(relative))["script"]).read_text(encoding="utf-8"))
        report = Runner(self.project, headless=True).run(cases=[relative])[0]["cases"][0]
        self.assertEqual(report["status"], "PASS", report)
        compile(python_script(steps, WebCatalog()), "kopya", "exec")


class ChoicePageTests(StudioCase):
    def test_chosen_steps_become_choices(self):
        self.studio.open_editor(self.case)
        view = self.studio.current_editor().steps
        view.replace([note(0, "a"), note(0, "b"), note(0, "son")])
        view.grid.selectRow(0)
        view.grid.select_rows(0, 1)
        view.enclose(head=new_step(FIRST, params={"seconds": 5, "on_none": "fail"}))
        self.assertEqual(shape(view.steps), [("first", 0), ("log", 1), ("log", 1), ("log", 0)])
        self.assertIn(tr("{} alternatif", 2), view.grid.item(0, 3).text())

    def test_the_draft_stops_at_the_first_that_works(self):
        page = self.studio.recording_page
        page.set_steps([first(), note(1, "a"), note(1, "b"), note(1, "c"), note(0, "son")])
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
                    sent.append(("cevap", None))
                    page.received("replay_step", {"met": payload["params"]["message"] != "a", "why": ""} if payload.get("option") else True)
                else:
                    page.timer.stop()
                    page.advance()
        self.assertFalse(page.running)
        self.assertEqual([page.results[item["id"]] for item in page.steps], ["passed", "skipped", "passed", "skipped", "passed"])


if __name__ == "__main__":
    unittest.main()
