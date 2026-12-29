import tempfile
import threading
import unittest
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from test_every_action import QuietHandler
from test_feedback import StudioCase
from test_flow import FlowPageTests, note, shape, step
from app.language import tr
from app.projects.project import Project, new_id, new_step
from automation.names import CodeNames
from automation.operations import registry
from automation.runner import Runner
from automation.script import generate, parse, reconcile
from automation.steps import FIRST, LOOPS, OTHERWISE, PLAIN, enclosed, is_condition, level_of, replaced, settled

SITE = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>Mağaza</title><body>
<h1 id="ad">Ayşe Yılmaz</h1><button id="kapat" onclick="this.remove();durum.textContent='kapandı'">Kapat</button><p id="durum">açık</p>
<p id="toplam">Toplam: 1.249,50 TL</p><input id="kutu"></body></html>"""


def css(value):
    return {"engine": "web", "locator": {"kind": "css", "value": value}}


def when(level, action, target="", timeout=.4, **params):
    return {**new_step(action, css(target) if target else "", params), "condition": True, "timeout": timeout, **({"level": level} if level else {})}


def met(*rest, **params):
    return when(*rest, timeout=10, **params)


class ConditionRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.folder.cleanup)
        root = Path(cls.folder.name)
        (root / "site").mkdir()
        (root / "site/index.html").write_text(SITE, encoding="utf-8")
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root / "site")))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/index.html"
        cls.project = Project.create(root / "p", "p")

    def run_steps(self, steps, mode="steps"):
        name = new_id()
        extra = {}
        if mode == "python":
            self.project.path(f"test_cases/{name}.py").write_text(steps, encoding="utf-8")
            extra, steps = {"script": f"test_cases/{name}.py"}, []
        self.project.save(f"test_cases/{name}.json", {"id": name, "name": "Deneme", "mode": mode, "steps": steps, **extra})
        events = []
        report, _ = Runner(self.project, headless=True, emit=events.append).run(cases=[f"test_cases/{name}.json"])
        self.logs = [event["message"] for event in events if event["type"] == "log" and event.get("level") == "INFO"]
        return report["cases"][0]

    def story(self):
        return [step(0, "web.open"), step(0, "web.navigate", url=self.url),
                met(0, "object.click", "#kapat"), note(1, "tıklandı"), step(0, OTHERWISE), note(1, "yok"),
                when(0, "object.click", "#kapat"), note(1, "yine tıklandı"), step(0, OTHERWISE), note(1, "artık yok"),
                met(0, "assert.text", "#durum", expected="kapandı"), when(1, "object.visible", "#hic"), note(2, "görünmez"), step(1, OTHERWISE), note(2, "iç değilse"),
                {**met(0, "object.read_text", "#ad"), "store": "ad"}, note(1, "merhaba ${ad}"),
                when(0, "object.write", "#yokki", value="x"), note(1, "yazıldı"), note(0, "son")]

    def test_every_action_can_decide(self):
        result = self.run_steps(self.story())
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["tıklandı", "artık yok", "iç değilse", "merhaba Ayşe Yılmaz", "son"])
        decided = [item["met"] for item in result["steps"] if "met" in item]
        self.assertEqual(decided, [True, False, True, False, True, False])
        self.assertTrue(result["steps"][6]["why"])
        self.assertTrue(all(item["status"] in {"PASS", "SKIP"} for item in result["steps"]))

    def test_python_code_decides_the_same(self):
        project = self.project
        steps = [step(0, "web.open"), step(0, "web.navigate", url=self.url),
                 when(0, "assert.page_text", expected="Mağaza yok"), note(1, "var"), step(0, OTHERWISE), note(1, "yok"),
                 met(0, "assert.page_text", expected="Ayşe"), note(1, "Ayşe burada")]
        source = generate("Deneme", steps, CodeNames(project))
        self.assertIn("kosul=True", source)
        result = self.run_steps("from automation import *\n\n\n" + source + "\n\ntest_deneme()\n", "python")
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["yok", "Ayşe burada"])

    def test_a_mistake_is_not_a_missed_condition(self):
        for bad in (when(0, ""), when(0, "assert.page_text", expected="${tanimsiz}")):
            result = self.run_steps([step(0, "web.open"), bad, note(1, "a"), step(0, OTHERWISE), note(1, "b")])
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual(self.logs, [])


class ConditionEditingTests(unittest.TestCase):
    def test_every_operation_survives_as_a_condition_in_code(self):
        with tempfile.TemporaryDirectory() as folder:
            names = CodeNames(Project.create(Path(folder) / "p", "p"))
            steps = [when(0, "")]
            for operation in registry().values():
                action = next(iter(operation.actions.values()))
                if action in PLAIN or operation.target_kind == "object":
                    continue
                values = {field.name: field.default if field.default is not None else field.choices[0][0] if field.choices else "7" for field in operation.fields}
                action, params = operation.build(values)
                item = {**new_step(action, "hedef" if operation.target_kind else "", params)}
                steps += [item if is_condition(item) else {**item, "condition": True}, note(1, "a")]
            statements, issues = parse(generate("T", steps, names), names)
            self.assertEqual([issue.message for issue in issues], [])
            self.assertEqual(reconcile(steps, statements, names, new_id, None), steps)
            plain = parse("def test_t():\n    if sayfada_yaziyi_kontrol_et(\"a\"):\n        bekle(1)\n    else:\n        bekle(2)\n", names)
            self.assertEqual((plain[1], plain[0][0].spec["condition"]), ([], True))
            self.assertEqual(len(parse("def test_t():\n    sayfada_yaziyi_kontrol_et(\"a\", kosul=True)\n", names)[1]), 1)

    def test_a_condition_becomes_plain_and_steps_are_enclosed(self):
        steps = settled([when(0, "assert.page_text", expected="a"), note(1, "b"), step(0, OTHERWISE), note(1, "c"), note(0, "d")])
        plain = {key: value for key, value in steps[0].items() if key != "condition"}
        self.assertEqual(shape(replaced(steps, 0, plain)), [("page_text", 0), ("log", 0), ("log", 0), ("log", 0)])
        made = enclosed([note(0, "a"), note(0, "b"), note(0, "c")], [1, 2], new_step("", condition=True))
        self.assertEqual([level_of(item) for item in made], [0, 0, 1, 1])
        self.assertIsNone(enclosed([note(0, "a"), note(0, "b"), note(0, "c")], [0, 2], new_step("", condition=True)))


class ConditionPageTests(StudioCase):
    opened = FlowPageTests.opened

    def test_a_condition_is_built_from_the_panel(self):
        editor = self.opened(new_step("comment", description="ilk"))
        steps, grid, panel = editor.steps, editor.steps.grid, editor.panel
        grid.selectRow(0)
        steps.when_btn.click()
        self.assertEqual(grid.currentRow(), 1)
        self.assertEqual(panel.asking.text(), tr("Koşul: ne olursa?"))
        offered = {name for name in panel.operations}
        known = {name for name, item in registry().items() if not set(item.actions.values()) & {*LOOPS, OTHERWISE, FIRST}}
        self.assertEqual(known - offered - {name for name in known if name.startswith("gorsel")}, {name for name in known - offered if registry()[name].topic == tr("Diğer")})
        panel.choose("sayfada_yaziyi_kontrol_et")
        panel.form.fields["beklenen"].editor.setText("Hoş geldin")
        panel.commit()
        self.assertTrue(panel.step["condition"])
        panel.inside_btn.click()
        self.assertEqual([level_of(item) for item in steps.steps], [0, 0, 1])
        grid.selectRow(1)
        self.assertFalse(panel.else_box.isHidden())
        panel.otherwise_btn.click()
        self.assertEqual([(item["action"], level_of(item)) for item in steps.steps[2:]], [("", 1), (OTHERWISE, 0), ("", 1)])
        self.assertEqual(grid.currentRow(), 4)
        grid.selectRow(1)
        panel.otherwise_btn.click()
        self.assertEqual((len(steps.steps), grid.currentRow()), (6, 5))
        grid.selectRow(1)
        self.assertIn(tr("Koşul (If)"), grid.item(1, 1).text())
        panel.when_box.setChecked(False)
        self.assertTrue(panel.save())
        self.assertEqual([(item["action"], level_of(item)) for item in steps.steps], [("comment", 0), ("assert.page_text", 0), ("", 0), ("", 0), ("", 0)])
        grid.selectRow(2)
        steps.enclose()
        self.assertEqual([level_of(item) for item in steps.steps], [0, 0, 0, 1, 0, 0])

    def test_the_draft_follows_a_missed_condition(self):
        page = self.studio.recording_page
        page.set_steps([when(0, "assert.page_text", expected="x"), note(1, "a"), step(0, OTHERWISE), note(1, "b")])
        for met, told in ((True, "a"), (False, "b")):
            sent = []
            with patch.object(self.studio.inspector, "send", side_effect=lambda command, payload=None: sent.append((command, payload))):
                page.play()
                page.received("replay_begin")
                for _ in range(100):
                    self.app.processEvents()
                    if not page.running:
                        break
                    if sent and sent[-1][0] == "replay_step":
                        payload = sent[-1][1]
                        sent.append(("cevap", payload["action"]))
                        page.received("replay_step", {"met": met, "why": ""} if payload.get("condition") else True)
                    else:
                        page.timer.stop()
                        page.advance()
            self.assertEqual([payload["params"]["message"] for command, payload in sent if command == "replay_step" and payload["action"] == "runtime.log"], [told])
            self.assertEqual(page.outcome(page.steps[0])["status"], "MET" if met else "UNMET")


del FlowPageTests


if __name__ == "__main__":
    unittest.main()
