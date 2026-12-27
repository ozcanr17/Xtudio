import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtWidgets import QApplication

from app.browser.site_notes import made_with, notes, site_report, site_rows
from app.browser.web_catalog import WebCatalog
from app.projects.project import read_json
from automation.inspection import WebInspector
from automation.web import Web
from test_feedback import StudioCase

CLOSED = "<x-card></x-card><script>customElements.define('x-card', class extends HTMLElement{constructor(){super();this.attachShadow({mode:'closed'}).innerHTML='<button>Al</button>'}})</script>"
PAGES = {
    "/forms.aspx": ("<form><input type=hidden id=__VIEWSTATE value=gizli-deger><input aria-label=Ad value='Ayşe Kişisel'><button>Gönder</button></form>" + "<p>metin</p>" * 40,
                    {"Server": "Microsoft-IIS/10.0", "X-Powered-By": "ASP.NET", "X-AspNet-Version": "4.0.30319", "Set-Cookie": "ASP.NET_SessionId=cokgizli; path=/"}),
    "/react": ("<div id=root><button>Ekle</button></div><script>root.firstChild['__reactFiber$ab1'] = {}; window.React = {version:'18.3.1'}</script>" + "<p>metin</p>" * 40, {}),
    "/canvas": ("<body style='margin:0'><canvas width=1200 height=700 style='width:100vw;height:90vh;display:block'></canvas><button>Yakınlaştır</button>", {}),
    "/closed": (CLOSED + "<button>Dışarıda</button>" + "<p>metin</p>" * 40, {}),
    "/empty": ("<div id=app></div>", {}),
    "/texts": ("<h1>Başlık</h1>" + "<p>metin</p>" * 40, {}),
    "/login": ("<form><input aria-label=Kullanıcı><input type=password aria-label=Parola><button>Giriş</button></form>" + "<p>metin</p>" * 40, {}),
    "/frames": ("<iframe id=ic src=/react width=400 height=200></iframe><iframe id=yasak src='http://127.0.0.1:{other}/denied' width=400 height=200></iframe><button>Üst</button>" + "<p>metin</p>" * 40, {}),
    "/denied": ("<button>İçeride</button>", {"X-Frame-Options": "DENY"}),
    "/cover": ("<button>Bir</button><button>İki</button><button>Üç</button><button>Dört</button><div style='position:fixed;inset:0;background:#0008'><button>Kapat</button></div>" + "<p>metin</p>" * 40, {}),
    "/custom": ("<x-item style='display:block;cursor:pointer;width:200px;height:40px'><div>Sepeti aç</div></x-item><script>document.querySelector('x-item').addEventListener('click', () => document.title = 'tamam')</script>" + "<p>metin</p>" * 40, {}),
    "/missed": ("<div style='cursor:pointer;width:300px;height:80px;background:#ccc' aria-hidden=true data-kod=x class='kutu buyuk'>Gizli kalan yazı</div><button>Ara</button>" + "<p>metin</p>" * 40, {}),
    "/busy": ("<style>@keyframes d{to{rotate:360deg}}.spinner{width:200px;height:200px;animation:d 1s infinite linear}</style><div class=spinner>.</div><button>Bekle</button>" + "<p>metin</p>" * 40, {}),
    "/broken": ("<h1>Yetkin yok</h1>", {"status": 403}),
}


SCAN = {"details": False, "include_hidden": False, "frames": True, "dialogs": True, "view_only": False}


class Site(BaseHTTPRequestHandler):
    other = 0

    def do_GET(self):
        body, headers = PAGES.get(self.path.partition("?")[0], ("", {"status": 404}))
        data = ("<!doctype html><meta charset=utf-8><title>Deneme</title>" + body.replace("{other}", str(self.other))).encode()
        self.send_response(headers.get("status", 200))
        for name, value in {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(data)), **{name: value for name, value in headers.items() if name != "status"}}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def version_string(self):
        return ""

    def log_message(self, *_):
        pass


class FactsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = [ThreadingHTTPServer(("127.0.0.1", 0), Site) for _ in range(2)]
        for server in cls.servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()
        Site.other = cls.servers[1].server_port
        cls.web = WebInspector(Web(headless=True, timeout=5))
        cls.web.open("about:blank")

    @classmethod
    def tearDownClass(cls):
        cls.web.close()
        for server in cls.servers:
            server.shutdown()
            server.server_close()

    def scan(self, path, **settings):
        self.web.scan_details = settings.get("details", False)
        self.web.scan_frames = settings.get("frames", True)
        self.web.scan_limit = settings.get("limit", 1500)
        self.web.web.navigate(f"http://127.0.0.1:{self.servers[0].server_port}{path}")
        self.web.web.active().wait_for_load_state()
        entries = self.web.scan()
        site, = self.web.sites
        return entries, site["facts"], {item[0]: item[1:] for item in site["facts"]["obstacles"]}

    def test_the_server_and_its_language_are_told_without_secrets(self):
        entries, facts, found = self.scan("/forms.aspx?musteri=12345&ad=Ali")
        self.assertEqual(len(entries), 2)
        self.assertEqual(found, {})
        self.assertIn(["ASP.NET Web Forms", ""], facts["technologies"])
        self.assertTrue({"Microsoft-IIS/10.0", "ASP.NET", "4.0.30319"} <= set(facts["server"]))
        self.assertEqual((facts["status"], facts["scan"]["found"], facts["scan"]["hidden"]), (200, 2, 0))
        text = json.dumps(facts, ensure_ascii=False)
        for secret in ("Ayşe", "gizli-deger", "cokgizli", "12345", "Ali", "metin"):
            self.assertNotIn(secret, text)

    def test_the_tools_of_the_page_and_its_embedded_pages_are_told(self):
        _, facts, found = self.scan("/react")
        self.assertEqual((made_with(facts), found), ("React 18.3.1", {}))
        entries, facts, found = self.scan("/frames")
        self.assertEqual(made_with(facts), "React 18.3.1")
        self.assertEqual({entry["name"] for entry in entries}, {"Ekle", "Üst"})
        self.assertEqual(found, {"frames_blocked": [1]})
        _, facts, found = self.scan("/frames", frames=False)
        self.assertEqual(found["frames_off"], [1])

    def test_each_obstacle_is_told(self):
        for path, expected in (("/empty", {"empty"}), ("/login", {"login"}), ("/cover", {"cover"}), ("/busy", {"loading"}), ("/texts", {"plain"}), ("/broken", {"status", "empty"})):
            with self.subTest(path):
                _, facts, found = self.scan(path)
                self.assertEqual(set(found), expected)
                self.assertEqual(len(notes(facts)), len(expected))
        self.assertEqual(self.scan("/broken")[2]["status"], [403])
        self.assertGreater(self.scan("/canvas")[2]["canvas"][0], 60)
        self.assertEqual(self.scan("/forms.aspx", limit=1)[2]["limit"], [1, 2])
        self.assertEqual(self.scan("/texts", details=True)[2], {})

    def test_a_sealed_part_is_told_apart_from_an_empty_one(self):
        PAGES["/hollow"] = ("<x-empty style='display:block;width:300px;height:90px;background:#ddd'></x-empty><button>Dışarıda</button>" + "<p>metin</p>" * 40, {})
        self.assertEqual(self.scan("/hollow")[2], {})
        PAGES["/closed"] = (PAGES["/closed"][0].replace("<x-card>", "<x-card style='display:block;width:300px;height:90px'>"), {})
        _, facts, found = self.scan("/closed")
        self.assertEqual(found, {"closed": [1]})
        self.assertIn("x-card", facts["closed"][0])

    def test_a_clickable_component_with_its_own_tag_is_an_object(self):
        entries, _, found = self.scan("/custom")
        self.assertEqual(([entry["name"] for entry in entries], found), (["Sepeti aç"], {}))
        self.assertTrue(entries[0]["locators"])
        self.web.web.locator(entries[0]["locators"][0]).click()
        self.assertEqual(self.web.web.active().title(), "tamam")

    def test_what_looks_clickable_but_is_missed_is_described_without_its_text(self):
        entries, facts, found = self.scan("/missed")
        self.assertEqual(([entry["name"] for entry in entries], found), (["Ara"], {"missed": [1]}))
        self.assertIn("div.kutu.buyuk[aria-hidden][data-kod]", facts["samples"][0])
        self.assertNotIn("Gizli kalan", json.dumps(facts, ensure_ascii=False))

    def test_an_unreadable_embedded_page_does_not_stop_the_scan(self):
        from playwright.sync_api import Error
        real = WebInspector._prepare

        def prepare(inspector, frame):
            if frame.parent_frame:
                raise Error("Frame is broken at https://ornek.test/?token=1")
            real(inspector, frame)

        with patch.object(WebInspector, "_prepare", prepare):
            entries, facts, found = self.scan("/frames")
        self.assertEqual([entry["name"] for entry in entries], ["Üst"])
        self.assertEqual(found["frames_failed"], [1])
        self.assertNotIn("token", json.dumps(facts))

    def test_a_scan_that_breaks_still_tells_why(self):
        from app.browser.inspector_backend import InspectorWorker
        from playwright.sync_api import Error
        self.scan("/react")
        worker = InspectorWorker()
        worker.web = self.web
        with patch.object(WebInspector, "_prepare", side_effect=Error("Inspector script failed")):
            result = worker.process("scan", {"engine": "web", "window": "", **{key: value for key, value in SCAN.items()}})
        self.assertEqual((result["entries"], result["problem"]), ([], "Inspector script failed"))
        self.assertEqual(result["sites"][0]["facts"]["obstacles"][0], ["error", "Inspector script failed"])

    def test_live_scan_tells_it_a_few_times_only(self):
        self.scan("/react")
        self.web.mode("live")
        try:
            first = [item for item in self.web.poll() if item["type"] == "site"]
            self.assertEqual(len(first), 1)
            self.assertTrue(first[0]["facts"]["scan"]["live"])
            self.assertEqual([item for item in self.web.poll() if item["type"] == "site"], [])
            with patch("automation.site_facts.time.monotonic", lambda clock=__import__("time").monotonic: clock() + 5):
                self.assertEqual(len([item for item in self.web.poll() if item["type"] == "site"]), 1)
        finally:
            self.web.pause()


def site(url="https://is.test/liste?kimlik=9", found=0, live=False, **facts):
    return {"page": {"page_id": 1, "page_url": url, "page_title": "Liste", "site_key": "is.test", "site_url": "https://is.test/", "site_title": "Ana sayfa"},
            "facts": {"version": 1, "time": "2026-12-28 10:00", "technologies": [["React", "18.3.1"]], "server": ["Java"], "frames": [],
                      "obstacles": [["closed", 2]], "scan": {"found": found, "hidden": 0, "live": live}, **facts}}


class CatalogTests(unittest.TestCase):
    def test_facts_live_on_the_page_and_survive_saving(self):
        catalog = WebCatalog("Web")
        record = site()
        self.assertIsNone(catalog.describe(record["page"], record["facts"], create=False))
        page = catalog.describe(record["page"], record["facts"])
        self.assertEqual((page["kind"], page["url"]), ("page", "https://is.test/liste?kimlik=9"))
        again = WebCatalog.from_document(json.loads(json.dumps(catalog.document())))
        self.assertEqual(again.groups[page["id"]]["facts"], record["facts"])
        self.assertIs(catalog.describe(record["page"], {**record["facts"], "time": "2026-12-29 10:00"}), page)
        self.assertEqual(len(catalog.groups), 2)

    def test_an_unknown_note_of_a_later_version_is_still_shown(self):
        self.assertEqual(notes({"obstacles": [["yeni_engel", 3], ["closed"]]}), ["yeni_engel 3", "closed"])
        self.assertEqual(site_rows(None), [])
        self.assertTrue(site_rows({}) == [] and site_rows({"obstacles": []}))


class PanelTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.inspector = self.studio.inspector
        self.studio.go_to("objects")

    def labels(self):
        return dict(self.inspector.group_rows(self.inspector.node()))

    def test_a_page_without_objects_says_why(self):
        self.inspector.received("scan", {"entries": [], "total": 0, "sites": [site()]})
        node = self.inspector.node()
        self.assertEqual(node["facts"]["server"], ["Java"])
        self.assertEqual(self.inspector.panel.views.currentIndex(), 1)
        self.assertIn("Bilgiler", self.inspector.status.text())
        rows = self.labels()
        self.assertEqual((rows["Neyle yazılmış"], rows["Sunucu"]), ("React 18.3.1", "Java"))
        self.assertIn("kapalı shadow DOM", rows["Engeller"])
        self.inspector.persist_catalog()
        saved = read_json(self.project.path("configuration/web_catalog.json"))
        self.assertEqual([group["facts"]["scan"]["found"] for group in saved["groups"] if group.get("facts")], [0])

    def test_the_information_is_copied_for_a_page_and_for_the_whole_site(self):
        records = [site(), site("https://is.test/ayar", time="2026-12-28 11:00", server=["PHP"])]
        self.inspector.received("scan", {"entries": [], "total": 0, "sites": records})
        panel = self.inspector.panel
        self.assertFalse(panel.facts_btn.isHidden())
        with patch.object(QApplication, "clipboard") as board:
            panel.facts_btn.click()
            page = board.return_value.setText.call_args.args[0]
            self.assertIn("https://is.test/ayar", page)
            self.assertNotIn("liste", page)
            top = next(group for group in self.inspector.catalog.groups.values() if group["kind"] == "site")
            self.assertTrue(self.inspector.reveal(top["id"]))
            self.assertEqual(self.labels()["Sunucu"], "PHP")
            panel.facts_btn.click()
            whole = board.return_value.setText.call_args.args[0]
        self.assertIn("https://is.test/liste\n", whole)
        self.assertNotIn("kimlik", whole)
        self.assertEqual(json.loads(whole.splitlines()[-1])["version"], 1)
        self.assertEqual(whole, site_report(self.inspector.described(top)))

    def test_an_ordinary_group_and_windows_have_no_site_information(self):
        self.inspector.catalog.create_group("Benim")
        self.inspector.rebuild_catalog()
        group = next(iter(self.inspector.catalog.groups.values()))
        self.inspector.reveal(group["id"])
        self.assertTrue(self.inspector.panel.facts_btn.isHidden())
        self.assertNotIn("Sunucu", self.labels())


if __name__ == "__main__":
    unittest.main()
