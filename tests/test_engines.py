import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

from app.bootstrap import ROOT
from app.projects.demo import create_demo
from app.projects.project import new_step, read_json
from automation.errors import AmbiguousTarget, AutomationError, MissingTarget
from automation.geometry import Region, to_physical
from automation.inspection import WebInspector
from automation.runner import Runner
from automation.vision import Pattern, Vision, locate_all, write_image
from automation.web import Web

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None


@unittest.skipUnless(cv2 is not None, "OpenCV development wheel is unavailable")
class VisionTests(unittest.TestCase):
    def sample(self):
        template = np.zeros((40, 52, 3), dtype=np.uint8)
        template[:, :] = (70, 140, 80)
        cv2.circle(template, (19, 21), 12, (200, 20, 245), -1)
        cv2.line(template, (8, 31), (46, 10), (230, 230, 235), 3)
        return template

    def test_negative_coordinates_and_dpi(self):
        self.assertEqual(to_physical([8, 6, 20, 10], origin=(-1920, 0), factor=1.5),
                         Region(-1908, 9, 30, 15))
        self.assertEqual(Region(-30, 1, 60, 30).intersect(Region(-10, 0, 12, 10)),
                         Region(-10, 1, 12, 9))

    def test_multiple_matches_scale_and_brightness(self):
        template = self.sample()
        scaled = cv2.resize(template, (65, 50), interpolation=cv2.INTER_CUBIC)
        scene = np.full((150, 240, 3), 25, dtype=np.uint8)
        scene[20:70, 35:100] = cv2.convertScaleAbs(scaled, alpha=.85, beta=12)
        scene[85:125, 155:207] = template
        values = locate_all(scene, template, pattern=Pattern("dummy", .86, (1., 1.25)),
                            origin=(-90, -30))
        self.assertTrue(any(hit.scale == 1.25 and math.dist(hit.point, (-23, 15)) < 5 for hit in values))
        self.assertIn(Region(65, 55, 52, 40), [hit.region for hit in values])

    def test_temporal_video_matching_with_movement_and_compression(self):
        with tempfile.TemporaryDirectory() as folder:
            from app.projects.project import Project
            project = Project.create(folder, "Visual")
            template = self.sample()
            write_image(project.path("images/template.png"), template)
            target = project.path("resources/test_data/moving.avi")
            writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*"MJPG"), 12, (176, 120))
            self.assertTrue(writer.isOpened())
            try:
                for index in range(7):
                    scene = np.full((120, 176, 3), 28 + index, dtype=np.uint8)
                    x = 31 + index * 2
                    scene[44:84, x:x + 52] = template
                    rng = np.random.default_rng(index)
                    scene = np.clip(scene.astype(np.int16) + rng.integers(-4, 5, size=scene.shape),
                                    0, 255).astype(np.uint8)
                    writer.write(scene)
            finally:
                writer.release()
            vision = Vision(project)
            match = vision.video_find(Pattern("images/template.png", .72, strategy="edge", ambiguity="best"),
                                     source="resources/test_data/moving.avi", frames=3, movement=12,
                                     timeout=5)
            self.assertLess(math.dist(match.point, (62, 64)), 7)
            with self.assertRaises(MissingTarget):
                vision.video_find("images/template.png", source="resources/test_data/moving.avi",
                                  frames=20, movement=8, timeout=3)


@unittest.skipUnless((Path(os.environ.get("ProgramFiles", "C:/Program Files")) /
                      "Google/Chrome/Application/chrome.exe").is_file(), "Installed Chrome is unavailable")
class WebIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.web = Web(headless=True, timeout=4)
        self.web.open()
        self.addCleanup(self.web.close)
        self.web.navigate((ROOT / "examples/demo_web_app/index.html").as_uri() + "#dashboard")
        self.inspector = WebInspector(self.web)

    def test_scan_pick_live_dynamic_and_ambiguous(self):
        initial = self.inspector.scan()
        by_id = {row.get("attributes", {}).get("data-testid"): row for row in initial}
        self.assertIn("shadow-action", by_id)
        self.assertIn("frame-note", by_id)
        self.assertTrue(by_id["frame-note"]["locators"][0]["frames"])
        self.inspector.mode("pick")
        self.web.active().get_by_test_id("apply").click()
        captured = self.inspector.poll()
        self.assertEqual(captured[0]["type"], "pick")
        self.assertEqual(captured[0]["locators"][0]["value"], "apply")
        page = self.web.active()
        frames = lambda: page.evaluate("() => [...document.querySelectorAll('[data-xtudio-outline]')].map(item => item.dataset.xtudioOutline)")
        self.assertEqual(frames(), [])
        page.evaluate("""() => {
            document.body.insertAdjacentHTML('beforeend', '<dialog id=box aria-label=Kutu><button id=one>Bir</button><a id=two href=#two>İki</a></dialog>');
            document.getElementById('box').showModal();
            globalThis.presses = [];
            for (const type of ['pointerdown','mousedown','click'])
                document.getElementById('one').addEventListener(type, event => presses.push(type));
        }""")
        self.inspector.mode("collect")
        page.locator("#one").hover()
        self.assertEqual(frames(), ["group", "object"])
        page.locator("#one").click()
        self.assertIn("added", frames())
        page.locator("#two").click()
        self.assertEqual([item["name"] for item in self.inspector.poll()], ["Bir", "İki"])
        self.assertEqual((page.evaluate("presses"), "#two" in page.url), ([], False))
        page.locator("#one").click(modifiers=["Control"])
        page.wait_for_function("presses.length === 3")
        self.assertEqual((self.inspector.poll(), self.inspector.active_mode), ([], "collect"))
        page.keyboard.press("Escape")
        self.assertEqual([item["type"] for item in self.inspector.poll()], ["collect_end"])
        self.inspector.mode("")
        self.assertNotIn("object", frames())
        page.evaluate("document.getElementById('box').remove()")
        self.inspector.mode("live")
        self.web.active().get_by_role("button", name="Load dynamic control").click()
        self.web.active().get_by_test_id("dynamic").wait_for()
        self.assertTrue(any(item.get("attributes", {}).get("data-testid") == "dynamic" for item in self.inspector.poll()))
        with self.assertRaises(AmbiguousTarget):
            self.web.perform("click", [{"kind": "css", "value": "button"}])
        self.web.active().evaluate("""() => setTimeout(() => {
            document.querySelector('[data-testid=dynamic]').id = 'alternative-stable';
        }, 150)""")
        self.assertTrue(self.web.perform("wait_visible", [{"kind":"id","value":"no-such"},
                                  {"kind":"id","value":"alternative-stable"}], timeout=2))

    def test_picking_keeps_pages_that_route_clicks_themselves(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "app.html"
            page.write_text("""<a id=go href=#next>Git</a><script>
                addEventListener('click', event => { event.preventDefault(); location.hash = 'routed'; }, true)</script>""", encoding="utf-8")
            self.inspector.open(page.as_uri())
            for mode in ("pick", "collect"):
                self.inspector.mode(mode)
                self.web.active().locator("#go").click()
                self.assertEqual([item["name"] for item in self.inspector.poll()], ["Git"])
                self.assertNotIn("#", self.web.active().url)
            self.web.active().locator("#go").click(modifiers=["Control"])
            self.web.active().wait_for_function("location.hash === '#routed'")

    def test_component_state_color_movable_panel_and_media(self):
        page = self.web.active()
        page.get_by_role("button", name="Open movable panel").click()
        handle = {"kind": "testid", "value": "drag-handle"}
        before = self.web.perform("bounds", [handle])
        x, y = before["x"] + 20, before["y"] + 10
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 145, y + 60, steps=8)
        page.mouse.up()
        after = self.web.perform("bounds", [handle])
        self.assertGreater(after["x"], before["x"] + 100)
        note = [{"kind": "testid", "value": "operator-note"}]
        self.web.perform("write", note, value="automation")
        self.assertEqual(self.web.perform("read_value", note), "automation")
        self.assertFalse(self.web.perform("enabled", [{"kind": "id", "value": "blocked"}]))
        self.assertEqual(self.web.perform("read_css", [{"kind":"testid","value":"status"}], value="color"),
                         "rgb(110, 231, 183)")
        page.get_by_role("button", name="Play test tone").click()
        media = [{"kind": "testid", "value": "demo-audio"}]
        self.assertFalse(self.web.perform("media_state", media)["paused"])
        result = self.web.perform("media_signal", media, seconds=1.1, threshold=0.025)
        self.assertTrue(result["active"], result)
        self.web.perform("media_pause", media)

    def test_recorder_finds_repeated_colour_choices(self):
        style = "<style>/* Temporary CSS overrides */ .swatch{color:red}</style>"
        def choice(place, index, asin, name):
            return (f'<li {f"data-asin={asin}" if asin else ""}><span class="outer" id="a-autoid-{index + (4 if asin else 9)}"><input type="submit" role="radio" name="{index}" id="a-autoid-{index + (4 if asin else 9)}-input" '
                    f'aria-labelledby="color_{index}-announce" onclick="document.title=\'{place} {name}\'">'
                    f'<span id="color_{index}-announce">{style}<img alt="{name}" src=""></span></span></li>')
        def group(place, coded):
            rows = "".join(choice(place, index, coded and f"B0{index}ASIN{index}", name) for index, name in enumerate(("Siyah", "Mavi")))
            return "<section>" + "<div>" * 14 + f'<div class="twister"><ul>{rows}</ul></div>' + "</div>" * 14 + "</section>"
        odd = '<section><div><b>.</b></div><div style="width:40px;height:40px" id="kutu"></div></section>'
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        page = Path(folder.name) / "renkler.html"
        page.write_text(f'<meta charset="utf-8"><main>{group("ust", True)}{group("alt", False)}{odd}</main>', encoding="utf-8")
        self.web.navigate(page.as_uri())
        inspector = WebInspector(self.web)
        inspector.mode("record")
        browser = self.web.active()
        for place, row in (("ust", 1), ("alt", 0)):
            browser.locator(".twister").nth(0 if place == "ust" else 1).locator("input").nth(row).click()
        browser.locator("#kutu").evaluate("el => el.removeAttribute('id')")
        browser.locator("section > div").last.click()
        first, second, box = [entry for entry in inspector.poll() if entry["type"] == "click"]
        self.assertEqual((first["name"], second["name"]), ("Mavi", "Siyah"))
        self.assertIn("B01ASIN1", first["locators"][0]["value"])
        self.assertNotIn("autoid", str([first["locators"], second["locators"]]))
        inspector.pause()
        browser.evaluate("document.title = ''")
        for entry, title in ((first, "ust Mavi"), (second, "alt Siyah")):
            self.web.perform("click", entry["locators"], timeout=2)
            self.assertEqual(browser.title(), title)
        self.assertTrue(self.web.validate(box["locators"][0])["unique"])

    def test_long_and_passing_names_stay_short_and_replayable(self):
        words = "Nostaljik radyo, ahşap gövde ve pikap görünümlü taşınabilir hoparlör, uzaktan kumandalı, kırmızı renkte"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        page = Path(folder.name) / "uzun.html"
        page.write_text(f'<meta charset="utf-8"><a href="?a=1"><h2>{words}</h2> 1.299 TL</a>'
                        '<div data-asin="B0FIRSAT1"><a href="?b=2"><p>%25</p><p>Fırsatın bitmesine kalan süre</p><p>03:12:44</p>'
                        f'<p>{words}</p></a></div>', encoding="utf-8")
        self.web.navigate(page.as_uri())
        inspector = WebInspector(self.web)
        inspector.mode("record")
        browser = self.web.active()
        browser.evaluate("document.addEventListener('click', event => event.preventDefault())")
        for index in range(2):
            browser.locator("a").nth(index).click()
        first, second = [entry for entry in inspector.poll() if entry["type"] == "click"]
        self.assertEqual((first["name"], second["name"]), ("Nostaljik radyo, ahşap gövde ve pikap görünümlü taşınabilir…", "Fırsatın bitmesine kalan süre"))
        self.assertNotIn("03:12", str(second["locators"][0]))
        inspector.pause()
        browser.evaluate("document.querySelectorAll('p')[2].textContent = '01:00:00'")
        self.assertTrue(self.web.validate(second["locators"][0])["unique"], second["locators"])

    def test_tabs_open_switch_and_close(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, body in (("ilk", '<a id="git" href="ikinci.html">Aç</a><button id="bos">Boş</button>'), ("ikinci", "<p>2</p>")):
            Path(folder.name, name + ".html").write_text(f'<meta charset="utf-8"><title>{name} sayfa</title>{body}', encoding="utf-8")
        self.web.navigate(Path(folder.name, "ilk.html").as_uri())
        link = [{"kind": "id", "value": "git"}]
        self.assertTrue(self.web.perform("open_tab", link).endswith("ikinci.html"))
        self.assertEqual(self.web.active().title(), "ikinci sayfa")
        self.web.tab("switch", match="previous")
        self.assertEqual(self.web.active().title(), "ilk sayfa")
        self.web.tab("switch", match="İKİNCİ".lower().replace("i̇", "i"))
        self.assertEqual(self.web.active().title(), "ikinci sayfa")
        self.web.tab("close")
        self.assertEqual((self.web.active().title(), len(self.web.tab())), ("ilk sayfa", 1))
        self.web.active().evaluate("setTimeout(() => window.open('ikinci.html'), 300)")
        self.web.tab("switch", match="last")
        self.assertEqual(self.web.active().title(), "ikinci sayfa")
        self.web.tab("switch", match="first")
        with self.assertRaises(AutomationError):
            self.web.perform("open_tab", [{"kind": "id", "value": "bos"}], timeout=1)
        self.web.timeout = .3
        with self.assertRaises(MissingTarget):
            self.web.tab("switch", match="olmayan")

    def test_live_scan_stops_at_once_without_objects(self):
        self.web.navigate((ROOT / "examples/demo_web_app/index.html").as_uri())
        halted = []
        inspector = WebInspector(self.web, lambda: bool(halted))
        inspector.mode("live")
        halted.append(True)
        self.assertEqual(inspector.poll(), [])
        halted.clear()
        inspector.mode("live")
        self.assertTrue(inspector.poll())

    def test_recorder_redacts_password(self):
        self.web.navigate((ROOT / "examples/demo_web_app/index.html").as_uri())
        self.inspector.mode("record")
        field = self.web.active().get_by_test_id("password")
        field.fill("not-a-real-secret")
        field.blur()
        events = self.inspector.poll()
        item = next(item for item in events if item["type"] == "change")
        self.assertTrue(item["sensitive"])
        self.assertIsNone(item["value"])
        self.assertNotIn("not-a-real-secret", str(item))

    def test_demo_report_failure_screenshot_and_suite(self):
        self.web.close()
        with tempfile.TemporaryDirectory() as folder:
            project = create_demo(folder)
            self.assertEqual(project.validate(), [])
            report, _ = Runner(project, headless=True).run(suite_key="smoke")
            self.assertEqual(report["status"], "PASS", report)
            _, case = project.lookup("test_cases", "TC_001_Login")
            case["steps"].append(new_step("assert.equal", params={"expected": 1, "actual": 0}))
            path = "test_cases/TC_001_Login.json"
            project.save(path, case)
            report, _ = Runner(project, headless=True).run(cases=[path])
            self.assertEqual(report["status"], "FAIL", report)
            screenshot = report["cases"][0]["steps"][-1]["screenshot"]
            self.assertTrue(project.path(screenshot).is_file())
