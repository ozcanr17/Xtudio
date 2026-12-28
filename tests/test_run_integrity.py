import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.bootstrap import prepare

prepare()
from app.projects.project import Project, new_step, read_json, write_text
from automation.errors import Cancelled, Frozen
from automation.runner import Control, Runner
from automation.reporting import DRAFT, MOST_STEPS, recover, save_draft, save_report, thinned
from automation.runtime import Runtime

LOG = {"message": "x"}


def step(action, target="", **params):
    extra = {key: params.pop(key) for key in ("timeout", "store", "condition", "level", "on_failure") if key in params}
    return new_step(action, target, params, **extra)


class Bed(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = Project.create(self.root / "proje", "Bütünlük")
        self.events = []

    def case(self, name, *steps, **extra):
        relative = self.project.create_case(name)
        data = read_json(self.project.path(relative))
        self.project.save(relative, {**data, "steps": list(steps), **extra})
        return relative

    def suite(self, *cases, **extra):
        relative = self.project.create_suite("Set")
        self.project.save(relative, {**read_json(self.project.path(relative)), "cases": list(cases), **extra})
        return relative

    def play(self, *cases, suite=None, control=None, **options):
        self.runner = Runner(self.project, headless=True, emit=self.events.append, control=control)
        return self.runner.run(cases=list(cases), suite_key=suite, **options)

    def logs(self):
        return [event["message"] for event in self.events if event["type"] == "log" and event["level"] == "INFO"]


class DataTests(Bed):
    def test_a_data_file_without_rows_is_an_error(self):
        write_text(self.project.path("resources/bos.csv"), "ad;yas\n")
        report, _ = self.play(self.case("Veri", step("runtime.log", **LOG), data="resources/bos.csv"))
        self.assertEqual((report["status"], len(report["cases"])), ("ERROR", 1))
        self.assertIn("satır yok", report["cases"][0]["message"])

    def test_one_missing_data_file_does_not_stop_the_others_or_the_closing_steps(self):
        first = self.case("Eksik", step("runtime.log", **LOG), data="resources/yok.csv")
        second = self.case("Saglam", step("runtime.log", message="saglam"))
        report, _ = self.play(suite=self.suite(first, second, teardown=[step("runtime.log", message="kapanis")]))
        self.assertEqual([case["status"] for case in report["cases"]], ["ERROR", "PASS"])
        self.assertEqual(self.logs(), ["saglam", "kapanis"])

    def test_column_names_with_spaces_and_missing_cells(self):
        write_text(self.project.path("resources/k.csv"), "Kullanıcı Adı;Şehir\nAyşe;İzmir\nAli\n")
        self.play(self.case("Veri", step("runtime.log", message="[${data.Kullanıcı Adı}|${data.Şehir}]"), data="resources/k.csv"))
        self.assertEqual(self.logs(), ["[Ayşe|İzmir]", "[Ali|]"])


class SuiteTests(Bed):
    def test_a_broken_test_is_named_and_the_rest_run(self):
        good, bad = self.case("Saglam", step("runtime.log", **LOG)), self.case("Bozuk")
        self.project.path(bad).write_text("{bozuk", encoding="utf-8")
        for found in (self.play(suite=self.suite(bad, good)), self.play(bad, good)):
            self.assertEqual([(case["name"], case["status"]) for case in found[0]["cases"]], [("Bozuk", "ERROR"), ("Saglam", "PASS")])
        self.assertEqual(self.play(good)[0]["status"], "PASS")

    def test_opening_steps_hand_their_variables_to_the_tests(self):
        suite = self.suite(self.case("A", step("runtime.log", message="${no}")), setup=[step("runtime.set", name="no", value="42")])
        self.assertEqual(self.play(suite=suite)[0]["status"], "PASS")
        self.assertEqual(self.logs(), ["42"])

    def test_closing_steps_run_after_failed_opening_steps(self):
        suite = self.suite(self.case("A", step("runtime.log", message="test")), setup=[step("assert.equal", expected="1", actual="2")], teardown=[step("runtime.log", message="kapanis")])
        report, _ = self.play(suite=suite)
        self.assertEqual((report["status"], self.logs()), ("ERROR", ["kapanis"]))
        self.assertEqual([entry["status"] for entry in report["cases"][0]["steps"]], ["FAIL"])

    def test_conditions_and_loops_work_in_opening_and_closing_steps(self):
        opening = [step("flow.if_value", left="1", compare="equal", right="2"), step("runtime.log", message="girmemeli", level=1),
                   step("flow.repeat", count=2), step("runtime.log", message="tur", level=1)]
        self.play(self.case("A", step("runtime.log", message="test"), setup=opening, teardown=opening))
        self.assertEqual(self.logs(), ["tur", "tur", "test", "tur", "tur"])

    def test_a_loop_gives_the_former_variable_back(self):
        loop = step("flow.each_value", name="satir", values="a, b")
        case = self.case("A", step("runtime.set", name="satir", value="eski"), loop, step("runtime.log", message="${satir}", level=1), step("runtime.log", message="${satir}"))
        report, _ = self.play(case)
        self.assertEqual((report["status"], self.logs()[-1]), ("PASS", "eski"), report["cases"][0]["message"])


class TimeTests(Bed):
    def test_the_limit_of_the_test_does_not_stretch_its_steps(self):
        given = []
        with patch.object(Runtime, "action", lambda runtime, name, target, params, timeout=None: given.append(timeout)):
            self.play(self.case("A", step("runtime.log", **LOG), step("runtime.log", timeout=2, **LOG), timeout=60))
            self.play(self.case("B", step("runtime.log", **LOG), timeout=4))
        self.assertEqual(given[:2], [10, 2])
        self.assertTrue(3 < given[2] <= 4)

    def test_stop_ends_a_long_wait_quickly(self):
        control = Control(self.events.append)
        threading.Timer(.5, control.command, ["stop"]).start()
        started = time.monotonic()
        report, _ = self.play(self.case("A", step("runtime.wait", seconds=30)), control=control)
        self.assertEqual(report["status"], "CANCELLED")
        self.assertLess(time.monotonic() - started, 4)


class ReportTests(Bed):
    def report(self, **extra):
        return {"id": "abc", "root": str(self.project.root), "project": "P", "suite": None, "environment": "local", "started": "2026-01-01T10:00:00+00:00", "ended": "2026-01-01T10:00:01+00:00",
                "duration": 1, "status": "PASS", "cases": [{"id": "1", "case_id": "A", "name": "A", "status": "PASS", "duration": 1, "message": "", "steps": [], **extra}]}

    def test_the_guard_waits_for_a_download_but_not_forever(self):
        runtime = Runtime(self.project, headless=True, emit=self.events.append)
        broken = []
        web = SimpleNamespace(saving=1, context=object(), break_free=lambda: broken.append(time.monotonic()))
        runtime._engines["web"] = web
        started = time.monotonic()
        with patch("automation.runtime.SAVING_LIMIT", 1), patch("automation.runtime.GUARD_BEAT", .05):
            with runtime.guarding("web", .2, {}, grace=0):
                time.sleep(.6)
                self.assertEqual(broken, [])
            with self.assertRaises(Frozen), runtime.guarding("web", .2, {}, grace=0):
                while not broken and time.monotonic() - started < 10:
                    time.sleep(.02)
                raise RuntimeError("kapandi")
        runtime._engines.clear()

    def test_a_note_from_the_browser_reaches_the_log(self):
        runtime = Runtime(self.project, headless=True, emit=self.events.append)
        runtime.secrets.add("gizli-deger")
        with patch("automation.web.Web.open"):
            runtime.web.tell("Bakılamadı gizli-deger")
        self.assertEqual([(event["level"], event["message"]) for event in self.events], [("WARNING", "Bakılamadı ***")])

    def test_strange_values_never_lose_the_report(self):
        odd = [{"id": "s", "index": 1, "description": "yarım \ud83d emoji \x00", "action": "a", "status": "PASS", "duration": float("inf"), "actual": {1: float("nan"), "n": {2, 3}}, "retries": []}]
        place = save_report(self.project.path("reports"), self.report(steps=odd))
        self.assertEqual(read_json(place)["cases"][0]["steps"][0]["duration"], "inf")
        self.assertEqual({path.suffix for path in place.parent.iterdir()}, {".json", ".html", ".csv", ".xml"})
        self.assertTrue(place.with_suffix(".csv").read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_one_failing_format_leaves_the_others(self):
        with patch("automation.reporting.page", side_effect=ValueError("bozuk")), patch("sys.stderr"):
            place = save_report(self.project.path("reports"), self.report())
        self.assertEqual({path.suffix for path in place.parent.iterdir()}, {".json", ".csv", ".xml"})

    def test_failed_steps_stay_in_a_very_long_test(self):
        steps = [{"id": str(index), "index": index, "status": "FAIL" if index == 4200 else "PASS", "description": "a"} for index in range(MOST_STEPS + 3000)]
        kept = thinned(steps)
        self.assertTrue(len(kept) <= MOST_STEPS + 2 and steps[4200] in kept and kept[-1] is steps[-1])
        self.assertEqual(sum(entry["index"] is None for entry in kept), 1)
        self.assertEqual(thinned(steps[:1500]), steps[:1500])

    def test_an_unfinished_run_comes_back(self):
        folder, drafts = self.project.path("reports"), []

        def note(event):
            if event["type"] == "case_end":
                drafts.append(len(list(folder.glob(f"*{DRAFT}"))))
        cases = [self.case(name, step("runtime.log", **LOG)) for name in "AB"]
        runner = Runner(self.project, headless=True, emit=note)
        _, place = runner.run(cases=cases)
        self.assertEqual((drafts, list(folder.glob(f"*{DRAFT}"))), ([1, 1], []))
        save_draft(folder, {**read_json(place), "id": "yarim", "status": "CANCELLED"})
        self.assertEqual(read_json(recover(folder, "yarim"))["status"], "CANCELLED")
        self.assertIsNone(recover(folder, "yarim"))

    def test_the_report_is_found_when_its_path_holds_a_hidden_value(self):
        self.project.save("variables/global.json", {"parola": "proje"})
        _, place = self.play(self.case("A", step("runtime.log", **LOG)))
        finished = next(event for event in self.events if event["type"] == "finished")
        self.assertEqual(Path(finished["report"]), place)


class PythonTests(Bed):
    def script(self, text):
        relative = self.project.create_case("Kod", "python")
        write_text(self.project.path(read_json(self.project.path(relative))["script"]), "import sys\nfrom automation import *\n" + text)
        return self.play(relative)[0]

    def test_exit_codes_mean_what_they_say(self):
        for text, status in (("sys.exit(0)", "PASS"), ("sys.exit()", "PASS"), ("sys.exit(3)", "ERROR"), ("sys.exit('olmadı')", "ERROR")):
            report = self.script(text + "\n")
            self.assertEqual(report["status"], status, text)
        self.assertEqual(report["cases"][0]["message"], "AutomationError: olmadı")


class Slow(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in {"/dosya", "/yavas", "/gecikmis"}:
            time.sleep(1.2 if self.path == "/gecikmis" else 0)
            self.send_response(200)
            self.send_header("Content-Disposition", "attachment; filename=rapor.txt")
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", "40")
            self.end_headers()
            for _ in range(8):
                try:
                    self.wfile.write(b"12345")
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(.7 if self.path == "/yavas" else .1)
            return
        if self.path == "/kopuk":
            self.close_connection = True
            return
        body = {"/bekleyen": "<title>Bekleyen</title><button id=b disabled onclick='window.basildi=1'>Sil</button><script>setTimeout(()=>document.getElementById('b').disabled=false,1500)</script>",
                "/sepet": "<title>Sepet</title><h1 id=baslik>Sepetim</h1><button id=yedek>Kalan</button>",
                "/giris": "<title>Giris</title><input id=parola type=password maxlength=4><input id=kod><button id=git onclick=\"document.cookie='oturum=cokgizlideger123'\">Git</button><button id=gec onclick=\"setTimeout(()=>location.href='/sepet',600)\">Gec</button>",
                "/": "<title>A</title><a id=i href=/dosya>indir</a><button id=don onclick='while(true){}'>Dondur</button><a id=y href=/yavas>yavas</a><button id=g onclick=\"setTimeout(()=>location.href='/gecikmis',150)\">gec</button><a id=b href=/gecikmis download>bag</a><a id=k href=/kopuk download>kopuk</a>"}.get(self.path, "yok")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_):
        pass


class BrowserTests(Bed):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/"

    def web(self, *steps, **extra):
        return self.case("Web", step("web.open", browser="chromium"), step("web.navigate", url=self.url), *steps, **extra)

    def click(self, name, **extra):
        return step("object.click", {"engine": "web", "locator": {"kind": "css", "value": name}}, **extra)

    def session(self, **more):
        return patch.dict(os.environ, {"RPA_STUDIO_WEB_SESSION": json.dumps({"download_folder": str(self.root / "inen"), **more})})

    def test_slow_downloads_with_the_same_name_are_all_kept(self):
        with self.session():
            report, _ = self.play(self.web(self.click("#i"), self.click("#i"), self.click("#y")))
        self.assertEqual(report["status"], "PASS", report["cases"][0]["message"])
        self.assertEqual([path.stat().st_size for path in (self.root / "inen").iterdir()], [40, 40, 40])

    def test_a_file_the_server_sends_late_is_kept(self):
        with self.session():
            report, _ = self.play(self.web(self.click("#g")))
        self.assertEqual(report["status"], "PASS", report["cases"][0]["message"])
        self.assertEqual([path.stat().st_size for path in (self.root / "inen").iterdir()], [40])

    def test_a_download_link_the_server_answers_late_is_kept(self):
        with self.session():
            report, _ = self.play(self.web(self.click("#b"), self.click("#b")))
        self.assertEqual(report["status"], "PASS", report["cases"][0]["message"])
        self.assertEqual([path.stat().st_size for path in (self.root / "inen").iterdir()], [40, 40])

    def test_a_download_link_that_brings_nothing_is_told(self):
        with self.session():
            report, _ = self.play(self.web(self.click("#k")))
        self.assertEqual(report["status"], "ERROR")
        self.assertIn("Dosya indirilemedi", report["cases"][0]["message"])
        with self.session(), patch("automation.web.DOWNLOAD_ANSWER", .1), patch("automation.web.DOWNLOAD_GRACE", 50):
            report, _ = self.play(self.web(self.click("#b")))
        self.assertEqual(report["status"], "PASS", report["cases"][0]["message"])
        self.assertIn("dosya gelmedi", json.dumps([report, self.events], ensure_ascii=False, default=str))

    def test_a_download_that_cannot_finish_is_told(self):
        with self.session(download_wait=.5):
            report, _ = self.play(self.web(self.click("#y")))
        self.assertEqual(report["status"], "ERROR")
        self.assertIn("indirilmesi", report["cases"][0]["message"])

    def test_stop_and_time_limit_work_on_a_frozen_page(self):
        control = Control(self.events.append)
        threading.Timer(5, control.command, ["stop"]).start()
        started = time.monotonic()
        with patch("automation.runtime.STOP_LIMIT", 1):
            report, _ = self.play(self.web(self.click("#don", timeout=60)), control=control)
        self.assertEqual(report["status"], "CANCELLED")
        self.assertLess(time.monotonic() - started, 14)
        with patch("automation.runtime.RESPONSE_LIMIT", 1), patch("automation.runner.LOOK_LIMIT", 2):
            report, _ = self.play(self.web(self.click("#don", timeout=1), step("web.title", timeout=1), step("runtime.log", **LOG), run={"on_failure": "continue"}))
        self.assertEqual(report["status"], "ERROR")
        self.assertTrue(any("yanıt vermeyi bıraktı" in str(entry.get("message")) for entry in report["cases"][0]["steps"]), [entry.get("message") for entry in report["cases"][0]["steps"]])


    def test_a_stopped_draft_never_clicks_later(self):
        from app.browser.inspector_backend import InspectorWorker

        worker = InspectorWorker()
        self.addCleanup(worker.process, "shutdown", None)
        worker.process("replay_begin", {"project": str(self.project.root), "browser": "chromium", "session": {}})
        run = lambda action, target="", **params: worker.process("replay_step", {"action": action, "target": target, "params": params, "timeout": 5, "shots": "never"})
        run("web.navigate", url=self.url + "bekleyen")
        threading.Timer(.5, worker.cancelled.set).start()
        started = time.monotonic()
        with self.assertRaises(Cancelled):
            run("object.click", {"engine": "web", "locator": {"kind": "css", "value": "#b"}})
        self.assertLess(time.monotonic() - started, 1.2)
        page = worker.replay_runtime.web.page
        page.wait_for_timeout(1500)
        self.assertEqual(page.evaluate("[document.getElementById('b').disabled, window.basildi === undefined]"), [False, True])


class TruthTests(BrowserTests):
    test_slow_downloads_with_the_same_name_are_all_kept = test_a_download_that_cannot_finish_is_told = None
    test_stop_and_time_limit_work_on_a_frozen_page = test_a_stopped_draft_never_clicks_later = None
    test_a_download_link_the_server_answers_late_is_kept = test_a_download_link_that_brings_nothing_is_told = None

    def item(self, key, page, selector, alternatives=(), **metadata):
        self.project.capture_object("web", key, {"kind": "css", "value": selector}, {"page_url": self.url + page, "name": key, **metadata}, [{"kind": "css", "value": value} for value in alternatives])
        return f"web.{key}"

    def start(self, page, *steps, **extra):
        relative = self.case("Sayfa", step("web.open", browser="chromium"), step("web.navigate", url=self.url + page), *steps, **extra)
        report, place = self.play(relative)
        return report, report["cases"][0]["steps"][2:], place

    def test_a_check_never_opens_the_page_it_expects(self):
        title = self.item("Baslik", "sepet", "#baslik")
        report, steps, _ = self.start("giris", step("assert.visible", title, timeout=1))
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("sayfası açık değil", steps[0]["message"])
        self.assertIn("/giris", steps[0]["message"])
        self.assertEqual(self.start("giris", step("assert.hidden", title, timeout=1), step("web.url", store="yer"), step("runtime.log", message="${yer}"))[0]["status"], "PASS")

    def test_a_check_waits_for_the_page_to_arrive(self):
        title, button = self.item("Baslik", "sepet", "#baslik"), self.item("Gec", "giris", "#gec")
        report, steps, _ = self.start("giris", step("object.click", button), step("assert.text", title, expected="Sepetim", timeout=5), step("assert.url", expected=self.url + "sepet"))
        self.assertEqual(report["status"], "PASS", [entry.get("message") for entry in steps])

    def test_hidden_looks_at_every_selector(self):
        kept = self.item("Kalan", "sepet", "#yok", ["#yedek"])
        report, steps, _ = self.start("sepet", step("object.wait_hidden", kept, timeout=1))
        self.assertEqual(report["status"], "ERROR")
        self.assertIn("hâlâ", steps[0]["message"])

    def test_a_closed_browser_is_not_an_unmet_condition(self):
        condition = step("object.visible", self.item("Baslik", "sepet", "#baslik"), condition=True, timeout=1)
        def shut(event):
            web = self.runner.runtime.web if event["type"] == "step_start" and event["index"] == 3 else None
            if ended and web:
                web.break_free()
                while not web.vanished():
                    time.sleep(.05)
        for ended in (False, True):
            self.events = type("Kayit", (list,), {"append": lambda _, event: shut(event)})()
            report, _, _ = self.start("sepet", condition, step("runtime.log", level=1, **LOG))
            self.assertEqual(report["status"], "ERROR" if ended else "PASS")

    def everything(self, place):
        return "".join(path.read_text(encoding="utf-8", errors="replace") for path in place.parent.iterdir() if path.is_file()) + json.dumps(self.events, ensure_ascii=False)

    def test_a_password_is_never_written_to_a_report(self):
        secret = "CokGizli!2026"
        plain, field = self.item("Kod", "giris", "#kod", sensitive=True), self.item("Giris parolasi", "giris", "#parola")
        for steps in ((step("object.write", field, value=secret, timeout=1),), (step("object.write", plain, value=secret), step("object.read_value", plain), step("assert.value", plain, expected="x", timeout=.5)),
                      (step("object.write", self.item("Yok", "giris", "#yok", sensitive=True), value=secret, timeout=.5),)):
            _, _, place = self.start("giris", *steps, run={"on_failure": "continue"})
            self.assertNotIn(secret, self.everything(place))

    def test_a_cookie_is_never_written_to_a_report(self):
        report, _, place = self.start("giris", step("object.click", self.item("Git", "giris", "#git")), step("web.storage", area="cookies", store="c"), step("runtime.log", message="${c}"))
        self.assertEqual(report["status"], "PASS", report["cases"][0]["message"])
        self.assertNotIn("cokgizlideger123", self.everything(place))


if __name__ == "__main__":
    unittest.main()
