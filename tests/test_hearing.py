import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

import numpy as np

from app.projects.image_links import bring, lack
from app.projects.project import Project, ProjectError, new_id, new_step, read_json
from app.projects.sound_store import delete_sound, replace_sound, save_sound, sound_of
from automation import hearing
from automation.app_sound import BROWSER, Family
from automation.errors import AssertionFailure, ComputerError
from automation.hearing import RATE, Ear, Listener, Voice, bounds, listening, read_sound, write_sound
from automation.messages import explain
from automation.names import CodeNames
from automation.operations import registry
from automation.runtime import Runtime
from automation.script import generate, parse, reconcile
from PySide6.QtWidgets import QApplication
from app.ui.steps.operation_form import FieldEditor
from app.ui.steps.step_clipboard import embedded, linked
from app.ui.steps.step_view import operation_text
from test_feedback import StudioCase

CHECK = "windows_sesini_dogrula"


def tune(*notes, length=.35, loud=.4):
    time_line = np.arange(int(length * RATE)) / RATE
    return np.concatenate([loud * np.exp(-6 * time_line) * (np.sin(2 * np.pi * note * time_line) + .5 * np.sin(2 * np.pi * note * 2.01 * time_line)) for note in notes]).astype(np.float32)


def silence(seconds):
    return np.zeros(int(seconds * RATE), np.float32)


BELL, OTHER = tune(660, 880, 1320), tune(523, 415, 1040)


def heard(*parts, behind=0):
    samples = np.concatenate(parts)
    with patch.object(Listener, "listen", lambda listener: listener):
        ear = Ear()
    ear.began -= len(samples) / RATE - behind
    for start in range(0, len(samples), 4800):
        ear.tracks[0].receive(samples[start:start + 4800])
    return ear


def check(**values):
    operation = registry()[CHECK]
    action, params = operation.build({**operation.defaults(), **values})
    return new_step(action, params=params)


class ListeningTests(unittest.TestCase):
    def score(self, *parts, within=.1):
        ear = heard(silence(.5), *parts, silence(3), behind=2)
        return ear.hunt(Voice(BELL), 0, within, .8)

    def test_the_same_sound_is_recognised_at_any_level(self):
        for level in (1, .1, .01):
            found = self.score(BELL * level)
            self.assertGreater(found["score"], .95, level)
            self.assertTrue(found["loud"])

    def test_it_is_recognised_through_noise(self):
        noise = np.random.default_rng(3).normal(0, .02, len(BELL)).astype(np.float32)
        self.assertGreater(self.score(BELL + noise)["score"], .85)

    def test_another_sound_is_not_mistaken_for_it(self):
        self.assertLess(self.score(OTHER)["score"], .75)

    def test_silence_is_told_apart(self):
        found = self.score(silence(1))
        self.assertFalse(found["loud"])
        self.assertLess(found["score"], .1)

    def test_a_long_history_keeps_only_its_end(self):
        with patch.object(hearing, "KEPT", 2):
            ear = heard(BELL, silence(5))
        kept = ear.tracks[0].blocks
        self.assertGreater(kept[0][0], 0)
        self.assertLessEqual(ear.count - kept[0][0], 2 * RATE + 4800)

    def test_edges_leave_the_silence_out(self):
        start, end = bounds(np.concatenate([silence(1), BELL, silence(1)]))
        self.assertAlmostEqual(start, .95, delta=.03)
        self.assertLess(end, 2.2)
        self.assertIsNone(bounds(silence(1)))

    def test_a_file_reads_back_as_it_was(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "zil.wav"
            write_sound(path, BELL)
            self.assertLess(np.abs(read_sound(path) - BELL * .7 / np.abs(BELL).max()).max(), .001)
            path.write_bytes(b"bozuk")
            with self.assertRaises(ComputerError):
                read_sound(path)


class SoundCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.project = Project.create(self.folder / "bir", "Ses")
        self.sound = save_sound(self.project, "Zil", np.concatenate([silence(.5), BELL, silence(.5)]))
        self.runtime = Runtime(self.project)
        self.addCleanup(self.runtime.close)

    def assertion(self, ear, **values):
        step = check(**{"ses": self.sound, "bekleme": .1, **values})
        self.runtime.ears[""], self.runtime.acted = ear, ear.began
        return self.runtime.action(step["action"], step["target"], step["params"])

    def test_the_recorded_sound_is_expected(self):
        ear = heard(silence(.5), BELL, silence(3), behind=2)
        self.assertTrue(self.assertion(ear, beklenen_deger="kayitli")["passed"])
        with self.assertRaises(AssertionFailure) as caught:
            self.assertion(ear, beklenen_deger="kayitsiz")
        self.assertIn("bu sürede çaldı", str(caught.exception))

    def test_it_says_what_was_heard_instead(self):
        for parts, words in ((OTHER, "En çok benzeyen ses"), (silence(1), "hiç ses çıkmadı")):
            ear = heard(silence(.5), parts, silence(3), behind=2)
            self.assertTrue(self.assertion(ear, beklenen_deger="kayitsiz")["passed"])
            with self.assertRaises(AssertionFailure) as caught:
                self.assertion(ear, beklenen_deger="kayitli")
            self.assertIn(words, str(caught.exception))

    def test_an_earlier_sound_counts_only_when_asked(self):
        ear = heard(silence(.5), BELL, silence(4), behind=2)
        self.assertTrue(self.assertion(ear, beklenen_deger="kayitli", ne_zamandan="test_basi")["passed"])
        self.assertTrue(self.assertion(ear, beklenen_deger="kayitsiz", ne_zamandan="bu_adim")["passed"])

    def test_the_step_survives_the_code_view(self):
        names = CodeNames(self.project)
        for values in ({"beklenen_deger": "kayitli", "ses": self.sound, "bekleme": 4}, {"beklenen_deger": "sessiz", "sure": 3}, {"beklenen_deger": "caliyor", "en_az_sure": 1.5}):
            step = check(**values)
            statements, issues = parse(generate("Ses", [step], names), names)
            self.assertEqual(issues, [])
            after = reconcile([step], statements, names, new_id, lambda entry: "", {})
            self.assertEqual([item["params"] for item in after], [step["params"]])

    def test_the_row_tells_which_sound(self):
        text = operation_text(check(beklenen_deger="kayitli", ses=self.sound))
        self.assertIn("“Zil”", text)
        self.assertIn("10 sn", text)

    def test_the_run_knows_when_to_listen(self):
        steps = [check(beklenen_deger="kayitli", ses=self.sound)]
        self.assertEqual(listening(self.project, {"steps": steps}), (True, {""}))
        self.assertEqual(listening(self.project, {"steps": [check()]}), (True, set()))
        self.assertEqual(listening(self.project, {"steps": [{**steps[0], "enabled": False}]}), (False, set()))
        self.project.save("shared_steps/ortak.json", {"id": "ortak1", "key": "ortak", "name": "Ortak", "steps": steps})
        self.assertEqual(listening(self.project, {"steps": [new_step("flow.shared", params={"shared": "ortak1"})]}), (True, {""}))

    def test_files_follow_their_record(self):
        record = read_json(self.project.path(self.sound))
        replace_sound(self.project, self.sound, record, OTHER)
        renewed = read_json(self.project.path(self.sound))
        self.assertEqual(renewed["id"], record["id"])
        self.assertFalse(renewed["file"] != record["file"] and self.project.path(record["file"]).exists())
        copy = self.project.duplicate(self.sound)
        delete_sound(self.project, self.sound, renewed)
        self.assertTrue(self.project.path(renewed["file"]).is_file())
        delete_sound(self.project, copy, renewed)
        self.assertFalse(self.project.path(renewed["file"]).exists())

    def test_a_silent_recording_is_refused(self):
        with self.assertRaises(ProjectError):
            sound_of(silence(2))
        with self.assertRaises(ProjectError):
            save_sound(self.project, "Boş", silence(2))
        self.assertEqual(len(self.project.catalog("sounds")), 1)

    def test_the_sound_moves_with_its_step(self):
        other, step = Project.create(self.folder / "iki", "Başka"), check(beklenen_deger="kayitli", ses=self.sound)
        self.assertIn("projede bulunamadı", lack(other, step))
        moved = bring(other, step, [str(self.project.root)])
        self.assertEqual(lack(other, moved), "")
        record = read_json(other.path(moved["params"]["sound"]))
        self.assertTrue(other.path(record["file"]).is_file())
        self.assertEqual(bring(other, step, [str(self.project.root)])["params"]["sound"], moved["params"]["sound"])


class ChosenAppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.project = Project.create(folder.name, "Ses")

    def test_children_are_heard_through_their_parent(self):
        parents = {10: 1, 11: 10, 12: 10, 20: 1}
        family = Family("chrome.exe")
        with patch.object(Family, "matching", lambda _: set(parents)), patch.object(Family, "parent", lambda _, process: parents[process]):
            self.assertEqual(family.heads(), {10, 20})

    def test_the_browser_of_the_test_is_found_by_its_owners(self):
        self.assertEqual(Family(BROWSER, lambda: [os.getpid(), 0, None]).heads(), {os.getpid()})
        self.assertEqual(Family(BROWSER).heads(), set())

    def test_two_parts_of_an_app_are_heard_together(self):
        with patch.object(Listener, "listen", lambda listener: listener), patch.object(Family, "heads", lambda _: {1, 2}):
            ear = Ear("oynatici.exe")
        self.addCleanup(ear.close)
        for track, samples in zip(ear.tracks, (np.concatenate([BELL, silence(1)]), np.concatenate([silence(.5), OTHER, silence(1)]))):
            track.blocks.clear()
            track.count = 0
            track.receive(samples)
        self.assertEqual(ear.count, min(track.count for track in ear.tracks))
        self.assertAlmostEqual(float(np.abs(ear.read(0, RATE // 4) - BELL[:RATE // 4]).max()), 0, delta=.01)
        self.assertGreater(float(np.abs(ear.read(0, len(BELL)) - BELL).max()), .1)

    def test_an_app_that_is_not_open_never_passes(self):
        sound = save_sound(self.project, "Zil", BELL)
        runtime = Runtime(self.project)
        self.addCleanup(runtime.close)
        for place, words in (("boyle-bir-uygulama-yok.exe", "açık değil"), ("tarayici", "açtığı tarayıcı yok")):
            for expected in ("kayitli", "kayitsiz"):
                step = check(beklenen_deger=expected, ses=sound, bekleme=.1, surec_adi_veya_pid=place)
                with self.assertRaises(ComputerError) as caught:
                    runtime.action(step["action"], step["target"], step["params"])
                self.assertIn(words, explain(caught.exception))

    def test_the_chosen_app_is_kept(self):
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        operation = registry()[CHECK]
        with patch("app.ui.steps.operation_form.running_programs", return_value=["chrome.exe", "zoom.exe"]):
            field = FieldEditor(operation.field("surec_adi_veya_pid"), operation)
            for text, value in (("chrome.exe", "chrome.exe"), ("Testin tarayıcısı", "tarayici"), ("Bütün bilgisayar", None)):
                field.fill_programs()
                field.editor.setCurrentIndex(field.editor.findText(text))
                self.assertEqual(field.value(), value)
                field.set(value)
                field.fill_programs()
                self.assertEqual(field.value(), value)
            field.set("kapali.exe")
            field.fill_programs()
            self.assertEqual(field.value(), "kapali.exe")

    def test_the_run_knows_whom_to_listen_to(self):
        steps = [check(beklenen_deger="kayitli", ses="sounds/a.json", surec_adi_veya_pid=place) for place in ("tarayici", "zoom.exe", "${uygulama}")]
        self.assertEqual(listening(self.project, {"steps": steps}), (True, {BROWSER, "zoom.exe"}))


class SoundPageTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.page = self.studio.images_page
        self.studio.pages.setCurrentWidget(self.page)
        self.page.folders.button(2).click()

    def record(self, samples):
        with patch.object(type(self.studio), "record_sound", return_value=samples):
            self.page.sound_btn.click()

    def test_a_sound_is_recorded_trimmed_and_used(self):
        self.record(np.concatenate([silence(.5), BELL, silence(.5)]))
        self.assertEqual(self.page.relative, "sounds/ses_1.json")
        self.assertEqual(self.page.pages.currentIndex(), 3)
        self.page.wave.trimmed.emit(.6, 1.2)
        self.assertEqual((self.page.record["start"], self.page.record["end"]), (.6, 1.2))
        self.studio.open_editor(self.case)
        self.page.add_to_test()
        step = self.studio.current_editor().steps.steps[-1]
        self.assertEqual((step["params"]["expected"], step["params"]["sound"]), ("match", self.page.relative))
        self.assertIn("Arama", self.page.used_text())

    def test_a_cancelled_recording_leaves_nothing(self):
        self.record(None)
        self.assertEqual(self.project.catalog("sounds"), [])

    def test_the_name_changes_without_breaking_the_step(self):
        self.record(BELL)
        self.page.sound_name.setText("Bildirim")
        self.page.rename()
        self.assertEqual(self.page.record["name"], "Bildirim")
        self.assertEqual(lack(self.project, check(beklenen_deger="kayitli", ses=self.page.relative)), "")

    def test_a_step_pasted_into_another_project_brings_its_sound(self):
        self.record(BELL)
        other = Project.create(Path(self.config.name) / "öteki", "Öteki")
        save_sound(other, "ses_1", OTHER)
        step = linked(other, embedded(self.project, check(beklenen_deger="kayitli", ses=self.page.relative)))
        self.assertNotIn("heard_in", step)
        self.assertEqual(read_json(other.path(step["params"]["sound"]))["id"], self.page.record["id"])


if __name__ == "__main__":
    unittest.main()
