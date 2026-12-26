import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.browser.browser_targets import placement
from app.browser.web_catalog import display_name, page_label, short_key, short_text
from app.projects.project import Project, new_id, new_step
from automation.errors import AmbiguousTarget, MissingTarget
from automation.geometry import Region
from automation.run_profile import browser_config, merged
from automation.runner import Runner
from automation.runtime import Runtime
from automation.screen_text import ScreenText, folded, matches
from automation.steps import tidy_seconds
from automation.vision import Vision
from automation.web import Web

PAGE = """<!doctype html><title>Deneme</title><style>a,button{display:inline-block;padding:8px}</style>
<nav id="menu"><a href="/yeni">Yeni</a><a href="/yardim">Müşteri Hizmetleri</a></nav>
<button id="kapat" style="display:none" onclick="this.remove()">Kapat</button><output></output>"""


class WebReliability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = Web(headless=True, timeout=2, config={"highlight": True})
        cls.web.open("chrome")

    @classmethod
    def tearDownClass(cls):
        cls.web.close()

    def setUp(self):
        self.web.page.set_content(PAGE)

    def spec(self, position):
        return {"kind": "css", "value": f"#menu > a:nth-of-type({position})", "fragile": True, "expectedTag": "a",
                "expectedText": "Müşteri Hizmetleri", "expectedPath": "/yardim"}

    def test_a_moved_object_is_found_again(self):
        with patch.object(Web, "_matches_evidence", side_effect=lambda spec, locator: "Müşteri" in locator.inner_text()), \
                patch("automation.web._ALIKE", "els => els.flatMap((el, index) => el.innerText === 'Müşteri Hizmetleri' ? [index] : [])"):
            self.assertEqual(self.web.perform("read_text", [self.spec(1)], timeout=3), "Müşteri Hizmetleri")
        self.assertTrue(self.web.healed)

    def test_page_change_while_looking_is_not_an_error(self):
        from playwright.sync_api import Error
        real, calls = self.web._look, []

        def look(specs, timeout):
            calls.append(timeout)
            if len(calls) == 1:
                raise Error("Execution context was destroyed, most likely because of a navigation")
            return real(specs, timeout)

        with patch.object(self.web, "_look", look):
            self.assertEqual(self.web.perform("read_text", [{"kind": "css", "value": "#menu a >> nth=0"}], timeout=2), "Yeni")
        self.assertEqual(len(calls), 2)

    def test_optional_click(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(Path(folder) / "p", "p")
            runtime = Runtime(project, headless=True, web_session=self.web)
            target = {"engine": "web", "locator": {"kind": "id", "value": "kapat"}}
            self.assertFalse(runtime.operate("click_if_visible", target, seconds=.3))
            self.web.page.evaluate("() => document.getElementById('kapat').style.display = ''")
            self.assertTrue(runtime.operate("click_if_visible", target, seconds=1))
            self.assertEqual(self.web.page.locator("#kapat").count(), 0)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.project = Project.create(Path(self.folder.name) / "p", "p")

    def case(self, steps, **extra):
        name = new_id()
        relative = f"test_cases/{name}.json"
        self.project.save(relative, {"id": name, "name": "Deneme", "mode": "steps", "steps": steps, **extra})
        return relative

    def test_test_settings_win_over_the_set(self):
        self.assertEqual(merged({"window": "left", "zoom": 90}, {"window": "fullscreen"}, None), {"window": "fullscreen", "zoom": 90})
        config = browser_config({"size": "", "kept_profile": "", "profile_folder": "k"}, {"window": "right", "clean": False, "browser": "msedge"})
        self.assertEqual((config["size"], config["kept_profile"], config["chosen_browser"]), ("right", "k", "msedge"))
        for wrong in ({"window": "yan"}, {"retry": 9}, {"wait": True}, {"baska": 1}, []):
            with self.assertRaises(ValueError):
                merged(wrong)

    def test_half_of_the_screen(self):
        screens = [{"device": "D1", "number": 1, "primary": True, "work": [0, 0, 1920, 1040]}]
        with patch("app.browser.browser_targets.monitors", return_value=screens), patch.dict(os.environ, {"RPA_STUDIO_TEST_RIGHT_MONITOR": "0"}):
            self.assertEqual(placement({"size": "left"})["window_bounds"], [0, 0, 960, 1040])
            self.assertEqual(placement({"size": "right"})["window_bounds"], [960, 0, 960, 1040])

    def test_interrupted_test_starts_again_but_a_real_failure_does_not(self):
        calls = []

        def action(runtime, name, *_):
            calls.append(name)
            if name == "runtime.log" and calls.count(name) == 1:
                raise MissingTarget("Missing web target: x")
            return None

        relative = self.case([new_step("runtime.log", params={"message": "a"})], run={"retry": 1, "wait": 3})
        with patch.object(Runtime, "action", action):
            report, _ = Runner(self.project, headless=True).run(cases=[relative])
        self.assertEqual((report["status"], len(report["cases"]), len(report["cases"][0]["tried"])), ("PASS", 1, 1))
        relative = self.case([new_step("assert.equal", params={"expected": "1", "actual": "2"})], run={"retry": 2})
        report, _ = Runner(self.project, headless=True).run(cases=[relative])
        self.assertEqual(report["status"], "FAIL")
        self.assertNotIn("tried", report["cases"][0])

    def test_settings_of_one_test_do_not_reach_the_next(self):
        seen = []
        first = self.case([new_step("runtime.log", params={"message": "a"})], run={"wait": 3, "on_failure": "continue"})
        second = self.case([new_step("runtime.log", params={"message": "b"})])
        runner = Runner(self.project, headless=True)
        with patch.object(Runtime, "action", lambda runtime, *_: seen.append((runtime.timeout, runner.options.get("on_failure")))):
            runner.run(cases=[first, second])
        self.assertEqual(seen, [(3.0, "continue"), (10.0, None)])


class TextTests(unittest.TestCase):
    LINES = [[("Sepete", (10, 10, 40, 12)), ("Ekle", (54, 10, 20, 12))], [("ekle", (10, 40, 20, 12))]]

    def test_words_are_matched_as_people_read_them(self):
        self.assertEqual(folded("  İPTAL  Işık "), "iptal işik")
        self.assertEqual(matches(self.LINES, "sepete ekle"), [(10, 10, 64, 12)])
        self.assertEqual(len(matches(self.LINES, "ekle")), 2)
        self.assertEqual((matches(self.LINES, "yok"), matches(self.LINES, " ")), ([], []))

    def test_text_click_refuses_two_places(self):
        vision = Vision(None)
        with patch.object(vision, "text_lines", return_value=(self.LINES, Region(100, 200, 300, 300))):
            self.assertEqual(vision.perform("find_text", None, value="sepete").x, 110)
            with self.assertRaises(AmbiguousTarget):
                vision.perform("click_text", None, value="ekle")
            with self.assertRaises(MissingTarget):
                vision.perform("wait_text", None, value="yok")

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_windows_reads_a_picture(self):
        import cv2
        import numpy as np
        picture = np.full((90, 420, 3), 255, np.uint8)
        cv2.putText(picture, "Load report", (20, 58), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2, cv2.LINE_AA)
        reader = ScreenText()
        self.addCleanup(reader.close)
        with patch.dict(os.environ, {"RPA_TESSERACT": ""}):
            self.assertEqual(len(matches(reader.lines(picture), "load report")), 1)


class NameTests(unittest.TestCase):
    def test_names_stay_short_and_readable(self):
        self.assertEqual(short_text("sobe_d_b_ms_6-carousel-viewport"), "Sobe carousel viewport")
        self.assertEqual([short_text(name) for name in ("t-shirt", "Wi-Fi", "Müşteri Hizmetleri")], ["t-shirt", "Wi-Fi", "Müşteri Hizmetleri"])
        self.assertLessEqual(len(short_key(display_name({"name": "Bütün kategorilerdeki en çok satan ürünler"}), "nesne")), 24)
        self.assertEqual(page_label("https://x.com/Oyuncak-ve-Oyun/b/?node=1&ref_=nav"), "Oyuncak ve Oyun")

    def test_waits_are_rounded(self):
        self.assertEqual([tidy_seconds(value) % .25 for value in (.31, 1.87, 4.13)], [0, 0, 0])


if __name__ == "__main__":
    unittest.main()
