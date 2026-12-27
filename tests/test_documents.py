import json
import os
import tempfile
import unittest
from pathlib import Path

from app.bootstrap import prepare
prepare()

from PySide6.QtWidgets import QApplication
from app.projects.project import Project
from app.ui.steps.operation_form import Lines, OperationForm
from app.ui.steps.step_view import value_text
from automation.documents import pdf_text, sheet_rows
from automation.operations import KEYWORDS, registry
from automation.runtime import Runtime
from automation.service import reachable, trusted
from made_files import pdf, service, workbook


class ReadingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "Türkçe Klasör"

    def test_excel_values_look_like_they_do_in_excel(self):
        cells = [("A", '<c r="A2" t="inlineStr"><is><r><t>Ay</t></r><r><t>şe</t></r></is></c>'), ("B", '<c r="B2"><v>1249.5</v></c>'), ("C", '<c r="C2"><v>0.30000000000000004</v></c>'),
                 ("D", '<c r="D2" s="1"><v>46022</v></c>'), ("E", '<c r="E2" s="2"><v>46022.5625</v></c>'), ("F", '<c r="F2" t="b"><v>1</v></c>'), ("G", '<c r="G2" t="str"><f>A1</f><v>hesap</v></c>'),
                 ("H", '<c r="H2" s="3"><v>12</v></c>'), ("AA", '<c r="AA2"><v>7</v></c>')]
        heads = "".join(f'<c r="{place}1" t="inlineStr"><is><t>{place}</t></is></c>' for place, _ in cells)
        body = f'<row r="1">{heads}<c r="AB1" t="inlineStr"><is><t>Boş</t></is></c></row><row r="2">{"".join(cell for _, cell in cells)}</row><row r="3"><c r="A3"/></row>'
        rows = sheet_rows(workbook(self.root / "değerler.xlsx", body, forms=("dd/mm/yyyy hh:mm", '#,##0 "gün"'), hidden=True))
        self.assertEqual(rows, [{"A": "Ayşe", "B": "1249.5", "C": "0.3", "D": "31.12.2025", "E": "31.12.2025 13:30", "F": True, "G": "hesap", "H": "12", "AA": "7", "Boş": ""}])

    def test_an_excel_file_from_an_old_mac_keeps_its_dates(self):
        rows = sheet_rows(workbook(self.root / "mac.xlsx", '<row r="1"><c r="A1" t="inlineStr"><is><t>Gün</t></is></c></row><row r="2"><c r="A2" s="1"><v>1</v></c></row>', start='<workbookPr date1904="1"/>'))
        self.assertEqual(rows, [{"Gün": "02.01.1904"}])

    def test_an_empty_excel_file_has_no_rows(self):
        self.assertEqual(sheet_rows(workbook(self.root / "boş.xlsx", "")), [])

    def test_pdf_text_is_read_from_a_folder_with_turkish_letters(self):
        self.assertEqual(pdf_text(pdf(self.root / "Fatura Özeti.pdf", "Toplam: 42")), "Toplam: 42")


class RequestTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "proje", "Deneme")
        server, self.address = service()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        self.runtime = Runtime(self.project, headless=True)
        self.addCleanup(self.runtime.close)

    def test_a_kept_answer_is_used_by_its_fields(self):
        self.runtime.keep("yanit", self.runtime.action("data.request", "", {"url": self.address + "/siparis"}))
        self.assertEqual(self.runtime.expand("${yanit.id} ${yanit.urunler.0.ad}"), "42 Kupa")
        sent = self.runtime.action("data.request", "", {"url": self.address + "/siparis", "method": "POST", "body": '{"no": ${yanit.id}}'})
        self.assertEqual(sent["gelen"], {"no": 42})

    def test_a_key_from_the_environment_stays_hidden(self):
        os.environ["XTUDIO_DENEME_KEY"] = "anahtar-99"
        self.addCleanup(os.environ.pop, "XTUDIO_DENEME_KEY")
        self.assertEqual(self.runtime.action("data.request", "", {"url": self.address + "/gizli", "headers": "Authorization: Bearer ${env:XTUDIO_DENEME_KEY}", "field": "kim"}), "Ayşe")
        self.assertNotIn("anahtar-99", self.runtime.redact("Bearer anahtar-99"))

    def test_a_key_does_not_follow_a_move_to_another_site(self):
        elsewhere, address = service()
        self.addCleanup(lambda: (elsewhere.shutdown(), elsewhere.server_close()))
        for target, wanted in ((self.address, "Bearer anahtar-99"), (address, None)):
            sent = self.runtime.action("data.request", "", {"url": f"{self.address}/tasindi?{target}/basliklar", "headers": "Authorization: Bearer anahtar-99"})
            self.assertEqual(sent.get("Authorization"), wanted)
        self.assertTrue(trusted("http://a.test/x", "https://a.test/y"))
        self.assertFalse(trusted("https://a.test/x", "http://a.test/x"))

    def test_an_unknown_charset_and_a_turkish_address_are_met(self):
        self.assertEqual(self.runtime.action("data.request", "", {"url": self.address + "/kodlama"}), "Çay")
        self.assertEqual(reachable("https://örnek.com:8080/çay?a=ş"), "https://xn--rnek-4qa.com:8080/%C3%A7ay?a=%C5%9F")

    def test_a_saved_password_is_not_sent_to_a_service(self):
        with self.assertRaises(Exception) as caught:
            self.runtime.action("data.request", "", {"url": self.address + "/siparis", "headers": "X-Key: ${parola:deneme}"})
        self.assertNotIn("Sunucu", str(caught.exception))


class RequestFormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def form(self, values=None):
        form = OperationForm()
        self.addCleanup(form.deleteLater)
        form.show_operation(registry()["api_istegi_gonder"], values, complete=True)
        return form

    def test_the_data_box_appears_only_when_data_is_sent(self):
        form = self.form({"adres": "https://magaza.example.com/api", "yontem": "GET"})
        self.assertFalse(form.is_active("veri"))
        form.fields["yontem"].set("POST")
        form.field_changed()
        self.assertTrue(form.is_active("veri") and not form.fields["veri"].isHidden())
        self.assertIsInstance(form.fields["veri"].editor, Lines)

    def test_lines_are_kept_as_written(self):
        heads = "Accept: text/plain\nX-No: 5"
        form = self.form({"adres": "https://magaza.example.com/api", "yontem": "POST", "veri": '{\n "ad": "Şule"\n}', "basliklar": heads})
        action, params = form.build()
        self.assertEqual((action, params["headers"], json.loads(params["body"])), ("data.request", heads, {"ad": "Şule"}))
        form.fields["veri"].insert("${ad}")
        self.assertIn("${ad}", form.fields["veri"].value())

    def test_the_step_says_what_it_asks(self):
        text = value_text({"action": "assert.request", "params": {"url": "https://magaza.example.com/api/siparis", "method": "GET", "field": "durum", "expected": "Hazır", "headers": "Authorization: Bearer x"}})
        self.assertIn("GET", text)
        self.assertIn("durum = Hazır", text)
        self.assertNotIn("Bearer", text)

    def test_everyday_words_find_the_new_steps(self):
        for word, name in (("rest", "api_istegi_gonder"), ("servis", "api_yanitini_kontrol_et"), ("fatura", "pdf_yazisini_oku"), ("python", "kutuphane_islevini_calistir"), ("parola", "yaz")):
            self.assertIn(word, KEYWORDS[name].split(), name)


if __name__ == "__main__":
    unittest.main()
