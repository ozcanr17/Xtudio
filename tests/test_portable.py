import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import ROOT, local_folder, on_network, prepare, work_folder

prepare()

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton, QWidget

from app.browser import browser_targets
from app.identity import LAUNCHER, start_command
from app.projects.project import Project, new_step
from app.ui.components.widgets import CodeEdit, GlideRow
from automation import screen_text
from automation.browser_host import allow_page
from automation.errors import AutomationError
from automation.geometry import Region
from automation.vision import Vision
from test_feedback import StudioCase


class PortableTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)

    def test_a_missing_browser_gives_way_to_an_installed_one(self):
        found = {"msedge": Path("msedge.exe")}
        with patch.object(browser_targets, "executable", found.get):
            self.assertEqual([browser_targets.available(name) for name in ("chrome", "msedge")], ["msedge", "msedge"])

    def test_the_bundled_browser_is_the_last_choice(self):
        program = self.root / "chromium-1/chrome-win64/chrome.exe"
        program.parent.mkdir(parents=True)
        program.touch()
        empty = {name: str(self.root / "bos") for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")}
        with patch.dict(os.environ, {**empty, "PLAYWRIGHT_BROWSERS_PATH": str(self.root)}):
            self.assertEqual(browser_targets.available("chrome"), "chromium")

    def test_each_browser_has_its_own_permission_page(self):
        self.assertEqual([allow_page(name).split(":")[0] for name in ("chrome", "msedge", "msedge-beta")], ["chrome", "edge", "edge"])

    def test_the_package_starts_with_its_own_program(self):
        (self.root / LAUNCHER).touch()
        with patch("app.identity.MAIN", self.root / "main.py"), patch.object(sys, "platform", "win32"):
            self.assertEqual(start_command(), [str(self.root / LAUNCHER)])

    def test_every_process_starts_light(self):
        code = "from app.bootstrap import prepare; prepare(); import numpy, cv2, psutil; print(psutil.Process().memory_info().private >> 20)"
        clean = {name: value for name, value in os.environ.items() if name != "OPENBLAS_NUM_THREADS"}
        said = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=clean, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertLess(int(said.stdout), 150, said.stderr)

    def test_windows_types_made_on_another_computer_do_no_harm(self):
        import comtypes

        copy = self.root / "comtypes"
        shutil.copytree(Path(comtypes.__file__).parent, copy, ignore=shutil.ignore_patterns("gen", "__pycache__"))
        (copy / "gen").mkdir()
        (copy / "gen/__init__.py").touch()
        (copy / "gen/_944DE083_8FB8_45CF_BCB7_C477ACB2F897_0_1_0.py").write_text("raise ImportError('Typelib different than module')", encoding="ascii")
        code = ("import sys; from app.bootstrap import prepare; prepare(); sys.path.insert(0, sys.argv[1]); from pywinauto.uia_defines import IUIA; IUIA();"
                "import comtypes; print(comtypes.__file__); print(comtypes.gen.__path__[0])")
        said = subprocess.run([sys.executable, "-c", code, str(self.root)], cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(said.returncode, 0, said.stderr)
        used, made = map(Path, said.stdout.split("\n")[:2])
        self.assertEqual(used.parent.resolve(), copy.resolve())
        self.assertFalse(made.exists() or made.is_relative_to(copy))

    def test_browser_data_never_sits_on_a_network_drive(self):
        self.assertTrue(on_network("\\\\sunucu\\kisiler\\AppData"))
        self.assertFalse(on_network(str(ROOT)))
        usual, near = self.root / "gezici", self.root / "yerel"
        with patch.dict(os.environ, {"LOCALAPPDATA": str(near)}):
            self.assertEqual(local_folder(usual), usual)
            self.assertEqual(local_folder("\\\\sunucu\\kisiler\\AppData"), near / "Xtudio")

    def test_a_locked_folder_moves_the_work_to_the_user(self):
        blocked = self.root / "kilitli"
        blocked.touch()
        with patch("app.bootstrap.ROOT", blocked), patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}):
            self.assertEqual(work_folder("logs"), self.root / "Xtudio/logs")

    def test_text_is_read_without_the_windows_reader(self):
        bundled = self.root / "tesseract.exe"
        bundled.touch()
        reader = screen_text.ScreenText()
        with patch.object(screen_text, "BUNDLED", bundled), patch.object(reader, "windows", side_effect=AutomationError("yok")) as windows, \
                patch.object(reader, "tesseract", return_value=[]) as own:
            reader.local(self.root / "a.png", "tur")
            reader.local(self.root / "a.png", "tur")
        self.assertEqual((windows.call_count, own.call_count), (2, 2))

    def test_a_region_of_a_missing_screen_is_searched_on_this_one(self):
        vision = Vision(None)
        self.addCleanup(vision.close)
        screen = Region(0, 0, 1920, 1080)
        with patch.object(vision, "monitors", return_value=[screen, screen]):
            self.assertEqual(vision.fitted(Region(2020, 100, 300, 200), [1920, 0, 1920, 1080]), Region(100, 100, 300, 200))
            self.assertEqual(vision.fitted(Region(10, 10, 50, 50)), Region(10, 10, 50, 50))
            self.assertEqual(vision.fitted(Region(1800, 0, 400, 100)), Region(1800, 0, 120, 100))

    def test_inner_python_steps_are_numbered_once(self):
        from automation.runner import Runner

        project = Project.create(self.root / "proje", "Deneme")
        case = project.create_case("Kod")
        script = "from automation import *\nwith step('Dis'):\n    with step('Ic'):\n        pass\n    with step('Ic 2'):\n        pass\nwith step('Son'):\n    pass\n"
        project.path("libraries/kod.py").write_text(script, encoding="utf-8")
        project.save(case, {**json.loads(project.path(case).read_text(encoding="utf-8")), "mode": "python", "script": "libraries/kod.py"})
        steps = Runner(project, headless=True).run(cases=[case])[0]["cases"][0]["steps"]
        self.assertEqual([(step["index"], step["description"], step.get("level", 0)) for step in steps],
                         [(1, "Dis", 0), (2, "Ic", 1), (3, "Ic 2", 1), (4, "Son", 0)])


class CalmTests(StudioCase):
    def test_looking_at_tests_saves_nothing(self):
        other = self.project.create_case("Baska")
        self.studio.refresh_project()
        for relative in (self.case, other, self.case):
            self.studio.open_editor(relative)
            QTest.qWait(60)
            self.assertFalse(self.studio.current_editor().dirty)

    def test_only_a_different_text_counts_as_a_change(self):
        field, seen = CodeEdit(), []
        field.setPlainText("a = 1")
        field.content_changed.connect(lambda *_: seen.append(field.toPlainText()))
        field.document().markContentsDirty(0, 3)
        self.assertEqual(seen, [])
        field.setPlainText("a = 2")
        self.assertEqual(seen, ["a = 2"])

    def test_the_arrow_opens_a_set(self):
        cases = [self.project.create_case(name) for name in ("Bir", "Iki")]
        for relative in cases:
            self.project.save(relative, {**self.project.lookup("test_cases", relative)[1], "steps": [new_step("runtime.log", params={"message": "a"})]})
        self.studio.refresh_project()
        self.studio.run(cases=cases)
        for _ in range(600):
            if not self.studio.is_running():
                break
            QTest.qWait(20)
        self.studio.go_to("results")
        page = self.studio.results_page
        before = len(page.lines)
        box = page.list.content_rect(0, page.list.visualRect(page.list.model().index(0, 0)))
        QTest.mouseClick(page.list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(box.left() + page.list.gutter + 6, box.center().y()))
        self.assertEqual(abs(len(page.lines) - before), 2)

    def test_a_moved_button_slides_to_its_place(self):
        holder = QWidget()
        row = GlideRow(holder)
        extra, kept = QPushButton("Ek"), QPushButton("Kalan")
        for control in (extra, kept):
            row.addWidget(control)
        row.addStretch()
        holder.resize(400, 40)
        holder.show()
        QTest.qWait(30)
        place = kept.x()
        extra.hide()
        row.activate()
        self.assertGreater(kept.x(), 11)
        self.assertLessEqual(kept.x(), place)
        QTest.qWait(400)
        self.assertLess(kept.x(), place)


if __name__ == "__main__":
    unittest.main()
