from automation.actions import ACTIONS
from app.language import tr

ACTION_NAMES = {
    "web.open": "Tarayıcı aç", "web.close": "Tarayıcıyı kapat", "web.navigate": "Sayfaya git",
    "web.recorded_page": "Kayıtlı sayfaya geç", "web.scroll_to": "Sayfayı kaydır",
    "web.wait_load": "Sayfanın yüklenmesini bekle", "web.wait_text": "Sayfada yazı bekle", "web.type": "Klavyeden yaz", "web.wheel": "Fare tekerleğini çevir",
    "web.dialog_text": "Uyarı kutusunun yazısını oku", "web.pdf": "Sayfayı PDF olarak kaydet", "windows.type_text": "Açık pencereye yaz",
    "assert.dialog": "Uyarı kutusunun yazısını doğrula", "assert.file": "Dosyanın bulunduğunu doğrula", "assert.pdf_text": "PDF’te yazı olduğunu doğrula",
    "web.tab": "Sekmeleri yönet", "web.history": "Sayfa geçmişinde gezin",
    "web.viewport": "Tarayıcı görünümünü boyutlandır", "web.zoom": "Sayfayı yakınlaştır",
    "web.dialog": "Tarayıcı iletişim kutusunu yönet", "web.storage": "Tarayıcı depolamasını yönet",
    "web.screenshot": "Sayfanın görüntüsünü al", "web.url": "Sayfa adresini oku",
    "web.title": "Sayfa başlığını oku", "web.window": "Tarayıcı penceresini ayarla", "web.press": "Klavye tuşuna bas",
    "assert.url_contains": "Sayfa adresinin bir bölümünü doğrula", "assert.title_contains": "Sayfa başlığının bir bölümünü doğrula",
    "assert.page_text": "Sayfada yazının göründüğünü doğrula", "assert.page_text_absent": "Sayfada yazının görünmediğini doğrula",
    "windows.launch": "Windows uygulamasını aç", "windows.window": "Pencereyi yönet",
    "windows.keyboard": "Klavye kısayolu gönder", "windows.clipboard": "Panoyu oku veya düzenle",
    "windows.mouse": "Fare işlemi yap",
    "audio.signal": "Windows sesini ölç", "audio.web_signal": "Web medyasının sesini ölç",
    "vision.color": "Ekran rengini oku", "vision.video_find": "Videoda görsel bul",
    "vision.find": "Ekranda görsel bul", "vision.find_all": "Tüm görsel eşleşmelerini bul",
    "vision.screenshot": "Ekranın veya bir bölgenin görüntüsünü al", "vision.ocr": "Ekrandaki yazıyı oku",
    "vision.find_text": "Ekranda yazı bul", "vision.wait_text": "Ekranda yazı görünmesini bekle", "vision.click_text": "Ekrandaki yazıya tıkla",
    "vision.compare": "Görselleri karşılaştır", "library.call": "Kütüphane işlevini çalıştır",
    "flow.if_visible": "Nesne görünüyorsa", "flow.if_text": "Sayfada yazı varsa", "flow.if_value": "Değer uyuyorsa", "flow.if_variable": "Değişken varsa", "flow.else": "Değilse (Else)",
    "flow.shared": "Adım setini çalıştır", "flow.first": "İlk uygun alternatifi yap (Switch)", "flow.each_row": "Dosyadaki her satır için (For Each)", "flow.each_value": "Listedeki her değer için (For Each)", "flow.repeat": "Tekrarla (For)",
    "runtime.set": "Değişken ata", "data.part": "Yazının bir bölümünü al", "data.calculate": "Hesapla", "data.make": "Değer üret", "data.pdf_text": "PDF yazısını oku", "data.request": "API isteği gönder", "runtime.log": "İşlem günlüğüne yaz", "data.line": "Dosyaya satır ekle",
    "runtime.wait": "Bekle", "comment": "Not ekle",
    "assert.equal": "Değerlerin eşitliğini doğrula", "assert.text": "Öğe metnini doğrula",
    "assert.text_contains": "Metnin bir bölümünü doğrula", "assert.visible": "Öğenin göründüğünü doğrula",
    "assert.hidden": "Öğenin gizlendiğini doğrula", "assert.enabled": "Öğenin etkin olduğunu doğrula",
    "assert.disabled": "Öğenin devre dışı olduğunu doğrula", "assert.value": "Öğenin değerini doğrula",
    "assert.exists": "Öğenin bulunduğunu doğrula", "assert.not_exists": "Öğenin bulunmadığını doğrula",
    "assert.checked": "İşaretli durumunu doğrula", "assert.selected": "Seçili durumunu doğrula",
    "assert.audio": "Windows sesini doğrula", "assert.web_audio": "Web medyasının sesini doğrula",
    "assert.color": "Ekran rengini doğrula", "assert.css": "CSS özelliğini doğrula",
    "assert.image": "Görselin bulunduğunu doğrula", "assert.title": "Sayfa başlığını doğrula",
    "assert.url": "Sayfa adresini doğrula", "assert.value_contains": "Değerin bir bölümünü doğrula",
    "assert.object_color": "Nesnenin rengini doğrula", "assert.object_image": "Nesnenin görüntüsünü karşılaştır",
    "assert.attribute": "Özniteliği doğrula", "assert.range": "Sayı aralığını doğrula",
    "assert.table_rows": "Satır sayısını doğrula", "assert.table_cell": "Hücre metnini doğrula",
    "assert.window_exists": "Pencerenin açık olduğunu doğrula", "assert.similarity": "Görsel benzerliğini doğrula",
    "assert.ocr": "Ekrandaki yazıyı doğrula", "assert.screenshot": "Ekran görüntüsünü karşılaştır",
    "assert.list": "Var mı, kaç tane kontrol et", "assert.list_colors": "Renklere göre sayısını kontrol et", "assert.list_same": "Başka bir grupla karşılaştır",
    "assert.response": "Sunucu yanıtını doğrula", "assert.request": "API yanıtını doğrula",
}

OBJECT_OPERATIONS = {
    "click": "Tıkla", "click_if_visible": "Görünürse tıkla", "double_click": "Çift tıkla", "right_click": "Sağ tıkla", "middle_click": "Orta tuşla tıkla", "hold": "Basılı tut", "open_tab": "Yeni sekmede aç",
    "hover": "Üzerine gel", "focus": "Odakla", "write": "Metin yaz", "append": "Metin ekle",
    "clear": "Alanı temizle", "press": "Tuşa bas", "read_text": "Metni oku",
    "read_value": "Değeri oku", "read_attribute": "Öznitelik oku", "read_css": "CSS özelliğini oku",
    "bounds": "Konumu ve boyutu oku", "check": "İşaretle", "uncheck": "İşareti kaldır",
    "select": "Seçeneği seç", "options": "Seçenekleri listele", "scroll": "Kaydır",
    "scroll_into_view": "Görünür alana kaydır", "drag": "Sürükle ve bırak",
    "scroll_element_to": "Nesneyi kaydır",
    "drag_by": "Piksel kadar taşı", "upload": "Dosya yükle", "download": "Dosya indir",
    "screenshot": "Öğenin görüntüsünü al", "exists": "Varlığını kontrol et",
    "visible": "Görünürlüğü kontrol et", "enabled": "Etkinliğini kontrol et",
    "checked": "İşaretli mi kontrol et", "selected": "Seçili mi kontrol et",
    "wait_exists": "Öğenin bulunmasını bekle", "wait_visible": "Görünmesini bekle",
    "wait_hidden": "Gizlenmesini bekle", "wait_detached": "Kaldırılmasını bekle",
    "highlight": "Öğeyi göster", "row_count": "Satır sayısını oku", "cell": "Hücreyi oku", "click_row": "Tablo satırında tıkla", "set_open": "Aç veya kapat", "list_click": "Tarife uyana tıkla", "list_count": "Kaç tane olduğunu oku",
    "media_play": "Oynat", "media_pause": "Duraklat", "media_state": "Oynatma durumunu oku",
    "media_signal": "Ses sinyalini ölç", "media_seek": "Süreye git", "media_volume": "Ses düzeyini ayarla",
    "read_color": "Rengi oku",
}

SHOWN = {
    "assert.color": "Ekran rengini kontrol et", "assert.audio": "Windows sesini kontrol et", "assert.equal": "İki değer eşit mi",
    "assert.range": "Sayı aralıkta mı", "assert.window_exists": "Pencere açık mı", "assert.image": "Ekranda görsel var mı",
    "assert.similarity": "Görselin benzerliğini kontrol et", "assert.ocr": "Ekrandaki yazıyı kontrol et", "assert.screenshot": "Ekran görüntüsünü karşılaştır",
    "assert.response": "Sunucu yanıtını kontrol et", "assert.request": "API yanıtını kontrol et", "assert.pdf_text": "PDF’te yazı var mı", "assert.attribute": "HTML özelliğini kontrol et", "assert.css": "CSS özelliğini kontrol et",
    "assert.table_rows": "Satır sayısını kontrol et", "assert.table_cell": "Hücredeki yazıyı kontrol et", "object.read_attribute": "HTML özelliğini oku",
    "object.exists": "Var mı, sonucu oku", "object.visible": "Görünür mü, sonucu oku", "object.enabled": "Etkin mi, sonucu oku",
    "object.checked": "İşaretli mi, sonucu oku", "object.selected": "Seçili mi, sonucu oku",
    "object.wait_exists": "Sayfaya eklenmesini bekle", "object.wait_hidden": "Kaybolmasını bekle", "object.wait_detached": "Sayfadan kaldırılmasını bekle",
    "object.highlight": "Çerçeveyle göster", "object.screenshot": "Nesnenin görüntüsünü al", "object.scroll": "Nesnenin içini kaydır", "object.scroll_into_view": "Görünene kadar kaydır",
    "object.scroll_element_to": "Nesnenin içinde bir yere kaydır", "object.drag_by": "Tutup taşı (piksel)",
    "web.dialog": "Uyarı kutusuna ne yanıt verilsin", "web.storage": "Site verilerini yönet", "web.viewport": "Sayfa boyutunu ayarla",
    "windows.window": "Pencereyi yönet", "windows.mouse": "Fareyle tıkla, sürükle", "windows.clipboard": "Panoyu oku veya yaz",
}

FIELD_NAMES = {
    "how": "Ne alınsın?", "mark": "Hangi yazı?", "end": "Nereye kadar?", "sign": "İşlem", "kind": "Ne üretilsin?", "length": "Kaç karakter?", "days": "Kaç gün sonra? (0 bugün, -1 dün)", "form": "Yazılışı",
    "exact": "Pencere adı eşleşmesi", "to_x": "Bırakılacak yatay", "to_y": "Bırakılacak dikey", "amount": "Miktar",
    "similarity": "En az benzerlik (%)", "any_size": "Farklı boyutlarda ara", "must_change": "Tıkladıktan sonra sayfa değişmeli", "held": "Basılı tutulacak tuş", "at": "Nesnenin neresine?", "keep": "Sayfa zaten açıksa", "must_open": "Bu sürede açılmazsa", "calm": "Ne zaman tamam sayılsın?", "visible": "Görünür olsun", "present": "Yazı olsun", "left": "Karşılaştırılacak değer", "compare": "Karşılaştırma", "right": "Beklenen",
    "method": "Yöntem", "body": "Gönderilecek veri", "field": "Yanıttaki alan", "headers": "Başlıklar", "status": "Beklenen yanıt kodu",
    "shared": "Adım setleri", "file": "Veri dosyası", "values": "Değerler", "count": "Kaç kez", "on_error": "Bir turda hata olursa", "on_none": "Hiçbiri yapılamazsa", "lasting": "En az kaç saniye sürsün?", "sound": "Hangi ses?", "since": "Ne zamandan beri?", "caption": "Yalnız üzerinde şu yazı varken",
    "variable": "Değişken", "url": "Sayfa adresi", "value": "Değer", "expected": "Beklenen değer",
    "actual": "Karşılaştırılan değer", "browser": "Tarayıcı", "endpoint": "CDP adresi",
    "profile": "Tarayıcı profili", "offline": "Çevrimdışı", "operation": "İşlem",
    "fallback": "Yedek", "text": "Metin", "by": "Seçim ölçütü", "destination": "Bırakma hedefi",
    "until_next": "Sonraki nesne görünürse beklemeyi bitir", "until": "Görünmesi beklenen nesne",
    "row": "Satır", "column": "Sütun", "part": "Satırda neye?", "note": "Sonuçta neye bakacaksın?", "seconds": "Süre (sn)", "threshold": "Sinyal eşiği",
    "process": "Süreç adı veya PID", "minimum": "En az", "maximum": "En çok",
    "region": "Ekran bölgesi", "source": "Video dosyası veya kamera",
    "frames": "Ardışık kare", "movement": "Kare başına hareket (piksel)",
    "stride": "Kare adımı", "path": "Dosya yolu", "message": "Mesaj",
    "soft": "Hata olsa da devam et", "keys": "Tuşlar", "tolerance": "Tolerans",
    "reference": "Referans dosyası", "executable": "Uygulama dosyası",
    "name": "Değişken adı", "args": "Sıralı argümanlar", "kwargs": "Adlı argümanlar",
    "width": "Genişlik", "height": "Yükseklik", "lang": "Dil",
    "index": "Sekme sırası", "point": "Konum (x, y)", "direction": "Yön", "percent": "Yüzde",
    "state": "Pencere durumu", "policy": "Uyarı davranışı", "open": "Açık olsun", "color": "Renk", "which": "Hangisi", "absent": "Bulunamazsa", "area": "Depolama alanı", "key": "Anahtar", "x": "Yatay", "y": "Dikey",
    "full_page": "Tüm sayfa", "match": "Sekme adı veya adresi", "follow": "Kendiliğinden açılmasını bekle",
}

STATUS_NAMES = {
    "PASS": "Başarılı", "FAIL": "Başarısız", "ERROR": "Hata", "BLOCKED": "Engellendi",
    "SKIP": "Atlandı", "NOT_RUN": "Çalışmadı", "CANCELLED": "Durduruldu", "DISABLED": "Kapalı",
    "RUNNING": "Çalışıyor", "PAUSED": "Duraklatıldı",
}


def action_name(key):
    if key.startswith("object."):
        return OBJECT_OPERATIONS.get(key.split(".", 1)[1], ACTIONS[key].label if key in ACTIONS else key)
    return ACTION_NAMES.get(key, ACTIONS[key].label if key in ACTIONS else key)


def action_label(key):
    return tr(SHOWN.get(key) or action_name(key))


def span(seconds):
    whole = round(seconds)
    return tr("{} dk {} sn", *divmod(whole, 60)) if whole >= 60 else tr("{} sn", whole)


def status_label(key):
    return tr(STATUS_NAMES.get(key, key))


def field_label(key, action=""):
    return tr(field_name(key, action))


def field_name(key, action=""):
    if key == "value":
        return {
            "object.write": "Yazılacak metin", "object.append": "Eklenecek metin",
            "object.select": "Seçilecek seçenek", "object.press": "Tuş",
            "object.read_css": "CSS özelliği", "assert.css": "CSS özelliği",
            "object.read_attribute": "Öznitelik", "assert.attribute": "Öznitelik",
            "object.upload": "Yüklenecek dosya", "object.download": "Kaydedilecek dosya",
            "object.read_color": "Renk alanı", "assert.object_color": "Renk alanı",
            "object.screenshot": "Görüntü dosyası", "object.scroll": "Piksel",
        }.get(action, FIELD_NAMES["value"])
    if (action, key) in {("assert.object_image", "minimum"), ("assert.object_color", "minimum"), ("assert.color", "minimum"), ("object.media_volume", "percent"), ("object.media_seek", "seconds")}:
        return {"minimum": "En az benzerlik (%)", "percent": "Ses düzeyi (%)", "seconds": "Saniye"}[key]
    return FIELD_NAMES.get(key, key.replace("_", " ").capitalize())
