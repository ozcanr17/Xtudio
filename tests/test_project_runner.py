import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

from app.projects.libraries import functions
from app.projects.project import Project, ProjectError, new_id, new_step, read_json, write_text
from automation.reporting import all_steps
from automation.runner import Control, Runner


class ProjectRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = Project.create(self.root / "original", "Sample")

    def case(self, name, steps):
        relative = self.project.create_case(name)
        item = read_json(self.project.path(relative))
        item["steps"] = steps
        self.project.save(relative, item)
        return relative, item

    def test_move_archive_reopen_and_reference_protection(self):
        item = self.project.capture_object("web", "go", {"kind": "testid", "value": "go"})
        identifier = read_json(self.project.path(item))["id"]
        key, _ = self.case("TC_001", [new_step("object.click", item)])
        self.assertEqual(list(self.project.search(item, True))[0][0], key)
        with self.assertRaisesRegex(ProjectError, "still in use"):
            self.project.delete(item)
        destination = "objects/web/renamed.json"
        self.project.move(item, destination)
        self.assertEqual(read_json(self.project.path(key))["steps"][0]["target"], destination)
        self.assertEqual(self.project.lookup("objects", identifier)[0], destination)
        archive = self.root / "export.zip"
        self.project.export(archive)
        moved = Project.import_zip(archive, self.root / "a different folder")
        self.assertEqual(moved.lookup("objects", identifier)[0], destination)
        self.assertEqual(moved.validate(), [])
        self.assertEqual(Project(moved.root / "project.json").name, "Sample")
        with self.assertRaises(ProjectError):
            self.project.path("../escape")

    def test_invalid_archive_and_project_documents(self):
        attack = self.root / "bad.zip"
        with zipfile.ZipFile(attack, "w") as file:
            file.writestr("../outside.txt", "outside")
        with self.assertRaisesRegex(ProjectError, "Invalid archive entry"):
            Project.import_zip(attack, self.root / "unpacked")
        self.assertFalse((self.root / "outside.txt").exists())
        write_text(self.project.path("configuration/bad.json"), "{")
        self.assertIn("bad.json", self.project.validate()[0])

    def test_suite_data_reports_and_cli(self):
        self.project.save("resources/test_data/values.json", [{"value": 42}, {"value": 42}])
        relative, item = self.case("TC_001", [
            new_step("runtime.set", params={"name": "observed", "value": "${data.value}"}),
            new_step("assert.equal", params={"actual": "${observed}", "expected": 42}),
        ])
        item["data"] = "resources/test_data/values.json"
        self.project.save(relative, item)
        suite = self.project.create_suite("smoke")
        data = read_json(self.project.path(suite))
        data["cases"].append(item["id"])
        self.project.save(suite, data)
        result = subprocess.run([sys.executable, "-m", "automation", "run", "--project",
                                 str(self.project.root), "--suite", "smoke", "--headless"],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        location = Path(json.loads(result.stdout)["report"])
        report = read_json(location)
        self.assertEqual([case["data_index"] for case in report["cases"]], [0, 1])
        self.assertEqual(report["cases"][0]["steps"][1]["actual"], 42)
        for suffix in (".json", ".html", ".xml", ".csv"):
            self.assertTrue(location.with_suffix(suffix).is_file())

    def test_steps_that_did_not_run_are_reported(self):
        def outcome(*steps, **options):
            relative, _ = self.case(new_id()[:8], [new_step("runtime.log", params={"message": "x"}, **step) for step in steps])
            found = Runner(self.project, headless=True).run(cases=[relative], **options)[0]
            case = found["cases"][0]
            return found["status"], [step["status"] for step in all_steps(case)], [step["index"] for step in case["remaining"]]

        self.assertEqual(outcome({}, {"finish": True}, {}, {}), ("PASS", ["PASS", "PASS", "NOT_RUN", "NOT_RUN"], [3, 4]))
        self.assertEqual(outcome({"enabled": False, "finish": True}, {}), ("SKIP", ["SKIP", "NOT_RUN"], [2]))
        self.assertEqual(outcome({"finish": True}, {}, selection=[0, 1]), ("PASS", ["PASS", "PASS"], []))
        self.assertEqual(outcome({"finish": True}, {}, {}, from_step=1), ("PASS", ["PASS", "PASS"], []))

    def test_assertion_and_secret_redaction(self):
        relative, _ = self.case("Mask", [
            new_step("assert.equal", params={"expected": "other", "actual": "${password}", "soft": True}),
            new_step("runtime.log", params={"message": "Value ${password}"}),
        ])
        events = []
        report, path = Runner(self.project, headless=True, variables={"password": "local-test-secret"},
                              emit=events.append).run(cases=[relative])
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual([row["status"] for row in report["cases"][0]["steps"]], ["FAIL", "PASS"])
        self.assertNotIn("local-test-secret", str(events))
        self.assertNotIn("local-test-secret", path.read_text(encoding="utf-8"))

    def test_breakpoint_step_resume_and_stop(self):
        relative, _ = self.case("Debug", [
            new_step("runtime.log", params={"message": "one"}, breakpoint=True),
            new_step("runtime.wait", params={"seconds": 0.15}),
            new_step("runtime.wait", params={"seconds": 10}),
        ])
        events = []
        control = Control(events.append)
        runner = Runner(self.project, control=control, emit=events.append, debug=True, headless=True)
        result = []
        worker = threading.Thread(target=lambda: result.append(runner.run(cases=[relative])))
        worker.start()
        self.addCleanup(lambda: (control.command("stop"), worker.join(5)))

        def paused(count):
            end = time.monotonic() + 5
            while time.monotonic() < end:
                if sum(e.get("state") == "PAUSED" for e in events) >= count:
                    return
                time.sleep(0.02)
            self.fail(f"Expected {count} pauses: {events}")

        paused(1)
        control.command("step")
        paused(2)
        control.command("continue")
        time.sleep(0.25)
        control.command("stop")
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result[0][0]["status"], "CANCELLED")

    def test_python_uses_project_library_and_ast_discovery(self):
        write_text(self.project.path("libraries/util.py"),
                   'from automation import expect_equal\n\ndef check(left, right):\n    expect_equal(left, right)\n')
        write_text(self.project.path("libraries/no_import.py"), 'raise RuntimeError("do not import")\n\ndef sample():\n    pass\n')
        self.assertIn(("no_import.sample", "", ""), list(functions(self.project)))
        relative = self.project.create_case("Python case", "python")
        data = read_json(self.project.path(relative))
        write_text(self.project.path(data["script"]),
                   'from automation import step\nfrom util import check\nwith step("Verify"):\n    check(2, 2)\n')
        report, _ = Runner(self.project, headless=True).run(cases=[relative])
        self.assertEqual(report["status"], "PASS", report)
        self.assertTrue(any(item["description"] == "Verify" for item in report["cases"][0]["steps"]))
