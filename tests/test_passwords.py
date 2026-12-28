import base64
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare

prepare()
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton

from app.projects.project import Project, new_step, read_json, write_text
from app.ui.components.passwords import PasswordSheet
from automation import passwords
from automation.errors import AutomationError
from automation.runner import Runner
from automation.runtime import Runtime
from test_feedback import StudioCase

SECRET = "Gizli-Parola 42 ğüş"
LOGIN = """<!doctype html><meta charset=utf-8><title>Giriş</title>
<input id=kullanici><input id=parola type=password><button id=goster onclick="document.querySelector('#parola').type='text'">Göster</button>
<button id=degistir onclick="const eski=document.querySelector('#parola'),yeni=document.createElement('input');yeni.id='acik';yeni.value=eski.value;eski.replaceWith(yeni)">Değiştir</button>
<button id=kopya onclick="document.querySelector('#kullanici').value=document.querySelector('#parola').value;document.body.append(document.createElement('i'))">Kopyala</button>
<button id=gonder onclick="fetch('/giris',{method:'POST',body:document.querySelector('#parola').value}).then(a=>a.text()).then(t=>document.querySelector('#sonuc').textContent=t)">Gir</button><p id=sonuc></p>
<textarea id=not></textarea><iframe src="/ic"></iframe>"""
INNER = "<!doctype html><meta charset=utf-8><input id=ic type=password>"


class Vault(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        kept = patch.dict(os.environ, {passwords.FOLDER: str(self.root / "kasa")})
        kept.start()
        self.addCleanup(kept.stop)


class StoreTests(Vault):
    def test_the_file_never_holds_the_password(self):
        passwords.keep("Giriş", "https://a.test/giris?x=1", SECRET)
        raw = passwords.store().read_bytes()
        sealed = base64.b64decode(read_json(passwords.store())["Giriş"]["data"])
        for form in (SECRET, SECRET.encode("utf-8").hex(), "Gizli"):
            for coding in ("utf-8", "utf-16-le"):
                self.assertNotIn(form.encode(coding), raw + sealed)
        self.assertEqual(passwords.records()["Giriş"]["place"], "https://a.test")
        self.assertEqual(passwords.reveal("Giriş", "https://a.test/baska"), SECRET)

    def test_moving_the_record_to_another_place_or_name_breaks_it(self):
        passwords.keep("Giriş", "https://a.test", SECRET)
        record = read_json(passwords.store())["Giriş"]
        for name, place in (("Giriş", "https://kotu.test"), ("Başka", "https://a.test"), ("Giriş", "notepad.exe")):
            with self.subTest(name=name, place=place):
                write_text(passwords.store(), json.dumps({name: {**record, "place": place}}))
                with self.assertRaisesRegex(AutomationError, "açılamadı"):
                    passwords.reveal(name, place)

    def test_another_site_is_refused(self):
        passwords.keep("Giriş", "https://a.test:8443", SECRET)
        for address in ("https://a.test", "http://a.test:8443", "https://a.test.kotu.com:8443", "https://b.a.test:8443", "about:blank", "", "https://a.test@kotu.com:8443"):
            with self.subTest(address), self.assertRaisesRegex(AutomationError, "yazılmadı"):
                passwords.reveal("Giriş", address)

    def test_places_are_read_the_same_way(self):
        for address, place in (("https://A.Test:443/x", "https://a.test"), ("http://a.test:80", "http://a.test"), ("http://127.0.0.1:81/", "http://127.0.0.1:81"), ("https://şirket.com", "https://" + "şirket.com".encode("idna").decode()),
                               (r"C:\\Program Files\\Uygulama\\GIRIS.exe", "giris.exe"), ("a.test", ""), ("javascript:1", ""), ("http://[", "")):
            with self.subTest(address):
                self.assertEqual(passwords.place_of(address), place)

    def test_empty_answers_are_told_and_nothing_is_written(self):
        for given in (("", "https://a.test", "x"), ("A", "a", "x"), ("A", "https://a.test", "")):
            with self.subTest(given), self.assertRaises(ValueError):
                passwords.keep(*given)
        self.assertFalse(passwords.store().exists())

    def test_a_broken_file_is_kept_aside(self):
        write_text(passwords.store(), "{bozuk")
        self.assertEqual(passwords.records(), {})
        passwords.keep("A", "https://a.test", "x")
        self.assertEqual([path.read_text(encoding="utf-8") for path in passwords.store().parent.glob("*bozuk*")], ["{bozuk"])
        passwords.forget("A")
        self.assertEqual(passwords.records(), {})

    def test_names_cannot_break_the_reference(self):
        name = passwords.keep("  Giriş ${x} {y}  parolası ", "https://a.test", "x")
        self.assertEqual((name, passwords.asked(passwords.reference(name))), ("Giriş x y parolası", name))

    def test_a_sealed_password_says_nothing(self):
        passwords.keep("A", "https://a.test", SECRET)
        sealed = passwords.Sealed("A", lambda _: None)
        self.assertEqual((str(sealed), repr(sealed), f"{sealed}"), ("***", "***", "***"))
        with self.assertRaises(TypeError):
            __import__("pickle").dumps(sealed)


class Page(BaseHTTPRequestHandler):
    got = []

    def answer(self, body, kind="text/html; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def do_GET(self):
        self.answer(INNER if self.path == "/ic" else LOGIN)

    def do_POST(self):
        self.got.append(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        self.answer("Hoş geldin")

    def log_message(self, *_):
        pass


class WritingTests(Vault):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.site = f"http://127.0.0.1:{self.server.server_port}"
        self.project = Project.create(self.root / "proje", "Kasa")
        self.events = []
        self.runtime = Runtime(self.project, headless=True, emit=self.events.append)
        self.addCleanup(self.runtime.close)
        passwords.keep("Giriş", self.site, SECRET)
        Page.got.clear()

    @staticmethod
    def spot(name):
        return {"engine": "web", "locator": {"kind": "css", "value": name}, "metadata": {}}

    def open(self):
        self.runtime.action("web.open")
        self.runtime.action("web.navigate", params={"url": self.site})

    def write(self, name="#parola", value="${parola:Giriş}"):
        return self.runtime.action("object.write", self.spot(name), {"value": value}, 5)

    def value(self, name="#parola"):
        return self.runtime.web.active().evaluate("name => document.querySelector(name)?.value", name)

    def test_the_password_reaches_the_site_and_nothing_else(self):
        self.open()
        self.write()
        self.runtime.action("object.click", self.spot("#gonder"))
        self.runtime.action("assert.text", self.spot("#sonuc"), {"expected": "Hoş geldin"}, 5)
        self.assertEqual(Page.got, [SECRET])
        self.assertEqual(self.runtime.redact(f"a {SECRET} b"), "a *** b")
        self.assertEqual(self.runtime.action("object.read_value", self.spot("#parola")), "***")
        self.assertEqual(self.runtime.operate("read_value", self.spot("#parola")), "***")

    def test_a_page_on_this_computer_is_a_place_of_its_own(self):
        pages = [self.root / f"{name}.html" for name in ("giris", "baska")]
        for page in pages:
            page.write_text("<input id=parola type=password>", encoding="utf-8")
        passwords.keep("Dosya", pages[0].as_uri(), SECRET)
        self.runtime.action("web.open")
        self.runtime.action("web.navigate", params={"url": pages[0].as_uri() + "?a=1#b"})
        self.write(value="${parola:Dosya}")
        self.assertEqual(self.value(), SECRET)
        self.runtime.action("web.navigate", params={"url": pages[1].as_uri()})
        with self.assertRaisesRegex(AutomationError, "için kayıtlı"):
            self.write(value="${parola:Dosya}")
        self.assertEqual(self.value(), "")

    def test_a_visible_field_is_refused(self):
        self.open()
        for name in ("#kullanici", "#not"):
            with self.subTest(name), self.assertRaisesRegex(AutomationError, "gösteriyor"):
                self.write(name)
            self.assertEqual(self.value(name), "")
        self.assertEqual(self.runtime.secrets, set())

    def test_every_other_use_is_refused(self):
        self.open()
        for action, target, params in (("object.append", self.spot("#parola"), {"value": "${parola:Giriş}"}), ("object.write", self.spot("#parola"), {"value": "a${parola:Giriş}"}),
                                       ("web.type", "", {"text": "${parola:Giriş}"}), ("runtime.log", "", {"message": "${ parola: Giriş }"}), ("runtime.set", "", {"name": "x", "value": "${parola:Giriş}"}),
                                       ("windows.type_text", "", {"text": "${parola:Giriş}"}), ("windows.clipboard", "", {"operation": "write", "text": "${parola:Giriş}"}),
                                       ("web.navigate", "", {"url": self.site + "/?a=${parola:Giriş}"}), ("web.storage", "", {"area": "local", "operation": "write", "key": "a", "value": "${parola:Giriş}"})):
            with self.subTest(action), self.assertRaisesRegex(AutomationError, "yalnız bir parola alanına"):
                self.runtime.action(action, target, params, 3)
        self.assertEqual((self.value(), self.runtime.secrets), ("", set()))

    def test_showing_the_field_wipes_it(self):
        self.open()
        for name, shown in (("#goster", "#parola"), ("#degistir", "#acik"), ("#kopya", "#kullanici")):
            with self.subTest(name):
                self.runtime.action("web.navigate", params={"url": self.site})
                self.write()
                self.assertEqual(self.value(), SECRET)
                self.runtime.action("object.click", self.spot(name))
                self.assertEqual(self.value(shown), "")

    def test_a_read_password_cannot_be_written_elsewhere(self):
        self.open()
        self.write()
        self.runtime.variables["kopya"] = SECRET
        for action, target, params in (("object.write", self.spot("#kullanici"), {"value": "${kopya}"}), ("web.type", "", {"text": "x${kopya}"}), ("windows.clipboard", "", {"operation": "write", "text": "${kopya}"})):
            with self.subTest(action), self.assertRaisesRegex(AutomationError, "başka bir yere"):
                self.runtime.action(action, target, params, 3)
        self.assertEqual(self.value("#kullanici"), "")

    def test_the_site_is_the_one_of_the_field(self):
        self.open()
        inner = {"engine": "web", "locator": {"kind": "css", "value": "#ic", "frames": ["iframe"]}, "metadata": {}}
        page = self.runtime.web.active()
        page.frame_locator("iframe").locator("#ic").wait_for()
        self.runtime.action("object.write", inner, {"value": "${parola:Giriş}"}, 5)
        self.assertEqual(page.frame_locator("iframe").locator("#ic").input_value(), SECRET)

    def test_another_site_gets_nothing(self):
        passwords.keep("Başka", "https://a.test", SECRET)
        self.open()
        with self.assertRaisesRegex(AutomationError, "https://a.test için kayıtlı"):
            self.write(value="${parola:Başka}")
        with self.assertRaisesRegex(AutomationError, "kayıtlı değil"):
            self.write(value="${parola:Yok}")
        self.assertEqual(self.value(), "")

    def test_a_table_can_name_the_password(self):
        self.open()
        self.runtime.variables["data"] = {"parola": "${parola:Giriş}"}
        self.write(value="${data.parola}")
        self.assertEqual(self.value(), SECRET)

    def test_a_whole_run_leaves_no_trace(self):
        relative = self.project.create_case("Giriş")
        steps = [new_step("web.open"), new_step("web.navigate", params={"url": self.site}), new_step("object.write", self.spot("#parola"), {"value": "${parola:Giriş}"}),
                 new_step("object.read_value", self.spot("#parola"), store="okunan"), new_step("runtime.log", params={"message": "Okunan: ${okunan}"}),
                 new_step("object.click", self.spot("#gonder")), new_step("assert.value", self.spot("#parola"), {"expected": "yanlis"}, timeout=1)]
        self.project.save(relative, {**read_json(self.project.path(relative)), "steps": steps})
        events = []
        report, _ = Runner(self.project, headless=True, emit=events.append).run(cases=[relative])
        self.assertEqual([step["status"] for step in report["cases"][0]["steps"]], ["PASS"] * 6 + ["FAIL"])
        self.assertEqual(Page.got, [SECRET])
        self.assertNotIn(SECRET, json.dumps(events, ensure_ascii=False, default=str))
        for path in self.project.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(SECRET.encode("utf-8"), path.read_bytes(), path)

    def test_a_python_test_can_write_it_but_not_read_it(self):
        relative = self.project.create_case("Kod", "python")
        data = read_json(self.project.path(relative))
        write_text(self.project.path(data["script"]), f"""from automation import *
open_browser()
navigate({self.site!r})
alan = {self.spot('#parola')!r}
write(alan, "${{parola:Giriş}}")
expect_equal("***", read_value(alan))
""")
        report, _ = Runner(self.project, headless=True, emit=self.events.append).run(cases=[relative])
        self.assertEqual(report["status"], "PASS", report["cases"][0])


class ScreenTests(StudioCase):
    site = "https://giris.test"

    def field(self, name="Parola", sensitive=True):
        relative = self.project.capture_object("web", name, {"kind": "css", "value": f"#{name}"}, {"name": name, "tag": "input", "type": "password", "sensitive": sensitive, "page_url": self.site + "/oturum"})
        return read_json(self.project.path(relative))["id"]

    def editor(self, value):
        step = new_step("object.write", self.field(), {"value": value})
        self.project.save(self.case, {**read_json(self.project.path(self.case)), "steps": [step]})
        self.studio.refresh_project()
        editor = self.studio.open_editor(self.case)
        editor.steps.grid.selectRow(0)
        self.app.processEvents()
        return editor

    def fill(self, act, name="", password=SECRET, place=None):
        seen = []

        def answer(sheet):
            seen.append((sheet.name.text(), sheet.place.currentText(), sheet.password.text(), sheet.password.echoMode()))
            if name:
                sheet.name.setText(name)
            sheet.password.setText(password)
            if place is not None:
                sheet.place.setEditText(place)
            sheet.save()
            return 1

        with patch.object(PasswordSheet, "exec", answer):
            act()
        return seen

    def test_a_new_password_is_chosen_and_never_shown(self):
        editor = self.editor(passwords.UNSET)
        self.assertIn("Parola seçilmedi", editor.steps.grid.problems()[0].text)
        field = editor.panel.form.fields["deger"]
        seen = self.fill(field.new_btn.click, "Test kullanıcısı")
        self.assertEqual(seen, [("", self.site, "", QLineEdit.EchoMode.Password)])
        self.assertIn("Test kullanıcısı", field.editor.currentText())
        self.assertTrue(editor.panel.save())
        self.assertEqual(editor.steps.steps[0]["params"]["value"], "${parola:Test kullanıcısı}")
        self.assertEqual(editor.steps.grid.problems(), [])
        self.assertIn("Kayıtlı parola: Test kullanıcısı", [editor.steps.grid.item(0, column).text() for column in range(6)])
        self.assertTrue(self.studio.save_editor(editor))
        for path in Path(self.config.name).rglob("*"):
            if path.is_file():
                self.assertNotIn(SECRET.encode("utf-8"), path.read_bytes(), path)

    def test_a_typed_password_is_masked_and_offered_to_be_saved(self):
        editor = self.editor(passwords.UNSET)
        field = editor.panel.form.fields["deger"]
        QTest.keyClicks(field.editor.lineEdit(), "gizli yazi")
        self.assertEqual(field.editor.lineEdit().echoMode(), QLineEdit.EchoMode.Password)
        self.assertFalse(editor.panel.save())
        self.assertIn("Yeni parola", editor.panel.error.text())
        seen = self.fill(field.new_btn.click, "A", "gizli yazi")
        self.assertEqual(seen[0][2], "gizli yazi")
        self.assertTrue(editor.panel.save())
        self.assertNotIn("gizli yazi", json.dumps(editor.steps.steps))

    def test_the_password_of_the_site_comes_first(self):
        passwords.keep("Alakasız", "https://baska.test", "x")
        passwords.keep("Bizim", self.site, "y")
        editor = self.editor(passwords.UNSET)
        field = editor.panel.form.fields["deger"]
        self.assertEqual([choice[0] for choice in field.choices], ["${parola:Bizim}", "${parola:Alakasız}"])
        field.editor.setCurrentIndex(0)
        self.assertTrue(editor.panel.save())
        self.assertEqual(editor.steps.steps[0]["params"]["value"], "${parola:Bizim}")

    def test_a_missing_password_is_told_and_can_be_entered(self):
        editor = self.editor("${parola:Ortak}")
        self.assertIn("“Ortak” parolası bu bilgisayarda kayıtlı değil", editor.steps.grid.problems()[0].text)
        seen = self.fill(editor.panel.form.fields["deger"].new_btn.click)
        self.assertEqual(seen[0][:2], ("Ortak", self.site))
        self.app.processEvents()
        self.assertEqual(editor.steps.grid.problems(), [])

    def test_variables_still_work_in_the_field(self):
        editor = self.editor("${data.parola}")
        field = editor.panel.form.fields["deger"].editor
        self.assertEqual((field.currentText(), field.lineEdit().echoMode()), ("${data.parola}", QLineEdit.EchoMode.Normal))
        field.setEditText("${env:BENIM}")
        self.assertTrue(editor.panel.save())
        self.assertEqual(editor.steps.steps[0]["params"]["value"], "${env:BENIM}")

    def test_the_settings_list_adds_changes_and_deletes(self):
        self.studio.open_settings()
        page = self.studio.settings_page
        page.show_section("Parolalar")
        self.fill(page.passwords.add, "Bir", place="giris.test")
        self.assertEqual(passwords.records()["Bir"]["place"], "https://giris.test")
        self.assertEqual(passwords.reveal("Bir", self.site), SECRET)
        change = next(control for control in page.passwords.findChildren(QPushButton) if control.text() == "Değiştir")
        seen = self.fill(change.click, password="yeni")
        self.assertEqual((seen[0][2], passwords.reveal("Bir", self.site)), ("", "yeni"))
        texts = " ".join(label.text() for label in page.passwords.findChildren(QLabel))
        self.assertNotIn("yeni", texts)
        with patch("app.ui.components.passwords.ask", return_value=True):
            page.passwords.remove("Bir")
        self.assertEqual(passwords.records(), {})

    def test_wrong_answers_stay_in_the_window(self):
        sheet = PasswordSheet(self.studio)
        for name, place, password, told in (("", self.site, "x", "ad ver"), ("A", "", "x", "siteyi"), ("A", self.site, "", "Parolayı yaz")):
            sheet.name.setText(name)
            sheet.place.setEditText(place)
            sheet.password.setText(password)
            sheet.save()
            self.assertIn(told, sheet.error.text())
        self.assertEqual((sheet.saved, passwords.records()), ("", {}))
        with patch("app.ui.components.passwords.ask", return_value=False) as asked:
            passwords.keep("A", self.site, "eski")
            sheet.password.setText("yeni")
            sheet.save()
        self.assertEqual((asked.call_count, passwords.reveal("A", self.site)), (1, "eski"))
        sheet.deleteLater()


if __name__ == "__main__":
    unittest.main()
