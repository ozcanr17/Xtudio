import json
import tempfile
import unittest
from pathlib import Path

from app.bootstrap import prepare
prepare()

from app.browser.object_info import rows
from app.browser.web_catalog import WebCatalog
from app.projects.project import Project, new_step
from automation.colors import color_name
from automation.errors import AssertionFailure
from automation.inspection import WebInspector
from automation.listing import fits, parsed_counts
from automation.runner import Runner
from automation.runtime import Runtime
from automation.shapes import same_shape, with_shapes
from automation.steps import reach_of
from automation.web import Web
from automation.wording import opened
from test_catalog_model import raw

CAMERA = """<!doctype html><meta charset=utf-8><title>Kamera izleme</title><style>#kamera{position:relative;width:640px;height:360px;background:#456}
.kutu{cursor:pointer;position:absolute;border:2px solid;font-size:12px;width:80px;height:40px}.satir{cursor:pointer;padding:6px}.satir:nth-child(even){background:#eee}
.satir i{display:inline-block;width:10px;height:10px}.satir button{background:#1565c0;color:#fff}#liste{position:absolute;left:680px;top:0;width:300px}</style>
<div id=kamera></div><div id=liste></div><p id=son></p><script>
const R={kirmizi:'#e02020',mavi:'#2050e0',yesil:'#20a040'},K={kirmizi:'#e53935',mavi:'#1e66f5',yesil:'#2e9e44'};
let N=[[100,'Kamyon','yesil'],[101,'Otobüs','kirmizi'],[102,'Motosiklet','mavi'],[103,'Araba','mavi'],[104,'Kamyon','kirmizi'],[105,'Kamyonet','mavi'],[106,'Araba','mavi']],eksik=0;
const de=t=>son.textContent=t;
function ciz(){kamera.innerHTML=N.slice(eksik).map((n,i)=>`<div onclick="de('kutu ${n[0]}')" class="kutu ${n[2]}" id="det-${n[0]}" style="border-color:${R[n[2]]};left:${i*85}px;top:${i*30}px">${n[1]} %${80+n[0]%19}</div>`).join('');
liste.innerHTML=N.map(n=>`<div onclick="de('satir ${n[0]}')" class="satir ${n[2]}" data-id="${n[0]}"><i style="background:${K[n[2]]}"></i> <span>${n[1]}</span> <button onclick="event.stopPropagation();de('detay ${n[0]}')">Detay</button></div>`).join('')}
ciz()</script>"""
SHAPES = """<!doctype html><meta charset=utf-8><title>Simgeler</title><style>div{height:60px;background:#456}#kamera>div{display:inline-block;width:60px}</style><section id=kamera></section><section id=liste></section><script>
const S={ucgen:'M12 2L22 21H2z',daire:'M12 2a10 10 0 1 0 .01 0z',yildiz:'M12 2l3 7 7 .6-5.4 4.7 1.7 7.2L12 17.6 5.7 21.5l1.7-7.2L2 9.6 9 9z',sag:'M4 9h9V4l8 8-8 8v-5H4z',sol:'M20 9h-9V4l-8 8 8 8v-5h9z',arti:'M9 2h6v7h7v6h-7v7H9v-7H2V9h7z'};
const svg=(k,b,r)=>`<svg width=${b} height=${b} viewBox="0 0 24 24"><path d="${S[k]}" fill="${r}"/></svg>`,img=(k,b,r)=>`<img width=${b} height=${b} src="data:image/svg+xml,${encodeURIComponent(`<svg xmlns='http://www.w3.org/2000/svg' width='48' height='48' viewBox='-2 -2 28 28'><path d='${S[k]}' fill='${r}'/></svg>`)}">`;
const H=location.hash;
kamera.innerHTML=[['ucgen','#e02020'],['daire','#2050e0'],['sag','#20a040'],['yildiz','#e02020']].map(([k,r])=>`<div>${svg(k,40,r)}</div>`).join('');
liste.innerHTML=(H=='#hepsi'?[...Object.keys(S).map(k=>svg(k,16,'#e53935')),...Object.keys(S).map(k=>img(k,30,'#e53935'))]:[img(H=='#yanlis'?'arti':'yildiz',22,'#e53935'),svg('sag',14,'#2e9e44'),svg('ucgen',16,'#e53935'),svg('daire',18,'#1e66f5')]).map(x=>`<p>${x}</p>`).join('')</script>"""
PANELS = """<!doctype html><html lang=en><meta charset=utf-8><title>Panel</title><style>body{margin:0;display:flex;height:100vh}aside{width:200px;background:#eee}aside.k{width:20px}main{flex:1}button{width:18px;height:60px}</style>
<aside><div><button class=tgl><svg width=10 height=10><path d="M0 0L9 5L0 9z"/></svg></button></div></aside><main><h1></h1><p id=son></p></main><aside><div><button class=tgl><svg width=10 height=10><path d="M9 0L0 5L9 9z"/></svg></button></div></aside>
<script>const W={en:['Click to close panel','Click to show panel'],tr:['Paneli kapatmak için tıkla','Paneli göstermek için tıkla']},L=location.hash.includes('tr')?'tr':'en',O=[0,1].map(()=>!location.hash.includes('kapali'));
function ciz(){document.documentElement.lang=L;document.querySelectorAll('aside').forEach((a,i)=>{a.className=O[i]?'':'k';a.querySelector('button').ariaLabel=W[L][O[i]?0:1]});document.querySelector('h1').textContent=L=='en'?'Cameras':'Kameralar'}
document.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{O[i]=!O[i];son.textContent=['sol','sag'][i]+(O[i]?' acik':' kapali');ciz()});ciz()</script>"""
STATES = ("en", "en-kapali", "tr", "tr-kapali")


def family(css):
    return {"engine": "web", "locator": {"kind": "css", "value": css, "many": True}}


def goal(entry):
    first, *others = entry["locators"]
    return {"engine": "web", "locator": first, "alternatives": others, **reach_of(entry)}


MARKS, ROWS = family('div[id="kamera"] > div[id^="det-"]'), family('div[id="liste"] > div[data-id]')


class WordTests(unittest.TestCase):
    def test_colors_have_the_names_people_use(self):
        for value, name in (("#e02020", "kirmizi"), ("#e53935", "kirmizi"), ("#1e66f5", "mavi"), ("#2e9e44", "yesil"), ("#f5c518", "sari"), ("#ff8c00", "turuncu"), ("#7b2cbf", "mor"),
                            ("#ffffff", "beyaz"), ("#111111", "siyah"), ("#8a8a8a", "gri"), ("#6b4423", "kahverengi"), ("#ff69b4", "pembe")):
            self.assertEqual(color_name(tuple(bytes.fromhex(value[1:]))), name, value)

    def test_a_description_matches_whole_words(self):
        self.assertTrue(fits({"text": "Kamyon %85", "name": ""}, "kamyon"))
        self.assertFalse(fits({"text": "Kamyonet %85", "name": ""}, "Kamyon"))

    def test_counts_are_read_in_both_languages(self):
        wanted = {"kirmizi": 2, "yesil": 1, "mavi": 4}
        self.assertEqual(parsed_counts("2 kırmızı, 1 yeşil, 4 mavi"), wanted)
        self.assertEqual(parsed_counts("2 red and 1 green, 4 blue"), wanted)
        self.assertRaises(ValueError, parsed_counts, "iki tane")

    def test_a_button_says_whether_its_panel_is_open(self):
        for name, state in (("Click to close panel", True), ("Click to show panel", False), ("Paneli kapatmak için tıkla", True), ("Paneli göstermek için tıkla", False), ("Kaydet", None)):
            self.assertIs(opened(name), state, name)


class PageCase(unittest.TestCase):
    PAGE = ""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        (cls.root / "sayfa.html").write_text(cls.PAGE, encoding="utf-8")
        cls.url, cls.web = (cls.root / "sayfa.html").as_uri(), Web(headless=True, timeout=5)
        cls.inspector = WebInspector(cls.web)
        cls.addClassCleanup(cls.inspector.close)
        cls.inspector.open("about:blank", "chrome")
        cls.runtime = Runtime(Project.create(cls.root / "p", "p"), web_session=cls.web)

    def go(self, state=""):
        self.web.page.goto("about:blank")
        self.web.page.goto(self.url + ("#" + state if state else ""))
        self.inspector._bootstrap()

    def act(self, action, target, timeout=3, **params):
        return self.runtime.action(action, target, params, timeout)

    def said(self):
        return self.web.page.evaluate("son.textContent")


class ShapeTests(PageCase):
    PAGE = SHAPES
    ABOVE, BELOW = family("#kamera > div"), family("#liste > p")

    def test_the_same_symbols_match_whatever_their_size_order_or_drawing(self):
        self.go()
        self.act("assert.list_same", self.ABOVE, destination=self.BELOW, by="shape")

    def test_a_symbol_of_the_same_color_but_another_shape_is_told(self):
        self.go("yanlis")
        self.act("assert.list_same", self.ABOVE, destination=self.BELOW, by="color")
        with self.assertRaises(AssertionFailure) as caught:
            self.act("assert.list_same", self.ABOVE, .3, destination=self.BELOW, by="shape")
        self.assertIn("(1. sırada)", caught.exception.note)
        self.assertIn("(4. sırada)", caught.exception.note)

    def test_different_drawings_stay_apart(self):
        self.go("hepsi")
        items = with_shapes(self.web.locator(self.BELOW["locator"]), [{"index": index} for index in range(12)], "button")
        self.assertTrue(all(item["marks"] for item in items))
        for one in range(12):
            for two in range(one):
                self.assertEqual(same_shape(items[one], items[two]), one - two == 6, (one, two))


class PanelTests(PageCase):
    PAGE = PANELS

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.looks = {}
        for state in STATES:
            cls.go(cls, state)
            cls.looks[state] = [entry for entry in cls.inspector.scan() if entry["tag"] == "button"]

    def joined(self, side):
        catalog = WebCatalog()
        nodes = [catalog.ingest({**self.looks[state][side], "token": state, "page_url": f"{self.url}#{state}"}) for state in STATES]
        return goal(catalog.join(nodes, [])[0])

    def test_a_button_scanned_in_english_is_found_in_turkish(self):
        for side, name in enumerate(("sol", "sag")):
            self.go("tr")
            self.act("object.click", goal(self.looks["en"][side]))
            self.assertEqual(self.said(), name + " kapali")

    def test_a_joined_button_works_in_both_languages_and_states(self):
        for side, name in enumerate(("sol", "sag")):
            target = self.joined(side)
            for state in STATES:
                with self.subTest(name, state=state):
                    self.go(state)
                    self.act("object.click", target)
                    self.assertEqual(self.said(), name + (" acik" if "kapali" in state else " kapali"))

    def test_open_and_close_only_press_when_needed(self):
        for target in (goal(self.looks["en"][1]), self.joined(1)):
            for state in STATES:
                self.go(state)
                shut = "kapali" in state
                self.assertEqual([self.act("object.set_open", target, open=wanted) for wanted in (not shut, shut, shut, not shut)], [False, True, False, True])
                self.assertEqual(self.said(), "sag kapali" if shut else "sag acik")

    def test_the_states_of_one_button_are_offered_together(self):
        catalog = WebCatalog()
        entries = [catalog.ingest({**look, "token": f"{state}{side}", "page_url": self.url}) for state in STATES for side, look in enumerate(self.looks[state])]
        self.assertEqual({entry["look"]["path"] for entry in catalog.states(entries[0])}, {entries[0]["look"]["path"]})
        self.assertEqual(len(catalog.states(entries[0])), 3)


class SameNameTests(PageCase):
    PAGE = """<!doctype html><meta charset=utf-8><title>Siparis</title><main><h1>Sipariş</h1><h2>Teslimat</h2><button onclick="son.textContent='teslimat'">Kaydet</button>
<h2>Kargo</h2><button onclick="son.textContent='kargo'">Kaydet</button><button onclick="son.textContent='kargo 2'">Kaydet</button><button onclick="son.textContent='sil'">Sil</button><p id=son></p></main>"""

    def test_objects_with_one_name_are_told_apart_and_never_mixed(self):
        self.go()
        catalog = WebCatalog()
        items = [catalog.ingest(entry) for entry in self.inspector.scan() if entry["tag"] == "button"]
        names = catalog.told_apart(True)
        self.assertEqual([names.get(item["id"]) for item in items], ["Kaydet · Teslimat", "Kaydet · Kargo", "Kaydet 3", None])
        self.assertEqual(len({item["variable"] for item in items}), 4)
        for item, said in zip(items, ("teslimat", "kargo", "kargo 2", "sil")):
            self.act("object.click", goal(item))
            self.assertEqual(self.said(), said)
        group = catalog.create_group("Alt düğmeler", items[2])
        catalog.move(items[2], group, "into")
        self.assertEqual(catalog.told_apart()[items[2]["id"]], "Kaydet · Alt düğmeler")
        catalog.rename_item(group, "Fatura")
        self.assertEqual(catalog.told_apart()[items[2]["id"]], "Kaydet · Fatura")


class ListTests(PageCase):
    PAGE = CAMERA

    def setUp(self):
        self.go()

    def test_objects_are_counted_by_color(self):
        for target in (MARKS, ROWS):
            self.assertEqual(self.act("object.list_count", target), 7)
            self.assertEqual(self.act("object.list_count", target, value="colors"), "2 kırmızı, 1 yeşil, 4 mavi")
            self.assertEqual(self.act("object.list_count", target, text="Kamyon"), 2)
            self.act("assert.list_colors", target, expected="2 kırmızı, 1 yeşil, 4 mavi")
            with self.assertRaisesRegex(AssertionError, "kırmızı 3 olmalıydı, 2 var"):
                self.act("assert.list_colors", target, .3, expected="3 kırmızı, 1 yeşil, 4 mavi")

    def test_only_the_described_object_is_clicked(self):
        for target, name in ((MARKS, "kutu"), (ROWS, "satir")):
            self.act("object.list_click", target, text="kamyon", color="kırmızı")
            self.assertEqual(self.said(), name + " 104")
            self.act("object.list_click", target, text="Araba", which="newest")
            self.assertEqual(self.said(), name + " 106")
            with self.assertRaisesRegex(Exception, "“mavi Kamyon” yok. Benzerleri: .*kırmızı Kamyon"):
                self.act("object.list_click", target, .3, text="Kamyon", color="mavi")
            self.assertEqual(self.act("object.list_click", target, .3, text="Kamyon", color="mavi", absent="skip"), 0)
            self.assertEqual(self.said(), name + " 106")
        self.act("object.list_click", ROWS, text="Otobüs", part="Detay")
        self.assertEqual(self.said(), "detay 101")

    def test_an_object_that_arrives_later_is_awaited(self):
        self.web.page.evaluate("setTimeout(()=>{N.push([107,'Kamyon','mavi']);ciz()},500);0")
        self.assertEqual(self.act("object.list_click", MARKS, 1, text="Kamyon", color="mavi", absent="wait", seconds=6), 1)
        self.assertEqual(self.said(), "kutu 107")
        self.web.page.evaluate("setTimeout(()=>{N=[];ciz()},400);0")
        self.act("assert.list", ROWS, 3, compare="none")

    def test_the_camera_and_the_list_must_agree(self):
        for by in ("count", "color", "text"):
            self.act("assert.list_same", MARKS, destination=ROWS, by=by)
        self.web.page.evaluate("eksik=1;ciz()")
        with self.assertRaisesRegex(AssertionError, "Yalnız öbür grupta olan: yeşil Kamyon"):
            self.act("assert.list_same", MARKS, .3, destination=ROWS, by="text")

    def test_an_object_that_left_is_never_replaced_by_its_neighbour(self):
        entries = [entry for entry in self.inspector.scan() if entry["name"].startswith("det-") or entry["name"] == "Detay"]
        self.web.page.evaluate("N.splice(0,2);ciz()")
        for entry in entries:
            number = (entry["attributes"].get("id") or entry["locators"][0]["value"]).split("-")[-1]
            index = [other for other in entries if other["tag"] == entry["tag"]].index(entry)
            with self.subTest(entry["name"], number=number):
                if index < 2:
                    self.assertRaises(Exception, self.act, "object.click", goal(entry), .4)
                else:
                    self.act("object.click", goal(entry))
                    self.assertEqual(self.said(), f"{'kutu' if entry['tag'] == 'div' else 'detay'} {100 + index}")



class NumberedTests(PageCase):
    PAGE = """<!doctype html><meta charset=utf-8><title>Sayac</title><p id=son></p><script>const K=location.hash.includes('yeni')?37:0,de=t=>son.textContent=t;
document.body.insertAdjacentHTML('beforeend',`<nav>${['Ana sayfa','Siparisler','Hesap'].map((n,i)=>`<button id="btn-${K+i}" onclick="de('${n}')">${n}</button>`).join('')}</nav>
<form>${['Ad','Soyad'].map((n,i)=>`<label for="f-${K+i}">${n}</label><input id="f-${K+i}" onclick="de('${n}')">`).join('')}</form><div id="r${K}" role=button tabindex=0 onclick="de('Sepetim')">Sepetim (${K?5:2})</div>`)</script>"""

    @staticmethod
    def saved(number, tag, role, name):
        shown = "" if tag == "input" else name
        return {"engine": "web", "locator": {"kind": "id", "value": number}, "alternatives": [{"kind": "role", "value": role, "name": name}, {"kind": "css", "value": f'{tag}[id="{number}"]', "fragile": True,
                "expectedTag": tag, "expectedText": shown, "expectedName": "", "expectedAttributes": {}}]}

    def test_a_test_from_an_older_version_survives_numbers_given_at_every_visit(self):
        objects = [(f"btn-{index}", "button", "button", name) for index, name in enumerate(("Ana sayfa", "Siparisler", "Hesap"))]
        objects += [(f"f-{index}", "input", "textbox", name) for index, name in enumerate(("Ad", "Soyad"))] + [("r0", "div", "button", "Sepetim (2)")]
        for state in ("", "yeni"):
            self.go(state)
            for entry in objects:
                with self.subTest(entry[-1], state=state):
                    self.act("object.click", self.saved(*entry))
                    self.assertEqual(self.said(), entry[-1].split(" (")[0])


class SavedListTests(unittest.TestCase):
    def test_a_saved_test_counts_and_compares(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        page = Path(folder.name) / "sayfa.html"
        page.write_text(CAMERA, encoding="utf-8")
        project = Project.create(Path(folder.name) / "p", "p")
        for key, target in (("isaretler", MARKS), ("satirlar", ROWS)):
            project.save(f"objects/web/{key}.json", {"id": key, "key": f"sayfa.{key}", "engine": "web", "locator": target["locator"], "alternatives": []})
        steps = [new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": page.as_uri()}), {**new_step("object.list_count", "isaretler", {"value": "colors"}), "store": "renkler"},
                 new_step("assert.list_colors", "satirlar", {"expected": "${renkler}"}), new_step("assert.list_same", "isaretler", {"destination": "satirlar", "by": "text"}),
                 new_step("object.list_click", "satirlar", {"text": "Otobüs"}), {**new_step("assert.list", "isaretler", {"compare": "exact", "expected": 9}), "timeout": .5}]
        project.save("test_cases/a.json", {"id": "a", "name": "Deneme", "mode": "steps", "steps": steps})
        results = Runner(project, headless=True).run(cases=["test_cases/a.json"])[0]["cases"][0]["steps"]
        self.assertEqual([step["status"] for step in results], ["PASS"] * 6 + ["FAIL"], [step.get("message") for step in results])


class FamilyTests(unittest.TestCase):
    def setUp(self):
        self.catalog = WebCatalog()
        self.entries = [self.catalog.ingest(self.mark(number)) for number in range(3)]
        self.other = self.catalog.ingest(raw("Kaydet", "save"))

    @staticmethod
    def mark(number):
        return raw(f"det-{number}", f"det-{number}", tag="div", kin={"css": "[id^=det]", "count": 3}, look={"path": "div"})

    def test_a_group_keeps_every_object_and_takes_new_ones(self):
        before = [entry["locators"] for entry in self.entries]
        home = self.catalog.gather_alike(self.entries[1], "İşaretler")
        self.assertEqual([entry["id"] for entry in self.catalog.children(home["id"])], [entry["id"] for entry in self.entries])
        self.assertEqual([entry["locators"] for entry in self.entries], before)
        self.assertNotEqual(self.other["parent"], home["id"])
        self.assertEqual(self.catalog.ingest(self.mark(9))["parent"], home["id"])
        again = WebCatalog.from_document(json.loads(json.dumps(self.catalog.document())))
        self.assertEqual(len(again.children(home["id"])), 4)
        self.assertTrue(again.is_family(again.node(home["id"])))
        self.assertIsNone(self.catalog.home_of(self.other))

    def test_a_group_is_undone_or_taken_apart(self):
        self.catalog.gather_alike(self.entries[0], "İşaretler")
        self.catalog.undo()
        self.assertEqual(len(self.catalog.items), 4)
        home = self.catalog.gather_alike(self.catalog.items[0], "İşaretler")
        parent = home["parent"]
        self.catalog.dissolve(home)
        self.assertEqual({entry["parent"] for entry in self.catalog.items}, {parent})
        self.assertEqual(len(self.catalog.items), 4)

    def test_what_is_on_the_page_is_summed_up(self):
        home = self.catalog.gather_alike(self.entries[0], "İşaretler")
        items = [{"text": text, "name": text, "color": color} for text, color in (("Kamyon", "kirmizi"), ("Araba", "mavi"))]
        self.assertEqual(dict(rows(home))["Şu an sayfada"], "3 tane")
        self.assertEqual(rows(home, {"list": items}), [("Şu an sayfada", "2 tane"), ("Renklere göre", "1 kırmızı, 1 mavi"), ("Yazıları", "kırmızı Kamyon, mavi Araba")])


if __name__ == "__main__":
    unittest.main()
