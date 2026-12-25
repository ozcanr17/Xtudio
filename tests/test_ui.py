import os
import tempfile
import unittest
from unittest.mock import patch

from app.bootstrap import prepare
prepare()
os.environ.setdefault("RPA_STUDIO_TEST_RIGHT_MONITOR", "1")

try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QMenuBar, QPushButton, QToolBar
except ImportError:
    QApplication = None

from app.demo import create_demo
from app.project import read_json


@unittest.skipUnless(QApplication, "PySide6 is not available")
class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        cls.config = tempfile.TemporaryDirectory()
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setApplicationName("Studio Test")
        cls.app.setOrganizationName("Xtudio Tests")
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.config.name)

    @classmethod
    def tearDownClass(cls):
        cls.config.cleanup()

    def wait_for(self, callback, detail=lambda: ""):
        for _ in range(160):
            if callback():
                return
            QTest.qWait(50)
        self.fail(detail())

    def test_frameless_window_opens_on_objects(self):
        from app.ui.frame import resize_hit
        from app.ui.studio import Studio

        studio = Studio()
        self.addCleanup(studio.close)
        studio.show()
        QTest.qWait(50)
        self.assertTrue(studio.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertFalse(studio.findChildren(QMenuBar))
        self.assertFalse(studio.findChildren(QToolBar))
        self.assertIs(studio.pages.currentWidget(), studio.inspector)
        self.assertIsNone(studio.project)
        self.assertTrue(studio.inspector.live_btn.isVisible())
        for control in (studio.inspector.scan_btn, studio.inspector.live_btn, studio.inspector.pick_btn):
            self.assertFalse(control.isEnabled())
        self.assertTrue(studio.inspector.open_btn.property("primary"))
        self.assertEqual(studio.inspector.panel.intro.title.text(), "Bir web sayfası açarak başla")
        self.assertEqual(resize_hit(1, 1, 1280, 720, 5), 13)
        self.assertEqual(resize_hit(1279, 719, 1280, 720, 5), 17)
        self.assertIsNone(resize_hit(500, 100, 1280, 720, 5))
        QTest.mouseClick(studio.caption.maximize, Qt.MouseButton.LeftButton)
        self.assertTrue(studio.isMaximized())
        self.assertEqual(studio.caption.maximize.accessibleName(), "Geri yükle")
        QTest.mouseClick(studio.caption.maximize, Qt.MouseButton.LeftButton)
        self.assertFalse(studio.isMaximized())
        studio.close()

    def test_new_project_and_object_studio_appearance(self):
        from pathlib import Path
        from app.project import Project
        from app.ui.studio import Studio

        studio = Studio()
        self.addCleanup(studio.close)
        studio.show()
        started = QApplication.font().family()
        self.assertEqual(QApplication.font().pixelSize(), 14)

        def choose_font():
            dialog = QApplication.activeModalWidget()
            self.assertEqual(list(dialog.sections), ["Genel", "Tarayıcı", "Tarama", "İstemler", "Bağlantı"])
            fonts = dialog.findChild(QComboBox, "fontChoice")
            self.assertLessEqual({"Inter", "Figtree", "DM Sans", "Source Sans 3", "Nunito Sans", "Noto Sans"},
                                 {fonts.itemText(index) for index in range(fonts.count())})
            fonts.setCurrentIndex(fonts.findText("Figtree"))
            self.assertEqual(QApplication.font().family(), "Figtree")
            return dialog

        QTimer.singleShot(0, lambda: choose_font().reject())
        QTest.mouseClick(studio.caption.settings, Qt.MouseButton.LeftButton)
        self.assertEqual(QApplication.font().family(), started)
        QTimer.singleShot(0, lambda: choose_font().save())
        QTest.mouseClick(studio.caption.settings, Qt.MouseButton.LeftButton)
        self.assertEqual((QApplication.font().family(), studio.settings.value("ui_font")), ("Figtree", "Figtree"))
        studio.settings.remove("ui_font")
        studio.apply_theme()
        with tempfile.TemporaryDirectory() as folder:
            def fill_project():
                dialog = QApplication.activeModalWidget()
                dialog.findChild(QLineEdit, "projectName").setText("Kalite Kontrol")
                dialog.findChild(QLineEdit, "projectFolder").setText(folder)
                next(btn for btn in dialog.findChildren(QPushButton) if btn.text() == "Projeyi oluştur").click()

            QTimer.singleShot(0, fill_project)
            studio.show_tests()
            QTest.mouseClick(studio.blank.new_project, Qt.MouseButton.LeftButton)
            path = Path(folder) / "Kalite_Kontrol"
            self.assertEqual(studio.project.root, path.resolve())
            self.assertEqual(Project(path).name, "Kalite Kontrol")
            self.assertTrue(studio.blank.new_case.isVisible())
            studio.close()

    def test_case_editor_add_reorder_remove_and_run(self):
        from app.ui.studio import Studio
        with tempfile.TemporaryDirectory() as folder:
            project = create_demo(folder)
            studio = Studio()
            self.addCleanup(studio.close)
            studio.resize(1366, 768)
            studio.show()
            studio.open_project(project.root)
            relative = "test_cases/TC_001_Login.json"
            editor = studio.open_editor(relative)
            grid = editor.steps
            original = len(grid.steps)
            def fill_step():
                dialog = QApplication.activeModalWidget()
                dialog.action.setCurrentIndex(dialog.action.findData("runtime.wait"))
                dialog.fields["seconds"].setText("0")
                QTest.mouseClick(dialog.apply_btn, Qt.MouseButton.LeftButton)

            QTimer.singleShot(0, fill_step)
            grid.grid.selectRow(original - 1)
            grid.add_dialog()
            self.assertEqual(len(grid.steps), original + 1)
            moved = grid.steps[-1]["id"]
            QTest.mouseClick(grid.up_btn, Qt.MouseButton.LeftButton)
            self.assertEqual(grid.steps[-2]["id"], moved)
            QTest.mouseClick(grid.delete_btn, Qt.MouseButton.LeftButton)
            self.assertEqual(len(grid.steps), original)
            studio.save_current()
            self.assertEqual(len(read_json(project.path(relative))["steps"]), original)
            studio.run(headless=True)
            for _ in range(200):
                if not studio.is_running():
                    break
                QTest.qWait(50)
            self.assertTrue(studio.last_report, studio.console.toPlainText())
            self.assertEqual(read_json(studio.last_report)["status"], "PASS")
            self.assertEqual(studio.results.count(), 2)
            studio.close()

    def test_inspector_action_adds_and_persists_step(self):
        from app.ui.studio import Studio
        from pathlib import Path
        import os
        if not (Path(os.environ.get("ProgramFiles", "C:/Program Files")) /
                "Google/Chrome/Application/chrome.exe").is_file():
            self.skipTest("Installed Chrome is unavailable")
        with tempfile.TemporaryDirectory() as folder:
            project = create_demo(folder)
            studio = Studio()
            self.addCleanup(studio.close)
            studio.show()
            studio.open_project(project.root)
            path = "test_cases/TC_001_Login.json"
            editor = studio.open_editor(path)
            length = len(editor.steps.steps)
            studio.show_inspector()
            inspector = studio.inspector
            inspector.engine_choice.setCurrentIndex(1)

            def detail():
                return inspector.status.text() + "\n" + inspector.panel.result.text()

            panel = inspector.panel
            QTest.mouseClick(inspector.open_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: inspector.connected and not inspector.pending, detail)
            self.assertFalse(inspector.results.rowCount())
            QTest.mouseClick(inspector.scan_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: not inspector.pending and inspector.results.rowCount(), detail)
            row = next(index for index, entry in enumerate(inspector.entries)
                       if entry.get("attributes", {}).get("data-testid") == "username")
            inspector.results.selectRow(row)
            self.wait_for(lambda: panel.info is not None, detail)
            self.assertEqual(panel.operation.name, "yaz")
            panel.form.fields["deger"].editor.setText("operator")
            panel.timeout.setText("2.5")
            QTest.mouseClick(panel.run_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: inspector.status.text() == "İşlem tamamlandı.", detail)
            self.wait_for(lambda: panel.info.get("value") == "operator", detail)
            panel.choose("degeri_kontrol_et")
            panel.form.fields["beklenen"].editor.setText("başka")
            QTest.mouseClick(panel.run_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: "Bulunan: operator" in panel.result.text(), detail)
            panel.choose("yaz")
            self.assertEqual(panel.form.fields["deger"].editor.text(), "operator")
            QTest.mouseClick(panel.add_btn, Qt.MouseButton.LeftButton)
            self.assertIs(studio.pages.currentWidget(), inspector)
            self.assertEqual(len(editor.steps.steps), length + 1)
            saved = read_json(project.path(path))["steps"][-1]
            self.assertEqual(saved["action"], "object.write")
            self.assertEqual(saved["timeout"], 2.5)
            self.assertIn(project.lookup("objects", saved["target"])[1]["key"], {"username", "operations_console_xtudio_demo.username"})
            studio.show_tests()
            panel = editor.panel
            captured = next(entry for entry in inspector.entries if entry.get("attributes", {}).get("data-testid") == "password")
            QTest.mouseClick(panel.new_btn, Qt.MouseButton.LeftButton)
            panel.list.setCurrentItem(panel.items[captured["id"]])
            self.assertEqual(panel.operation.name, "yaz")
            self.assertFalse(panel.timeout.isVisible())
            QTest.mouseClick(panel.more_btn, Qt.MouseButton.LeftButton)
            self.assertTrue(panel.timeout.isVisible())
            self.assertEqual(panel.form.fields["deger"].editor.text(), "${env:RPA_TEST_PASSWORD}")
            panel.form.fields["deger"].editor.clear()
            QTest.keyClicks(panel.form.fields["deger"].editor, "acik-parola")
            count = len(editor.steps.steps)
            QTest.mouseClick(panel.add_btn, Qt.MouseButton.LeftButton)
            self.assertEqual(len(editor.steps.steps), count)
            self.assertIn("ortam değişkeni", panel.error.text())
            panel.form.fields["deger"].editor.setText("${env:RPA_TEST_PASSWORD}")
            QTest.keyClicks(panel.timeout, "3.5")
            QTest.mouseClick(panel.add_btn, Qt.MouseButton.LeftButton)
            self.assertEqual(editor.steps.steps[-1]["timeout"], 3.5)
            self.assertEqual(editor.steps.steps[-1]["action"], "object.write")
            inspector.flush_catalog()
            self.assertTrue(studio.close_project())
            studio.open_project(project.root)
            self.assertIn(captured["id"], [entry["id"] for entry in studio.inspector.entries])
            studio.close()

    def test_start_to_first_web_test_in_narrow_window(self):
        from app.ui.studio import Studio
        from pathlib import Path
        import os
        if not (Path(os.environ.get("ProgramFiles", "C:/Program Files")) /
                "Google/Chrome/Application/chrome.exe").is_file():
            self.skipTest("Installed Chrome is unavailable")
        with tempfile.TemporaryDirectory() as folder:
            project = create_demo(folder)
            studio = Studio()
            self.addCleanup(studio.close)
            studio.resize(900, 600)
            studio.show()
            QTest.qWait(50)
            self.assertTrue(all(dock.isHidden() for dock in
                                (studio.explorer_dock, studio.properties_dock)))
            studio.show_tests()
            with patch("app.ui.studio.QFileDialog.getExistingDirectory", return_value=folder):
                QTest.mouseClick(studio.blank.open_project, Qt.MouseButton.LeftButton)
            self.assertEqual(studio.project.root, project.root)

            def name_test():
                prompt = QApplication.activeModalWidget()
                prompt.setTextValue("Güdümlü web testi")
                prompt.accept()

            QTimer.singleShot(0, name_test)
            QTest.mouseClick(studio.blank.new_case, Qt.MouseButton.LeftButton)
            editor = studio.current_editor()
            self.assertEqual(editor.data["name"], "Güdümlü web testi")
            self.assertFalse(studio.footer.next_btn.isVisible())
            studio.show_inspector()
            inspector = studio.inspector
            inspector.engine_choice.setCurrentIndex(1)
            self.assertFalse(inspector.panel.add_btn.isEnabled())
            QTest.mouseClick(inspector.open_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: inspector.connected and not inspector.pending, inspector.status.text)
            self.assertFalse(inspector.results.rowCount())
            QTest.mouseClick(inspector.scan_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: not inspector.pending and inspector.results.rowCount(), inspector.status.text)
            row = next(index for index, entry in enumerate(inspector.entries)
                       if entry.get("attributes", {}).get("data-testid") == "username")
            item = inspector.items_by_id[inspector.entries[row]["id"]]
            inspector.navigation.scrollToItem(item)
            visible = inspector.navigation.visualItemRect(item)
            QTest.mouseClick(inspector.navigation.viewport(), Qt.MouseButton.LeftButton, pos=visible.center())
            self.assertEqual(inspector.panel.title.text(), "Username")
            self.assertEqual(inspector.panel.operation.name, "yaz")
            self.wait_for(lambda: inspector.panel.info is not None, inspector.status.text)
            inspector.panel.scroll.ensureWidgetVisible(inspector.panel.add_btn)
            QTest.qWait(30)
            self.assertTrue(inspector.panel.start_page.isVisible())
            QTest.keyClicks(inspector.panel.form.fields["deger"].editor, "operator")
            QTest.mouseClick(inspector.panel.add_btn, Qt.MouseButton.LeftButton)
            self.assertEqual([item["action"] for item in editor.steps.steps],
                             ["web.open", "web.navigate", "object.write"])
            self.assertEqual(editor.steps.steps[1]["params"]["url"], "project:resources/demo/index.html")
            self.assertFalse(inspector.panel.start_page.isVisible())
            studio.show_tests()
            self.assertEqual(studio.footer.next_btn.text(), "Testi çalıştır")
            QTest.mouseClick(studio.footer.next_btn, Qt.MouseButton.LeftButton)
            self.assertIs(studio.pages.currentWidget(), studio.tests_page)
            self.wait_for(lambda: studio.last_report and not studio.is_running(), studio.console.toPlainText)
            self.assertEqual(read_json(studio.last_report)["status"], "PASS")
            self.assertEqual(studio.output.currentWidget(), studio.results)
            self.assertTrue(studio.output.isHidden())
            self.assertEqual(editor.header.badge.text(), "3 adımın hepsi geçti")
            reopened = read_json(project.path(editor.relative))
            self.assertEqual(reopened["steps"][-1]["params"]["value"], "operator")
            studio.close()

    def test_live_web_objects_without_project_and_filter(self):
        from pathlib import Path
        import os
        from app.bootstrap import ROOT
        from app.ui.studio import Studio

        if not (Path(os.environ.get("ProgramFiles", "C:/Program Files")) /
                "Google/Chrome/Application/chrome.exe").is_file():
            self.skipTest("Installed Chrome is unavailable")
        studio = Studio()
        self.addCleanup(studio.close)
        studio.resize(920, 610)
        studio.show()
        scan = studio.inspector
        scan.engine_choice.setCurrentIndex(1)
        scan.url.setText((ROOT / "examples/demo_web_app/index.html").as_uri())
        self.assertFalse(scan.live_btn.isEnabled())
        QTest.mouseClick(scan.open_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: scan.connected and scan.live_btn.isEnabled(), scan.status.text)
        self.assertFalse(scan.entries)
        QTest.mouseClick(scan.live_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: scan.mode == "live" and scan.results.rowCount() > 0, scan.status.text)
        self.assertIsNone(studio.project)
        self.assertTrue(scan.live_btn.property("active"))
        self.assertEqual(scan.live_btn.text(), "Canlı: açık")
        studio.resize(1280, 720)
        QTest.qWait(30)
        self.assertEqual(scan.live_btn.text(), "Canlı Tarama: açık")
        studio.resize(920, 610)
        QTest.qWait(30)
        QTest.mouseClick(scan.live_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: not scan.mode, scan.status.text)
        scan.filter.setText("Sign in")
        scan.role_filter.setCurrentText("Düğme")
        self.assertEqual(scan.result_pages.currentWidget(), scan.navigation)
        visible = [item for item in scan.items_by_id.values() if not item.isHidden()]
        self.assertEqual([item.text(0) for item in visible], ["Sign in"])
        scan.navigation.setCurrentItem(visible[0])
        self.assertEqual(scan.panel.title.text(), "Sign in")
        scan.toggle_results_view()
        self.assertIs(scan.result_pages.currentWidget(), scan.results)
        self.assertEqual(scan.panel.title.text(), "Sign in")
        scan.filter.setText("")
        scan.role_filter.setCurrentIndex(0)
        entry = next(item for item in scan.entries if item.get("attributes", {}).get("data-testid") == "username")
        scan.navigation.setCurrentItem(scan.items_by_id[entry["id"]])
        self.wait_for(lambda: scan.panel.info is not None, scan.status.text)
        scan.panel.form.fields["deger"].editor.setText("draft")
        scan.panel.scroll.ensureWidgetVisible(scan.panel.draft_btn)
        QTest.qWait(30)
        QTest.mouseClick(scan.panel.draft_btn, Qt.MouseButton.LeftButton)
        draft = studio.recording_page
        self.assertEqual(draft.steps[-1]["params"]["value"], "draft")
        self.assertIsNone(studio.project)
        studio.pages.setCurrentWidget(draft)
        QTest.mouseClick(draft.play_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: not draft.running, draft.feedback.text)
        self.assertEqual(draft.feedback.text(), "Taslak başarıyla çalıştı.")
        studio.pages.setCurrentWidget(draft)
        QTest.mouseClick(scan.record_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: scan.recording is not None and scan.timer.isActive(), scan.status.text)
        self.assertEqual(scan.record_btn.text(), "Kaydı durdur")
        QTest.mouseClick(scan.record_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: scan.recording is None and not scan.mode, scan.status.text)
        self.assertEqual(draft.steps[-1]["params"]["value"], "draft")
        studio.close()
