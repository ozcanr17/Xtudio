import re
import unittest
from datetime import datetime, timedelta

from action_matrix import Bench, Table
from made_files import pdf, people, service
from app.projects.project import write_text
from test_flow import note, step

table = Table()
yes, no, edge = table.yes, table.no, table.edge
passes = lambda bench, result: result["passed"] is True


def kept(name, wanted):
    return lambda bench, _: bench.runtime.variables[name] == wanted


def given(**values):
    return lambda bench: bench.runtime.variables.update(values)


def played(said, *steps, status="PASS", message=""):
    def matches(bench, result):
        case, heard = result
        return case["status"] == status and heard == said and message in str(case.get("message") or "")
    return {"run": lambda bench: bench.play(*(item(bench) if callable(item) else item for item in steps)), "wanted": matches}


def looped(action, *said, value="${sira}", **params):
    return played(list(said), step(0, action, name="sira", **params), note(1, value))


def chosen(right, said):
    return played([said], step(0, "flow.if_value", left=1, compare="equal", right=right), note(1, "eşit"), step(0, "flow.else"), note(1, "değil"))


def included(*steps):
    return lambda bench: step(0, "flow.shared", shared=bench.make_shared("Ortak", *steps))


def written(path, content):
    return lambda bench, _: bench.project.path(path).read_bytes() == content.encode("utf-8")


def file(path, content, encoding="utf-8"):
    return lambda bench: write_bytes(bench.project.path(path), content.encode(encoding))


def write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


yes("flow.if_variable", "değeri var", params={"variable": "ad"}, before=given(ad="Ayşe"), wanted=True)
no("flow.if_variable", "bilinmeyen alan", params={"variable": "${yok.boyle}"}, said="yok.boyle")
edge("flow.if_variable", "boş değer yok sayılır", params={"variable": "ad"}, before=given(ad=""), wanted=False)
edge("flow.if_variable", "sıfır bir değerdir", params={"variable": "sayi"}, before=given(sayi=0), wanted=True)
edge("flow.if_variable", "hiç oluşmamış, yokluğu soruluyor", params={"variable": "hic", "present": False}, wanted=True)
yes("flow.if_value", "büyüktür", params={"left": "1.250,50 TL", "compare": "greater", "right": 1250}, wanted=True)
no("flow.if_value", "sayı olmayan yazı", params={"left": "çok", "compare": "greater", "right": 1}, said="bir sayı değil")
no("flow.if_value", "bilinmeyen karşılaştırma", params={"left": "1", "compare": "benzer", "right": 1}, said="Bilinmeyen karşılaştırma")
edge("flow.if_value", "Türkçe büyük küçük harf", params={"left": "IĞDIR İLİ", "compare": "equal", "right": "ığdır ili"}, wanted=True)
edge("flow.if_value", "ondalık virgüllü küçük sayı", params={"left": "0,125", "compare": "less", "right": 1}, wanted=True)
edge("flow.if_value", "boş değer", params={"left": "", "compare": "empty"}, wanted=True)
yes("flow.else", "koşul sağlanmayınca çalışır", **chosen(2, "değil"))
no("flow.else", "eğer olmadan koşu başlamaz", **played([], step(0, "flow.else"), note(1, "x"), status="ERROR", message="bir koşulun hemen altında"))
edge("flow.else", "koşul sağlanınca atlanır", **chosen(1, "eşit"))
yes("flow.first", "ilk yapılabilen seçenek yapılır", **played(["ikinci"], step(0, "flow.first"), step(1, "assert.equal", expected=1, actual=2), note(1, "ikinci"), note(1, "üçüncü")))
no("flow.first", "hiçbiri yapılamaz", **played([], step(0, "flow.first", seconds=.1), step(1, "assert.equal", expected=1, actual=2), status="ERROR", message="Seçeneklerin hiçbiri"))
edge("flow.first", "hiçbiri yapılamaz ama geçilir", **played(["sonra"], step(0, "flow.first", seconds=.1, on_none="next"), step(1, "assert.equal", expected=1, actual=2), note(0, "sonra")))
yes("flow.shared", "ortak adımlar çalışır", **played(["içeride", "sonra"], included(note(0, "içeride")), note(0, "sonra")))
no("flow.shared", "test dışında çalışmaz", params={"shared": "x"}, said="yalnız bir testin içinde")
no("flow.shared", "silinmiş ortak adımlar", **played([], step(0, "flow.shared", shared="yok"), status="ERROR", message="Ortak adımlar bulunamadı"))
edge("flow.shared", "içindeki hata testi durdurur", **played([], included(step(0, "assert.equal", expected=1, actual=2)), note(0, "sonra"), status="FAIL", message="Beklenen: 1"))
edge("flow.shared", "içeride oluşan değişken dışarıda kullanılır", **played(["Ali"], included(step(0, "runtime.set", name="kim", value="Ali")), note(0, "${kim}")))
yes("flow.each_row", "CSV satırları sırayla", **looped("flow.each_row", "Ayşe", "Can", value="${sira.Ad}", file="data/kisiler.csv"))
no("flow.each_row", "olmayan dosya", params={"file": "data/yok.csv"}, said="Veri dosyası bulunamadı")
no("flow.each_row", "desteklenmeyen tür", params={"file": "data/rapor.docx"}, before=file("data/rapor.docx", "x"), said="Excel, CSV, JSON veya TXT")
no("flow.each_row", "eski Excel dosyası", params={"file": "data/eski.xls"}, before=file("data/eski.xls", "x"), said=".xlsx olarak kaydet")
no("flow.each_row", "bozuk Excel dosyası", params={"file": "data/bozuk.xlsx"}, before=file("data/bozuk.xlsx", "x"), said="Dosya bozuk veya parolalı olabilir")
edge("flow.each_row", "Excel dosyası", **looped("flow.each_row", "Ayşe", "Can", value="${sira.Tam_Ad}", file="data/kisiler.xlsx"))
edge("flow.each_row", "noktalı virgül ve eski Türkçe kodlama", params={"file": "data/eski.csv"}, before=file("data/eski.csv", "Ad;Şehir\r\nİĞÜ;Muş\r\n", "cp1254"), wanted=lambda bench, rows: rows == [{"Ad": "İĞÜ", "Şehir": "Muş"}])
edge("flow.each_row", "tırnak içinde ayırıcı ve satır sonu", params={"file": "data/tirnak.csv"}, before=file("data/tirnak.csv", 'Ad,Not\r\nAyşe,"a, b\nc"\r\n'), wanted=lambda bench, rows: rows == [{"Ad": "Ayşe", "Not": "a, b\nc"}])
edge("flow.each_row", "yalnız başlık satırı", params={"file": "data/bos.csv"}, before=file("data/bos.csv", "Ad,Yaş\r\n"), wanted=[])
edge("flow.each_row", "sınırdan çok satır", params={"file": "data/cok.txt"}, before=file("data/cok.txt", "x\n" * 10001), said="en çok 10000 kez")
edge("flow.each_row", "sütun adında boşluk", **looped("flow.each_row", "Ayşe", "Can", value="${sira.Tam_Ad}", file="data/bosluk.csv"))
yes("flow.each_value", "değerler sırayla", **looped("flow.each_value", "bir", "iki", values="bir\niki"))
no("flow.each_value", "adı geçersiz tekrar", params={"values": "a,b", "name": "sıra no"}, said="yalnız harf, rakam ve alt çizgi")
edge("flow.each_value", "boş değerler atlanır", params={"values": "a;;b; "}, wanted=["a", "b"])
edge("flow.each_value", "hiç değer yok", params={"values": ""}, wanted=[])
yes("flow.repeat", "sayı kadar", params={"count": 3}, wanted=[1, 2, 3])
no("flow.repeat", "sayı olmayan tekrar", params={"count": "çok"}, said="bir sayı değil")
no("flow.repeat", "eksi tekrar", params={"count": -1}, said="sıfırdan küçük olamaz")
edge("flow.repeat", "sıfır tekrar", params={"count": 0}, wanted=[])
edge("flow.repeat", "sınırın üstü", params={"count": 10001}, said="en çok 10000 kez")
edge("flow.repeat", "yazı olarak gelen sayı", params={"count": "2"}, wanted=[1, 2])

yes("runtime.set", "değişken oluşur", params={"name": "a", "value": "İĞ"}, wanted=kept("a", "İĞ"))
no("runtime.set", "olmayan değişkeni kullanır", params={"name": "a", "value": "${hic}"}, said="hic")
edge("runtime.set", "liste değeri ve sıradan okuma", params={"name": "a", "value": "${liste.1}"}, before=given(liste=["x", "y"]), wanted="y")
edge("runtime.set", "türü korunur", params={"name": "a", "value": "${sayi}"}, before=given(sayi=5), wanted=5)
edge("runtime.set", "boşluklu sütun adı", params={"name": "a", "value": "${satir.Tam Ad}"}, before=given(satir={"Tam Ad": "Ayşe"}), wanted="Ayşe")
yes("runtime.log", "iletisi yazılır", params={"message": "Sipariş ${no}"}, before=given(no=7), wanted=lambda bench, _: bench.said[-1] == "Sipariş 7")
no("runtime.log", "olmayan değişken", params={"message": "${hic}"}, said="hic")
edge("runtime.log", "gizli değer gizlenir", params={"message": "parola: gizli-123"}, before=lambda bench: bench.runtime.secrets.add("gizli-123"), wanted=lambda bench, _: "gizli-123" not in bench.said[-1])
yes("runtime.wait", "süre kadar bekler", params={"seconds": .3}, wanted=lambda bench, _: bench.runtime.checkpoint() is None)
no("runtime.wait", "eksi süre", params={"seconds": -1}, said="Bekleme süresi eksi olamaz")
edge("runtime.wait", "sıfır beklemeden geçer", params={"seconds": 0})
edge("runtime.wait", "CSV'den gelen süre", params={"seconds": "0,2"})

yes("data.part", "yazıdan sayı", params={"text": "Toplam: 1.249,50 TL"}, wanted=1249.5)
yes("data.part", "iki yazı arası", params={"text": "Sipariş no: 42 oluşturuldu", "how": "between", "mark": "no:", "end": "oluş"}, wanted="42")
no("data.part", "sayı yok", params={"text": "Yok"}, said="Okunan yazıda sayı yok")
no("data.part", "aranan yazı yok", params={"text": "abc", "how": "after", "mark": "z"}, said="okunan yazıda yok")
edge("data.part", "sondan sayma", params={"text": "bir iki üç", "how": "word", "index": -1}, wanted="üç")
edge("data.part", "olmayan parça", params={"text": "bir iki", "how": "word", "index": 9}, said="9. parça yok")
edge("data.part", "sıfırla başlayan ondalık", params={"text": "Oran 0,125"}, wanted=.125)
edge("data.part", "Türkçe büyük İ ile arama", params={"text": "Kod İPTAL-5", "how": "after", "mark": "iptal-"}, wanted="5")
yes("data.calculate", "toplar", params={"left": "1.000,5", "sign": "add", "right": "2"}, wanted=1002.5)
no("data.calculate", "sıfıra bölme", params={"left": 1, "sign": "divide", "right": 0}, said="Sıfıra bölünemez")
no("data.calculate", "sayı olmayan değer", params={"left": "abc", "sign": "add", "right": 1}, said="bir sayı değil")
edge("data.calculate", "ondalık yuvarlama", params={"left": .1, "sign": "add", "right": .2}, wanted=.3)
edge("data.calculate", "tam sonuç tam sayı", params={"left": 10, "sign": "divide", "right": 5}, wanted=lambda bench, result: result == 2 and type(result) is int)
edge("data.calculate", "ondalık virgüllü küçük sayı", params={"left": "0,125", "sign": "multiply", "right": 8}, wanted=1)
yes("data.line", "satır eklenir", params={"path": "data/cikti.csv", "text": "Ayşe,1", "how": "new"}, wanted=written("data/cikti.csv", "\ufeffAyşe,1\r\n"))
no("data.line", "proje dışına yazılmaz", params={"path": "../kacak.csv", "text": "x"}, said="proje klasörünün içinde")
edge("data.line", "var olan dosyanın sonuna", params={"path": "data/ek.csv", "text": "c"}, before=file("data/ek.csv", "a\r\nb\r\n"), wanted=written("data/ek.csv", "a\r\nb\r\nc\r\n"))
edge("data.line", "son satırı bitmemiş dosya", params={"path": "data/ek2.csv", "text": "c"}, before=file("data/ek2.csv", "a\r\nb"), wanted=written("data/ek2.csv", "a\r\nb\r\nc\r\n"))
edge("data.line", "Excel dosyasına yazılmaz", params={"path": "data/kisiler.xlsx", "text": "x"}, said="Adını .csv ile bitir")
edge("data.line", "uzantı yazılmamış", params={"path": "data/uzantisiz", "text": "x", "how": "new"}, wanted="uzantisiz.csv")
yes("data.make", "rastgele sayı", params={"kind": "number", "length": 6}, wanted=lambda bench, result: re.fullmatch(r"[1-9]\d{5}", result))
yes("data.make", "yarının tarihi", params={"kind": "date", "days": 1}, wanted=lambda bench, result: result == (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y"))
no("data.make", "çok uzun", params={"kind": "text", "length": 999}, said="Uzunluk 1 ile 200")
edge("data.make", "tek basamak sıfır olmaz", params={"kind": "number", "length": 1}, wanted=lambda bench, result: result in set("123456789"))
edge("data.make", "e-posta gerçek alan adı kullanmaz", params={"kind": "email", "length": 5}, wanted=lambda bench, result: result.endswith("@example.com"))
edge("data.make", "yazı olarak gelen gün", params={"kind": "date", "days": "-1", "form": "cizgi"}, wanted=lambda bench, result: result == (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"))

yes("library.call", "işlev çalışır", "denemelik.topla", {"args": [2, 3]}, 5)
no("library.call", "olmayan kütüphane", "yokboyle.topla", said="Kütüphane bulunamadı")
no("library.call", "olmayan işlev", "denemelik.cikar", said="işlevi bulunamadı")
no("library.call", "işlevin kendi hatası", "denemelik.bozuk", said="stok yok")
edge("library.call", "adlı değer ve Türkçe sonuç", "denemelik.selam", {"kwargs": {"ad": "Şule"}}, "Merhaba Şule")
edge("library.call", "gizli işlev çağrılamaz", "denemelik._ic", said="kütüphane.işlev")
yes("assert.equal", "eşit", params={"expected": "a", "actual": "a"}, wanted=passes)
no("assert.equal", "farklı", params={"expected": "a", "actual": "b"}, said="Bulunan: b")
edge("assert.equal", "yazı ile sayı", params={"expected": "5", "actual": 5}, wanted=passes)
edge("assert.equal", "5,0 ile 5", params={"expected": "5,0", "actual": 5}, said="Beklenen")
edge("assert.equal", "yumuşak kontrol testi durdurmaz", params={"expected": 1, "actual": 2, "soft": True}, wanted=lambda bench, result: result["passed"] is False and len(bench.runtime.soft_failures) == 1)
yes("assert.range", "aralıkta", params={"minimum": 1, "maximum": 10, "actual": "5 adet"}, wanted=passes)
no("assert.range", "aralık dışında", params={"minimum": 1, "maximum": 10, "actual": 11}, said="Bulunan")
edge("assert.range", "sınırlar içeridir", params={"minimum": 1, "maximum": 10, "actual": 10}, wanted=passes)
edge("assert.range", "ondalık virgüllü sınır", params={"minimum": "0,125", "maximum": 1, "actual": .5}, wanted=passes)
yes("assert.file", "dosya var", params={"path": "data/kisiler.csv"}, wanted=passes)
no("assert.file", "dosya yok", params={"path": "data/hic.csv"}, said="“data/hic.csv” dosyası yok")
no("assert.file", "olmaması gereken dosya var", params={"path": "data/kisiler.csv", "expected": False}, said="dosyası hâlâ duruyor")
edge("assert.file", "yıldızlı ad", params={"path": "data/kisi*.csv"}, wanted=passes)
edge("assert.file", "köşeli ayraçlı ad", params={"path": "data/rapor [1].csv"}, before=file("data/rapor [1].csv", "x"), wanted=passes)
served = lambda path: lambda bench: bench.service + path
yes("data.pdf_text", "bütün yazı", params={"path": "data/fatura.pdf"}, wanted=lambda bench, result: "Fatura No: 2026-42" in result and "1.234,50 TL" in result)
no("data.pdf_text", "dosya yok", params={"path": "data/hic.pdf"}, timeout=.3, said="PDF dosyası bulunamadı: data/hic.pdf")
no("data.pdf_text", "bozuk dosya", params={"path": "data/bozuk.pdf"}, said="Dosya bozuk veya parolalı olabilir")
edge("data.pdf_text", "yıldızlı ad en yenisini okur", params={"path": "data/fat*.pdf"}, wanted=lambda bench, result: "2026-42" in result)
edge("data.pdf_text", "yazısı olmayan PDF", params={"path": "data/bos.pdf"}, said="okunabilir yazı yok")
yes("assert.pdf_text", "yazı var", params={"path": "data/fatura.pdf", "expected": "Fatura No: 2026-42"}, wanted=passes)
no("assert.pdf_text", "yazı yok", params={"path": "data/fatura.pdf", "expected": "Kargo bedeli"}, said="“Kargo bedeli” PDF’te yok")
edge("assert.pdf_text", "harf büyüklüğü ve boşluk önemsiz", params={"path": "data/fatura.pdf", "expected": "FATURA NO:2026-42"}, wanted=passes)
edge("assert.pdf_text", "yumuşak kontrol testi durdurmaz", params={"path": "data/fatura.pdf", "expected": "yok", "soft": True}, wanted=lambda bench, result: result["passed"] is False)
yes("data.request", "alanı verir", params={"url": served("/siparis"), "field": "urunler.1.ad"}, wanted="Çanta")
yes("data.request", "kayıt gönderir", params={"url": served("/siparis"), "method": "POST", "body": '{"ad": "Şule"}'}, wanted=lambda bench, result: result["gelen"] == {"ad": "Şule"} and result["tur"].startswith("application/json"))
no("data.request", "kayıt yok", params={"url": served("/olmayan")}, said="Sunucu 404 kodunu gönderdi")
no("data.request", "alan yok", params={"url": served("/siparis"), "field": "kargo.no"}, said="“kargo.no” alanı yok")
no("data.request", "sunucu kapalı", params={"url": "http://127.0.0.1:1/"}, timeout=2, said="Sunucuya ulaşılamadı")
edge("data.request", "beklenen 404", params={"url": served("/olmayan"), "status": "404", "field": "hata"}, wanted="Kayıt yok")
edge("data.request", "başlıktaki anahtar gizlenir", params={"url": served("/gizli"), "headers": "Authorization: Bearer anahtar-99", "field": "kim"}, wanted=lambda bench, result: result == "Ayşe" and "anahtar-99" not in bench.runtime.redact("anahtar-99"))
edge("data.request", "gizli adlı alan gizlenir", params={"url": served("/siparis"), "field": "access_token"}, wanted=lambda bench, result: "gizli-anahtar-1" not in bench.runtime.redact("x gizli-anahtar-1"))
edge("data.request", "düz yazı yanıtı", params={"url": served("/duz")}, wanted="Merhaba dünya")
edge("data.request", "adres eksik yazılmış", params={"url": "magaza.example.com"}, said="https:// ile başlayarak")
edge("data.request", "başlık yanlış yazılmış", params={"url": served("/siparis"), "headers": "Bearer abc"}, said="“Ad: değer” biçiminde")
yes("assert.request", "alan beklenen değerde", params={"url": served("/siparis"), "field": "durum", "expected": "Hazırlanıyor"}, wanted=passes)
yes("assert.request", "yalnız yanıt veriyor mu", params={"url": served("/siparis")}, wanted=passes)
no("assert.request", "alan farklı", params={"url": served("/siparis"), "field": "durum", "expected": "Kargoda"}, said="Bulunan: Hazırlanıyor")
no("assert.request", "sunucu hata veriyor", params={"url": served("/olmayan"), "expected": "Kupa"}, said="Sunucu 404 kodunu gönderdi")
edge("assert.request", "sayı ve doğru/yanlış", params={"url": served("/siparis"), "field": "odendi", "expected": "False"}, wanted=passes)
edge("assert.request", "yanıtın hepsinde arar", params={"url": served("/siparis"), "expected": "Çanta"}, wanted=passes)
edge("assert.request", "silme isteği", params={"url": served("/siparis"), "method": "DELETE", "field": "yontem", "expected": "DELETE"}, wanted=passes)
yes("vision.compare", "aynı iki görüntü", params={"reference": "images/a.png", "actual": "images/a.png"}, wanted=100.0)
no("vision.compare", "olmayan görüntü", params={"reference": "images/yok.png", "actual": "images/a.png"}, said="")
edge("vision.compare", "boyutu farklı", params={"reference": "images/a.png", "actual": "images/kucuk.png"}, wanted=0.0)
yes("assert.screenshot", "aynı görüntü", params={"reference": "images/a.png", "actual": "images/a.png", "expected": 95}, wanted=passes)
no("assert.screenshot", "boyutu farklı", params={"reference": "images/a.png", "actual": "images/kucuk.png", "expected": 95}, said="Bulunan")
edge("assert.screenshot", "yazısı bambaşka sayfa", params={"reference": "images/form.png", "actual": "images/hata.png", "expected": 95}, said="Bulunan")


class DataActionMatrix(Bench):
    @classmethod
    def arrange(cls):
        import cv2
        import numpy as np
        from automation.vision import write_image
        project = cls.project
        write_text(project.path("data/kisiler.csv"), "Ad,Yaş\nAyşe,30\nCan,40\n")
        write_text(project.path("data/bosluk.csv"), "Tam Ad,Yaş\nAyşe,30\nCan,40\n")
        write_text(project.path("libraries/denemelik.py"), "def topla(a, b):\n    return a + b\n\n\ndef selam(ad):\n    return f'Merhaba {ad}'\n\n\ndef bozuk():\n    raise ValueError('stok yok')\n\n\ndef _ic():\n    return 1\n")
        people(project.path("data/kisiler.xlsx"))
        pdf(project.path("data/bos.pdf"))
        write_bytes(project.path("data/bozuk.pdf"), b"%PDF-1.4 bozuk")
        pdf(project.path("data/fatura.pdf"), "Fatura No: 2026-42", "Tutar 1.234,50 TL")
        server, cls.service = service()
        cls.addClassCleanup(lambda: (server.shutdown(), server.server_close()))
        plain = np.full((600, 900, 3), 250, np.uint8)
        pictures = {"a": plain.copy(), "kucuk": plain[:300].copy(), "form": plain.copy(), "hata": plain.copy()}
        cv2.rectangle(pictures["a"], (50, 50), (300, 200), (200, 80, 30), -1)
        for name, text in (("form", "Kullanici adi    Parola    Giris yap"), ("hata", "500 Sunucu hatasi")):
            cv2.putText(pictures[name], text, (120, 300), cv2.FONT_HERSHEY_SIMPLEX, 1, (40, 40, 40), 2)
        for name, picture in pictures.items():
            write_image(project.path(f"images/{name}.png"), picture)
        cls.said = []
        cls.runtime.emit = lambda event: cls.said.append(event.get("message"))


table.install(DataActionMatrix)

if __name__ == "__main__":
    unittest.main()
