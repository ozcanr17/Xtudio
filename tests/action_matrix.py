import re
import tempfile
import threading
import time
import unittest
import wave
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from app.bootstrap import prepare
prepare()

import numpy as np
from playwright.sync_api import Error as BrowserError

from app.projects.project import Project, read_json, write_text
from automation.errors import AssertionFailure, AutomationError
from automation.messages import explain
from automation.runner import Runner
from automation.runtime import Runtime
from test_every_action import PAGE, QuietHandler

POSITIVE, NEGATIVE, EDGE = "olumlu", "olumsuz", "sinir"
KINDS = (POSITIVE, NEGATIVE, EDGE)
REFUSALS = (AssertionFailure, AutomationError, BrowserError, ValueError, OSError)
RAW = re.compile(r"\b(?:Locator|Keyboard|Page|Mouse)\.|\b(?:the|with|and|of|is|not|for|to|Unknown|Invalid|invalid|Missing|cannot|urlopen|unknown|must|required|Error)\b|WinError|Errno")
SHORT, PATIENCE = .4, 4
EXTRA = """<button class="ikiz">Bir</button><button class="ikiz">İki</button>
<input id="salt" readonly value="salt"><input id="pasif" disabled value="p"><input id="tarih" type="date"><input id="sayi" type="number">
<input id="kaydirici" type="range" min="0" max="10" value="3"><textarea id="uzun"></textarea><div id="serbest" contenteditable="true">eski</div>
<select id="coklu" multiple><option>A</option><option>B</option><option>C</option></select><input type="radio" name="r" id="r1"><input type="radio" name="r" id="r2">
<div style="position:relative;width:160px;height:40px"><button id="ortulu" onclick="son.textContent='örtülü'">Örtülü</button><div style="position:absolute;inset:0;background:#eee"></div></div>
<button id="gecikmeli" disabled onclick="son.textContent='gecikmeli'">Gecikmeli</button><button id="hicbir">Hiçbir şey yapmaz</button>
<p id="bosluk">  Çok   boşluklu yazı </p><p id="turkce">İĞÜŞÖÇ ığüşöç</p><p id="tutar">1.249,50 TL</p><p id="saydam" style="color:rgba(0,0,0,.5)">Saydam</p>
<a id="kirik" href="yok.html">Kırık</a><input type="file" id="cok" multiple><button id="sekmeac" onclick="window.open('ikinci.html')">Sekme aç</button>
<button id="uyar" onclick="alert('Dikkat: İĞÜ');son.textContent='uyarıldı'">Uyar</button><button id="onayla" onclick="son.textContent=confirm('Silinsin mi?')?'evet':'hayır'">Onayla</button>
<table id="bos"><tbody></tbody></table><table id="ikizler"><tbody><tr><td>elma</td><td>1</td></tr><tr><td>elma</td><td>2</td></tr></tbody></table>
<div role="tab" id="sekme2" aria-selected="false">Sekme 2</div><iframe id="cerceve" srcdoc="<button id='ic' onclick=&quot;this.textContent='basıldı'&quot;>İç düğme</button>"></iframe>
<div id="golge"></div><button id="uzakta" style="position:absolute;top:2600px" onclick="son.textContent='uzakta'">Uzakta</button>
<script>setTimeout(()=>{gecikmeli.disabled=false},700);golge.attachShadow({mode:'open'}).innerHTML='<button id="ici" onclick="this.textContent=\\'gölge\\'">Gölge</button>'</script>
<ul id="araclar"><li data-id="1" style="color:#c62828" onclick="son.textContent='araç 1'">Kamyon</li><li data-id="2" style="color:#1565c0" onclick="son.textContent='araç 2'">Araba</li><li data-id="3" style="color:#c62828" onclick="son.textContent='araç 3'">Araba</li></ul>
<ul id="ozet"><li data-id="8" style="color:#c62828">Araba</li><li data-id="7" style="color:#c62828">Kamyon</li><li data-id="9" style="color:#1565c0">Araba</li></ul>
<button id="yanpanel" onclick="this.textContent=this.textContent==='Paneli gizle'?'Paneli göster':'Paneli gizle'">Paneli gizle</button></body>"""


class Refused:
    __slots__ = ("part",)

    def __init__(self, part):
        self.part = part


class Case:
    __slots__ = ("action", "kind", "name", "target", "params", "wanted", "known", "before", "timeout", "run")

    def __init__(self, action, kind, name, target="", params=None, wanted=None, known="", before=None, timeout=None, run=None):
        self.action, self.kind, self.name, self.target, self.params = action, kind, name, target, params or {}
        self.wanted, self.known, self.before, self.timeout, self.run = wanted, known, before, timeout, run


class Table:
    __slots__ = ("cases",)

    def __init__(self):
        self.cases = []

    def yes(self, action, name, target="", params=None, wanted=None, **more):
        self.cases.append(Case(action, POSITIVE, name, target, params, wanted, **more))

    def no(self, action, name, target="", params=None, said="", wanted=None, **more):
        self.cases.append(Case(action, NEGATIVE, name, target, params, wanted or Refused(said), **more))

    def edge(self, action, name, target="", params=None, wanted=None, said=None, **more):
        self.cases.append(Case(action, EDGE, name, target, params, wanted if said is None else Refused(said), **more))

    def install(self, owner):
        counts = {}
        for case in self.cases:
            place = counts[case.action, case.kind] = counts.get((case.action, case.kind), 0) + 1
            test = partial_test(case)
            setattr(owner, f"test_{case.action.replace('.', '_')}_{case.kind}_{place}", unittest.expectedFailure(test) if case.known else test)


def partial_test(case):
    def test(self):
        self.examine(case)
    test.case = case
    return test


class Bench(unittest.TestCase):
    heard = {}
    headless = True

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.project = Project.create(cls.root / "proje", "Deneme Çalışması")
        cls.runtime = Runtime(cls.project, headless=cls.headless)
        cls.runtime.timeout = 3
        cls.addClassCleanup(cls.runtime.close)
        cls.arrange()

    @classmethod
    def arrange(cls):
        pass

    def fresh(self):
        self.runtime.variables.clear()
        self.runtime.soft_failures.clear()

    def act(self, action, target="", params=None, timeout=None):
        return self.runtime.action(action, target, dict(params or {}), timeout)

    def goal(self, target):
        return target

    def play(self, *steps):
        rel, events = self.project.create_case(f"Akis {time.monotonic_ns()}"), []
        self.project.save(rel, {**read_json(self.project.path(rel)), "steps": list(steps)})
        report, _ = Runner(self.project, headless=True, emit=events.append).run(cases=[rel])
        return report["cases"][0], [event["message"] for event in events if event["type"] == "log" and event.get("level") == "INFO"]

    def make_shared(self, name, *steps):
        rel = self.project.create_case(name, folder="shared_steps")
        data = read_json(self.project.path(rel))
        self.project.save(rel, {**data, "steps": list(steps)})
        return data["case_id"]

    def examine(self, case):
        self.fresh()
        if case.before:
            case.before(self)
        target, params = self.goal(case.target), {key: value(self) if callable(value) else value for key, value in case.params.items()}
        do = partial(case.run, self) if case.run else partial(self.act, case.action, target, params)
        if not isinstance(case.wanted, Refused):
            result = do() if case.run else do(case.timeout)
            if callable(case.wanted):
                self.assertTrue(case.wanted(self, result), f"{case.action}: {result!r}")
            elif case.wanted is not None:
                self.assertEqual(result, case.wanted)
            return
        started = time.monotonic()
        with self.assertRaises(REFUSALS) as caught:
            do() if case.run else do(case.timeout or SHORT)
        took, message = time.monotonic() - started, explain(caught.exception)
        self.heard[case.action, case.name] = (message, str(caught.exception), round(took, 2))
        self.assertIn(case.wanted.part, message)
        self.assertNotRegex(message, RAW)
        self.assertLess(took, (case.timeout or SHORT) + PATIENCE)


class WebBench(Bench):
    @classmethod
    def arrange(cls):
        site = cls.root / "site"
        site.mkdir()
        write_text(site / "index.html", PAGE.replace("</body>", EXTRA))
        write_text(site / "ikinci.html", "<!doctype html><meta charset='utf-8'><title>İkinci</title><p id='x'>İkinci sayfa açıldı</p>")
        write_text(site / "rapor.txt", "rapor")
        with wave.open(str(site / "ses.wav"), "wb") as sound:
            sound.setparams((1, 2, 22050, 0, "NONE", ""))
            sound.writeframes((np.sin(np.arange(22050 * 3) * 2 * np.pi * 440 / 22050) * 16000).astype("<i2").tobytes())
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(site)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.base = f"http://127.0.0.1:{server.server_port}/"
        cls.url, cls.second = cls.base + "index.html", cls.base + "ikinci.html"
        write_text(cls.project.path("resources/yukle.txt"), "x")
        write_text(cls.project.path("resources/ikinci dosya ğ.txt"), "y")

    def fresh(self):
        super().fresh()
        web = self.runtime.web
        if web.context is None:
            web.open("chromium")
        web.dialog("dismiss")
        web.page = web.context.new_page()
        for page in web.context.pages[:-1]:
            page.close()
        web.page.wait_for_timeout(1)
        web.dialogs.clear()
        web.context.clear_cookies()
        web.page.goto(self.url, wait_until="domcontentloaded")
        web.page.evaluate("localStorage.clear();sessionStorage.clear()")

    def goal(self, target):
        return {"engine": "web", "locator": {"kind": "css", "value": target}} if isinstance(target, str) and target else target

    def see(self, script):
        return self.runtime.web.active().evaluate(script)
