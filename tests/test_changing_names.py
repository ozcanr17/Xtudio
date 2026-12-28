import json
import tempfile
import unittest
from pathlib import Path

from app.bootstrap import prepare
prepare()

from app.browser.web_catalog import WebCatalog, display_name
from app.projects.project import Project, new_id, new_step
from automation.inspection import WebInspector
from automation.names import relocated
from automation.runner import Runner
from automation.web import Web
from automation.wording import both, counted, shared, worded
from test_catalog_model import raw
from test_catalog_ui import CatalogTreeTests

PAGE = """<!doctype html><meta charset=utf-8><title>Paneller</title>
<style>button,.sekme{display:inline-block;padding:6px;margin:4px;cursor:pointer}</style>
<header><button onclick="cevir(this,'Sol paneli gizle','Sol paneli göster')">Sol paneli gizle</button>
<button onclick="cevir(this,'Sağ paneli gizle','Sağ paneli göster')">Sağ paneli gizle</button>
<button id=ust aria-label="Üst paneli gizle" onclick="this.ariaLabel=this.ariaLabel.endsWith('gizle')?'Üst paneli göster':'Üst paneli gizle';say('üst')">^</button></header>
<nav role=tablist><button role=tab onclick="say('oturum')"><span>Oturum süresi</span> <b>3 dakika</b></button>
<button role=tab onclick="say('kilit')"><span>Kilit süresi</span> <b>6 dakika</b></button><button role=tab onclick="say('dil')"><span>Dil</span> <b>Türkçe</b></button></nav>
<main><div class=sekme onclick="say('bekleme')">Bekleme 10 saniye</div><div class=sekme onclick="say('bildirim')">Bildirim 20 saniye</div>
<button onclick="say('sepet')">Sepet (2)</button><button onclick="say('sayfa')">Sayfa 3</button></main><p id=son></p>
<script>const say=t=>son.textContent=t;function cevir(b,x,y){b.textContent=b.textContent===x?y:x;say(b.textContent)}
function degis(){const b=document.querySelectorAll('[role=tab] b');b[0].textContent='15 dakika';b[1].textContent='9 dakika';b[2].textContent='English';
const s=document.querySelectorAll('.sekme');s[0].textContent='Bekleme 45 saniye';s[1].textContent='Bildirim 5 saniye';
for(const x of document.querySelectorAll('main button')){if(x.textContent==='Sepet (2)')x.textContent='Sepet (17)';if(x.textContent==='Sayfa 3')x.textContent='Sayfa 1'}}
if(location.hash.includes('degis'))degis();if(location.hash.includes('kapali'))document.querySelector('header button').click()</script>"""


class WordingTests(unittest.TestCase):
    def test_numbers_may_change_but_words_may_not(self):
        for old, new in (("Oturum süresi 3 dakika", "Oturum süresi 15 dakika"), ("Sepet (2)", "Sepet (17)"), ("Ücret: 1.249,50 TL", "Ücret: 9 TL"), ("%20 indirim", "%5 indirim")):
            self.assertTrue(counted(old).match(new), old)
            self.assertFalse(counted(old).match("Yeni " + new), old)
        self.assertFalse(counted("Oturum süresi 3 dakika").match("Kilit süresi 3 dakika"))
        self.assertEqual([counted(name) for name in ("Sayfa 3", "3. sayfa", "Sipariş no 123456", "42", "Dil Türkçe", "", None)], [None] * 7)

    def test_two_names_share_their_lasting_words(self):
        self.assertEqual(shared("Sol paneli gizle", "Sol paneli göster"), ["Sol paneli", None])
        self.assertIsNone(shared("Göster", "Gizle"))
        self.assertTrue(worded(["Dil", None]).match("Dil English"))
        self.assertFalse(worded(["Dil", None]).match("Dilekçe English"))
        self.assertEqual(both(["Sol paneli gizle", "Sol paneli göster"]), "Sol paneli gizle / göster")
        self.assertEqual(both(["Göster", "Gizle"]), "Göster / Gizle")


class ChangingPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        (cls.root / "sayfa.html").write_text(PAGE, encoding="utf-8")
        cls.url = (cls.root / "sayfa.html").as_uri()
        web = Web(headless=True, timeout=5)
        web.open()
        try:
            web.navigate(cls.url)
            cls.found = {entry["name"]: entry for entry in WebInspector(web).scan()}
        finally:
            web.close()

    def target(self, name):
        first, *others = self.found[name]["locators"]
        return {"engine": "web", "locator": first, "alternatives": others}

    def run_steps(self, *steps, state="degis"):
        project = Project.create(self.root / new_id(), "p")
        case = new_id()
        relative = f"test_cases/{case}.json"
        project.save(relative, {"id": case, "name": "Deneme", "mode": "steps", "steps": [
            new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": f"{self.url}#{state}"}), *steps]})
        return Runner(project, headless=True).run(cases=[relative])[0]["cases"][0]["steps"][2:]

    def test_objects_are_found_after_their_value_changed(self):
        expected = {"Oturum süresi 3 dakika": "oturum", "Kilit süresi 6 dakika": "kilit", "Dil Türkçe": "dil", "Bekleme 10 saniye": "bekleme", "Bildirim 20 saniye": "bildirim", "Sepet (2)": "sepet"}
        steps = [item for name, said in expected.items() for item in (new_step("object.click", self.target(name)), new_step("assert.text", {"engine": "web", "locator": {"kind": "id", "value": "son"}}, {"expected": said}))]
        results = self.run_steps(*steps)
        self.assertEqual([step["status"] for step in results], ["PASS"] * len(results), results)
        self.assertEqual(results[10]["renamed"], ["Sepet (2)", "Sepet (17)"])
        self.assertNotIn("renamed", results[11])
        self.assertNotIn("healed", results[10])

    def test_checks_and_page_numbers_stay_exact(self):
        quick = {"timeout": .5}
        results = self.run_steps({**new_step("assert.visible", self.target("Sepet (2)")), **quick, "continue_on_error": True}, state="degis")
        self.assertEqual(results[0]["status"], "FAIL")
        results = self.run_steps({**new_step("object.click", self.target("Sayfa 3")), "timeout": 1.5})
        self.assertIn(results[0]["status"], {"FAIL", "ERROR"})

    def test_a_reversed_button_is_offered_first_and_learned(self):
        target = self.target("Sol paneli gizle")
        broken = self.run_steps({**new_step("object.click", target), "timeout": 1.5}, state="kapali")[0]
        self.assertIn(broken["status"], {"FAIL", "ERROR"})
        best = broken["repairs"][0]
        self.assertEqual(best["name"], "Sol paneli göster")
        learned = relocated(target, *best["locators"])
        twice = [new_step("object.click", learned)] * 2
        for state in ("acik", "kapali"):
            self.assertEqual([step["status"] for step in self.run_steps(*twice, state=state)], ["PASS"] * 2)

    def test_a_button_is_pressed_only_while_it_says_so(self):
        target, says = self.target("Üst paneli gizle"), {"engine": "web", "locator": {"kind": "id", "value": "ust"}}
        press = new_step("object.click_if_visible", target, {"seconds": .3, "caption": "GÖSTER"})
        results = self.run_steps(press, new_step("object.click", target), press, press, new_step("assert.attribute", says, {"value": "aria-label", "expected": "Üst paneli gizle"}))
        self.assertEqual([step["status"] for step in results], ["PASS"] * 5, results)
        self.assertEqual([results[index]["actual"] for index in (0, 2, 3)], [False, True, False])


def button(name, token, **extra):
    return raw(name, "x", token=token, page_id="p", **{"locators": [{"kind": "role", "value": "button", "name": name}], **extra})


class TwoLooksTests(unittest.TestCase):
    def setUp(self):
        self.catalog = WebCatalog()
        self.hide = self.catalog.ingest(button("Sol paneli gizle", 1))

    def names(self):
        return [display_name(item) for item in self.catalog.items]

    def test_both_looks_are_kept_apart_until_they_are_joined(self):
        show = self.catalog.ingest(button("Sol paneli göster", 1))
        self.assertEqual(self.names(), ["Sol paneli gizle", "Sol paneli göster"])
        self.assertTrue(self.hide["seen_visible"])
        self.assertIs(self.catalog.ingest(button("Sol paneli gizle", 1)), self.hide)
        kept = self.catalog.join([self.hide, show], [])
        self.assertEqual(self.names(), ["Sol paneli gizle / göster"])
        self.assertEqual([spec["name"] for spec in kept[0]["locators"]], ["Sol paneli gizle", "Sol paneli göster"])
        again = WebCatalog.from_document(json.loads(json.dumps(self.catalog.document())))
        for catalog in (self.catalog, again):
            for name in ("Sol paneli göster", "Sol paneli gizle", "Sol paneli göster"):
                catalog.ingest(button(name, 1), explicit=True)
                self.assertEqual([spec["name"] for spec in catalog.items[0]["locators"]], ["Sol paneli gizle", "Sol paneli göster"])
            self.assertEqual(len(catalog.items), 1)
        self.catalog.undo()
        self.assertEqual(self.names(), ["Sol paneli gizle", "Sol paneli göster"])
        self.assertEqual(len(self.catalog.items[0]["locators"]), 1)

    def test_a_changed_value_or_an_own_id_stays_one_object(self):
        timer = self.catalog.ingest(button("Süre 3 dakika", 2))
        self.assertIs(self.catalog.ingest(button("Süre 6 dakika", 2)), timer)
        steady = [{"kind": "id", "value": "ust"}]
        panel = self.catalog.ingest(button("Gizle", 3, locators=steady))
        self.assertIs(self.catalog.ingest(button("Göster", 3, locators=steady)), panel)
        self.catalog.ingest(button("Gizle", 9, locators=steady))
        self.assertEqual(display_name(panel), "Gizle / Göster")
        self.assertEqual(display_name(timer), "Süre 6 dakika")


class JoinMenuTests(CatalogTreeTests):
    def test_two_looks_are_joined_from_the_menu(self):
        catalog = self.panel.catalog
        first, second = (catalog.ingest(button(name, token)) for token, name in ((71, "Menüyü aç"), (72, "Menüyü kapat")))
        self.panel.catalog_edited()
        self.panel.select_nodes([first["id"], second["id"]])
        link = self.panel.add_catalog_target(first)["id"]
        self.panel.select_nodes([first["id"], second["id"]])
        labels = {action.text(): action for action in self.panel.build_catalog_menu().actions()}
        self.assertTrue(labels["Aynı düğme olarak birleştir"].isEnabled())
        labels["Aynı düğme olarak birleştir"].trigger()
        stored = self.panel.project.lookup("objects", link)[1]
        self.assertEqual([spec["name"] for spec in (stored["locator"], *stored["alternatives"])], ["Menüyü aç", "Menüyü kapat"])
        self.assertIn("Menüyü aç / kapat", [display_name(item) for item in catalog.items])

    def test_taking_the_second_look_leaves_the_first_and_its_steps_alone(self):
        place = {"kind": "css", "value": "div[id=\"kok\"] > button"}
        looks = [button(name, 81, locators=[{"kind": "role", "value": "button", "name": name}, place]) for name in ("Menüyü daralt", "Menüyü genişlet")]
        first = self.panel.receive_entries([looks[0]], select=True)
        link = self.panel.add_catalog_target(first)["id"]
        before = self.panel.project.lookup("objects", link)[1]
        second = self.panel.receive_entries([looks[1]], select=True)
        other = self.panel.add_catalog_target(second)
        self.assertEqual((display_name(first), display_name(second)), ("Menüyü daralt", "Menüyü genişlet"))
        self.assertNotEqual(other["id"], link)
        self.assertEqual(self.panel.project.lookup("objects", link)[1], before)
        self.assertEqual((other["locator"]["name"], other["alternatives"]), ("Menüyü genişlet", []))
        self.assertIs(self.panel.receive_entries([looks[0]], select=True), first)
        self.assertNotIn(place, first["locators"])


for name in dir(CatalogTreeTests):
    if name.startswith("test_"):
        setattr(JoinMenuTests, name, None)

del CatalogTreeTests

if __name__ == "__main__":
    unittest.main()
