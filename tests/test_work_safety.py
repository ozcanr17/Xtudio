import datetime as dt
import json
import subprocess
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import ROOT, prepare

prepare()

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from app import scheduled
from app.browser.web_catalog import WebCatalog
from app.language import alphabetic, folded
from app.projects import schedules, windows_tasks
from app.projects.project import Project, new_step, read_json, write_json
from app.projects.references import replace_in_code
from app.projects.run_history import prune, runs
from app.ui.components.sheet import Sheet
from app.ui.components.waiting import waited
from app.ui.steps.step_dialog import StepDialog
from app.ui.steps.step_table import CELL, NOTE
from automation.diagnosis import diagnose
from automation.reporting import draft_path, left_over, recover, recover_all, save_draft
from automation.runner import Runner
from test_feedback import StudioCase

CATALOG = "configuration/web_catalog.json"


def entry(name):
    return {"name": name, "locators": [{"kind": "css", "value": f"#{name}"}], "page_url": "https://a.test/", "page_title": "A", "visible": True, "present": True}


def draft(number=1, process=0, **report):
    return {"id": f"kosu{number}", "root": "", "project": "Deneme", "suite": None, "environment": "local", "started": "2026-12-27T10:00:00+00:00", "status": "CANCELLED", "duration": 3,
            "cases": [{"id": "a", "case_id": "a", "name": "Arama", "status": "PASS", "duration": 1, "steps": [], "remaining": []}], **report}


class ProjectSafetyTests(StudioCase):
    def outside(self, relative, **changes):
        path = self.project.path(relative)
        time.sleep(.02)
        path.write_text(json.dumps({**read_json(path), **changes}, ensure_ascii=False), encoding="utf-8")

    def name_of(self, relative):
        return read_json(self.project.path(relative))["name"]

    def test_a_change_made_elsewhere_is_never_overwritten_unasked(self):
        editor = self.studio.open_editor(self.case)
        self.outside(self.case, description="disarida")
        editor.steps.insert_steps([new_step("runtime.log", params={"message": "c"})], 0)
        self.assertTrue(editor.dirty)
        self.studio.autosave_editors()
        self.assertEqual(read_json(self.project.path(self.case))["description"], "disarida")
        self.assertTrue(editor.dirty)
        self.assertIn("dışında değiştirilmiş", self.studio.footer.note.text())
        with patch("app.ui.shell.studio.choose", return_value="") as asked:
            self.assertFalse(self.studio.save_editor(editor))
        self.assertEqual(asked.call_count, 1)
        with patch("app.ui.shell.studio.choose", return_value="mine"):
            self.assertTrue(self.studio.save_editor(editor))
        self.assertEqual(len(read_json(self.project.path(self.case))["steps"]), 3)
        self.outside(self.case, description="yine", steps=[])
        editor.steps.remove_steps() if hasattr(editor.steps, "remove_steps") else editor.edit()
        editor.dirty = True
        with patch("app.ui.shell.studio.choose", return_value="theirs"):
            self.assertTrue(self.studio.save_editor(editor))
        self.assertEqual(self.studio.current_editor().steps.steps, [])
        self.assertEqual(read_json(self.project.path(self.case))["description"], "yine")

    def test_an_untouched_test_follows_the_file(self):
        self.studio.open_editor(self.case)
        self.outside(self.case, steps=[])
        self.studio.refresh_project()
        self.assertEqual(self.studio.current_editor().steps.steps, [])
        editor = self.studio.current_editor()
        path = self.project.path(self.case)
        path.write_bytes(path.read_bytes())
        self.studio.refresh_project()
        self.assertIs(self.studio.current_editor(), editor)

    def test_own_changes_are_not_taken_for_outside_ones(self):
        editor = self.studio.open_editor(self.case)
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "tags": ["a"]})
        editor.edit()
        with patch("app.ui.shell.studio.choose") as asked:
            self.assertTrue(self.studio.save_editor(editor))
        asked.assert_not_called()

    def test_a_locked_file_is_saved_later(self):
        editor = self.studio.open_editor(self.case)
        editor.steps.insert_steps([new_step("runtime.log", params={"message": "c"})], 0)
        with patch.object(editor, "save", side_effect=PermissionError("kilitli")), patch("app.ui.shell.studio.SAVE_AGAIN", 50):
            self.studio.autosave_editors()
            self.assertTrue(editor.dirty)
        for _ in range(100):
            if not editor.dirty:
                break
            QTest.qWait(10)
        self.assertEqual(len(read_json(self.project.path(self.case))["steps"]), 3)

    def test_opening_many_tests_keeps_only_the_last_ones(self):
        cases = [self.project.create_case(f"Test {number}") for number in range(12)]
        for relative in cases:
            self.studio.open_editor(relative)
        self.assertEqual([editor.relative for editor in self.studio.editors()], cases[-6:])
        dirty = self.studio.editors()[0]
        dirty.dirty = True
        self.studio.open_editor(cases[0])
        self.assertIn(dirty, self.studio.editors())
        self.assertEqual(len(self.studio.editors()), 6)
        dirty.dirty = False

    def test_a_broken_plan_file_is_kept_and_told(self):
        plan = {**schedules.fresh(self.case, "Gece"), "time": "03:00"}
        path = self.project.path(schedules.PLANS)
        path.parent.mkdir(exist_ok=True)
        path.write_text('[{"id": "eski", ', encoding="utf-8")
        project = self.studio.project
        self.assertEqual(schedules.load(project), [])
        self.assertIn(schedules.PLANS, project.broken)
        self.studio.told_broken = set()
        self.studio.warn_broken()
        self.assertIn("schedules.json", self.studio.footer.note.text())
        schedules.save(project, [plan])
        self.assertEqual([found["name"] for found in schedules.load(project)], ["Gece"])
        self.assertEqual([place.read_text(encoding="utf-8") for place in path.parent.glob("schedules.bozuk-*.json")], ['[{"id": "eski", '])
        self.assertNotIn(schedules.PLANS, project.broken)
        write_json(path, [plan, {"id": "tuhaf", "time": "25:99", "target": self.case}])
        schedules.save(project, [{**plan, "name": "Sabah"}])
        self.assertEqual([found.get("name", found["id"]) for found in read_json(path)], ["Sabah", "tuhaf"])

    def test_a_broken_catalog_is_told_and_repaired(self):
        path = self.project.path(CATALOG)
        path.parent.mkdir(exist_ok=True)
        path.write_text("{bozuk", encoding="utf-8")
        self.studio.close_project()
        self.studio.open_project(self.project.root)
        QTest.qWait(20)
        inspector = self.studio.inspector
        self.assertIn("kataloğu okunamadı", self.studio.footer.note.text())
        inspector.web_catalog.ingest(entry("yeni"))
        inspector.persist_catalog()
        self.assertEqual(path.read_text(encoding="utf-8"), "{bozuk")
        with patch("app.ui.objects.catalog_editing.choose", return_value=""):
            inspector.repair_catalog()
        self.assertEqual(path.read_text(encoding="utf-8"), "{bozuk")
        with patch("app.ui.objects.catalog_editing.choose", return_value="new"):
            inspector.repair_catalog()
        self.assertEqual([item["name"] for item in read_json(path)["entries"]], ["yeni"])
        self.assertEqual(len(list(path.parent.glob("web_catalog.bozuk-*.json"))), 1)

    def test_opening_a_catalog_file_asks_and_can_be_undone(self):
        inspector, other = self.studio.inspector, WebCatalog()
        for name in ("a", "b"):
            inspector.catalog.ingest(entry(name))
        other.ingest(entry("c"))
        path = Path(self.config.name) / "dis.json"
        write_json(path, other.document())
        names = lambda: sorted(item["name"] for item in inspector.catalog.items)
        with patch("app.ui.objects.catalog_editing.QFileDialog.getOpenFileName", return_value=(str(path), "")):
            with patch("app.ui.objects.catalog_editing.ask", return_value=False):
                inspector.load_catalog()
            self.assertEqual(names(), ["a", "b"])
            with patch("app.ui.objects.catalog_editing.ask", return_value=True):
                inspector.load_catalog()
        self.assertEqual(names(), ["c"])
        self.assertIs(inspector.catalog, inspector.web_catalog)
        inspector.undo_catalog()
        self.assertEqual(names(), ["a", "b"])
        inspector.redo_catalog()
        self.assertEqual(names(), ["c"])

    def test_save_in_the_leaving_question_saves_the_step(self):
        step = new_step("runtime.log", params={"message": "ilk"})
        dialog = StepDialog(self.project, step, self.studio)
        dialog.show()
        dialog.description.setText("yeni")
        with patch("app.ui.components.sheet.unsaved", return_value="save"):
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertEqual((dialog.result(), dialog.result_step["description"]), (1, "yeni"))

    def test_save_in_the_leaving_question_creates_the_project(self):
        folder, seen = Path(self.config.name) / "yeni", []

        def fill():
            sheet = next(widget for widget in QApplication.topLevelWidgets() if isinstance(widget, Sheet) and widget.isVisible())
            sheet.findChild(QLineEdit, "projectFolder").setText(str(folder))
            sheet.leave(True)
            seen.append(sheet.isVisible())
            sheet.findChild(QLineEdit, "projectName").setText("Kasa")
            sheet.leave(True)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(100, fill)
        with patch("app.ui.components.sheet.unsaved", return_value="save"):
            self.studio.new_project()
        self.assertEqual((seen, self.studio.project.name), ([True], "Kasa"))

    def test_a_test_using_an_object_opens_in_the_editor(self):
        self.studio.show_resource(self.case)
        self.assertEqual(self.studio.current_editor().relative, self.case)
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)

    def test_an_open_set_lists_tests_created_later(self):
        editor = self.studio.open_editor(self.project.create_suite("Gece"))
        self.project.create_case("Sonradan")
        self.assertIn("Sonradan", [name for _, name in editor.free_cases()])

    def test_search_and_order_know_turkish_letters(self):
        for name in ("İptal işlemi", "IŞIK testi", "Çanta", "Zil", "Ödeme"):
            self.project.create_case(name)
        self.studio.refresh_project()
        tree = self.studio.test_list
        shown = lambda: [item.text(0) for item in tree.items() if not item.isHidden()]
        self.assertEqual(shown(), ["Arama", "Çanta", "IŞIK testi", "İptal işlemi", "Ödeme", "Zil"])
        for text, found in (("iptal", ["İptal işlemi"]), ("ışık", ["IŞIK testi"]), ("odeme", ["Ödeme"]), ("ÇANTA", ["Çanta"])):
            tree.filter.setText(text)
            self.assertEqual(shown(), found, text)
        self.assertEqual((folded("IŞIK İĞNE"), sorted(["İz", "Iz", "ız", "Hz"], key=alphabetic)), ("isik igne", ["Hz", "Iz", "ız", "İz"]))

    def test_a_result_updates_only_its_row_and_looks_the_same(self):
        inside = [new_step("runtime.log", params={"message": str(number)}) for number in range(3)]
        for step in inside[:2]:
            step["level"] = 1
        steps = [new_step("flow.repeat", params={"count": 2}), *inside, {**new_step("runtime.log", params={"message": "kapali"}), "enabled": False}]
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "steps": steps})
        editor = self.studio.open_editor(self.case)
        table, counted = editor.steps.grid, []
        shown = lambda: [[table.item(row, column).data(role) for column in range(table.columnCount())] + [table.rowHeight(row)] for row in range(table.rowCount()) for role in (CELL, NOTE, Qt.ItemDataRole.ToolTipRole)]
        editor.begin()
        with patch.object(editor.steps, "refresh", side_effect=lambda *_: counted.append(1) or type(editor.steps).refresh(editor.steps, *_)):
            for number, status in ((0, "RUNNING"), (1, "RUNNING"), (1, "PASS"), (2, "RUNNING"), (2, "FAIL"), (0, "PASS"), (3, "RUNNING"), (3, "ERROR")):
                event = {"id": steps[number]["id"], "index": number + 1, "description": "x", "action": steps[number]["action"], "status": status, "duration": .1}
                editor.mark({**event, **({"message": "Beklenmeyen"} if status in {"FAIL", "ERROR"} else {})})
        quick, problems = shown(), [problem.text for problem in table.problems()]
        self.assertEqual((len(counted), table.currentRow()), (1, 3))
        editor.steps.refresh()
        self.assertEqual(shown(), quick)
        self.assertEqual([problem.text for problem in table.problems()], problems)

    def test_the_step_window_hides_every_private_field(self):
        for name, sensitive, hidden in (("Şifre", False, True), ("Giriş PIN", False, True), ("Alan", True, True), ("Şehir", False, False)):
            with self.subTest(name):
                target = read_json(self.project.path(self.project.capture_object("web", name, {"kind": "css", "value": f"#a{name}"}, {"name": name, "sensitive": sensitive})))["id"]
                dialog = StepDialog(self.project, new_step("object.write", target, {"value": "x"}), self.studio)
                self.assertEqual(dialog.private(target), hidden)
                dialog.deleteLater()

    def test_a_cut_run_keeps_its_finished_tests(self):
        with patch.object(self.studio, "is_running", return_value=False):
            self.studio.run_event({"type": "state", "state": "RUNNING", "run_id": "kosu1"})
            self.studio.last_report, self.studio.run_ended, self.studio.run_problem, self.studio.run_empty = None, False, "", ""
            save_draft(self.project.path("reports"), draft())
            self.studio.process_finished(1, None)
        self.assertEqual([(run["id"], run["cases"]) for run in runs(self.project)], [("kosu1", 1)])
        self.assertEqual(self.studio.last_report.stem, "kosu1")
        self.assertFalse(draft_path(self.project.path("reports"), "kosu1").exists())

    def test_a_draft_left_by_a_dead_process_returns_on_opening(self):
        reports = self.project.path("reports")
        save_draft(reports, draft(1))
        save_draft(reports, draft(2))
        for number, process in ((1, 999999), (2, None)):
            place = draft_path(reports, f"kosu{number}")
            data = json.loads(place.read_text(encoding="utf-8"))
            place.write_text(json.dumps({**data, **({"process": process} if process else {})}), encoding="utf-8")
        self.assertEqual(list(left_over(reports)), ["kosu1"])
        self.studio.close_project()
        self.studio.open_project(self.project.root)
        self.assertEqual([run["id"] for run in runs(self.project)], ["kosu1"])
        self.assertTrue(draft_path(reports, "kosu2").exists())

    def test_a_second_window_is_noticed(self):
        code = ("import sys\nfrom app.bootstrap import prepare\nprepare()\nfrom pathlib import Path\nfrom app.ui.shell.claim import Claim\n"
                "claim = Claim(Path(sys.argv[1]).resolve())\nprint(claim.take(4321), claim.held, flush=True)\nsys.stdin.read()\n")
        self.assertTrue(self.studio.claim.held)
        run = lambda: subprocess.Popen([sys.executable, "-c", code, str(self.project.root)], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        other = run()
        self.assertEqual(other.stdout.readline().split(), [str(int(self.studio.winId())), "False"])
        other.communicate()
        self.studio.close_project()
        other = run()
        self.assertEqual(other.stdout.readline().split(), ["None", "True"])
        with patch("app.ui.shell.studio.choose", return_value="go") as asked, patch("app.ui.shell.studio.bring_forward") as forward:
            self.studio.open_project(self.project.root)
        self.assertEqual((asked.call_count, forward.call_args.args, self.studio.project), (1, (4321,), None))
        with patch("app.ui.shell.studio.choose", return_value="stay"):
            self.studio.open_project(self.project.root)
        self.assertEqual((self.studio.project.root, self.studio.claim.held), (self.project.root, False))
        now = dt.datetime.now().replace(microsecond=0)
        schedules.save(self.project, [{**schedules.fresh(self.case, "Gece"), "time": now.strftime("%H:%M")}])
        with patch.object(self.studio.scheduler, "start") as started:
            self.studio.scheduler.since = now - dt.timedelta(minutes=2)
            self.studio.scheduler.check(now + dt.timedelta(minutes=1))
        started.assert_not_called()
        other.communicate()
        self.studio.close_project()
        self.studio.open_project(self.project.root)
        self.assertTrue(self.studio.claim.held)

    def test_a_search_on_the_screen_can_be_stopped(self):
        page, begun = self.studio.images_page, threading.Event()
        self.picture(self.project.path("images/a.png"))
        for name in ("Bir", "Iki"):
            self.project.save(f"images/{name}.json", {"id": name, "key": name, "name": name, "file": "images/a.png", "similarity": .9})
        page.open_folder("images")

        def search(project, record, timeout, checkpoint):
            begun.set()
            while True:
                checkpoint()
                time.sleep(.01)

        def settle():
            for _ in range(300):
                if not page.searching:
                    return
                QTest.qWait(10)
            self.fail("search goes on")
        with patch("app.ui.pages.images_page.search_screen", search):
            page.show_record("images/Bir.json")
            page.search_btn.click()
            for _ in range(200):
                if begun.is_set():
                    break
                QTest.qWait(10)
            self.assertEqual(page.search_btn.text(), "Aramayı durdur")
            page.search_btn.click()
            settle()
        self.assertEqual((page.search_btn.text(), self.studio.footer.note.text()), ("Ekranda ara", "Arama durduruldu."))
        with patch("app.ui.pages.images_page.search_screen", return_value=(1, .97, .2, 1)):
            page.search_btn.click()
            page.show_record("images/Iki.json")
            settle()
        self.assertNotIn("Bulundu", page.answer.text())
        self.assertIn("başka bir kayıt açık", self.studio.footer.note.text())


class FileSafetyTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.project = Project.create(self.folder / "proje", "Deneme")

    def test_a_python_test_never_takes_an_existing_file(self):
        script = self.project.path("test_cases/Giris.py")
        script.write_text("eski = 1\n", encoding="utf-8")
        relative = self.project.create_case("Giris", "python")
        self.assertEqual(script.read_text(encoding="utf-8"), "eski = 1\n")
        own = self.project.path(read_json(self.project.path(relative))["script"])
        self.assertNotEqual(own, script)
        own.write_text("kendi = 1\n", encoding="utf-8")
        moved = self.project.move(relative, "test_cases/klasor/Yeni.json")
        moved = moved if isinstance(moved, str) else "test_cases/klasor/Yeni.json"
        carried = self.project.path(read_json(self.project.path(moved))["script"])
        self.assertEqual((carried.read_text(encoding="utf-8"), own.exists(), carried.parent.name), ("kendi = 1\n", False, "klasor"))
        self.project.delete(moved)
        self.assertEqual((carried.exists(), script.exists()), (False, True))

    def test_one_broken_file_does_not_hide_the_others(self):
        good = self.project.create_case("Saglam")
        self.project.save(good, {**read_json(self.project.path(good)), "steps": [new_step("runtime.log", params={"message": "a"})]})
        self.project.path("test_cases/Bozuk.json").write_text("{", encoding="utf-8")
        self.assertEqual([relative for relative, _ in self.project.catalog("test_cases")], [good])
        self.assertEqual(list(self.project.broken), ["test_cases/Bozuk.json"])
        report, _ = Runner(self.project, headless=True).run(cases=(good,))
        self.assertEqual(report["status"], "PASS")

    def test_private_variables_stay_out_of_a_shared_package(self):
        self.project.save("variables/environments/local.json", {"ANAHTAR": "gizlideger"})
        package = self.folder / "a.zip"
        for private, count in ((False, 0), (True, 1)):
            self.project.export(package, False, private)
            with zipfile.ZipFile(package) as bundle:
                self.assertEqual(sum(b"gizlideger" in bundle.read(name) for name in bundle.namelist()), count)

    def test_renaming_keeps_rare_characters(self):
        source = "a = 'x\u2028y'\n\x0c\nclick(web.Giris)\r\nb = 1\n"
        self.assertEqual(replace_in_code(source, [("web.Giris", "web.Kapi")]), source.replace("web.Giris", "web.Kapi"))

    def test_waiting_looks_are_never_pruned(self):
        shot = {"id": "s", "index": 1, "action": "screen.screenshot", "status": "PASS", "screenshot": "screenshots/a.png", "look": True, "duration": 0, "description": "x"}
        with patch("app.projects.run_history.looks", side_effect=lambda report: (int(report["id"] == "kosu1"), 0)):
            for number in (1, 2, 3):
                data = draft(number)
                data["cases"][0]["steps"] = [shot]
                save_draft(self.project.path("reports"), data)
                recover(self.project.path("reports"), data["id"])
                time.sleep(.02)
            self.assertEqual(prune(self.project, 1), 1)
            self.assertEqual({run["id"] for run in runs(self.project)}, {"kosu1", "kosu3"})

    def test_a_draft_survives_a_full_disk(self):
        reports = self.project.path("reports")
        save_draft(reports, draft())
        with patch("automation.reporting.save_report", side_effect=OSError("disk dolu")):
            self.assertIsNone(recover(reports, "kosu1"))
        self.assertTrue(draft_path(reports, "kosu1").exists())
        with patch("automation.browser_host.alive", return_value=False):
            self.assertEqual([place.stem for place in recover_all(reports)], ["kosu1"])

    def test_a_scheduled_run_without_its_project_leaves_a_trace(self):
        with patch("app.bootstrap.work_folder", return_value=self.folder), patch("sys.stderr"):
            self.assertEqual(scheduled.main(str(self.folder / "yok"), "plan"), 1)
            self.assertEqual(scheduled.main(str(self.project.root), "plan"), 1)
        lines = (self.folder / schedules.MISSED).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("yok", lines[0])

    def test_an_unfinished_scheduled_run_is_told(self):
        for process, status in ((999999, "ERROR"), (__import__("os").getpid(), "RUNNING")):
            schedules.note(self.project, "plan", {"started": "2026-12-27T10:00:00", "status": "RUNNING", "run": "", "message": "", "process": process})
            self.assertEqual(schedules.outcomes(self.project)["plan"]["status"], status)

    def test_a_silent_windows_scheduler_is_told(self):
        with patch("app.projects.windows_tasks.subprocess.run", side_effect=subprocess.TimeoutExpired("schtasks", 20)):
            with self.assertRaisesRegex(ValueError, "20 saniyede yanıt vermedi"):
                windows_tasks.command("/Query")
        word = "Çığ öşü".encode("oem", "replace").decode("oem")
        code, said = windows_tasks.command("/c", f"echo {word}", tool="cmd")
        self.assertEqual((code, said), (0, word))

    def test_slow_work_leaves_the_window_alive(self):
        application, ticks, enough = QApplication.instance() or QApplication([]), [], threading.Event()
        from PySide6.QtCore import QTimer
        timer = QTimer(interval=10)
        timer.timeout.connect(lambda: (ticks.append(1), len(ticks) > 10 and enough.set()))
        timer.start()
        self.assertTrue(waited(lambda: enough.wait(20)))
        timer.stop()
        with self.assertRaisesRegex(ValueError, "olmadı"):
            waited(lambda: (_ for _ in ()).throw(ValueError("olmadı")))
        del application

    def test_a_web_object_named_image_is_not_taken_for_a_picture(self):
        step = new_step("object.click", "web.Image_1")
        verdict = diagnose(step, {"status": "ERROR", "message": "MissingTarget: Missing web target: {'name': 'Image 1'}"}, page={"url": "https://a.test"})
        self.assertNotIn("görsel", verdict["text"].lower())
        step = new_step("object.click", "images.a")
        self.assertIn("görsel", diagnose(step, {"status": "ERROR", "message": "MissingTarget: Image did not reach the requested state: a.png."})["text"].lower())


if __name__ == "__main__":
    unittest.main()
