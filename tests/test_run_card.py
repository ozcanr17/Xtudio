import ctypes
import json
import sys
import threading
import time
import unittest
from ctypes import wintypes
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from app.projects.project import read_json
from app.run_notice import Feeder
from app.ui.components.run_card import LINGER, LINGER_FAILED
from automation.geometry import Region
from automation.step_aside import StepAside, place, user
from app.ui.components.screen_overlay import HIDDEN, exclude_from_capture
from automation.awaiting import CHANGE, OBJECT, READY, TIME, awaited, patience
from app.projects.project import new_step
from automation.windows import Windows
from test_feedback import StudioCase

LONG = "Çok uzun bir açıklama " * 400 + "\nsatır\tsonu " + "a" * 5000


def begun(card, **more):
    card.begin()
    card.follow({"type": "case_start", "name": "Sepet", "order": 2, "total": 6, "size": 48, **more})
    return card


def step_start(card, **more):
    card.follow({"type": "step_start", "index": 12, "description": "Tıkla · Ödemeye geç", "awaits": OBJECT, "limit": 10, **more})


class RunCardTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.card = self.studio.run_card

    def test_it_says_the_test_the_step_and_what_is_awaited(self):
        card = begun(self.card)
        step_start(card)
        self.assertEqual((card.heading(), card.place(), card.main, card.note), ("Test 2 / 6 · Sepet", "Adım 12 / 48", "Tıkla · Ödemeye geç", ""))
        card.since -= 4
        card.tick()
        self.assertEqual(card.note, OBJECT + " · 4 / 10 sn")
        card.follow({"type": "waiting", "awaits": READY})
        self.assertEqual(card.note, READY + " · 4 / 10 sn")
        card.since -= 80
        card.tick()
        self.assertEqual(card.note, READY + " · 1 dk 24 sn")
        card.follow({"type": "state", "state": "PAUSED"})
        self.assertEqual(card.note, "Durakta bekliyor")
        card.follow({"type": "state", "state": "RUNNING"})
        self.assertEqual(card.note, "")

    def test_results_stay_for_a_moment(self):
        card = begun(self.card, total=1, order=1)
        step_start(card)
        card.follow({"type": "step_end", "status": "ERROR", "message": "olmadı"})
        card.follow({"type": "case_end", "status": "ERROR", "name": "Sepet", "duration": 5})
        self.assertEqual((card.main, card.note, card.share()), ("Test kaldı", "olmadı", None))
        card.follow({"type": "finished", "status": "ERROR", "duration": 5})
        self.assertEqual((card.leaving.interval(), card.isVisible()), (LINGER_FAILED, True))
        card.finish()
        self.assertTrue(card.isVisible())
        card = begun(self.card, total=1, order=1)
        card.follow({"type": "case_end", "status": "PASS", "name": "Sepet", "duration": 102})
        card.follow({"type": "finished", "status": "PASS", "duration": 102})
        self.assertEqual((card.main, card.place(), card.leaving.interval()), ("Test geçti", "1 dk 42 sn", LINGER))

    def test_several_tests_are_summed_up(self):
        card = self.card
        card.begin()
        for order, status in enumerate(("PASS", "FAIL", "PASS"), 1):
            card.follow({"type": "case_start", "name": f"T{order}", "order": order, "total": 3, "size": 2})
            card.follow({"type": "case_end", "status": status, "name": f"T{order}", "duration": 1})
        card.follow({"type": "finished", "status": "FAIL", "duration": 3})
        self.assertEqual((card.heading(), card.main), ("3 test bitti", "2 geçti · 1 kaldı"))

    def test_long_texts_never_make_it_grow(self):
        card = begun(self.card)
        step_start(card)
        card.since -= 3
        card.tick()
        usual = card.size()
        begun(card, name=LONG, order=123456, total=999999, size=10 ** 9)
        step_start(card, description=LONG, awaits=LONG, index=10 ** 8, limit=10 ** 7)
        card.since -= 3
        card.tick()
        self.assertEqual(card.size(), usual)
        self.assertLess(max(len(card.name), len(card.main), len(card.awaits)), 400)
        self.assertNotIn("\n", card.main)
        self.assertTrue(card.screen().availableGeometry().contains(card.geometry()))
        with patch("app.ui.components.run_card.LOG.exception") as broken:
            image = card.grab().toImage()
        broken.assert_not_called()
        self.assertIsInstance(image, QImage)

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_it_is_only_a_picture_for_windows(self):
        listed = {entry["handle"] for entry in Windows.list_windows()}
        card = begun(self.card)
        step_start(card)
        user, handle, seen = ctypes.windll.user32, wintypes.HWND(int(card.winId())), ctypes.c_uint32()
        style = user.GetWindowLongW(handle, -20)
        for bit in (0x20, 0x80, 0x8, 0x8000000, 0x80000):
            self.assertTrue(style & bit, hex(bit))
        exclude_from_capture(False)
        user.GetWindowDisplayAffinity(handle, ctypes.byref(seen))
        self.assertEqual(seen.value, HIDDEN)
        self.assertFalse(card.isActiveWindow())
        self.assertLessEqual({entry["handle"] for entry in Windows.list_windows()}, listed)
        user.WindowFromPoint.restype, user.WindowFromPoint.argtypes = wintypes.HWND, (wintypes.POINT,)
        middle, ratio = card.geometry().center(), card.devicePixelRatioF()
        origin = card.screen().geometry().topLeft()
        point = wintypes.POINT(round(origin.x() + (middle.x() - origin.x()) * ratio), round(origin.y() + (middle.y() - origin.y()) * ratio))
        self.assertNotEqual(user.WindowFromPoint(point), int(card.winId()))

    def test_it_stays_away_when_it_cannot_be_kept_out_of_pictures(self):
        with patch("app.ui.components.run_card.unseen", return_value=False), patch("app.ui.components.run_card.stamp", return_value=False):
            card = begun(self.card)
            self.assertFalse(card.isVisible())

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_on_an_older_windows_it_is_shown_and_steps_aside_for_pictures(self):
        with patch("app.ui.components.run_card.unseen", return_value=False):
            card = begun(self.card)
        handle = int(card.winId())
        seen = lambda: bool(user().IsWindowVisible(handle))
        self.assertTrue(card.isVisible() and seen())
        left, top, right, bottom = place(handle)
        around, far = Region(left - 10, top - 10, right - left + 20, bottom - top + 20), Region(left, top - 300, 50, 50)
        aside, looks = StepAside(), []

        def look(bounds, patient=False):
            shot, worker = [], threading.Thread(target=lambda: shot.append(take(bounds, patient)))
            worker.start()
            while worker.is_alive():
                QTest.qWait(5)
            return shot[0]

        def take(bounds, patient):
            with aside.turn(patient):
                return aside.grab(lambda: (looks.append(seen()), np.full((bounds.height, bounds.width, 3), 200, np.uint8))[1], bounds)

        def returned():
            limit = time.monotonic() + 3
            while not seen() and time.monotonic() < limit:
                QTest.qWait(10)
            return seen()

        self.assertEqual((look(far).min(), looks, seen()), (200, [True], True))
        self.assertEqual((look(around).min(), looks[-1]), (200, False))
        self.assertTrue(returned())
        self.assertEqual((look(around, True).min(), looks[-1], returned()), (200, False, True))
        aside.last = time.monotonic()
        shot = look(around, True)
        self.assertEqual((shot[5, 5, 0], shot[30, 30, 0], looks[-1]), (200, 0, True))
        aside.forget()
        self.assertEqual((look(around, True).min(), looks[-1]), (200, False))
        card.leave()
        self.assertFalse(seen())
        QTest.qWait(700)
        self.assertFalse(seen())

    def test_a_fault_in_it_never_reaches_the_run(self):
        card = begun(self.card)
        with patch.object(card, "doing", side_effect=RuntimeError("x")), patch("app.ui.components.run_card.LOG.exception"):
            step_start(card)
        self.assertFalse(card.isVisible())
        for event in ({}, {"type": "step_start"}, {"type": None}, {"type": "case_end"}, {"type": "finished", "status": 3}, {"type": "case_start", "size": "x"}):
            card.begin()
            with patch("app.ui.components.run_card.LOG.exception"):
                card.follow(event)

    def test_a_real_run_shows_it_and_the_setting_turns_it_off(self):
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "steps": [
            new_step("runtime.log", params={"message": "a"}), new_step("runtime.wait", params={"seconds": 2.5})]})
        self.studio.open_editor(self.case)
        for wanted in (True, False):
            self.studio.settings.setValue("run_card", wanted)
            notes, shown = set(), set()
            self.studio.run()
            for _ in range(800):
                QTest.qWait(25)
                notes.add(self.card.note)
                shown.add(self.card.isVisible())
                if not self.studio.is_running():
                    break
            self.assertEqual(self.studio.run_outcomes[self.studio.run_case]["status"], "PASS")
            self.assertEqual(True in shown, wanted)
            self.assertEqual(any(note.startswith(TIME) for note in notes), wanted, notes)
        self.studio.settings.setValue("run_card", True)

    def test_closing_the_application_takes_it_away(self):
        begun(self.card)
        self.assertTrue(self.studio.close())
        self.assertFalse(self.card.isVisible())
        QTest.qWait(50)
        self.assertTrue(self.studio.close())


class NoticeTests(unittest.TestCase):
    def test_telling_never_holds_the_run(self):
        with patch("app.run_notice.subprocess.Popen", side_effect=lambda *_, **__: time.sleep(30)):
            feeder, started = Feeder(), time.monotonic()
            for index in range(20000):
                feeder.tell({"type": "step_start", "index": index})
            self.assertLess(time.monotonic() - started, 2)
            feeder.close()
            self.assertLess(time.monotonic() - started, 4)

    def test_a_missing_helper_is_not_a_problem(self):
        with patch("app.run_notice.subprocess.Popen", side_effect=OSError):
            feeder = Feeder()
            feeder.tell({"type": "case_start"})
            feeder.close()

    def test_every_action_has_a_safe_answer(self):
        from automation.actions import ACTIONS
        for action in ACTIONS:
            for params in ({}, {"seconds": "${sure}"}, {"seconds": None}, {"present": False}):
                step = {"action": action, "target": "", "params": params}
                self.assertIsInstance(awaited(step), str)
                self.assertGreaterEqual(patience(step, 10), 0)
                json.dumps([awaited(step), patience(step, 10)])
        self.assertEqual(awaited({"action": "object.click", "target": "x"}), OBJECT)
        self.assertNotEqual(CHANGE, READY)


del StudioCase
