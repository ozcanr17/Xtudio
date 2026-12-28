import datetime as dt
import json
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from app.bootstrap import prepare

prepare()


from PySide6.QtCore import QPoint, Qt, QTime
from PySide6.QtTest import QTest

from app import scheduled
from app.projects import schedules, windows_tasks
from app.projects.project import new_step, read_json
from app.projects.run_history import grouped, runs
from app.ui.components.widgets import Menu
from app.ui.editors.schedule_editor import ScheduleEditor, switch_plan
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
        self.assertEqual([item.text(0) for item in tree.items()], ["Gece", "Arama", "Fiyat kontrolü", "Arama", "Fiyat kontrolü"])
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

    def test_every_test_runs_once_wherever_else_it_is_listed(self):
        self.make_set()
        self.project.create_case("Hazırlık", folder="shared_steps")
        schedules.save(self.project, [schedules.fresh(self.case, "Gece koşusu")])
        self.studio.refresh_project()
        self.studio.test_list.every_btn.click()
        self.assertFalse(self.studio.test_list.every_btn.isEnabled())
        self.wait()
        record = runs(self.project)[0]
        self.assertEqual((record["name"], [name for name, *_ in record["names"]]), ("Tüm testler", ["Arama", "Fiyat kontrolü"]))
        self.assertTrue(self.studio.test_list.every_btn.isEnabled())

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
        self.assertIn("Setten çıkar", shown[1])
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

        self.assertEqual([group.text(0) for group in listed.groups.values()], ["Test setleri", "Testler", "Adım setleri"])
        self.assertEqual((names("test_cases"), [plan.text(0) for plan in listed.plans.items()]), (["Arama", "Fiyat kontrolü"], ["Gece koşusu"]))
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
            listed.plan_menu(listed.plans.visualItemRect(listed.plans.items()[0]).center())
        self.assertEqual(shown[0], ["Tüm testleri çalıştır", "", "Yeni test", "Yeni Python testi", "Yeni adım seti", "Yeni test seti", "Yeni zamanlama"])
        self.assertEqual(shown[1][:3], ["Durdur", "Şimdi çalıştır", "Sil"])
        listed.plans.setCurrentItem(listed.plans.items()[0])
        with patch("app.ui.editors.schedule_editor.ask", return_value=True):
            listed.plan_key(Qt.Key.Key_Delete)
        self.assertEqual((schedules.load(self.project), listed.plans.items()), ([], []))
        self.assertFalse(listed.no_plans.isHidden())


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
        with patch("app.bootstrap.work_folder", return_value=self.project.root), patch("sys.stderr"):
            self.assertEqual(scheduled.main(str(self.project.root), "yok"), 1)

    def open_plans(self, *plans):
        schedules.save(self.project, list(plans))
        self.studio.refresh_project()
        return self.studio.test_list

    def test_every_test_can_be_scheduled(self):
        added = self.project.create_case("Sonradan eklenen")
        self.project.save(added, {**read_json(self.project.path(added)), "steps": [new_step("runtime.log", params={"message": "a"})]})
        page = self.studio.open_schedules(new=True) or self.studio.current_editor()
        page.form.target.setCurrentIndex(page.form.target.findText("Tüm testler"))
        self.assertTrue(page.store())
        plan = schedules.load(self.project)[0]
        self.assertEqual((plan["target"], plan["name"]), ("test_cases", "Tüm testler"))
        with patch.dict("os.environ"), patch("sys.stdout"), patch("sys.stderr"):
            self.assertEqual(scheduled.main(str(self.project.root), plan["id"]), 0)
        self.assertEqual(sorted(name for name, *_ in runs(self.project)[0]["names"]), ["Arama", "Sonradan eklenen"])

    def test_a_schedule_opens_with_its_settings_when_it_is_clicked(self):
        listed = self.open_plans(self.plan(), self.plan(id="iki", name="Sabah", time="07:30", days=schedules.WEEKDAYS))
        self.studio.open_editor(self.case)
        self.assertEqual([item.text(0) for item in listed.tree.selectedItems()], ["Arama"])
        for row in (1, 0, 1):
            QTest.mouseClick(listed.plans.viewport(), Qt.MouseButton.LeftButton, pos=listed.plans.visualItemRect(listed.plans.items()[row]).center())
            page = self.studio.current_editor()
            self.assertIsInstance(page, ScheduleEditor)
            self.assertEqual((page.table.currentRow(), page.form.name.text()), (row, ["Gece koşusu", "Sabah"][row]))
            self.assertEqual((listed.tree.selectedItems(), [item.text(0) for item in listed.plans.selectedItems()]), ([], [["Gece koşusu", "Sabah"][row]]))
        self.assertEqual(page.table.item(1, 1).text(), "07:30  ·  Hafta içi her gün")
        self.assertEqual((page.form.repeat.currentData(), page.form.time.time().toString("HH:mm")), ("weekdays", "07:30"))
        self.assertEqual(self.studio.footer.next_btn.text(), "Şimdi çalıştır")
        listed.tree.setCurrentItem(listed.groups["test_cases"].child(0))
        self.assertEqual((self.studio.current_editor().relative, listed.plans.selectedItems()), (self.case, []))

    def test_settings_are_saved_undone_and_kept_when_leaving(self):
        listed = self.open_plans(self.plan(), self.plan(id="iki", name="Sabah"))
        page = self.studio.open_schedules()
        self.assertTrue(page.save_bar.isHidden())
        page.form.time.setTime(QTime(5, 15))
        self.assertFalse(page.save_bar.isHidden())
        listed.refresh()
        self.assertEqual(page.form.time.time(), QTime(5, 15))
        page.discard_btn.click()
        self.assertEqual((page.form.time.time(), page.save_bar.isHidden()), (QTime(2, 0), True))
        page.form.time.setTime(QTime(5, 15))
        page.save_btn.click()
        self.assertEqual([plan["time"] for plan in schedules.load(self.project)], ["05:15", "02:00"])
        self.assertIn("05:15", page.table.item(0, 1).text())
        page.form.enabled.setChecked(False)
        page.table.selectRow(1)
        self.assertEqual([plan["enabled"] for plan in schedules.load(self.project)], [False, True])
        self.assertEqual(listed.plans.items()[0].text(1), "Durdu")
        page.form.repeat.setCurrentIndex(page.form.repeat.findData("days"))
        for check in page.form.checks:
            check.setChecked(False)
        self.assertFalse(page.save_btn.isEnabled())
        self.assertIn("En az bir gün", page.form.next.text())
        page.table.selectRow(0)
        self.assertEqual(schedules.load(self.project)[1]["days"], schedules.EVERY)
        page.form.name.setText("Gece yarısı")
        page.form.name.textEdited.emit("Gece yarısı")
        self.studio.pages.setCurrentIndex(0)
        QTest.qWait(30)
        self.assertEqual(schedules.load(self.project)[0]["name"], "Gece yarısı")

    def test_a_new_schedule_is_added_only_when_it_is_saved(self):
        listed = self.open_plans()
        self.assertFalse(listed.no_plans.isHidden())
        page = self.studio.open_schedules()
        self.assertFalse(page.blank.isHidden())
        self.studio.open_schedules(self.case)
        self.assertEqual((page.form.target.currentData(), page.table.rowCount(), schedules.load(self.project)), (self.case, 1, []))
        page.discard_btn.click()
        self.assertEqual((page.table.rowCount(), page.panel.isHidden()), (0, True))
        self.studio.open_schedules(self.case)
        self.studio.open_editor(self.case)
        QTest.qWait(30)
        self.assertEqual(schedules.load(self.project), [])
        self.studio.open_schedules(self.case)
        page.save_btn.click()
        self.assertEqual([(plan["target"], plan["name"]) for plan in schedules.load(self.project)], [(self.case, "Arama")])
        self.assertEqual((len(listed.plans.items()), listed.no_plans.isHidden()), (1, True))
        self.studio.run()
        self.assertEqual(self.studio.scheduler.current(self.project), page.plan()["id"])
        self.assertEqual(page.table.item(0, 2).text(), "Çalışıyor")
        for _ in range(500):
            if self.studio.scheduler.active is None:
                break
            QTest.qWait(25)
        self.assertEqual(page.table.item(0, 2).text(), "Geçti")

    def test_a_test_dropped_on_the_area_is_ready_to_be_scheduled(self):
        listed = self.open_plans()
        source = listed.groups["test_cases"].child(0)
        event = Mock(source=lambda: listed.tree)
        for sources, accepted in (([source], True), ([source, source], False), ([], False)):
            listed.tree.sources = sources
            listed.plans_area.dragMoveEvent(event)
            event.setAccepted.assert_called_with(accepted)
        listed.tree.sources = [source]
        listed.plans_area.dropEvent(event)
        listed.tree.sources = []
        QTest.qWait(30)
        page = self.studio.current_editor()
        self.assertEqual((page.form.target.currentData(), page.draft is not None), (self.case, True))

    def test_a_schedule_of_a_deleted_test_never_moves_to_another_test(self):
        self.open_plans(self.plan(target="test_cases/yok.json", name="Eski"))
        page = self.studio.open_schedules()
        self.assertIn("artık projede yok", page.form.next.text())
        self.assertTrue(page.commit())
        self.assertEqual(schedules.load(self.project)[0]["target"], "test_cases/yok.json")

    def test_the_schedule_area_grows_with_its_content(self):
        listed = self.open_plans()
        self.studio.resize(1280, 720)
        self.studio.show_tests()
        heights = []
        for count in (0, 1, 4, 40):
            self.open_plans(*(self.plan(id=str(number), name=f"Koşu {number}") for number in range(count)))
            QTest.qWait(40)
            heights.append(listed.plans_area.height())
        self.assertEqual(heights, sorted(heights))
        self.assertLess(heights[2], heights[3])
        self.assertLessEqual(heights[3], listed.height() // 2 + 4)
        self.assertLess(heights[0], listed.height() // 6)

    def test_windows_is_told_only_when_it_is_asked(self):
        told = []
        self.open_plans(self.plan())
        page = self.studio.open_schedules()
        with patch.object(windows_tasks, "command", lambda *arguments: (told.append(arguments), (0, ""))[1]):
            page.form.time.setTime(QTime(3, 0))
            page.save_btn.click()
            self.assertEqual(told, [])
            page.form.windows.setChecked(True)
            page.save_btn.click()
            self.assertEqual(told[-1][0], "/Create")
            self.studio.test_list.on_plan(self.studio.test_list.plans.items()[0].data(0, IDENTITY), switch_plan)
            self.assertEqual(told[-1][0], "/Delete")
        self.assertFalse(schedules.load(self.project)[0]["enabled"])
        self.assertFalse(page.form.enabled.isChecked())

    def test_windows_document_is_complete(self):
        plan = self.plan(windows=True, wake=True, name="Gece & sabah")
        root = ElementTree.fromstring(windows_tasks.document(self.project, plan).encode("utf-16"))
        text = json.dumps([element.text for element in root.iter()])
        self.assertIn(plan["id"], text)
        self.assertIn("02:00:00", text)


if __name__ == "__main__":
    unittest.main()
