import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from app.bootstrap import ROOT, application_python, prepare
prepare()

from PySide6.QtCore import QEvent, QSettings, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.browser.browser_targets import browsers
from app.projects.project import Project, read_json

SHOP = ROOT / "examples/demo_web_app/shop.html"


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class EndToEndTests(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.config = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.config.cleanup)
        self.app.setOrganizationName("Xtudio Tests")
        self.app.setApplicationName("E2E " + Path(self.config.name).name)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, self.config.name)
        self.project = Project.create(Path(self.config.name) / "proje", "Mağaza testleri")
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.resize(1280, 720)
        self.studio.show()
        self.studio.open_project(self.project.root)
        self.inspector, self.recording = self.studio.inspector, self.studio.recording_page
        self.inspector.start_worker = self.start_worker

    def start_worker(self):
        self.inspector.buffer = b""
        self.inspector.worker.start(application_python(), ["-m", "tests.driven_inspector"])

    def wait_for(self, callback, what):
        for _ in range(400):
            if callback():
                return
            QTest.qWait(20)
        self.fail(f"{what}: {self.inspector.status.text()} {self.recording.notice} {self.recording.notes} {self.shown()}")

    def click(self, control):
        self.assertTrue(control.isVisible() and control.isEnabled(), control.text())
        QTest.mouseClick(control, Qt.MouseButton.LeftButton)

    def go(self, index):
        self.click(self.studio.caption.navigation.button(index))

    def entry(self, test_id):
        return next((entry for entry in self.inspector.entries
                     if entry.get("attributes", {}).get("data-testid") == test_id), None)

    def user(self, *actions):
        self.wait_for(lambda: not self.inspector.pending, "Tarayıcı meşgul")
        self.inspector.send("windows", {"user": actions})

    def shown(self):
        return [(step["action"], step.get("params", {}).get("value")) for step in self.recording.steps]

    def test_open_scan_record_edit_play_transfer_and_run(self):
        inspector, recording = self.inspector, self.recording
        self.go(0)
        inspector.url.setText(SHOP.as_uri())
        self.click(inspector.open_btn)
        self.wait_for(lambda: inspector.connected and not inspector.pending, "Sayfa açılmadı")
        self.click(inspector.scan_btn)
        self.wait_for(lambda: self.entry("search") and self.entry("product-mavi-kupa"), "Nesneler bulunamadı")

        inspector.filter.setText("ara")
        inspector.navigation.setCurrentItem(inspector.items_by_id[self.entry("search")["id"]])
        self.assertEqual(inspector.panel.kind.text(), "Metin alanı")
        inspector.filter.clear()
        inspector.navigation.setCurrentItem(inspector.items_by_id[self.entry("product-mavi-kupa")["id"]])
        self.assertEqual(inspector.panel.kind.text(), "Bağlantı")
        self.wait_for(lambda: not inspector.pending and not inspector.info_wanted, "Bilgiler okunamadı")

        self.click(self.studio.footer.next_btn)
        self.assertIs(self.studio.pages.currentWidget(), recording)
        self.click(recording.record_btn)
        self.wait_for(lambda: recording.recording and inspector.mode == "record", "Kayıt başlamadı")
        self.user(("type", "[data-testid=search]", "bez"), ("click", "[data-testid=search-button]", ""))
        self.wait_for(lambda: ("object.write", "bez") in self.shown(), "Yazma kaydedilmedi")
        self.user(("click", "[data-testid=product-canta]", ""))
        self.wait_for(lambda: self.shown()[-1][0] == "web.recorded_page" and len(self.shown()) > 6, "Ürün tıklaması kaydedilmedi")
        self.click(recording.record_btn)
        self.wait_for(lambda: not recording.recording and not inspector.pending, "Kayıt durmadı")

        recording.grid.selectRow(self.shown().index(("object.write", "bez")))
        field = recording.editor.form.fields["deger"].editor
        field.selectAll()
        QApplication.sendEvent(field, QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, "çanta"))
        self.click(recording.editor.save_btn)
        self.assertIn(("object.write", "çanta"), self.shown())

        self.click(recording.play_btn)
        self.wait_for(lambda: not recording.running, "Taslak bitmedi")
        self.assertEqual(set(recording.results.values()) - {"skipped"}, {"passed"}, recording.notes)

        def accept():
            dialog = QApplication.activeModalWidget()
            dialog.name.setText("Çanta arama")
            dialog.accept_btn.click()

        QTimer.singleShot(0, accept)
        self.click(self.studio.footer.next_btn)
        editor = self.studio.current_editor()
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        self.assertEqual(editor.data["name"], "Çanta arama")
        self.assertEqual(len(editor.steps.steps), len(recording.steps))

        self.assertEqual(self.studio.footer.next_btn.text(), "Testi çalıştır")
        self.click(self.studio.footer.next_btn)
        self.wait_for(lambda: self.studio.is_running(), "Test başlamadı")
        self.wait_for(lambda: not self.studio.is_running(), "Test bitmedi")
        self.assertEqual(editor.outcome["status"], "PASS", editor.outcome)
        self.assertEqual({editor.steps.results[step["id"]]["status"] for step in editor.steps.steps}, {"PASS"})
        report = read_json(Path(self.studio.last_report))
        self.assertEqual(report["status"], "PASS")
        self.assertIn("çanta", self.project.path(editor.relative).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
