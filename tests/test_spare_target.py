import tempfile
import unittest
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from app.browser.browser_targets import browsers
from app.projects.project import Project, new_step, read_json
from automation.operations import describe_step
from automation.runner import Runner
from automation.script import generate, parse
from automation.names import CodeNames
from test_feedback import StudioCase

PAGE = "<title>Yedek</title><button data-testid='{}' onclick='document.title += 1'>Aç</button><button data-testid='gec' hidden>Geç</button><script>setTimeout(() => document.querySelector('[data-testid=gec]').hidden = false, 900)</script>"


def place(value):
    return {"engine": "web", "locator": {"kind": "testid", "value": value}}


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class SpareRunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.project = Project.create(self.folder.name, "Yedek")
        self.project.path("resources").mkdir(exist_ok=True)
        self.project.path("resources/a.html").write_text(PAGE.format("var"), encoding="utf-8")

    def run_steps(self, *steps):
        relative = self.project.create_case("Yedekli")
        self.project.save(relative, {**read_json(self.project.path(relative)), "failure_policy": "continue", "steps": [
            new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": "project:resources/a.html"}), *steps]})
        events = []
        Runner(self.project, emit=events.append, headless=True).run(cases=[relative])
        return [event for event in events if event["type"] == "step_end"][2:]

    def test_the_first_target_wins_then_the_spare_then_an_error(self):
        click = lambda first, second, **more: {**new_step("object.click", place(first), params={"fallback": place(second)}), "timeout": 4, **more}
        main, late, spare, none = self.run_steps(click("var", "yok"), click("gec", "var"), click("yok", "var"), click("yok", "olmayan", timeout=1))
        self.assertEqual([step["status"] for step in (main, late, spare, none)], ["PASS", "PASS", "PASS", "ERROR"], [step.get("message") for step in (main, late, spare, none)])
        self.assertEqual([step.get("spare") for step in (main, late, spare, none)], [None, None, "used", "missing"])
        self.assertLess(spare["duration"], 3.9)

    def test_a_picture_and_an_object_stand_in_for_each_other(self):
        from automation.vision import Vision
        calls = []

        def perform(vision, operation, target, **options):
            calls.append((operation, target, sorted(options)))
            return operation == "exists" and target == "images.var" or operation != "exists"
        with patch.object(Vision, "perform", perform):
            steps = [{**new_step("object.click", place("yok"), params={"fallback": "images.var", "must_change": True, "at": "3, 4"}), "timeout": 3},
                     {**new_step("object.click", "images.yok", params={"fallback": place("var"), "similarity": 90}), "timeout": 3}]
            first, second = self.run_steps(*steps)
        self.assertEqual((first["status"], first["spare"], second["status"], second["spare"]), ("PASS", "used", "PASS", "used"), (first.get("message"), second.get("message")))
        clicks = [call for call in calls if call[0] == "click"]
        self.assertEqual([call[1] for call in clicks], ["images.var"])
        self.assertNotIn("at", clicks[0][2])

    def test_the_spare_survives_the_code_view(self):
        self.project.path("images").mkdir(exist_ok=True)
        for key in ("ac", "kapa"):
            self.project.save(f"images/{key}.json", {"id": key + "1", "key": key, "name": key, "file": f"images/{key}.png"})
        names = CodeNames(self.project)
        step = new_step("object.click", "images.ac", params={"fallback": "images.kapa"})
        self.assertEqual(describe_step(step)[1]["yedek"], "images.kapa")
        source = generate("Deneme", [step], names)
        self.assertIn('tikla(yedek="images.kapa")', source)
        statements, issues = parse(source, names)
        self.assertEqual((statements[0].spec["params"]["fallback"], issues), ("images.kapa", []))


class SparePanelTests(StudioCase):
    def test_a_spare_is_added_swapped_and_removed(self):
        page = self.studio.recording_page
        self.studio.pages.setCurrentWidget(page)
        self.project.path("images").mkdir(exist_ok=True)
        self.picture(self.project.path("images/ac.png"))
        self.project.save("images/ac.json", {"id": "ac1", "key": "ac", "name": "Aç resmi", "file": "images/ac.png", "similarity": .9})
        page.set_steps([{**new_step("object.write", place("ad"), params={"value": "Ali"}), "object_name": "Ad"}])
        page.grid.selectRow(0)
        panel = page.editor
        self.assertFalse(panel.spare_row.isHidden())
        panel.refresh()
        panel.set_spare("images.ac")
        self.assertEqual(panel.spare_row.name.toolTip() or panel.spare_row.name.full, "Aç resmi")
        self.assertTrue(panel.save())
        self.assertEqual(page.steps[0]["params"], {"value": "Ali", "fallback": "images.ac"})
        self.assertIn("yedeği var", page.grid.item(0, 3).text())
        panel.swap_spare()
        self.assertTrue(panel.save(), panel.error.text())
        step = page.steps[0]
        self.assertEqual((step["target"], step["params"]["value"], step["params"]["fallback"]["locator"]["value"]), ("images.ac", "Ali", "ad"))
        panel.set_spare(None)
        self.assertTrue(panel.save())
        self.assertNotIn("fallback", page.steps[0]["params"])


del StudioCase

if __name__ == "__main__":
    unittest.main()
