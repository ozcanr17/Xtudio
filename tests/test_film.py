import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from app.bootstrap import prepare
prepare()

import cv2
import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from app.projects.project import Project
from app.projects.run_history import delete_run, export_run, film_of, runs
from app.ui.components.film_view import FilmBox, watch
from app.ui.components.theme import colors
from automation import film, film_sound, video_writer
from automation.reporting import chapters, troubles
from automation.runner import Runner
from test_feedback import StudioCase

PAGE = """<!doctype html><title>Kayit denemesi</title><body style="margin:0;background:#c81e1e"><button id=b style="font-size:40px">Bas</button>
<script>let n=0;setInterval(()=>{document.body.style.background=++n%2?'#1e1ec8':'#c81e1e'},500)</script>"""


def frames(path):
    reader, found = cv2.VideoCapture(str(path)), []
    while True:
        ready, image = reader.read()
        if not ready:
            break
        found.append(image)
    reader.release()
    return found


def tones(images):
    middle = [image[image.shape[0] // 2, image.shape[1] // 2] for image in images]
    return {"red" if red > 150 > blue else "blue" if blue > 150 > red else "other" for blue, _, red in (map(int, pixel) for pixel in middle)}


class FilmCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "proje", "Kayıt")
        (Path(folder.name) / "sayfa.html").write_text(PAGE, encoding="utf-8")
        self.address, self.events = (Path(folder.name) / "sayfa.html").as_uri(), []

    def run_case(self, *steps, hidden=True, **options):
        opening = [{"id": "ac", "action": "web.open", "params": {"browser": "chrome"}}, {"id": "git", "action": "web.navigate", "params": {"url": self.address}}]
        given = [*opening, *steps] if steps and steps[0]["action"].startswith(("web.", "assert.", "runtime.")) else list(steps)
        self.project.save("test_cases/deneme.json", {"id": "deneme", "name": "Deneme", "mode": "steps", "steps": given})
        with patch.dict(os.environ, {"RPA_STUDIO_RUN_OPTIONS": json.dumps(options)}):
            runner = Runner(self.project, headless=hidden, emit=self.events.append)
        report, _ = runner.run(cases=["test_cases/deneme.json"])
        return report["cases"][0]

    def film_of(self, case):
        return self.project.path(case["video"])

    def leftovers(self):
        return [path.name for path in self.project.path("screenshots").rglob("*") if path.is_file() and path.suffix == ".mp4"]


class LibraryPathTests(FilmCase):
    def test_loading_opencv_for_the_film_does_not_lose_the_library_folder(self):
        slow = self.project.root.parent / "yavas"
        slow.mkdir()
        (slow / "cv2.py").write_text("import sys, time\nkept = list(sys.path)\ntime.sleep(.6)\nsys.path = kept\n", encoding="utf-8")
        relative = self.project.create_case("Kod", "python")
        script = json.loads(self.project.path(relative).read_text(encoding="utf-8"))["script"]
        self.project.path(script).write_text("import time\nfrom automation import log\ntime.sleep(1)\nimport yardim\nlog(yardim.SOZ)\n", encoding="utf-8")
        self.project.path("libraries/yardim.py").write_text("SOZ = 'selam'\n", encoding="utf-8")
        with patch.dict(sys.modules), patch.object(sys, "path", [str(slow), *sys.path]), patch.object(film.Film, "_work", lambda _: __import__("cv2")):
            sys.modules.pop("cv2")
            report, _ = Runner(self.project, headless=True, emit=self.events.append).run(cases=[relative])
        self.assertEqual(report["status"], "PASS", report["cases"][0].get("message"))


WAIT = {"id": "bekle", "action": "runtime.wait", "params": {"seconds": 2}}
BREAK = {"id": "bozuk", "action": "assert.title", "params": {"expected": "Baska"}, "timeout": 1}


class RunTests(FilmCase):
    def test_a_failed_test_keeps_a_playable_film(self):
        case = self.run_case(WAIT, BREAK)
        self.assertEqual(case["status"], "FAIL")
        images = frames(self.film_of(case))
        self.assertGreater(len(images), 2 * video_writer.FPS)
        self.assertLessEqual({"red", "blue"}, tones(images))

    def test_a_passed_test_leaves_nothing_behind(self):
        case = self.run_case(WAIT)
        self.assertEqual(case["status"], "PASS")
        self.assertNotIn("video", case)
        self.assertEqual(self.leftovers(), [])
        self.assertFalse(self.project.path(f"screenshots/{self.events[0]['run_id']}").exists())

    def test_the_setting_keeps_a_passed_test_or_records_nothing(self):
        self.assertTrue(self.film_of(self.run_case(WAIT, video="all")).is_file())
        self.assertNotIn("video", self.run_case(WAIT, BREAK, video="never"))
        self.assertEqual(len(self.leftovers()), 1)

    def test_each_step_knows_its_place_in_the_film(self):
        case = self.run_case(WAIT, BREAK)
        places = [step.get("at") for step in case["steps"]]
        length = len(frames(self.film_of(case))) / video_writer.FPS
        self.assertEqual(places[0], 0)
        self.assertAlmostEqual(places[3] - places[2], 2, delta=.7)
        self.assertLess(places[3], length)
        ends = [step.get("until") for step in case["steps"]]
        self.assertTrue(all(start <= end for start, end in zip(places, ends)))
        self.assertTrue(all(end <= start + .2 for end, start in zip(ends, places[1:])))
        self.assertAlmostEqual(ends[2] - places[2], 2, delta=.7)

    def test_the_film_has_a_plain_name_and_tells_the_step_in_any_player(self):
        first, second = (self.run_case(WAIT, BREAK, video="all") for _ in range(2))
        self.assertRegex(first["video"], r"^screenshots/videos/\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d \S.*\.mp4$")
        self.assertNotEqual(first["video"], second["video"])
        images, band = frames(self.film_of(first)), first["band"]
        strips = [image[-band:].astype(int) for image in images]
        self.assertGreater(min((strip.max() - strip.min()) for strip in strips[1:]), 120)
        self.assertGreater(abs(strips[1] - strips[-1]).max(), 100)

    def test_the_film_opens_in_common_players(self):
        with open(self.film_of(self.run_case(WAIT, video="all")), "rb") as file:
            data = file.read()
        self.assertEqual(data[4:8], b"ftyp")
        self.assertIn(b"avc1", data)

    def test_a_name_never_breaks_the_file(self):
        self.assertRegex(film.film_place(self.project, 'a/b:c*? "x" <y>|.'), r" a b c x y\.mp4$")
        self.assertRegex(film.film_place(self.project, "..."), r"\d\.mp4$")

    def test_a_break_in_recording_never_harms_the_test(self):
        with patch.object(video_writer, "SystemWriter", side_effect=OSError("yok")), patch.object(video_writer, "PlainWriter", side_effect=OSError("kodlayici yok")):
            case = self.run_case(WAIT, video="all")
        self.assertEqual(case["status"], "PASS")
        self.assertNotIn("video", case)
        told = [event["message"] for event in self.events if event["type"] == "log" and event["level"] == "WARNING"]
        self.assertEqual(sum("kodlayici yok" in message for message in told), 1, told)
        self.assertEqual(self.leftovers(), [])

    def test_the_other_writer_takes_over(self):
        with patch.object(video_writer, "SystemWriter", side_effect=OSError("yok")):
            case = self.run_case(WAIT, video="all")
        self.assertLessEqual({"red", "blue"}, tones(frames(self.film_of(case))))

    def test_a_test_without_a_screen_has_no_film(self):
        case = self.run_case({"id": "x", "action": "comment", "params": {"text": "not"}}, video="all")
        self.assertNotIn("video", case)
        self.assertEqual(self.leftovers(), [])


class ScreenTests(FilmCase):
    def test_a_visible_browser_is_filmed_on_its_own_monitor(self):
        from app.browser.browser_targets import right_monitor
        found = right_monitor()
        if not found:
            self.skipTest("Ikinci ekran yok")
        areas, real = [], film.ScreenSource.look
        with patch.object(film.ScreenSource, "look", lambda source: areas.append(real(source)) or areas[-1]):
            case = self.run_case(WAIT, BREAK, hidden=False)
        self.assertEqual({area[0] for area in areas if area}, {found["work"][0]})
        images = frames(self.film_of(case))
        self.assertLessEqual({"red", "blue"}, tones(images))

    def test_a_browser_behind_another_window_is_still_seen(self):
        import win32con
        import win32gui
        from app.browser.browser_targets import right_monitor
        found = right_monitor()
        if not found:
            self.skipTest("Ikinci ekran yok")
        left, top, right, bottom = found["work"]
        shut, up = threading.Event(), threading.Event()

        def cover():
            handle = win32gui.CreateWindowEx(win32con.WS_EX_TOPMOST | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOOLWINDOW, "STATIC", "", win32con.WS_POPUP, left, top, right - left, bottom - top, 0, 0, 0, None)
            win32gui.ShowWindow(handle, win32con.SW_SHOWNOACTIVATE)
            up.set()
            while not shut.wait(.02):
                win32gui.PumpWaitingMessages()
            win32gui.DestroyWindow(handle)

        worker = threading.Thread(target=cover)
        worker.start()
        try:
            up.wait(5)
            case = self.run_case(WAIT, {**WAIT, "id": "bekle2"}, BREAK, hidden=False)
        finally:
            shut.set()
            worker.join(5)
        self.assertLessEqual({"red", "blue"}, tones(frames(self.film_of(case))))


class SoundTests(unittest.TestCase):
    def written(self, heard):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "Sesli çalıştırma.mp4"
        writer = video_writer.open_writer(path, 640, 360, sound=True)
        for index in range(4 * video_writer.FPS):
            writer.write(video_writer.planes_of(np.full((360, 640, 4), index, np.uint8), (640, 360)))
            if heard is not None:
                writer.hear(heard[index * 3000:(index + 1) * 3000])
        writer.close()
        video = cv2.VideoCapture(str(path))
        self.addCleanup(video.release)
        self.assertEqual(video.get(cv2.CAP_PROP_FRAME_COUNT), 4 * video_writer.FPS)
        return video_writer.sound_of(path)

    def test_the_sound_is_kept_at_its_moment(self):
        clock = np.arange(4 * 24000) / 24000
        back = self.written((np.sin(2 * np.pi * 440 * clock) * (clock >= 2) * .2).astype(np.float32))
        self.assertAlmostEqual(np.flatnonzero(abs(back) > .05)[0] / 24000, 2, delta=.05)
        self.assertAlmostEqual(float(abs(back).max()), .2, delta=.03)

    def test_a_run_nobody_heard_still_has_its_video(self):
        back = self.written(None)
        self.assertTrue(back is None or not len(back) or not abs(back).any())

    def test_paused_time_is_left_out_and_a_lost_device_is_survived(self):
        ear = Mock(count=0, read=lambda start, end: list(range(start, end)))
        ear.index = lambda: ear.count
        with patch("automation.hearing.Ear", return_value=ear):
            sound = film_sound.opened(list)
        kept, writer = [], Mock()
        writer.hear = kept.extend
        ear.count = 5
        sound.begin()
        for count, act in ((10, sound.rest), (14, sound.rest), (20, sound.resume), (25, None)):
            ear.count = count
            if act:
                act()
            sound.feed(writer)
        self.assertEqual(kept, [*range(5, 10), *range(20, 25)])
        ear.count, ear.read = 30, Mock(side_effect=OSError("aygit yok"))
        sound.feed(writer)
        sound.feed(writer)
        self.assertEqual((len(kept), ear.read.call_count), (10, 1))


class PlayerTests(StudioCase):
    SECONDS = 20

    def setUp(self):
        super().setUp()
        import numpy as np
        self.file = self.project.path("screenshots/kosu/1.mp4")
        self.file.parent.mkdir(parents=True)
        writer = video_writer.open_writer(self.file, 640, 360)
        for index in range(self.SECONDS * video_writer.FPS):
            shade = 255 if index // video_writer.FPS % 2 else 0
            writer.write(video_writer.planes_of(np.full((360, 640, 4), shade, np.uint8), (640, 360)))
        writer.close()
        self.case = {"id": "deneme", "case_id": "deneme", "name": "Deneme", "status": "FAIL", "message": "", "duration": 20, "video": "screenshots/kosu/1.mp4",
                     "steps": [{"id": str(number), "index": number, "description": f"Adım {number}", "status": status, "at": at, "until": at + 5, "duration": 5, "action": "runtime.wait", "retries": []}
                               for number, at, status in ((1, 0, "PASS"), (2, 6, "PASS"), (3, 12, "FAIL"))]}

    def player(self, start=None):
        box = FilmBox(self.studio, film_of(self.project, self.case), "Deneme", chapters(self.case), start)
        self.addCleanup(box.reject)
        box.show()
        self.until(lambda: not box.picture.image.isNull() and box.count, "video acilmadi")
        return box

    def until(self, ready, what):
        deadline = time.monotonic() + 6
        while not ready():
            self.assertLess(time.monotonic(), deadline, what)
            QTest.qWait(15)

    def shade(self, box):
        return box.picture.image.pixelColor(50, 50).lightness() > 128

    def still(self, box, value):
        if box.playing:
            box.toggle()
        box.go(value)
        wanted = bool(value // video_writer.FPS % 2)
        self.until(lambda: self.shade(box) == wanted, f"{value}. kare gelmedi")

    def test_it_plays_pauses_and_starts_again_at_the_end(self):
        box = self.player()
        self.assertTrue(box.playing)
        self.until(lambda: box.line.value() >= video_writer.FPS, "ilerlemedi")
        QTest.keyClick(box, Qt.Key.Key_Space)
        held = box.line.value()
        QTest.qWait(300)
        self.assertEqual((box.playing, box.line.value()), (False, held))
        box.go(box.count - 3)
        QTest.mouseClick(box.play_btn, Qt.MouseButton.LeftButton)
        self.until(lambda: not box.playing, "sonunda durmadi")
        self.assertEqual(box.line.value(), box.count - 1)
        self.assertEqual(box.time.text(), "00:20 / 00:20")
        QTest.mouseClick(box.picture, Qt.MouseButton.LeftButton)
        self.assertTrue(box.playing)
        self.assertLess(box.line.value(), video_writer.FPS)

    def test_the_slider_is_dragged_and_the_picture_follows(self):
        box = self.player()
        box.toggle()
        line, middle = box.line, box.line.height() // 2
        QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(round(line.spot(20)), middle))
        self.assertAlmostEqual(line.value(), 20, delta=1)
        for value in (60, 100, 140, 12):
            QTest.mouseMove(line, QPoint(round(line.spot(value)), middle))
            self.assertAlmostEqual(line.value(), value, delta=1)
            wanted = bool(line.value() // video_writer.FPS % 2)
            self.until(lambda: self.shade(box) == wanted, f"{value}. kare gelmedi")
        QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=QPoint(round(line.spot(12)), middle))
        self.assertFalse(line.isSliderDown())
        self.assertFalse(box.playing)

    def test_what_went_wrong_is_told_only_at_the_failed_step_and_steps_aside(self):
        failed = self.case["steps"][2]
        failed.update(message="Image did not reach visible: a. Closest match: 40%", wanted=[{"name": "Kaydet resmi", "kind": "image"}])
        box = self.player()
        picture = box.picture
        box.troubles = troubles(self.case)
        with patch.object(QCursor, "pos", return_value=picture.mapToGlobal(QPoint(2, 2))) as mouse:
            self.still(box, 20)
            self.assertEqual(picture.strength, 0)
            self.still(box, 13 * video_writer.FPS)
            self.until(lambda: picture.strength == 1, "aciklama gorunmedi")
            self.assertTrue(picture.trouble.startswith("“Kaydet resmi” · Aranan görsel"), picture.trouble)
            self.assertIn("ekranda bulunamadı", picture.trouble)
            place = picture.trouble_area()
            self.assertTrue(picture.placed().contains(place))
            self.assertGreater(place.center().y(), picture.placed().center().y())
            mouse.return_value = picture.mapToGlobal(place.center().toPoint())
            box.show_trouble()
            self.until(lambda: picture.strength == 0, "fare gelince kaybolmadi")
            mouse.return_value = picture.mapToGlobal(QPoint(2, 2))
            box.show_trouble()
            self.until(lambda: picture.strength == 1, "fare gidince geri gelmedi")
            self.still(box, 7 * video_writer.FPS)
            self.until(lambda: picture.strength == 0, "baska adimda da gorundu")

    def test_keys_and_buttons_jump_and_the_step_is_told(self):
        box = self.player()
        box.toggle()
        box.go(0)
        told = [f"Adım {number} / 3  ·  Adım {number}  ·  5 sn" for number in (1, 2, 3)]
        for key, wanted in ((Qt.Key.Key_Down, 6), (Qt.Key.Key_Down, 12), (Qt.Key.Key_Down, 12), (Qt.Key.Key_Up, 6), (Qt.Key.Key_Up, 0), (Qt.Key.Key_Up, 0)):
            QTest.keyClick(box, key)
            self.assertEqual(box.line.value(), wanted * video_writer.FPS)
        for key, wanted, step in ((Qt.Key.Key_Right, 5, told[0]), (Qt.Key.Key_Right, 10, told[1]), (Qt.Key.Key_Left, 5, told[0]), (Qt.Key.Key_Left, 0, told[0])):
            QTest.keyClick(box, key)
            self.assertEqual((box.line.value(), box.place.text()), (wanted * video_writer.FPS, step))
        QTest.keyClick(box, Qt.Key.Key_End)
        self.assertEqual(box.place.text(), told[2])
        self.assertIn(colors()["error"], box.place.styleSheet())
        QTest.mouseClick(box.back_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(box.line.value(), box.count - 1 - 5 * video_writer.FPS)
        QTest.keyClick(box, Qt.Key.Key_Home)
        QTest.keyClick(box, Qt.Key.Key_Left)
        self.assertEqual(box.line.value(), 0)
        for value in (0, 9, 159, 40, 41, 100, 24):
            self.still(box, value)

    def test_a_step_opens_its_own_moment_and_speed_changes(self):
        box = self.player(12)
        self.assertGreaterEqual(box.line.value(), 11 * video_writer.FPS)
        self.assertLess(box.line.value(), 13 * video_writer.FPS)
        for label in ("2×", "4×", "0,5×", "1×", "2×", "4×"):
            QTest.mouseClick(box.speed_btn, Qt.MouseButton.LeftButton)
            self.assertEqual(box.speed_btn.text(), label)
        box.go(0)
        started = time.monotonic()
        self.until(lambda: box.line.value() >= 6 * video_writer.FPS, "hizlanmadi")
        self.assertAlmostEqual(time.monotonic() - started, 1.5, delta=.4)

    def test_closing_stops_the_reader_and_frees_the_file(self):
        box = self.player()
        QTest.keyClick(box, Qt.Key.Key_Escape)
        self.assertFalse(box.isVisible())
        self.assertFalse(box.reader.worker.is_alive())
        self.file.unlink()

    def test_the_sound_follows_the_picture_and_can_be_muted(self):
        played = []
        with patch("app.ui.components.film_view.sound_of", return_value=np.full(20 * 24000, .1, np.float32)), \
                patch("app.ui.components.player.Player.play", lambda player, samples, lift=True, start=0: played.append(20 - len(samples) / 24000)):
            box = self.player(5)
            self.until(lambda: not box.volume.isHidden() and played, "ses gelmedi")
            self.assertAlmostEqual(played[-1], box.line.value() / box.pace, delta=1)
            box.volume.mute_btn.click()
            self.assertEqual((box.volume.level(), box.volume.mute_btn.toolTip()), (0, "Sesi aç"))
            box.volume.line.setValue(40)
            self.assertEqual((round(box.volume.level(), 2), box.volume.mute_btn.toolTip()), (.16, "Sesi kapat"))
            self.until(lambda: box.voice.player.level < .2, "ses kısılmadı")
            box.volume.line.setValue(100)

    def test_a_silent_video_has_no_sound_button(self):
        box = self.player()
        QTest.qWait(200)
        self.assertTrue(box.volume.isHidden())

    def test_a_broken_file_is_told(self):
        self.file.write_bytes(b"bozuk")
        box = FilmBox(self.studio, str(self.file), "Deneme")
        self.addCleanup(box.reject)
        box.show()
        self.until(lambda: box.picture.note, "soylenmedi")
        self.assertEqual(box.picture.note, "Video açılamadı.")
        self.assertFalse(box.play_btn.isEnabled())
        QTest.keyClick(box, Qt.Key.Key_Space)
        QTest.keyClick(box, Qt.Key.Key_Right)

    def saved(self):
        from automation.reporting import save_report
        from automation.runner import timestamp
        report = {"id": "kosu", "root": str(self.project.root), "project": "Deneme", "suite": None, "environment": "local", "started": timestamp(), "ended": timestamp(), "status": "FAIL", "duration": 20, "cases": [self.case]}
        return save_report(self.project.path("reports"), report)

    def test_the_results_page_offers_the_video(self):
        self.saved()
        page = self.studio.results_page
        page.refresh("kosu")
        self.assertFalse(page.film_btn.isHidden())
        opened = []
        with patch("app.ui.components.film_view.show_film", lambda *given: opened.append(given)):
            page.film_btn.click()
            for name in ("Videoda göster", "Testte göster"):
                with patch("app.ui.steps.result_sheet.ResultSheet.exec", lambda sheet: next(item for item in sheet.findChildren(QPushButton) if item.text() == name).click()), \
                        patch.object(page, "show_in_test", lambda case, step: opened.append((case, "test", 0, 0, step["id"]))):
                    page.inspect(2)
        self.assertEqual([(given[1], given[4]) for given in opened], [(str(self.file), None), (str(self.file), 12), ("test", "3")])
        self.file.unlink()
        page.refresh("kosu")
        self.assertTrue(page.film_btn.isHidden())

    def test_the_test_page_offers_the_last_video(self):
        self.saved()
        page = self.studio.results_page
        page.refresh("kosu")
        self.project.save("test_cases/deneme.json", {"id": "deneme", "name": "Deneme", "mode": "steps", "steps": [{"id": str(number), "action": "runtime.wait", "params": {"seconds": 1}} for number in (1, 2, 3)]})
        self.studio.refresh_project()
        page.show_in_test(page.report["cases"][0])
        editor = self.studio.current_editor()
        self.assertFalse(editor.header.film_btn.isHidden())
        self.assertEqual([action[0] for action in editor.steps.result_actions(2, editor.steps.outcome(editor.steps.steps[2]))], ["Videoda göster"])
        editor.begin()
        self.assertTrue(editor.header.film_btn.isHidden())

    def test_a_video_moved_elsewhere_is_told(self):
        self.saved()
        self.file.unlink()
        with patch("app.ui.components.film_view.notify") as told:
            self.assertFalse(watch(self.studio, self.project, self.case, "Deneme"))
        self.assertIn("Video yerinde yok", told.call_args.args[2])

    def test_the_menu_opens_the_folder_and_tells_its_size(self):
        with patch.object(self.studio, "open_external") as opened, patch("app.ui.shell.studio.notify") as told:
            self.studio.weigh_films()
            self.assertRegex(self.studio.films_action.text(), r"^Ekran videoları klasörü \(\d+ MB\)$")
            self.studio.films_action.trigger()
            self.assertEqual(opened.call_args.args[0], self.project.path("screenshots"))
            self.file.unlink()
            self.studio.films_action.trigger()
        self.assertEqual((opened.call_count, told.call_count), (1, 1))

    def test_exports_carry_it_and_deleting_the_run_deletes_it(self):
        place = Path(self.saved())
        self.assertIn('<video controls preload="metadata" src="../screenshots/kosu/1.mp4"', place.with_suffix(".html").read_text(encoding="utf-8"))
        record = runs(self.project)[0]
        target = Path(self.config.name) / "sonuc.zip"
        export_run(self.project, record, target)
        with zipfile.ZipFile(target) as bundle:
            self.assertIn("kayitlar/1.mp4", bundle.namelist())
            self.assertIn('src="kayitlar/1.mp4"', bundle.read("rapor.html").decode("utf-8"))
        delete_run(self.project, record)
        self.assertFalse(self.file.exists())


class WriterTests(unittest.TestCase):
    def test_odd_and_large_frames_fit(self):
        import numpy as np
        for width, height, wanted in ((1367, 767, (1366, 766)), (3840, 2160, (1920, 1080)), (1080, 1920, (1080, 1920)), (90, 30, (90, 64))):
            size = film.fitted(width, height)
            self.assertEqual(size, wanted)
            planes = video_writer.planes_of(np.full((height, width, 4), 200, np.uint8), size)
            self.assertEqual(planes.shape, (size[1] * 3 // 2, size[0]))

    def test_a_pause_is_not_in_the_film(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as folder:
            resting, place = [], Path(folder) / "a.mp4"

            class Still:
                def __init__(self, scene):
                    pass

                def found(self):
                    return True

                def frame(self):
                    return np.full((64, 64, 4), 90, np.uint8)

                def close(self):
                    pass

            with patch.object(film, "ScreenSource", Still):
                made = film.Film(place, {}, False, lambda: bool(resting), self.fail)
                time.sleep(1)
                resting.append(1)
                time.sleep(1.5)
                resting.clear()
                time.sleep(1)
                self.assertTrue(made.finish(True))
            self.assertAlmostEqual(len(frames(place)) / video_writer.FPS, 2, delta=.4)

    def test_a_late_first_picture_does_not_shift_the_steps(self):
        import numpy as np

        class Slow:
            def __init__(self, scene):
                self.born = time.monotonic()

            def found(self):
                return True

            def frame(self):
                return np.full((64, 64, 4), 90, np.uint8) if time.monotonic() - self.born > 1 else None

            def close(self):
                pass

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, patch.object(film, "ScreenSource", Slow):
            place = Path(folder) / "gec.mp4"
            made = film.Film(place, {}, False, lambda: False, self.fail)
            time.sleep(.5)
            made.say("Bir")
            first = made.moment()
            time.sleep(1.2)
            made.say("İki")
            self.assertTrue(made.finish(True))
            self.assertAlmostEqual(first, .5, delta=.25)
            self.assertEqual((made.line(0), made.line(first + .1)), ("", "Bir"))
            self.assertAlmostEqual(len(frames(place)) / video_writer.FPS, 1.7, delta=.4)


if __name__ == "__main__":
    unittest.main()
