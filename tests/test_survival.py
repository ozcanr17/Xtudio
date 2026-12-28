import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.browser.browser_targets import browsers
from app.projects.project import Project, new_step
from automation import browser_host
from automation.errors import unmet
from automation.messages import describe, explain
from automation.runner import Runner
from automation.survival import needs_browser, pointless, worth_going_on
from automation.web import Web

PAGE = "<title>{0}</title><button id=b onclick=\"document.title='basildi'\">Bas</button>"
BUTTON = {"engine": "web", "locator": {"kind": "css", "value": "#b"}}


class SurvivalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = Project.create(self.root / "proje", "Proje")
        (self.root / "a.html").write_text(PAGE.format("a"), encoding="utf-8")

    def case(self, steps, **data):
        relative = self.project.create_case("Kapanan")
        self.project.save(relative, {**self.project.lookup("test_cases", relative)[1], "steps": steps, **data})
        return relative

    def test_which_steps_are_pointless_without_a_browser(self):
        click, wait = new_step("object.click", BUTTON), new_step("runtime.wait", params={"seconds": 5})
        note, image = new_step("runtime.log", params={"message": "x"}), new_step("vision.click", "images.logo")
        window = new_step("windows.window", "Hesap", {"operation": "focus"})
        self.assertEqual([needs_browser(self.project, step, [step]) for step in (click, note, image, window)], [True, False, True, False])
        self.assertFalse(needs_browser(self.project, image, [image, window]))
        self.assertEqual([pointless(self.project, wait, steps) for steps in ([wait], [wait, click, note], [wait, note, click])], [True, True, False])
        self.assertFalse(worth_going_on(self.project, [click, wait, click], [wait, click]))
        self.assertTrue(worth_going_on(self.project, [click, note], [note]))
        self.assertTrue(worth_going_on(self.project, [click], [new_step("web.open")]))

    def closing(self, steps):
        real, clicks = Web.perform, []

        def perform(web, name, *arguments, **options):
            clicks.append(name)
            if len(clicks) == 1:
                web.browser.new_browser_cdp_session().send("Browser.close")
            return real(web, name, *arguments, **options)

        start = [new_step("web.open"), new_step("web.navigate", params={"url": (self.root / "a.html").as_uri()})]
        case = self.case([*start, *steps], failure_policy="continue")
        with patch.object(Web, "perform", perform):
            began = time.monotonic()
            report, _ = Runner(self.project, headless=True).run(cases=[case])
        return report["cases"][0], time.monotonic() - began

    def test_a_closed_browser_skips_what_needs_it_and_goes_on_with_the_rest(self):
        found, took = self.closing([new_step("object.click", BUTTON), new_step("runtime.wait", params={"seconds": 30}), new_step("object.click", BUTTON),
                                    new_step("runtime.log", params={"message": "sonra"}), new_step("object.click", BUTTON)])
        self.assertEqual([step["status"] for step in found["steps"]], ["PASS", "PASS", "ERROR", "SKIP", "SKIP", "PASS", "SKIP"])
        self.assertEqual((found["status"], explain(found["message"])), ("ERROR", "Tarayıcı kapandı, adım bu yüzden çalışamadı."))
        self.assertLess(took, 25)

    def test_nothing_is_left_to_do_when_only_browser_steps_remain(self):
        found, _ = self.closing([new_step("object.click", BUTTON), new_step("runtime.wait", params={"seconds": 30}), new_step("object.click", BUTTON)])
        self.assertEqual([step["status"] for step in found["steps"]], ["PASS", "PASS", "ERROR"])
        self.assertEqual(len(found["remaining"]), 2)

    def test_the_browser_can_be_opened_again(self):
        found, _ = self.closing([new_step("object.click", BUTTON), new_step("web.open"), new_step("web.navigate", params={"url": (self.root / "a.html").as_uri()}),
                                 new_step("object.click", BUTTON)])
        self.assertEqual([step["status"] for step in found["steps"]], ["PASS", "PASS", "ERROR", "PASS", "PASS", "PASS"])

    def test_missing_image_is_told_plainly(self):
        said = describe(unmet("assert.image", True, False, "images.logo"))
        self.assertEqual((said.cause, said.advice), ("Aranan görsel ekranda bulunamadı.", ()))
        self.assertIn("görünmemesi", explain(unmet("assert.image", False, True, "images.logo")))
        self.assertEqual(unmet("assert.equal", "a", "b"), "")
        self.assertEqual(describe("Beklenen: Evet. Bulunan: Hayır.").advice, ())

    def test_order_and_size_of_the_tests_are_told(self):
        events, notes = [], [new_step("runtime.log", params={"message": "a"})] * 2
        cases = [self.case(notes), self.case(notes)]
        Runner(self.project, headless=True, emit=events.append).run(cases=cases)
        self.assertEqual([(event["order"], event["total"], event["size"]) for event in events if event["type"] == "case_start"], [(1, 2, 2), (2, 2, 2)])


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class RelayTests(unittest.TestCase):
    def test_every_run_uses_the_one_allowed_connection(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        profile, opened = root / "benim", str(root / "open")
        address = browser_host.launch("chrome", profile, ["--headless=new"])
        self.addCleanup(self.shut, address)
        with patch("automation.browser_host.user_folder", return_value=profile), patch.dict(os.environ, {browser_host.OWNER: str(os.getpid())}):
            endpoint = browser_host.user_endpoint("chrome", opened)
            self.assertEqual(browser_host.user_endpoint("chrome", opened), endpoint)
        self.assertNotEqual(endpoint, address)
        code = f"""import sys; sys.path[:0] = ['.']
from app.bootstrap import prepare; prepare()
from automation.web import Web
web = Web(timeout=3); web.open(endpoint={endpoint!r}); web.navigate('data:text/html,<title>b</title>'); print(web.active().title(), len(web.context.pages)); web.close()"""
        mine = Web(timeout=3)
        mine.open(endpoint=endpoint)
        self.addCleanup(mine.close)
        mine.navigate("data:text/html,<title>a</title>")
        for _ in range(2):
            done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=40)
            self.assertEqual(done.stdout.split(), ["b", "2"], done.stderr)
        self.assertEqual(mine.active().title(), "a")

    @staticmethod
    def shut(address):
        web = Web(timeout=3)
        web.open(endpoint=address)
        web.browser.new_browser_cdp_session().send("Browser.close")
        time.sleep(.5)
        web.close()

    def test_a_browser_that_is_not_allowed_is_explained(self):
        with tempfile.TemporaryDirectory() as folder, patch("automation.browser_host.user_folder", return_value=Path(folder)):
            with self.assertRaisesRegex(Exception, "uzaktan hata ayıklamaya izin ver"):
                browser_host.user_endpoint("chrome", str(Path(folder) / "open"))

    def test_an_old_browser_is_told_apart_from_a_refusal(self):
        with tempfile.TemporaryDirectory() as folder, patch("automation.browser_host.user_folder", return_value=Path(folder)):
            for found, told in ((143, "sürümün 143.*en az 144"), (144, "izin ver"), (0, "izin ver")):
                with self.subTest(found), patch("automation.browser_host.version", return_value=found), self.assertRaisesRegex(Exception, told):
                    browser_host.user_endpoint("chrome", str(Path(folder) / "open"))


if __name__ == "__main__":
    unittest.main()
