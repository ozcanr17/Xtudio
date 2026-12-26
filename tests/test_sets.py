import datetime as dt
import json
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from app.bootstrap import prepare

prepare()


from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from app import scheduled
from app.projects import schedules, windows_tasks
from app.projects.project import new_step, read_json
from app.projects.run_history import grouped, runs
from app.ui.components.widgets import Menu
from app.ui.shell.workspace import IDENTITY, owner_of
from app.ui.steps.result_strip import ResultStrip
from automation.runner import Runner
from test_feedback import StudioCase


class SetTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.broken = self.project.create_case("Fiyat kontrolü")
        self.project.save(self.broken, {**read_json(self.project.path(self.broken)), "steps": [
            new_step("runtime.log", params={"message": "c"}), new_step("assert.equal", params={"actual": "a", "expected": "b"})]})
        self.studio.refresh_project()

    def wait(self):
        for _ in range(500):
            if self.studio.last_report and not self.studio.is_running():
                return
            QTest.qWait(25)
        self.fail(self.studio.console.toPlainText())

    def make_set(self):
        with patch.object(self.studio, "prompt", return_value="Gece"):
            self.studio.new_suite([self.case, self.broken])
        return self.studio.current_editor()

    def test_set_is_built_from_the_tree_and_followed_while_it_runs(self):
        editor = self.make_set()
        tree = self.studio.test_list
        self.assertEqual([item.text(0) for item in tree.items()], ["Arama", "Fiyat kontrolü", "Gece", "Arama", "Fiyat kontrolü"])
        self.assertEqual([editor.table.item(row, 1).text() for row in range(2)], ["Arama", "Fiyat kontrolü"])
        seen = []
        original = editor.mark
        editor.mark = lambda kind, event: (original(kind, event), seen.append((kind, editor.summary.text(), editor.bar.states[:])))
        self.studio.run()
        self.wait()
        self.assertIn("RUNNING", [state for _, _, states in seen for state in states])
        self.assertTrue(any("1 / 2 test bitti" in text for _, text, _ in seen), seen)
        self.assertEqual(editor.bar.states, ["PASS", "FAIL"])
        self.assertIn("2. adımda hata", editor.table.item(1, 2).text())
        self.assertEqual(editor.header.badge.text(), "1 test başarısız")
        strip = editor.findChild(ResultStrip)
        self.assertIn("Fiyat kontrolü  ·  2. adımda hata", strip.text.text())
        self.assertEqual([item for item in self.studio.footer.past if item.error], [])
        editor.toggle(1)
        self.assertIn("Fiyat kontrolü  ·  2. adım: Beklenen", strip.text.text())
        self.assertEqual(editor.table.rowCount(), 4)
        editor.table.selectRow(0)
        editor.shift(1)
        self.assertEqual([editor.title_of(key) for key in editor.cases], ["Fiyat kontrolü", "Arama"])
        editor.halt.setChecked(True)
        editor.name.setText("Sabah")
        editor.edit()
        editor.save()
        saved = read_json(self.project.path(editor.relative))
        self.assertEqual((saved["name"], saved["stop_on_failure"], len(saved["cases"])), ("Sabah", True, 2))
        self.studio.drop_from_suite(editor.relative, saved["cases"][0])
        self.assertEqual(len(read_json(self.project.path(self.studio.current_editor().relative))["cases"]), 1)

    def test_last_result_of_a_set_is_shown_when_it_is_opened_again(self):
        editor = self.make_set()
        Runner(self.project).run(suite_key=editor.relative)
        self.studio.close_editor(self.studio.tabs.indexOf(editor))
        self.assertEqual(self.studio.open_editor(editor.relative).bar.states, ["PASS", "FAIL"])

    def test_partial_runs_share_one_line_and_many_are_deleted_together(self):
        for step in (0, 1, 1):
            Runner(self.project).run(cases=[self.case], selection=[step])
        Runner(self.project).run(cases=[self.case])
        page = self.studio.results_page
        page.refresh()
        self.assertEqual([len(members) for _, members in grouped(runs(self.project))], [1, 3])
        self.assertEqual(page.list.rowCount(), 2)
        self.assertIn("3 deneme", page.list.item(1, 0).text() + page.list.item(1, 0).toolTip())
        with patch("app.ui.pages.results_page.QGuiApplication") as keyboard:
            keyboard.keyboardModifiers.return_value = Qt.KeyboardModifier.NoModifier
            page.clicked(1)
        self.assertEqual(page.list.rowCount(), 5)
        page.list.select_rows(1, 1)
        self.assertEqual(len(page.chosen()), 3)
        with patch("app.ui.pages.results_page.ask", return_value=True):
            page.remove()
        self.assertEqual((page.list.rowCount(), len(page.records)), (1, 1))

    def test_menus_open_for_tests_sets_and_results(self):
        self.make_set()
        self.studio.results_page.refresh()
        shown = []
        tree = self.studio.test_list
        with patch.object(Menu, "exec", lambda menu, *_: shown.append([action.text() for action in menu.actions()])):
            for item in tree.items():
                tree.menu(tree.tree.visualItemRect(item).center())
        self.assertIn("Zamanla…", shown[0])
        self.assertIn("Setten çıkar", shown[-1])
        self.assertEqual(len(shown), 5)

    def test_tests_are_dragged_within_one_tree(self):
        editor = self.make_set()
        tree, listed = self.studio.test_list.tree, self.studio.test_list
        day = self.project.create_suite("Gündüz")
        shared = self.project.create_case("Hazırlık", folder="shared_steps")
        schedules.save(self.project, [schedules.fresh(self.case, "Gece koşusu")])
        self.studio.refresh_project()

        def item(folder, *path):
            found = listed.groups[folder]
            for index in path:
                found = found.child(index)
            return found

        def drop(source, target, share):
            rect = tree.visualItemRect(target)
            tree.sources = [source]
            aimed = tree.target_at(QPoint(rect.center().x(), rect.top() + round(rect.height() * share)))
            tree.sources = []
            if aimed:
                listed.settle(*aimed[:2], [source.data(0, IDENTITY)], aimed[2], owner_of(source))
            return bool(aimed)

        def names(folder):
            return [item(folder, row).text(0) for row in range(listed.groups[folder].childCount())]

        def cases(relative):
            return read_json(self.project.path(relative))["cases"]

        self.assertEqual([group.text(0) for group in listed.groups.values()], ["Testler", "Ortak adımlar", "Test setleri", "Zamanlı testler"])
        self.assertEqual((names("test_cases"), names("schedules")), (["Arama", "Fiyat kontrolü"], ["Gece koşusu"]))
        self.assertTrue(drop(item("test_cases", 1), item("test_cases", 0), .1))
        self.assertEqual(names("test_cases"), ["Fiyat kontrolü", "Arama"])
        first, second = cases(editor.relative)
        self.assertTrue(drop(item("test_suites", 0, 1), item("test_suites", 0, 0), .1))
        self.assertEqual(cases(editor.relative), [second, first])
        self.assertTrue(drop(item("test_suites", 0, 0), item("test_suites", 1), .5))
        self.assertEqual((cases(editor.relative), cases(day)), ([first], [second]))
        self.assertTrue(drop(item("test_cases", 1), item("test_suites", 1), .5))
        self.assertEqual((cases(editor.relative), cases(day)), ([first], [second, first]))
        self.assertTrue(drop(item("shared_steps", 0), item("test_cases", 1), .5))
        self.assertEqual(read_json(self.project.path(self.case))["steps"][0]["params"], {"shared": read_json(self.project.path(shared))["case_id"]})
        self.assertFalse(drop(item("test_suites", 0), item("test_cases", 0), .5))
        listed.filter.setText("fiyat")
        self.assertTrue(item("test_cases", 1).isHidden())
        self.assertFalse(item("test_cases", 0).isHidden())
        listed.filter.clear()
        shown = []
        with patch.object(Menu, "exec", lambda menu, *_: shown.append([action.text() for action in menu.actions()])):
            listed.menu(QPoint(20, tree.viewport().height() - 3))
            listed.menu(tree.visualItemRect(item("schedules", 0)).center())
        self.assertEqual(shown[0], ["Yeni test", "Yeni Python testi", "Yeni ortak adımlar", "Yeni test seti", "Yeni zamanlama"])
        self.assertEqual(shown[1][:4], ["Düzenle", "Durdur", "Şimdi çalıştır", "Sil"])
        tree.setCurrentItem(item("schedules", 0))
        with patch("app.ui.pages.schedule_sheet.ask", return_value=True):
            listed.key_pressed(Qt.Key.Key_Delete)
        self.assertEqual((schedules.load(self.project), names("schedules")), ([], []))


class ScheduleTests(StudioCase):
    def plan(self, **changes):
        return {**schedules.fresh(self.case, "Gece koşusu"), **changes}

    def test_due_and_next_moments(self):
        plan = self.plan(time="02:00")
        friday = dt.datetime(2026, 12, 25, 1, 59)
        self.assertEqual(schedules.upcoming(plan, friday), dt.datetime(2026, 12, 25, 2, 0))
        self.assertEqual(schedules.due([plan], friday, friday + dt.timedelta(minutes=2)), [plan])
        self.assertEqual(schedules.due([plan], friday, friday + dt.timedelta(hours=9)), [])
        weekly = self.plan(days=schedules.WEEKDAYS)
        self.assertEqual(schedules.upcoming(weekly, dt.datetime(2026, 12, 25, 3)), dt.datetime(2026, 12, 28, 2, 0))
        self.assertIsNone(schedules.upcoming(self.plan(date="2026-12-24"), friday))
        self.assertEqual(schedules.due([self.plan(windows=True), self.plan(enabled=False)], friday, friday + dt.timedelta(minutes=2)), [])
        self.assertEqual(schedules.spoken(weekly), "Hafta içi her gün 02:00")

    def test_scheduled_run_lands_in_the_results(self):
        plan = self.plan()
        schedules.save(self.project, [plan])
        scheduler = self.studio.scheduler
        scheduler.start(plan)
        for _ in range(500):
            if scheduler.active is None:
                break
            QTest.qWait(25)
        self.assertEqual(schedules.outcomes(self.project)[plan["id"]]["status"], "PASS")
        self.assertEqual([record["source"] for record in runs(self.project)], ["schedule"])
        self.assertEqual(len(self.studio.results_page.records), 1)
        self.assertEqual(scheduled.main(str(self.project.root), "yok"), 0)

    def test_windows_is_told_only_when_it_is_asked(self):
        from app.ui.pages.schedule_sheet import PlanSheet, ScheduleSheet, store_plan
        sheet, told = ScheduleSheet(self.studio), []
        self.addCleanup(sheet.deleteLater)
        with patch.object(windows_tasks, "command", lambda *arguments: (told.append(arguments), (0, ""))[1]):
            store_plan(self.studio, [], self.plan())
            sheet.reread(0)
            self.assertEqual(told, [])
            sheet.table.selectRow(0)
            former = sheet.plans[0]
            store_plan(self.studio, sheet.plans, {**former, "windows": True}, former)
            sheet.reread(0)
            self.assertEqual(told[-1][0], "/Create")
            sheet.table.selectRow(0)
            sheet.switch()
            self.assertEqual(told[-1][0], "/Delete")
        self.assertFalse(schedules.load(self.project)[0]["enabled"])
        form = PlanSheet(self.studio, self.project, self.plan(), True)
        form.repeat.setCurrentIndex(form.repeat.findData("weekdays"))
        self.assertEqual(form.result_plan()["days"], schedules.WEEKDAYS)
        QTimer.singleShot(50, lambda: next(control for control in form.findChildren(QPushButton) if control.text() == "Kaydet").click())
        self.assertTrue(form.exec())

    def test_windows_document_is_complete(self):
        plan = self.plan(windows=True, wake=True, name="Gece & sabah")
        root = ElementTree.fromstring(windows_tasks.document(self.project, plan).encode("utf-16"))
        text = json.dumps([element.text for element in root.iter()])
        self.assertIn(plan["id"], text)
        self.assertIn("02:00:00", text)


if __name__ == "__main__":
    unittest.main()
