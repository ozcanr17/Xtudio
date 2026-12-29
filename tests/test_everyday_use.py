import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.browser.web_catalog import WebCatalog
from app.projects.project import new_step
from app.ui.components import theme
from app.ui.steps.operation_picker import OPERATION, ROLE
from automation.operations import object_operations, sections
from test_feedback import StudioCase


class SizeTests(StudioCase):
    def tearDown(self):
        theme.choose_font_size(theme.FONT_SIZE)

    def test_the_text_size_stays_within_four_of_the_usual(self):
        for wanted, found in ((10, 10), (18, 18), (4, 10), (40, 18), ("16", 16), ("x", 14), (None, 14)):
            theme.choose_font_size(wanted)
            self.assertEqual(theme.font_size(), found, wanted)

    def test_the_setting_is_kept_and_read_at_the_next_start(self):
        from app.ui.shell.studio import Studio
        QSettings().setValue("ui_size", 17)
        other = Studio()
        self.addCleanup(other.close)
        self.assertEqual(theme.font_size(), 17)
        self.assertGreater(theme.scaled(100), 100)


class ScreenTests(StudioCase):
    def write(self, *steps):
        self.project.save(self.case, {"id": "arama", "name": "Arama", "mode": "steps", "steps": list(steps)})
        self.studio.refresh_project()
        self.studio.open_editor(self.case)
        self.app.processEvents()
        return self.studio.current_editor()

    def test_tab_walks_through_the_whole_test_page(self):
        self.write(new_step("runtime.log", params={"message": "a"}))
        self.studio.go_to("tests")
        self.studio.activateWindow()
        self.studio.test_list.plan_btn.setFocus()
        seen = []
        for _ in range(12):
            QTest.keyClick(QApplication.focusWidget() or self.studio, Qt.Key.Key_Tab)
            seen.append(QApplication.focusWidget())
        if None in seen:
            self.skipTest("Pencere odak alamadi")
        self.assertGreater(len(set(map(id, seen))), 6)

    def test_results_never_squeeze_the_step_names(self):
        steps = [new_step("runtime.log", params={"message": "uzunca bir not"}) for _ in range(3)]
        editor = self.write(*steps)
        self.studio.resize(1280, 720)
        QTest.qWait(60)
        if self.studio.width() < 1280:
            self.skipTest("Ekran 1280 noktadan dar")
        self.assertFalse(editor.steps.grid.isColumnHidden(1))
        editor.steps.results = {step["id"]: {"id": step["id"], "status": "PASS"} for step in editor.steps.steps}
        editor.steps.refresh()
        QTest.qWait(60)
        self.assertTrue(editor.steps.grid.isColumnHidden(1))
        self.assertGreater(min(editor.steps.grid.columnWidth(column) for column in (2, 3)), 100)

    def test_each_new_document_is_named_in_its_own_words(self):
        asked = []
        with patch.object(self.studio, "prompt", lambda title, label: asked.append((title, label)) or ""):
            self.studio.new_case()
            self.studio.new_case(folder="shared_steps")
            self.studio.new_suite()
        self.assertEqual(asked, [("Yeni test", "Test adı"), ("Yeni adım seti", "Adım setinin adı"), ("Yeni set", "Set adı")])

    def test_a_missing_password_is_not_called_a_missing_picture(self):
        self.write(new_step("object.write", params={"value": "${env:RPA_YOK}"}))
        with patch("app.projects.image_links.passwords.lacking", return_value="“Kasa” parolası bu bilgisayarda kayıtlı değil."), patch.object(self.studio.footer, "message") as told:
            self.studio.warn_lost_images()
        self.assertEqual(told.call_args.args[0], "Arama: “Kasa” parolası bu bilgisayarda kayıtlı değil.")

    def test_everyday_words_find_the_right_step(self):
        editor = self.write(new_step(""))
        editor.steps.grid.selectRow(0)
        self.app.processEvents()
        picker = editor.panel.picker

        def first(words):
            picker.finder.setText(words)
            rows = [picker.list.item(index).data(ROLE) for index in range(picker.list.count())]
            return rows[0].text if rows[0].kind == OPERATION else ""
        for words, wanted in (("sürükle", "Sürükle ve bırak"), ("kaybol", "Kaybolmasını bekle"), ("mobil", "Sayfa boyutunu ayarla"), ("excel", "Dosyadaki her satır için (For Each)")):
            self.assertEqual(first(words), wanted, words)


class ObjectTests(unittest.TestCase):
    def test_pages_with_one_title_can_be_told_apart(self):
        catalog = WebCatalog()
        for place, tail in enumerate(("", "#ozet", "?panel=1#ozet", "?panel=1&renk=mavi")):
            catalog.ingest({"id": f"n{place}", "name": "Kaydet", "role": "button", "tag": "button", "page_title": "Panel", "page_url": "https://ofis.test/ana.html" + tail,
                            "site_key": "ofis.test", "site_url": "https://ofis.test/", "candidates": [{"kind": "css", "selector": f"#n{place}"}]})
        names = [catalog.shown_name(group) for group in catalog.groups.values() if group["kind"] == "page"]
        self.assertEqual(len(names), len(set(names)), names)

    def test_a_table_checks_its_cells_first_and_the_rest_is_grouped(self):
        _, checks, others = object_operations("web", {"role": "table", "tag": "table"})
        self.assertEqual(checks[0].label, "Hücredeki yazıyı kontrol et")
        self.assertGreater(len(sections(others)), 4)


if __name__ == "__main__":
    unittest.main()
