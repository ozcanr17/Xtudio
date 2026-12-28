import unittest

from action_matrix import Table, WebBench

table = Table()
yes, no, edge = table.yes, table.no, table.edge
MISSING, MANY = "sayfada bulunamadı", "nesneye uyuyor"


def said(text, field="son"):
    return lambda bench, _: bench.see(f"document.getElementById('{field}').textContent") == text


def js(script, wanted=True):
    return lambda bench, _: bench.see(script) == wanted


def first(*steps):
    return lambda bench: [bench.act(action, bench.goal(target), {key: value(bench) if callable(value) else value for key, value in params.items()}) for action, target, params in steps]


def step(action, target="", **params):
    return action, target, params


def framed(value):
    return {"engine": "web", "locator": {"kind": "css", "value": value, "frames": ["#cerceve"]}}


def many(value):
    return {"engine": "web", "locator": {"kind": "css", "value": value, "many": True}}


VEHICLES, SUMMARY, NOTHING = many("#araclar > li"), many("#ozet > li"), many("#hic > li")


def closed(bench):
    bench.runtime.web.close()


def run(script):
    return lambda bench: bench.see(script)


def second(bench):
    return bench.second


def main(bench):
    return bench.url


def tabs(count):
    return lambda bench, _: len(bench.runtime.web.context.pages) == count


yes("web.open", "gizli tarayıcı açılır", params={"browser": "chromium"}, wanted=lambda bench, _: bench.runtime.web.context is not None, before=closed)
no("web.open", "bilinmeyen tarayıcı", params={"browser": "yokboyle"}, said="desteklenmiyor", before=closed)
no("web.open", "başka bilgisayardaki oturum", params={"browser": "chromium", "endpoint": "http://10.0.0.1:9222"}, said="Yerel tarayıcı", before=closed)
edge("web.open", "zaten açıkken ikinci kez", params={"browser": "chromium"}, said="açık")
edge("web.open", "çevrimdışı açılır", params={"browser": "chromium", "offline": True}, before=closed, wanted=lambda bench, _: (bench.see("navigator.onLine"), closed(bench))[0] is False)
yes("web.close", "tarayıcı kapanır", wanted=lambda bench, _: bench.runtime.web.context is None)
edge("web.close", "açık değilken hata vermez", before=closed)
no("web.close", "kapandıktan sonraki adım nedenini söyler", run=lambda bench: (bench.act("web.close"), bench.act("object.click", bench.goal("#dugme"))), said="Açık bir web sayfası yok")

yes("web.navigate", "sayfaya gider", params={"url": second}, wanted=js("document.title", "İkinci"))
no("web.navigate", "olmayan sunucu", params={"url": "http://127.0.0.1:1/"}, said="aç", timeout=2)
no("web.navigate", "bozuk adres", params={"url": "http://"}, said="Adresi kontrol")
edge("web.navigate", "bulunamayan sayfa yine açılır", params={"url": lambda bench: bench.base + "yok.html"}, wanted=lambda bench, _: bench.runtime.web.page.url.endswith("yok.html"))
edge("web.navigate", "Türkçe harfli sorgu", params={"url": lambda bench: bench.url + "?ara=çay ığ"}, wanted=js("decodeURIComponent(location.search)", "?ara=çay ığ"))
yes("web.recorded_page", "adresi yeni sekmede açar", params={"index": 1, "url": second}, wanted=tabs(2))
no("web.recorded_page", "olmayan sekme", params={"index": 5}, said="sekme")
edge("web.recorded_page", "açılmazsa hata", params={"url": lambda bench: bench.base + "hic.html", "must_open": True}, said="Bulunan")
yes("web.wait_load", "yüklenmiş sayfada hemen biter", wanted=lambda bench, result: result == bench.url)
no("web.wait_load", "hiç bitmeyen yükleme", before=run("fetch('/');setInterval(()=>fetch('/ses.wav?'+Math.random()),60);1"), params={"calm": True}, said="tam yüklenmedi", timeout=1.5)
edge("web.wait_load", "sakinleşmeyi bekler", params={"calm": True}, wanted=lambda bench, result: result == bench.url)
yes("web.wait_text", "sonradan gelen yazı", params={"expected": "Geldi"}, before=first(step("object.click", "#gec")), wanted=True)
no("web.wait_text", "gelmeyen yazı", params={"expected": "Hiç gelmez"}, said="sayfada görünmedi")
no("web.wait_text", "kaybolmayan yazı", params={"expected": "Hoş geldin", "present": False}, said="kaybolmadı")
edge("web.wait_text", "Türkçe büyük küçük harf aynen aranır", params={"expected": "hoş GELDİN"}, said="görünmedi")
yes("web.scroll_to", "aşağı kaydırır", params={"point": [0, 900]}, wanted=js("scrollY", 900))
no("web.scroll_to", "tarayıcı kapalı", params={"point": [0, 9]}, before=closed, said="aç")
edge("web.scroll_to", "sayfadan uzun değer sonda durur", params={"point": [0, 999999]}, wanted=js("Math.abs(scrollY + innerHeight - document.documentElement.scrollHeight) < 2"))
yes("web.tab", "yeni sekme açar", params={"operation": "open", "url": second}, wanted=tabs(2))
yes("web.tab", "adından sekmeye geçer", params={"operation": "switch", "match": "deneme alanı"}, before=first(step("web.tab", operation="open", url=second)), wanted=js("document.title", "Deneme Alanı"))
no("web.tab", "olmayan sıra", params={"operation": "switch", "index": 7}, said="Bu sırada bir sekme yok")
no("web.tab", "bilinmeyen işlem", params={"operation": "uçur"})
edge("web.tab", "son sekme kapandıktan sonra yeni sekme", params={"operation": "open", "url": second}, before=first(step("web.tab", operation="close")), wanted=js("document.title", "İkinci"))
edge("web.tab", "büyük İ ile başlayan başlık", params={"operation": "switch", "match": "ikinci"}, before=lambda bench: (first(step("web.tab", operation="open", url=lambda b: b.base + "yok.html"))(bench), bench.see("document.title='İKİNCİ ADRES'"), first(step("web.tab", operation="switch", index=0))(bench)), wanted=js("document.title", "İKİNCİ ADRES"))
yes("web.history", "geri döner", params={"direction": "back"}, before=first(step("web.navigate", url=second)), wanted=js("document.title", "Deneme Alanı"))
no("web.history", "ileride sayfa yok", params={"direction": "forward"}, said="sonraki sayfa yok")
edge("web.history", "yenileme alanları sıfırlar", params={"direction": "refresh"}, before=first(step("object.write", "#ad", value="x")), wanted=js("ad.value", "ilk"))
yes("web.viewport", "görünüm boyutu", params={"width": 800, "height": 600}, wanted=js("innerWidth + 'x' + innerHeight", "800x600"))
no("web.viewport", "sıfır genişlik", params={"width": 0, "height": 0}, said="")
edge("web.viewport", "metin olarak gelen sayı", params={"width": "900", "height": "700"}, wanted=js("innerWidth", 900))
yes("web.zoom", "yakınlaştırır", params={"percent": 150}, wanted=lambda bench, _: bench.see("document.documentElement.style.zoom") in {"1.5", "150%"})
no("web.zoom", "sınırın dışında", params={"percent": 900}, said="25 ile 500")
edge("web.zoom", "metin olarak gelen sayı", params={"percent": "100"})
yes("web.window", "gizli koşuda durum kabul edilir", params={"state": "maximized"}, wanted="maximized")
no("web.window", "geçersiz durum", params={"state": "eğik"}, said="geçersiz durum")
edge("web.window", "varsayılan tam ekran", wanted="fullscreen")
yes("web.press", "tuş sayfaya gider", params={"keys": "Escape"}, before=first(step("object.focus", "#kisa")), wanted=said("Escape"))
no("web.press", "olmayan tuş", params={"keys": "Uçan"})
edge("web.press", "Türkçe harf", params={"keys": "ş"}, before=first(step("object.focus", "#ad"), step("object.clear", "#ad")), wanted=js("ad.value", "ş"))
yes("web.type", "odaktaki alana yazar", params={"text": "Can"}, before=first(step("object.clear", "#ad"), step("object.focus", "#ad")), wanted=js("ad.value", "Can"))
no("web.type", "tarayıcı kapalı", params={"text": "x"}, before=closed, said="aç")
edge("web.type", "Türkçe harf ve simge", params={"text": "İĞÜ ığş 🙂"}, before=first(step("object.clear", "#ad"), step("object.focus", "#ad")), wanted=js("ad.value", "İĞÜ ığş 🙂"))
yes("web.wheel", "sayfa aşağı kayar", params={"direction": "down", "amount": 3}, wanted=lambda bench, _: bench.runtime.web.page.wait_for_function("scrollY > 100", timeout=2000))
no("web.wheel", "bilinmeyen yön", params={"direction": "çapraz"}, said="")
edge("web.wheel", "sıfır bir tık sayılır", params={"direction": "down", "amount": 0}, wanted=lambda bench, _: bench.runtime.web.page.wait_for_function("scrollY > 0", timeout=2000))
yes("web.dialog", "soruya yanıt verir", params={"policy": "accept", "text": "Zeynep"}, wanted=lambda bench, _: (bench.act("object.click", bench.goal("#sor")), said("Zeynep")(bench, _))[1])
no("web.dialog", "bilinmeyen davranış", params={"policy": "belki"})
edge("web.dialog", "vazgeçme", params={"policy": "dismiss"}, wanted=lambda bench, _: (bench.act("object.click", bench.goal("#onayla")), said("hayır")(bench, _))[1])
yes("web.dialog_text", "uyarının yazısı", before=first(step("web.dialog", policy="accept"), step("object.click", "#uyar")), wanted="Dikkat: İĞÜ")
edge("web.dialog_text", "hiç uyarı çıkmadı", wanted="")
yes("web.pdf", "dosya oluşur", params={"path": "resources/a.pdf"}, wanted=lambda bench, _: bench.project.path("resources/a.pdf").read_bytes()[:4] == b"%PDF")
no("web.pdf", "proje dışına yazılmaz", params={"path": "../../kacak.pdf"}, said="proje")
edge("web.pdf", "olmayan klasör ve Türkçe ad", params={"path": "resources/yeni klasör/çıktı ğ.pdf"}, wanted=lambda bench, _: bench.project.path("resources/yeni klasör/çıktı ğ.pdf").is_file())
yes("web.storage", "yazılan okunur", params={"area": "local", "operation": "read", "key": "tema"}, before=first(step("web.storage", area="local", operation="write", key="tema", value="koyu")), wanted="koyu")
no("web.storage", "bilinmeyen alan", params={"area": "buzdolabı"})
edge("web.storage", "olmayan anahtar", params={"area": "session", "operation": "read", "key": "yok"}, wanted=lambda bench, result: result is None)
yes("web.screenshot", "görüntü kaydedilir", params={"path": "images/s.png"}, wanted=lambda bench, _: bench.project.path("images/s.png").read_bytes()[1:4] == b"PNG")
no("web.screenshot", "tarayıcı kapalı", params={"path": "images/t.png"}, before=closed, said="aç")
edge("web.screenshot", "tüm sayfa daha uzundur", params={"path": "images/uzun.png", "full_page": True}, wanted=lambda bench, _: picture_height(bench, "images/uzun.png") > 2500)
for action, value, other in (("web.url", main, "adres"), ("web.title", "Deneme Alanı", "başlık")):
    yes(action, f"{other} okunur", wanted=lambda bench, result, value=value: result == (value(bench) if callable(value) else value))
    no(action, "tarayıcı kapalı", before=closed, said="aç")
edge("web.url", "beklemeden sonra değişen adres", run=lambda bench: (bench.see("setTimeout(()=>history.pushState({},'','panel'),200);1"), bench.act("runtime.wait", params={"seconds": .6}), bench.act("web.url"))[-1], wanted=lambda bench, result: result.endswith("panel"))
edge("web.url", "bölüm işareti korunur", before=lambda bench: bench.act("web.navigate", params={"url": bench.url + "#alt"}), wanted=lambda bench, result: result == bench.url + "#alt")
edge("web.title", "boş başlık", before=run("document.title=''"), wanted="")


def picture_height(bench, path):
    from automation.vision import read_image
    return read_image(bench.project.path(path)).shape[0]


CLICKS = {"object.click": "tek", "object.double_click": "çift", "object.right_click": "sağ"}
for action, text in CLICKS.items():
    yes(action, "düğmeye ulaşır", "#dugme", wanted=said(text))
    no(action, "olmayan nesne", "#hic", said=MISSING)
    edge(action, "pasif düğme", "#kapali", said="")
no("object.click", "üstü örtülü düğme", "#ortulu", said="")
no("object.click", "aynı seçici iki nesneyi gösteriyor", ".ikiz", said=MANY)
no("object.click", "sayfa değişmeli ama değişmedi", "#hicbir", {"must_change": True}, said="değişiklik olmadı",
   before=lambda bench: (bench.runtime.web.page.set_viewport_size({"width": 1000, "height": 300}), bench.runtime.web.page.wait_for_function("!gecikmeli.disabled")))
edge("object.click", "etkinleşmesini bekler", "#gecikmeli", wanted=said("gecikmeli"))
edge("object.click", "ekranın çok altındaki düğme", "#uzakta", wanted=said("uzakta"))
edge("object.click", "çerçeve içindeki düğme", framed("#ic"), wanted=lambda bench, _: bench.runtime.web.page.frame_locator("#cerceve").locator("#ic").inner_text() == "basıldı")
edge("object.click", "gölge DOM içindeki düğme", "#ici", wanted=js("golge.shadowRoot.getElementById('ici').textContent", "gölge"))
edge("object.click", "nesnenin dışındaki nokta", "#dugme", {"at": [900, 0]}, said="dışında kalıyor")
yes("object.middle_click", "orta tuş", "#bag", wanted=lambda bench, _: bench.runtime.web.page.wait_for_timeout(300) is None and len(bench.runtime.web.context.pages) == 2)
no("object.middle_click", "olmayan nesne", "#hic", said=MISSING)
edge("object.middle_click", "sıradan düğmede yeni sekme açmaz", "#hicbir", wanted=tabs(1))
yes("object.click_if_visible", "görünürse tıklar", "#dugme", wanted=lambda bench, result: result is True and said("tek")(bench, result))
no("object.click_if_visible", "görünür ama pasif", "#kapali", said="")
edge("object.click_if_visible", "yoksa atlar", "#hic", {"seconds": .1}, wanted=False)
yes("object.hold", "basılı tutar", "#dugme", {"seconds": .2}, wanted=said("tek"))
no("object.hold", "olmayan nesne", "#hic", said=MISSING)
edge("object.hold", "virgüllü süre", "#dugme", {"seconds": "0,2"}, wanted=said("tek"))
yes("object.open_tab", "bağlantı yeni sekmede", "#bag", wanted=js("document.title", "İkinci"))
no("object.open_tab", "bağlantısı olmayan nesne", "#son", said="yeni sekmede açılmıyor", timeout=3)
edge("object.open_tab", "kırık bağlantı da sekme açar", "#kirik", wanted=tabs(2))
yes("object.hover", "üzerine gelir", "#dugme", wanted=said("üstte", "ust"))
no("object.hover", "gizli nesne", "#gizli", said="")
edge("object.hover", "ekran dışındaki nesne", "#uzakta", wanted=js("scrollY > 500"))
yes("object.focus", "odak alır", "#ad", wanted=js("document.activeElement.id", "ad"))
no("object.focus", "olmayan nesne", "#hic", said=MISSING)
edge("object.focus", "pasif alan odak almaz", "#pasif", wanted=js("document.activeElement.id === 'pasif'", False))

yes("object.write", "alanı doldurur", "#ad", {"value": "Ayşe"}, js("ad.value", "Ayşe"))
no("object.write", "salt okunur alan", "#salt", {"value": "x"}, said="")
no("object.write", "yazı alanı olmayan nesne", "#son", {"value": "x"}, said="")
edge("object.write", "boş değer alanı boşaltır", "#ad", {"value": ""}, js("ad.value", ""))
edge("object.write", "çok uzun ve Türkçe", "#uzun", {"value": "İğ🙂 " * 2000}, js("uzun.value.length", 10000))
edge("object.write", "çok satırlı yazı", "#uzun", {"value": "bir\niki"}, js("uzun.value", "bir\niki"))
edge("object.write", "sayı değeri", "#sayi", {"value": 5}, js("sayi.value", "5"))
edge("object.write", "tarih alanı", "#tarih", {"value": "2026-12-27"}, js("tarih.value", "2026-12-27"))
edge("object.write", "Türkçe tarih biçimi", "#tarih", {"value": "27.12.2026"}, js("tarih.value", "2026-12-27"))
edge("object.write", "alana sığmayan yazı", "#dar", {"value": "uzun yazı"}, said="", before=run("document.body.insertAdjacentHTML('beforeend','<input id=dar maxlength=4>')"))
edge("object.write", "ondalık virgüllü sayı", "#sayi", {"value": "1,5"}, js("sayi.value", "1.5"))
edge("object.write", "kaydırıcı", "#kaydirici", {"value": 8}, js("kaydirici.value", "8"))
edge("object.write", "düzenlenebilir bölüm", "#serbest", {"value": "yeni"}, js("serbest.textContent", "yeni"))
edge("object.write", "eksik CSV hücresi", "#ad", {"value": "${bos}"}, js("ad.value", ""), before=lambda bench: bench.runtime.variables.update(bos=None))
yes("object.append", "sona ekler", "#ad", {"value": " Şen"}, js("ad.value", "ilk Şen"))
no("object.append", "olmayan nesne", "#hic", {"value": "x"}, said=MISSING)
edge("object.append", "boş alana ekler", "#uzun", {"value": "ilk"}, js("uzun.value", "ilk"))
yes("object.clear", "alanı boşaltır", "#ad", wanted=js("ad.value", ""))
no("object.clear", "salt okunur alan", "#salt", said="")
edge("object.clear", "zaten boş alan", "#uzun", wanted=js("uzun.value", ""))
yes("object.press", "birlikte basılan tuşlar", "#kisa", {"value": "Control+D"}, said("Ctrl+d"))
no("object.press", "olmayan tuş", "#kisa", {"value": "Yokboyle"})
edge("object.press", "tek harf", "#kisa", {"value": "a"}, said("a"))

yes("object.read_text", "yazıyı okur", "#baslik", wanted="Hoş geldin")
no("object.read_text", "olmayan nesne", "#hic", said=MISSING)
edge("object.read_text", "boş nesne", "#hedef", wanted="")
edge("object.read_text", "fazla boşluklar", "#bosluk", wanted="Çok boşluklu yazı")
edge("object.read_text", "gizli nesne", "#gizli", wanted="Geldi")
yes("object.read_value", "alanın değeri", "#ad", wanted="ilk")
no("object.read_value", "olmayan nesne", "#hic", said=MISSING)
edge("object.read_value", "alan olmayan nesnede yazısı", "#baslik", wanted="Hoş geldin")
yes("object.read_attribute", "öznitelik", "#bag", {"value": "target"}, "_blank")
no("object.read_attribute", "olmayan nesne", "#hic", {"value": "href"}, said=MISSING)
edge("object.read_attribute", "olmayan öznitelik", "#bag", {"value": "yok"}, lambda bench, result: result is None)
yes("object.read_css", "stil değeri", "#baslik", {"value": "color"}, "rgb(255, 0, 0)")
no("object.read_css", "olmayan nesne", "#hic", {"value": "color"}, said=MISSING)
edge("object.read_css", "olmayan stil adı", "#baslik", {"value": "yokboyle"}, "")
yes("object.read_color", "yazı rengi", "#baslik", wanted="#FF0000")
no("object.read_color", "geçersiz alan", "#baslik", {"value": "border"}, said="yazı veya arka plan")
edge("object.read_color", "yarı saydam renk", "#saydam", wanted=lambda bench, result: str(result).startswith("#"))
yes("object.bounds", "dört sayı", "#dugme", wanted=lambda bench, result: len(result) == 4)
no("object.bounds", "olmayan nesne", "#hic", said=MISSING)
edge("object.bounds", "görünmeyen nesne", "#gizli", wanted=lambda bench, result: not result)

yes("object.check", "işaretler", "#onay", wanted=js("onay.checked"))
no("object.check", "kutu olmayan nesne", "#dugme")
edge("object.check", "iki kez işaretli kalır", "#onay", before=first(step("object.check", "#onay")), wanted=js("onay.checked"))
yes("object.uncheck", "işareti kaldırır", "#onay", before=first(step("object.check", "#onay")), wanted=js("onay.checked", False))
no("object.uncheck", "radyo düğmesi boşaltılamaz", "#r1", before=first(step("object.check", "#r1")))
edge("object.uncheck", "zaten boş", "#onay", wanted=js("onay.checked", False))
yes("object.select", "yazısından seçer", "#renk", {"value": "Mavi"}, js("renk.value", "m"))
no("object.select", "olmayan seçenek", "#renk", {"value": "Mor"}, said="")
no("object.select", "liste olmayan nesne", "#ad", {"value": "x"}, said="seçenek listesini")
edge("object.select", "sırasından seçer", "#renk", {"value": "1", "by": "index"}, js("renk.value", "m"))
edge("object.select", "birden çok seçim", "#coklu", {"value": ["A", "C"]}, js("[...coklu.selectedOptions].map(o => o.text).join()", "A,C"))
yes("object.options", "seçenekler", "#renk", wanted=lambda bench, result: len(result) == 2)
no("object.options", "olmayan nesne", "#hic", said=MISSING)
edge("object.options", "liste olmayan nesne", "#ad", wanted=lambda bench, result: not result)
yes("object.scroll", "kutuyu kaydırır", "#kutu", {"value": 100}, js("kutu.scrollTop", 100))
no("object.scroll", "sayı olmayan miktar", "#kutu", {"value": "çok"}, said="sayı")
edge("object.scroll", "başın üstüne çıkmaz", "#kutu", {"value": -500}, js("kutu.scrollTop", 0))
yes("object.scroll_into_view", "görünür alana getirir", "#uzakta", wanted=js("scrollY > 500"))
no("object.scroll_into_view", "olmayan nesne", "#hic", said=MISSING)
edge("object.scroll_into_view", "zaten görünen nesne", "#baslik", wanted=js("scrollY", 0))
yes("object.scroll_element_to", "noktaya kaydırır", "#kutu", {"point": [0, 200]}, js("kutu.scrollTop", 200))
no("object.scroll_element_to", "olmayan nesne", "#hic", {"point": [0, 5]}, said=MISSING)
edge("object.scroll_element_to", "sondan ötesi", "#kutu", {"point": [0, 99999]}, js("Math.abs(kutu.scrollTop + kutu.clientHeight - kutu.scrollHeight) < 2"))
yes("object.drag", "bırakma alanına düşer", "#kaynak", {"destination": {"engine": "web", "locator": {"kind": "css", "value": "#hedef"}}}, said("bırakıldı", "hedef"))
no("object.drag", "olmayan hedef", "#kaynak", {"destination": {"engine": "web", "locator": {"kind": "css", "value": "#hic"}}}, said=MISSING)
edge("object.drag", "kendi üstüne bırakma", "#kaynak", {"destination": {"engine": "web", "locator": {"kind": "css", "value": "#kaynak"}}}, said("", "hedef"))
yes("object.drag_by", "piksel kadar taşır", "#tasi", {"x": 50, "y": -20}, js("tasi.style.transform", "translate(50px, -20px)"))
no("object.drag_by", "olmayan nesne", "#hic", {"x": 1, "y": 1}, said=MISSING)
edge("object.drag_by", "sıfır mesafe", "#tasi", {"x": 0, "y": 0}, js("tasi.style.transform", "translate(0px, 0px)"))
yes("object.upload", "dosya seçilir", "#dosya", {"value": "resources/yukle.txt"}, js("dosya.files[0].name", "yukle.txt"))
no("object.upload", "olmayan dosya", "#dosya", {"value": "resources/hic.txt"}, said="dosya")
edge("object.upload", "iki dosya, Türkçe ad", "#cok", {"value": ["resources/yukle.txt", "resources/ikinci dosya ğ.txt"]}, js("cok.files.length", 2))
yes("object.download", "dosya iner", "#indir", {"value": "resources/inen.txt"}, lambda bench, _: bench.project.path("resources/inen.txt").read_text(encoding="utf-8") == "rapor")
no("object.download", "indirme başlatmayan nesne", "#dugme", {"value": "resources/x.txt"}, said="")
edge("object.download", "olmayan klasör", "#indir", {"value": "resources/alt/klasör/inen ğ.txt"}, lambda bench, _: bench.project.path("resources/alt/klasör/inen ğ.txt").is_file())
yes("object.screenshot", "nesnenin görüntüsü", "#dugme", {"value": "images/d.png"}, lambda bench, _: 10 < picture_height(bench, "images/d.png") < 200)
no("object.screenshot", "olmayan nesne", "#hic", {"value": "images/y.png"}, said=MISSING)
edge("object.screenshot", "ekrandan uzun nesne", "body", {"value": "images/b.png"}, lambda bench, _: picture_height(bench, "images/b.png") > 2500)

yes("object.media_play", "çalar", "#film", wanted=lambda bench, result: not result["paused"])
no("object.media_play", "medya olmayan nesne", "#dugme", said="ses veya video değil")
edge("object.media_play", "zaten çalarken", "#film", before=first(step("object.media_play", "#film")), wanted=lambda bench, result: not result["paused"])
yes("object.media_pause", "durur", "#film", before=first(step("object.media_play", "#film")), wanted=lambda bench, result: result["paused"])
no("object.media_pause", "olmayan nesne", "#hic", said=MISSING)
edge("object.media_pause", "zaten dururken", "#film", wanted=lambda bench, result: result["paused"])
yes("object.media_seek", "süreye gider", "#film", {"seconds": 1}, js("Math.abs(film.currentTime - 1) < .2"))
no("object.media_seek", "eksi süre", "#film", {"seconds": -1}, said="sıfır veya daha büyük")
edge("object.media_seek", "virgüllü süre", "#film", {"seconds": "1,5"}, js("Math.abs(film.currentTime - 1.5) < .2"))
yes("object.media_volume", "ses düzeyi", "#film", {"percent": 60}, 60)
no("object.media_volume", "yüzden büyük", "#film", {"percent": 140}, said="0 ile 100")
edge("object.media_volume", "sıfır", "#film", {"percent": 0}, 0)
yes("object.media_state", "durumu okur", "#film", wanted=lambda bench, result: result["paused"] is True)
no("object.media_state", "medya olmayan nesne", "#dugme", said="ses veya video değil")
edge("object.media_state", "ses düzeyi okunur", "#film", before=first(step("object.media_volume", "#film", percent=30)), wanted=lambda bench, result: abs(result["volume"] - .3) < .01)
for action in ("object.media_signal", "audio.web_signal"):
    yes(action, "çalan ses duyulur", "#film", before=first(step("object.media_play", "#film")), wanted=lambda bench, result: result["active"] is True)
    no(action, "olmayan nesne", "#hic", said="")
    edge(action, "duran medya sessizdir", "#film", wanted=lambda bench, result: result["active"] is False)

STATES = {"exists": ("#gizli", "#hic"), "visible": ("#dugme", "#gizli"), "enabled": ("#dugme", "#kapali"), "checked": ("#r2", "#onay"), "selected": ("#sekme", "#sekme2")}
for state, (right, wrong) in STATES.items():
    ready = first(step("object.check", "#r2")) if state == "checked" else None
    yes(f"object.{state}", "doğru", right, wanted=True, before=ready)
    no(f"object.{state}", "iki nesneye uyan seçici", ".ikiz", said=MANY)
    edge(f"object.{state}", "yanlış", wrong, wanted=False)
    yes(f"assert.{state}", "doğru", right, before=ready)
    no(f"assert.{state}", "yanlış", wrong)
    edge(f"assert.{state}", "olmayan nesne", "#hic", said="")
edge("object.visible", "olmayan nesne", "#hic", wanted=False)
edge("assert.visible", "kısa süre iki kopya", "#ikikopya", before=run("document.body.insertAdjacentHTML('afterbegin','<b id=ikikopya>a</b><b id=ikikopya class=fazla>a</b>');setTimeout(()=>document.querySelector('.fazla').remove(),700)"))
edge("assert.enabled", "sonradan etkinleşen", "#gecikmeli")
for state, right, wrong in (("not_exists", "#hic", "#dugme"), ("hidden", "#gizli", "#dugme"), ("disabled", "#kapali", "#dugme")):
    yes(f"assert.{state}", "doğru", right)
    no(f"assert.{state}", "yanlış", wrong, said="Bulunan: Evet")
edge("assert.not_exists", "iki nesneye uyan seçici", ".ikiz", said="")
edge("assert.hidden", "sayfada hiç olmayan", "#hic")
edge("assert.disabled", "olmayan nesne pasif sayılmaz", "#hic", said="bulunamadı")
yes("object.wait_exists", "bulunur", "#gizli", wanted=True)
yes("object.wait_visible", "sonradan görünür", "#gizli", before=first(step("object.click", "#gec")), wanted=True)
yes("object.wait_hidden", "sonradan kaybolur", "#gizli", before=first(step("object.click", "#gec"), step("object.wait_visible", "#gizli")), wanted=True)
yes("object.wait_detached", "sonradan kalkar", "#gizli", before=first(step("object.click", "#gec")), wanted=True)
for state in ("exists", "visible"):
    no(f"object.wait_{state}", "hiç gelmez", "#hic", said=MISSING)
    edge(f"object.wait_{state}", "iki nesneye uyan seçici", ".ikiz", said=MANY)
for state in ("hidden", "detached"):
    no(f"object.wait_{state}", "kaybolmaz", "#dugme", said="")
    edge(f"object.wait_{state}", "zaten yok", "#hic", wanted=True)
edge("object.wait_hidden", "yedek seçicisi hâlâ görünüyor", {"engine": "web", "locator": {"kind": "css", "value": "#eski"}, "alternatives": [{"kind": "css", "value": "#dugme"}]}, said="")
yes("object.highlight", "nesneyi gösterir", "#dugme")
no("object.highlight", "olmayan nesne", "#hic", said=MISSING)
edge("object.highlight", "ekran dışındaki nesne", "#uzakta")
yes("object.row_count", "satır sayısı", "#tablo", wanted=2)
no("object.row_count", "olmayan tablo", "#hic", said=MISSING)
edge("object.row_count", "boş tablo", "#bos", wanted=0)
yes("object.list_count", "renklere göre", VEHICLES, {"value": "colors"}, "2 kırmızı, 1 mavi")
no("object.list_count", "tek nesne benzerler grubu değildir", "#dugme", said="benzerler grubu")
edge("object.list_count", "hiç yokken sıfırdır", NOTHING, wanted=0)
yes("object.list_click", "yazısı ve rengi uyana tıklar", VEHICLES, {"text": "Araba", "color": "kırmızı"}, said("araç 3"))
no("object.list_click", "benzerine tıklamaz", VEHICLES, {"text": "Kamyon", "color": "mavi"}, said="Benzerleri", timeout=1)
edge("object.list_click", "yoksa atlar", VEHICLES, {"text": "Uçak", "absent": "skip"}, 0, timeout=1)
edge("object.list_click", "en yenisi numarası en büyük olandır", VEHICLES, {"which": "newest"}, said("araç 3"))
yes("object.set_open", "açık paneli kapatır", "#yanpanel", {"open": False}, js("yanpanel.textContent", "Paneli göster"))
no("object.set_open", "açık mı kapalı mı belli olmayan düğme", "#dugme", {"open": True}, said="anlaşılamadı")
edge("object.set_open", "zaten açıkken tıklamaz", "#yanpanel", {"open": True}, js("yanpanel.textContent", "Paneli gizle"))
yes("assert.list", "yazısı ve rengiyle sayar", VEHICLES, {"compare": "exact", "expected": 2, "color": "kırmızı"})
no("assert.list", "sayı tutmaz", VEHICLES, {"compare": "exact", "expected": 5}, said="3", timeout=1)
edge("assert.list", "boş listede yok denebilir", NOTHING, {"compare": "none"})
yes("assert.list_colors", "renk sayıları tutar", VEHICLES, {"expected": "2 kırmızı, 1 mavi"})
no("assert.list_colors", "yazılmayan renk de sayılır", VEHICLES, {"expected": "2 kırmızı"}, said="mavi 0 olmalıydı, 1 var", timeout=1)
edge("assert.list_colors", "İngilizce yazılan sayılar", VEHICLES, {"expected": "1 blue and 2 red"})
yes("assert.list_same", "iki liste renk renk aynı", VEHICLES, {"destination": SUMMARY, "by": "color"})
no("assert.list_same", "öbür liste boş", VEHICLES, {"destination": NOTHING}, said="Yalnız bu grupta", timeout=1)
edge("assert.list_same", "sırası farklı ama öğeleri aynı", VEHICLES, {"destination": SUMMARY, "by": "text"})
yes("object.cell", "satır ve sütun", "#tablo", {"row": 1, "column": 1}, "7")
no("object.cell", "olmayan sütun", "#tablo", {"row": 0, "column": 9}, said="")
edge("object.cell", "satırdaki yazıyla", "#tablo", {"row": "armut", "column": 1}, "7")
edge("object.cell", "iki satırda geçen yazı", "#ikizler", {"row": "elma", "column": 1}, said="")
yes("object.click_row", "satırda tıklar", "#tablo", {"row": "elma"})
no("object.click_row", "olmayan satır", "#tablo", {"row": "muz"}, said="")
edge("object.click_row", "sıra numarasıyla", "#tablo", {"row": 1})

yes("assert.text", "aynı yazı", "#baslik", {"expected": "Hoş geldin"})
no("assert.text", "farklı yazı", "#baslik", {"expected": "Hoş gittin"}, said="Bulunan: Hoş geldin")
edge("assert.text", "sayı ile yazı", "#hedefsayi", {"expected": 5}, before=run("document.body.insertAdjacentHTML('beforeend','<p id=hedefsayi>5</p>')"))
edge("assert.text", "büyük küçük harf ayrımı", "#baslik", {"expected": "hoş geldin"}, said="Beklenen")
yes("assert.text_contains", "içinde geçer", "#baslik", {"expected": "geldin"})
no("assert.text_contains", "geçmez", "#baslik", {"expected": "gittin"}, said="Bulunan")
edge("assert.text_contains", "Türkçe harfler", "#turkce", {"expected": "ÜŞÖÇ ığ"})
yes("assert.value", "aynı değer", "#ad", {"expected": "ilk"})
no("assert.value", "farklı değer", "#ad", {"expected": "son"}, said="Bulunan: ilk")
edge("assert.value", "boş alan", "#uzun", {"expected": ""})
yes("assert.value_contains", "içinde geçer", "#ad", {"expected": "il"})
no("assert.value_contains", "geçmez", "#ad", {"expected": "zz"}, said="Bulunan")
edge("assert.value_contains", "sayı değeri", "#kaydirici", {"expected": 3})
yes("assert.attribute", "aynı", "#bag", {"value": "href", "expected": "ikinci.html"})
no("assert.attribute", "farklı", "#bag", {"value": "href", "expected": "x"}, said="Bulunan")
edge("assert.attribute", "olmayan öznitelik", "#bag", {"value": "yok", "expected": "x"}, said="")
yes("assert.css", "aynı", "#baslik", {"value": "color", "expected": "rgb(255, 0, 0)"})
no("assert.css", "farklı", "#baslik", {"value": "color", "expected": "rgb(0, 0, 0)"}, said="Bulunan")
edge("assert.css", "olmayan stil adı", "#baslik", {"value": "yokboyle", "expected": "x"}, said="Bulunan")
yes("assert.object_color", "aynı renk", "#baslik", {"expected": "#FF0000"})
no("assert.object_color", "farklı renk", "#baslik", {"expected": "#0000FF"}, said="#FF0000")
edge("assert.object_color", "yakın renk, hoşgörüyle", "#baslik", {"expected": "#FA0505", "tolerance": 12})
edge("assert.object_color", "renk olmayan yazı", "#baslik", {"expected": "kırmızımsı"}, said="")
yes("assert.object_image", "aynı görüntü", "#dugme", {"reference": "images/ref.png"}, before=first(step("object.screenshot", "#dugme", value="images/ref.png")))
no("assert.object_image", "referans yok", "#dugme", {"reference": "images/yokref.png"}, said="Referans görsel yok")
no("assert.object_image", "yazısı değişmiş düğme", "#tutar", {"reference": "images/tutar.png"}, said="benzerlik", timeout=1.5, before=lambda bench: (bench.act("object.screenshot", bench.goal("#tutar"), {"value": "images/tutar.png"}), bench.see("tutar.textContent='9.990,00 TL'")))
edge("assert.object_image", "sınır dışı benzerlik", "#dugme", {"reference": "images/ref.png", "minimum": 0}, said="0 ile 100")
yes("assert.table_rows", "satır sayısı", "#tablo", {"expected": 2})
no("assert.table_rows", "farklı sayı", "#tablo", {"expected": 9}, said="Bulunan: 2")
edge("assert.table_rows", "metin olarak gelen sayı, boş tablo", "#bos", {"expected": "0"})
yes("assert.table_cell", "hücre", "#tablo", {"row": 0, "column": 0, "expected": "elma"})
no("assert.table_cell", "farklı hücre", "#tablo", {"row": 0, "column": 0, "expected": "muz"}, said="Bulunan: elma")
edge("assert.table_cell", "sayı beklenen", "#tablo", {"row": "armut", "column": 1, "expected": 7})
yes("assert.web_audio", "ses çalıyor", "#film", before=first(step("object.media_play", "#film")))
no("assert.web_audio", "ses çalmıyor", "#film", said="")
edge("assert.web_audio", "sessiz olmalı", "#film", {"expected": False})

yes("assert.url", "aynı adres", params={"expected": main})
no("assert.url", "farklı adres", params={"expected": "http://x/"}, said="Bulunan")
edge("assert.url", "yönlenmeyi bekler", params={"expected": second}, before=run("setTimeout(()=>location.href='ikinci.html',500)"))
yes("assert.url_contains", "içinde geçer", params={"expected": "index"})
no("assert.url_contains", "geçmez", params={"expected": "sepet"}, said="Bulunan")
edge("assert.url_contains", "sonradan değişen adres", params={"expected": "panel"}, before=run("setTimeout(()=>history.pushState({},'','panel'),500);1"))
edge("assert.url_contains", "boş yazı her adreste geçer", params={"expected": ""})
yes("assert.title", "aynı başlık", params={"expected": "Deneme Alanı"})
no("assert.title", "farklı başlık", params={"expected": "Başka"}, said="Bulunan: Deneme Alanı")
edge("assert.title", "sonradan değişen başlık", params={"expected": "Yeni"}, before=run("setTimeout(()=>{document.title='Yeni'},500);1"))
yes("assert.title_contains", "içinde geçer", params={"expected": "Alanı"})
no("assert.title_contains", "geçmez", params={"expected": "Sepet"}, said="Bulunan")
edge("assert.title_contains", "tarayıcı kapalı", params={"expected": "x"}, before=closed, said="aç")
yes("assert.page_text", "yazı görünür", params={"expected": "Hoş geldin"})
no("assert.page_text", "yazı yok", params={"expected": "Bulunmaz"}, said="sayfada yok")
edge("assert.page_text", "gizli yazı sayılmaz", params={"expected": "Geldi"}, said="sayfada yok")
edge("assert.page_text", "art arda yönlenen sayfada", params={"expected": "İkinci sayfa açıldı"}, before=run("sessionStorage.n=0;setTimeout(()=>location.href='ikinci.html',60);1"))
yes("assert.page_text_absent", "yazı yok", params={"expected": "Bulunmaz"})
no("assert.page_text_absent", "yazı var", params={"expected": "Hoş geldin"}, said="görünüyor")
edge("assert.page_text_absent", "sonradan kaybolan yazı", params={"expected": "Hoş geldin"}, before=run("setTimeout(()=>baslik.remove(),500);1"))
yes("assert.dialog", "kutunun yazısı", params={"expected": "İĞÜ"}, before=first(step("web.dialog", policy="accept"), step("object.click", "#uyar")))
no("assert.dialog", "farklı yazı", params={"expected": "Tamam"}, before=first(step("web.dialog", policy="accept"), step("object.click", "#uyar")), said="Bulunan: Dikkat")
edge("assert.dialog", "sonradan çıkan kutu", params={"expected": "Geç"}, before=lambda bench: (bench.act("web.dialog", params={"policy": "accept"}), bench.see("setTimeout(()=>alert('Geç'),500);1")))
edge("assert.dialog", "önceki adımın kutusu sayılmaz", params={"expected": "Dikkat"}, before=lambda bench: (first(step("web.dialog", policy="accept"), step("object.click", "#uyar"), step("assert.dialog", expected="Dikkat"), step("object.click", "#hicbir"))(bench)), timeout=.5, said="")
edge("assert.dialog", "hiç kutu çıkmadı", params={"expected": "x"}, said="Kutu çıkmadı")
yes("assert.response", "sayfa var", params={"url": main})
no("assert.response", "sayfa yok", params={"url": lambda bench: bench.base + "yok.html"}, said="Bulunan: 404")
no("assert.response", "sunucu kapalı", params={"url": "http://127.0.0.1:1/"}, timeout=2)
edge("assert.response", "beklenen 404", params={"url": lambda bench: bench.base + "yok.html", "expected": "404"})
edge("assert.response", "projeye göre adres", params={"url": "/index.html"}, said="")
yes("flow.if_visible", "görünen nesne", "#dugme", wanted=True)
no("flow.if_visible", "iki nesneye uyan seçici", ".ikiz", {"seconds": .2}, said=MANY)
edge("flow.if_visible", "görünmüyorsa", "#hic", {"visible": False, "seconds": .2}, True)
yes("flow.if_text", "sayfada geçen yazı", params={"expected": "Hoş geldin"}, wanted=True)
no("flow.if_text", "tarayıcı kapalı", params={"expected": "x", "seconds": .2}, before=closed, said="aç")
edge("flow.if_text", "geçmeyen yazı", params={"expected": "Yok", "seconds": .2}, wanted=False)


class WebActionMatrix(WebBench):
    pass


table.install(WebActionMatrix)

if __name__ == "__main__":
    unittest.main()
