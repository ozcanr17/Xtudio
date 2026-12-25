# Xtudio — Devir notu

## 1. Amaç ve mevcut durum

Xtudio, Windows x64 üzerinde çalışan Türkçe bir otomasyon IDE’si. Öncelik web akışı. Kullanıcı bir sayfa açar, nesneleri tarar veya tıklayarak seçer, katalogda düzenler ve bu nesnelerle test yazar ya da kendi hareketlerini kaydeder. Windows UI Automation, görsel eşleştirme, renk ve ses ölçümü de mevcut.

**Son doğrulanan paket** [`0.4.3 Windows x64 Portable`](../dist/RPA-Studio-X-0.4.3-Windows-x64.zip). ZIP temiz bir klasöre çıkarıldı, `start.bat --demo --smoke` ve demo paketi geçti.

- **Yeni arayüz** `docs/tasarim` tasarımı `yeni-arayuz` dalında uygulandı ve henüz paketlenmedi. Ekranlar **Nesneler**, **Kayıt**, **Testler** ve tek **Ayarlar** penceresidir. Kullanım [kılavuzda](WORKFLOW.md), değişiklikler [CHANGELOG](../CHANGELOG.md) içinde.
- **Uçtan uca kanıt** [`tests/test_end_to_end.py`](../tests/test_end_to_end.py) sayfa açma, tarama, kayıt, adım düzenleme, taslak oynatma, teste aktarma ve çalıştırmayı arayüzden ve internetsiz yürütür.

**Son canlı kanıt** Sağ ekranda Chrome ile Amazon Türkiye’de `usb c kablo` araması ve Belkin `B0F3JSB8PX` bağlantısı kaydedildi. Sonuç ve ürün adreslerine doğrudan giden adımlar çıkarıldı, tıklamanın zaman aşımı 16 saniye yapıldı ve ürün başlığı doğrulaması eklendi. Düzenlenen test **11/11 PASS**. Proje yeniden açıldığında üç sayfada **285 nesne** korundu. Kapalı ana sayfa yeniden açılarak arama alanında gösterme, yazma ve temizleme doğrulandı. [Test projesi](../dist/qa/Amazon-Turkiye-Kayit-4/project.json) · [HTML raporu](../dist/qa/Amazon-Turkiye-Kayit-4/reports/5cc734fc4600465b94fd0efbdadab560.html) · [Test geçmişi](TEST_REPORT.md)

## 2. Mimari ve kritik dosyalar

| Alan | Giriş noktası ve sorumluluk |
| --- | --- |
| Masaüstü kabuğu | [`main.py`](../main.py) → [`app/ui/studio.py`](../app/ui/studio.py). PySide6 Qt Widgets. [`frame.py`](../app/ui/frame.py) özel pencere çerçevesi, [`theme.py`](../app/ui/theme.py) tema ve yazı tipleri, [`buttons.py`](../app/ui/buttons.py) düğme çizimi, [`browser_preferences.py`](../app/ui/browser_preferences.py) ayarlar penceresi. |
| Nesneler ve tarama | [`app/ui/inspector.py`](../app/ui/inspector.py) arayüzü, [`catalog_tree.py`](../app/ui/catalog_tree.py) sürükle-bırak, [`app/web_catalog.py`](../app/web_catalog.py) kimlik, gruplama ve takma adlar. [`app/inspector_backend.py`](../app/inspector_backend.py) ayrı süreçte tarayıcı ve UIA oturumlarını yönetir. GUI ile stdin/stdout üzerinden satır bazlı JSON kullanır. |
| Web hedefleme | [`automation/inspection.py`](../automation/inspection.py) sayfa, iframe ve kayıt yaşam döngüsü, [`web_inspector.js`](../automation/web_inspector.js) DOM taraması ve olay yakalama, [`web.py`](../automation/web.py) Playwright, seçici çözümleme, gezinme ve işlemler. [`cookie_notices.js`](../automation/cookie_notices.js) desteklenen ret kontrollerini tanır. |
| Kayıt ve test editörü | [`app/web_recording.py`](../app/web_recording.py) olayları adımlara ve Python çıktısına çevirir. [`recording.py`](../app/ui/recording.py) taslak, [`case_editor.py`](../app/ui/case_editor.py) test ekranı, [`step_panel.py`](../app/ui/step_panel.py) adım paneli, [`code_editor.py`](../app/ui/code_editor.py) kod görünümü. |
| Çalıştırma ve depolama | [`app/project.py`](../app/project.py) proje biçimi, kararlı kimlikler ve dosya işlemleri. `configuration/web_catalog.json` tarama kataloğunu, `objects/web/` testte kullanılabilen web nesnelerini saklar. [`automation/actions.py`](../automation/actions.py) eylem şeması, [`capabilities.py`](../automation/capabilities.py) türe göre işlemler. GUI ayrı süreçte `python -m automation` çağırır. [`runner.py`](../automation/runner.py), [`runtime.py`](../automation/runtime.py) ve [`reporting.py`](../automation/reporting.py) yürütme ve raporlamayı sağlar. |
| Yerel motorlar ve doğrulama | [`windows.py`](../automation/windows.py) UIA, [`vision.py`](../automation/vision.py) ekran ve hareketli görüntü eşleştirme, [`audio.py`](../automation/audio.py) ses sinyali. [`examples/demo_web_app`](../examples/demo_web_app/) çevrimdışı fixture, [`tests/`](../tests/) regresyonlar, [`scripts/package_portable.py`](../scripts/package_portable.py) dağıtım. |

## 3. Korunacak kararlar

- **Web öncelikli masaüstü, özgün tasarım.** Özel pencere çerçevesi, tek koyu tema ve seçilebilir yazı tipi korunur ([tasarım dili](DESIGN.md)). Object Studio, yerleşim ve keşfedilebilirlik için referanstır. Son tasarım isteği Xtudio’e özgü tema ve bileşen dili öngörür.
- **UI, proje biçimi ve çalışma motoru ayrıdır.** GUI ve CLI aynı adım sözleşmesini kullanır. Yürütme ve etkileşimli tarama farklı süreçlerdedir. Tasarım değişiklikleri proje ve motor davranışını korumalıdır.
- **Kimlik ve hedef doğrulaması önceliklidir.** Mevcut proje JSON’larıyla uyum, UTF-8, göreli proje yolları ve kararlı kimlikler korunur. İşlem anında hedef yeniden çözülür. Belirsiz eşleşme durdurulur, konumsal alternatif için kaydedilen DOM bilgileri doğrulanır. Yan etkili adımlarda yeniden deneme açıkça etkinleştirilir.
- **Tarama kullanıcı komutuyla, yürütme izole oturumla.** Kurulu Chrome veya Edge kullanılır. Başlatıcı ve test çalıştırıcısı bağımlılık yüklemez. CDP bağlantısı yerel uç noktayla sınırlıdır. Tarayıcı istemlerini kapatma geçici Studio profillerine, otomatik çerez reddi tanınan ret kontrollerine uygulanır.
- **Referans projeler salt okunur.** Object Studio ve önceki motorlar tasarım referansı olarak incelendi. Eski eşleştirici kaynak kodu lisans metadatası uyuşmazlığı nedeniyle bu dağıtıma alınmadı. [Yeniden kullanım kararları](REUSE_ANALYSIS.md) · [Depo talimatları](../AGENTS.md)

## 4. Bilinen hatalar, kısıtlar ve ortam

- **Ham kayıt ve gezinme.** Tıklamanın açtığı sayfa geçişi `follow` ile işaretlenir ve önce tıklamanın sonucunu bekler. Yeni davranış yerel örnek sitede doğrulandı, canlı sitelerde yeniden denenmedi. Amazon PASS kanıtı eski sürüme ve yardımcı gezinmeleri çıkarılmış senaryoya ait.
- **DOM ve tarayıcı istemleri.** Kapalı Shadow DOM ile canvas içeriği için görsel hedef gerekir. Amazon canlı oturumunda çerez paneli görünmedi. Tanınan işaretçide otomatik ret ve bu tıklamanın kayda girmemesi yerel fixture ile doğrulandı. Bağlanılan dış tarayıcı, kendi yerel profil ayarlarını kullanır.
- **Windows, ses ve görüntü.** UIA kapsamı sağlayıcıya ve yetki seviyesine bağlı. Yerel kayıt ağırlıklı olarak işaretçi etkileşimini yakalar. HTML ses ölçümü yakalanabilir medya öğesi gerektirir. Web Audio, korumalı akış veya cihaz bulunmaması ayrı ele alınır. Hareket, gürültü ve sıkıştırma yerel videoda test edildi. Fiziksel kamera, Windows 10 temiz kurulum ve farklı cihazlarda karma DPI doğrulaması eksik.
- **Ortam.** Doğrulanan ortam Windows 11 x64, Python 3.13.14, PySide6 Essentials 6.10.3 ve Playwright 1.66.1. Tam liste [`requirements-lock.txt`](../requirements-lock.txt). Geliştirmede `setup_dev.bat` bağımlılıkları `.dev/` içine hazırlar. `start.bat` normal giriş, `doctor.bat --interactive` donanım ve tarayıcı tanılaması, `RPA_TESSERACT` isteğe bağlı OCR yoludur. Görünür kontrollerde sağ ekran kullanılır. [Dağıtım notları](OFFLINE_DEPLOYMENT.md)
- **Kaynak devri.** Kaynaklar yerel git deposunda, çalışma dalı `yeni-arayuz`. Uzak depo yok. `dist/`, `.dev/` ve raporlar depoya girmez, ayrıca aktarılmalıdır.

## 5. İlk üç aksiyon ve doğrulama

1. **Devralma tabanını doğrula.** Proje kökünde sürümü ve kaynakları kontrol et. Bağımlılıklar eksikse `setup_dev.bat` çalıştır. Bu devir hazırlanırken aşağıdaki başsız regresyonda testler geçti, etkileşimli ekran isteyen üç test atlandı.

   ```powershell
   $env:QT_QPA_PLATFORM = 'offscreen'
   $env:RPA_STUDIO_TEST_HEADLESS = '1'
   py -3.13 -X utf8 -X faulthandler -m unittest discover -s tests -v
   ```

2. **Yeni arayüzü paketle ve dene.** `scripts/package_portable.py` ile temiz bir klasöre paket al, `start.bat --demo --smoke` ile aç ve sağ ekranda kısa bir kabul turu yap.

3. **Ham kayıt ve gerçek kullanıcı gezinmesini karşılaştır.** Çevrimdışı fixture ile sayfa geçişi, bağlantı tıklaması, zaman aşımı, kapalı sayfanın yeniden açılması ve çerez reddinin kayıttan ayrı kalmasını kontrol et. Sonra sağ ekranda Amazon projesinin kaydını tekrar al. Ham ve düzenlenmiş senaryoyu ayrı değerlendir. Başarı ölçütü, ürün başlığının sonuç bağlantısına tıklanarak doğrulanması ve önceki sayfaların katalogda kalmasıdır.

   ```powershell
   # Önce başsız kayıt ve katalog regresyonu
   py -3.13 -X utf8 -m unittest discover -s tests -p test_web_catalog_recording.py -v

   # Ardından görünür Chrome ile kaydedilmiş ve düzenlenmiş Amazon testi
   Remove-Item Env:QT_QPA_PLATFORM, Env:RPA_STUDIO_TEST_HEADLESS -ErrorAction SilentlyContinue
   $env:RPA_STUDIO_TEST_RIGHT_MONITOR = '1'
   $env:RPA_STUDIO_HIGHLIGHT = '1'
   $env:RPA_STUDIO_WEB_QUIET_PROMPTS = '1'
   $env:RPA_STUDIO_WEB_DECLINE_COOKIE_NOTICES = '1'
   py -3.13 -X utf8 -m automation run --project 'dist/qa/Amazon-Turkiye-Kayit-4' --test-case 'test_cases/Amazon_Türkiye_ürün_arama_ve_açma.json'
   ```
