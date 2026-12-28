import tempfile
import threading
import unittest
import wave
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.bootstrap import prepare
prepare()

import numpy as np

from app.projects.project import Project
from automation.actions import ACTIONS
from automation.errors import AssertionFailure, AutomationError
from automation.operations import registry
from automation.runtime import Runtime

PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>Deneme Alanı</title><body style="height:3000px;margin:20px">
<style>#kutu{height:80px;width:200px;overflow:auto}#hedef{width:120px;height:60px;background:#ddd}#tasi{width:60px;height:30px;background:#39c;position:absolute;left:400px;top:300px}</style>
<h1 id="baslik" style="color:#ff0000;background:#ffffff">Hoş geldin</h1>
<input id="ad" value="ilk"><input id="kisa" onkeydown="son.textContent=(event.ctrlKey?'Ctrl+':'')+event.key">
<input type="checkbox" id="onay"><button id="kapali" disabled>Kapalı</button>
<select id="renk"><option value="k">Kırmızı</option><option value="m">Mavi</option></select>
<button id="dugme" onclick="son.textContent='tek'" ondblclick="son.textContent='çift'" oncontextmenu="son.textContent='sağ';return false" onmouseenter="ust.textContent='üstte'">Bas</button>
<a id="bag" href="ikinci.html" target="_blank">İkinci sayfa</a><a id="indir" href="rapor.txt" download>İndir</a>
<input type="file" id="dosya"><p id="son">-</p><p id="ust">-</p>
<table id="tablo"><tbody><tr><td>elma</td><td>5</td></tr><tr><td>armut</td><td>7</td></tr></tbody></table>
<div id="kutu"><div style="height:900px">uzun</div></div>
<div id="kaynak" draggable="true" ondragstart="event.dataTransfer.setData('text','x')" style="width:80px;height:30px;background:#9c3">sürükle</div>
<div id="hedef" ondragover="event.preventDefault()" ondrop="this.textContent='bırakıldı'"></div><div id="tasi"></div>
<button id="sor" onclick="son.textContent=prompt('Adın?')">Sor</button><div role="tab" id="sekme" aria-selected="true">Sekme</div>
<button id="gec" onclick="setTimeout(()=>{gizli.style.display='block'},300);setTimeout(()=>{gizli.remove()},1300)">Geç</button><p id="gizli" style="display:none">Geldi</p>
<ul id="tasitlar"><li data-id="1" style="color:#c62828" onclick="son.textContent='araç 1'">Kamyon</li><li data-id="2" style="color:#1565c0" onclick="son.textContent='araç 2'">Araba</li></ul>
<ul id="toplam_tasit"><li data-id="4" style="color:#1565c0">Araba</li><li data-id="3" style="color:#c62828">Kamyon</li></ul><button id="yankapak" onclick="this.textContent=this.textContent==='Paneli gizle'?'Paneli göster':'Paneli gizle'">Paneli gizle</button>
<video id="film" src="ses.wav" loop></video>
<script>let b=null;tasi.onmousedown=e=>{b=[e.clientX,e.clientY]};onmousemove=e=>{if(b)tasi.style.transform=`translate(${e.clientX-b[0]}px,${e.clientY-b[1]}px)`};onmouseup=()=>{b=null}</script></body></html>"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class EveryActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.folder.cleanup)
        root = Path(cls.folder.name)
        site = root / "site"
        site.mkdir()
        (site / "index.html").write_text(PAGE, encoding="utf-8")
        (site / "ikinci.html").write_text("<!doctype html><meta charset='utf-8'><title>İkinci</title><p id='x'>İkinci sayfa açıldı</p>", encoding="utf-8")
        (site / "rapor.txt").write_text("rapor", encoding="utf-8")
        with wave.open(str(site / "ses.wav"), "wb") as sound:
            sound.setparams((1, 2, 22050, 0, "NONE", ""))
            sound.writeframes((np.sin(np.arange(22050 * 3) * 2 * np.pi * 440 / 22050) * 16000).astype("<i2").tobytes())
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(site)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/index.html"
        cls.project = Project.create(root / "proje", "Deneme")
        cls.project.path("libraries/araclar.py").write_text("def topla(a, b=2, *, kat=1):\n    return (a + b) * kat\n", encoding="utf-8")
        cls.project.path("resources").mkdir(exist_ok=True)
        cls.project.path("resources/yukle.txt").write_text("x", encoding="utf-8")
        for key in ("tasitlar", "toplam_tasit"):
            cls.project.save(f"objects/web/{key}.json", {"id": key, "key": key, "engine": "web", "locator": {"kind": "css", "value": f"#{key} > li", "many": True}, "alternatives": []})
        cls.runtime = Runtime(cls.project, headless=True)
        cls.runtime.timeout = 5
        cls.addClassCleanup(cls.runtime.close)
        cls.done = set()

    def do(self, name, target="", **values):
        operation = registry()[name]
        action, params = operation.build({**operation.defaults(), **values})
        self.done.add(action)
        if target and target[0] != "@":
            target = {"engine": "web", "locator": {"kind": "css", "value": target}}
        return self.runtime.action(action, target[1:] if isinstance(target, str) else target, params)

    def refused(self, name, target="", **values):
        with self.assertRaises((AssertionFailure, AutomationError)):
            self.runtime.timeout, before = .4, self.runtime.timeout
            try:
                self.do(name, target, **values)
            finally:
                self.runtime.timeout = before

    def said(self, text):
        self.do("metni_kontrol_et", "#son", beklenen=text, karsilastirma="esit")

    def test_every_web_action_does_what_it_says(self):
        do, refused = self.do, self.refused
        do("tarayici_ac")
        do("sayfaya_git", sayfa_adresi=self.url)
        self.assertEqual((do("sayfa_adresini_oku"), do("sayfa_basligini_oku")), (self.url, "Deneme Alanı"))

        do("yaz", "#ad", deger="Ayşe")
        do("yaz", "#ad", deger=" Şen", once_temizle=False)
        self.assertEqual(do("degeri_oku", "#ad"), "Ayşe Şen")
        do("degeri_kontrol_et", "#ad", beklenen="Ayşe Şen")
        do("degeri_kontrol_et", "#ad", beklenen="Ayşe", karsilastirma="icerir")
        refused("degeri_kontrol_et", "#ad", beklenen="Ali")
        do("temizle", "#ad")
        do("odaklan", "#ad")
        do("klavyeden_yaz", metin="Can")
        do("degeri_kontrol_et", "#ad", beklenen="Can")
        do("temizle", "#ad")
        do("degeri_kontrol_et", "#ad", beklenen="")
        do("tus_gonder", "#kisa", tus="Control+D")
        self.said("Ctrl+d")
        do("odaklan", "#kisa")
        do("tusa_bas", tus="Escape")
        self.said("Escape")

        for kind, text in (("tek", "tek"), ("cift", "çift"), ("sag", "sağ")):
            do("tikla", "#dugme", tur=kind)
            self.said(text)
        self.assertTrue(do("gorunurse_tikla", "#dugme"))
        self.assertFalse(do("gorunurse_tikla", "#yok", saniye=.1))
        do("sayfayi_yenile")
        do("uzerine_gel", "#dugme")
        do("metni_kontrol_et", "#ust", beklenen="üstte")

        do("isaretle", "#onay")
        do("isareti_kontrol_et", "#onay", beklenen="isaretli")
        do("isareti_kaldir", "#onay")
        do("isareti_kontrol_et", "#onay", beklenen="bos")
        refused("isareti_kontrol_et", "#yok", beklenen="bos")
        do("sec", "#renk", secenek="Mavi")
        self.assertEqual(do("secili_degeri_oku", "#renk"), "m")
        self.assertEqual(len(do("secenekleri_oku", "#renk")), 2)
        do("secimi_kontrol_et", "#sekme", beklenen="secili")

        for state, target in (("gorunur", "#dugme"), ("etkin", "#dugme"), ("gizli", "#gizli"), ("devre_disi", "#kapali"), ("var", "#gizli"), ("yok", "#hic")):
            do("durumu_kontrol_et", target, beklenen=state)
        for state, target in (("gorunur", "#gizli"), ("etkin", "#kapali"), ("gizli", "#dugme"), ("devre_disi", "#dugme"), ("devre_disi", "#hic"), ("var", "#hic"), ("yok", "#dugme")):
            refused("durumu_kontrol_et", target, beklenen=state)
        for name, action, wanted in (("dugme", "exists", True), ("gizli", "visible", False), ("kapali", "enabled", False), ("onay", "checked", False), ("sekme", "selected", True)):
            operation = next(item for item in registry().values() if set(item.actions.values()) == {f"object.{action}"})
            self.assertEqual(do(operation.name, f"#{name}"), wanted)

        self.assertEqual((do("oznitelik_oku", "#bag", oznitelik="target"), do("adresi_oku", "#bag")), ("_blank", "ikinci.html"))
        do("ozniteligi_dogrula", "#bag", oznitelik="href", beklenen_deger="ikinci.html")
        self.assertEqual(do("css_ozelligini_oku", "#baslik", css_ozelligi="color"), "rgb(255, 0, 0)")
        do("css_ozelligini_dogrula", "#baslik", css_ozelligi="color", beklenen_deger="rgb(255, 0, 0)")
        self.assertEqual(do("rengi_oku", "#baslik"), "#FF0000")
        do("rengi_kontrol_et", "#baslik", beklenen="#FF0000")
        refused("rengi_kontrol_et", "#baslik", beklenen="#00FF00")
        self.assertEqual((do("kac_tane_oku", "@tasitlar"), do("kac_tane_oku", "@tasitlar", neyi="renkler")), (2, "1 kırmızı, 1 mavi"))
        do("tarife_tikla", "@tasitlar", yazi="Araba", renk="mavi")
        self.said("araç 2")
        refused("tarife_tikla", "@tasitlar", yazi="Araba", renk="kırmızı")
        do("grubu_kontrol_et", "@tasitlar", beklenen="tam", sayi=2)
        do("grubu_kontrol_et", "@tasitlar", beklenen="yok", yazi="Uçak")
        refused("grubu_kontrol_et", "@tasitlar", beklenen="yok", yazi="Araba")
        do("renk_sayisini_kontrol_et", "@tasitlar", beklenen="1 kırmızı, 1 mavi")
        refused("renk_sayisini_kontrol_et", "@tasitlar", beklenen="2 kırmızı")
        do("grubu_karsilastir", "@tasitlar", diger="toplam_tasit", neye_gore="yazi")
        self.assertEqual([do("ac_kapat", "#yankapak", durum=state) for state in ("acik", "kapali", "kapali", "acik")], [False, True, False, True])
        self.assertEqual((do("satir_sayisini_oku", "#tablo"), do("hucreyi_oku", "#tablo", satir=1, sutun=1)), (2, "7"))
        do("satir_sayisini_dogrula", "#tablo", beklenen_deger=2)
        do("hucre_metnini_dogrula", "#tablo", satir=1, sutun=1, beklenen_deger="7")
        do("hucre_metnini_dogrula", "#tablo", satir="armut", sutun=1, beklenen_deger="7")
        do("dosyaya_yaz", yazi="elma;5")
        do("hucre_metnini_dogrula", "#tablo", satir=1, sutun=1, beklenen_deger=7)
        refused("hucre_metnini_dogrula", "#tablo", satir=0, sutun=1, beklenen_deger="7")
        self.assertEqual(do("metni_oku", "#baslik"), "Hoş geldin")

        do("nesneyi_kaydir", "#kutu", konum="son")
        do("kaydir", "#kutu", piksel=-100)
        top = self.runtime.web.active().evaluate("[kutu.scrollTop, kutu.scrollHeight - kutu.clientHeight]")
        self.assertAlmostEqual(top[0], top[1] - 100, delta=2)
        do("sayfayi_kaydir", konum="son")
        self.assertGreater(self.runtime.web.active().evaluate("scrollY"), 1000)
        do("sayfayi_kaydir", konum="bas")
        do("fare_tekerlegini_cevir", miktar=2)
        self.runtime.web.active().wait_for_function("scrollY > 100")
        do("sayfayi_kaydir", konum="bas")
        do("satirda_tikla", "#tablo", satir="elma")
        do("gorunur_alana_kaydir", "#film")
        self.assertEqual(len(do("konumu_ve_boyutu_oku", "#film")), 4)
        do("surukle_ve_birak", "#kaynak", birakma_hedefi={"engine": "web", "locator": {"kind": "css", "value": "#hedef"}})
        do("metni_kontrol_et", "#hedef", beklenen="bırakıldı")
        do("piksel_kadar_tasi", "#tasi", yatay=50, dikey=-20)
        self.assertEqual(self.runtime.web.active().evaluate("tasi.style.transform"), "translate(50px, -20px)")
        do("ogeyi_goster", "#dugme")

        do("tikla", "#dugme", tur="orta", basili_tus="Shift")
        do("basili_tut", "#dugme", saniye=.1)
        self.said("tek")
        do("tikla", "#gec")
        do("sayfada_yazi_bekle", yazi="Geldi")
        do("sayfada_yazi_bekle", yazi="Geldi", beklenen="kaybolsun")
        refused("sayfada_yazi_bekle", yazi="Hiç gelmez")
        do("sayfayi_yenile")
        do("sayfanin_yuklenmesini_bekle")
        do("sayfanin_yuklenmesini_bekle", ne_zaman="sakin")
        do("tikla", "#gec")
        do("gorunmesini_bekle", "#gizli")
        do("ogenin_bulunmasini_bekle", "#gizli")
        do("gizlenmesini_bekle", "#gizli")
        do("kaldirilmasini_bekle", "#gizli")
        refused("gorunmesini_bekle", "#hic")

        do("dosya_yukle", "#dosya", dosya="resources/yukle.txt")
        self.assertEqual(self.runtime.web.active().evaluate("dosya.files[0].name"), "yukle.txt")
        do("dosya_indir", "#indir", dosya="resources/inen.txt")
        self.assertEqual(self.project.path("resources/inen.txt").read_text(encoding="utf-8"), "rapor")
        do("dosyayi_kontrol_et", dosya="resources/in*.txt")
        do("dosyayi_kontrol_et", dosya="resources/hic.txt", beklenen="yok")
        refused("dosyayi_kontrol_et", dosya="resources/hic.txt")
        do("sayfayi_pdf_olarak_kaydet", dosya="resources/sayfa.pdf")
        self.assertEqual(self.project.path("resources/sayfa.pdf").read_bytes()[:4], b"%PDF")
        self.assertIn("Hoş geldin", do("pdf_yazisini_oku", dosya="resources/sayfa.pdf"))
        do("pdfte_yazi_var_mi", dosya="resources/say*.pdf", beklenen="Hoş geldin")
        refused("pdfte_yazi_var_mi", dosya="resources/sayfa.pdf", beklenen="Bulunamaz")
        do("gorseli_kaydet", "#baslik", dosya="images/baslik.png")
        do("gorseli_karsilastir", "#baslik", referans="images/baslik.png")
        refused("gorseli_karsilastir", "#dugme", referans="images/baslik.png")
        do("sayfanin_goruntusunu_al", dosya_yolu="images/sayfa.png")
        do("gorselleri_karsilastir", referans_dosyasi="images/sayfa.png", karsilastirilan_deger="images/sayfa.png")
        do("ekran_goruntusunu_karsilastir", referans_dosyasi="images/sayfa.png", karsilastirilan_deger="images/sayfa.png")
        refused("ekran_goruntusunu_karsilastir", referans_dosyasi="images/sayfa.png", karsilastirilan_deger="images/baslik.png")

        do("tarayici_iletisim_kutusunu_yonet", uyari_davranisi="accept", metin="Zeynep")
        self.assertEqual(do("uyari_kutusunun_yazisini_oku"), "")
        do("tikla", "#sor")
        self.said("Zeynep")
        self.assertEqual(do("uyari_kutusunun_yazisini_oku"), "Adın?")
        do("uyari_kutusunu_kontrol_et", beklenen="Adın")
        refused("uyari_kutusunu_kontrol_et", beklenen="Soyadın")
        do("sayfada_yaziyi_kontrol_et", beklenen="Zeynep")
        do("sayfada_yaziyi_kontrol_et", beklenen="Bulunamaz", sonuc="yok")
        refused("sayfada_yaziyi_kontrol_et", beklenen="Bulunamaz")
        do("sayfa_adresini_dogrula", beklenen_deger=self.url)
        do("sayfa_adresini_dogrula", beklenen_deger="index", karsilastirma="icerir")
        do("sayfa_basligini_dogrula", beklenen_deger="Deneme Alanı")
        do("sayfa_basligini_dogrula", beklenen_deger="Alanı", karsilastirma="icerir")
        do("api_istegi_gonder", adres=self.url)
        do("api_yanitini_kontrol_et", adres=self.url, beklenen="</html>")
        refused("api_yanitini_kontrol_et", adres=self.url + "x")
        do("sunucu_yanitini_dogrula", sayfa_adresi=self.url)
        do("sunucu_yanitini_dogrula", sayfa_adresi=self.url + "x", beklenen_deger=404)
        refused("sunucu_yanitini_dogrula", sayfa_adresi=self.url + "x")

        do("tarayici_depolamasini_yonet", islem="write", anahtar="tema", deger="koyu")
        self.assertEqual(do("tarayici_depolamasini_yonet", islem="read", anahtar="tema"), "koyu")
        refused("tarayici_depolamasini_yonet", islem="write", deger="koyu")
        do("tarayici_depolamasini_yonet", islem="clear")
        self.assertEqual(do("tarayici_depolamasini_yonet", islem="read"), {})
        self.runtime.web.active().evaluate("document.cookie='a=1'")
        self.assertEqual(len(do("tarayici_depolamasini_yonet", depolama_alani="cookies")), 1)
        do("cerezleri_temizle")
        self.assertEqual(do("tarayici_depolamasini_yonet", depolama_alani="cookies"), [])
        do("tarayici_gorunumunu_boyutlandir", genislik=900, yukseklik=700)
        self.assertEqual(self.runtime.web.active().evaluate("[innerWidth, innerHeight]"), [900, 700])
        do("sayfayi_yakinlastir", yuzde=150)
        do("sayfayi_yakinlastir", yuzde=100)
        do("tarayici_penceresini_ayarla", durum="maximized")

        do("yeni_sekmede_ac", "#bag")
        do("sayfada_yaziyi_kontrol_et", beklenen="İkinci sayfa açıldı")
        self.assertEqual(len(do("sekmeleri_yonet")), 2)
        do("sekmeleri_yonet", islem="switch", sekme_sirasi=0)
        do("sayfa_basligini_dogrula", beklenen_deger="Deneme Alanı")
        do("sekmeye_gec", sekme="last")
        do("sekmeyi_kapat")
        do("yeni_sekme_ac", sayfa_adresi=self.url.replace("index", "ikinci"))
        do("sayfanin_acilmasini_bekle", adres=self.url, sekme=0)
        do("sayfanin_acilmasini_bekle", adres="ikinci", acilmazsa="hata")
        do("sayfa_basligini_dogrula", beklenen_deger="İkinci")
        do("diger_sekmeleri_kapat")
        self.assertEqual(len(do("sekmeleri_yonet")), 1)
        refused("sayfanin_acilmasini_bekle", adres="odeme", acilmazsa="hata")
        do("sayfaya_git", sayfa_adresi=self.url)
        do("sayfaya_git", sayfa_adresi=self.url.replace("index", "ikinci"))
        do("onceki_sayfaya_don")
        do("sonraki_sayfaya_git")
        do("sayfa_basligini_dogrula", beklenen_deger="İkinci")
        do("onceki_sayfaya_don")

        do("oynat", "#film")
        self.assertFalse(do("oynatma_durumunu_oku", "#film")["paused"])
        do("ses_duzeyini_ayarla", "#film", yuzde=60)
        do("sesi_kontrol_et", "#film", beklenen="caliyor")
        for action in ("object.media_signal", "audio.web_signal"):
            operation = next(item for item in registry().values() if set(item.actions.values()) == {action})
            self.assertTrue(do(operation.name, "#film")["active"])
        do("duraklat", "#film")
        do("sesi_kontrol_et", "#film", beklenen="sessiz")
        refused("sesi_kontrol_et", "#film", beklenen="caliyor")
        do("sureye_git", "#film", saniye=1)
        self.assertAlmostEqual(do("oynatma_durumunu_oku", "#film")["time"], 1, delta=.1)

        self.assertTrue(do("gorunuyorsa", "#dugme"))
        self.assertTrue(do("sayfada_yazi_varsa", yazi="Hoş geldin"))
        self.done.add("flow.first")
        choices = [{"target": {"engine": "web", "locator": {"kind": "css", "value": "#yok"}}}, {"text": "Hoş geldin"}]
        self.assertEqual(self.runtime.action("flow.first", params={"seconds": 1, "options": choices}), choices)
        with self.assertRaises(AutomationError):
            self.runtime.action("flow.first", params={"seconds": 0, "options": choices[:1], "missed": True})
        do("tarayiciyi_kapat")
        self.assertIsNone(self.runtime.web.context)

        self.logic()
        missing = {action for action in ACTIONS if not action.startswith(("windows.", "vision.")) and action not in self.done}
        self.assertEqual(missing, {"flow.shared", "assert.window_exists", "assert.image", "assert.similarity", "assert.ocr", "assert.color", "audio.signal", "assert.audio"})

    def logic(self):
        do, refused = self.do, self.refused
        self.assertTrue(do("deger_uyuyorsa", deger="1.249 TL", karsilastirma="buyuk", beklenen="1000"))
        self.assertTrue(do("deger_uyuyorsa", deger="", karsilastirma="bos"))
        self.assertFalse(do("degisken_varsa", degisken="kupon"))
        self.assertTrue(do("degisken_varsa", degisken="${kupon}", beklenen="yok"))
        self.runtime.variables["kupon"] = "X1"
        self.assertTrue(do("degisken_varsa", degisken="kupon"))
        self.runtime.variables["kupon"] = ""
        self.assertFalse(do("degisken_varsa", degisken="kupon"))
        self.assertTrue(do("degilse"))
        self.project.path("resources/liste.csv").write_text("ad;adet\nelma;5\narmut;7\n", encoding="utf-8")
        self.assertEqual([row["adet"] for row in do("dosyadaki_her_satir_icin", dosya="resources/liste.csv")], ["5", "7"])
        self.assertEqual(list(do("listedeki_her_deger_icin", degerler="a, b")), ["a", "b"])
        self.assertEqual(len(list(do("tekrarla", kac_kez=3))), 3)
        self.assertEqual(do("yazinin_bir_bolumunu_al", yazi="Toplam: 1.249,50 TL"), 1249.5)
        self.assertEqual(do("yazinin_bir_bolumunu_al", yazi="Hoş geldin Ayşe", alinacak="sonrasi", isaret="hoş geldin"), "Ayşe")
        refused("yazinin_bir_bolumunu_al", yazi="Hoş geldin")
        self.assertEqual(do("hesapla", sol="1.249,50 TL", isaret="carp", sag="2"), 2499)
        self.assertEqual(len(do("deger_uret", tur="yazi", uzunluk=8)), 8)
        do("degisken_ata", degisken_adi="adet", deger="5")
        do("islem_gunlugune_yaz", mesaj="Adet ${adet}")
        do("degerlerin_esitligini_dogrula", beklenen_deger=5, karsilastirilan_deger="${adet}")
        refused("degerlerin_esitligini_dogrula", beklenen_deger=6, karsilastirilan_deger="${adet}")
        do("sayi_araligini_dogrula", en_az=1, en_cok=9, karsilastirilan_deger="${adet}")
        refused("sayi_araligini_dogrula", en_az=6, en_cok=9, karsilastirilan_deger="${adet}")
        do("bekle", sure=.05)
        self.assertEqual(do("kutuphane_islevini_calistir", "@araclar.topla", sirali_argumanlar=[3], adli_argumanlar={"kat": 2}), 10)


if __name__ == "__main__":
    unittest.main()
