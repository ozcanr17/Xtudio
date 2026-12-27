import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtTest import QTest

from app.browser.browser_targets import browsers
from app.projects import project as projects
from app.projects.project import DEFAULTS, FOLDERS, Project, ProjectError, new_step, read_json, write_json
from app.ui.shell.studio import PAGES
from automation.actions import ACTIONS
from automation.messages import explain
from automation.operations import registry
from automation.runner import Runner
from test_feedback import StudioCase

FORMATS = ROOT / "tests/formats"
KEPT = {"id": "x", "liste": [1, {"a": None}]}


def picture_of(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def saved_projects():
    return [path / "proje" for path in sorted(FORMATS.iterdir())]


class FormatTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def copy_of(self, source):
        return Path(shutil.copytree(source, self.folder / source.parent.name / "proje"))

    def test_every_saved_format_is_valid_without_a_change(self):
        for source in saved_projects():
            with self.subTest(source.parent.name):
                root = self.copy_of(source)
                before = picture_of(root)
                self.assertEqual(Project(root).validate(), [])
                self.assertEqual(picture_of(root), before)

    def test_no_action_or_field_of_a_released_version_is_gone(self):
        operations = {name: {field.name: field.param for field in item.fields} for name, item in registry().items()}
        for folder in sorted(FORMATS.iterdir()):
            with self.subTest(folder.name):
                for name, former in read_json(folder / "actions.json").items():
                    self.assertIn(name, ACTIONS)
                    self.assertEqual(ACTIONS[name].target, former["target"], name)
                    self.assertLessEqual(set(former["params"]), set(ACTIONS[name].params), name)
                for name, former in read_json(folder / "operations.json").items():
                    self.assertIn(name, operations)
                    self.assertLessEqual(former.items(), operations[name].items(), name)

    @unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
    def test_tests_of_a_released_version_still_run(self):
        for source in saved_projects():
            with self.subTest(source.parent.name):
                project = Project(self.copy_of(source))
                report, _ = Runner(project, headless=True).run(cases=["test_cases/TC_001_Login.json", "test_cases/Kodla.json"])
                self.assertEqual(report["status"], "PASS", [(case["name"], case["message"]) for case in report["cases"]])

    def test_the_folders_are_the_written_ones(self):
        project = Project.create(self.folder / "yeni", "Yeni")
        written = (ROOT / "docs/PROJE_YAPISI.md").read_text(encoding="utf-8")
        for folder in FOLDERS.values():
            self.assertTrue((project.root / folder).is_dir(), folder)
            self.assertIn(f"`{folder}/`", written)
        for relative in ("project.json", "configuration/web_catalog.json", ".studio/draft.json", ".studio/schedules.json", ".studio/addresses.json", *DEFAULTS):
            self.assertIn(f"`{relative}`", written)
        self.assertEqual(projects.VERSION, 1)

    def test_a_newer_project_is_refused_untouched(self):
        root = self.copy_of(saved_projects()[-1])
        write_json(root / "project.json", {**read_json(root / "project.json"), "version": projects.VERSION + 1})
        before = picture_of(root)
        with self.assertRaises(ProjectError) as raised:
            Project(root)
        self.assertIn("daha yeni", explain(raised.exception))
        self.assertEqual(picture_of(root), before)

    def test_an_older_project_is_backed_up_then_lifted(self):
        root = self.copy_of(saved_projects()[-1])
        before = picture_of(root)

        def lift(project):
            project.save("variables/global.json", {**read_json(project.path("variables/global.json")), "yeni": 1})

        with patch.object(projects, "VERSION", 2), patch.dict(projects.UPGRADES, {1: lift}):
            project = Project(root)
            self.assertEqual((project.metadata["version"], read_json(project.path("variables/global.json"))["yeni"]), (2, 1))
            Project(root)
        backups = list((root / projects.BACKUPS).glob("*.zip"))
        self.assertEqual(len(backups), 1)
        with zipfile.ZipFile(backups[0]) as packed:
            self.assertEqual({name: packed.read(name) for name in packed.namelist()}, before)

    def test_a_failed_lift_leaves_the_version_and_the_backup(self):
        root = self.copy_of(saved_projects()[-1])

        def broken(project):
            raise OSError("disk")

        with patch.object(projects, "VERSION", 2), patch.dict(projects.UPGRADES, {1: broken}), self.assertRaises(OSError):
            Project(root)
        self.assertEqual(Project(root).metadata["version"], 1)
        self.assertEqual(len(list((root / projects.BACKUPS).glob("*.zip"))), 1)


class OpenTests(StudioCase):
    def former(self):
        root = Path(shutil.copytree(saved_projects()[-1], Path(self.config.name) / "eski"))
        return root

    def documents(self, project):
        return [relative for folder in ("test_cases", "shared_steps", "test_suites") for relative, _ in project.catalog(folder)]

    def test_looking_at_a_former_project_changes_nothing(self):
        root = self.former()
        before = picture_of(root)
        self.studio.open_project(root)
        for page in PAGES:
            self.studio.go_to(page)
            QTest.qWait(30)
        for relative in self.documents(self.studio.project):
            self.studio.open_editor(relative)
            QTest.qWait(30)
        self.studio.go_to("objects")
        QTest.qWait(700)
        self.studio.open_project(self.project.root)
        after = picture_of(root)
        self.assertEqual([name for name in before if after.get(name) != before[name]], [])
        self.assertEqual([name for name in after if name not in before and not name.startswith(".studio/")], [])

    def test_fields_of_a_later_version_survive_editing(self):
        root = self.former()
        for path in (path for path in root.rglob("*.json") if path.parts[-2] in {"test_cases", "shared_steps", "test_suites"}):
            data = read_json(path)
            write_json(path, {**data, "gelecek": KEPT, **({"steps": [{**step, "gelecek": KEPT} for step in data["steps"]]} if "steps" in data else {})})
        catalog = root / "configuration/web_catalog.json"
        data = read_json(catalog)
        write_json(catalog, {**data, "groups": [{**item, "gelecek": KEPT} for item in data["groups"]], "entries": [{**item, "gelecek": KEPT} for item in data["entries"]]})
        self.studio.open_project(root)
        for relative in self.documents(self.studio.project):
            with self.subTest(relative):
                editor = self.studio.open_editor(relative) or self.studio.current_editor()
                if getattr(editor, "steps", None) and "steps" in read_json(root / relative) and read_json(root / relative)["steps"]:
                    editor.steps.insert_steps([new_step("runtime.log", params={"message": "yeni"})], 0)
                else:
                    editor.edit() if hasattr(editor, "edit") else setattr(editor, "dirty", True)
                self.assertTrue(self.studio.save_editor(editor))
                saved = read_json(root / relative)
                self.assertEqual(saved["gelecek"], KEPT)
                self.assertEqual([step.get("gelecek") for step in saved.get("steps", ()) if step.get("params", {}).get("message") != "yeni"], [KEPT] * sum(step.get("params", {}).get("message") != "yeni" for step in saved.get("steps", ())))
        inspector = self.studio.inspector
        inspector.web_catalog.rename_item(inspector.web_catalog.items[0], "Yeni ad")
        inspector.persist_catalog()
        saved = read_json(catalog)
        self.assertEqual({json.dumps(item.get("gelecek")) for item in (*saved["groups"], *saved["entries"])}, {json.dumps(KEPT)})


if __name__ == "__main__":
    unittest.main()
