import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare

prepare()

from app.browser.browser_targets import browsers
from app.browser.web_recording import BrowserRecording
from app.projects.project import Project, new_step
from automation import browser_host
from automation.errors import AutomationError
from automation.inspection import WebInspector
from automation.runtime import Runtime
from automation.web import Web

PAGE = "<title>{0}</title><button id=b onclick=\"document.title='basildi'\">Bas</button>"


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class OpenBrowserTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.open = self.root / "open"
        for name in ("a", "b"):
            (self.root / f"{name}.html").write_text(PAGE.format(name), encoding="utf-8")
        self.addCleanup(self.shut)

    def url(self, name):
        return (self.root / f"{name}.html").as_uri()

    def web(self, **config):
        return Web(headless=True, timeout=3, config={"keep_open": str(self.open), **config})

    def quit(self, endpoint):
        web = Web(headless=True, timeout=3)
        web.open(endpoint=endpoint)
        web.browser.new_browser_cdp_session().send("Browser.close")
        time.sleep(.5)
        web.close()

    def shut(self):
        web = self.web()
        if web.resume():
            web.close()

    def test_next_run_goes_on_in_the_page_that_was_left_open(self):
        first = self.web()
        self.addCleanup(first.release)
        first.open()
        first.navigate(self.url("a"))
        first.active().click("#b")
        first.release()
        self.assertTrue(browser_host.running(self.open))
        second = self.web()
        self.assertEqual(second.active().title(), "basildi")
        second.release()
        third = self.web()
        third.open()
        self.assertEqual([page.url for page in third.pages], ["about:blank"])
        third.close()
        self.assertEqual(browser_host.running(self.open), {})
        with self.assertRaises(AutomationError):
            self.web().active()

    def test_a_browser_that_only_opens_private_windows_works(self):
        for choice in ("deny", "allow", "ask"):
            with self.subTest(choice), patch.object(browser_host, "ARGUMENTS", (*browser_host.ARGUMENTS, "--incognito")):
                web = self.web(permissions=choice)
                self.addCleanup(web.release)
                web.open()
                web.navigate(self.url("a"))
                web.active().click("#b")
                self.assertEqual(web.active().title(), "basildi")
                web.close()

    def test_only_the_close_step_closes_a_kept_browser(self):
        project = Project.create(self.root / "proje", "Proje")
        for steps, stays in (([new_step("web.open"), new_step("web.navigate", params={"url": self.url("a")})], True),
                             ([new_step("web.close")], False)):
            runtime = Runtime(project, web_session=self.web())
            runtime._engines["web"] = runtime.web
            runtime.web.resume()
            for step in steps:
                runtime.action(step["action"], "", step["params"])
            runtime.web.release()
            self.assertEqual(bool(browser_host.running(self.open)), stays)

    def test_own_browser_is_used_without_touching_or_closing_its_pages(self):
        profile = self.root / "benim"
        endpoint = browser_host.launch("chrome", profile, ["--headless=new"])
        mine = Web(headless=True, timeout=3)
        mine.open(endpoint=endpoint)
        self.addCleanup(self.quit, endpoint)
        mine.navigate(self.url("a"))
        mine.close()
        with patch("automation.browser_host.user_folder", return_value=profile):
            self.assertEqual(browser_host.open_address("chrome"), endpoint)
        guest = Web(headless=True, timeout=3)
        guest.open(endpoint=endpoint)
        guest.navigate(self.url("b"))
        self.assertEqual((len(guest.pages), len(guest.context.pages)), (1, 2))
        guest.close()
        again = Web(headless=True, timeout=3)
        again.open(endpoint=endpoint)
        again.navigate(self.url("a"))
        self.assertEqual((again.active().title(), len(again.context.pages)), ("a", 2))
        again.close()

    def guest(self, endpoint, one_tab):
        web = Web(headless=True, timeout=3, config={"open_folder": str(self.open), "one_tab": one_tab})
        web.open(endpoint=endpoint)
        return web

    def test_runs_stay_in_the_same_tab_only_when_asked(self):
        endpoint = browser_host.launch("chrome", self.root / "benim", ["--headless=new"])
        self.addCleanup(self.quit, endpoint)
        mine = Web(headless=True, timeout=3)
        mine.open(endpoint=endpoint)
        mine.active().goto("data:text/html,<title>benim</title>")
        mine.close()
        for one_tab, wanted in ((True, 2), (True, 2), (False, 3)):
            web = self.guest(endpoint, one_tab)
            web.navigate(self.url("a"))
            web.navigate(self.url("b"))
            self.assertEqual((web.active().title(), len(web.context.pages)), ("b", wanted))
            self.assertIn("benim", [page.title() for page in web.context.pages])
            web.close()

    def test_window_zoom_and_closed_tab_are_recorded(self):
        web = Web(headless=True, timeout=3)
        inspector = WebInspector(web)
        self.addCleanup(inspector.close)
        inspector.open(self.url("a"))
        inspector.mode("record")
        page = web.active()
        with patch.object(inspector, "_window_shape", return_value=("maximized", (0, 0))):
            events = inspector.poll()
        self.assertEqual([(entry["type"], entry.get("state")) for entry in events], [("window", "maximized")])
        inspector.shape = inspector._window_shape()
        inspector.zooms[page] = inspector._density(page) / 1.25
        events = inspector.poll()
        self.assertEqual([(entry["type"], entry.get("percent")) for entry in events], [("zoom", 125)])
        other = web.context.new_page()
        other.goto(self.url("b"))
        inspector.poll()
        other.close()
        self.assertIn("tab_closed", [entry["type"] for entry in inspector.poll()])


class BrowserEventTests(unittest.TestCase):
    def actions(self, *events, closed=False):
        recording = BrowserRecording("chrome", "https://a.test/", 1000, 0)
        recording.append([{"index": 0, "time": 1000 + number * 10, **event} for number, event in enumerate(events)])
        if closed:
            recording.without_closing()
        return [(step["action"], step["params"]) for step in recording.steps()][2:]

    def test_browser_events_become_steps(self):
        self.assertEqual(self.actions({"type": "window", "state": "maximized"}, {"type": "zoom", "percent": 125}),
                         [("web.window", {"state": "maximized"}), ("web.zoom", {"percent": 125})])
        steps = self.actions({"type": "tab", "index": 1, "url": "https://b.test/"}, {"type": "tab_closed", "index": 1},
                             {"type": "scroll_page", "index": 0, "point": [0, 5], "page_url": "https://a.test/"})
        self.assertEqual([name for name, _ in steps], ["web.recorded_page", "web.tab", "web.recorded_page", "web.scroll_to"])
        self.assertEqual(steps[2][1]["index"], 0)

    def test_closing_the_whole_browser_ends_with_a_closing_step(self):
        self.assertEqual(self.actions({"type": "tab_closed", "index": 0}, closed=True), [])
        steps = self.actions({"type": "zoom", "percent": 125}, {"type": "tab_closed", "index": 0}, closed=True)
        self.assertEqual([name for name, _ in steps], ["web.zoom", "web.close"])

    def test_tab_closed_by_the_site_is_not_repeated(self):
        steps = self.actions({"type": "tab", "index": 1, "url": "https://b.test/"},
                             {"type": "click", "index": 1, "locators": [{"kind": "css", "value": "#k"}], "token": 1},
                             {"type": "tab_closed", "index": 1})
        self.assertNotIn("web.tab", [name for name, _ in steps])


if __name__ == "__main__":
    unittest.main()
