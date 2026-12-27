import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import url2pathname

from app.bootstrap import ROOT, prepare
prepare()

import psutil
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from app.browser.browser_targets import browsers
from app.projects.project import Project, new_step, read_json
from automation.runner import Runner
from test_feedback import StudioCase

PAGE = """<!doctype html><title>Uzun test</title><input id=ad><button id=b onclick="document.querySelector('#s').textContent=Number(s.textContent)+1">Artır</button><p id=s>0</p>
<textarea id=n></textarea>"""


def css(value):
    return {"engine": "web", "locator": {"kind": "css", "value": value}}


def step(action, target="", identifier="", **params):
    return {**new_step(action, target, params=params), **({"id": identifier} if identifier else {})}


def opening(address):
    return [step("web.open", browser="chrome"), step("web.navigate", url=address)]


class FirstStartTests(unittest.TestCase):
    def start(self, *arguments, prepare=lambda folder: None):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        prepare(self.folder)
        done = subprocess.run([sys.executable, "-m", "tests.fresh_start", str(self.folder), "--smoke", *map(str, arguments)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "RPA_STUDIO_TEST_RIGHT_MONITOR": "1"}, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual((done.returncode, done.stderr.strip()), (0, ""))
        told = self.folder / "told.txt"
        return told.read_text(encoding="utf-8") if told.is_file() else ""

    def settings(self, folder, **values):
        place = folder / "Xtudio" / "Xtudio.ini"
        place.parent.mkdir(parents=True)
        place.write_text("[General]\n" + "".join(f"{name}={value}\n" for name, value in values.items()), encoding="utf-8")

    def test_without_any_settings(self):
        self.assertEqual(self.start(), "")

    def test_with_meaningless_settings(self):
        self.start(prepare=lambda folder: self.settings(folder, run_shots="xyz", run_video="17", run_pace="hizli", run_keep="cok", web_browser="netscape", web_zoom="abc", web_size="9x", web_screen="\\\\\\\\.\\\\YOK",
                                                        geometry="bozuk", language="xx", font="-5", web_quiet_prompts="belki", highlight_color="mor", highlight_seconds="uzun", project="C:/yok/boyle/klasor"))

    def test_with_a_project_that_is_gone(self):
        self.assertRegex(self.start("C:/yok/boyle/bir/proje"), "[Pp]roje")

    def test_with_a_broken_project_and_broken_files(self):
        def spoil(folder):
            project = Project.create(folder / "proje", "Bozuk")
            project.path("test_cases/a.json").write_bytes(b"\x00\xff{")
            project.path("configuration/browser.json").write_text("[", encoding="utf-8")
            project.path(".studio").mkdir(exist_ok=True)
            project.path(".studio/draft.json").write_text("{", encoding="utf-8")
            (folder / "passwords.json").write_text("[1,", encoding="utf-8")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            spoil(Path(place))
            self.start(Path(place) / "proje")
            (Path(place) / "proje/project.json").write_text("", encoding="utf-8")
            self.assertRegex(self.start(Path(place) / "proje"), "[Pp]roje")


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class RunningTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.page = Path(self.config.name) / "sayfa.html"
        self.page.write_text(PAGE, encoding="utf-8")
        self.addCleanup(lambda: self.studio.is_running() and self.studio.force_stop())

    def open_test(self, steps):
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "steps": steps})
        self.studio.refresh_project()
        self.editor = self.studio.open_editor(self.case) or self.studio.current_editor()
        return self.editor

    def until(self, ready, what, seconds=30):
        deadline = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), deadline, f"{what}: {self.studio.execution_log.toPlainText()[-800:]} {self.studio.console.toPlainText()[-800:]}")
            QTest.qWait(10)

    def run_test(self):
        self.studio.run()
        self.until(self.studio.is_running, "baslamadi")

    def helpers(self):
        return {item.pid for item in psutil.Process().children(recursive=True) if "chrome" in item.name().lower()}

    def test_a_long_test_keeps_the_window_alive(self):
        rounds = [step("object.write", css("#ad"), f"yaz{index}", value=f"deger {index}") if index % 3 == 0 else step("object.click", css("#b"), f"bas{index}") if index % 3 == 1 else
                  step("assert.value", css("#ad"), f"bak{index}", expected=f"deger {index - 2}") for index in range(150)]
        editor = self.open_test([*opening(self.page.as_uri()), *rounds])
        beats, beat = [], QTimer()
        beat.timeout.connect(lambda: beats.append(time.monotonic()))
        beat.start(10)
        self.run_test()
        self.until(lambda: not self.studio.is_running(), "bitmedi", 80)
        beat.stop()
        self.assertEqual(editor.outcome["status"], "PASS", editor.outcome)
        self.assertEqual([editor.steps.results[item["id"]]["status"] for item in editor.steps.steps], ["PASS"] * 152)
        self.assertLess(max(after - before for before, after in zip(beats, beats[1:])), .7)
        self.assertEqual(len(read_json(Path(self.studio.last_report))["cases"][0]["steps"]), 152)

    def test_stop_ends_the_run_keeps_the_video_and_a_new_run_starts(self):
        editor = self.open_test([*opening(self.page.as_uri()), step("runtime.wait", identifier="bekle", seconds=60), step("object.click", css("#b"), "bas")])
        self.run_test()
        self.until(lambda: (editor.steps.results.get("bekle") or {}).get("status") == "RUNNING", "beklemeye gelmedi")
        QTest.qWait(1200)
        self.assertTrue(self.helpers())
        self.studio.stop()
        started = time.monotonic()
        self.until(lambda: not self.studio.is_running(), "durmadi")
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual((editor.outcome["status"], editor.steps.results["bekle"]["status"], editor.steps.results.get("bas")), ("CANCELLED", "CANCELLED", None))
        self.until(lambda: not self.helpers(), "tarayici acik kaldi", 5)
        self.assertFalse(editor.header.film_btn.isHidden())
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "steps": opening(self.page.as_uri())})
        self.open_test(opening(self.page.as_uri()))
        self.run_test()
        self.until(lambda: not self.studio.is_running(), "ikinci kosu bitmedi")
        self.assertEqual(self.studio.current_editor().outcome["status"], "PASS")

    def test_a_killed_run_is_told_and_the_window_recovers(self):
        editor = self.open_test([*opening(self.page.as_uri()), step("runtime.wait", identifier="bekle", seconds=60)])
        self.run_test()
        self.until(lambda: (editor.steps.results.get("bekle") or {}).get("status") == "RUNNING", "beklemeye gelmedi")
        psutil.Process(self.studio.worker.processId()).kill()
        self.until(lambda: not self.studio.is_running(), "farkedilmedi")
        QTest.qWait(200)
        self.assertFalse(editor.running)
        self.assertNotIn("RUNNING", {item["status"] for item in editor.steps.results.values()})
        self.assertTrue(self.studio.run_action.isEnabled() if hasattr(self.studio, "run_action") else True)
        self.until(lambda: not self.helpers(), "tarayici acik kaldi", 8)


class BrokenFileTests(StudioCase):
    def test_the_sample_address_is_there_without_a_sample_project(self):
        next(item for item in self.studio.inspector.findChildren(QPushButton) if item.text() == "Örnek adresi doldur").click()
        address = self.studio.inspector.url.text()
        self.assertTrue(address.startswith("file:///") and Path(url2pathname(urlsplit(address).path)).is_file(), address)

    def test_an_unreadable_test_and_draft_are_told_and_kept(self):
        other = Project.create(Path(self.config.name) / "bozuk", "Bozuk")
        other.create_case("Saglam")
        other.path("test_cases/a.json").write_bytes(b"\x00\xff{")
        other.path(".studio").mkdir(exist_ok=True)
        other.path(".studio/draft.json").write_text('{"yarim', encoding="utf-8")
        for _ in range(2):
            self.studio.open_project(other.root)
            self.assertIn("a.json", self.studio.footer.note.toolTip() + self.studio.footer.note.text())
            self.studio.open_project(self.project.root)
        self.studio.open_project(other.root)
        item = next(item for item in self.studio.test_list.items() if item.text(0) == "a")
        self.assertIn("okunamadı", item.toolTip(0))
        kept = [path.read_text(encoding="utf-8") for path in other.path(".studio").glob("draft.bozuk-*.json")]
        self.assertEqual(kept, ['{"yarim'])


class EnduranceTests(unittest.TestCase):
    @unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
    def test_memory_stays_level_over_many_rounds(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            project = Project.create(Path(folder) / "proje", "Bellek")
            (Path(folder) / "sayfa.html").write_text(PAGE, encoding="utf-8")
            steps = [*opening((Path(folder) / "sayfa.html").as_uri()), {**step("flow.repeat", identifier="tekrar", count=350)},
                     {**step("object.write", css("#ad"), "yaz", value="x" * 200), "level": 1}, {**step("object.click", css("#b"), "bas"), "level": 1}, {**step("object.read_text", css("#s"), "oku"), "level": 1}]
            project.save("test_cases/uzun.json", {"id": "uzun", "name": "Uzun", "mode": "steps", "steps": steps})
            worker = subprocess.Popen([sys.executable, "-m", "automation", "run", "--project", str(project.root), "--test-case", "test_cases/uzun.json", "--headless"], cwd=ROOT,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env={**os.environ, "RPA_STUDIO_RUN_OPTIONS": json.dumps({"video": "all"})})
            sizes, process = [], psutil.Process(worker.pid)
            deadline = time.monotonic() + 240
            while worker.poll() is None:
                self.assertLess(time.monotonic(), deadline, "bitmedi")
                try:
                    sizes.append(process.memory_info().rss / 2 ** 20)
                except psutil.Error:
                    break
                time.sleep(.25)
            worker.communicate()
            self.assertEqual(worker.returncode, 0)
            third = len(sizes) // 3
            self.assertGreater(third, 6)
            growth = sum(sizes[-third:-1]) / (third - 1) - sum(sizes[third:2 * third]) / third
            self.assertLess(growth, 40, [round(size) for size in sizes[::8]])


class MissingPartTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "proje", "Eksik")

    def run_steps(self, *steps):
        self.project.save("test_cases/eksik.json", {"id": "eksik", "name": "Eksik", "mode": "steps", "failure_policy": "continue", "steps": list(steps)})
        report, _ = Runner(self.project, headless=True).run(cases=["test_cases/eksik.json"])
        return report["cases"][0]["steps"]

    def told(self, result):
        from automation.messages import explain
        self.assertIn(result["status"], {"FAIL", "ERROR"})
        text = explain(result["message"])
        self.assertNotRegex(text, r"Error|Exception|Traceback|HRESULT|0x|None")
        return text

    def test_without_a_browser(self):
        nowhere = str(self.project.root)
        with patch.dict(os.environ, {name: nowhere for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "PLAYWRIGHT_BROWSERS_PATH", "HOMEDRIVE")}):
            opened, logged = self.run_steps(step("web.open", browser="chrome-beta"), step("runtime.log", message="surer"))
        self.assertIn("arayıcı", self.told(opened))
        self.assertEqual(logged["status"], "PASS")

    def test_without_a_text_reader(self):
        from automation.errors import AutomationError
        from automation.screen_text import ScreenText
        with patch.object(ScreenText, "lines", side_effect=AutomationError("Windows text reader did not answer.")):
            read, logged = self.run_steps(step("vision.ocr"), step("runtime.log", message="surer"))
        self.assertRegex(self.told(read), "[Yy]azı")
        self.assertEqual(logged["status"], "PASS")

    def test_without_a_sound_device(self):
        from automation.errors import AutomationError
        with patch("automation.audio.measure", side_effect=AutomationError("Windows has no default render endpoint.")):
            heard, logged = self.run_steps(step("audio.signal", seconds=1), step("runtime.log", message="surer"))
        self.assertRegex(self.told(heard), "[Ss]es")
        self.assertEqual(logged["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
