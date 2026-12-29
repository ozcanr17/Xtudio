import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QApplication

from app.browser.browser_targets import browsers
from app.projects.project import Project, new_step, read_json
from app.ui.steps.operation_picker import CAPTION, ROLE
from app.ui.components.widgets import Menu
from app.ui.steps.step_table import CELL, Cell

SHOP = ROOT / "examples/demo_web_app/shop.html"


def saved(project, key, role, tag, name):
    relative = project.capture_object("web", key, {"kind": "testid", "value": key}, {"name": name, "role": role, "tag": tag})
    return read_json(project.path(relative))["id"]


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class TestPageTests(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.config = tempfile.TemporaryDirectory()
        self.addCleanup(self.config.cleanup)
        self.app.setOrganizationName("Xtudio Tests")
        self.app.setApplicationName("Tests " + Path(self.config.name).name)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, self.config.name)
        self.project = Project.create(Path(self.config.name) / "proje", "Mağaza")
        self.search = saved(self.project, "search", "searchbox", "input", "Arama alanı")
        self.button = saved(self.project, "search-button", "button", "button", "Ara")
        self.relative = self.project.create_case("Ürün arama")
        self.write([new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": SHOP.as_uri()}),
                    new_step("object.write", self.search, {"value": "kupa"}),
                    {**new_step("assert.value", self.search, {"expected": "kupa"}), "timeout": 1},
                    new_step("object.click", self.button)])
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.resize(1440, 900)
        self.studio.show()
        self.studio.open_project(self.project.root)
        self.editor = self.studio.open_editor(self.relative)
        self.steps, self.panel = self.editor.steps, self.editor.panel

    def write(self, steps):
        self.project.save(self.relative, {**read_json(self.project.path(self.relative)), "steps": steps})

    def choose(self, name):
        picker = self.panel.picker
        if picker.isHidden():
            QTest.mouseClick(self.panel.current_btn, Qt.MouseButton.LeftButton)
        QTest.keyClicks(picker.finder, self.panel.operations[name].label)
        QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=picker.list.visualItemRect(picker.item(name)).center())

    def opened(self, show):
        shown = []
        with patch.object(Menu, "exec", lambda menu, *_: shown.extend(action.text() for action in menu.actions())):
            show()
        return shown

    def test_step_menus_open_in_tests_and_in_the_draft(self):
        self.steps.grid.selectRow(1)
        draft = self.studio.recording_page
        draft.add_step()
        for page, steps in (("tests", self.steps), ("recording", draft)):
            self.studio.go_to(page)
            menu = self.opened(lambda: steps.grid.customContextMenuRequested.emit(QPoint(200, 20)))
            for label in ("Ekle", "Aksiyon ekle", "Kopyala", "Adımı devre dışı bırak", "Sil"):
                self.assertIn(label, menu)
            self.assertFalse({"Altına adım ekle", "Hazır işlem ekle", "Yukarı taşı", "Aşağı taşı"} & set(menu))
            self.assertIn("Aksiyon ekle", self.opened(steps.more_btn.click))
        draft.clear()

    def test_the_flow_is_built_from_the_step_menu(self):
        steps = self.steps
        steps.replace_steps([new_step("")])
        menu = lambda: self.opened(lambda: steps.step_menu(QPoint(200, 20)))

        def press(name):
            def run(shown, *_):
                next(action for action in shown.actions() if action.text() == name).trigger()
            with patch.object(Menu, "exec", run):
                steps.step_menu(QPoint(200, 20))
        shape = lambda: [(step["action"], step.get("level", 0)) for step in steps.steps]
        steps.grid.selectRow(0)
        self.assertTrue({"Bir koşula bağla (If)", "Alternatiflere bağla (Switch)"} <= set(menu()))
        self.assertNotIn("Altına durak koy", menu())
        press("Alternatiflere bağla (Switch)")
        self.assertEqual((shape(), steps.grid.currentRow()), ([("flow.first", 0), ("", 1)], 0))
        press("Alternatif ekle (Case)")
        self.assertEqual((len(steps.steps), steps.grid.currentRow()), (3, 2))
        steps.grid.selectRow(1)
        self.assertNotIn("Alternatiflere bağla (Switch)", menu())
        press("Altına alternatif ekle (Case)")
        self.assertEqual((shape(), steps.grid.currentRow()), ([("flow.first", 0), ("", 1), ("", 1), ("", 1)], 2))
        steps.replace_steps([new_step("runtime.wait", params={"seconds": 1})])
        steps.grid.selectRow(0)
        steps.add_choices()
        self.assertEqual((shape(), steps.grid.currentRow()), ([("runtime.wait", 0), ("flow.first", 0), ("", 1)], 2))

    def test_end_button_marks_the_selected_step(self):
        self.steps.grid.selectRow(1)
        QTest.mouseClick(self.steps.end_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((self.steps.grid.end, self.steps.steps[1].get("finish")), (2, True))
        QTest.mouseClick(self.steps.end_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(self.steps.grid.end, len(self.steps.steps))
        QTest.mouseClick(self.steps.pause_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((self.steps.grid.stops, self.steps.steps[2].get("breakpoint")), ({2}, True))
        QTest.mouseClick(self.steps.pause_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(self.steps.grid.stops, set())
        self.steps.grid.selectRow(len(self.steps.steps) - 1)
        self.assertFalse(self.steps.pause_btn.isEnabled() or self.steps.end_btn.isEnabled())

    def test_picker_lists_frequent_actions_and_drills_into_sections(self):
        self.steps.add_step()
        picker = self.panel.picker
        self.assertIsNone(picker.item("tikla"))
        for section, inside in (("frequent", "tikla"), ("browser", "tarayici_ac")):
            QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=picker.list.visualItemRect(picker.item(section)).center())
            self.assertIsNotNone(picker.item(inside))
            if section == "frequent":
                QTest.keyClick(picker.finder, Qt.Key.Key_Escape)
        QTest.keyClick(picker.finder, Qt.Key.Key_Escape)
        for typed, first in (("tikla", "tikla"), ("TIKLA", "tikla"), ("dropdown", "sec"), ("döngü", "tekrarla")):
            picker.finder.setText(typed)
            self.assertEqual(picker.list.item(0).data(ROLE).key, first)
        picker.finder.clear()
        QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=picker.list.visualItemRect(picker.item("browser")).center())
        self.assertIsNotNone(picker.item("tarayiciyi_kapat"))
        QTest.keyClick(picker.finder, Qt.Key.Key_Escape)
        self.assertIsNotNone(picker.item("ortak_adimlar"))
        QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=picker.list.visualItemRect(picker.item("check")).center())
        rows = [picker.list.item(place).data(ROLE) for place in range(picker.list.count())]
        self.assertEqual({row.text for row in rows if row.kind == CAPTION}, {"Sayfa", "Nesne", "Dosya ve servis", "Ekran, görsel ve ses", "Değişken ve değer"})
        QTest.keyClick(picker.finder, Qt.Key.Key_Escape)
        QTest.keyClicks(picker.finder, "bekle")
        QTest.keyClick(picker.finder, Qt.Key.Key_Return)
        self.assertEqual((self.panel.operation.name, picker.isHidden()), ("bekle", True))

    def test_object_and_operation_are_changed_in_place(self):
        panel = self.panel
        self.steps.grid.selectRow(2)
        self.assertTrue(panel.picker.isHidden() and panel.ways.isHidden() and not panel.details.isHidden())
        panel.current_btn.click()
        self.assertTrue(panel.details.isHidden() and not panel.picker.isHidden())
        QTest.keyClick(panel.picker.finder, Qt.Key.Key_Escape)
        self.assertTrue(panel.picker.isHidden() and not panel.details.isHidden())
        QTest.mouseClick(panel.current, Qt.MouseButton.LeftButton)
        self.assertFalse(panel.picker.isHidden())
        QTest.mouseClick(panel.current, Qt.MouseButton.LeftButton)
        self.assertTrue(panel.picker.isHidden())
        order = panel.body.layout()
        self.assertLess(order.indexOf(panel.object_box), next(row for row in range(order.count()) if order.itemAt(row).widget() and order.itemAt(row).widget().isAncestorOf(panel.current)))
        panel.object_btn.click()
        self.assertFalse(panel.ways.isHidden() or panel.drop_box.isHidden())
        panel.object_btn.click()
        self.assertTrue(panel.ways.isHidden())
        self.assertFalse(panel.dirty)

    def test_deleting_stands_out_and_enter_does_not_delete(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from app.ui.components.sheet import ask
        seen = []

        def look():
            sheet = QApplication.activeModalWidget()
            controls = {control.text(): control for control in sheet.findChildren(QPushButton) if control.text()}
            seen.extend((controls["Sil"].property("remove"), controls["Vazgeç"].property("primary"), controls["Vazgeç"].isDefault()))
            QTest.keyClick(sheet, Qt.Key.Key_Return)

        QTimer.singleShot(200, look)
        self.assertFalse(ask(self.studio, "Sil", "Silinsin mi?", "Sil", "Vazgeç", danger=True))
        self.assertEqual(seen, [True, None, True])

    def test_run_tells_when_another_run_holds_the_desktop(self):
        from automation.runner import DesktopLease
        lease = DesktopLease(lambda event: None)
        lease.acquire()
        self.addCleanup(lease.close)
        with patch.dict("os.environ", {"RPA_STUDIO_TEST_HEADLESS": "0"}):
            self.studio.run()
            self.wait_for(lambda: self.editor.outcome is not None)
        self.assertEqual(self.editor.outcome["status"], "ERROR")
        self.assertIn("başka bir test çalışıyor", self.studio.footer.note.full)

    def test_failure_notice_returns_to_the_failed_step(self):
        self.write([new_step("web.open", params={"browser": "chrome"}), new_step("runtime.log", params={"message": "a"}),
                    new_step("assert.equal", params={"expected": "1", "actual": "2"})])
        self.studio.close_project()
        self.studio.open_project(self.project.root)
        self.editor = self.studio.open_editor(self.relative)
        self.studio.run()
        self.wait_for(lambda: self.editor.outcome is not None)
        strip = self.editor.steps.strip
        self.assertEqual((self.editor.steps.grid.rows(), strip.isVisible(), strip.problem.row), ([2], True, 2))
        self.assertEqual(([item for item in self.studio.footer.past if item.error], self.studio.footer.problems), ([], []))
        self.assertNotEqual(self.studio.footer.level, "error")

    def test_failure_away_from_the_test_leads_to_the_failed_step(self):
        self.write([new_step("assert.equal", params={"expected": "1", "actual": "2"})])
        self.studio.close_project()
        self.studio.open_project(self.project.root)
        self.editor = self.studio.open_editor(self.relative)
        self.studio.run()
        self.studio.go_to("objects")
        self.wait_for(lambda: self.editor.outcome is not None and not self.studio.is_running())
        notice = self.studio.footer.past[0]
        self.assertFalse(notice.error)
        self.studio.footer.follow(notice)
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        self.assertEqual((self.studio.current_editor(), self.editor.steps.grid.currentRow()), (self.editor, 0))

    def wait_for(self, callback, detail=lambda: ""):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if callback():
                return
            QTest.qWait(20)
        self.fail(detail())

    def run_test(self):
        QTest.mouseClick(self.studio.footer.next_btn, Qt.MouseButton.LeftButton)
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        self.wait_for(lambda: self.studio.last_report and not self.studio.is_running(), self.studio.console.toPlainText)

    def fill(self, name, value):
        editor = self.panel.form.fields[name].editor
        editor.selectAll()
        QTest.keyClicks(editor, value)
        self.assertTrue(self.panel.save())

    def point(self, position):
        viewport, none = self.steps.grid.viewport(), Qt.MouseButton.NoButton
        QApplication.sendEvent(viewport, QMouseEvent(QEvent.Type.MouseMove, QPointF(position), QPointF(viewport.mapToGlobal(position)),
                                                     none, none, Qt.KeyboardModifier.NoModifier))

    def statuses(self):
        return [self.steps.grid.item(row, 4).text() for row in range(self.steps.grid.rowCount())]

    def test_run_results_stay_on_the_page_and_expire_after_an_edit(self):
        self.assertEqual(self.editor.header.badge.text(), "Henüz çalışmadı")
        self.run_test()
        self.assertEqual(self.statuses(), ["Geçti"] * 5)
        self.assertEqual(self.editor.header.badge.text(), "5 adımın hepsi geçti")
        self.assertEqual(self.studio.footer.next_btn.text(), "Testi yeniden çalıştır")
        self.steps.grid.selectRow(3)
        self.assertEqual(self.panel.title.text(), "4. adım")
        self.fill("beklenen", "tabak")
        self.assertEqual(self.editor.header.badge.text(), "Son değişiklikten sonra çalışmadı")
        self.assertTrue(self.steps.grid.isColumnHidden(4))
        self.run_test()
        self.assertEqual(self.statuses(), ["Geçti", "Geçti", "Geçti", "Başarısız", ""])
        self.assertEqual(self.editor.header.badge.text(), "1 adım başarısız, 3 geçti")
        from app.ui.steps.step_table import NOTE
        note = "".join(text for text, _ in self.steps.grid.item(3, 0).data(NOTE))
        self.assertIn("Beklenen: Eşittir tabak. Bulunan: kupa", note)
        grid = self.steps.grid
        self.assertEqual(len({grid.rowHeight(row) for row in range(grid.rowCount())}), 1)
        problem, = self.steps.strip.failures
        self.assertEqual(self.studio.footer.problems, [])
        self.assertIn("4. adım", self.steps.strip.text.text())
        problem.reveal()
        self.assertEqual(grid.rows(), [3])
        with patch("app.ui.steps.step_list.show_image") as opened:
            problem.show_picture()
        self.assertTrue(Path(opened.call_args.args[1]).is_file())
        self.studio.close_editor(self.studio.tabs.indexOf(self.editor))
        self.assertEqual(self.studio.open_editor(self.relative).header.badge.text(), "1 adım başarısız, 3 geçti")

    def test_run_waits_at_a_stop_and_continues(self):
        self.steps.toggle_mark("breakpoint", 2)
        QTest.mouseClick(self.studio.footer.next_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: self.studio.run_state == "PAUSED", lambda: str((self.studio.run_state, self.studio.footer.next_btn.text(), self.studio.execution_log.toPlainText(), self.studio.console.toPlainText())))
        self.assertEqual(self.statuses(), ["Geçti", "Geçti", "Bekliyor", "", ""])
        self.assertEqual((self.steps.grid.waiting, self.studio.state_label.text()), (2, "Durakta bekliyor"))
        self.assertEqual(self.studio.footer.next_btn.text(), "Teste devam et")
        QTest.mouseClick(self.studio.footer.next_btn, Qt.MouseButton.LeftButton)
        self.wait_for(lambda: self.studio.last_report and not self.studio.is_running(), self.studio.console.toPlainText)
        self.assertEqual(self.statuses(), ["Geçti"] * 5)
        self.assertIsNone(self.steps.grid.waiting)
        self.studio.run(cases=(self.relative,))
        self.wait_for(lambda: self.studio.run_state == "PAUSED")
        QTest.qWait(300)
        self.assertEqual((self.statuses(), self.steps.grid.waiting), (["Geçti"] * 2 + ["Bekliyor", "", ""], 2))
        self.studio.command("continue")
        self.wait_for(lambda: self.studio.last_report and not self.studio.is_running())

    def test_paused_run_can_be_finished(self):
        self.steps.toggle_mark("breakpoint", 2)
        self.assertFalse(self.studio.finish_action.isVisible())
        self.studio.run()
        self.wait_for(lambda: self.studio.run_state == "PAUSED", self.studio.console.toPlainText)
        self.assertTrue(self.studio.finish_action.isVisible())
        self.studio.grab().save(os.environ["XTUDIO_SHOT"]) if os.environ.get("XTUDIO_SHOT") else None
        self.studio.finish_action.trigger()
        self.wait_for(lambda: self.studio.last_report and not self.studio.is_running(), self.studio.console.toPlainText)
        self.assertEqual(self.statuses(), ["Geçti"] * 2 + [""] * 3)
        self.assertEqual(self.editor.header.badge.text(), "2 adım geçti, 3 çalışmadı")
        self.assertEqual(read_json(self.studio.last_report)["status"], "PASS")
        self.studio.open_report()
        page = self.studio.results_page
        self.assertEqual([page.steps.item(row, 2).text() for row in range(page.steps.rowCount())], ["Geçti"] * 2 + ["Çalışmadı"] * 3)
        self.assertIn("2 başarılı, 3 çalışmadı", page.facts.full)
        self.assertIn("2 başarılı, 3 çalışmadı", self.studio.last_report.with_suffix(".html").read_text(encoding="utf-8"))

    def test_run_ends_after_a_marked_step(self):
        self.steps.toggle_mark("breakpoint", 2)
        self.steps.toggle("finish", 1)
        self.assertEqual((self.steps.grid.ends, self.steps.grid.stops), ({2}, set()))
        grid = self.steps.grid
        self.assertEqual([grid.mark_at(QPoint(10, grid.rowViewportPosition(row) + 4)) for row in (1, 2, 3)], [1, None, None])
        self.run_test()
        self.assertEqual(self.statuses(), ["Geçti"] * 2 + [""] * 3)
        self.assertEqual(self.editor.header.badge.text(), "2 adım geçti, 3 çalışmadı")
        center = QPoint(grid.viewport().width() // 2 - 30, grid.rowViewportPosition(2))
        self.point(QPoint(300, grid.rowViewportPosition(4) + 12))
        solid = grid.viewport().grab().toImage().pixelColor(center + QPoint(0, 5))
        self.point(QPoint(300, grid.rowViewportPosition(2) + 12))
        self.assertEqual(grid.pointed, 2)
        self.assertGreater(grid.label_opacity(2), .5)
        self.wait_for(lambda: grid.label_opacity(2) < .2)
        self.assertNotEqual(grid.viewport().grab().toImage().pixelColor(center + QPoint(0, 5)), solid)
        if os.environ.get("XTUDIO_SHOT"):
            self.studio.grab().save(os.environ["XTUDIO_SHOT"])
        self.assertFalse(self.steps.grid.markable(2, "breakpoint"))
        self.assertEqual(grid.ends, {2})
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(10, grid.rowViewportPosition(2) + 4))
        self.assertEqual((grid.stops, grid.ends), (set(), {2}))
        grid.selectRow(1)
        QTest.mouseClick(self.steps.end_btn, Qt.MouseButton.LeftButton)
        for stops, ends in ((set(), set()), ({2}, set())):
            QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(10, grid.rowViewportPosition(2) + 4))
            self.assertEqual((grid.stops, grid.ends), (stops, ends))

    def test_marks_keep_the_list_where_it_is(self):
        self.steps.replace_steps([new_step("runtime.wait", params={"seconds": 1}) for _ in range(80)])
        grid = self.steps.grid
        grid.selectRow(0)
        QTest.qWait(50)
        bar = grid.verticalScrollBar()
        bar.setValue(bar.maximum() // 2)
        place, row = bar.value(), grid.rowAt(200)
        self.assertGreater(place, 0)
        for stops in ({row}, set()):
            QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(10, grid.rowViewportPosition(row) + 4))
            QTest.qWait(30)
            self.assertEqual((grid.stops, bar.value(), grid.currentRow()), (stops, place, 0))
        QTest.mouseClick(self.steps.end_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((grid.ends, bar.value()), ({1}, place))
        self.assertNotIn("Testi bu adımdan sonra bitir", self.opened(lambda: self.steps.step_menu(QPoint(200, 20))))

    def test_panel_edits_adds_and_keeps_invalid_values_out(self):
        self.steps.grid.selectRow(2)
        self.assertEqual(self.panel.operation.name, "yaz")
        self.assertEqual(self.panel.chosen.text(), "Arama alanı")
        self.fill("deger", "bardak")
        self.assertEqual(self.steps.steps[2]["params"]["value"], "bardak")
        QTest.keyClicks(self.panel.timeout, "abc")
        self.assertNotIn("timeout", self.steps.steps[2])
        self.assertIn("En çok bekleme", self.panel.error.text())
        self.panel.timeout.clear()
        QTest.keyClicks(self.panel.timeout, "7")
        self.panel.save()
        self.assertEqual(self.steps.steps[2]["timeout"], 7)
        self.assertEqual(self.steps.grid.item(2, 3).text(), "“bardak”")
        self.assertEqual(Cell(*self.steps.grid.item(2, 3).data(CELL)).wait, "max. 7 sn")
        identifier = self.steps.steps[2]["id"]
        self.choose("durumu_kontrol_et")
        self.assertEqual(self.steps.steps[2]["action"], "object.write")
        self.panel.save()
        self.assertEqual(self.steps.steps[2]["action"], "assert.visible")
        self.assertEqual(self.steps.steps[2]["id"], identifier)
        QTest.mouseClick(self.steps.add_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((self.panel.title.text(), self.panel.subtitle.full, self.panel.operation), ("4. adım", "Boş adım", None))
        self.studio.run()
        self.assertFalse(self.studio.is_running())
        self.choose("bekle")
        self.fill("sure", "0,5")
        self.assertEqual(len(self.steps.steps), 6)
        self.assertEqual((self.steps.steps[3]["action"], self.steps.steps[3]["params"]["seconds"]), ("runtime.wait", .5))
        self.assertEqual(self.panel.title.text(), "4. adım")
        self.steps.grid.drop(3, 6)
        self.assertEqual(self.steps.steps[5]["action"], "runtime.wait")
        self.steps.duplicate()
        self.assertEqual(len({step["id"] for step in self.steps.steps}), 7)
        self.steps.toggle("enabled")
        self.assertEqual(self.steps.grid.item(6, 4).text(), "Devre dışı")
        self.steps.delete()
        self.studio.undo()
        self.assertEqual(len(self.steps.steps), 7)
        self.assertTrue(self.studio.save_all())
        self.assertEqual(read_json(self.project.path(self.relative))["steps"], self.steps.steps)

    def test_list_suites_free_actions_and_narrow_window(self):
        from automation.operations import free_operations
        self.steps.grid.selectRow(4)
        self.steps.add_step()
        self.assertLessEqual({operation.name for operation in free_operations()}, set(self.panel.operations))
        case = read_json(self.project.path(self.relative))["id"]
        self.steps.delete()
        suite = self.project.create_suite("Hepsi")
        self.project.save(suite, {**read_json(self.project.path(suite)), "cases": [case]})
        self.studio.refresh_project()
        listed, tree = self.studio.test_list, self.studio.test_list.tree
        self.assertEqual([item.text(0) for item in self.studio.test_list.items()], ["Hepsi", "Ürün arama", "Ürün arama"])
        tree.setCurrentItem(listed.groups["test_suites"].child(0))
        opened = self.studio.current_editor()
        self.assertEqual(opened.relative, suite)
        self.run_test()
        self.assertEqual("Geçti", opened.table.item(0, 3).text(), self.studio.console.toPlainText() + self.studio.execution_log.toPlainText())
        tree.setCurrentItem(listed.groups["test_cases"].child(0))
        self.assertIs(self.studio.current_editor(), self.editor)
        self.assertEqual(self.editor.header.badge.text(), "5 adımın hepsi geçti")
        self.studio.resize(820, 520)
        QTest.qWait(60)
        self.assertTrue(self.panel.isHidden())
        QTest.mouseClick(self.editor.header.panel_btn, Qt.MouseButton.LeftButton)
        self.assertTrue(self.panel.isVisible())
        self.studio.resize(1440, 900)
        QTest.qWait(60)
        self.assertTrue(self.panel.isVisible())

    def test_edits_reach_the_step_only_when_saved(self):
        self.steps.grid.selectRow(2)
        field = self.panel.form.fields["deger"].editor
        field.selectAll()
        QTest.keyClicks(field, "bardak")
        self.assertEqual((self.steps.steps[2]["params"]["value"], self.panel.save_btn.isVisible()), ("kupa", True))
        self.assertIn(self.studio.footer.next_btn.text(), {"Testi çalıştır", "Testi yeniden çalıştır"})
        QTest.mouseClick(self.panel.discard_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((self.panel.form.fields["deger"].editor.text(), self.panel.dirty), ("kupa", False))
        field = self.panel.form.fields["deger"].editor
        field.setText("tabak")
        field.textEdited.emit("tabak")
        self.assertTrue(self.panel.dirty)
        self.steps.grid.selectRow(3)
        QTest.qWait(20)
        self.assertIsNone(QApplication.activeModalWidget())
        self.assertEqual((self.steps.steps[2]["params"]["value"], self.steps.grid.currentRow()), ("tabak", 3))
        self.assertIn("kaydedildi", self.studio.footer.note.full)
        self.steps.grid.setFocus()
        self.studio.undo()
        self.assertEqual(self.steps.steps[2]["params"]["value"], "kupa")
        self.assertTrue(self.studio.footer.note.full.startswith("Geri alındı: “"), self.studio.footer.note.full)
        self.studio.redo()
        self.assertEqual(self.steps.steps[2]["params"]["value"], "tabak")
        self.assertTrue(self.studio.footer.note.full.startswith("Yinelendi: “"))
        self.steps.grid.selectRow(2)
        field = self.panel.form.fields["deger"].editor
        field.setText("fincan")
        field.textEdited.emit("fincan")
        self.studio.pages.setCurrentIndex(0)
        self.assertEqual(self.steps.steps[2]["params"]["value"], "fincan")

    def test_failure_before_the_first_step_is_explained(self):
        data = read_json(self.project.path(self.relative))
        self.editor.details.setPlainText(json.dumps({"name": data["name"], "setup": "yok.islev"}))
        self.run_test()
        self.assertEqual(self.editor.header.badge.text(), "Hata")
        self.assertTrue(self.editor.note.isVisible())
        self.assertIn("bulunamadı", self.editor.note.text())


    def code(self):
        self.editor.show_view(1)
        return self.editor.code.editor

    def replace_line(self, editor, number, text):
        from PySide6.QtGui import QTextCursor
        editor.go_to_line(number)
        cursor = editor.textCursor()
        cursor.select(QTextCursor.SelectionType.LineUnderCursor)
        cursor.insertText(text)
        editor.setTextCursor(cursor)
        self.editor.code.flush()

    def test_code_and_steps_change_each_other(self):
        self.steps.grid.selectRow(2)
        before = [step["id"] for step in self.steps.steps]
        editor = self.code()
        self.assertTrue(self.panel.isHidden())
        self.assertEqual(editor.textCursor().blockNumber(), 3)
        lines = editor.toPlainText().splitlines()
        self.assertEqual((lines[0], lines[3]), ("def test_urun_arama():", '    search.yaz("kupa")'))
        self.replace_line(editor, 4, '    search.yaz("bardak", zaman_asimi=5)')
        self.assertEqual((self.steps.steps[2]["params"]["value"], self.steps.steps[2]["timeout"]), ("bardak", 5))
        self.assertEqual([step["id"] for step in self.steps.steps], before)
        self.replace_line(editor, 4, '    search.yaz("bardak"')
        self.assertIn("4. satır", self.editor.code.note.text())
        self.assertEqual(self.steps.steps[2]["params"]["value"], "bardak")
        self.assertTrue(self.studio.save_all())
        self.assertIn("code_draft", read_json(self.project.path(self.relative)))
        self.editor.show_view(0)
        self.assertTrue(self.steps.locked)
        self.assertTrue(self.editor.note.isVisible())
        self.studio.close_editor(self.studio.tabs.indexOf(self.editor))
        self.editor = self.studio.open_editor(self.relative)
        self.steps, self.panel = self.editor.steps, self.editor.panel
        editor = self.code()
        self.assertIn('search.yaz("bardak"\n', editor.toPlainText())
        self.replace_line(editor, 4, "    for _ in range(2):\n        search.yaz(\"x\")")
        self.assertTrue(self.editor.code.convert_btn.isVisible())
        self.assertEqual(len(self.steps.steps), 5)
        QTest.mouseClick(self.editor.code.convert_btn, Qt.MouseButton.LeftButton)
        made = self.studio.current_editor()
        self.assertIn("for _ in range(2):", made.script.toPlainText())
        self.assertFalse(self.editor.broken)
        self.assertNotIn("for _", self.editor.code.editor.toPlainText())
        self.studio.tabs.setCurrentWidget(self.editor)
        self.editor.show_view(0)
        self.assertFalse(self.steps.locked)
        self.steps.grid.selectRow(4)
        self.steps.delete()
        self.editor.show_view(1)
        self.assertEqual(len(self.editor.code.editor.toPlainText().splitlines()), 5)
        self.assertTrue(self.studio.save_all())
        self.assertNotIn("code_draft", read_json(self.project.path(self.relative)))

    def test_completion_by_keyboard_builds_a_step(self):
        editor = self.code()
        editor.go_to_line(6)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        QTest.keyClicks(editor, "sea")
        self.assertTrue(editor.popup.isVisible())
        footer = self.studio.footer
        self.assertEqual((footer.next_btn.text(), footer.done.full), ("Nesneyi seç", "Henüz yok"))
        self.assertEqual(editor.popup.current().text, "search_button")
        QTest.keyClick(editor, Qt.Key.Key_Down)
        QTest.keyClick(editor, Qt.Key.Key_Up)
        QTest.keyClick(editor, Qt.Key.Key_Down)
        self.assertEqual(editor.popup.current().text, "search")
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual((footer.next_btn.text(), footer.done.full), ("İşlemi seç", "Nesne"))
        QTest.keyClicks(editor, "degeri_k")
        QTest.mouseClick(footer.next_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((footer.next_btn.text(), footer.done.full), ("Parametreyi ekle", "Nesne, işlem"))
        QTest.keyClick(editor, Qt.Key.Key_Tab)
        QTest.keyClicks(editor, "kupa")
        QTest.keyClick(editor, Qt.Key.Key_Right)
        QTest.keyClicks(editor, ")")
        self.assertFalse(editor.popup.isVisible())
        self.editor.code.flush()
        self.assertEqual((self.steps.steps[-1]["action"], self.steps.steps[-1]["params"]), ("assert.value", {"expected": "kupa"}))
        QTest.keyClick(editor, Qt.Key.Key_Return)
        QTest.keyClick(editor, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(editor.popup.isVisible())
        QTest.keyClick(editor, Qt.Key.Key_Escape)
        self.assertFalse(editor.popup.isVisible())

    def test_theme_change_never_replaces_steps_with_old_code(self):
        before = [step["id"] for step in self.steps.steps]
        self.studio.apply_theme("Segoe UI")
        self.assertTrue(self.editor.ready())
        self.editor.show_view(1)
        self.editor.show_view(0)
        self.steps.grid.selectRow(4)
        self.steps.delete()
        self.studio.apply_theme()
        self.assertTrue(self.editor.ready())
        self.assertEqual([step["id"] for step in self.steps.steps], before[:4])
