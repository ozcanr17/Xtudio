import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from action_matrix import Bench, Table
from app.bootstrap import ROOT
from automation import passwords

APART, PARTS = "XTUDIO_TEST_DESKTOP", 3
table = Table()
yes, no, edge = table.yes, table.no, table.edge
MISSING, MANY = "bulunamadı", "nesnesiyle eşleşti"
CALM = {"exists", "visible", "enabled", "checked", "selected", "read_text", "read_value", "bounds", "options", "window_exists", "text", "text_contains", "value", "wait_visible", "wait_exists", "not_exists", "disabled"}


def field(name, wanted):
    return lambda bench, _: bench.until(lambda: bench.act("object.read_value", bench.goal(name)) == wanted)


def vault(place=""):
    def ready(bench):
        os.environ[passwords.FOLDER] = str(bench.root / "kasa")
        passwords.keep("Pencere", place or bench.runtime.windows.program_of(bench.process.pid), "Gizli-Parola 42")
    return ready


def bounds(**wanted):
    return lambda bench, _: all(getattr(bench.bounds(), key) == value for key, value in wanted.items())


def title(bench):
    return bench.title


passes = lambda bench, result: result["passed"] is True
yes("windows.launch", "program açılır", params={"executable": sys.executable, "args": ["-c", "import time; time.sleep(9)"]}, wanted=lambda bench, result: result == bench.runtime.windows.owned[-1].pid and bench.runtime.windows.owned[-1].poll() is None)
no("windows.launch", "olmayan program", params={"executable": "yokboyle.exe"}, said="program")
edge("windows.launch", "boşluklu ve Türkçe bağımsız değişken", run=lambda bench: bench.act("windows.launch", params={"executable": sys.executable, "args": ["-c", "import sys, pathlib; pathlib.Path(sys.argv[1]).write_text('x')", str(bench.root / "çıktı ğ 1.txt")]}), wanted=lambda bench, _: bench.until((bench.root / "çıktı ğ 1.txt").is_file))
yes("windows.window", "taşır", "@", {"operation": "move", "x": 60, "y": 70}, bounds(x=60, y=70))
yes("windows.window", "boyutlandırır", "@", {"operation": "resize", "width": 600, "height": 640}, bounds(width=600, height=640))
yes("windows.window", "küçültür ve geri getirir", "@", run=lambda bench: [bench.act("windows.window", bench.title, {"operation": name}) for name in ("minimize", "restore")], wanted=lambda bench, _: bench.bounds().width > 300)
yes("windows.window", "ekranı kaplar", "@", {"operation": "maximize"}, lambda bench, _: bench.bounds().width >= 1000)
yes("windows.window", "kapatır", "@", {"operation": "close"}, lambda bench, _: bench.until(lambda: bench.process.poll() is not None))
no("windows.window", "olmayan pencere", "Yok Böyle Pencere", {"operation": "bounds"}, said="penceresi açık değil")
no("windows.window", "sıfır genişlik", "@", {"operation": "resize", "width": 0, "height": 10}, said="Pencere")
edge("windows.window", "adının bir bölümüyle", lambda bench: bench.title[:-3], {"operation": "exists", "exact": False}, True)
edge("windows.window", "küçük harfle yazılmış Türkçe ad", lambda bench: bench.title.replace("İ", "i"), {"operation": "exists", "exact": False}, True)
edge("windows.window", "olmayan pencerenin varlığı sorulur", "Yok Böyle Pencere", {"operation": "exists"}, False)
edge("windows.window", "metin olarak gelen sayı", "@", {"operation": "move", "x": "80", "y": "90"}, bounds(x=80, y=90))
yes("assert.window_exists", "pencere var", "@", wanted=passes)
no("assert.window_exists", "pencere yok", "Yok Böyle Pencere", said="Bulunan: Hayır")
edge("assert.window_exists", "adının bir bölümüyle", lambda bench: bench.title[:-3], {"exact": False}, passes)

yes("object.click", "düğmeye basar", "Kaydet", wanted=field("Durum", "kaydedildi ilk"))
no("object.click", "olmayan nesne", "Yok", said=MISSING)
no("object.click", "aynı addan iki düğme", "İkiz", said=MANY)
no("object.click", "pasif düğme", "Kapalı", said="etkin değil")
yes("object.write", "alana yazar", "Ad", {"value": "Ayşe Ğ"}, field("Ad", "Ayşe Ğ"))
no("object.write", "salt okunur alan", "Durum", {"value": "x"}, said="salt okunur")
no("object.write", "yazı alanı olmayan nesne", "Kaydet", {"value": "x"}, said="yazılamıyor")
edge("object.write", "boş değer", "Ad", {"value": ""}, field("Ad", ""))
yes("object.append", "sona ekler", "Ad", {"value": " Şen"}, field("Ad", "ilk Şen"))
yes("object.clear", "boşaltır", "Ad", wanted=field("Ad", ""))
yes("object.write", "kayıtlı parolayı parola alanına yazar", "Şifre", {"value": "${parola:Pencere}"}, field("Durum", "15 harf"), before=vault())
no("object.write", "kayıtlı parola görünen alana yazılmaz", "Ad", {"value": "${parola:Pencere}"}, "gösteriyor", before=vault())
no("object.write", "başka programın parolası", "Şifre", {"value": "${parola:Pencere}"}, "için kayıtlı", before=vault("baska.exe"))
yes("object.read_value", "alanın değeri", "Ad", wanted="ilk")
edge("object.read_value", "listede seçili değer", "Renk", wanted="Kırmızı")
yes("object.read_text", "etiketin yazısı", "Toplam 1.249,50 TL", wanted="Toplam 1.249,50 TL")
yes("object.check", "işaretler", "Onay", wanted=lambda bench, _: bench.act("object.checked", bench.goal("Onay")))
no("object.check", "kutu olmayan nesne", "Kaydet", said="")
yes("object.uncheck", "işareti kaldırır", "Onay", before=lambda bench: bench.act("object.check", bench.goal("Onay")), wanted=lambda bench, _: not bench.act("object.checked", bench.goal("Onay")))
yes("object.select", "açılır listeden seçer", "Renk", {"value": "Mavi"})
yes("object.select", "listeden seçer", "Liste", {"value": "İki"})
yes("object.options", "açılır listenin seçenekleri", "Renk", wanted=["Kırmızı", "Mavi", "Yeşil"])
yes("object.options", "listenin seçenekleri", "Liste", wanted=["Bir", "İki"])
yes("object.bounds", "dört sayı", "Kaydet", wanted=lambda bench, result: len(result) == 4 and min(result[2:]) > 10)
for state, right, wrong in (("exists", "Kaydet", "Yok"), ("visible", "Kaydet", "Gecikmeli"), ("enabled", "Kaydet", "Kapalı"), ("checked", None, "Onay")):
    if right:
        yes(f"object.{state}", "doğru", right, wanted=True)
        yes(f"assert.{state}", "doğru", right, wanted=passes)
    edge(f"object.{state}", "yanlış", wrong, wanted=False)
    no(f"assert.{state}", "yanlış", wrong, said="Bulunan: Hayır")
no("object.checked", "kutu olmayan nesne", "Kaydet", said="")
yes("object.wait_visible", "sonradan görünen", "Gecikmeli", before=lambda bench: bench.act("object.click", bench.goal("Başlat")), wanted=True, timeout=4)
yes("object.wait_hidden", "olmayan nesne kaybolmuş sayılır", "Yok", wanted=True)
no("object.wait_hidden", "hâlâ görünen", "Kaydet", said="")
yes("assert.text", "etiketin yazısı", "Toplam 1.249,50 TL", {"expected": "Toplam 1.249,50 TL"}, passes)
yes("assert.value", "alanın değeri", "Ad", {"expected": "ilk"}, passes)
no("assert.value", "farklı değer", "Ad", {"expected": "son"}, said="Bulunan: ilk")
yes("assert.disabled", "pasif düğme", "Kapalı", wanted=passes)
yes("assert.not_exists", "olmayan nesne", "Yok", wanted=passes)
KINDS_OF = {"Ad": "Edit", "Şifre": "Edit", "Durum": "Edit", "Renk": "ComboBox", "Onay": "CheckBox", "Liste": "List", "Toplam 1.249,50 TL": "Text"}


@unittest.skipUnless(os.environ.get(APART), "Bu denemeler kendi masaustunde calisir")
class NativeWindowMatrix(Bench):
    process, stirred = None, False

    @classmethod
    def arrange(cls):
        cls.title = f"Xtudio İşlem Denemesi {os.getpid()}"
        cls.addClassCleanup(lambda: cls.process and cls.process.kill())

    def fresh(self):
        super().fresh()
        cls = type(self)
        if cls.process is None or cls.process.poll() is not None or self.stirred:
            if cls.process:
                cls.process.kill()
                cls.process.wait()
                cls.process.stdout.close()
            cls.process = subprocess.Popen([sys.executable, str(ROOT / "tests/native_window.py"), self.title, "100", "100", "etkin"], cwd=ROOT, stdout=subprocess.PIPE, text=True,
                                           env={**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONPATH": str(ROOT)})
            cls.process.stdout.readline()
            self.assertTrue(self.until(self.runtime.windows.window(self.title).exists, 10))
            cls.stirred = False

    def act(self, action, target="", params=None, timeout=None):
        if action.partition(".")[2] not in CALM:
            type(self).stirred = True
        return super().act(action, target, params, timeout)

    def goal(self, target):
        if callable(target):
            return target(self)
        if target == "@":
            return self.title
        if not target or target.startswith("Yok "):
            return target
        return {"engine": "windows", "locator": {"window": self.title, "name": target, "control_type": KINDS_OF.get(target, "Button")}}

    def bounds(self):
        return self.runtime.windows.window(self.title).bounds()

    def until(self, check, seconds=3):
        deadline = time.monotonic() + seconds
        while not check():
            if time.monotonic() > deadline:
                return False
            time.sleep(.05)
        return True


table.install(NativeWindowMatrix)


def share(part, answer):
    chosen = unittest.defaultTestLoader.getTestCaseNames(NativeWindowMatrix)[part::PARTS]
    result = unittest.TestResult()
    unittest.TestSuite(map(NativeWindowMatrix, chosen)).run(result)
    failed = [[test.id().rpartition(".")[2], text] for test, text in (*result.failures, *result.errors)] + [[test.id().rpartition(".")[2], "beklenmedik basari"] for test in result.unexpectedSuccesses]
    Path(answer).write_text(json.dumps({"run": result.testsRun, "failed": failed}), encoding="utf-8")


@unittest.skipUnless(sys.platform == "win32" and not os.environ.get(APART), "Windows gerekir")
class SeparateDesktopTests(unittest.TestCase):
    def test_every_native_row_on_a_desktop_of_its_own(self):
        import win32con
        import win32event
        import win32process
        import win32security
        import win32service
        name = f"XtudioTest{os.getpid()}"
        desktop = win32service.CreateDesktop(name, 0, win32con.GENERIC_ALL, win32security.SECURITY_ATTRIBUTES())
        self.addCleanup(desktop.CloseDesktop)
        start = win32process.STARTUPINFO()
        start.lpDesktop = name
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            answers = [Path(folder) / f"{part}.json" for part in range(PARTS)]
            started = [win32process.CreateProcess(None, subprocess.list2cmdline([sys.executable, str(Path(__file__)), str(part), str(answer)]), None, None, False, win32con.CREATE_NO_WINDOW,
                                                  {**os.environ, APART: name, "PYTHONPATH": os.pathsep.join((str(ROOT / "tests"), str(ROOT)))}, str(ROOT), start) for part, answer in enumerate(answers)]
            for process, *_ in started:
                if win32event.WaitForSingleObject(process, 240_000):
                    win32process.TerminateProcess(process, 1)
            found = [json.loads(answer.read_text(encoding="utf-8")) for answer in answers]
        self.assertEqual(sum(item["run"] for item in found), len(table.cases))
        for item in found:
            for test, text in item["failed"]:
                with self.subTest(test):
                    self.fail(text)


if __name__ == "__main__":
    share(int(sys.argv[1]), sys.argv[2]) if len(sys.argv) > 2 else unittest.main()
