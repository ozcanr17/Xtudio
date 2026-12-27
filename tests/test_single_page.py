import tempfile
import threading
import time
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from app.bootstrap import ROOT, prepare

prepare()

from app.browser.web_catalog import WebCatalog, display_name, route_name
from app.browser.web_recording import BrowserRecording
from app.projects.project import Project
from automation.errors import AutomationError
from automation.inspection import WebInspector
from automation.runtime import Runtime
from automation.web import Web

SITE = ROOT / "examples/demo_web_app"
VIEWS = {f"/ofis/{name}" for name in ("siparis", "musteri", "harita", "kamera")}


class Office(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def translate_path(self, path):
        return super().translate_path("/office.html" if path in VIEWS else path.replace("/ofis/", "/"))


class SinglePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Office, directory=str(SITE)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.home = f"http://127.0.0.1:{cls.server.server_port}/office.html"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def start(self, address=""):
        web = Web(headless=True, timeout=5)
        inspector = WebInspector(web)
        self.addCleanup(inspector.close)
        inspector.open(self.home + address)
        return web, inspector, web.active()

    def go(self, page, name):
        page.locator(".item", has_text=name).click()
        page.get_by_role("heading", name=name).wait_for()

    def gather(self, inspector, catalog):
        for row in inspector.scan():
            catalog.ingest(row)

    def found(self, catalog, name, group=None):
        return next(entry for entry in catalog.items if entry["name"] == name and
                    (group is None or group in [display_name(part) for part in catalog.path_of(entry)]))

    def project(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Project.create(folder.name, "Ofis")

    def target(self, entry):
        return {"engine": "web", "locator": entry["locators"][0], "alternatives": entry["locators"][1:], "metadata": {"page_url": entry["page_url"]}}

    def test_panels_and_inner_windows_become_groups(self):
        web, inspector, page = self.start()
        catalog = WebCatalog()
        self.go(page, "Siparişler")
        page.get_by_role("button", name="Düzenle").nth(1).click()
        self.gather(inspector, catalog)
        page.get_by_role("button", name="Sil").click()
        self.gather(inspector, catalog)
        for name, group in (("Müşteriler", "Sol panel"), ("Not yaz", "Hızlı işlemler"), ("Kaydet", "Hızlı işlemler"), ("Kaydet", "Sipariş"),
                            ("Kapat", "Sipariş"), ("Evet", "Emin misin?"), ("Kapat", "Emin misin?")):
            entry = self.found(catalog, name, group)
            self.assertTrue(entry["locators"], (name, group))
        count = len(catalog.items)
        page.get_by_role("button", name="Hayır").click()
        page.locator(".win .x").click()
        page.get_by_role("button", name="Düzenle").nth(2).click()
        self.gather(inspector, catalog)
        self.assertEqual(len(catalog.items), count)
        web.perform("click", self.found(catalog, "Kapat", "Sipariş")["locators"])
        self.assertEqual(page.locator(".win").count(), 0)

    def test_map_points_and_live_picture_are_seen(self):
        web, inspector, page = self.start()
        catalog = WebCatalog()
        self.go(page, "Harita")
        self.gather(inspector, catalog)
        marks = [entry for entry in catalog.items if entry["name"] in {"Depo", "Garaj", "İşaret 3"}]
        self.assertEqual(sorted(entry["tag"] for entry in marks), ["circle"] * 3 + ["div"] * 3)
        for entry, shown in ((marks[2], "İğne: Liman"), (marks[4], "Şekil: Garaj"), (marks[5], "Şekil: Liman")):
            web.perform("click", entry["locators"])
            self.assertIn(shown, page.locator("#balloon").inner_text())
        web.perform("click", self.found(catalog, "Kıyı")["locators"])
        self.assertIn("Bölge: Kıyı", page.locator("#balloon").inner_text())
        surface = self.found(catalog, "Çizim alanı")["locators"]
        web.perform("click", surface, at="20, 40")
        self.assertIn("Çizim: Garaj", page.locator("#balloon").inner_text())
        with self.assertRaises(AutomationError):
            web.perform("click", surface, at="900, 0")
        with self.assertRaises(AutomationError):
            web.perform("click", surface, at="orta")
        self.go(page, "Kamera")
        self.gather(inspector, catalog)
        self.assertEqual(self.found(catalog, "Kapı kamerası")["tag"], "video")
        web.perform("click", self.found(catalog, "Sağ")["locators"])
        self.assertEqual(page.locator("#turn").inner_text(), "Sağ")

    def test_recording_replays_without_reopening_the_page(self):
        for address in ("", "?yol=hash", "?yol=path"):
            with self.subTest(address=address):
                web, inspector, page = self.start(address)
                inspector.mode("record")
                started = round(time.time() * 1000)
                self.go(page, "Siparişler")
                page.get_by_role("button", name="Düzenle").nth(1).click()
                page.locator(".win input").fill("Boya")
                page.locator(".win").get_by_role("button", name="Kaydet").click()
                self.go(page, "Harita")
                page.locator(".pin").nth(2).click()
                page.locator("canvas").click(position={"x": 390, "y": 60})
                recording = BrowserRecording(url=self.home + address, started=started)
                recording.append(inspector.poll())
                steps = [step for step in recording.steps() if step["action"] != "web.open"]
                inspector.close()
                across, down = map(int, steps[-1]["params"]["at"].split(","))
                self.assertTrue(abs(across - 150) <= 1 and abs(down + 50) <= 1, (across, down))
                web = Web(headless=True, timeout=5)
                self.addCleanup(web.close)
                web.open()
                runtime = Runtime(self.project(), web_session=web)
                for step in steps:
                    runtime.action(step["action"], step.get("target") or None, dict(step["params"]), 6)
                self.assertIn("Çizim: Liman", web.active().locator("#balloon").inner_text())
                self.assertEqual((web.active().locator("#loads").inner_text(), len(web.pages)), ("1", 1))
                web.close()

    def test_listed_objects_never_reopen_a_page_that_changed_its_address(self):
        for address in ("?yol=hash", "?yol=path"):
            with self.subTest(address=address):
                web, inspector, page = self.start(address)
                catalog = WebCatalog()
                self.gather(inspector, catalog)
                self.go(page, "Müşteriler")
                page.get_by_role("button", name="Yeni müşteri").click()
                self.gather(inspector, catalog)
                page.locator(".win .x").click()
                self.go(page, "Siparişler")
                loads = page.locator("#loads").inner_text()
                runtime = Runtime(self.project(), web_session=web)
                for name, group, operation, params in (("Müşteriler", "Sol panel", "click", {}), ("Yeni müşteri", None, "click", {}), ("Ad", None, "write", {"value": "Ayşe"}),
                                                       ("Kaydet", "Müşteri bilgileri", "click", {}), ("Not yaz", None, "write", {"value": "selam"}),
                                                       ("Kaydet", "Hızlı işlemler", "click", {})):
                    runtime.operate(operation, self.target(self.found(catalog, name, group)), timeout=5, **params)
                self.assertEqual((page.locator("#loads").inner_text(), len(web.pages)), (loads, 1))
                self.assertEqual((page.locator("#customers").inner_text(), page.locator("#kept").inner_text()), ("Ayşe · Ankara", "selam"))
                web.navigate(page.url, keep=True)
                self.assertEqual(page.locator("#loads").inner_text(), loads)
                if address == "?yol=path":
                    web.navigate(page.url)
                    self.assertNotEqual(page.locator("#loads").inner_text(), loads)
                inspector.close()

    def test_views_of_one_page_have_their_own_names(self):
        self.assertEqual([route_name("http://ofis.test/app?a=1#/siparis"), route_name("http://ofis.test/app#ust"), route_name("http://ofis.test/liste.html")],
                         ["siparis", "app", "liste"])


if __name__ == "__main__":
    unittest.main()
