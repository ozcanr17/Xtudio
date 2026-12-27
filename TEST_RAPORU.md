# Xtudio denetim raporu

Dal: `audit/release-ready`. Başlangıç: `eb62128`, sürüm 0.5.0. Bu rapor her aşamada tamamlanır.

| Aşama | Durum |
|---|---|
| 1. Keşif ve envanter | Tamamlandı, 27 Aralık 2026 |
| 2. Kod incelemesi | Onay bekliyor |
| 3. İşlem testleri | Başlamadı |
| 4. Uygulama testleri | Başlamadı |
| 5. Arayüz ve eksik yetenekler | Başlamadı |
| 6. Düzeltmeler | Başlamadı |
| 7. Temizlik | Başlamadı |
| 8. Dağıtıma hazırlık | Başlamadı |

**Kararlar:** Paket kurulumsuz klasör ve ZIP olarak kalır, Nuitka'ya geçilmez. Hedef yalnız Windows 10 ve 11. Tip ipucu eklenmez. Uygulama işte kullanılacak, satılmayacak.

# Aşama 1: Keşif ve envanter

## Özet

- Bütün takım kapsam ölçümüyle çalıştı: **367 test, 0 hata, 4 atlanan**. Satır ve dal kapsamı **%81**.
- Kapsam dengesiz. Web tarafı iyi denenmiş, **Windows uygulamaları %23, ses %20, kamera %17**.
- 144 eylemin **22'si testlerde motor üzerinden hiç çalışmıyor**, **87'sinin hata durumu hiç denenmemiş**. İki yönü de denenen 35 eylem var.
- "Sürekli yeni bir takılma" hissini en iyi bu açıklıyor: olumlu yol çalışıyor, beklenmeyen durum ilk kez kullanıcının önünde deneniyor.
- Bu aşamada kaynak kod değişmedi.

## Mimari

```
main.py            uygulama             python -m automation     komut satırı
   |                                        |
app/ui             ekranlar             automation/runner        testi yürütür, olay ve rapor üretir
app/browser        tarama ve kayıt      automation/runtime       eylemi doğru motora verir
app/projects       proje dosyaları      web | windows | vision | screen_text | audio
```

| Katman | Görev | Ana dosyalar |
|---|---|---|
| Arayüz | Nesneler, Kayıt, Testler, Görseller, Koşum, Ayarlar | `app/ui/shell/studio.py`, `app/ui/steps`, `app/ui/editors`, `app/ui/pages` |
| Proje | JSON dosyaları, sonuçlar, zamanlama, görseller | `app/projects/project.py`, `run_history.py`, `schedules.py` |
| Tarama ve kayıt | Sayfayı okur, tıklamaları adıma çevirir | `app/browser/inspector_backend.py`, `web_catalog.py`, `web_recording.py` |
| İşlem kataloğu | Eylemler, alanlar, adlar, açıklamalar | `automation/actions.py`, `operations.py`, `meanings.py` |
| Çalıştırma | Adımlar, koşullar, değişkenler, rapor | `automation/runner.py`, `runtime.py`, `flow.py`, `reporting.py` |
| Motorlar | Tarayıcı, Windows, görsel, yazı okuma, ses | `automation/web.py`, `windows.py`, `vision.py`, `screen_text.py`, `audio.py` |

- **Süreçler:** Test ve nesne tarama ayrı süreçlerde çalışır, `QProcess` ile yönetilir. Bir test çökerse uygulama açık kalır.
- **Windows bağımlılığı:** Pencere, ses, ekran yazısı ve zamanlama yalnız Windows'ta çalışır.
- **Dışa aktarma:** Sonuçlar HTML, ZIP, CSV, JUnit XML ve JSON olarak verilir (`app/ui/pages/results_page.py`).
- **Paket:** `scripts/package_portable.py` Python'u, bağımlılıkları, Chromium'u ve Tesseract'ı aynı klasöre koyar.

## İşlemler

144 eylem arayüzde ve kodda 149 işlem olarak görünür. Hepsinin arayüzde bir yolu ve bir açıklaması var. Ne yaptığı, alanları, sonucu, beklenen hata davranışı ve yeri: [işlem envanteri](docs/denetim/ISLEM_ENVANTERI.md).

**Testlerde motor üzerinden hiç çalışmayan 22 eylem:**

| Alan | Eylemler |
|---|---|
| Windows (7) | `windows.launch`, `window`, `keyboard`, `type_text`, `clipboard`, `mouse`, `assert.window_exists` |
| Görsel ve renk (8) | `vision.find`, `find_all`, `screenshot`, `color`, `video_find`, `assert.image`, `assert.similarity`, `assert.color` |
| Ekran yazısı (5) | `vision.ocr`, `find_text`, `click_text`, `wait_text`, `assert.ocr` |
| Bilgisayar sesi (2) | `audio.signal`, `assert.audio` |

Görsel ve yazı okuma motorlarını doğrudan deneyen testler var (`tests/test_engines.py`, `tests/test_images.py`). Eksik olan, bir test adımından motora giden bütün yol. Örnek projede bu eylemlerin çoğu 27 Aralık'ta çalıştı, ama otomatik testlerde yoklar.

## Risk bölgeleri

| Dosya | Değiştiği commit | Kapsam | Neden riskli |
|---|---|---|---|
| `automation/runtime.py` | 23 | %78 | Her eylem buradan geçer |
| `automation/web.py` | 18 | %80 | `perform` tek başına 201 satır |
| `app/ui/shell/studio.py` | 18 (taşınmadan önce 15) | %77 | 1615 satır, bütün ekranları bağlar |
| `automation/vision.py` | 13 | %76 | Eşik ve ölçek kararları |
| `app/ui/objects/inspector.py` | 11 (taşınmadan önce 10) | %78 | `received` 182 satır |
| `app/browser/inspector_backend.py` | 10 | %70 | `process` 189 satır |
| `automation/windows.py` | 7 | %23 | Neredeyse hiç otomatik denenmiyor |
| `automation/audio.py`, `cameras.py` | 1, 1 | %20, %17 | Donanıma bağlı, denenmiyor |
| `app/doctor.py` | 4 | %0 | Tanılama aracı. Paket denemesinde çalışıyor, testi yok |

`automation/runner.py` 22 commit'te değişmiş ama kapsamı %89. `automation/hush.py` %0 görünüyor; ayrı süreçte çalışıp kapatıldığı için ölçüm eksik olabilir.

## Bulgular

Önem dereceleri ilk değerlendirmedir. Kritik bulgu yok.

| No | Önem | Yer | Sorun | Tetikleme ve kök neden | Öneri |
|---|---|---|---|---|---|
| A1-1 | Yüksek | 22 eylem | Adımdan motora giden yol otomatik denenmiyor | Bu testler ekran, fare veya ses ister, gizli koşuda atlanıyor | Yapay ekran, pencere ve ses kaynağıyla gizli koşuda dene |
| A1-2 | Yüksek | 87 eylem | Hata durumunun testi yok | Testler çoğunlukla olumlu yolu izliyor | 3. aşamada her eyleme olumsuz ve sınır denemesi |
| A1-3 | Orta | `app/ui/shell/studio.py:532`, `tests/test_feedback.py:164` | Testler gerçek hata günlüğüne yazıyor | Her koşu bir sahte hata ekliyor. 87 kaydın 68'i böyle oluşmuş, ölçüm koşuları 2 tane daha ekledi. Günlük klasörü testte ayrılmıyor | Testler kendi klasörüne yazsın |
| A1-4 | Orta | `app/ui/shell/studio.py:528` | Günlük sınırsız büyüyor, seviyesi yok, uygulamadan açılamıyor | Yalnız beklenmeyen hata düz dosyaya ekleniyor. Test ve tarama süreçlerinin hataları buraya gelmiyor | Dönen, seviyeli ortak günlük ve klasörü açan düğme |
| A1-5 | Orta | `automation/runtime.py:424` | Sunucu yanıtı kontrolü tek kez soruyor | Diğer kontroller süre boyunca yineler, bu yinelemez. Site bir an yanıt vermezse test hemen düşer | Aynı bekleme düzenine alınsın |
| A1-6 | Orta | `app/ui/objects/inspector.py:1150` | Kapanış arayüzü en çok 7,5 saniye dondurabilir | Tarama süreci yanıt vermezse arayüz beklemede kalıyor | Pencere hemen gizlensin, süreç arkada kapansın |
| A1-7 | Orta | Depo | CI, lint ve kapsam ölçümü yok | Hata ancak elle çalıştırınca görülüyor | 8. aşamada GitHub Actions |
| A1-8 | Orta | 46 yer | Geniş hata yakalama, bir bölümü sessiz | `runner.py` 7, `runtime.py` 6, `web.py` 5, `trail.py` 5 | 2. aşamada tek tek incelenecek |
| A1-9 | Düşük | `tests/test_image_links.py:140` | Atlanan test sayısı koşudan koşuya 3 ile 4 arasında değişiyor | Test pencerenin öne gelmesine bağlı | Odaktan bağımsız yazılsın |
| A1-10 | Düşük | 10 dosya | 12 kullanılmayan import | Taşıma ve bölme sonrası kalmış | 7. aşamada temizlensin |
| A1-11 | Düşük | `automation/*` | Motor `app` paketine, `app` da motora bağlı | Dil ve proje okuma `app` içinde duruyor | Şimdilik kalsın, rapora not |

**Kapanmış bulgu:** Günlükteki 19 gerçek kayıt, menü açılırken çıkan `'Combo' object is not callable` hatası. İlki 26 Aralık 14:36, sonuncusu 18:04. Düzeltilmiş; `tests/test_qt_names.py` aynı türün geri gelmesini engelliyor.

**Yanlış alarm:** `app/ui/shell/studio.py:1424` için araç döngü değişkeni uyarısı verdi. İşlev aynı turda çağrıldığı için sorun yok.

## 5. aşamaya aktarılan eksik yetenekler

- Excel dosyasıyla veri odaklı test (`automation/flow.py`, `load_rows` yalnız CSV, JSON ve TXT okuyor).
- PDF dosyasındaki yazıyı okuma. Şu an yalnız sayfa PDF olarak kaydediliyor.
- API isteği: yöntem, başlık, gövde ve yanıt içeriği. Şu an yalnız yanıt kodu kontrol ediliyor.
- Birden çok testi aynı anda çalıştırma.
- 26 işlem Nesneler panelinde yalnız **Diğer** altında duruyor. Bulunabilirliği denenecek.

## Ajan planı

| Aşama | Kim | İş |
|---|---|---|
| 2 | Kod incelemecisi | `automation`, güvenlik ve paket. Yalnız okur |
| 2 | Koordinatör | `app/ui`, `app/projects`, `app/browser` |
| 2 | Test ajanı | Kritik ve Yüksek bulguları bağımsız olarak yeniden üretir |
| 3, 4 | Test ajanı | Eylem ve uygulama testleri, `tests/` altında |
| 5 | UX ve ürün ajanı | Yedi iş akışı, ekran görüntüleri, rakip karşılaştırması |
| 6, 7, 8 | Düzeltme ajanı | Yalnız onaylanan maddeler, her kök neden ayrı commit |

2. aşamada incelemeye en riskli dosyalardan başlanır: `runtime.py`, `web.py`, `windows.py`, `vision.py`, `runner.py`, `inspector_backend.py`, `studio.py`.

## Doğrulanamayanlar

- Fareyi ve gerçek masaüstünü kullanan 3 test (`tests/test_windows.py`) bu aşamada çalıştırılmadı. `windows.py` kapsamı onlarla daha yüksek çıkar.
- "Testlerde" sayıları motorun `Runtime.action` girişini ölçer. Motoru doğrudan çağıran testler bu sayıya girmez.
- Envanterdeki "Hata olursa" sütunu koddan okunan beklentidir. Her biri 3. aşamada denenerek doğrulanacak.
