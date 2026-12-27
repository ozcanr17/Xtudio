import json
import os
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
from app.projects.run_history import delete_run, drop_films, export_run, films_in, forget_case, prune, runs, runs_of, sweep, weight
from automation.operations import SECTIONS, free_operations, registry, section_of, sections
from automation.reporting import save_report
from automation.messages import explain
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


class Bench(unittest.TestCase):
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

    def filmed(self, *names):
        relatives = [self.project.create_case(name) for name in names]
        for relative in relatives:
            self.project.save(relative, {**read_json(self.project.path(relative)), "steps": [new_step("runtime.log", params={"message": "a"})]})
        report = Runner(self.project, headless=True).run(cases=relatives)[0]
        folder = self.project.path(f"screenshots/{report['id']}")
        folder.mkdir(parents=True, exist_ok=True)
        place = self.project.path(f"reports/{report['id']}.json")
        data = read_json(place)
        for index, case in enumerate(data["cases"], 1):
            case["video"], case["steps"][0]["screenshot"] = (f"screenshots/{report['id']}/{name}" for name in (f"{index}.mp4", f"{index}_1.png"))
            for key in (case["video"], case["steps"][0]["screenshot"]):
                self.project.path(key).write_bytes(b"x" * 700000)
        save_report(place.parent, data)
        return relatives, [case["id"] for case in data["cases"]], next(record for record in runs(self.project) if record["id"] == report["id"])


class HistoryTests(Bench):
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

    def test_only_the_video_can_be_deleted(self):
        _, _, record = self.filmed("Bir")
        films = films_in(self.project, record)
        self.assertEqual((len(films), weight(self.project, [record])), (1, 1400000))
        drop_films(self.project, films)
        kept = runs(self.project)
        self.assertEqual(([item["id"] for item in kept], films_in(self.project, kept[0]), self.project.path(films[0]).exists()), ([record["id"]], [], False))
        self.assertTrue(self.project.path(read_json(Path(record["path"]))["cases"][0]["steps"][0]["screenshot"]).is_file())
        self.assertNotIn("<video", Path(record["path"]).with_suffix(".html").read_text(encoding="utf-8"))

    def test_results_of_a_deleted_test_go_and_the_set_run_stays(self):
        _, (first, second), together = self.filmed("Bir", "İki")
        with patch.dict("os.environ", {"RPA_STUDIO_RUN_OPTIONS": "{}"}):
            Runner(self.project, headless=True).run(cases=["test_cases/Bir.json"])
        self.assertEqual(len(runs_of(self.project, first)), 2)
        forget_case(self.project, first)
        self.assertEqual([record["id"] for record in runs(self.project)], [together["id"]])
        cases = read_json(Path(together["path"]))["cases"]
        self.assertEqual([("video" in case, "screenshot" in case["steps"][0], case["status"]) for case in cases], [(False, False, "PASS"), (True, True, "PASS")])
        self.assertEqual(sorted(path.name for path in self.project.path(f"screenshots/{together['id']}").iterdir()), ["2.mp4", "2_1.png"])

    def test_leftovers_without_a_result_are_swept(self):
        _, _, record = self.filmed("Bir")
        old, fresh, own = (self.project.path(f"screenshots/{name}") for name in ("a" * 32, "b" * 32, "benim klasörüm"))
        for folder in (old, fresh, own):
            folder.mkdir(parents=True)
            (folder / "1.mp4").write_bytes(b"x")
        for folder in (old, own, self.project.path(f"screenshots/{record['id']}")):
            os.utime(folder, (1, 1))
        sweep(self.project)
        self.assertEqual([folder.exists() for folder in (old, fresh, own, self.project.path(f"screenshots/{record['id']}"))], [False, True, True, True])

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


class ResultsPageTests(Bench):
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

    def test_a_deleted_test_leaves_or_takes_its_results(self):
        relatives, _, record = self.filmed("Silinecek")
        self.studio.refresh_project()
        self.page.refresh(record["id"])
        self.assertTrue(self.page.film_btn.isVisibleTo(self.page))
        asked = []

        def answer(checked):
            def reply(*_, extra=None, **__):
                asked.append(extra.text())
                extra.setChecked(checked)
                return True
            return reply

        with patch("app.ui.shell.studio.ask", side_effect=answer(False)):
            self.studio.mutate_resource("delete", relatives[0])
        self.assertEqual(asked, ["Sonuçlarını ve videolarını da sil (1 sonuç, 1 MB)"])
        self.page.show_run(record["id"])
        self.assertTrue(self.page.gone(self.page.record))
        self.assertFalse(self.page.again_btn.isEnabled())
        self.page.kind.setCurrentIndex(self.page.kind.findData("gone"))
        self.assertEqual([item["id"] for item in self.page.shown], [record["id"]])
        with patch("app.ui.pages.results_page.confirm_erase", return_value=True):
            self.page.remove_films([read_json(Path(record["path"]))["cases"][0]["video"]])
        self.assertFalse(self.page.film_btn.isVisibleTo(self.page))
        relatives, _, second = self.filmed("İkinci")
        with patch("app.ui.shell.studio.ask", side_effect=answer(True)):
            self.studio.mutate_resource("delete", relatives[0])
        self.assertNotIn(second["id"], [item["id"] for item in runs(self.project)])
        self.assertFalse(self.project.path(f"screenshots/{second['id']}").exists())

    def test_a_video_open_elsewhere_is_told_and_nothing_is_half_deleted(self):
        relatives, _, record = self.filmed("Açık", "Öteki")
        self.studio.refresh_project()
        self.page.refresh(record["id"])
        films = films_in(self.project, record)
        with self.project.path(films[1]).open("rb"), patch.object(self.studio, "message") as told, patch.object(self.studio.footer, "message") as done, \
                patch("app.ui.pages.results_page.confirm_erase", return_value=True), patch("app.ui.pages.results_page.ask", return_value=True), \
                patch("app.ui.shell.studio.ask", side_effect=lambda *_, extra=None, **__: extra.setChecked(True) or True):
            self.page.remove_films(films)
            left = next(item for item in runs(self.project) if item["id"] == record["id"])
            self.assertEqual((left["films"], self.project.path(films[0]).exists()), ([films[1]], False))
            self.page.remove([left])
            self.studio.mutate_resource("delete", relatives[1])
            self.assertEqual((told.call_count, done.call_count), (3, 0))
        self.assertIn("başka bir programda açık", explain(told.call_args.args[0]))
        self.assertTrue(self.project.path(relatives[1]).is_file())
        self.assertIn(record["id"], [item["id"] for item in runs(self.project)])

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
