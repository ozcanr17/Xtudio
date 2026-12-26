import threading
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.projects.project import Project, new_id, new_step
from automation.diagnosis import History, diagnose, stamp
from automation.names import relocated
from automation.reporting import stability
from automation.runner import Runner

BUTTON = '<button id="{}" onclick="{}">{}</button>'


class Site(BaseHTTPRequestHandler):
    pages = {}

    def do_GET(self):
        status, body = self.pages.get(self.path.split("?")[0], (404, "yok"))
        body = f"<!doctype html><meta charset=utf-8><link rel=icon href=data:,><title>Site</title>{body}".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        return


class DiagnosisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.root = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "p")
        self.case = new_id()
        self.steps = [new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": self.root + "/"}),
                      new_step("object.click", {"engine": "web", "locator": {"kind": "id", "value": "git"}}),
                      {**new_step("object.click", {"engine": "web", "locator": {"kind": "css", "value": "#sepet", "expectedText": "Sepete ekle", "expectedTag": "button"}}), "timeout": 1},
                      {**new_step("assert.text", {"engine": "web", "locator": {"kind": "css", "value": "h1"}}, {"expected": "Hoş geldin"}), "timeout": 1}]
        self.healthy()

    def healthy(self):
        Site.pages = {"/": (200, BUTTON.format("git", "location.href='/urun'", "Git")),
                      "/urun": (200, "<h1>Hoş geldin</h1>" + BUTTON.format("sepet", "this.textContent='Eklendi'", "Sepete ekle"))}

    def run_case(self, **options):
        relative = f"test_cases/{self.case}.json"
        self.project.save(relative, {"id": self.case, "name": "Deneme", "mode": "steps", "steps": self.steps})
        self.report, _ = Runner(self.project, headless=True).run(cases=[relative], **options)
        return next((step for step in self.report["cases"][0]["steps"] if step["status"] in {"FAIL", "ERROR"}), None)

    def source(self, **pages):
        self.healthy()
        Site.pages.update(pages)
        step = self.run_case()
        return step["index"], step["diagnosis"]["source"], step["diagnosis"]["text"]

    def test_a_changed_site_is_told_from_our_own_mistakes(self):
        self.assertIsNone(self.run_case())
        shop = "/urun"
        index, source, text = self.source(**{shop: (200, "<h1>Hoş geldin</h1><p>Tükendi</p>")})
        self.assertEqual((index, source), (4, "site"))
        self.assertIn("Sepete ekle", text)
        self.assertEqual(self.source(**{shop: (200, "<h1>Hoş geldin</h1><b>Sepete ekle</b>")})[:2], (4, "site"))
        index, source, text = self.source(**{shop: (200, "<h1>Merhaba</h1>" + BUTTON.format("sepet", "", "Sepete ekle"))})
        self.assertEqual((index, source), (5, "value"))
        self.assertIn("Merhaba", text)
        self.assertEqual(self.source(**{shop: (500, "Hata")})[:2], (4, "server"))
        self.assertEqual(self.source(**{shop: (200, "Robot olmadığınızı doğrulayın")})[:2], (4, "cover"))
        self.assertEqual(self.source(**{"/": (200, BUTTON.format("git", "location.href='/giris'", "Git")), "/giris": (200, "<input type=password>")})[:2], (4, "page"))
        index, source, text = self.source(**{"/": (200, BUTTON.format("git", "", "Git"))})
        self.assertEqual((index, source), (4, "page"))
        self.assertIn("3. adımdaki tıklama", text)
        self.steps[3]["target"]["locator"]["value"] = "#baska"
        self.assertEqual(self.source()[:2], (4, "test"))

    def test_a_click_may_have_to_change_the_page(self):
        self.steps[2]["params"] = {"must_change": True}
        self.steps[2]["timeout"] = 1
        self.assertIsNone(self.run_case())
        Site.pages["/"] = (200, BUTTON.format("git", "", "Git"))
        step = self.run_case()
        self.assertEqual(step["index"], 3)
        self.assertIn("değişiklik olmadı", step["message"])

    def test_a_moved_object_is_offered_a_new_place(self):
        link = '<a href="/kampanya">Kampanya</a>'
        Site.pages.update({"/": (200, f"<main><p>Yeni</p><section>{link}</section></main>"), "/kampanya": (200, "<h1>Hoş geldin</h1>")})
        old = {"kind": "css", "value": "main > div > a", "fragile": True, "expectedTag": "a", "expectedText": "Kampanya", "expectedPath": "/kampanya"}
        self.steps = [self.steps[0], self.steps[1], new_step("object.click", {"engine": "web", "locator": old}), self.steps[4]]
        self.assertIsNone(self.run_case())
        found = self.report["cases"][0]["steps"][2]["healed"]
        self.assertEqual((found["kind"], found["value"]), ("css", "body > main > section > a"))
        fixed = relocated(self.steps[2]["target"], found)
        self.assertEqual(fixed["alternatives"], [old])
        self.steps[2]["target"] = fixed
        self.assertIsNone(self.run_case())
        self.assertNotIn("healed", self.report["cases"][0]["steps"][2])

    def test_a_trial_finds_the_step_that_sometimes_fails(self):
        visits = []

        class Turns(dict):
            def get(self, path, other):
                if path == "/urun":
                    visits.append(path)
                    if len(visits) % 2 == 0:
                        return 200, "<h1>Hoş geldin</h1><p>Tükendi</p>"
                return super().get(path, other)
        Site.pages = Turns(Site.pages)
        self.run_case(repeat=4)
        found = stability(self.report)
        self.assertEqual((self.report["trial"], found["total"], found["passed"]), (4, 4, 2))
        self.assertEqual([(item["index"], item["count"]) for item in found["troubles"]], [(4, 2)])
        self.assertEqual(found["troubles"][0]["step"]["diagnosis"]["source"], "site")

    def test_a_round_is_compared_with_the_same_round(self):
        step = {"id": "s", "status": "PASS", "actual": "Ali", "expected": "Ali", "stamp": "x"}
        history = History(Path("missing"))
        cases = [{"id": "c", "steps": [{**step, "rounds": [1]}, {**step, "rounds": [2], "actual": "Ayşe"}]}]
        self.assertEqual(history.last_pass("c", "s", [1], cases)["actual"], "Ali")
        self.assertNotIn("actual", history.last_pass("c", "s", [3], cases))

    def test_messages_without_a_page(self):
        step = new_step("vision.click_text")
        former = {"stamp": stamp(step), "screen": [1920, 1080], "actual": "12 TL", "ended": "x"}
        cases = (({"message": "Image did not reach the state. Closest match: 84%", "screen": [1920, 1080]}, "image"),
                 ({"message": "Image did not reach the state.", "screen": [1366, 768]}, "computer"),
                 ({"message": "TypeError: x"}, "app"), ({"message": "net::ERR_NAME_NOT_RESOLVED"}, "network"),
                 ({"message": "net::ERR_CONNECTION_REFUSED"}, "server"), ({"message": "Variable is not defined: a"}, "test"),
                 ({"status": "FAIL", "actual": "15 TL", "expected": "12 TL", "stamp": stamp(step)}, "value"), ({"message": "?"}, "unknown"))
        for result, wanted in cases:
            with self.subTest(result):
                self.assertEqual(diagnose(step, result, former)["source"], wanted)


if __name__ == "__main__":
    unittest.main()
