import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app.projects.draft import Draft
from app.projects.project import Project, new_step, read_json
from app.projects.sites import addresses, current_site, first_address, remember, site_of
from test_feedback import StudioCase

FIRST, SECOND = "https://www.birinci.test/giris", "https://ikinci.test:8080/"


def opens(url):
    return new_step("web.navigate", params={"url": url})


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class SiteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "Siteler")

    def test_sites_come_from_tests_objects_and_opened_pages(self):
        case = self.project.create_case("Bir")
        self.project.save(case, {**read_json(self.project.path(case)), "steps": [opens(FIRST), opens("${adres}/x"), opens("project:a.html")]})
        self.project.capture_object("web", "a", {"kind": "id", "value": "a"}, {"name": "A", "page_url": SECOND + "liste"})
        self.assertEqual(addresses(self.project), {"birinci.test": FIRST, "ikinci.test:8080": SECOND + "liste"})
        self.assertEqual(first_address(self.project), FIRST)
        for url in (SECOND, "https://birinci.test/yeni", "about:blank", ""):
            remember(self.project, url)
        self.assertEqual(list(addresses(self.project).items()), [("birinci.test", "https://birinci.test/yeni"), ("ikinci.test:8080", SECOND)])
        self.assertEqual((site_of("http://[bozuk"), site_of("file:///a.html"), addresses(None)), ("", "", {}))

    def test_current_site_follows_the_steps_above(self):
        steps = [opens(FIRST), new_step("object.click", "a"), opens(SECOND), new_step("object.click", "yok"), new_step("object.click", "b")]
        objects = {"b": "https://ucuncu.test/"}
        self.assertEqual([current_site(steps, row, objects) for row in range(5)],
                         ["birinci.test", "birinci.test", "ikinci.test:8080", "ikinci.test:8080", "ucuncu.test"])

    def test_new_recording_replaces_a_moved_draft_in_one_undo(self):
        draft = Draft([opens(FIRST)])
        draft.begin(afresh=True)
        draft.record([opens(SECOND)])
        draft.finish({0: 0}, 0)
        self.assertEqual([step["params"]["url"] for step in draft.steps], [SECOND])
        draft.undo()
        self.assertEqual([step["params"]["url"] for step in draft.steps], [FIRST])


class SiteScreens(StudioCase):
    def setUp(self):
        super().setUp()
        self.page, self.inspector = self.studio.recording_page, self.studio.inspector

    def wait_for(self, callback):
        for _ in range(500):
            if callback():
                return
            QTest.qWait(20)
        self.fail(self.inspector.status.text())

    def test_each_project_keeps_its_own_address(self):
        remember(self.project, FIRST)
        self.studio.open_project(self.project.root)
        self.assertEqual((self.inspector.url.text(), self.page.address.text()), (FIRST, FIRST))
        with tempfile.TemporaryDirectory() as folder:
            other = Project.create(Path(folder) / "o", "Öteki")
            remember(other, SECOND)
            self.studio.open_project(other.root)
            self.assertEqual(self.page.address.text(), SECOND)
            self.studio.open_project(self.project.root)
            self.assertEqual(self.page.address.text(), FIRST)

    def test_recording_asks_when_there_is_no_address(self):
        self.inspector.start_at("")
        QTest.mouseClick(self.inspector.record_btn, Qt.MouseButton.LeftButton)
        self.assertIs(self.studio.pages.currentWidget(), self.page)
        self.assertIn("sitenin adresini", self.page.feedback.text())
        self.assertEqual(self.inspector.capture_after_open, "")

    def test_recording_starts_at_the_chosen_site(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("a", "b"):
                (Path(folder) / f"{name}.html").write_text(f"<title>{name}</title><button id={name}>{name}</button>", encoding="utf-8")
            servers = [ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=folder)) for _ in range(2)]
            for server in servers:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self.addCleanup(server.server_close)
                self.addCleanup(server.shutdown)
            one, two = (f"http://127.0.0.1:{server.server_port}/{name}.html" for server, name in zip(servers, "ab"))
            page, inspector = self.page, self.inspector
            remember(self.project, two)
            remember(self.project, one)
            self.studio.open_project(self.project.root)
            toggle = partial(QTest.mouseClick, inspector.record_btn, Qt.MouseButton.LeftButton)
            for wanted, count in ((one, 2), (two, 3)):
                if wanted == two:
                    QTest.mouseClick(page.address, Qt.MouseButton.LeftButton)
                    listed = page.address.offered.model()
                    self.assertEqual([listed.item(row).text() for row in range(listed.rowCount())], [one, two])
                    page.address.offered.activated.emit(two)
                    page.address.offered.popup().hide()
                self.assertEqual(page.address.text(), wanted)
                toggle()
                self.wait_for(lambda: page.recording)
                self.assertFalse(page.address.isEnabled())
                inspector.collect_recording([{"type": "click", "time": inspector.recording.started + 10, "index": 0, "token": wanted, "name": "x",
                                              "page_url": wanted, "locators": [{"kind": "css", "value": "button"}]}])
                toggle()
                self.wait_for(lambda: not page.recording and not inspector.mode and not inspector.pending)
            urls = [step["params"]["url"] for step in page.steps if step["action"] == "web.navigate"]
            self.assertEqual((urls, sum(step["action"] == "web.open" for step in page.steps)), ([one, two], 1))
            page.draft.transferred = True
            inspector.begin_afresh()
            page.refresh()
            self.assertEqual((inspector.record_btn.text(), page.address.text()), ("Yeni kayıt başlat", two))
            toggle()
            self.wait_for(lambda: page.recording)
            self.assertEqual(page.steps, [])
            toggle()
            self.wait_for(lambda: not page.recording and not inspector.mode)
            page.draft.steps = []

    def test_object_list_is_grouped_by_site(self):
        for key, url in (("a", FIRST), ("b", SECOND), ("c", SECOND + "x")):
            self.project.capture_object("web", key, {"kind": "id", "value": key}, {"name": f"Nesne {key}", "page_url": url})
        case = self.project.create_case("Bir")
        self.project.save(case, {**read_json(self.project.path(case)), "steps": [opens(SECOND), new_step("")]})
        self.studio.refresh_project()
        editor = self.studio.open_editor(case)
        editor.steps.grid.selectRow(1)
        panel = editor.panel
        panel.toggle_list()
        panel.catalog_box.hide()
        self.assertEqual([caption.text(0) for caption, _ in panel.captions], ["ikinci.test:8080", "birinci.test"])
        panel.search.setText("birinci")
        self.assertEqual([caption.isHidden() for caption, _ in panel.captions], [True, False])
        panel.toggle_list()
        QTest.keyClicks(panel.search, "nesne")
        first, second = panel.listed()[:2]
        self.assertIs(panel.list.currentItem(), first)
        QTest.keyClick(panel.search, Qt.Key.Key_Down)
        QTest.keyClick(panel.search, Qt.Key.Key_Return)
        self.assertEqual((panel.catalog_box.isVisible(), panel.choice.label), (False, second.text(0)))


if __name__ == "__main__":
    unittest.main()
