import unittest

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from unittest.mock import patch

from test_feedback import StudioCase


class CodeViewTests(StudioCase):
    def shown(self):
        return [control.isVisibleTo(self.editor) for control in self.editor.group.buttons()]

    def test_code_is_offered_only_when_asked_for(self):
        self.editor = editor = self.studio.open_editor(self.studio.project.create_case("Bir"))
        self.assertEqual(self.shown(), [False, False])
        self.studio.code_action.trigger()
        self.assertEqual(self.shown(), [True, True])
        editor.show_view(1)
        self.assertTrue(editor.code_view)
        self.studio.open_settings()
        page = self.studio.settings_page
        self.assertTrue(page.flags["show_code"].isChecked())
        page.flags["show_code"].setChecked(False)
        page.save()
        self.assertEqual((self.shown(), editor.code_view, self.studio.code_action.isChecked()), ([False, False], False, False))

    def test_a_broken_line_can_always_be_reached(self):
        self.editor = editor = self.studio.open_editor(self.studio.project.create_case("Bir"))
        editor.set_broken(True)
        self.assertEqual(self.shown(), [True, True])
        editor.show_view(1)
        self.studio.offer_code(False)
        self.assertTrue(editor.code_view)
        editor.discard_code()
        editor.show_view(0)
        self.assertEqual(self.shown(), [False, False])


class ShortcutTests(StudioCase):
    def held(self, keys):
        return [action.text() for action, _, _ in self.studio.actions if action.shortcut().toString() == keys]

    def test_keys_follow_the_open_page(self):
        studio = self.studio
        for page, name in (("tests", "Testi çalıştır"), ("recording", "Taslağı oynat"), ("objects", "Nesneleri tara"), ("results", "Yeniden çalıştır"),
                           ("images", "Ekranda göster veya dinle")):
            studio.go_to(page)
            self.assertEqual((page, self.held("F5"), len(self.held("F6"))), (page, [name], 1))
        studio.go_to("recording")
        self.assertEqual(self.held("F6"), ["Kaydı veya taslağı durdur"])
        with patch.object(studio, "is_running", return_value=True):
            studio.place_shortcuts()
            self.assertEqual(self.held("F6"), ["Durdur"])
        self.assertEqual([self.held(f"Ctrl+{number}") for number in (1, 2, 3)], [["Tıklayarak seç"], ["Çoklu seç"], ["Canlı tarama"]])

    def test_f5_plays_the_recorded_draft(self):
        studio = self.studio
        studio.show()
        studio.go_to("recording")
        studio.recording_page.set_steps([{"id": "a", "action": "runtime.wait", "params": {"seconds": 0}}])
        studio.activateWindow()
        QApplication.processEvents()
        pressed = []
        studio.recording_page.play_btn.clicked.disconnect()
        studio.recording_page.play_btn.clicked.connect(lambda: pressed.append("taslak"))
        with patch.object(studio, "run") as run:
            QTest.keyClick(studio, Qt.Key.Key_F5)
        self.assertEqual((pressed, run.called), (["taslak"], False))


if __name__ == "__main__":
    unittest.main()
