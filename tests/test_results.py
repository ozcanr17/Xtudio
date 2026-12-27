import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.browser.browser_targets import browsers
from app.projects.project import Project, new_step, read_json
from app.projects.run_history import delete_run, export_run, prune, runs
from automation.operations import SECTIONS, free_operations, registry, section_of, sections
from automation.runner import Runner

PAGE = ROOT / "examples/demo_web_app/index.html"
CHROME = any(channel == "chrome" for channel, _ in browsers())


class ClassificationTests(unittest.TestCase):
    def test_every_operation_has_one_place(self):
        self.assertLessEqual({section_of(item) for item in registry().values()}, set(SECTIONS))
        groups = {key: [item.name for item in items] for key, _, _, items in sections(free_operations())}
        self.assertEqual(groups["browser"][:2], ["tarayici_ac", "tarayiciyi_kapat"])
        self.assertIn("sayfada_yaziyi_kontrol_et", groups["check"])
        self.assertEqual(sorted({name for names in groups.values() for name in names}), sorted(item.name for item in free_operations()))


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.project = Project.create(self.folder / "proje", "Mağaza")

    def run_case(self, name, steps, options=None):
        relative = self.project.create_case(name)
        self.project.save(relative, {**read_json(self.project.path(relative)), "steps": steps})
        with patch.dict("os.environ", {"RPA_STUDIO_RUN_OPTIONS": json.dumps(options or {})}):
            return Runner(self.project, headless=True).run(cases=[relative])[0]

    def test_runs_are_listed_exported_pruned_and_deleted(self):
        self.run_case("Bir", [new_step("runtime.log", params={"message": "<b>selam</b>"})])
        self.run_case("İki", [new_step("assert.equal", params={"actual": "a", "expected": "b"})])
        found = runs(self.project)
        self.assertEqual([(item["name"], item["status"]) for item in found], [("İki", "FAIL"), ("Bir", "PASS")])
        text = export_run(self.project, found[0], self.folder / "r.html").read_text(encoding="utf-8")
        self.assertIn("Beklenen: b. Bulunan: a", text)
        self.assertNotIn("http", text)
        with zipfile.ZipFile(export_run(self.project, found[0], self.folder / "r.zip")) as bundle:
            self.assertEqual({"rapor.html", "rapor.json", "rapor.csv", "rapor.xml"}, set(bundle.namelist()))
        self.project.path("reports/bozuk.json").write_text("{", encoding="utf-8")
        self.assertEqual(len(runs(self.project)), 2)
        self.assertEqual(prune(self.project, 0), 0)
        self.assertEqual((prune(self.project, 1), [item["name"] for item in runs(self.project)]), (1, ["İki"]))
        with self.assertRaises(ValueError):
            delete_run(self.project, {**found[0], "path": str(self.folder / "r.json")})
        delete_run(self.project, found[0])
        self.assertEqual(runs(self.project), [])

    @unittest.skipUnless(CHROME, "Installed Chrome is unavailable")
    def test_browser_steps_checks_and_pictures(self):
        report = self.run_case("Tarayıcı", [
            new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": PAGE.as_uri()}),
            new_step("web.zoom", params={"percent": 150}), new_step("web.window", params={"state": "fullscreen"}),
            new_step("web.press", params={"keys": "Tab"}), new_step("assert.url_contains", params={"expected": "index.html"}),
            new_step("assert.page_text_absent", params={"expected": "Olmayan yazı"}), new_step("web.history", params={"direction": "refresh"}), new_step("web.close")],
            {"screenshots": "all"})
        self.assertEqual(report["status"], "PASS", report)
        shots = [step.get("screenshot") for step in report["cases"][0]["steps"]]
        self.assertTrue(all(self.project.path(path).is_file() for path in shots[:-1]), shots)
        record = runs(self.project)[0]
        self.assertIn("data:image/png;base64,", export_run(self.project, record, self.folder / "r.html").read_text(encoding="utf-8"))
        delete_run(self.project, record)
        self.assertFalse(self.project.path(shots[0]).exists())


class ResultsPageTests(HistoryTests):
    test_runs_are_listed_exported_pruned_and_deleted = test_browser_steps_checks_and_pictures = None

    def setUp(self):
        from app.ui.shell.studio import Studio
        super().setUp()
        self.app = QApplication.instance() or QApplication([])
        self.app.setOrganizationName("Xtudio Tests")
        self.app.setApplicationName("Tests " + self.folder.name)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(self.folder))
        self.run_case("Geçen", [new_step("runtime.log", params={"message": "selam"})])
        self.run_case("Kalan", [new_step("assert.equal", params={"actual": "a", "expected": "b"})])
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.show()
        self.studio.open_project(self.project.root)
        self.page = self.studio.results_page

    def test_results_are_filtered_run_again_and_deleted(self):
        page, studio = self.page, self.studio
        studio.caption.navigation.button(4).click()
        self.assertIs(studio.pages.currentWidget(), page)
        self.assertEqual((page.list.rowCount(), page.title.full), (2, "Kalan"))
        self.assertEqual(page.steps.item(0, 2).text(), "Başarısız")
        page.kind.setCurrentIndex(page.kind.findData("passed"))
        self.assertEqual((page.list.rowCount(), page.title.full), (1, "Geçen"))
        page.search.setText("yok")
        self.assertEqual(page.pages.currentIndex(), 0)
        page.search.clear()
        page.rerun()
        for _ in range(400):
            if studio.last_report and not studio.is_running():
                break
            QTest.qWait(25)
        self.assertEqual(len(page.records), 3)
        studio.open_report()
        self.assertEqual((studio.pages.currentWidget(), page.record["id"]), (page, studio.last_report.stem))
        with patch("app.ui.pages.results_page.ask", return_value=True):
            page.remove()
        self.assertEqual(len(page.records), 2)

    def test_questions_open_inside_the_window(self):
        from app.ui.components.picture_view import client_area
        from app.ui.components.sheet import ask
        seen = []

        def look():
            sheet = QApplication.activeModalWidget()
            QTimer.singleShot(0, sheet, sheet.reject)
            seen.extend((self.studio.frameGeometry().contains(sheet.frameGeometry()), bool(sheet.windowFlags() & Qt.WindowType.FramelessWindowHint),
                         sheet.geometry() == client_area(self.studio)))
            QTest.keyClick(sheet, Qt.Key.Key_Escape)

        QTimer.singleShot(50, look)
        self.assertFalse(ask(self.page, "Sil", "“Arama” testi silinsin mi? " + "Bu testi kullanan setler: Gece koşusu, Haftalık kontrol, Ödeme adımları. " * 6, "Sil", "Vazgeç", danger=True))
        self.assertEqual(seen, [True, True, True])


if __name__ == "__main__":
    unittest.main()
