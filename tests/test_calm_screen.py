import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.bootstrap import prepare
prepare()

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget
from unittest.mock import Mock, patch

from app.ui.components.placement import GUARDS
from app.ui.components.player import Player
from app.ui.components.sheet import Sheet
from app.ui.components.sound_view import RecordSheet
from app.ui.components.widgets import Menu
from app.ui.steps.step_panel import StepPanel
from app.ui.shell.studio import PAGES
from automation.capabilities import object_actions
from automation.operations import IMAGE_NAMES, object_operations, supports
from automation.errors import ComputerError, MissingTarget
from automation.hearing import RATE, read_sound, write_sound
from test_feedback import StudioCase


class Windows(QObject):
    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow() and watched.windowType() in (Qt.WindowType.Widget, Qt.WindowType.Window):
            self.seen.append(f"{type(watched).__name__} {watched.accessibleName()}")
        return False


class LooseSheetTests(StudioCase):
    def test_a_computer_without_speakers_is_told(self):
        with patch("pycaw.pycaw.AudioUtilities.GetAllSessions", side_effect=RuntimeError("Element not found")), \
                patch("app.ui.components.sound_view.Ear", side_effect=ComputerError("Windows has no accessible default render endpoint.")), \
                patch.object(self.studio, "message") as told:
            self.assertIsNone(self.studio.record_sound())
        self.assertIsInstance(told.call_args.args[0], ComputerError)

    def test_the_sound_recorder_can_be_opened_again_and_again(self):
        def show(sheet):
            sheet.show()
            QApplication.processEvents()
            sheet.close()
            return 0

        ear = SimpleNamespace(count=0, began=0, trouble=None, read=lambda *_: [], close=lambda: None)
        with patch("app.ui.components.sound_view.Ear", lambda *_: ear), patch.object(RecordSheet, "exec", show):
            for _ in range(8):
                self.assertIsNone(RecordSheet(self.studio).record())
                QTest.qWait(5)
                for _ in range(15):
                    show(Sheet(self.studio, "Pencere"))


class CalmScreenTests(StudioCase):
    def test_moving_between_tests_opens_no_stray_window(self):
        self.studio.show()
        paths = [self.studio.project.create_case(name) for name in ("Bir", "İki")]
        watch = Windows()
        QApplication.instance().installEventFilter(watch)
        self.addCleanup(QApplication.instance().removeEventFilter, watch)
        for path in (*paths, *paths):
            self.studio.open_editor(path)
            QApplication.processEvents()
        for page in PAGES:
            self.studio.go_to(page)
            QApplication.processEvents()
        self.assertEqual(watch.seen, [])


class NoProjectTests(StudioCase):
    def test_every_button_and_menu_is_safe_without_a_project(self):
        studio, troubles, pressed = self.studio, [], 0
        studio.show()
        studio.close_project()
        self.assertIsNone(studio.project)
        with patch.object(studio, "unexpected", lambda kind, value, trace: troubles.append(repr(value))), \
                patch("sys.excepthook", lambda kind, value, trace: troubles.append(repr(value))), \
                patch.object(Menu, "exec", lambda menu, *a: None), \
                patch("PySide6.QtWidgets.QDialog.exec", lambda dialog: 0), \
                patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=("", "")), \
                patch("PySide6.QtWidgets.QFileDialog.getSaveFileName", return_value=("", "")), \
                patch("PySide6.QtWidgets.QFileDialog.getExistingDirectory", return_value=""), \
                patch.object(studio.inspector, "launch", create=True), \
                patch("PySide6.QtGui.QDesktopServices.openUrl"):
            for page in PAGES:
                studio.go_to(page)
                QApplication.processEvents()
                for control in studio.pages.currentWidget().findChildren(QAbstractButton):
                    if control.isVisible() and control.isEnabled():
                        pressed += 1
                        control.click()
                        QApplication.processEvents()
                        if studio.pages.currentIndex() != PAGES.index(page):
                            studio.go_to(page)
            studio.test_list.menu(QPoint(5, 500))
            studio.test_list.plan_menu(QPoint(5, 500))
            studio.test_list.open_add()
        self.assertEqual(troubles, [])
        self.assertGreater(pressed, 5)


class PopupTests(StudioCase):
    def test_an_open_menu_closes_when_another_program_comes_forward(self):
        front = [True]
        with patch("app.ui.components.placement.in_front", lambda: front[0]):
            menu = Menu(parent=self.studio)
            menu.addAction("Bir")
            menu.popup(self.studio.mapToGlobal(QPoint(50, 50)))
            GUARDS[0].look()
            self.assertTrue(menu.isVisible())
            front[0] = False
            GUARDS[0].look()
            self.assertFalse(menu.isVisible())

    def test_a_plan_removed_while_its_menu_is_open_is_harmless(self):
        self.studio.test_list.on_plan("silinmis", lambda *_: self.fail("çalıştı"))

    def test_a_window_that_went_away_is_told_not_thrown(self):
        def gone():
            raise MissingTarget("Window 'Not': found 0 matches.")
        with patch.object(self.studio, "message") as told:
            self.assertIsNone(self.studio.call(gone))
        self.assertIsInstance(told.call_args.args[0], MissingTarget)


class StartTests(StudioCase):
    def start(self, chosen="last"):
        studio = self.studio
        studio.close_project()
        studio.settings.setValue("start_with", chosen)
        studio.open_last()
        return studio.project and studio.project.root

    def test_the_last_project_opens_unless_the_settings_say_otherwise(self):
        with patch("app.ui.shell.studio.Claim.take", return_value=5):
            self.assertIsNone(self.start())
        self.assertEqual(self.start(), self.project.root)
        self.assertIsNone(self.start("none"))

    def test_a_deleted_project_leaves_the_first_page(self):
        self.studio.settings.setValue("recent", [str(Path(self.config.name) / "yok")])
        self.assertIsNone(self.start())


class ImageActionTests(StudioCase):
    def test_only_actions_that_work_on_images_are_offered(self):
        uses, checks, others = object_operations("vision", {"name": "Sepet"})
        self.assertEqual({item.name for item in (*uses, *checks, *others)}, IMAGE_NAMES)
        self.assertTrue(all(supports(item, object_actions("vision", {})) for item in (*uses, *checks)))
        panel = StepPanel(self.project, None)
        panel.choice = Mock(engine="vision", entry={"name": "Sepet"}, url="")
        frequent, rest = panel.available()
        self.assertEqual({item.name for item in (*frequent, *rest)}, IMAGE_NAMES)


class VolumeTests(unittest.TestCase):
    def test_lowering_the_volume_changes_only_what_is_heard(self):
        samples = np.full(RATE, .5, np.float32)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ses.wav"
            write_sound(path, samples, False, .25, RATE // 2)
            heard = read_sound(path)
        self.assertEqual(len(heard), RATE // 2)
        self.assertAlmostEqual(float(heard.max()), .125, places=3)
        self.assertEqual(float(samples.max()), .5)

    def test_the_sound_goes_on_from_the_same_place(self):
        with patch("winsound.PlaySound") as played:
            player = Player()
            player.play(np.zeros(RATE * 5, np.float32), start=2)
            player.tune(.3)
            self.assertAlmostEqual(player.place(), 2, delta=.5)
            self.assertEqual((player.level, played.call_count), (.3, 3))
            player.stop()
            player.tune(.6)
            self.assertIsNone(player.place())


if __name__ == "__main__":
    unittest.main()
