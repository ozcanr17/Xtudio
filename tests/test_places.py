import tempfile
import threading
import unittest
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest

from app.browser.inspector_backend import InspectorWorker
from app.projects.project import Project, new_step, read_json
from app.projects.sites import filled, page_at, typed_address
from app.projects.uses import used_steps
from app.ui.components.address_field import matching
from app.ui.editors.run_fields import RunFields, RunSheet
from automation.run_profile import browser_config, checked
from automation.runner import Runner
from automation.steps import SHARED
from automation.web import Web
from test_feedback import StudioCase
from test_sites import Quiet

ONE, TWO = "https://a.test/bir", "https://a.test/iki"


def goes(url):
    return new_step("web.navigate", params={"url": url})


class PlaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = Project.create(self.root / "p", "Deneme")

    def test_page_of_a_step_comes_from_the_steps_above_it(self):
        steps = [new_step("web.open", params={"browser": "chrome"}), goes(ONE), new_step("object.click", "o"), new_step("")]
        place = partial(page_at, self.project, steps)
        self.assertEqual((place(3, {}), place(3, {"o": TWO}), place(1, {})), (ONE, TWO, ""))
        after = steps[2]["id"]
        self.assertEqual(place(3, {}, {after: (steps[2], TWO)}), TWO)
        self.assertEqual(place(3, {}, {after: ({**steps[2], "target": "x"}, TWO)}), ONE)
        self.assertEqual(place(1, {}, start=TWO), TWO)
        self.project.save(shared := self.project.create_case("Giriş", folder="shared_steps"), {**read_json(self.project.path(shared)), "steps": [goes(TWO)]})
        key = read_json(self.project.path(shared))["case_id"]
        self.assertEqual(page_at(self.project, [new_step(SHARED, params={"shared": key}), new_step("")], 1, {}), TWO)

    def test_addresses_are_completed_and_unknown_variables_fall_back_to_the_site(self):
        self.assertEqual(filled("https://a.test/${satir.sehir}", {"satir.sehir": "Van"}), "https://a.test/Van")
        self.assertTrue(filled("https://a.test/${bilinmeyen}", {}).startswith("https://a.test"))
        self.assertNotIn("$", filled("https://a.test/${bilinmeyen}", {}))
        self.assertEqual([typed_address(text) for text in (" ornek.com/a ", "https://b.c", "localhost:8000", "")], ["https://ornek.com/a", "https://b.c", "localhost:8000", ""])
        self.assertEqual(matching(["https://x.test/wiki", "https://www.wiki.org/", "https://b.c"], "wiki"), ["https://www.wiki.org/", "https://x.test/wiki"])

    def test_run_stops_at_an_empty_step_only_when_asked(self):
        case = self.project.create_case("Yarım")
        empty = new_step("")
        self.project.save(case, {**read_json(self.project.path(case)), "steps": [new_step("runtime.set", params={"name": "a", "value": "1"}), empty,
                                                                               new_step("runtime.set", params={"name": "b", "value": "2"})]})
        events = []
        runner = Runner(self.project, headless=True, emit=events.append)
        runner.until_empty = True
        report, _ = runner.run(cases=(case,))
        self.assertEqual((report["status"], runner.unfilled), ("PASS", empty["id"]))
        self.assertEqual([event.get("empty") for event in events if event.get("type") == "finished"], [empty["id"]])

    def test_settings_of_one_test_reach_its_browser(self):
        profile = checked({"start": ONE, "screen": "S2", "scheme": "dark", "locale": "tr-TR", "keep": True})
        config = browser_config({"open_folder": "acik", "keep_open": ""}, profile)
        self.assertEqual([config[key] for key in ("screen", "color_scheme", "locale", "keep_open")], ["S2", "dark", "tr-TR", "acik"])
        self.assertEqual(browser_config({"keep_open": "acik"}, {"keep": False})["keep_open"], "")
        for wrong in ({"scheme": "mor"}, {"keep": "evet"}, {"start": 3}):
            with self.assertRaises(ValueError):
                checked(wrong)

    @staticmethod
    def quit(folder):
        web = Web(headless=True, config={"keep_open": folder})
        if web.resume():
            web.quit_kept()

    def test_picker_joins_the_browser_the_test_left_open(self):
        for name in ("bir", "iki"):
            (self.root / f"{name}.html").write_text(f"<title>{name}</title><button id={name}>{name}</button>", encoding="utf-8")
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=self.root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        one, two = (f"http://127.0.0.1:{server.server_port}/{name}.html" for name in ("bir", "iki"))
        folder = str(self.root / "open")
        web, backend = Web(headless=True, config={"keep_open": folder}), InspectorWorker()
        self.addCleanup(self.quit, folder)
        web.open()
        web.navigate(one)
        web.release()
        self.addCleanup(lambda: backend.process("web_close", None))
        ask = {"url": one, "stay": False, "browser": "chrome", "endpoint": None, "session": {}, "lead": {"folder": folder, "near": False, "stay": False}}
        self.assertEqual(backend.process("web_open", ask), {"url": one, "guest": True})
        self.assertEqual((backend.web.guest, backend.process("alive", None)), (True, 1))
        backend.process("web_leave", None)
        self.assertEqual(backend.process("alive", None), 0)
        near = {**ask, "url": two, "lead": {"folder": folder, "near": True, "stay": True}}
        self.assertEqual(backend.process("web_open", near)["url"], one)


class PlaceScreens(StudioCase):
    def setUp(self):
        super().setUp()
        self.shared = self.project.create_case("Giriş", folder="shared_steps")
        data = {**read_json(self.project.path(self.shared)), "steps": [goes(ONE), new_step("runtime.wait", params={"seconds": 1})]}
        self.project.save(self.shared, data)
        self.key = data["case_id"]
        self.case = self.project.create_case("Alışveriş")
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "steps": [goes(TWO), new_step("runtime.wait", params={"seconds": 1})]})
        self.studio.refresh_project()
        self.editor = self.studio.open_editor(self.case)
        self.steps, self.grid = self.editor.steps, self.editor.steps.grid

    def drop(self, target, point):
        source = SimpleNamespace(shared_keys=lambda: [self.key])
        event = QDropEvent(QPointF(point), Qt.DropAction.CopyAction, QMimeData(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        with patch.object(QDropEvent, "source", lambda _: source):
            target.dropEvent(event)

    def test_shared_steps_are_dropped_between_steps_and_opened_in_place(self):
        self.drop(self.grid, QPoint(200, self.grid.rowViewportPosition(1) + 2))
        self.assertEqual([step["action"] for step in self.steps.steps], ["web.navigate", SHARED, "runtime.wait"])
        height = self.grid.rowHeight(0)
        self.assertEqual((self.grid.rowHeight(1), self.grid.fold_of(1)), (height, "closed"))
        self.steps.toggle_fold(1)
        self.assertEqual((self.grid.rowHeight(1), self.grid.fold_of(1), len(self.steps.steps)), (3 * height, "open", 3))
        self.assertEqual([cells[0].text for cells in self.grid.inner[1]], ["2.1", "2.2"])
        self.grid.grab()
        self.steps.toggle_fold(1)
        self.assertEqual((self.grid.rowHeight(1), self.grid.inner), (height, {}))
        self.steps.undo()
        self.assertEqual(len(self.steps.steps), 2)

    def test_shared_steps_are_dropped_into_an_empty_test_but_not_into_themselves(self):
        empty = self.studio.open_editor(self.project.create_case("Boş")).steps
        self.drop(empty, QPoint(20, 20))
        self.assertEqual([step["action"] for step in empty.steps], [SHARED])
        own = self.studio.open_editor(self.shared).steps
        self.drop(own.grid, QPoint(20, 2))
        self.assertEqual(len(own.steps), 2)

    def test_pressing_in_the_list_waits_for_release(self):
        tree = self.studio.test_list.tree
        item = next(item for item in self.studio.test_list.items() if item.text(0) == "Giriş")
        tree.scrollToItem(item)
        spot = tree.visualItemRect(item).center()
        QTest.mousePress(tree.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        self.assertIs(self.studio.current_editor(), self.editor)
        QTest.mouseRelease(tree.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        self.assertEqual(self.studio.current_editor().relative, self.shared)

    def test_used_shared_steps_are_found(self):
        self.drop(self.grid, QPoint(200, self.grid.rowViewportPosition(1) + 2))
        self.assertTrue(self.studio.save_all())
        self.assertEqual(used_steps(self.project, self.shared), {self.case: [1]})

    def test_every_branch_closes_and_opens_with_one_button(self):
        area = self.studio.test_list
        area.fold_all()
        self.assertFalse(any(item.isExpanded() for item in area.branches()))
        area.fold_all()
        self.assertTrue(all(item.isExpanded() for item in area.branches()))

    def test_test_settings_are_visible_and_keep_the_opening_address(self):
        header = self.editor.header
        self.assertFalse(header.settings_btn.isHidden())
        sheet = RunSheet(self.studio, self.studio.settings, "Alışveriş", {"scheme": "dark"}, {"name": "Alışveriş"}, self.project)
        self.addCleanup(sheet.deleteLater)
        self.assertIsInstance(sheet.fields, RunFields)
        sheet.fields.fields["start"].setText("ornek.com")
        self.assertEqual(sheet.fields.values(), {"start": "https://ornek.com", "scheme": "dark"})
        sheet.switch.click()
        self.assertEqual((sheet.views.currentIndex(), sheet.switch.text()), (1, "Geri dön"))
        sheet.code.setPlainText('{"name": ')
        sheet.accept()
        self.assertEqual((sheet.result(), sheet.error.isHidden()), (0, False))
        sheet.code.setPlainText('{"name": "Yeni", "tags": ["a"]}')
        sheet.switch.click()
        sheet.accept()
        self.assertEqual((sheet.result(), sheet.details, sheet.views.currentIndex()), (1, {"name": "Yeni", "tags": ["a"]}, 0))
        header.show_settings_count(2)
        self.assertIn("2", header.settings_label)

    def test_empty_step_blocks_the_run_unless_a_stop_is_placed(self):
        self.steps.insert_steps([new_step("")], 1)
        with patch.object(self.studio.worker, "start") as started:
            self.studio.run()
            self.assertEqual(started.call_count, 0)
            self.steps.toggle_mark("breakpoint", 1)
            self.studio.run()
            self.assertEqual(started.call_count, 1)
        self.assertIn("--until-empty", started.call_args.args[1])

    def test_open_button_turns_into_close_and_back(self):
        inspector = self.studio.inspector
        inspector.received("web_open", {"url": ONE, "guest": False})
        self.assertEqual(inspector.open_btn.text(), "Kapat")
        inspector.received("alive", 0)
        self.assertEqual((inspector.open_btn.text(), inspector.connected), ("Aç", False))
        inspector.received("web_open", ONE)
        inspector.url.pick(TWO)
        self.assertEqual(inspector.open_btn.text(), "Aç")


if __name__ == "__main__":
    unittest.main()
