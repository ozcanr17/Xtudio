import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare

prepare()

from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from app.projects import schedules
from app.projects.project import Project, new_step
from app.ui.components.widgets import Menu
from app.ui.steps.result_sheet import ResultSheet
from app.ui.steps.step_list import SHOT
from automation.messages import describe, explain

MISSING = "MissingTarget: Missing web target: {'kind': 'css', 'value': '#yok'}"


def click(grid, point):
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        QApplication.sendEvent(grid.viewport(), QMouseEvent(kind, QPointF(point), QPointF(grid.viewport().mapToGlobal(point)),
                                                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))


class StudioCase(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.config = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.config.cleanup)
        vault = patch.dict(os.environ, {"RPA_STUDIO_PASSWORDS": self.config.name})
        vault.start()
        self.addCleanup(vault.stop)
        self.app.setOrganizationName("Xtudio Tests")
        self.app.setApplicationName("Tests " + Path(self.config.name).name)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, self.config.name)
        self.project = Project.create(Path(self.config.name) / "proje", "Deneme")
        self.case = self.project.create_case("Arama")
        self.project.save(self.case, {**json.loads(self.project.path(self.case).read_text(encoding="utf-8")),
                                      "steps": [new_step("runtime.log", params={"message": "a"}), new_step("runtime.log", params={"message": "b"})]})
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        for module in ("studio", "scheduler"):
            logs = patch(f"app.ui.shell.{module}.work_folder", return_value=Path(self.config.name))
            logs.start()
            self.addCleanup(logs.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.resize(1440, 900)
        self.studio.show()
        self.studio.open_project(self.project.root)

    def picture(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        image = QPixmap(320, 200)
        image.fill(QColor("#4477AA"))
        image.save(str(path))
        return path

    def sheets(self, act):
        shown = []
        with patch.object(ResultSheet, "exec", lambda sheet: shown.append(sheet)):
            act()
        return shown

    def badge(self, grid, row, column):
        area = grid.visualRect(grid.model().index(row, column))
        return QPoint(area.left() + 24, area.center().y())


class FeedbackTests(StudioCase):
    def test_saving_always_answers(self):
        caption, footer = self.studio.caption, self.studio.footer
        self.assertEqual((caption.project.text(), caption.project.icon().isNull(), caption.saved.text()), ("Deneme", True, ""))
        editor = self.studio.open_editor(self.case)
        for _ in range(2):
            footer.message("x")
            caption.saved.clear()
            self.assertTrue(self.studio.save_current())
            self.assertEqual((footer.note.full, footer.level, caption.saved.text()), ("Kaydedildi: Arama", "success", "✓ Kaydedildi"))
        self.studio.settings.setValue("autosave", False)
        editor.edit()
        self.assertEqual((caption.saved.text(), caption.saved_timer.isActive()), ("Kaydedilmedi", False))
        with patch.object(editor, "save", side_effect=OSError("dolu")), patch.object(self.studio, "message"):
            self.assertFalse(self.studio.save_current())
        self.assertEqual(caption.saved.text(), "Kaydedilemedi")
        self.studio.save_everything()
        self.assertEqual((footer.note.full, caption.saved.text()), ("Kaydedildi: Deneme", "✓ Kaydedildi"))
        self.studio.go_to("recording")
        self.studio.save_current()
        self.assertEqual(footer.note.full, "Kaydedildi: Kayıt taslağı")

    def test_scheduled_area_keeps_room_and_the_chosen_height(self):
        listed = self.studio.test_list
        schedules.save(self.project, [{**schedules.fresh(self.case, "Gece"), "id": "a"}])
        self.studio.refresh_project()
        QTest.qWait(50)
        row = listed.plans.visualItemRect(listed.plans.items()[0])
        self.assertGreater(listed.plans.viewport().height(), 2 * row.height())
        total = sum(listed.split.sizes())
        listed.split.setSizes([total - 300, 300])
        listed.plans_resized()
        self.studio.resize(1300, 860)
        QTest.qWait(50)
        self.assertEqual((listed.split.sizes()[1], self.studio.settings.value("plans_height", type=int)), (300, 300))

    def test_no_widget_hides_the_window_function(self):
        for widget in self.studio.findChildren(QWidget):
            self.assertIs(widget.window(), widget.window())
            if widget.window() is not self.studio:
                self.assertTrue(widget.window().isWindow())
        self.assertIs(self.studio.inspector.window(), self.studio)

    def test_result_badge_opens_the_story_of_the_step(self):
        editor = self.studio.open_editor(self.case)
        steps = editor.steps
        self.picture(self.project.path("screenshots/x/1_1.png"))
        steps.results = {steps.steps[0]["id"]: {"id": steps.steps[0]["id"], "status": "ERROR", "message": MISSING, "duration": 1.24,
                                                "screenshot": "screenshots/x/1_1.png"},
                         steps.steps[1]["id"]: {"id": steps.steps[1]["id"], "status": "PASS", "duration": .1}}
        steps.refresh(0)
        self.app.processEvents()
        self.assertFalse(steps.grid.isColumnHidden(SHOT))
        sheet, = self.sheets(lambda: click(steps.grid, self.badge(steps.grid, 0, 4)))
        self.assertIn("1. adım", sheet.windowTitle())
        for text in ("Nesne sayfada bulunamadı", "Tıklayarak seç", "1,2 sn", "Missing web target"):
            self.assertIn(text, sheet.summary)
        self.assertTrue(sheet.preview.path and sheet.detail.isHidden())
        copy = next(control for control in sheet.findChildren(QPushButton) if control.text() == "Kopyala")
        with patch.object(QGuiApplication.clipboard(), "setText") as text:
            copy.click()
        text.assert_called_once_with(sheet.summary)
        sheet, = self.sheets(lambda: click(steps.grid, self.badge(steps.grid, 1, 4)))
        self.assertIn("beklendiği gibi", sheet.summary)

    def test_draft_shots_are_shown_and_forgotten(self):
        page = self.studio.recording_page
        page.insert_steps([new_step("web.navigate", params={"url": "https://a.test/"})], 0)
        sent = []
        self.studio.inspector.send = lambda command, payload=None: sent.append((command, payload))
        page.play()
        page.received("replay_begin")
        payload = dict(sent)["replay_step"]
        self.assertEqual(payload["shots"], "failure")
        shot = self.picture(Path(payload["shot"]))
        page.error(MISSING)
        self.assertFalse(page.grid.isColumnHidden(SHOT))
        self.assertEqual(page.shot(page.steps[0]), str(shot))
        sheet, = self.sheets(lambda: page.show_step_result(0))
        self.assertEqual(sheet.preview.path, str(shot))
        for forget in (page.play, page.clear):
            self.picture(shot)
            forget()
            self.assertFalse(shot.exists())
            page.stop()

    def test_errors_can_be_copied(self):
        footer = self.studio.footer
        try:
            raise TypeError("'Combo' object is not callable")
        except TypeError as error:
            self.studio.unexpected(TypeError, error, error.__traceback__)
        self.assertNotIn("TypeError", footer.note.full)
        with patch("app.ui.shell.footer.notify") as shown:
            footer.follow(footer.shown)
        self.assertIn("'Combo' object is not callable", shown.call_args.kwargs["detail"])
        labels = []
        with patch.object(Menu, "exec", lambda menu, *_: labels.extend(action.text() for action in menu.actions())):
            footer.open_past()
            footer.note_menu(QPoint(2, 2))
        self.assertTrue({"Hepsini kopyala", "Kopyala"} <= set(labels))
        self.assertIn("'Combo'", footer.everything())
        self.assertEqual(len(list(Path(self.config.name).glob("hata-raporu *.txt"))), 1)

    def test_the_same_error_leaves_one_report(self):
        for _ in range(3):
            try:
                raise ValueError("parola: cokgizli99")
            except ValueError as error:
                self.studio.unexpected(ValueError, error, error.__traceback__)
        reports = list(Path(self.config.name).glob("hata-raporu *.txt"))
        self.assertEqual(len(reports), 1)
        text = reports[0].read_text(encoding="utf-8")
        self.assertIn("Xtudio", text)
        self.assertIn("ValueError", text)
        self.assertNotIn("cokgizli99", text)
        self.assertIn(reports[0].name, self.studio.footer.everything())

    def test_recording_reopens_a_closed_browser_by_itself(self):
        inspector, sent = self.studio.inspector, []
        inspector.send = lambda command, payload=None: sent.append((command, payload))
        inspector.connected = True
        inspector.url.setText("https://a.test/")
        inspector.request_capture("record")
        self.assertEqual(sent[-1][1]["mode"], "record")
        inspector.received("mode", {"mode": "", "url": "", "closed": True, "events": []})
        self.assertEqual((sent[-1][0], inspector.capture_after_open), ("web_open", "record"))
        inspector.received("web_open", "https://a.test/")
        self.assertEqual((sent[-1][0], sent[-1][1]["mode"]), ("mode", "record"))


class MessageTests(unittest.TestCase):
    def test_cause_comes_first_and_the_code_stays_in_the_detail(self):
        story = describe(MISSING)
        self.assertEqual(story.cause, "Nesne sayfada bulunamadı.")
        self.assertGreaterEqual(len(story.advice), 3)
        self.assertEqual(story.detail, MISSING)
        self.assertNotIn("object is not", explain("TypeError: 'x' object is not callable"))
        self.assertEqual(describe("Dosya yok").detail, "")

    def test_our_own_faults_are_named_as_ours_and_never_shown_raw(self):
        for work in (lambda: None.fields, lambda: {}["yok"], lambda: [][3], lambda: len(5), lambda: 1 / 0):
            with self.assertRaises(Exception) as caught:
                work()
            self.assertIn("Xtudio'dan kaynaklanan bir hata", explain(caught.exception))
        self.assertEqual(explain(ValueError("Dosya adı boş olamaz.")), "Dosya adı boş olamaz.")


if __name__ == "__main__":
    unittest.main()
