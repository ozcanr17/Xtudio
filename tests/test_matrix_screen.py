import sys
import time
import types
import unittest
from unittest.mock import patch

from action_matrix import Bench, Table

import numpy as np

table = Table()
yes, no, edge = table.yes, table.no, table.edge
passes = lambda bench, result: result["passed"] is True
SCREEN = """<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#f4f6f9;font:18px 'Segoe UI';color:#1a1e2a}body>*{position:absolute;margin:0;white-space:nowrap}
button{border:0;border-radius:6px;font:16px 'Segoe UI';color:#fff;background:#2357c5;height:44px}</style>
<button style="left:100px;top:100px;width:140px">Kaydet</button><button class="sil" style="left:100px;top:300px;width:120px;background:#b3261e">Sil</button>
<button class="sil" style="left:100px;top:380px;width:120px;background:#b3261e">Sil</button><button id="soluk" style="left:300px;top:300px;width:150px;opacity:.12;background:#1b7f4b">Gönder ▶</button>
<p style="left:400px;top:100px">Sipariş numarası: 48213</p><p style="left:400px;top:150px">İĞÜŞÖÇ ığüşöç</p><p style="left:400px;top:200px">Toplam 1.249,50 TL</p>
<p style="left:700px;top:300px">Ayrıntılar</p><p style="left:700px;top:380px">Ayrıntılar</p><div style="left:900px;top:100px;width:120px;height:80px;background:#2e7d32"></div>
<div style="left:900px;top:500px;width:46px;height:46px;border-radius:23px;background:radial-gradient(#ffb300,#7a1fa2)"></div>"""
READING = {"vision.ocr", "vision.find_text", "vision.click_text", "vision.wait_text", "assert.ocr"}
CENTRES = {"kaydet": (170, 122), "top": (923, 523)}


class Glass:
    def __init__(self, scene):
        self.scene, self.next = scene, None

    @property
    def monitors(self):
        return [{"left": 0, "top": 0, "width": self.scene.shape[1], "height": self.scene.shape[0]}] * 2

    def later(self, seconds, scene):
        self.next = time.monotonic() + seconds, scene

    def grab(self, area):
        if self.next and time.monotonic() >= self.next[0]:
            self.scene, self.next = self.next[1], None
        left, top = area["left"], area["top"]
        return np.dstack((shot := self.scene[top:top + area["height"], left:left + area["width"]], np.full(shot.shape[:2], 255, np.uint8)))

    def close(self):
        pass


class Hands:
    def __init__(self):
        self.done, self.fails, self.spot = [], False, (0, 0)

    def SetCursorPos(self, x, y):
        self.done.append(("git", x, y))
        self.spot = (x, y)
        return 0 if self.fails else 1

    def GetCursorPos(self, place):
        place.x, place.y = self.spot
        return 1

    def mouse_event(self, flag, *rest):
        self.done.append(("tus", flag))

    def GetSystemMetrics(self, index):
        return 0

    def GetDoubleClickTime(self):
        return 0


class Board:
    error = OSError

    def __init__(self):
        self.text = None

    def OpenClipboard(self):
        pass

    CloseClipboard = OpenClipboard

    def EmptyClipboard(self):
        self.text = None

    def IsClipboardFormatAvailable(self, kind):
        return self.text is not None

    def GetClipboardData(self, kind):
        return self.text

    def SetClipboardText(self, text, kind):
        self.text = text


class Meter:
    def __init__(self, levels):
        self.levels, self.asked = levels, 0

    def QueryInterface(self, kind):
        return self

    def Activate(self, *rest):
        return self

    def GetPeakValue(self):
        self.asked += 1
        return self.levels[min(self.asked, len(self.levels)) - 1]


def program(name, levels):
    return types.SimpleNamespace(ProcessId=len(name), Process=types.SimpleNamespace(name=lambda: name), _ctl=Meter(levels))


def sound(*levels, programs=(), silent=False):
    def ready(bench):
        meter = Meter(levels or (0,))
        speakers = None if silent else types.SimpleNamespace(_dev=meter, FriendlyName="Hoparlör")
        bench.swap("pycaw.pycaw.AudioUtilities", types.SimpleNamespace(GetSpeakers=lambda: speakers, GetAllSessions=lambda: [program(*item) for item in programs]))
    return ready


def changed(seconds, wanted):
    return lambda bench: bench.glass.later(seconds, bench.scenes[wanted])


def shown(name):
    return lambda bench: setattr(bench.glass, "scene", bench.scenes[name])


def at(name):
    x, y = CENTRES[name]
    return lambda bench, match: abs(match.x - x) <= 1 and abs(match.y - y) <= 1


def tapped(name, *flags):
    x, y = CENTRES[name]
    def matches(bench, _):
        spot, *pressed = bench.hands.done
        return spot[0] == "git" and abs(spot[1] - x) <= 1 and abs(spot[2] - y) <= 1 and [flag for _, flag in pressed] == list(flags)
    return matches


def did(*wanted):
    return lambda bench, _: bench.hands.done == list(wanted)


def region_at(left, top, width, height):
    return lambda bench, found: abs(found.x - left) <= 6 and abs(found.y - top) <= 12 and abs(found.width - width) <= 14


LEFT, RIGHT, MIDDLE = (2, 4), (8, 16), (32, 64)
TEXT, CORNER = [390, 90, 330, 160], [0, 0, 380, 260]
yes("vision.find", "düğme bulunur", "images.kaydet", wanted=at("kaydet"))
no("vision.find", "ekranda yok", "images.yabanci", said="görsel ekranda bulunamadı")
no("vision.find", "iki yerde aynı düğme", "images.sil", said="2 yerde var")
no("vision.find", "çok soluk düğme eşleşmez", "images.gonder", said="görsel ekranda bulunamadı", timeout=.4)
edge("vision.find", "sonradan çıkan", "images.kaydet", before=lambda bench: (shown("bos")(bench), changed(.5, "ilk")(bench)), wanted=at("kaydet"))
edge("vision.find", "ekran %125 ölçekli, simge", "images.top", before=shown("buyuk"), wanted=lambda bench, match: abs(match.x - 1154) <= 2 and abs(match.scale - 1.25) < .06)
edge("vision.find", "ekran %125 ölçekli, yazılı düğme", "images.kaydet", before=shown("buyuk"), wanted=lambda bench, match: abs(match.x - 212) <= 2)
edge("vision.find", "aranan bölgenin dışında", "images.kaydet", {"region": [300, 0, 300, 300]}, said="görsel ekranda bulunamadı")
edge("vision.find", "art arda üç karede", "images.kaydet", {"frames": 3}, wanted=at("kaydet"))
yes("vision.find_all", "iki düğme", "images.sil", wanted=lambda bench, found: len(found) == 2)
no("vision.find_all", "olmayan görsel kaydı", "images.hic", said="")
edge("vision.find_all", "hiç yok", "images.yabanci", wanted=[])
yes("vision.screenshot", "ekran kaydedilir", params={"path": "images/ekran.png"}, wanted=lambda bench, _: bench.size("images/ekran.png") == (700, 1100))
no("vision.screenshot", "bölge ekranın dışında", params={"path": "images/x.png", "region": [5000, 5000, 10, 10]}, said="")
edge("vision.screenshot", "bölge ve Türkçe ad", params={"path": "images/bölge ğ", "region": [0, 0, 50, 30]}, wanted=lambda bench, _: bench.size("images/bölge ğ.png") == (30, 50))
yes("vision.color", "bölgenin rengi", params={"region": [905, 105, 60, 40]}, wanted="#2e7d32")
no("vision.color", "olmayan bölge kaydı", params={"region": "regions/yok.json"}, said="")
edge("vision.color", "tek nokta", params={"region": [950, 140, 1, 1]}, wanted="#2e7d32")
yes("vision.video_find", "videoda bulunur", "images.top", {"source": "resources/film.avi"}, wanted=lambda bench, match: match.confidence > .8)
no("vision.video_find", "videoda yok", "images.yabanci", {"source": "resources/film.avi"}, said="bulunamadı", timeout=2)
no("vision.video_find", "olmayan video", "images.top", {"source": "resources/yok.avi"}, said="ideo")
edge("vision.video_find", "yalnız iki karede görünen", "images.top", {"source": "resources/kisa.avi"}, said="videoda bulunamadı", timeout=2)
yes("vision.ocr", "yazı okunur", params={"region": TEXT}, wanted=lambda bench, text: "48213" in text and "1.249,50" in text)
no("vision.ocr", "olmayan bölge kaydı", params={"region": "regions/yok.json"}, said="")
edge("vision.ocr", "Türkçe harfler", params={"region": [390, 140, 300, 50]}, wanted=lambda bench, text: text.casefold().replace("i̇", "i") == "iğüşöç ığüşöç")
edge("vision.ocr", "boş alan", params={"region": [600, 600, 200, 60]}, wanted="")
yes("vision.find_text", "yazının yeri", params={"value": "48213"}, wanted=lambda bench, found: 520 < found.x < 580 and 90 < found.y < 125)
no("vision.find_text", "yazı yok", params={"value": "Bulunmaz", "region": TEXT}, said="Yazı ekranda")
edge("vision.find_text", "büyük küçük harf ve Türkçe", params={"value": "SİPARİŞ NUMARASI", "region": TEXT}, wanted=lambda bench, found: abs(found.x - 400) < 8)
yes("vision.click_text", "yazıya tıklar", params={"value": "Toplam", "region": TEXT}, wanted=lambda bench, _: [flag for kind, flag, *rest in bench.hands.done if kind == "tus"] == list(LEFT) and 190 < bench.hands.done[0][2] < 230)
no("vision.click_text", "iki yerde aynı yazı", params={"value": "Ayrıntılar"}, said="2 yerde")
edge("vision.click_text", "çift tıklama", params={"value": "Toplam", "region": TEXT, "operation": "double_click"}, wanted=lambda bench, _: [flag for kind, flag, *rest in bench.hands.done if kind == "tus"] == [*LEFT, *LEFT])
yes("vision.wait_text", "sonradan gelen yazı", params={"value": "48213", "region": TEXT}, before=lambda bench: (shown("bos")(bench), changed(.4, "ilk")(bench)), wanted=lambda bench, found: bool(found))
no("vision.wait_text", "gelmeyen yazı", params={"value": "Bitti", "region": TEXT}, said="Yazı ekranda")
edge("vision.wait_text", "iki yerde geçen yazı beklenir", params={"value": "Ayrıntılar"}, wanted=lambda bench, found: bool(found))
yes("assert.image", "görünüyor", "images.kaydet", wanted=passes)
no("assert.image", "görünmüyor", "images.yabanci", said="Bulunan: Hayır")
edge("assert.image", "sonradan çıkan", "images.kaydet", before=lambda bench: (shown("bos")(bench), changed(.5, "ilk")(bench)), wanted=passes)
yes("assert.similarity", "yeterince benziyor", "images.kaydet", {"expected": 90}, passes)
no("assert.similarity", "farklı düğme", "images.yabanci", {"expected": 90}, said="", timeout=1)
edge("assert.similarity", "iki yerde aynı düğme", "images.sil", {"expected": 90}, passes)
yes("assert.ocr", "yazı var", params={"expected": "Toplam 1.249,50", "region": TEXT}, wanted=passes)
no("assert.ocr", "yazı yok", params={"expected": "Bitti", "region": TEXT}, said="Beklenen: Bitti")
edge("assert.ocr", "Türkçe harf farkı hoş görülür", params={"expected": "SIPARIS NUMARASI", "region": TEXT}, wanted=passes)
yes("assert.color", "renk aynı", params={"expected": "#2E7D32", "region": [905, 105, 60, 40]}, wanted=passes)
no("assert.color", "renk farklı", params={"expected": "#FF0000", "region": [905, 105, 60, 40]}, said="#2e7d32")
edge("assert.color", "yakın renk, hoşgörüyle", params={"expected": "#337F35", "tolerance": 10, "region": [905, 105, 60, 40]}, wanted=passes)

for action, flags in (("object.click", LEFT), ("object.double_click", (*LEFT, *LEFT)), ("object.right_click", RIGHT), ("object.middle_click", MIDDLE)):
    yes(action, "görselin ortasına", "images.kaydet", wanted=tapped("kaydet", *flags))
    no(action, "görsel ekranda yok", "images.yabanci", said="görsel ekranda bulunamadı")
yes("object.click_if_visible", "görsel görünüyorsa", "images.kaydet", wanted=tapped("kaydet", *LEFT))
edge("object.click_if_visible", "görsel yoksa", "images.yabanci", {"seconds": .2}, wanted=lambda bench, result: result is False and not bench.hands.done)
yes("object.hover", "görselin üzerine", "images.kaydet", wanted=did(("git", 170, 122), ("tasi", 170, 122)))
yes("object.write", "görselin yerine yazar", "images.kaydet", {"value": "Aş+(1)"}, lambda bench, _: bench.hands.done[-1] == ("yaz", "Aş{+}{(}1{)}"))
yes("object.drag", "görselden görsele", "images.kaydet", {"destination": "images.top"}, lambda bench, _: bench.hands.done[:2] == [("git", 170, 122), ("bas", 170, 122)] and bench.hands.done[-1][0] == "birak" and abs(bench.hands.done[-1][1] - 923) <= 1)
yes("object.wait_hidden", "görsel kayboldu", "images.kaydet", before=changed(.4, "bos"), wanted=True)
no("object.wait_hidden", "görsel duruyor", "images.kaydet", said="Görsel hâlâ ekranda")
yes("object.read_text", "görseldeki yazı okunur", "images.kaydet", wanted=lambda bench, text: "kaydet" in text.casefold())
no("object.read_text", "görsel ekranda yok", "images.yabanci", said="görsel ekranda bulunamadı")
yes("assert.text_contains", "görselde yazı var", "images.kaydet", {"expected": "KAYDET"}, passes)
no("assert.text_contains", "görselde başka yazı", "images.kaydet", {"expected": "Vazgeç"}, said="Kaydet")
no("object.press", "görselle yapılamayan işlem", "images.kaydet", {"value": "Enter"}, said="bu nesnede kullanılamaz")
yes("object.screenshot", "görselin görüntüsü", "images.kaydet", {"value": "images/kesit.png"}, lambda bench, _: bench.size("images/kesit.png") == (44, 140))
yes("assert.visible", "görsel görünüyor", "images.kaydet", wanted=passes)
yes("assert.hidden", "görsel görünmüyor", "images.yabanci", wanted=passes)

yes("windows.keyboard", "birlikte basılan tuşlar", params={"keys": "Control+S"}, wanted=did(("yaz", "{VK_CONTROL down}s{VK_CONTROL up}")))
no("windows.keyboard", "olmayan tuş", params={"keys": "Control+Uçan"}, said="")
edge("windows.keyboard", "pywinauto için özel harf", params={"keys": "Control++"}, wanted=lambda bench, _: "+" in bench.hands.done[-1][1])
yes("windows.type_text", "yazıyı yazar", params={"text": "İĞ ü"}, wanted=did(("yaz", "İĞ ü")))
no("windows.type_text", "olmayan değişken", params={"text": "${hic}"}, said="hic")
edge("windows.type_text", "özel işaretler ve satır sonu", params={"text": "a{b}\r\n%"}, wanted=did(("yaz", "a{{}b{}}{ENTER}{%}")))
yes("windows.clipboard", "yazılan okunur", params={"operation": "read"}, before=lambda bench: bench.act("windows.clipboard", params={"operation": "write", "text": "çay"}), wanted="çay")
no("windows.clipboard", "pano başka programda kilitli", params={"operation": "read"}, before=lambda bench: bench.swap("win32clipboard.OpenClipboard", bench.locked), said="Pano", timeout=1)
edge("windows.clipboard", "panoda yazı yok", params={"operation": "read"}, wanted="")
yes("windows.mouse", "tıklar", params={"operation": "click", "x": 5, "y": 6}, wanted=did(("git", 5, 6), ("tus", 2), ("tus", 4)))
yes("windows.mouse", "sürükler", params={"operation": "drag", "x": 0, "y": 0, "to_x": 120, "to_y": 60}, wanted=lambda bench, _: bench.hands.done[:2] == [("git", 0, 0), ("bas", 0, 0)] and bench.hands.done[-1] == ("birak", 120, 60) and len(bench.hands.done) == 15)
no("windows.mouse", "Windows işlemi yapamadı", params={"operation": "click", "x": 5, "y": 6}, before=lambda bench: setattr(bench.hands, "fails", True), said="")
no("windows.mouse", "sayı olmayan yer", params={"operation": "click", "x": "sol", "y": 6}, said="sayı")
edge("windows.mouse", "metin olarak gelen sayı", params={"operation": "hover", "x": "15", "y": "16"}, wanted=did(("git", 15, 16), ("tasi", 15, 16)))
edge("windows.mouse", "tekerlek aşağı", params={"operation": "scroll_down", "x": 1, "y": 2, "amount": 4}, wanted=did(("git", 1, 2), ("cevir", -4)))
edge("windows.mouse", "ondalıklı yer", params={"operation": "hover", "x": "15.0", "y": 16}, wanted=did(("git", 15, 16), ("tasi", 15, 16)))

for action, wanted in (("audio.signal", lambda bench, result: result["active"] is True), ("assert.audio", passes)):
    yes(action, "ses duyuluyor", params={"seconds": .3}, before=sound(0, .4), wanted=wanted)
    yes(action, "yalnız seçilen program", params={"seconds": .3, "process": "oynatici.exe"}, before=sound(0, programs=[("Oynatici.exe", [.3])]), wanted=wanted)
    no(action, "ses aygıtı yok", params={"seconds": .3}, before=sound(silent=True), said="Ses çıkış aygıtı bulunamadı")
    edge(action, "eşikle aynı ses", params={"seconds": .3, "threshold": .25}, before=sound(.25), wanted=wanted)
no("audio.signal", "geçersiz eşik", params={"threshold": 2}, before=sound(0), said="")
edge("audio.signal", "başka programın sesi sayılmaz", params={"seconds": .2, "process": "benim.exe"}, before=sound(.9, programs=[("oteki.exe", [.9])]), wanted=lambda bench, result: result["active"] is False)
no("assert.audio", "sessiz", params={"seconds": .2}, before=sound(0), said="Bulunan: Ses yok")
yes("assert.audio", "yeterince uzun süren ses", params={"seconds": .6, "lasting": .2}, before=sound(.4), wanted=passes)
no("assert.audio", "kısa kesilen ses", params={"seconds": .6, "lasting": .5}, before=sound(.4, 0), said="Kısa bir ses var")
no("assert.audio", "dinlemeden uzun süre", params={"seconds": .2, "lasting": 1}, before=sound(.4), said="dinleme süresinden uzun olamaz")
edge("assert.audio", "sessiz olması bekleniyor", params={"seconds": .2, "expected": False}, before=sound(0), wanted=passes)


class ScreenActionMatrix(Bench):
    @classmethod
    def arrange(cls):
        import cv2
        from automation.vision import read_image, write_image
        runtime, project = cls.runtime, cls.project
        runtime.web.open("chromium")
        page = runtime.web.active()
        cls.scenes = {}
        for name, factor in (("ilk", 1), ("buyuk", 1.25)):
            page.set_viewport_size({"width": round(1100 * factor), "height": round(700 * factor)})
            page.set_content(SCREEN.replace("<style>", f"<style>html{{zoom:{factor}}}"))
            place = cls.root / f"{name}.png"
            page.screenshot(path=str(place))
            cls.scenes[name] = read_image(place)[:, :, :3]
        page.set_content(SCREEN.replace("opacity:.12;", ""))
        page.screenshot(path=str(cls.root / "koyu.png"))
        runtime.web.close()
        first, strong = cls.scenes["ilk"], read_image(cls.root / "koyu.png")[:, :, :3]
        cls.scenes["bos"] = np.full_like(first, 246)
        foreign = np.full((44, 140, 3), 255, np.uint8)
        cv2.circle(foreign, (40, 22), 16, (0, 0, 0), 3)
        cv2.line(foreign, (80, 5), (130, 40), (0, 0, 200), 4)
        for name, picture in (("kaydet", first[100:144, 100:240]), ("sil", first[300:344, 100:220]), ("gonder", strong[300:344, 300:450]), ("top", first[500:546, 900:946]), ("yabanci", foreign)):
            write_image(cls.root / f"{name}.png", picture)
            project.import_image(cls.root / f"{name}.png")
        for name, frames in (("film", 30), ("kisa", 2)):
            stream = cv2.VideoWriter(str(project.path(f"resources/{name}.avi")), cv2.VideoWriter_fourcc(*"MJPG"), 10, (1100, 700))
            for index in range(30):
                stream.write(first if index < frames else cls.scenes["bos"])
            stream.release()

    def fresh(self):
        super().fresh()
        self.glass, self.hands, self.board = Glass(self.scenes["ilk"]), Hands(), Board()
        self.runtime.vision._capture = self.glass
        done = self.hands.done
        self.swap("automation.windows.ctypes", types.SimpleNamespace(windll=types.SimpleNamespace(user32=self.hands), byref=lambda place: place))
        self.swap("automation.windows.Windows._desktop", staticmethod(lambda: None))
        for name, value in {"pywinauto.keyboard.send_keys": lambda keys, **options: done.append(("yaz", keys)), "pywinauto.mouse.move": lambda coords: done.append(("tasi", *coords)),
                            "pywinauto.mouse.press": lambda coords: done.append(("bas", *coords)), "pywinauto.mouse.release": lambda coords: done.append(("birak", *coords)),
                            "pywinauto.mouse.scroll": lambda coords, wheel_dist: done.append(("cevir", wheel_dist))}.items():
            self.swap(name, value)
        clipboard = patch.dict(sys.modules, {"win32clipboard": self.board})
        clipboard.start()
        self.addCleanup(clipboard.stop)
        self.runtime.windows.tapped = 0

    def examine(self, case):
        if case.action in READING and self.runtime.vision.reader.readers < 2:
            self.skipTest("Turkce yazi okuyucu yok")
        super().examine(case)

    def swap(self, name, value):
        change = patch(name, value)
        change.start()
        self.addCleanup(change.stop)

    def locked(self):
        raise self.board.error("kilitli")

    def size(self, path):
        from automation.vision import read_image
        return read_image(self.project.path(path)).shape[:2]


table.install(ScreenActionMatrix)

if __name__ == "__main__":
    unittest.main()
