import base64
import json
import sys
import time
from difflib import SequenceMatcher
from functools import partial

from app.bootstrap import prepare
prepare()

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from automation.errors import AmbiguousTarget, MissingTarget
from automation.geometry import SCALES, Region
from automation.screen_text import BUNDLED, ScreenText
from automation.vision import Pattern, Vision

WORDS = "Kaydet Vazgeç Gönder Yükle İndir Yazdır Güncelle Çıkış Ödeme Sepete Şikâyet Ayarlar Öğrenci Ücret İptal Değiştir".split()
OTHERS = "Kaydol Vazgeçti Gönderi Yükselt İnceleme Yazılar Gündem Çıktı Ödenen Sepetim Şikâyetler Ayarla Öğretmen Ücretsiz İptaller Değişim".split()
SHAPES = ("M4 12h16M12 4v16", "M5 12l5 5L20 7", "M6 6l12 12M18 6L6 18", "M4 6h16M4 12h16M4 18h10", "M12 3l9 16H3z", "M5 5h14v14H5z", "M12 4a8 8 0 1 0 .1 0", "M12 20s-8-5-8-11a4 4 0 0 1 8-1 4 4 0 0 1 8 1c0 6-8 11-8 11z",
          "M3 11l9-8 9 8v10H3z", "M4 4h16v12H8l-4 4z", "M6 10V7a6 6 0 0 1 12 0v3M5 10h14v10H5z", "M10 4a6 6 0 1 0 .1 0M15 15l6 6")
MORE = ("M4 12h16", "M5 5l14 14M12 4v16", "M4 8l8 8 8-8", "M8 4l8 8-8 8", "M12 3v18M5 9l7-6 7 6", "M5 5h6v6H5zM13 13h6v6h-6z", "M4 18l6-12 4 8 3-5 3 9z", "M12 4l2 6h6l-5 4 2 6-5-4-5 4 2-6-5-4h6z", "M4 20V4h10l6 6v10z", "M3 12c5-9 13-9 18 0-5 9-13 9-18 0z", "M7 4v16M17 4v16", "M4 16c4-8 8 4 16-8")
COLOURS = ("#2357c5", "#1b7f4b", "#b3261e", "#6a1b9a", "#ef6c00", "#455a64", "#ffffff", "#e8ecf3")
LINES = ("Sipariş numarası 48213", "Ödeme başarıyla alındı", "İğdır şubesi için ığdır", "Toplam 1.249,50 TL", "Çıkış yapmak istediğinize emin misiniz", "Kullanıcı adı veya şifre hatalı", "GÜNCELLEME ŞİMDİ YÜKLENİYOR", "Fatura tarihi 27.12.2026 14:35", "Müşteri: Gülşen Öztürk", "e-posta: destek@example.com")


def widgets(words, shapes):
    for index, word in enumerate(words):
        back = COLOURS[index % len(COLOURS)]
        yield f'<button style="background:{back};color:{"#1a1e2a" if back in COLOURS[-2:] else "#fff"};border:1px solid #c4cbd8">{word}</button>'
    for index, shape in enumerate(shapes):
        yield f'<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="{COLOURS[index % 6]}" stroke-width="2"><path d="{shape}"/></svg>'
    for index, word in enumerate(words[:12]):
        yield f'<label><input type="{"checkbox" if index % 2 else "radio"}">{word} seçeneği</label>'


def page_of(words, shapes, style=""):
    body = "".join(f'<div class="yer">{item}</div>' for item in widgets(words, shapes))
    return f"""<!doctype html><meta charset="utf-8"><style>body{{margin:0;background:#f4f6f9;font:15px 'Segoe UI';color:#1a1e2a;width:1200px;{style}}}.yer{{display:inline-flex;width:200px;height:74px;align-items:center;justify-content:center}}
button{{border-radius:6px;padding:9px 18px;font:15px 'Segoe UI'}}label{{padding:4px}}</style>{body}"""


def shoot(browser, html, factor=1.0):
    context = browser.new_context(viewport={"width": 1200, "height": 640}, device_scale_factor=factor)
    page = context.new_page()
    page.set_content(html)
    picture = cv2.imdecode(np.frombuffer(page.screenshot(), np.uint8), cv2.IMREAD_COLOR)
    boxes = page.evaluate("() => [...document.querySelectorAll('.yer')].map(e => { const b = e.firstElementChild.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })")
    context.close()
    return picture, boxes


def squeezed(picture, quality):
    return cv2.imdecode(cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, quality])[1], cv2.IMREAD_COLOR)


def finding(browser, turn=0, turns=1):
    plain, boxes = shoot(browser, page_of(WORDS, SHAPES))
    cuts = [plain[round(y) - 2:round(y + height) + 2, round(x) - 2:round(x + width) + 2] for x, y, width, height in boxes]
    kinds = ["yazılı düğme"] * len(WORDS) + ["simge"] * len(SHAPES) + ["kutu ve yazı"] * 12
    noise = np.random.default_rng(7).normal(0, 8, plain.shape)
    scenes = {"aynı ekran": (plain, 1), **{f"%{round(factor * 100)} ölçek, yeniden çizim": (shoot(browser, page_of(WORDS, SHAPES), factor)[0], factor) for factor in (1.1, 1.25, 1.5, 2)},
              "%125 ölçek, büyütülmüş resim": (cv2.resize(plain, None, fx=1.25, fy=1.25, interpolation=cv2.INTER_CUBIC), 1.25),
              "biraz karanlık": (shoot(browser, page_of(WORDS, SHAPES, "filter:brightness(.8)"))[0], 1), "renkleri kaymış": (shoot(browser, page_of(WORDS, SHAPES, "filter:hue-rotate(40deg)"))[0], 1),
              "uzak masaüstü sıkıştırması": (squeezed(plain, 50), 1), "gürültülü": (np.clip(plain + noise, 0, 255).astype(np.uint8), 1),
              "soluk (kapalı görünüm)": (shoot(browser, page_of(WORDS, SHAPES, "opacity:.25"))[0], 1), "başka sayfa, benzer öğeler": (shoot(browser, page_of(OTHERS, MORE))[0], 0)}
    vision, rows = Vision(None), {}
    for name, (scene, factor) in list(scenes.items())[turn::turns]:
        vision.screenshot = lambda region=None, scene=scene: scene
        vision.monitors = lambda scene=scene: [Region(0, 0, scene.shape[1], scene.shape[0])] * 2
        tally, spent = {}, []
        for index, (cut, kind, (x, y, width, height)) in enumerate(zip(cuts, kinds, boxes)):
            vision._load = lambda relative, cut=cut: cut
            began = time.perf_counter()
            try:
                hit = vision.perform("find", Pattern(str(index), similarity=.95, scales=SCALES))
                right = factor and abs(hit.x - (x + width / 2) * factor) <= max(6, width * factor * .2) and abs(hit.y - (y + height / 2) * factor) <= max(6, height * factor * .25)
                outcome = "doğru" if right else "yanlış"
            except AmbiguousTarget:
                outcome = "birden çok"
            except MissingTarget:
                outcome = "bulunamadı"
            spent.append(time.perf_counter() - began)
            tally.setdefault(kind, {}).setdefault(outcome, 0)
            tally[kind][outcome] += 1
        rows[name] = {**tally, "süre": round(sorted(spent)[len(spent) // 2], 3)}
    return rows


def lettered(text, wanted, letters):
    kept = asked = 0
    for tag, left, right, start, end in SequenceMatcher(None, wanted, text, autojunk=False).get_opcodes():
        for offset, letter in enumerate(wanted[left:right]):
            if letter in letters:
                asked += 1
                kept += tag == "equal"
    return kept, asked


def reading(browser, turn=0, turns=1):
    engines, rows = {"kendi seçimi": None, "Windows": ScreenText.windows, "Tesseract": lambda reader, path, lang: reader.tesseract(BUNDLED, path, lang)}, {}
    looks = {**{f"Segoe UI {size}": f"font:{size}px 'Segoe UI'" for size in (10, 12, 14, 18, 28)}, "Arial 14": "font:14px Arial", "Consolas 14": "font:14px Consolas", "Times 14": "font:14px 'Times New Roman'",
             "koyu zemin 14": "font:14px 'Segoe UI';background:#1a1e2a;color:#f4f6f9", "soluk gri 14": "font:14px 'Segoe UI';color:#9aa3b2", "renkli zemin 14": "font:14px 'Segoe UI';background:#2357c5;color:#fff"}
    for engine, read in engines.items():
        reader = ScreenText()
        if read:
            reader.local = partial(read, reader)
        for look, style in list(looks.items())[turn::turns]:
            picture, _ = shoot(browser, f"<!doctype html><meta charset='utf-8'><style>body{{margin:0;background:#fff;color:#1a1e2a;{style}}}div{{padding:9px 16px}}</style>" + "".join(f"<div>{line}</div>" for line in LINES))
            began = time.perf_counter()
            try:
                lines = [" ".join(word for word, _ in words) for words in reader.lines(picture, "tur")]
            except Exception as exc:
                rows.setdefault(engine, {})[look] = f"{type(exc).__name__}: {exc}"[:120]
                continue
            text, wanted = "\n".join(lines), "\n".join(LINES)
            whole = sum(line in lines for line in LINES)
            kept, asked = lettered(text, wanted, wanted)
            turkish, total = lettered(text, wanted, "çğıöşüÇĞİÖŞÜ")
            rows.setdefault(engine, {})[look] = {"harf": round(100 * kept / asked, 1), "Türkçe harf": round(100 * turkish / total, 1), "eksiksiz satır": f"{whole}/{len(LINES)}", "süre": round(time.perf_counter() - began, 2)}
        reader.close()
    return rows


def tone(level, start=0.0, length=2.0, seconds=2.0, rate=22050):
    import io
    import wave
    moments = np.arange(int(rate * seconds)) / rate
    sound = level * np.sin(2 * np.pi * 440 * moments) * ((moments >= start) & (moments < start + length))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes((sound * 32767).astype("<i2").tobytes())
    return "data:audio/wav;base64," + base64.b64encode(buffer.getvalue()).decode()


def hearing(browser, turn=0, turns=1):
    from automation.audio import web_signal
    trials = {"sessizlik": (tone(0), False), "%0,3 ses": (tone(.003), False), "%0,8 ses": (tone(.008), False), "%1,5 ses": (tone(.015), True), "%5 ses": (tone(.05), True), "%50 ses": (tone(.5), True),
              "1 sn sonra başlayan": (tone(.3, 1), True), "0,05 sn bip": (tone(.3, .8, .05), True), "0,2 sn bip": (tone(.3, .8, .2), True)}
    rows = {}
    for name, (source, wanted) in list(trials.items())[turn::turns]:
        right, peaks = 0, []
        for _ in range(5):
            page = browser.new_page()
            page.set_content(f"<audio id=a src='{source}'></audio><button onclick='a.play()'>c</button>")
            page.click("button")
            found = web_signal(page.locator("#a"), seconds=2)
            right, peaks = right + (found["active"] == wanted), [*peaks, found["peak"]]
            page.close()
        rows[name] = {"beklenen": "var" if wanted else "yok", "doğru": f"{right}/5", "ölçülen": [round(min(peaks), 4), round(max(peaks), 4)]}
    return rows


if __name__ == "__main__":
    parts = {"gorsel": finding, "yazi": reading, "ses": hearing}
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chromium", args=["--autoplay-policy=no-user-gesture-required"])
        for wish in sys.argv[1:] or parts:
            part, _, share = wish.partition(":")
            for name, row in parts[part](browser, *map(int, share.split("/") if share else ())).items():
                print(name, json.dumps(row, ensure_ascii=False), flush=True)
        browser.close()
