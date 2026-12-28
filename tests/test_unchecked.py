import tempfile
import unittest

from app.bootstrap import prepare
prepare()

from app.projects.project import Project, new_step
from app.projects.run_history import outcome_of
from app.ui.shell.guidance import WorkState, guide
from automation.reporting import NOTHING_CHECKED, page
from automation.runner import Runner
from automation.steps import unchecked

LOG, CHECK = new_step("runtime.log", params={"message": "a"}), new_step("assert.equal", params={"expected": 1, "actual": 1})
SEEN = {"engine": "web", "locator": {"kind": "css", "value": "#a"}}


class UncheckedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.project = Project.create(folder.name, "Kontrol")

    def bare(self, *steps, **case):
        return unchecked(self.project, {"steps": list(steps), **case})

    def play(self, *steps, **options):
        self.project.save("test_cases/a.json", {"id": "a", "name": "A", "mode": "steps", "steps": list(steps)})
        return Runner(self.project, headless=True).run(cases=["test_cases/a.json"], **options)[0]

    def test_what_counts_as_a_check(self):
        self.assertTrue(self.bare(LOG))
        self.assertTrue(self.bare(LOG, {**CHECK, "enabled": False}))
        self.assertTrue(self.bare(new_step("runtime.wait", params={"seconds": 1})))
        self.assertTrue(self.bare({**CHECK, "condition": "then"}))
        for step in (CHECK, new_step("object.wait_visible", SEEN), new_step("web.wait_text", params={"text": "a"}), new_step("library.call", "a.b")):
            self.assertFalse(self.bare(LOG, step), step["action"])
        self.assertFalse(self.bare())
        self.assertFalse(self.bare(LOG, setup="hazirlik.ac"))
        self.assertFalse(self.bare(LOG, teardown=[CHECK]))
        self.assertFalse(self.bare(mode="python", script="a.py"))

    def test_a_check_inside_shared_steps_counts(self):
        self.project.save("shared_steps/ortak.json", {"id": "o1", "key": "ortak", "name": "Ortak", "steps": [CHECK]})
        self.assertFalse(self.bare(LOG, new_step("flow.shared", params={"shared": "o1"})))
        self.assertTrue(self.bare(LOG, new_step("flow.shared", params={"shared": "yok"})))

    def test_only_a_whole_passing_run_is_told(self):
        report = self.play(LOG)
        self.assertEqual((report["status"], report["cases"][0]["unchecked"]), ("PASS", True))
        self.assertTrue(outcome_of(report["cases"][0])["unchecked"])
        self.assertIn(NOTHING_CHECKED, page(report, self.project.root))
        self.assertNotIn("unchecked", self.play(LOG, CHECK)["cases"][0])
        self.assertNotIn("unchecked", self.play(LOG, CHECK, selection=[0])["cases"][0])
        self.assertNotIn("unchecked", self.play(LOG, new_step("assert.equal", params={"expected": 1, "actual": 2}))["cases"][0])

    def test_the_footer_says_it_in_one_line(self):
        shown = guide(WorkState(page="tests", test="A", steps=1, runnable=True, outcome="PASS", unchecked=True))
        self.assertEqual((shown.status, shown.level), (NOTHING_CHECKED, "warning"))


if __name__ == "__main__":
    unittest.main()
