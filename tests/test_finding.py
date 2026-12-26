import tempfile
import unittest
from pathlib import Path

from app.browser.web_recording import BrowserRecording
from app.projects.project import Project
from automation.errors import AutomationError, MissingTarget
from automation.inspection import WebInspector
from automation.runtime import Runtime
from automation.web import Web

STYLE = """<!doctype html><meta charset=utf-8><style>body{margin:20px;font:16px Arial}ul{list-style:none;margin:0;padding:0}
#menu li{position:relative;width:160px;height:30px}#menu ul{display:none;position:absolute;left:160px;top:0}#menu li:hover>ul{display:block}
.kart{width:300px;height:80px}</style>"""
NESTED = STYLE + """<ul id=menu><li><span>Bir</span></li><li><span>Urunler</span><ul><li><span>Ev</span><ul>
<li><a href="#lamba" onclick="document.title='lamba'">Lamba</a></li></ul></li></ul></li></ul>"""
PORTAL = STYLE + """<button id=hesap style="width:160px;height:30px">Hesap</button><div style="height:200px"></div><script>
const hesap=document.getElementById('hesap');let kutu,saat;const kapat=()=>{saat=setTimeout(()=>{kutu?.remove();kutu=null},250)};
hesap.onmouseenter=()=>{clearTimeout(saat);if(kutu)return;setTimeout(()=>{kutu=document.createElement('div');
kutu.style.cssText='position:absolute;left:20px;top:55px;width:160px;height:40px;background:#eee';
kutu.innerHTML='<button>Siparisler</button>';kutu.onmouseenter=()=>clearTimeout(saat);kutu.onmouseleave=kapat;
kutu.firstChild.onclick=()=>document.title='siparis';document.body.append(kutu)},120)};hesap.onmouseleave=kapat;</script>"""


def card(name):
    return f"<div class=kart><h3>{name}</h3><button onclick=\"document.title='{name}'\">Sepete ekle</button></div>"


CARDS = STYLE + "<main>" + "".join(map(card, ("Kalem", "Defter", "Silgi"))) + "</main>"
FRAME = STYLE + """<button id=ac onclick="const f=document.createElement('iframe');f.id='odeme';
f.srcdoc='<button onclick=&quot;parent.document.title=1&quot;>Onayla</button>';document.body.append(f)">Ac</button>"""


class FindingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.page = Path(self.folder.name) / "sayfa.html"
        self.web = Web(headless=True, timeout=6)
        self.addCleanup(self.web.close)

    def recorded(self, html, act):
        self.page.write_text(html, encoding="utf-8")
        inspector = WebInspector(self.web)
        inspector.open(self.page.as_uri(), "chrome")
        inspector.mode("record")
        act(self.web.active())
        recording = BrowserRecording("chrome", self.page.as_uri(), 0)
        recording.append(inspector.poll(stopping=True))
        inspector.pause()
        return next(step for step in recording.steps() if step["action"] in {"object.click", "comment"})

    def play(self, step, html=None, timeout=6):
        if html:
            self.page.write_text(html, encoding="utf-8")
        page = self.web.active()
        page.mouse.move(700, 500)
        page.goto(self.page.as_uri())
        project = Project.create(tempfile.mkdtemp(dir=self.folder.name), "proje")
        runtime = Runtime(project, headless=True, web_session=self.web)
        runtime.action(step["action"], step["target"], step["params"], timeout)
        return page.title()

    def test_menu_that_opens_on_hover(self):
        def act(page):
            for name in ("Urunler", "Ev"):
                page.get_by_text(name, exact=True).hover()
                page.wait_for_timeout(120)
            page.get_by_text("Lamba").click()

        step = self.recorded(NESTED, act)
        self.assertEqual(self.play(step), "lamba")
        step["target"].pop("reach", None)
        page = self.web.active()
        page.mouse.move(700, 500)
        page.goto(self.page.as_uri())
        self.web.reach = []
        self.web.perform("click", [step["target"]["locator"]], timeout=6)
        self.assertEqual(page.title(), "lamba")

    def test_box_that_is_added_on_hover(self):
        def act(page):
            page.get_by_text("Hesap").hover()
            page.wait_for_timeout(250)
            page.get_by_text("Siparisler").click()

        step = self.recorded(PORTAL, act)
        self.assertTrue(step["target"]["reach"])
        self.assertEqual(self.play(step), "siparis")

    def test_ordinary_click_keeps_no_way(self):
        def act(page):
            page.get_by_text("Kalem").hover()
            page.wait_for_timeout(120)
            page.locator("button").nth(1).click()

        self.assertNotIn("reach", self.recorded(CARDS, act)["target"])

    def test_same_buttons_are_told_apart_by_their_heading(self):
        step = self.recorded(CARDS, lambda page: page.locator("button").nth(1).click())
        self.assertEqual(step["target"]["locator"]["kind"], "xpath")
        moved = STYLE + "<main>" + "".join(map(card, ("Cetvel", "Silgi", "Kalem", "Defter"))) + "</main>"
        self.assertEqual(self.play(step, moved), "Defter")

    def test_neighbour_is_never_pressed_instead(self):
        step = self.recorded(CARDS, lambda page: page.locator("button").nth(1).click())
        for html in (STYLE + "<main>" + card("Kalem") + card("Silgi") + "</main>",
                     STYLE + "<main>" + card("Kalem") + "<div class=kart><h3>Defter</h3>Tukendi</div>" + card("Silgi") + "</main>",
                     STYLE + "<main>" + card("Silgi") + "</main>"):
            with self.subTest(html[-90:]):
                with self.assertRaises((MissingTarget, AutomationError)):
                    self.play(step, html, timeout=1.5)
                self.assertEqual(self.web.active().title(), "")

    def test_nameless_arrows_are_not_mixed_up(self):
        def arrows(before=""):
            return STYLE + "<div>" + before + "".join(
                f"<a class='ok-{way}' style='display:inline-block;width:30px;height:30px' onclick=\"document.title='{way}'\"></a>"
                for way in ("ileri", "geri")) + "</div>"

        step = self.recorded(arrows(), lambda page: page.locator(".ok-geri").click())
        self.assertEqual(self.play(step, arrows()), "geri")
        with self.assertRaises((MissingTarget, AutomationError)):
            self.play(step, arrows("<a style='display:none'></a>"), timeout=1.5)
        self.assertEqual(self.web.active().title(), "")

    def test_frame_that_appears_while_recording(self):
        def act(page):
            page.locator("#ac").click()
            page.frame_locator("#odeme").get_by_text("Onayla").click()

        self.page.write_text(FRAME, encoding="utf-8")
        inspector = WebInspector(self.web)
        inspector.open(self.page.as_uri(), "chrome")
        inspector.mode("record")
        act(self.web.active())
        recording = BrowserRecording("chrome", self.page.as_uri(), 0)
        recording.append(inspector.poll(stopping=True))
        steps = [step for step in recording.steps() if step["action"] in {"object.click", "comment"}]
        self.assertEqual([step["action"] for step in steps], ["object.click"] * 2)
        self.assertTrue(steps[1]["target"]["locator"]["frames"])

    def test_links_to_one_address_are_one_object(self):
        spec = {"kind": "css", "value": "nav > a", "fragile": True, "expectedTag": "a", "expectedText": "Outlet", "expectedPath": "/outlet"}
        self.web.open("chrome")
        page = self.web.active()
        page.route("**/*", lambda route: route.fulfill(body="", content_type="text/html"))
        page.goto("http://ornek.test/")
        page.set_content("<p><a href='/outlet'>Outlet</a></p><p><a href='/outlet'>Outlet</a></p>")
        self.assertEqual(self.web.perform("read_text", [spec], timeout=2), "Outlet")
        page.set_content("<p><a href='/outlet?s=1'>Outlet</a></p><p><a href='/outlet?s=2'>Outlet</a></p>")
        with self.assertRaises(MissingTarget):
            self.web.perform("click", [spec], timeout=1.5)

    def test_only_one_of_its_kind_is_found_by_its_words(self):
        spec = {"kind": "css", "value": "nav > button", "fragile": True, "expectedTag": "button", "expectedText": "Devam"}
        self.web.open("chrome")
        self.web.active().set_content("<p><button onclick=\"document.title='tamam'\">Devam</button></p>")
        with self.assertRaises(MissingTarget):
            self.web.perform("click", [spec], timeout=1.5)
        with self.assertRaises(MissingTarget):
            self.web.perform("read_text", [{**spec, "expectedAlone": True}], timeout=1.5)
        self.web.perform("click", [{**spec, "expectedAlone": True}], timeout=3)
        self.assertEqual(self.web.active().title(), "tamam")


if __name__ == "__main__":
    unittest.main()
