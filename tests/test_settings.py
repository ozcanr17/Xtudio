import functools
import http.server
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()
os.environ.setdefault("RPA_STUDIO_TEST_RIGHT_MONITOR", "1")

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.browser import browser_session
from app.browser import browser_targets
from app.projects.demo import create_demo
from app.browser.inspector_backend import InspectorWorker
from app.projects.project import Project, new_step, read_json
from automation.errors import AutomationError
from automation.inspection import WebInspector
from automation.runner import Runner
from automation.web import Web

PAGE = """<title>Ayar</title><a id="dosya" href="veri.txt" download>İndir</a>
<button id="sor" onclick="this.dataset.cevap = confirm('Silinsin mi?')">Sil</button>
<button id="uzak" style="position:absolute;top:4000px">Uzaktaki</button><button id="sakli" hidden>Saklı</button>
<dialog open aria-label="Pencere"><button id="ic">Penceredeki</button></dialog>
<iframe title="Gömülü" srcdoc="<button id='cerceve'>Çerçevedeki</button>"></iframe>"""
MONITORS = [{"device": "D1", "number": 1, "primary": False, "work": [1920, 0, 1920, 1040]},
            {"device": "D2", "number": 2, "primary": True, "work": [0, 0, 1920, 1040]}]
PERMISSIONS = """async () => [Notification.permission,
    (await navigator.permissions.query({name: 'geolocation'})).state]"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *arguments):
        pass


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.root = Path(cls.folder.name)
        site = cls.root / "site"
        site.mkdir()
        (site / "sayfa.html").write_text('<meta charset="utf-8">' + PAGE, encoding="utf-8")
        (site / "veri.txt").write_text("veri", encoding="utf-8")
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(site)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/sayfa.html"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.folder.cleanup()

    def open(self, **config):
        web = Web(headless=True, timeout=5, config={"quiet_prompts": True, **config})
        self.addCleanup(web.close)
        web.open("chrome")
        web.navigate(self.url)
        return web

    def test_dialogs_and_permissions_follow_the_choice(self):
        for dialogs, permissions, answer, state in (("accept", "allow", "true", "granted"), ("dismiss", "deny", "false", "denied"),
                                                    ("ask", "ask", "false", "denied")):
            with self.subTest(dialogs):
                web = self.open(dialogs=dialogs, permissions=permissions)
                web.active().click("#sor")
                self.assertEqual(web.active().get_attribute("#sor", "data-cevap"), answer)
                self.assertEqual(web.active().evaluate(PERMISSIONS), [state, state])
                web.close()

    def test_downloads_are_saved_without_overwriting_or_blocked(self):
        folder = self.root / "inen"
        web = self.open(downloads="project", download_folder=str(folder))
        for _ in range(2):
            web.perform("click", [{"kind": "css", "value": "#dosya"}], timeout=5)
        web.finish_downloads()
        web.close()
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["veri (2).txt", "veri.txt"])
        self.assertEqual((folder / "veri (2).txt").read_text(encoding="utf-8"), "veri")
        blocked = self.root / "engelli"
        web = self.open(downloads="block", download_folder=str(blocked))
        web.active().click("#dosya")
        web.active().wait_for_timeout(300)
        self.assertFalse(blocked.exists())
        with self.assertRaisesRegex(AutomationError, "Ayarlar"):
            web.perform("download", [{"kind": "css", "value": "#dosya"}], timeout=2, value=str(self.root / "x.txt"))

    def test_kept_session_remembers_and_clean_session_forgets(self):
        write = "() => localStorage.setItem('giris', 'var')"
        read = "() => localStorage.getItem('giris')"
        kept = {"kept_profile": str(self.root / "profil")}
        for config, expected in ((kept, "var"), ({}, None)):
            web = self.open(**config)
            web.active().evaluate(write)
            web.close()
            web = self.open(**config)
            self.assertEqual(web.active().evaluate(read), expected)
            web.close()

    def test_scan_scope_and_phone_size(self):
        web = self.open(size="390x844")
        self.assertEqual(web.active().evaluate("() => [screen.width, screen.height]"), [390, 844])
        web.close()
        worker = InspectorWorker()
        worker.web = WebInspector(Web(headless=True, timeout=5))
        self.addCleanup(worker.process, "shutdown", None)
        worker.web.open(self.url)
        worker.web.web.active().frame_locator("iframe").locator("#cerceve").wait_for()

        def names(**options):
            found = worker.process("scan", {"engine": "web", "details": False, **options})["entries"]
            return {entry["name"] for entry in found if entry.get("present")}

        everything = {"İndir", "Sil", "Uzaktaki", "Pencere", "Penceredeki", "Çerçevedeki"}
        self.assertEqual(names(), everything)
        self.assertEqual(names(view_only=True), everything - {"Uzaktaki"})
        self.assertEqual(names(frames=False), everything - {"Çerçevedeki"})
        self.assertEqual(names(dialogs=False), everything - {"Pencere", "Penceredeki"})
        self.assertEqual(names(include_hidden=True), everything | {"Saklı"})

    def test_runner_and_replay_receive_the_session(self):
        project = Project.create(self.root / "proje", "Ayar")
        relative = project.create_case("İndirme")
        steps = [new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": self.url}),
                 new_step("object.click", {"engine": "web", "locator": {"kind": "css", "value": "#dosya"}})]
        project.save(relative, {**read_json(project.path(relative)), "steps": steps})
        session = {"downloads": "project", "download_folder": str(project.root / "downloads"), "size": "1440x900"}
        with patch.dict(os.environ, {"RPA_STUDIO_WEB_SESSION": json.dumps(session)}):
            report, _ = Runner(project, headless=True).run(cases=[relative])
        self.assertEqual(report["status"], "PASS", report)
        self.assertTrue((project.root / "downloads/veri.txt").is_file())
        worker = InspectorWorker()
        self.addCleanup(worker.process, "shutdown", None)
        with patch.dict(os.environ, {"RPA_STUDIO_TEST_HEADLESS": "1"}):
            worker.process("replay_begin", {"project": "", "browser": "chrome", "session": {"dialogs": "accept", "size": "390x844"}})
            web = worker.replay_runtime.web
            web.navigate(self.url)
            web.active().click("#sor")
            self.assertEqual(web.active().get_attribute("#sor", "data-cevap"), "true")
            self.assertEqual(web.active().evaluate("() => screen.width"), 390)


class PreferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setApplicationName("Studio Test")
        cls.app.setOrganizationName("Xtudio Tests")
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.config.name)

    @classmethod
    def tearDownClass(cls):
        cls.config.cleanup()

    def studio(self):
        from app.ui.shell.studio import Studio

        QSettings().clear()
        studio = Studio()
        self.addCleanup(studio.close)
        studio.show()
        return studio

    def test_old_screen_settings_are_carried_over(self):
        settings = QSettings(str(Path(self.config.name) / "eski.ini"), QSettings.Format.IniFormat)
        settings.setValue("web_right_monitor", True)
        settings.setValue("web_maximized", True)
        with patch.object(browser_targets, "monitors", return_value=MONITORS):
            self.assertEqual(browser_session.screen(settings), "D1")
            self.assertEqual(browser_session.size(settings), "maximized")
            settings.setValue("web_screen", "")
            self.assertEqual(browser_session.screen(settings), "")

    def test_browser_is_placed_on_the_chosen_screen(self):
        with patch.object(browser_targets, "monitors", return_value=MONITORS), patch.dict(os.environ):
            os.environ.pop("RPA_STUDIO_TEST_RIGHT_MONITOR", None)
            self.assertEqual(browser_targets.placement({"screen": "D1", "size": "1440x900"})["window_bounds"], [1930, 10, 1440, 900])
            self.assertEqual(browser_targets.placement({"screen": "", "size": "390x844"})["window_bounds"], [10, 10, 390, 844])
            self.assertIsNone(browser_targets.placement({"screen": "", "size": ""})["window_bounds"])
            self.assertIsNone(browser_targets.placement({"screen": "yok", "size": ""})["window_bounds"])
            os.environ["RPA_STUDIO_TEST_RIGHT_MONITOR"] = "1"
            self.assertEqual(browser_targets.placement({"screen": "D2"})["window_bounds"][0], 1930)

    def test_every_setting_reaches_the_browser(self):
        studio = self.studio()

        def change():
            dialog = studio.settings_page
            for key, value in (("web_dialogs", "accept"), ("web_permissions", "allow"), ("web_downloads", "block"), ("web_scan_area", "view")):
                dialog.choices[key].setCurrentIndex(dialog.choices[key].findData(value))
            for key in ("web_clean_session", "web_scan_frames", "web_scan_dialogs", "web_scan_hidden"):
                dialog.flags[key].click()
            dialog.size_choice.setCurrentIndex(dialog.size_choice.findData("1920x1080"))
            dialog.startup.setText("http://127.0.0.1:9/")
            dialog.save()

        studio.open_settings()
        change()
        inspector = studio.inspector
        self.assertEqual(inspector.scan_options(), {"details": False, "include_hidden": True, "frames": False,
                                                    "dialogs": False, "view_only": True})
        self.assertTrue(inspector.hidden_items.isChecked())
        sent = []
        with patch.object(inspector, "send", lambda command, payload=None: sent.append((command, payload))):
            inspector.open_browser()
        session = dict(sent)["web_open"]["session"]
        self.assertEqual([session[key] for key in ("dialogs", "permissions", "downloads", "size")],
                         ["accept", "allow", "block", "1920x1080"])
        self.assertTrue(session["kept_profile"].endswith("test"))
        self.assertEqual(dict(sent)["web_open"]["url"], "http://127.0.0.1:9/")

    def test_wrong_address_is_explained_and_local_session_disables_fields(self):
        studio = self.studio()

        def check():
            dialog = studio.settings_page
            dialog.show_section("Tarayıcı")
            self.assertFalse(dialog.endpoint.isVisible() or dialog.running_row.isVisible())
            self.assertTrue(dialog.own_help.isVisible())
            dialog.connection.setCurrentIndex(dialog.connection.findData("running"))
            self.assertTrue(dialog.running_help.isVisible() and dialog.browser.isEnabled())
            for answer, said in ((AutomationError("izin yok"), "izin yok"), (["ws://127.0.0.1:1/x"], "bağlandı")):
                with patch("automation.browser_host.user_endpoint", side_effect=answer):
                    dialog.link()
                    self.assertFalse(dialog.link_btn.isEnabled())
                    for _ in range(100):
                        if dialog.link_btn.isEnabled():
                            break
                        QTest.qWait(20)
                self.assertIn(said, dialog.running_state.text())
            dialog.connection.setCurrentIndex(dialog.connection.findData("address"))
            dialog.endpoint.setText("http://example.com:9222")
            self.assertFalse(dialog.screen_choice.isEnabled() or dialog.screen_choice.isEnabled() or dialog.choices["web_downloads"].isEnabled())
            dialog.show_section("Tarayıcı")
            self.assertTrue(dialog.local[0][0].isVisible() and dialog.choices["web_dialogs"].isEnabled())
            dialog.save()
            self.assertTrue(dialog.isVisible())
            self.assertIn("bu bilgisayardaki", dialog.feedback.text())
            dialog.connection.setCurrentIndex(dialog.connection.findData("own"))
            dialog.endpoint.clear()
            self.assertTrue(dialog.screen_choice.isEnabled())
            dialog.flags["web_open_on_project"].setChecked(True)
            dialog.save()
            self.assertIn("adresini yaz", dialog.feedback.text())
            self.assertTrue(dialog.dirty)
            with patch("app.ui.shell.studio.unsaved", return_value=None) as asked:
                dialog.leave()
            asked.assert_called_once()
            self.assertIs(studio.settings_page, dialog)
            dialog.cancel_btn.click()
            self.assertIsNone(studio.settings_page)

        studio.open_settings()
        check()
        self.assertFalse(studio.settings.contains("web_endpoint"))

    def test_an_old_browser_shows_no_link_buttons(self):
        from app.ui.pages.browser_preferences import StudioPreferences

        studio = self.studio()
        for found, offered in ((130, False), (150, True)):
            with self.subTest(found), patch("automation.browser_host.version", return_value=found):
                page = StudioPreferences(studio, "Tarayıcı")
                self.assertEqual([control.isHidden() for control in (page.copy_btn, page.link_btn)], [not offered] * 2)
                self.assertEqual("en az 144" in page.running_help.text(), not offered)
                page.deleteLater()

    def test_page_opens_with_the_project_only_when_asked(self):
        studio = self.studio()
        opened = []
        with patch.object(studio.inspector, "open_browser", lambda: opened.append(studio.inspector.url.text())):
            for index, wanted in enumerate((False, True)):
                studio.settings.setValue("web_startup", "https://example.test/")
                studio.settings.setValue("web_open_on_project", wanted)
                studio.inspector.apply_browser_preferences(update_url=True)
                studio.open_project(create_demo(Path(self.config.name) / f"p{index}").root)
                self.assertEqual(len(opened), index)
        self.assertEqual(opened, ["https://example.test/"])


if __name__ == "__main__":
    unittest.main()
