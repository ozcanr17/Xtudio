import tempfile
import unittest

from app.bootstrap import ROOT, prepare
prepare()

from app.projects.project import Project
from automation.vision import closest_agreement
from automation.actions import ACTIONS
from automation.colors import color_distance, hex_color, parse_color
from automation.errors import AssertionFailure, AutomationError
from automation.labels import FIELD_NAMES, action_label
from automation.messages import explain
from automation.runtime import Runtime
from automation.web import Web

SITE = (ROOT / "examples/demo_web_app").as_uri()


def target(key):
    return {"engine": "web", "locator": {"kind": "testid", "value": key}}


class ColorAndLabelTests(unittest.TestCase):
    def test_colors_share_one_representation(self):
        self.assertEqual(parse_color("#1a1e2a"), parse_color("rgb(26, 30, 42)"))
        self.assertEqual(parse_color("#fff8"), (255, 255, 255, 136))
        self.assertEqual(hex_color("rgba(10 20 30 / 50%)"), "#0A141E80")
        self.assertEqual(color_distance("#102030", "rgb(18, 32, 48)"), 2)
        for value in ("mavi", "#12", "rgb(1,2)", "rgb(300,0,0)", ""):
            with self.assertRaises(ValueError):
                parse_color(value)

    def test_every_action_and_field_has_a_turkish_label(self):
        self.assertEqual([key for key in ACTIONS if action_label(key) == ACTIONS[key].label], [])
        fields = {name for action in ACTIONS.values() for name in action.params}
        self.assertEqual(fields - set(FIELD_NAMES), set())

    def test_engine_errors_are_explained(self):
        self.assertIn("nesneye uyuyor", explain("AmbiguousTarget: Locator matched 3 elements: {}"))
        self.assertIn("süresi doldu", explain("TimeoutError: Locator.click: Timeout 900ms exceeded.\nCall log:"))
        self.assertEqual(explain(AssertionFailure("a", "b")), "Beklenen: a. Bulunan: b.")


class AgreementTests(unittest.TestCase):
    def test_a_picture_one_pixel_wider_is_still_compared(self):
        import numpy as np
        picture = np.random.default_rng(1).integers(0, 255, (60, 81, 3), np.uint8)
        self.assertEqual((closest_agreement(picture[:, 1:], picture), closest_agreement(picture, picture[:-1, :-1])), (100, 100))
        self.assertLess(closest_agreement(picture, 255 - picture), 70)
        slope = np.repeat(np.linspace(0, 90, 81, dtype=np.uint8)[None, :, None], 60, 0).repeat(3, 2)
        self.assertLess(closest_agreement(slope, 255 - slope), 5)
        self.assertIsNone(closest_agreement(picture, picture[:50]))


class ObjectCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = Web(headless=True, timeout=5)
        cls.web.open()

    @classmethod
    def tearDownClass(cls):
        cls.web.close()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(folder.name, "Kontroller")
        self.runtime = Runtime(self.project, web_session=self.web)

    def test_value_and_color(self):
        self.web.navigate(SITE + "/elements.html")
        self.runtime.action("object.write", target("email"), {"value": "deneme@example.test"})
        self.assertTrue(self.runtime.action("assert.value_contains", target("email"), {"expected": "@example"})["passed"])
        with self.assertRaises(AssertionFailure):
            self.runtime.action("assert.value_contains", target("email"), {"expected": "yok"}, .3)
        self.assertTrue(self.runtime.action("assert.value", target("number"), {"expected": 10})["passed"])
        button = target("color-button")
        self.assertTrue(self.runtime.action("assert.object_color", button, {"expected": "#FFFFFF"})["passed"])
        background = {"expected": "rgb(47, 111, 205)", "value": "background-color"}
        self.assertTrue(self.runtime.action("assert.object_color", button, background)["passed"])
        with self.assertRaises(AssertionFailure):
            self.runtime.action("assert.object_color", button, {**background, "expected": "#64A0FF"}, .3)
        background["minimum"] = 100
        with self.assertRaises(AssertionFailure) as failure:
            self.runtime.action("assert.object_color", button, background, .3)
        self.assertEqual((failure.exception.expected, failure.exception.actual), ("#2F6FCD", "#2F6FD1"))
        self.assertTrue(self.runtime.action("assert.object_color", button, {**background, "tolerance": 4})["passed"])
        with self.assertRaises(ValueError):
            self.runtime.action("assert.object_color", button, {**background, "minimum": 140})
        self.assertEqual(self.runtime.action("object.read_color", target("form-status"), {"value": "background-color"}), "#182432")

    def test_image_reference_difference_and_size(self):
        self.web.navigate(SITE + "/elements.html")
        button, reference = target("color-button"), "images/dugme.png"
        with self.assertRaisesRegex(AutomationError, "referans"):
            self.runtime.action("assert.object_image", button, {"reference": reference}, .3)
        self.runtime.action("object.screenshot", button, {"value": reference})
        self.assertTrue(self.runtime.action("assert.object_image", button, {"reference": reference})["passed"])
        self.web.active().evaluate("document.getElementById('color').style.background = '#aa2222'")
        with self.assertRaisesRegex(AssertionFailure, "benzerlik"):
            self.runtime.action("assert.object_image", button, {"reference": reference}, .3)
        self.web.active().evaluate("document.getElementById('color').style.width = '300px'")
        with self.assertRaisesRegex(AssertionFailure, "boyutunda"):
            self.runtime.action("assert.object_image", button, {"reference": reference}, .3)

    def test_media_seek_volume_and_info(self):
        self.web.navigate(SITE + "/elements.html")
        audio = target("audio")
        self.assertEqual(self.runtime.action("object.media_seek", audio, {"seconds": 5}), 5)
        self.assertEqual(self.runtime.action("object.media_volume", audio, {"percent": 40}), 40)
        media = self.web.perform("info", [audio["locator"]])["media"]
        self.assertEqual((media["time"], media["duration"], round(media["volume"], 2), media["paused"]), (5, 12, .4, True))
        for action, params in (("object.media_seek", {"seconds": 90}), ("object.media_volume", {"percent": 140})):
            with self.assertRaises(Exception):
                self.runtime.action(action, audio, params)
        with self.assertRaises(Exception):
            self.runtime.action("object.media_seek", target("email"), {"seconds": 1})
        info = self.web.perform("info", [target("shipping")["locator"]])
        self.assertEqual([option["label"] for option in info["options"]], ["Aynı gün", "İki gün", "Bir hafta"])
        self.web.navigate(SITE + "/index.html")
        self.runtime.action("object.write", target("password"), {"value": "gizli"})
        self.assertIsNone(self.web.perform("info", [target("password")["locator"]])["value"])
