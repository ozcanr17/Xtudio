import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from app.projects.project import Project
from automation import inspection
from automation.errors import AmbiguousTarget, MissingTarget
from automation.operations import registry
from automation.runtime import Runtime
from automation.web import Web

ROWS = "".join(f"""<tr onclick="son.textContent='satır {name}'"><td>{name}</td><td>{city}</td><td>{total}</td><td><button onclick="event.stopPropagation();son.textContent='sil {name}'">Sil</button>
<button aria-label="Düzenle" onclick="event.stopPropagation();son.textContent='düzenle {name}'">+</button></td></tr>""" for name, city, total in (("Ayşe", "İzmir", 120), ("Ali", "Bursa", 75), ("Ali Can", "İzmir", 9)))
PAGE = f"""<!doctype html><html lang="tr"><meta charset="utf-8"><title>Tablolar</title><p id="son">-</p>
<table id="t"><thead><tr><th>Ad</th><th>Şehir</th><th>Tutar</th><th>İşlem</th></tr></thead><tbody>{ROWS}</tbody></table>
<div role="grid" id="g"><div role="row"><span role="columnheader">Kod</span><span role="columnheader">Durum</span></div>
<div role="row"><span role="gridcell">A1</span><span role="gridcell">Hazır</span></div><div role="row"><span role="gridcell">B2</span><span role="gridcell">Bekliyor</span></div></div>
<table id="y"><tr><th>Ürün</th><th>Adet</th></tr></table>
<script>setTimeout(()=>y.insertAdjacentHTML('beforeend','<tr><td>Kalem</td><td>4</td></tr>'),900)</script></html>"""
CARD = """<section><h3>Ürün {0}</h3><button title="Ekle">Sepete ekle</button><button aria-label="Beğen {0}">+</button><label>Adet {0}<input type="number"></label>
<label for="n{0}">Not <b>{0}</b></label><textarea id="n{0}"></textarea><a href="?u={0}">İncele</a><button>Tekil {0}</button><select><option>1</select></section>"""


class TableTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.runtime = Runtime(Project.create(self.root / "p", "Tablolar"), headless=True)
        self.addCleanup(self.runtime.close)

    def do(self, name, css="", timeout=3, **values):
        operation = registry()[name]
        action, params = operation.build({**operation.defaults(), **values})
        self.runtime.timeout = timeout
        return self.runtime.action(action, {"engine": "web", "locator": {"kind": "css", "value": css}} if css else "", params)

    def test_rows_and_columns_are_found_by_what_they_say(self):
        page = self.root / "sayfa.html"
        page.write_text(PAGE, encoding="utf-8")
        self.do("tarayici_ac", timeout=20)
        self.do("sayfaya_git", timeout=10, sayfa_adresi=page.as_uri())
        cells = [("#t", "ayşe", "tutar", "120"), ("#t", 1, 1, "Bursa"), ("#t", "Ali", "Şehir", "Bursa"), ("#g", "B2", "Durum", "Bekliyor"), ("#y", "Kalem", "Adet", "4")]
        for css, row, column, wanted in cells:
            with self.subTest(row=row, column=column):
                self.assertEqual(self.do("hucreyi_oku", css, satir=row, sutun=column), wanted)
        self.assertEqual((self.do("satir_sayisini_oku", "#t"), self.do("satir_sayisini_oku", "#g")), (3, 2))
        for row, part, wanted in (("Ayşe", "Sil", "sil Ayşe"), ("Ali", "düzenle", "düzenle Ali"), ("Ali Can", "", "satır Ali Can"), (0, "Şehir", "satır Ayşe")):
            with self.subTest(row=row, part=part):
                self.do("satirda_tikla", "#t", satir=row, neye=part)
                self.assertEqual(self.do("metni_oku", "#son"), wanted)
        for error, row, column in ((AmbiguousTarget, "İzmir", "Tutar"), (MissingTarget, "Veli", "Tutar"), (MissingTarget, "Ali", "Yaş")):
            with self.subTest(row=row, column=column), self.assertRaises(error):
                self.do("hucreyi_oku", "#t", timeout=.3, satir=row, sutun=column)

    def test_lines_collect_in_a_file(self):
        for how, text in (("bastan", "Ad;Tutar"), ("sona", "Ayşe;120")):
            self.do("dosyaya_yaz", yazi=text, nasil=how)
        path = self.runtime.project.path("resources/sonuclar.csv")
        self.assertEqual(path.read_text(encoding="utf-8-sig").splitlines(), ["Ad;Tutar", "Ayşe;120"])
        self.do("dosyaya_yaz", yazi="Yeni", nasil="bastan")
        self.assertEqual(path.read_text(encoding="utf-8-sig").splitlines(), ["Yeni"])

    def test_every_operation_says_what_it_does(self):
        self.assertEqual([name for name, item in registry().items() if item.description.rstrip(".") == item.label], [])

    def test_a_crowded_page_gives_the_same_locators_as_a_full_check(self):
        page = self.root / "kalabalik.html"
        page.write_text("<!doctype html><meta charset='utf-8'>" + "".join(CARD.format(number) for number in range(40)), encoding="utf-8")
        found = []
        for crowd in (10 ** 9, 0):
            with patch.object(inspection, "CROWD", crowd):
                inspector = inspection.WebInspector(Web(headless=True, timeout=5))
                try:
                    inspector.open(page.as_uri())
                    found.append([(row["role"], row["name"], row["locators"]) for row in inspector.scan()])
                finally:
                    inspector.close()
        self.assertGreater(len(found[0]), 300)
        self.assertEqual(*found)


if __name__ == "__main__":
    unittest.main()
