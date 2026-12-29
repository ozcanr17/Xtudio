import ast
import json
import tempfile
import unittest
from pathlib import Path

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from test_feedback import StudioCase
from unittest.mock import Mock, patch

from app.projects.draft import StepList
from app.projects.project import Project, new_id, new_step, read_json
from app.language import tr
from app.ui.components.theme import scaled
from app.ui.steps.operation_form import FieldEditor
from app.ui.steps.step_table import Cell, StepTable
from automation.operations import registry
from automation.flow import compared, load_rows, number, offered, value_list
from automation.names import CodeNames
from automation.runner import Runner
from automation.script import generate, parse, reconcile
from automation.steps import OTHERWISE, level_of, merged_status, orphans, settled


VIDEO = next(item for item in registry().values() if "vision.video_find" in item.actions.values())


def step(level, action, **params):
    return {**new_step(action, params=params), **({"level": level} if level else {})}


def note(level, text):
    return step(level, "runtime.log", message=text)


def shape(steps):
    return [(item["action"].rpartition(".")[2], level_of(item)) for item in steps]


class FlowRunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "p")
        self.file = "resources/liste.csv"
        self.project.path(self.file).write_text("Ad;Yaş Sayı\nAli;5\nAyşe;12\n", encoding="cp1254")

    def run_steps(self, steps, mode="steps", **options):
        name = new_id()
        relative = f"test_cases/{name}.json"
        extra = {}
        if mode == "python":
            self.project.path(f"test_cases/{name}.py").write_text(steps, encoding="utf-8")
            extra, steps = {"script": f"test_cases/{name}.py"}, []
        self.project.save(relative, {"id": name, "name": "Deneme", "mode": mode, "steps": steps, **extra})
        events = []
        report, _ = Runner(self.project, headless=True, emit=events.append).run(cases=[relative], **options)
        self.logs = [event["message"] for event in events if event["type"] == "log" and event.get("level") == "INFO"]
        return report["cases"][0]

    def flow(self):
        return [step(0, "flow.each_row", file=self.file),
                step(1, "flow.if_value", left="${satir.Yaş_Sayı}", compare="greater", right="10"), note(2, "büyük ${satir.Ad}"),
                step(1, "flow.else"), note(2, "küçük ${satir.Ad}"),
                step(0, "flow.repeat", count=2), step(1, "flow.each_value", values="a, b"), note(2, "${sira}${deger}"), note(0, "son")]

    def test_rows_conditions_and_nested_repeats(self):
        result = self.run_steps(self.flow())
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["küçük Ali", "büyük Ayşe", "1a", "1b", "2a", "2b", "son"])
        self.assertEqual(result["remaining"], [])

    def test_code_of_the_steps_does_the_same(self):
        source = generate("Deneme", self.flow(), CodeNames(self.project))
        result = self.run_steps("from automation import *\n\n\n" + source + "\n\ntest_deneme()\n", "python")
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["küçük Ali", "büyük Ayşe", "1a", "1b", "2a", "2b", "son"])

    def test_a_failed_round_stops_or_goes_on(self):
        for choice, rounds in (("stop", [1]), ("next", [1, 2])):
            result = self.run_steps([step(0, "flow.repeat", count=2, on_error=choice), note(1, "${yok}"), note(1, "çalışmaz"), note(0, "son")])
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual([item["rounds"][0] for item in result["steps"] if item["status"] == "ERROR"], rounds)
            self.assertEqual(self.logs, ["son"] if choice == "next" else [])

    def test_partial_runs_keep_the_row(self):
        self.assertEqual(self.run_steps(self.flow(), selection=[2])["status"], "PASS")
        self.assertEqual(self.logs, ["büyük Ali", "büyük Ayşe"])
        self.run_steps(self.flow(), from_step=7)
        self.assertEqual(self.logs, ["1a", "1b", "2a", "2b", "son"])

    def test_disabled_blocks_and_a_lost_otherwise(self):
        steps = self.flow()
        steps[0]["enabled"] = steps[5]["enabled"] = False
        self.run_steps(steps)
        self.assertEqual(self.logs, ["son"])
        self.assertIn("Değilse (Else)", self.run_steps([note(0, "a"), step(0, "flow.else"), note(1, "b")])["message"])
        self.assertEqual(self.logs, [])

    def test_values_are_read_as_people_write_them(self):
        self.assertEqual([number(text) for text in ("1.250,50 TL", "1,250.50", "1.250", "3,5", "%12")], [1250.5, 1250.5, 1250, 3.5, 12])
        self.assertTrue(compared("İstanbul ", "equal", "istanbul"))
        self.assertTrue(compared(None, "empty"))
        self.assertEqual(value_list("a; b, c"), ["a", "b, c"])
        self.assertEqual(load_rows(self.project, self.file)[1]["Ad"], "Ayşe")
        steps = [{**step(0, "object.read_text"), "store": "fiyat"}, *self.flow()]
        self.assertEqual([reference for _, reference in offered(self.project, steps, 3)], ["${satir.Ad}", "${satir.Yaş_Sayı}", "${fiyat}"])
        self.assertEqual([merged_status(*item) for item in (("FAIL", "PASS", True), ("FAIL", "PASS", False), ("PASS", "SKIP", True), ("RUNNING", "PASS", True))],
                         ["FAIL", "PASS", "PASS", "PASS"])


class FlowEditingTests(unittest.TestCase):
    def test_blocks_move_and_go_together(self):
        model = StepList([note(0, "a"), step(0, "flow.if_text", expected="x"), note(1, "b"), step(0, "flow.else"), note(1, "c"), note(0, "d")])
        model.move(1, 2)
        self.assertEqual(shape(model.steps), [("log", 0), ("log", 0), ("if_text", 0), ("log", 1), ("else", 0), ("log", 1)])
        model.move(0, 2)
        self.assertEqual(shape(model.steps)[1:3], [("if_text", 0), ("log", 1)])
        model.remove(1)
        self.assertFalse([item for item in model.steps if level_of(item)])
        model.undo()
        model.insert_all(3, [step(0, "flow.repeat", count=2), note(1, "e")])
        self.assertEqual(shape(model.steps)[3:5], [("repeat", 1), ("log", 2)])
        self.assertEqual(orphans(model.steps), set())

    def test_code_and_list_stay_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            names = CodeNames(Project.create(Path(folder) / "p", "p"))
            steps = settled([step(0, "flow.if_text", expected="x", present=True, seconds=2), {**new_step("comment"), "description": "Not", "level": 1},
                             step(0, "flow.else"), step(1, "flow.repeat", count=2, on_error="stop", name="sira"), note(2, "a"), note(0, "b")])
            source = generate("T", steps, names)
            ast.parse(source)
            statements, issues = parse(source, names)
            self.assertEqual(issues, [])
            self.assertEqual(reconcile(steps, statements, names, new_id, None), steps)
            for wrong in ("def test_t():\n    degilse()\n", "def test_t():\n    for x in tekrarla(2):\n        pass\n", "def test_t():\n    if 1 > 2:\n        pass\n"):
                self.assertEqual(len(parse(wrong, names)[1]), 1)


class FlowPageTests(StudioCase):
    def test_steps_are_added_inside_and_deleted_as_asked(self):
        from app.ui.steps import step_list
        self.studio.open_editor(self.case)
        view = self.studio.current_editor().steps
        view.grid.selectRow(0)
        view.put(step(0, "flow.repeat", count=2))
        view.put(note(0, "iç"))
        self.assertEqual(shape(view.steps), [("log", 0), ("repeat", 0), ("log", 1), ("log", 0)])
        view.nest(-1)
        self.assertEqual(shape(view.steps)[2], ("log", 0))
        view.nest(1)
        self.assertEqual(shape(view.steps)[2], ("log", 1))
        for answer, left in ((None, 4), ("whole", 2), ("only", 3)):
            view.grid.selectRow(1)
            with patch.object(step_list, "choose", return_value=answer):
                view.delete()
            self.assertEqual(len(view.steps), left)
            if left < 4:
                view.undo()

    def test_draft_runs_conditions_and_repeats(self):
        page = self.studio.recording_page
        page.set_steps([step(0, "flow.repeat", count=2), step(1, "flow.if_value", left="${sira}", compare="equal", right="2"), note(2, "a"),
                        step(1, "flow.else"), note(2, "b"), note(0, "son")])
        sent = []
        with patch.object(self.studio.inspector, "send", side_effect=lambda command, payload=None: sent.append((command, payload))):
            page.play()
            page.received("replay_begin")
            for _ in range(200):
                self.app.processEvents()
                if not page.running:
                    break
                if sent and sent[-1][0] == "replay_step":
                    payload = sent[-1][1]
                    sent.append(("cevap", payload["action"]))
                    page.received("replay_step", {"flow.repeat": [1, 2], "flow.if_value": payload["bound"].get("sira") == 2, "flow.else": True}.get(payload["action"]))
                else:
                    page.timer.stop()
                    page.advance()
        self.assertFalse(page.running)
        messages = [(payload["params"]["message"], payload["bound"]) for command, payload in sent if command == "replay_step" and payload["action"] == "runtime.log"]
        self.assertEqual(messages, [("b", {"sira": 1}), ("a", {"sira": 2}), ("son", {})])
        self.assertEqual(set(page.results.values()), {"passed", "met"})

    def opened(self, *steps):
        relative = self.project.create_case("Koşullu")
        self.project.save(relative, {**read_json(self.project.path(relative)), "steps": list(steps)})
        self.studio.resize(1400, 840)
        self.studio.refresh_project()
        editor = self.studio.open_editor(relative)
        self.app.processEvents()
        return editor

    def rolled(self, bar, goal):
        for _ in range(400):
            if bar.value() == goal:
                return
            QTest.qWait(20)
        self.fail(f"{bar.value()} != {goal}")

    def test_a_dragged_step_reaches_the_rows_outside_the_view(self):
        editor = self.opened(*(new_step("comment", description=f"adım {index}") for index in range(60)))
        grid = editor.steps.grid
        bar, height = grid.verticalScrollBar(), grid.viewport().height()
        self.assertGreater(bar.maximum(), height)
        event = Mock(source=lambda: grid, position=lambda: QPointF(40, height - 4))
        grid.source = 0
        with patch.object(grid, "pointer", return_value=QPoint(40, height // 2)):
            grid.dragMoveEvent(event)
            QTest.qWait(80)
            self.assertEqual(bar.value(), 0)
        with patch.object(grid, "pointer", return_value=QPoint(40, height - 4)):
            grid.dragMoveEvent(event)
            self.rolled(bar, bar.maximum())
            self.assertGreaterEqual(grid.drop_line, 59)
        with patch.object(grid, "pointer", return_value=QPoint(40, -200)):
            grid.dragLeaveEvent(Mock())
            self.rolled(bar, 0)
        with patch.object(grid, "pointer", return_value=QPoint(40, height - 4)):
            grid.dragMoveEvent(event)
            self.rolled(bar, bar.maximum())
            grid.dropEvent(event)
        self.assertFalse(grid.edge.isActive())
        self.assertGreaterEqual(next(index for index, item in enumerate(editor.steps.steps) if item["description"] == "adım 0"), 58)

    def test_a_block_is_filled_from_the_panel_and_folded_by_its_arrow(self):
        editor = self.opened(new_step("flow.if_value", params={"left": "1", "compare": "equal", "right": "1"}), new_step("runtime.wait", params={"seconds": 1}), new_step("comment", description="son"))
        steps, grid, panel = editor.steps, editor.steps.grid, editor.panel
        grid.selectRow(0)
        self.assertFalse(panel.block_box.isHidden())
        self.assertIn(tr("içi boş"), grid.item(0, 3).text())
        panel.take_btn.click()
        self.assertEqual([level_of(step) for step in steps.steps], [0, 1, 0])
        self.assertEqual(grid.currentRow(), 0)
        self.assertIn("1", panel.block_note.text())
        spot = QPoint(grid.columnViewportPosition(1) + scaled(14), grid.rowViewportPosition(0) + grid.rowHeight(0) // 2)
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        self.assertEqual([grid.isRowHidden(row) for row in range(3)], [False, True, False])
        self.assertIn(tr("içinde {} adım", 1), grid.item(0, 3).text())
        self.assertEqual(grid.target_row(grid.rowViewportPosition(0) + grid.rowHeight(0) - 2), 2)
        QTest.keyClick(grid, Qt.Key.Key_Right)
        self.assertFalse(grid.isRowHidden(1))
        steps.toggle_fold(0)
        self.assertTrue(steps.reveal(steps.steps[1]["id"]))
        self.assertFalse(grid.isRowHidden(1))
        grid.selectRow(0)
        panel.inside_btn.click()
        self.assertEqual([level_of(step) for step in steps.steps], [0, 1, 1, 0])
        self.assertEqual(grid.currentRow(), 2)
        grid.selectRow(0)
        panel.otherwise_btn.click()
        self.assertEqual(steps.steps[3]["action"], OTHERWISE)

    def test_an_image_is_removed_from_a_step_and_every_operation_returns(self):
        editor = self.opened(new_step("object.click", target="images.logo", timeout=4))
        panel, identifier = editor.panel, editor.steps.steps[0]["id"]
        editor.steps.grid.selectRow(0)
        self.assertFalse(panel.drop_btn.isHidden())
        panel.drop_btn.click()
        self.assertTrue(panel.dirty and not panel.picker.isHidden())
        self.assertIn("bekle", panel.operations)
        panel.discard()
        self.assertEqual(panel.step["target"], "images.logo")
        panel.drop_btn.click()
        self.assertTrue(panel.save())
        self.assertEqual({key: editor.steps.steps[0].get(key) for key in ("id", "action", "target", "timeout")}, {"id": identifier, "action": "", "target": "", "timeout": None})

    def test_image_settings_lead_back_to_the_step(self):
        editor = self.opened(new_step("comment", description="ilk"), new_step("object.click", target="images.logo"))
        editor.steps.grid.selectRow(1)
        editor.panel.image_btn.click() if not editor.panel.image_btn.isHidden() else self.studio.show_image("images.logo")
        page = self.studio.images_page
        self.assertIs(self.studio.pages.currentWidget(), page)
        self.assertEqual(page.back_btn.text(), tr("{}. adıma dön", 2))
        page.back_btn.click()
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        self.assertEqual((self.studio.current_editor(), editor.steps.grid.currentRow()), (editor, 1))
        self.assertTrue(page.back_btn.isHidden())

    def test_columns_follow_the_text_and_the_header(self):
        grid = self.opened(new_step("runtime.wait", params={"seconds": 1})).steps.grid
        self.addCleanup(StepTable.chosen.clear)
        if self.studio.width() < 1280:
            self.skipTest("Ekran dar")
        columns = [column for column in range(grid.columnCount()) if not grid.isColumnHidden(column)]
        width = lambda: [grid.columnWidth(column) for column in columns]
        before = width()
        self.assertEqual(sum(before), grid.viewport().width())
        grid.set_rows([([Cell("1"), Cell("Görünürse tıkla, bekle", "pick"), Cell("a"), Cell("b"), Cell(""), Cell("")], None)])
        self.assertGreaterEqual(grid.columnWidth(1), grid.needs[1])
        self.assertGreater(grid.columnWidth(1), before[1])
        header, edge = grid.horizontalHeader(), grid.columnViewportPosition(3)
        QTest.mousePress(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(edge - 1, 10))
        QTest.mouseMove(header.viewport(), QPoint(edge + 60, 10))
        QTest.mouseMove(header.viewport(), QPoint(edge + 99, 10))
        QTest.mouseRelease(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(edge + 99, 10))
        self.assertAlmostEqual(grid.columnViewportPosition(3), edge + 100, delta=3)
        self.assertEqual(sum(width()), grid.viewport().width())
        header.resizeSection(1, 5000)
        self.assertEqual(sum(width()), grid.viewport().width())
        saved = json.dumps(StepTable.chosen)
        grid.reset_columns()
        self.assertAlmostEqual(grid.columnViewportPosition(3), edge, delta=2)
        StepTable.remember(saved)
        StepTable.remember("bozuk")
        self.assertEqual(json.dumps(StepTable.chosen), json.dumps({key: {str(c): float(v) for c, v in sizes.items()} for key, sizes in json.loads(saved).items()}))

    def test_a_typed_file_is_brought_into_the_project(self):
        operation = next(item for item in registry().values() if item.actions.get(None) == "flow.each_row")
        editor = FieldEditor(next(field for field in operation.fields if field.param == "file"), operation, project=self.project)
        self.addCleanup(editor.deleteLater)
        with tempfile.TemporaryDirectory() as folder:
            outside = Path(folder) / "liste.csv"
            editor.editor.setText(f'"{outside}"')
            self.assertRaisesRegex(ValueError, "bulunamadı", editor.value)
            outside.write_text("Ad\nAyşe\n", encoding="utf-8")
            editor.settle()
        self.assertEqual((editor.value(), load_rows(self.project, editor.value())), ("resources/documents/liste.csv", [{"Ad": "Ayşe"}]))
        editor.settle()
        self.assertEqual(editor.value(), "resources/documents/liste.csv")

    def test_cameras_are_listed_by_name(self):
        from app.ui.steps import operation_form
        editor = FieldEditor(next(field for field in VIDEO.fields if field.param == "source"), VIDEO, project=self.project)
        self.addCleanup(editor.deleteLater)
        shown = []
        for names, permitted in ((["Ön kamera", ""], True), ([], False)):
            with patch.object(operation_form, "cameras", return_value=names), patch.object(operation_form, "allowed", return_value=permitted), \
                    patch.object(operation_form.Menu, "exec", lambda menu, *_: shown.append(menu.actions())):
                editor.show_cameras()
                if names:
                    shown[-1][1].trigger()
        self.assertEqual([action.text() for action in shown[0]], ["Ön kamera", tr("{}. kamera", 2)])
        self.assertEqual(editor.value(), 1)
        self.assertEqual([action.text() for action in shown[1] if action.text()], [tr("Bağlı kamera bulunamadı"), tr("Windows kamera iznini aç…")])

    def test_the_strip_flows_while_something_runs(self):
        studio, page = self.studio, self.studio.recording_page
        studio.go_to("tests")
        self.assertFalse(studio.live_strip.timer.isActive())
        with patch.object(studio, "is_running", return_value=True):
            studio.update_actions()
            self.assertTrue(studio.live_strip.timer.isActive())
            studio.go_to("images")
            self.assertTrue(studio.live_strip.isHidden())
        studio.update_actions()
        self.assertFalse(studio.live_strip.timer.isActive())
        page.draft.begin(0)
        page.update_buttons()
        self.assertTrue(page.live_strip.timer.isActive())
        page.draft.finish(None, 0)
        page.update_buttons()
        self.assertFalse(page.live_strip.timer.isActive())


if __name__ == "__main__":
    unittest.main()
