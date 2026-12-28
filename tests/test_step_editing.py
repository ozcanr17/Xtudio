import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, QTimer, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.projects.draft import Draft
from automation.steps import spare_waits
from app.projects.project import Project, new_step, read_json
from app.ui.components.path_field import into_project, suggestions
from app.ui.steps.step_view import TestNames
from app.browser.web_recording import BrowserRecording


def raw(name, key, role="button", tag="button", **values):
    locator = {"kind": "testid", "value": key}
    return {"type": "pick", "token": key, "name": name, "role": role, "tag": tag, "visible": True, "enabled": True,
            "attributes": {"data-testid": key}, "page_url": "https://a.test/", "page_title": "Mağaza",
            "locators": [locator], "candidates": [{"locator": locator, "unique": True}], **values}


class DraftRecordingTests(unittest.TestCase):
    def test_recording_is_inserted_after_the_chosen_step(self):
        draft = Draft([new_step("web.navigate", params={"url": "https://a.test/"}), new_step("object.click"), new_step("object.hover")])
        kept = [step["id"] for step in draft.steps]
        self.assertEqual(draft.continuation(2)["last_url"], "https://a.test/")
        draft.begin(2)
        for count in (1, 2):
            draft.record([new_step("object.press", params={"value": "Enter"}) for _ in range(count)])
        self.assertTrue(draft.finish(None, 0))
        self.assertEqual([step["action"] for step in draft.steps],
                         ["web.navigate", "object.click", "object.press", "object.press", "object.hover"])
        self.assertEqual([draft.steps[index]["id"] for index in (0, 1, 4)], kept)
        draft.undo()
        self.assertEqual([step["id"] for step in draft.steps], kept)
        draft.begin(1)
        self.assertFalse(draft.finish(None, 0))
        self.assertEqual(len(draft.steps), 3)

    def test_only_waits_no_step_can_replace_are_recorded(self):
        recording = BrowserRecording("chrome", "https://a.test/", 1000)
        recording.events = [{**raw("Ara", "ara"), "type": "click", "time": 1010, "index": 0},
                            {**raw("Sepet", "sepet"), "type": "click", "time": 3010, "index": 0},
                            {"type": "tab", "index": 1, "url": "https://a.test/acilan", "time": 3900},
                            {**raw("Geri", "geri"), "type": "click", "time": 6000, "index": 0},
                            {"type": "navigation", "index": 0, "url": "https://b.test/", "time": 18300}]
        steps = recording.steps()
        self.assertEqual([step["action"] for step in steps], ["web.open", "web.navigate", "object.click", "object.click", "web.recorded_page", "web.recorded_page",
                                                              "object.click", "runtime.wait", "web.recorded_page"])
        self.assertEqual((steps[4]["params"].get("follow"), steps[7]["params"], steps[8]["params"].get("follow")), (True, {"seconds": 12.5}, None))


    def test_a_recorded_page_keeps_its_name_in_a_test(self):
        with tempfile.TemporaryDirectory() as folder:
            names = TestNames(Project.create(Path(folder) / "p", "p"))
        page = {**new_step("web.recorded_page", target={}, params={"url": "https://a.test/ara?q=x"}), "page_title": "Arama - A"}
        self.assertEqual(names.object(page), "Arama - A")
        self.assertEqual(names.object(new_step("object.click", target={"engine": "web", "locator": {"kind": "css", "value": "a"}})), "Adsız nesne")

    def test_old_recorded_waits_can_be_found(self):
        gap = {**new_step("runtime.wait", params={"seconds": 1, "until_next": True}), "measured": .8}
        click, own = new_step("object.click", {"engine": "web", "locator": {}}), new_step("runtime.wait", params={"seconds": 1, "until_next": True})
        self.assertEqual(spare_waits([click, gap, click, own, click, gap, new_step("web.close")]), [1])


class PathTests(unittest.TestCase):
    def test_paths_complete_and_outside_files_are_copied(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(Path(folder) / "proje", "Yol")
            outside = Path(folder) / "liste.txt"
            outside.write_text("bir", encoding="utf-8")
            self.assertIn("images/", suggestions("ima", project.root))
            self.assertEqual(suggestions(f"{Path(folder).as_posix()}/li"), [outside.as_posix()])
            self.assertEqual(suggestions("yok/bir", project.root), [])
            self.assertEqual(suggestions(outside.as_posix(), project.root), [])
            first, copied = into_project(project, outside, "resources/documents")
            self.assertEqual((first, copied), ("resources/documents/liste.txt", True))
            self.assertEqual(into_project(project, outside, "resources/documents")[0], "resources/documents/liste_2.txt")
            self.assertEqual(into_project(project, project.path(first), "images"), (first, False))
            self.assertEqual(outside.read_text(encoding="utf-8"), "bir")


class StepEditingTests(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.config = tempfile.TemporaryDirectory()
        self.addCleanup(self.config.cleanup)
        self.app.setOrganizationName("Xtudio Tests")
        self.app.setApplicationName("Editing " + Path(self.config.name).name)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, self.config.name)
        self.project = Project.create(Path(self.config.name) / "proje", "Mağaza")
        stored = self.project.capture_object("web", "ara", {"kind": "testid", "value": "ara"}, {"name": "Ara", "role": "button", "tag": "button"})
        self.button = read_json(self.project.path(stored))["id"]
        self.relative = self.project.create_case("Arama")
        self.project.save(self.relative, {**read_json(self.project.path(self.relative)), "steps": [
            new_step("object.click", self.button), new_step("runtime.wait", params={"seconds": 1})]})
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.resize(1280, 720)
        self.studio.show()
        self.studio.open_project(self.project.root)
        self.editor = self.studio.open_editor(self.relative)
        self.steps, self.panel = self.editor.steps, self.editor.panel
        self.page, self.inspector = self.studio.recording_page, self.studio.inspector

    def pick(self, control, entry):
        inspector = self.inspector
        inspector.engine_choice.setCurrentIndex(1)
        inspector.connected, inspector.pending = True, False
        with patch.object(inspector, "write_request"):
            control.click()
            if inspector.pending_command == "web_open":
                inspector.received("web_open", {"url": "https://a.test/", "guest": False})
                inspector.pending = False
                QTest.qWait(20)
            self.assertEqual(inspector.pending_command, "mode")
            inspector.received("mode", {"mode": "pick", "url": "https://a.test/"})
            self.assertEqual(control.text(), "Bırak")
            inspector.timer.stop()
            inspector.received("poll", [entry])
        self.assertEqual(control.text(), "Tıklayarak")
        for form in (self.panel, self.page.editor):
            self.assertTrue(form.save(), form.error.text())

    def test_an_empty_field_is_told_only_after_it_was_touched_or_saved(self):
        self.steps.add_step()
        self.panel.choose("pdfte_yazi_var_mi")
        first, second = [editor for editor in self.panel.form.fields.values() if editor.field.required][:2]
        self.assertEqual((first.error.isHidden(), second.error.isHidden(), self.panel.error.text()), (True, True, ""))
        QTest.keyClicks(second.editor, "a")
        second.editor.selectAll()
        QTest.keyClick(second.editor, Qt.Key.Key_Delete)
        self.assertEqual((first.error.isHidden(), second.error.isHidden()), (True, False))
        self.assertFalse(self.panel.save())
        self.assertFalse(first.error.isHidden())
        QTest.keyClicks(second.editor, "a")
        self.assertEqual((first.error.isHidden(), second.error.isHidden(), self.panel.dirty), (False, True, True))

    def test_a_page_change_step_is_found_added_and_checks_the_address(self):
        self.steps.add_step()
        for words in ("geçiş", "web adresi", "doğru sayfa", "yüklenme"):
            self.panel.picker.finder.setText(words)
            self.assertIn("sayfanin_acilmasini_bekle", [row.key for row in self.panel.picker.entries()], words)
        self.panel.choose("sayfanin_acilmasini_bekle")
        self.panel.form.fields["adres"].set("https://a.test/sepet")
        self.assertTrue(self.panel.save(), self.panel.error.text())
        row = next(index for index, step in enumerate(self.steps.steps) if step["action"] == "web.recorded_page")
        step = self.steps.steps[row]
        self.assertEqual((step["action"], step["params"]), ("web.recorded_page", {"url": "https://a.test/sepet", "follow": True, "must_open": True}))
        self.assertEqual([self.steps.grid.item(row, column).text() for column in (1, 3)], ["Sayfa geçişi", "Bu sayfa açılmalı"])

    def test_objects_are_collected_until_the_user_stops(self):
        inspector, sent = self.inspector, []
        inspector.engine_choice.setCurrentIndex(1)
        inspector.connected, inspector.pending = True, False
        self.studio.show_inspector()
        inspector.update_buttons()
        with patch.object(inspector, "write_request", lambda command, payload=None: sent.append((command, payload))):
            inspector.collect_btn.click()
            self.assertEqual(sent[-1][1]["mode"], "collect")
            inspector.received("mode", {"mode": "collect", "url": "https://a.test/"})
            inspector.timer.stop()
            self.assertEqual(self.studio.footer.next_btn.text(), "Seçimi bitir")
            for events in ([raw("Ara", "ara")], [raw("Sepet", "sepet"), raw("Ara", "ara")]):
                inspector.pending, inspector.pending_command = True, "poll"
                inspector.received("poll", events)
                self.assertEqual(inspector.mode, "collect")
            self.assertEqual((len(inspector.collected), inspector.entry()["name"]), (2, "Ara"))
            self.assertIn("(2)", inspector.collect_btn.text())
            inspector.pending, inspector.pending_command = True, "poll"
            inspector.received("poll", [{"type": "collect_end"}])
            self.assertEqual(sent[-1][1]["mode"], "")
            inspector.received("mode", {"mode": "", "url": "", "events": [raw("Son", "son")]})
        self.assertEqual((inspector.mode, len(inspector.collected)), ("", 3))
        self.assertIn("3 nesne eklendi", inspector.status.text())
        self.assertNotIn("(", inspector.collect_btn.text())

    def test_steps_move_between_a_test_and_the_draft(self):
        self.steps.grid.select_rows(0, 1)
        self.steps.grid.setFocus()
        QTest.keyClick(self.steps.grid, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.studio.pages.setCurrentWidget(self.page)
        self.page.paste()
        self.assertEqual([step["action"] for step in self.page.steps], ["object.click", "runtime.wait"])
        self.assertEqual(self.page.steps[0]["target"]["locator"], {"kind": "testid", "value": "ara"})
        self.assertEqual(self.page.grid.item(0, 2).text(), "Ara")
        self.page.grid.selectRow(0)
        self.page.add_wait()
        self.assertEqual([step["action"] for step in self.page.steps], ["object.click", "runtime.wait", "runtime.wait"])
        self.assertTrue(self.page.steps[1]["params"]["until_next"])
        self.page.grid.select_rows(0, 1)
        self.page.copy()
        self.steps.grid.selectRow(0)
        self.steps.paste()
        self.assertEqual([step["action"] for step in self.steps.steps], ["object.click", "object.click", "runtime.wait", "runtime.wait"])
        self.assertEqual(self.steps.selected(), [1, 2])
        self.assertEqual(len({step["id"] for step in (*self.steps.steps, *self.page.steps)}), 7)
        self.steps.cut()
        self.assertEqual(len(self.steps.steps), 2)
        self.steps.paste()
        self.assertEqual(len(self.steps.steps), 4)
        self.steps.undo()
        self.assertEqual(len(self.steps.steps), 2)
        self.steps.grid.selectRow(0)
        self.steps.copy()
        self.steps.paste()
        self.assertEqual(self.steps.steps[1]["target"], self.button)
        self.page.grid.select_rows(1, 2)
        self.page.delete()
        self.assertEqual(len(self.page.steps), 1)
        QApplication.clipboard().setText("düz metin")
        self.page.paste()
        self.assertEqual(len(self.page.steps), 1)

    def test_clicking_on_the_page_writes_steps(self):
        self.steps.grid.selectRow(0)
        self.steps.add_step()
        self.assertEqual((self.steps.steps[1]["action"], self.panel.operation, self.panel.choice.key), ("", None, ""))
        self.pick(self.panel.pick_btn, raw("Sepete ekle", "sepet"))
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        step = self.steps.steps[1]
        self.assertEqual(step["action"], "object.click", self.panel.error.text())
        self.assertEqual(self.project.lookup("objects", step["target"])[1]["locator"], {"kind": "testid", "value": "sepet"})
        self.assertEqual(self.panel.title.text(), "2. adım")
        self.pick(self.panel.pick_btn, raw("Arama alanı", "kutu", "textbox", "input"))
        self.assertEqual(len(self.steps.steps), 3)
        changed = self.steps.steps[1]
        self.assertEqual((changed["id"], self.project.lookup("objects", changed["target"])[1]["locator"]["value"]), (step["id"], "kutu"))
        self.steps.add_step()
        self.pick(self.panel.pick_btn, raw("Parola", "parola", "textbox", "input", sensitive=True))
        self.assertEqual(self.steps.steps[2]["params"]["value"], "${env:RPA_TEST_PASSWORD}")
        self.studio.pages.setCurrentWidget(self.page)
        self.page.add_step()
        self.pick(self.page.editor.pick_btn, raw("Ara", "bul"))
        self.assertEqual(self.page.steps[-1]["target"]["locator"]["value"], "bul")
        self.assertEqual(self.page.steps[-1]["object_name"], "Ara")

    def test_color_is_taken_from_the_screen_and_images_are_shown(self):
        from app.ui.components.color_picker import ColorOverlay
        from app.ui.steps.step_table import CELL, Cell
        image = QImage(80, 40, QImage.Format.Format_RGB32)
        image.fill(QColor("#2F6FD1"))
        image.save(str(self.project.path("images/ara.png")))
        self.steps.grid.selectRow(0)
        self.panel.choose("rengi_kontrol_et")
        form = self.panel.form.fields
        with patch("app.ui.steps.operation_form.pick_screen_color", return_value="#2F6FD1"):
            form["beklenen"].drop_btn.click()
        self.assertTrue(self.panel.save())
        step = self.steps.steps[0]
        self.assertEqual((step["params"]["expected"], step["params"]["minimum"]), ("#2F6FD1", 90))
        cell = Cell(*self.steps.grid.item(0, 3).data(CELL))
        self.assertEqual((cell.swatch, cell.text), ("#2F6FD1", "Yazı, en az %90"))
        self.panel.choose("gorseli_karsilastir")
        self.panel.form.fields["referans"].use_file(str(self.project.path("images/ara.png")))
        self.assertTrue(self.panel.save())
        cell = Cell(*self.steps.grid.item(0, 3).data(CELL))
        self.assertEqual((Path(cell.picture).name, cell.text), ("ara.png", "ara.png, en az %95"))
        shown = []

        def close():
            shown.append(QApplication.activeModalWidget().windowTitle())
            QApplication.activeModalWidget().accept()

        grid = self.steps.grid
        area = grid.visualRect(grid.model().index(0, 3))
        place = next(point for left in range(0, area.width(), 4) if grid.picture_at(point := area.topLeft() + QPoint(left, area.height() // 2)))
        QTimer.singleShot(0, close)
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=place)
        self.assertEqual(shown, ["Görsel önizleme"])
        overlay = ColorOverlay(max(QApplication.screens(), key=lambda screen: screen.geometry().x()))
        overlay.image.setPixelColor(overlay.pixel(QPoint(10, 10)), QColor("#AA2255"))
        chosen = []
        overlay.picked.connect(chosen.append)
        QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
        QTest.keyClick(overlay, Qt.Key.Key_Escape)
        self.assertEqual(chosen, ["#AA2255", None])
        overlay.close()

    def test_capture_keeps_the_selection_and_moves_the_click_point(self):
        from app.ui.components.screen_overlay import AreaOverlay
        screen = max(QApplication.screens(), key=lambda item: item.geometry().x())
        overlay, chosen = AreaOverlay(screen, "Çerçevele", True), []
        overlay.picked.connect(chosen.append)

        def drag(first, last):
            QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=first)
            QApplication.sendEvent(overlay, QMouseEvent(QEvent.Type.MouseMove, QPointF(last), QPointF(overlay.mapToGlobal(last)),
                                                        Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
            QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=last)

        QTest.keyClick(overlay, Qt.Key.Key_Return)
        drag(QPoint(40, 50), QPoint(100, 90))
        first = overlay.chosen
        drag(QPoint(60, 60), QPoint(90, 85))
        self.assertEqual(overlay.chosen, first)
        drag(QPoint(200, 200), QPoint(260, 240))
        self.assertEqual(overlay.chosen.topLeft(), QPoint(200, 200))
        center = overlay.aim
        QTest.mouseClick(overlay, Qt.MouseButton.RightButton, pos=center + QPoint(12, -6))
        self.assertEqual(chosen, [])
        QTest.keyClick(overlay, Qt.Key.Key_Return)
        QTest.keyClick(overlay, Qt.Key.Key_Escape)
        overlay.close()
        ratio = overlay.ratio()
        self.assertEqual(chosen[1], None)
        self.assertAlmostEqual(chosen[0][2][0], 12 * ratio, delta=2)
        self.assertAlmostEqual(chosen[0][2][1], -6 * ratio, delta=2)

    def test_a_name_is_given_while_the_image_is_taken(self):
        from app.ui.components.screen_overlay import AreaOverlay
        screen = max(QApplication.screens(), key=lambda item: item.geometry().x())

        def taken(area, *keys):
            overlay, chosen = AreaOverlay(screen, "Çerçevele", True, name="image_1"), []
            self.addCleanup(overlay.close)
            overlay.picked.connect(chosen.append)
            overlay.show()
            first, last = area
            QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=first)
            QApplication.sendEvent(overlay, QMouseEvent(QEvent.Type.MouseMove, QPointF(last), QPointF(overlay.mapToGlobal(last)), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
            QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=last)
            bar = overlay.naming
            self.assertTrue(bar.isVisible())
            self.assertTrue(overlay.rect().contains(bar.geometry()), bar.geometry())
            for key in keys:
                QTest.keyClicks(bar.field if bar.field.isModified() else overlay, key) if isinstance(key, str) else QTest.keyClick(bar.field if bar.field.isModified() else overlay, key)
            overlay.close()
            return chosen[0] and chosen[0][3]

        room = screen.geometry().size()
        middle, corner = (QPoint(200, 200), QPoint(300, 260)), (QPoint(room.width() - 60, room.height() - 60), QPoint(room.width() - 4, room.height() - 4))
        self.assertEqual(taken(middle, Qt.Key.Key_Space), "image_1")
        self.assertEqual(taken(corner, Qt.Key.Key_Return), "image_1")
        self.assertEqual(taken(middle, "S", "epet simgesi", Qt.Key.Key_Return), "Sepet simgesi")
        self.assertIsNone(taken((QPoint(0, 0), QPoint(room.width() - 1, room.height() - 1)), "S", Qt.Key.Key_Escape))

    def test_image_is_taken_from_screen_or_file_while_adding_a_step(self):
        from app.ui.components.screen_overlay import AreaOverlay
        screen = max(QApplication.screens(), key=lambda item: item.geometry().x())
        overlay, chosen = AreaOverlay(screen, "Çerçevele"), []
        overlay.picked.connect(chosen.append)
        QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(40, 50))
        QApplication.sendEvent(overlay, QMouseEvent(QEvent.Type.MouseMove, QPointF(100, 90), QPointF(overlay.mapToGlobal(QPoint(100, 90))),
                                                    Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(100, 90))
        self.assertEqual(chosen, [])
        for spot in (QPoint(60, 70), QPoint(10, 10)):
            QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=spot)
        QTest.keyClick(overlay, Qt.Key.Key_Space)
        overlay.close()
        self.assertEqual(len(chosen), 1)
        (x, y, width, height), picture, _ = chosen[0]
        self.assertEqual((x - screen.geometry().x(), y - screen.geometry().y()), (40, 50))
        self.assertEqual((picture.width(), picture.height()), (width, height))
        self.studio.pages.setCurrentWidget(self.page)
        self.page.add_step()
        adder = self.page.editor
        self.assertIsNone(adder.operation)
        with patch("app.ui.pages.captures.choose_pattern", return_value=(*chosen[0][:2], (12, -4), "Simge")):
            adder.capture_btn.click()
        self.assertEqual((adder.choice.engine, adder.picture.isHidden()), ("vision", False))
        path = self.project.path("images/disaridan.png")
        picture.save(str(path))
        with patch("app.ui.pages.captures.QFileDialog.getOpenFileName", return_value=(str(path), "")):
            adder.file_btn.click()
        self.assertIn("disaridan", adder.choice.target)
        self.assertEqual(self.page.steps[-1]["action"], "")
        self.assertTrue(adder.save())
        step = self.page.steps[-1]
        self.assertEqual((step["action"], step["target"], step["params"]["similarity"]), ("object.click", adder.choice.target, 95))
        self.assertTrue(self.page.grid.item(0, 3).text().endswith("en az %95"))
        self.assertEqual([item.get("offset") for _, item in self.project.catalog("images") if item.get("offset")], [[12, -4]])
        adder.choose("gorseli_kontrol_et")
        self.assertTrue(adder.save())
        self.assertEqual(self.page.steps[-1]["action"], "assert.visible")
        self.page.add_step()
        self.assertEqual((adder.operation, adder.choice.key, adder.picture.isHidden()), (None, "", True))


if __name__ == "__main__":
    unittest.main()
