import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.projects.project import Project


@unittest.skipUnless((Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe").is_file(),
                     "Installed Chrome is unavailable")
class ObjectPanelTests(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.resize(1280, 720)
        self.studio.show()
        self.inspector, self.panel = self.studio.inspector, self.studio.inspector.panel
        self.inspector.engine_choice.setCurrentIndex(1)
        self.inspector.url.setText((ROOT / "examples/demo_web_app/elements.html").as_uri())
        self.inspector.open_browser()
        self.idle()
        self.inspector.scan()
        self.idle()

    def idle(self):
        for _ in range(400):
            if not self.inspector.pending and not self.inspector.info_wanted:
                return
            QTest.qWait(20)
        self.fail(self.inspector.status.text())

    def pick(self, **values):
        entry = next(item for item in self.inspector.entries if all(item.get(key) == value for key, value in values.items()))
        self.inspector.navigation.setCurrentItem(self.inspector.items_by_id[entry["id"]])
        self.idle()
        return entry

    def run_operation(self, name, **values):
        self.panel.choose(name)
        for key, value in values.items():
            self.panel.form.fields[key].set(value)
        QTest.mouseClick(self.panel.run_btn, Qt.MouseButton.LeftButton)
        self.idle()
        return self.panel.result.text()

    def test_information_choices_checks_and_reference(self):
        self.pick(name="Kargo")
        self.assertEqual(self.panel.operation.name, "sec")
        editor = self.panel.form.fields["secenek"].editor
        labels = [editor.itemText(index) for index in range(editor.count())]
        self.assertEqual(labels, [option["label"] for option in self.panel.info["options"]])
        self.assertEqual(self.run_operation("sec", secenek=labels[0]), "İşlem tamamlandı.")
        self.assertEqual([option["label"] for option in self.panel.info["options"] if option["selected"]], labels[:1])
        self.panel.timeout.setText("0,5")
        self.assertIn("devre dışı", self.run_operation("sec", secenek=labels[-1]))
        self.panel.timeout.setText("5")
        self.panel.choose("sec")
        QTest.mouseClick(self.panel.run_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(self.panel.result.text(), "Seçenek alanını doldur.")
        self.assertFalse(self.panel.form.fields["secenek"].error.isHidden())
        self.pick(tag="video")
        self.run_operation("ses_duzeyini_ayarla", yuzde=30)
        self.assertAlmostEqual(self.panel.info["media"]["volume"], .3)
        self.pick(name="Renkli düğme")
        self.assertEqual(self.run_operation("rengi_kontrol_et", beklenen="#2F6FD1", kontrol="arka_plan"), "Kontrol geçti.")
        self.panel.timeout.setText("0,5")
        self.assertEqual(self.run_operation("rengi_kontrol_et", beklenen="#00FF00", kontrol="arka_plan"),
                         "Beklenen: #00FF00. Bulunan: #2F6FD1.")
        self.panel.timeout.setText("5")
        project = Project.create(self.folder.name, "Panel")
        self.studio.open_project(project.root)
        self.inspector.scan()
        self.idle()
        self.pick(name="Renkli düğme")
        self.panel.choose("gorseli_karsilastir")
        self.inspector.capture_reference()
        self.idle()
        reference = self.panel.form.values()["referans"]
        self.assertTrue(project.path(reference).is_file())
        QTest.mouseClick(self.panel.run_btn, Qt.MouseButton.LeftButton)
        self.idle()
        self.assertEqual(self.panel.result.text(), "Kontrol geçti.")
