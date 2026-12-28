# Xtudio denetim raporu

Dal: `audit/release-ready`. Başlangıç: `eb62128`, sürüm 0.5.0. Bu rapor her aşamada tamamlanır.

| Aşama | Durum |
|---|---|
| 1. Keşif ve envanter | Tamamlandı, 27 Aralık 2026 |
| 2. Kod incelemesi | Tamamlandı, 27 Aralık 2026 |
| 3. İşlem testleri | Tamamlandı, 27 Aralık 2026 |
| 4. Uygulama testleri ve düzeltmeler | Tamamlandı, 27 Aralık 2026 |
| 5. Arayüz ve eksik yetenekler | Tamamlandı, 28 Aralık 2026 |
| 6. Düzeltmeler | Tamamlandı, 28 Aralık 2026 |
| 7. Temizlik | Tamamlandı, 28 Aralık 2026 |
| 8. Dağıtıma hazırlık | Tamamlandı, sürüm 0.7.0 |

**Kısa sonuç:** [Teslim özeti](#teslim-özeti), [işlem sonuçları](#işlem-sonuçları), [sürüm kontrol listesi](#sürüm-kontrol-listesi), [kalan riskler ve sana kalanlar](#kalan-riskler-ve-sana-kalanlar).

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

# Aşama 2: Kod incelemesi

## Özet

- Motor, proje, tarama ve arayüz kodu okundu, şüpheli yerler küçük denemelerle sınandı. Okunmayan küçük bölümler en sonda yazıyor. **Kaynak kod değişmedi.**
- **61 bulgu** var: 3 Kritik, 23 Yüksek, 30 Orta, 5 Düşük. Bunlar **12 kök nedende** toplanıyor.
- En önemli sonuç: Xtudio bazı durumlarda **bozuk bir siteye "Geçti" diyor** (kök neden 1 ve 2). Bu, çökmeden daha tehlikeli, çünkü fark edilmiyor.
- İkinci sonuç: parola alanına yazılan değer bazı durumlarda rapora açık yazılıyor (kök neden 3).
- "Sürekli yeni bir takılma" hissinin üç ana kaynağı: tek bozuk dosyanın bütün projeyi durdurması (7), geçici durumun hemen hata sayılması (6) ve hiç denenmemiş arayüz yolları (9).
- **Düzeltmeden önce bilmen gereken:** 1 ve 2 düzelince bugün "Geçti" diyen bazı testlerin kalmaya başlayacak. Bu, testlerin bozulduğu değil, var olan sorunların görünür olduğu anlamına gelir.

**Önem ölçütü:** Kritik: yanlış "Geçti" veya gizli bilgi sızıntısı, sıradan kullanımda. Yüksek: veri veya sonuç kaybı, işi durduran hata. Orta: yanıltan veya yavaşlatan sorun. Düşük: görünüm ve ender durum.

**Doğrulama sütunu:** *Çift*: iki ayrı incelemeci kendi denemesiyle üretti. *Tek*: bir denemede üretildi. *Okundu*: yalnız koddan görüldü, denenmedi.

## Bulgular, kök nedene göre

### 1. Denetim adımları da "adım başarılı olsun" yardımından geçiyor

Tıklama gibi işlemler için yazılan kolaylıklar (nesnenin sayfasını kendi açma, bulunamayanı geçme) kontrollerde de çalışıyor. Kontrolün işi yardım etmek değil, durumu olduğu gibi söylemek.

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-1 | **Kritik** | Kontrol, nesnenin kayıtlı sayfasını kendisi açıyor. "Sepete git" düğmesi hiçbir şey yapmasa da sepetteki nesnenin kontrolü geçiyor, uyarı yok. Tersi de var: girişten sonra "giriş düğmesi kaybolmalı" kontrolü giriş sayfasına geri dönüp kalıyor. | `automation/runtime.py:224` | Kontrol ve bekleme adımları sayfa açmasın. Beklenen sayfa açık değilse "beklenen sayfa X, açık sayfa Y" desin. | Çift |
| A2-2 | Yüksek | Koşul denetlenirken tarayıcı kapanırsa "koşul sağlanmadı" sayılıyor ve test geçiyor. | `automation/runtime.py:278` | Yalnız "bulunamadı" ve "süre doldu" koşulun sağlanmaması sayılsın, kalanı hata olsun. | Çift |
| A2-3 | Yüksek | "Kaybolana kadar bekle" ve "görünmüyorsa" yalnız ilk seçiciye bakıyor. Nesne yedek seçiciyle hâlâ görünürken "kayboldu" deniyor. | `automation/web.py:1520` | Bütün seçiciler yok olunca kaybolmuş sayılsın. | Çift |
| A2-4 | Yüksek | Veri dosyasında yalnız başlık satırı varsa test sessizce atlanıyor, set "Geçti" oluyor. | `automation/runner.py:699` | Test "veri dosyasında satır yok" diye hata versin. | Çift |
| A2-5 | Orta | Dosya kontrolü, adında `[ ]` geçen dosyayı göremiyor: dosya varken "dosya yok" geçiyor. | `automation/runtime.py:396` | Önce adı olduğu gibi ara, yalnız `*` ve `?` varsa desen say. | Çift |
| A2-6 | Orta | "Sayfa değişmeli" kontrolü hazırlanamazsa değişmiş sayılıyor. | `automation/trail.py:74` | Hazırlanamadığını uyarı olarak yaz. | Okundu |

### 2. Benzerlik ölçütü yanlış soruyu yanıtlıyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-7 | **Kritik** | Ekran görüntüsü ve nesne görüntüsü karşılaştırması bütün noktaların ortalamasını alıyor. Boş zemin baskın olduğu için fark görünmüyor. Giriş formu ile "500 Sunucu hatası" sayfası **%99,6**, "1.250 TL" ile "9.990 TL" **%99** benzer çıktı. Eşik %95 olduğundan ikisi de geçiyor. | `automation/runtime.py:517`, `automation/vision.py:100` | Yalnız içerik olan bölümler ölçülsün, en kötü bölüm belirleyici olsun. Kayıtlı eşikler için geçiş notu gerekir. | Çift |
| A2-8 | Yüksek | Görsel aramada parlaklık ve karşıtlık yok sayılıyor. Çok soluk, neredeyse görünmeyen düğme normal görseliyle **%100** eşleşti. | `automation/vision.py:174, 231, 284` | Bulunan alanın renk ve karşıtlığı da puana girsin. | Çift, üretilmiş görsellerle |
| A2-9 | Orta | Benzerlik kontrolü, ekranda biraz benzeyen ikinci bir düğme varsa "birden çok eşleşme" diye hata veriyor. | `automation/runtime.py:405` | Bu işlemde en iyi eşleşme alınsın. | Tek |

### 3. Neyin gizli olduğu nesnenin adından tahmin ediliyor

Tarama parola alanını "gizli" diye işaretliyor, ama test çalışırken bu işarete bakılmıyor. Üç ayrı yerde üç farklı sözcük listesi var.

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-10 | **Kritik** | Parola alanına yazma **başarısız olursa** değer JSON, HTML, CSV ve XML raporlarına açık yazılıyor. Alanın değeri veya bir çerez okununca da rapora giriyor. Başarılı yazma tek başına sızdırmıyor. | `automation/runtime.py:33, 157, 607`, `automation/objects.py:27` | Gizli işaretli nesnenin ve çerezlerin değeri her zaman maskelensin. Tek sözcük listesi kullanılsın. | Çift |
| A2-11 | Yüksek | Projeyi ZIP olarak dışa aktarınca gizli değerlerin durduğu `variables/environments/local.json` da pakete giriyor. | `app/projects/project.py:417` | Varsayılanda çıkar, içermesi istenirse açıkça sor. | Çift |

### 4. Sonuç yalnız en sonda ve tek parça yazılıyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-12 | Yüksek | Uzun bir adım sürerken Durdur'a basınca koşu 6,5 saniyede bitmezse süreç kapatılıyor ve **bütün rapor kayboluyor**, biten testler dahil. Denememde durma 34 saniye sürdü. | `app/ui/shell/run_control.py:210`, `studio.py:140` | Rapor her testten sonra yazılsın. Uzun beklemeler kısa dilimlere bölünsün. | Çift |
| A2-13 | Yüksek | Tek bir sıra dışı değer (sonsuz sayı, yarım emoji) raporun hiç yazılamamasına yol açıyor. | `automation/reporting.py:39` | Değerler yazmadan önce temizlensin, her biçim ayrı ayrı yazılsın. | Çift |
| A2-14 | Yüksek | 10 saniyeden uzun süren indirme iptal ediliyor, aynı adla inen üç dosyadan biri kalıyor. İkisinde de uyarı yok, test geçiyor. | `automation/web.py:559, 612` | Kaybolan indirme uyarı veya hata olsun, süre ayarlanabilsin, adlar önceden ayrılsın. | Çift |
| A2-15 | Orta | 1000'den çok adım sonucu olan testte fazlası raporda yok; kalan adım görünmeyebiliyor. | `automation/runtime.py:167` | Hatalı adımlar her zaman kalsın. | Tek |
| A2-16 | Orta | Setteki bir veri dosyası eksikse hiçbir test çalışmıyor, bitiş adımları da atlanıyor. | `automation/runner.py:699` | Veri test başına okunsun, bitiş adımları her durumda çalışsın. | Tek |
| A2-17 | Orta | Koşum saklama sınırı seçiliyse, gözle bakılmayı bekleyen görüntüleri olan koşu da siliniyor. | `app/projects/run_history.py:69` | Bekleyen koşu silinmesin. | Tek |

### 5. Süre sınırı ve Durdur, uzun bir çağrının içine ulaşmıyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-18 | Yüksek | Donmuş bir sayfada adım süresi, test süresi ve Durdur çalışmıyor. 3 saniyelik adım 32 saniye sonra hâlâ sürüyordu. Zamanlı koşuda saatlerce kalabilir. | `automation/web.py:1170` ve süresiz diğer çağrılar | Süre dolunca tarayıcıyı kapatan bir bekçi. Zamanlı koşulara toplam süre sınırı. | Çift |
| A2-19 | Yüksek | Taslak durdurulunca ekranda "Taslak durduruldu" yazıyor ama bekleyen adım iptal edilmiyor. Durdurduktan **5 saniye sonra düğmeye basıldı**. Normal koşuda bu sorun yok. | `app/ui/pages/recording.py:684` | Durdurma, tarayıcıya iptal olarak iletilsin. | Çift |
| A2-20 | Yüksek | Teste süre sınırı koymak her adımın süresini de o değere çıkarıyor. Asıl neden ("nesne bulunamadı") yerine "test süresi aşıldı" görünüyor. | `automation/runner.py:337` | Adım kendi süresini kullansın, kalan test süresiyle sınırlansın. | Çift |
| A2-21 | Orta | Windows yazı okuyucusu takılırsa koşu bekliyor; bir kez hata verirse o dil koşu boyunca kapanıyor. | `automation/screen_text.py:89, 102` | Süre sınırı ve yeniden deneme. | Okundu |
| A2-22 | Orta | "Ekranda ara" uzun sürerse iptal edilemiyor, sonuç o sırada açılan başka kayda düşebilir. | `app/ui/pages/images_page.py:734` | İptal düğmesi, sonucu isteyen kayda bağlama. | Okundu |

### 6. Değerler ve geçici durumlar girişte karşılanmıyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-23 | Yüksek | "0,125" değeri **125** okunuyor, "0,125 küçüktür 1" yanlış çıkıyor. "3 5 adet" de 35 oluyor. | `automation/flow.py:12, 138` | Sıfırla başlayan sayı binlik sayılmasın, boşluk yalnız üçlü gruplarda silinsin. | Çift |
| A2-24 | Yüksek | Hesaplanan sayı yazıyla karşılaştırılınca "Beklenen: 5. Bulunan: 5." diye kalıyor. CSV'den gelen süre, yakınlaştırma ve boyut `TypeError` veriyor. | `automation/runtime.py:453, 571` | Değerler alan türüne göre tek yerde dönüştürülsün. | Çift |
| A2-25 | Yüksek | Dosyaya satır ekleme, son satırı bitmemiş CSV'de iki satırı birleştiriyor; eski Türkçe kodlamalı dosyayı bozuyor. | `automation/values.py:75` | Eklemeden önce kodlama ve satır sonu denetlensin. | Çift |
| A2-26 | Yüksek | Sayfa art arda yönlenirken yapılan yazı kontrolü rastgele hata veriyor: **14 denemenin 9'u**. Tek yönlenmede sorun yok. | `automation/web.py:1170, 1320` | Yönlenme sırasındaki hata "henüz değil" sayılsın, süre dolana kadar yinelensin. | Çift |
| A2-27 | Orta | Kısa süre iki kopyası görünen nesnede durum kontrolü beklemeden hata veriyor, tıklama ise geçiyor. | `automation/web.py:1502` | Kontrol süre dolana kadar yinelensin. | Tek |
| A2-28 | Orta | CSV'de eksik hücre alana "None" diye yazılıyor ve adım geçiyor. | `automation/runtime.py:206` | Eksik hücre boş sayılsın. | Çift |
| A2-29 | Orta | Adında boşluk olan sütun (`${data.Kullanıcı Adı}`) olduğu gibi yazılıyor. | `automation/runtime.py:30` | Boşluklu ad desteklensin, çözülemeyen `${…}` hata versin. | Tek |
| A2-30 | Orta | Setin başlangıç adımlarında oluşan değişken testlere geçmiyor. Döngü, aynı adlı proje değişkenini siliyor. | `automation/runner.py:558, 592`, `runtime.py:292` | Başlangıç değişkenleri taşınsın, döngü eski değeri geri koysun. | Tek |

### 7. Proje dosyaları "ya hepsi ya hiçbiri" okunuyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-31 | Yüksek | Tek bir bozuk dosya (test, set, görsel, nesne) bütün projeyi durduruyor: sağlam testler de çalışmıyor, proje açılışı yarıda kesiliyor. | `app/projects/project.py:46, 159, 165` | Bozuk dosya atlanıp adıyla gösterilsin, kalanı çalışsın. | Çift |
| A2-32 | Yüksek | `.studio/schedules.json` bozuksa uyarı yok, liste boş görünüyor ve zamanlı koşular sessizce hiç çalışmıyor. Yeni plan kaydedilince eskilerin hepsi siliniyor. | `app/projects/schedules.py:12, 25` | Okunamayan dosya yedeklensin ve söylensin, üzerine yazılmasın. | Çift |
| A2-33 | Orta | Bozuk nesne kataloğunda yalnız İngilizce bir durum satırı çıkıyor, yeni taranan nesneler sessizce kaydedilmiyor. | `app/ui/objects/inspector.py:347` | Açık uyarı ve onarma seçeneği. | Tek |
| A2-34 | Orta | Zamanlı koşu, taşınmış veya silinmiş projede hiçbir iz bırakmadan bitiyor. | `app/scheduled.py:41` | Nedeni günlüğe ve sonraki açılışa yazılsın. | Tek |

### 8. Aynı dosyaya iki yerden yazılabiliyor, üzerine sormadan yazılıyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-35 | Yüksek | Açık bir test dışarıdan değişirse (ikinci pencere, git, OneDrive) uyarı çıkmıyor, otomatik kayıt dışarıdaki değişikliği siliyor. | `app/ui/shell/studio.py:125`, `editors/case_editor.py:548` | Kaydetmeden önce dosyanın değişip değişmediğine bakılsın, değiştiyse sorulsun. | Çift |
| A2-36 | Yüksek | Katalog menüsündeki "Dosyadan aç…" var olan bütün nesneleri sormadan değiştiriyor, geri alınamıyor. | `app/ui/objects/catalog_editing.py:303` | Önce sor, geri alınabilir yap. | Çift |
| A2-37 | Yüksek | Yeni Python testi, aynı adlı var olan `.py` dosyasını eziyor. Python testi silinince de `.py` dosyası geride kalıyor. | `app/projects/project.py:206` | Boş bir ad seçilsin, silme ikisini de kapsasın. | Çift |
| A2-38 | Yüksek | "Dosyayı taşı" Python testinin yalnız tanımını taşıyor, `.py` dosyası eski yerinde kalıyor. Eski yerde aynı adla yeni test açılınca taşınan testin kodu siliniyor ve test boş kodla **"Geçti"** diyor. | `app/projects/project.py:309` | İki dosya birlikte taşınsın. | Çift |
| A2-39 | Orta | Dosyayı başka bir program kısa süre açık tutarsa kaydetme tek denemede başarısız oluyor. Değişiklik bellekte duruyor ama otomatik kayıt yeniden denemiyor. | `app/projects/project.py:59` | Kısa aralıklarla birkaç kez denensin. | Çift |
| A2-40 | Orta | Aynı projede iki Xtudio penceresi açıksa aynı zamanlı plan iki kez başlıyor, taslaklar birbirini eziyor. | `main.py` | İkinci açılış var olan pencereyi öne getirsin veya plan için kilit kullanılsın. | Tek |

### 9. Az kullanılan arayüz yolları hiç denenmemiş

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-41 | Yüksek | "Adımı düzenle" penceresinde değişiklik yapıp Esc'e veya dışarı basınca çıkan soruda "Kaydet" denirse hata oluşuyor, değişiklik kayboluyor. "Yeni proje" penceresinde aynı yol hiçbir şey oluşturmadan kapanıyor. | `app/ui/components/sheet.py:106` | Pencere, kaydetme düğmesiyle aynı yolu kullansın. | Çift |
| A2-42 | Yüksek | Nesnedeki "Kullanan testler" menüsü testi açmıyor, hata veriyor. Ardından Görseller ekranı testleri listeliyor ve oradaki silme işlevi testi gerçekten siliyor. | `app/ui/objects/catalog_editing.py:167` | Testi düzenleyicide açsın. | Çift |
| A2-43 | Orta | Açık bir set, sonradan oluşturulan testleri listelemiyor. | `app/ui/editors/suite_editor.py:65` | Liste her açılışta yenilensin. | Tek |
| A2-44 | Orta | Windows zamanlayıcısı 30 saniye yanıt vermezse hata yakalanmıyor, plan ekranı kilitli kalıyor. | `app/ui/editors/schedule_editor.py:404`, `windows_tasks.py:65` | Ayrı iş parçacığında çalışsın, süre aşımı açıklansın. | Tek |
| A2-45 | Orta | Başlangıç ve bitiş adımlarındaki koşul ve döngüler yok sayılıyor. | `automation/runner.py:521` | Aynı yürütme yolunu kullansın. | Okundu |

### 10. Arayüz, aynı dosyaları tekrar tekrar okuyor

Her adım ve her sekme için bütün katalog diskten yeniden okunuyor. Dosya değişmedikçe bellekten okumak çoğunu çözer.

| No | Önem | Sorun ve ölçüm | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-46 | Orta | "Projeyi doğrula" örnek projede arayüzü **5 ile 10 saniye** arasında donduruyor (18.753 dosya okuması). Katalog bir kez okununca aynı iş 0,12 saniye sürdü. | `app/projects/project.py:172, 371` | Katalog bir kez okunsun. | Çift |
| A2-47 | Orta | Ayarları kaydetmek, hiçbir şey değişmese de açık sekme sayısıyla uzuyor: 8 sekmede 5 sn, 16'da 9-10 sn. Geri al ve nesne düzenleme de 16 sekmede 2,5 sn. | `app/ui/shell/studio.py:661` | Görünüm değişmediyse yeniden çizme, görünmeyen sekmeleri ertele. | Çift |
| A2-48 | Orta | Listeden teste tıklamak her seferinde yeni sekme açıyor ama sekme çubuğu gizli. Sekmelerin biriktiği görülmüyor, yavaşlık bu yüzden sıradan kullanımda da oluşuyor. | `app/ui/shell/studio.py:1038` | Değişmemiş sekme yerine yenisi açılsın. | Çift |
| A2-49 | Orta | Koşumlar biriktikçe proje yavaşlıyor: 200 koşumda açılış 1,6 ile 2,8 sn, her otomatik kayıt 0,85 sn. Saklama sınırı varsayılanda yok. | `app/ui/shell/studio.py:887`, `app/browser/browser_session.py:33` | Yalnız değişen koşum okunsun, makul bir varsayılan sınır konsun. | Çift |
| A2-50 | Orta | Test sürerken her sonuçta bütün adım tablosu yeniden kuruluyor: 500 adımda 50 sonuç 2,6 sn. | `app/ui/steps/test_steps.py:341` | Yalnız değişen satır güncellensin. | Tek |
| A2-51 | Orta | Testin kendisi de yavaşlıyor: 10 okuma adımı 4 nesneyle 0,8 sn, 704 nesneyle 9 sn. | `app/projects/project.py:165` | Aynı çözüm. | Tek |

### 11. Türkçe harf karşılaştırması ve hata dili tek yerde değil

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-52 | Orta | Aramalarda "iptal" yazınca "İptal işlemi", "ışık" yazınca "IŞIK testi" çıkmıyor. Sıralamada Ç ve Ö sona düşüyor. | 10'dan çok arama yeri, örneğin `workspace.py:397`, `images_page.py:484` | Uygulamada zaten var olan `folded` her yerde kullanılsın. | Tek |
| A2-53 | Orta | Aynı neden test sırasında da var: "internet seçenekleri" penceresi ve "istanbul" sekmesi bulunmuyor. | `automation/windows.py:44`, `web.py:919, 1048` | Aynı çözüm. | Tek |
| A2-54 | Orta | Bazı hatalar ham veya İngilizce çıkıyor: geçersiz test ayarı, çok uzun ad, yönlenen sayfa, ondalık virgül. Zamanlayıcı hatasında Türkçe harfler bozuk. | `case_editor.py:552`, `project.py:190`, `windows_tasks.py:65`, motorun çeşitli yerleri | Bütün hatalar tek açıklama katmanından geçsin. | Tek |
| A2-55 | Düşük | Rapor CSV'si Excel'de Türkçe harfleri bozuk gösterebilir. | `automation/reporting.py:41` | Kodlama işareti ve noktalı virgül. | Tek, Excel'de denenmedi |
| A2-56 | Düşük | Adı "Image 1" olan web nesnesinde "görsel ekranda değildi" diye kesin ve yanlış neden yazılıyor. | `automation/diagnosis.py:142` | Nesnenin türüne bakılsın. | Tek |

### 12. Küçük ve bağımsız sorunlar

| No | Önem | Sorun ve tetikleme | Yer | Öneri | Doğrulama |
|---|---|---|---|---|---|
| A2-57 | Orta | Fare işlemlerinde Windows'un "yapılamadı" yanıtı denetlenmiyor. Kilitli ekranda veya yönetici penceresinde tıklama boşa gidip geçebilir. | `automation/windows.py:378` | Yanıt ve imlecin yeri denetlensin. | Okundu |
| A2-58 | Orta | Arama sırasında kaybolan Windows nesnesi yinelenmeden ham hata veriyor. | `automation/windows.py:424` | Süre dolana kadar yinelensin. | Okundu |
| A2-59 | Düşük | Kodda ender bir karakter (U+2028, form feed) varsa nesne adını değiştirmek Python dosyasını bozuyor. | `app/projects/references.py:54` | Satırlar kod çözümleyiciyle aynı biçimde bölünsün. | Tek |
| A2-60 | Düşük | Python testinde `sys.exit(0)` hata sayılıyor, `sys.exit(1)` olan adım geçti görünüyor. | `automation/runner.py:463` | Çıkış kodu doğru yorumlansın. | Tek |
| A2-61 | Düşük | Proje yolunda gizli bir değer geçerse koşu bitişinde rapor bulunamıyor. | `automation/runner.py:190` | Yol maskelenmesin. | Tek |

## Hata yakalama incelemesi

1. aşamada sayılan geniş yakalamaların motor, başlatma ve paket tarafındakiler tek tek okundu. Arayüz tarafındakiler ilgili bulguların içinde.

- **Üçü gerçek hatayı gizliyor:** `runtime.py:278` (A2-2), `web.py:572` (A2-14), `trail.py:78` (A2-6).
- **İkisi kısmen yanlış:** `runner.py:506` (A2-60), `runner.py:717` (A2-16).
- **Biri küçük:** `doctor.py:59`, Windows erişim hatasını gösteriyor ama hata saymıyor.
- Diğerleri yerinde: ya yeniden bildiriyor ya kaydediyor ya da isteğe bağlı bilgi topluyor.

## Sağlam bulunanlar

- **Durdurma:** Normal test koşusunda Durdur'dan sonra bekleyen tıklama yapılmıyor.
- **Bellek:** 10 testi 6 kez açıp kapatmak ve 30 yenileme sonunda artış yok.
- **Rastgele kullanım:** Örnek projenin kopyasında 12 denemede yaklaşık 3.100 rastgele işlem yapıldı. Çıkan tek yakalanmamış hata A2-41.
- **Uzun testler:** 500 adımlı testte ekleme, taşıma ve silme 65 milisaniyenin altında.
- **Güvenlik:** Tarayıcı köprüsü yalnız bu bilgisayardan erişilebiliyor, proje dışına yazma engelli, dış programlar kabuk üzerinden çalıştırılmıyor.
- **Kayıt:** Parola alanları kayda değersiz giriyor.

## Doğrulanamayanlar

- Gerçek fare, klavye, pencere, ses, kamera ve ekran yazısı bu aşamada denenmedi. 3. aşamanın konusu.
- A2-8 yalnız üretilmiş görsellerle denendi, gerçek uygulama ekranında değil.
- Kilitli oturum, yönetici penceresi ve farklı ölçekli ekranlar denenmedi.
- Paket bu aşamada yeniden üretilmedi. Uzun yol, salt okunur klasör ve şirket vekil sunucusu 8. aşamada denenecek.
- Gerçek bir Windows zamanlanmış görevi oluşturulmadı. Donmuş koşunun sonraki planları engellediği yalnız koddan görüldü.
- Küçük arayüz bileşenlerinin ve yardım sayfasının bir bölümü satır satır okunmadı, rastgele kullanım denemesiyle geçildi.
- Edge, görünür tarayıcı ve açık tarayıcıya bağlanma bu aşamada denenmedi.

## Önerilen düzeltme sırası

1. **Yanlış "Geçti" ve gizli bilgi:** kök neden 1, 2, 3.
2. **Kaybolan iş ve sonuç:** kök neden 4, 7, 8 ve A2-41.
3. **Beklenmedik takılmalar:** kök neden 5, 6, 9.
4. **Hız:** kök neden 10. Kataloğu bellekte tutmak çoğunu tek başına kapatıyor.
5. **Dil ve küçük sorunlar:** kök neden 11, 12.

Hangilerinin düzeltileceğine 6. aşamada karar verilir.

# Aşama 3: İşlem testleri

## Özet

- 144 eylemin hepsi olumlu, olumsuz ve sınır durumuyla denendi: **605 deneme, 5 turda 3.025 çalıştırma**. Tek istisna `web.dialog_text`: yalnız okuduğu için olumsuz durumu yok.
- **Tutarsız çıkan deneme yok.** 542 deneme beşte beş geçti. 63 deneme beş turda da bilinen bir hatayı yakaladı.
- **13 yeni bulgu** var: 4 Yüksek, 5 Orta, 4 Düşük. En önemlileri testin yanlış sonuç vermesine yol açıyor (A3-1, A3-2, A3-3).
- Aşama 1'de hiç çalışmayan 22 eylemin hepsi artık deneniyor. Fare, klavye, pano, ekran görüntüsü ve ses aygıtı taklitle; tarayıcı, Windows pencereleri ve yazı okuma gerçeğiyle.
- Kaynak kod değişmedi. Bütün takım yeniden çalıştı: 370 test, 0 hata, 3 atlanan; yeni denemeler de ayrıca sıradan komutla geçti.

## İşlem test tablosu

| Alan | Eylem | Deneme | Beşte beş geçen | Bilinen hataya takılan | Takılan eylem |
|---|---|---|---|---|---|
| Tarayıcı ve sayfa | 22 | 74 | 63 | 11 | 8 |
| Nesne | 50 | 224 | 202 | 22 | 14 |
| Kontrol | 37 | 144 | 131 | 13 | 11 |
| Akış | 9 | 43 | 42 | 1 | 1 |
| Veri | 4 | 25 | 22 | 3 | 3 |
| Çalışma | 3 | 12 | 10 | 2 | 2 |
| Kütüphane | 1 | 6 | 6 | 0 | 0 |
| Görsel ve ekran yazısı | 10 | 38 | 36 | 2 | 1 |
| Windows | 6 | 30 | 22 | 8 | 5 |
| Ses | 2 | 9 | 8 | 1 | 1 |
| **Toplam** | **144** | **605** | **542** | **63** | **46** |

Eylem eylem döküm: [işlem testleri](docs/denetim/ISLEM_TESTLERI.md).

**Bilinen hataya takılan denemeler nasıl çalışıyor:** Her biri doğru davranışı yazıyor ve bulgu numarasını taşıyor. Hata düzeltilince deneme "beklenmedik başarı" diye uyarıyor, işaret o zaman kaldırılıyor. 6. aşamadaki düzeltmelerin ilk testi hazır. A3-6, A3-12 ve A3-13 için böyle bir deneme yok, onlar ayrı ölçümle bulundu.

## Yeni bulgular, kök nedene göre

Doğrulama: aşağıdakilerin hepsi çalıştırılarak üretildi. Ayrı bir incelemeci yinelemedi.

### 13. Beklerken tarayıcının haberleri okunmuyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri |
|---|---|---|---|---|
| A3-1 | Yüksek | Sayfa tıklamadan biraz sonra (denemede 0,8 saniye) kendi kendine değişirse adres kontrolü bunu görmüyor. Süre dolana kadar eski adresi okuyor ve **doğru çalışan site "Başarısız" çıkıyor**. Tek sayfa uygulamalarında da aynı. Geç çıkan uyarı kutusu, geç açılan sekme ve "Bekle" adımından sonra okunan adres de etkileniyor. | `automation/runtime.py:381, 392, 461, 567` | Bekleme tarayıcının olaylarını işleterek yapılsın. |

### 14. Yapılan işin sonucu denetlenmiyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri |
|---|---|---|---|---|
| A3-2 | Yüksek | Yazma adımı, değer alana girmese de geçiyor. Tarih alanına "27.12.2026" yazınca **alan boş kalıyor, adım "Geçti"**. Saat, ay, renk, uzunluk sınırı olan alan ve değeri silen alan da aynı. | `automation/web.py:1574` | Yazdıktan sonra alan okunsun, farklıysa adım hata versin. Türkçe tarih ve saat biçimi alanın istediği biçime çevrilsin. |
| A3-3 | Yüksek | Uyarı kutusu kontrolü önceki adımların kutusunu da kabul ediyor. İkinci kayıtta "Kaydedildi" kutusu hiç çıkmadığı hâlde **kontrol geçti**. | `automation/web.py:998` | Kontrol yalnız son işlemden sonra çıkan kutuya baksın. |
| A3-4 | Orta | Qt ile yazılmış Windows uygulamasında pasif düğmeye tıklama "Geçti" oluyor, hiçbir şey olmuyor. Diğer uygulama türlerinde ham hata çıkıyor. | `automation/windows.py:463` | Tıklamadan önce etkin olması beklensin, web tarafındaki gibi. |
| A3-6 | Orta | Windows onay kutusunun durumu geç okunursa kutuya yeniden basılıyor. Bir denemede kutu işaretlendiği hâlde adım hata verdi. | `automation/windows.py:474` | Bastıktan sonra durumun değişmesi beklensin. |

### 15. Windows listeleri hiç denenmemiş

| No | Önem | Sorun ve tetikleme | Yer | Öneri |
|---|---|---|---|---|
| A3-5 | Yüksek | Win32, WinForms, WPF ve Qt pencerelerinin dördünde de "Seçenekleri oku" hata veriyor. "Seç" liste kutusunda hiç çalışmıyor, açılır listede WinForms ve Qt'de hata veriyor. "Değeri oku" seçili değer yerine **alanın adını** döndürüyor. | `automation/windows.py:468, 487, 489` | Seçim ve okuma Windows'un liste arayüzüyle yazılsın. |
| A3-7 | Düşük | Windows nesnesine uymayan işlem ham hata veriyor: salt okunur alana yazma, düğmeye yazma, düğmenin işaretini okuma. | `automation/windows.py:442, 474, 480` | Web tarafındaki iletiler kullanılsın. |

### 16. Ekranda arama koşullar değişince zayıflıyor

| No | Önem | Sorun ve tetikleme | Yer | Öneri |
|---|---|---|---|---|
| A3-9 | Orta | Ekran ölçeği %110 veya %125 olunca yalnız yazıdan oluşan görseller hiç, yazılı düğmelerin bir bölümü de bulunamıyor. Uzak masaüstü sıkıştırması da bozuyor. Rakamlar aşağıda. | `automation/vision.py:231` | Eşik düşürülmesin, yanlış eşleşme %95'e çıkabiliyor. Gri karşılaştırma sıkıştırmayı çözüyor. Ölçek için ikinci görsel eklenebilsin, yazılı öğede "yazıyla bul" önerilsin. |
| A3-13 | Orta | Ekran yazısında önce Windows okuyucusu kullanılıyor. Paketteki Tesseract denememizde daha doğru: satırların %93'ü eksiksiz, Windows'ta %80'i. | `automation/screen_text.py:89` | Yazı bulunamazsa diğer okuyucuyla bir kez daha bakılsın. |

### 17. Girdiler ve iletiler

| No | Önem | Sorun ve tetikleme | Yer | Öneri |
|---|---|---|---|---|
| A3-8 | Orta | Web'de "Tuşa bas" adımı ş, ğ, İ, ç gibi harflerde hata veriyor. "Yaz" adımında sorun yok. | `automation/web.py:1168` | Tek harf yazı olarak gönderilsin. |
| A3-10 | Düşük | Windows kısayolunda tanınmayan tuş adı hata vermiyor, "Control+Uçan" etkin pencereye yazı olarak yazılıyor. | `automation/keys.py:23` | Tanınmayan kısayol reddedilsin. |
| A3-11 | Düşük | Görünüm boyutu 0 x 0 kabul ediliyor, hata sonraki adımda çıkıyor. | `automation/web.py:1127` | Alt sınır konsun. |
| A3-12 | Düşük | Bazı iletiler neyin yanlış olduğunu söylemiyor. Dosya kontrolü "Beklenen: Evet. Bulunan: Hayır." diyor, dosyanın adı yok. Hesaplamada "büyük veya küçük diye karşılaştırılamaz", videoda "ekranda bulunamadı", birden çok görselde "seçici kullan" yazıyor. | `automation/runtime.py:395`, `flow.py:144`, `messages.py` | Her işlem kendi iletisini versin. |

**Eski bulgulara eklenen kanıt:** A2-8 yeniden ölçüldü, soluk (kapalı görünümlü) 40 öğenin **39'u** normal hâliyle eşleşti. A2-24 ve A2-54 türünden hatalar toplam 25 denemede çıktı.

## Doğruluk ölçümleri

### Görsel bulma

40 öğe: 16 yazılı düğme, 12 simge, 12 kutu ve yazı. Uygulamanın varsayılan ayarıyla arandı (%95 benzerlik, farklı boyutlarda da ara).

| Durum | Bulunan | Yazılı düğme | Simge | Kutu ve yazı |
|---|---|---|---|---|
| Aynı ekran | **40/40** | 16/16 | 12/12 | 12/12 |
| Hafif gürültü | **40/40** | 16/16 | 12/12 | 12/12 |
| Ölçek %110 | 24/40 | 12/16 | 12/12 | 0/12 |
| Ölçek %125 | 27/40 | 15/16 | 12/12 | 0/12 |
| Ölçek %150 | **40/40** | 16/16 | 12/12 | 12/12 |
| Ölçek %200 | 0/40 | 0/16 | 0/12 | 0/12 |
| Ekran biraz karanlık | 24/40 | 12/16 | 12/12 | 0/12 |
| Renkler kaymış | 29/40 | 9/16 | 8/12 | 12/12 |
| Uzak masaüstü sıkıştırması | 22/40 | 12/16 | 10/12 | 0/12 |
| Benzer öğeli başka sayfa | 0 yanlış eşleşme | – | – | – |

Yanlış yere tıklatacak tek bir eşleşme çıkmadı. %200 ölçek arama sınırının dışında.

### Ekran yazısı

10 Türkçe satır, 11 yazı tipi ve boyutu, 110 satır.

| Okuyucu | Doğru harf | Doğru Türkçe harf | Eksiksiz satır | Süre |
|---|---|---|---|---|
| Windows (uygulamanın seçtiği) | %98,5 | %94,4 | 88/110 | 0,06 sn |
| Paketteki Tesseract | %99,7 | %98,5 | 102/110 | 0,33 sn |

En zayıf durum 10 piksel yazı. Koyu zemin ve soluk gri yazı sorun çıkarmadı.

### Ses

Web sayfasındaki ses 9 durumda 5'er kez ölçüldü: **45/45 doğru**. Eşiğin altındaki ses "yok", üstündeki "var" sayıldı. 0,05 saniyelik bip ve 1 saniye geç başlayan ses de yakalandı.

## Açık test siteleri

the-internet.herokuapp.com ve uitestingplayground.com üzerinde 23 girişsiz akış denendi: tablo, dosya seçme, sürükle-bırak, uyarı, çerçeve, gölge DOM, yeni sekme, geç yüklenen içerik.

Son turda **22 akış geçti, 1 akış kaldı**. Kalan akış A3-2'nin canlı örneği: sayfa, üstü örtülü alana yazılan değeri siliyor, yazma adımı yine de "Geçti" diyor.

Hareketli düğme akışında bir kez tarayıcı sekmesi çöktü. O sırada bilgisayarda dört test daha çalışıyordu. Sonraki üç denemede ve yereldeki 20 denemede yinelenmedi, nedeni bulunamadı.

## Doğrulanamayanlar

- **Gerçek fare ve klavye** denenmedi. Yalnız sen bilgisayarı kullanmazken çalıştıracaktım, uygun bir an olmadı. Aynı işlemlerin Windows'a doğru komutu gönderdiği taklitle doğrulandı.
- **Bilgisayarın hoparlöründen gerçek ses** çalınmadı, ölçüm taklit aygıtla denendi. Kamera da denenmedi.
- **Gerçek uzak masaüstü ve farklı ölçekli ekran** yok. Ölçek, sayfa o ölçekte yeniden çizilerek; sıkıştırma, resim sıkıştırılarak taklit edildi.
- **Win32 açılır listede seçim** gizli masaüstünde sonuçlanamadı, çünkü fare istiyor. Okuma hatası orada da kesin.
- **Denenmeyenler:** dosya indirme (yalnız yerel sitede), girişli akışlar (yalnız yerel sitede), Edge.
- Bulgular ayrı bir incelemeci tarafından yinelenmedi.

## Testleri çalıştırma

- Her test dosyasını ayrı süreçte çalıştır, komut [DEPLOYMENT.md](docs/DEPLOYMENT.md) içinde. Tek süreçte her test eski pencereleri de yeniden çizdiği için koşu giderek yavaşlar. Windows denemeleri görünmez, ayrı bir masaüstünde açılır; ekrana ve klavye odağına dokunmaz.
- `py -3.13 tests/measure_accuracy.py` doğruluk ölçümünü, `py -3.13 tests/live_sites.py` açık site akışlarını yineler. İkisi de sıradan takıma dahil değil.

# Aşama 4: Düzeltmeler ve uygulama testleri

## Özet

- 2. aşamanın 61, 3. aşamanın 13 bulgusu ele alındı. İstisnası A2-49'un varsayılanı, aşağıda gerekçesiyle yazılı.
- Uygulama ayarsız ilk açılıştan geçen teste kadar sağ ekranda **gerçek fare ve klavyeyle** kullanıldı. Bu sırada 7 yeni hata bulundu, hepsi düzeltildi.
- İki yeni özellik eklendi: **koşu videosu** ve **kayıtlı parolalar**.
- Son tam koşu: bölünerek koşulan 487 testten 484'ü geçti, 3'ü atlandı, hata yok.

## Uygulamayı kullanırken bulunan ve düzeltilen hatalar

| No | Önem | Sorun |
|---|---|---|
| A4-1 | Yüksek | Sonuç penceresindeki **Testte göster** ve **Ortak adımları aç** düğmeleri tıklanınca hiçbir şey yapmıyordu. |
| A4-2 | Orta | İlk açılışta, proje yokken **Örnek adresi doldur** çalışmıyordu. Oysa en çok o anda gerekiyor. |
| A4-3 | Orta | Bilgisayardaki bir dosya sayfası için kaydedilen parola, aynı sayfada "başka yer" sayılıp yazılmıyordu. |
| A4-4 | Orta | Bozuk dosyası olan proje açılınca uyarı, hemen ardından gelen "Proje açıldı" yazısının altında kayboluyordu. Listede de işaret yoktu. |
| A4-5 | Orta | Okunamayan taslağın üstüne ilk kayıtta yazılıyordu. Artık önce yedeği saklanıyor. |
| A4-6 | Orta | Test sırasında Xtudio tarayıcının önünde kalırsa videoda sayfa yerine uygulama görünüyordu. |
| A4-7 | Düşük | Bir saniyeden kısa videonun süresi 00:00 yazıyordu. |

## Denenen durumlar

Kalıcı testler `tests/test_app_life.py`, `tests/test_film.py` ve `tests/test_passwords.py` dosyalarında.

| Durum | Sonuç |
|---|---|
| Ayarsız ilk açılış | Uyarısız açılıyor. |
| Anlamsız değerlerle dolu ayar dosyası | Açılıyor. |
| Silinmiş proje, bozuk proje dosyası | Söyleniyor, uygulama açık kalıyor. |
| Bozuk test, bozuk ayar, bozuk taslak, bozuk parola dosyası | Proje açılıyor, bozuk test listede işaretli. |
| 152 adımlı test | Hepsi geçti. Pencere testin hiçbir anında 0,7 saniyeden uzun donmadı. |
| Durdur | 5 saniyenin altında bitiyor, tarayıcı kapanıyor, video kalıyor, sonraki koşu çalışıyor. |
| Test süreci dışarıdan öldürülünce | Farkediliyor, pencere kullanılabilir kalıyor. |
| 350 tur (1.050 işlem), video açık | Bellek artışı sınırın (40 MB) altında. |
| Tarayıcı, yazı okuyucu veya ses aygıtı yok | Adım anlaşılır Türkçe iletiyle hata veriyor, test sürüyor. |

**Gerçek fare ve klavyeyle:** örnek sayfayı açma, tarama, kayıt, parola kaydetme, taslağı oynatma, proje oluşturma, teste aktarma, çalıştırma, ayar değiştirme, videoyu sürükleyerek izleme, kapatıp yeniden açma. Ayrıca Windows ve görsel adımlarından **19'un 19'u** beklenen sonucu verdi. 3. aşamada "denenmedi" yazan madde böylece kapandı.

## Koşu videosu

- Testin çalıştığı ekran çekilir. Tarayıcı görünmüyorsa veya başka bir pencerenin arkasındaysa sayfanın kendisi çekilir.
- Test geçerse video silinir, geçmezse saklanır. **Ayarlar > Çalıştırma > Ekran videosu al** ile her testte saklanır veya hiç alınmaz.
- Oynat, duraklat, 5 saniye ileri geri, sürüklenen çubuk ve hız vardır. Çubukta adımlar işaretlidir, hatalı adım kırmızıdır.
- Kurulum gerekmez, Windows'un kendi video sıkıştırıcısı kullanılır.
- **Boyut:** dakikası yaklaşık 1 MB. **Süreye etkisi:** ölçülemeyecek kadar az (5,68 yerine 5,69 saniye). **İşlemci:** bir çekirdeğin yaklaşık %10'u.

**Sınırlar:** Görünen testte bütün ekran çekildiği için o ekrandaki başka pencereler de videoya girer. Kayıt sayfasındaki taslak oynatmada ve "satır bitene kadar" yinelenen koşularda video alınmaz.

## Kayıtlı parolalar

- Parola Windows hesabınla şifrelenir ve yalnız kaydedildiği siteye veya programa, yalnız gizli parola alanına yazılır.
- Görünen kutuya, panoya, adrese veya başka siteye yazdırılamaz. Rapora, günlüğe ve olaylara `***` düşer. Sayfa alanı görünür yazıya çevirirse yazılan parola silinir.

**Dürüst sınır:** "Uygulama bile bilmesin" isteği tam olarak karşılanamaz. Yazabilmek için parolanın o anda açılması gerekir. Aynı Windows hesabında bilerek yazılmış bir program veya Python kodu parolayı yine çıkarabilir. Testlerde gerçek hesap yerine test hesabı kullan.

## Hız

| İş | Önce | Şimdi |
|---|---|---|
| 500 adımlı testte 50 adım sonucu | 7,0 sn | 0,6–0,8 sn |
| Ayarları kaydetme | 3,2 sn | 0,01 sn |
| 200 koşumlu projeyi açma | 1,6–2,8 sn | 0,86 sn |
| 500 adımlı testi açma | – | 0,2 sn |

## Karar notları

- **A2-49:** Koşum sayısı artık projeyi yavaşlatmadığı için varsayılan "Hepsini sakla" olarak kaldı. Sonuçların kendiliğinden silinmesi daha büyük bir risk.
- **A2-7:** Benzerlik artık boş zemini değil, değişen yeri ölçüyor. Eski testlerde elle düşürülmüş eşikler varsa bir kez gözden geçir.
- **A2-26:** Art arda yönlenen sayfada yazı kontrolü 28 denemenin 28'inde doğru sonuç verdi (önceden 14 denemenin 9'u hatalıydı).

## Görsel bulma, düzeltmeden sonra

| Durum | Önce | Şimdi |
|---|---|---|
| Aynı ekran, hafif gürültü | 40/40 | 40/40 |
| Ölçek %110 | 24/40 | **40/40** |
| Ölçek %125 | 27/40 | **40/40** |
| Ölçek %150 | 40/40 | 40/40 |
| Ekran biraz karanlık | 24/40 | **39/40** |
| Renkler kaymış | 29/40 | **34/40** |
| Uzak masaüstü sıkıştırması | 22/40 | **37/40** |
| Ölçek %200 | 0/40 | 0/40 (arama sınırının dışında) |
| Çok soluk, kapalı görünen öğe | – | 0/40 (bilerek bulunmaz) |
| Benzer öğeli başka sayfa | 0 yanlış | 0 yanlış |

## Doğrulanamayanlar

- Kilitli ekranda veya bağlantısı kesilmiş uzak masaüstünde video.
- Windows'un video sıkıştırıcısı bulunmayan sürümleri (N sürümleri). Yedek yöntem yalnız taklitle denendi.
- Video, kendi açık tarayıcına bağlanılan testlerde denenmedi.
- Hoparlörden gerçek ses ve kamera.
- CSV dosyasının Excel'de görünüşü.
- Yazı okuyucu, alandaki yanıp sönen imleci bazen rakam sanıyor: "ğüş 1" yazısı bir denemede "ğüş 11" okundu.

# 0.6.0: Kayıpsız güncelleme ve site bilgileri

## Güncelleme

`Kur.bat` gerçek 0.5.0 paketinin kopyasında denendi. Klasör yolunda boşluk, parantez ve Türkçe harf vardı; ayar ve yedek yerleri geçiciydi.

| Deneme | Sonuç |
|---|---|
| 0.5.0 → 0.6.0, küçük paket (19 MB) | 2 saniye. Projeler bayt bayt aynı. |
| Tam paket (546 MB), kitaplıklar da değişmişken | 18 saniye. Yalnız değişen büyük parça geldi. |
| 0.6.0 → 0.5.0 geri dönüş, sonra yeniden 0.6.0 | Çalıştı. Projeler aynı. |
| Güncellemeden sonra eski projedeki test | Geçti. |
| Dosya taşımanın **her** adımında hata | Her seferinde eski sürüm eksiksiz kaldı. |
| Dosya taşımanın **her** adımında güç kesintisi, toparlanırken ikinci kesinti | Bir sonraki açılışta düzeldi, güncelleme tamamlandı. |
| Açılmayan yeni sürüm, dolu disk, yazma izni olmayan klasör, eksik paket | Eski sürüme dokunulmadı, nedeni söylendi. |
| Program klasörünün içine kaydedilmiş proje | Yerinde kaldı. |

## Proje biçimi

- `tests/formats/0.5.0` klasöründeki proje **0.5.0 paketinin kendisiyle** üretildi. Her kayıt türünü içerir: test, set, ortak adım, web ve Windows nesnesi, görsel, bölge, katalog, taslak, zamanlama, ortam.
- Bu proje yeni sürümde açılıyor ve çalışıyor. Bütün ekranlar gezildiğinde hiçbir dosyası değişmiyor.
- 0.5.0'daki 144 eylem ve 149 işlem, bütün alanlarıyla yeni sürümde de var.
- `Xtudio Örnekler` (399 dosya), `deneme` ve `Studio Demo` projelerinin **kopyalarında** da hiçbir dosya değişmedi.

## Testler

528 test bölünerek koşuldu, hata yok. 5'i atlandı: 3'ü elle açılan Windows örneğini ister, 2'si ikinci ekranı ister (ekran bu sırada kapalıydı, aynı gün açıkken geçmişlerdi).

## Site bilgileri

Yerel sayfalarda ve 11 açık adreste denendi. React, Next.js, Vue, Angular, WordPress, jQuery, Bootstrap, OpenLayers ve AG Grid doğru tanındı. PDF, canvas, gömülü sayfa ve 404 doğru anlatıldı. Kapalı shadow DOM, giriş ekranı, önü kapalı sayfa, açılmayan gömülü sayfa ve yüklenen sayfa yerel örneklerle denendi.

- **Taramaya etkisi:** 700 satırlık tabloda 0,78 yerine 0,83 saniye.
- **Gizlilik:** form değeri, çerez değeri, sayfa metni ve adresin sorgusu saklanmaz; testle korunur.
- **Bu sırada bulunan ve düzeltilen eksik:** kendi adıyla yazılmış tıklanabilir parçalar (`<urun-karti>` gibi) nesne sayılmıyordu.

## Doğrulanamayanlar

- Şirket güvenlik yazılımının `Kur.bat` ve imzasız `Xtudio.exe` karşısındaki davranışı.
- 0.5.0'dan eski Xtudio paketleriyle gerçek güncelleme. Yöntem sürüme bağlı değil, ama elde yalnız 0.5.0 paketi vardı.
- Gerçek SAP, Oracle, Salesforce, ServiceNow, Citrix ve benzeri kurumsal siteler. Tanıma kuralları yazıldı, denenecek açık site yoktu.

# Aşama 5: Arayüz ve eksik yetenekler

## Denenen akışlar

Uygulama iki kez boş ayarlarla açıldı ve gerçek pencere üzerinde tıklanıp yazılarak, yeni bir kullanıcı gibi kullanıldı. Yerel bir mağaza sitesi, bir PDF, bir Excel listesi ve küçük bir servis hazırlandı. Kişisel ayarlara ve projelere dokunulmadı.

| Akış | Kaç işlem | Sonuç |
|---|---|---|
| Siteyi açıp nesneleri taramak | 2 tıklama ve adres | Sorunsuz |
| Kaydedip oynatmak | 3 tıklama | 7 adımın hepsi doğru yazıldı ve ilk oynatmada geçti |
| Kaydı teste çevirip çalıştırmak | 3 tıklama ve ad | Sorunsuz |
| Listeden nesne seçip adım eklemek | 4 tıklama | Sorunsuz |
| PDF, API ve Excel adımı eklemek | Adım, arama, Enter, değerler, Kaydet | Sorunsuz |
| Hatanın nedenine ulaşmak | 1 tıklama | Ne oldu, neden, nasıl düzelir; videoda o ana gider |
| Testi, sonuçlarını ve videolarını silmek | 1 tuş, 1 kutu, 1 tıklama | Diskte hiçbir dosyası kalmadı |

**Takılınan yerler, hepsi düzeltildi:**

| Yer | Sorun |
|---|---|
| Siteyi açıp nesneleri taramak | Bulunan nesneye geçince arama siliniyordu |
| Yeni test, set veya ortak adım açmak | Pencere hepsine aynı başlığı yazıyordu |
| İşlem aramak | "mobil", "veri", "kaybolmasını" gibi günlük sözler bulunmuyordu |
| Klavyeyle gezinmek | Tab tuşu sekme çubuğunda takılıp kalıyordu |
| Test sonucunu okumak | Dar listede sonuç sütunları adım adını eziyordu; hata "Sayfada" diye başlıyordu |
| Uzun sayfa adları | Ad sonundan kesiliyor, benzer sayfalar aynı görünüyordu. Düzeltildi, ortadan kısalır |
| Tabloda kontrol | İlk önerilen kontrol hücreyi değil tabloyu kontrol ediyordu |
| Nesnenin bütün işlemleri | Uzun tek liste. Gruplandı |
| Eksik parola | "Görseli projede yok" yazıyordu. Gerçek neden yazıyor |
| Nesne listesi | Aramadan sonra ok tuşları ve Enter çalışmıyordu |
| Dosya alanı | Bilgisayardaki bir yol yapıştırılınca dosya projeye alınmıyor, test başka bilgisayarda bozuluyordu |
| Dosya önerisi | Öneri kutusu yazılan adın aynısını gösterip alanı örtüyordu |
| Boş alan uyarısı | İşlem seçilir seçilmez, daha yazılmadan kırmızı uyarı çıkıyordu |
| PDF hatası | Okunan yazı görünmüyor, öneri yanlış yeri gösteriyordu |
| Adım süreleri | "0,1185 sn" yazıyordu |
| Video | İlk görüntü geç gelince adım işaretleri kayıyordu; hatada duran testte "Adım 6 / 6" yazıyordu |
| Çalışma bitince | Listede başka, sağdaki panelde başka adım görünüyordu |
| Kayıttan teste aktarma | Sayfa adımları sayfanın adı yerine "Gömülü seçici" diye görünüyordu |

## Hata mesajları

Mesajlar işleme göre yeniden yazıldı. Her biri neyin olmadığını ve ne yapılacağını söyler; **Sorun kimde** satırı testi, siteyi, bilgisayarı veya uygulamayı gösterir. İşlem testlerinin olumsuz satırlarında beklenen mesaj da denetlenir. Daha önce hiç karşılaşılmamış bir Windows veya tarayıcı hatasında genel mesaj çıkar.

## Benzer araçlarla karşılaştırma

Bilgiler 27–28 Aralık 2026'da ürünlerin kendi belgelerinden okundu. "Bulunamadı", okunan sayfalarda geçmediği anlamına gelir; yok demek değildir. Ranorex sayfaları açılamadı, bilgiler arama sonuçlarındaki özetlerden alındı.

| Yetenek | Xtudio 0.7.0 | UiPath | Katalon | Selenium IDE | Playwright | Ranorex | SikuliX |
|---|---|---|---|---|---|---|---|
| Kayıt | Var | Bulunamadı | Bulunamadı | Var | Var (codegen) | Bulunamadı | Bulunamadı |
| Koşul ve döngü | Var | Bulunamadı | Bulunamadı | Var | Kodla | Koşul var | Kodla |
| Excel verisi | **Yeni** | Var | Bulunamadı | Bulunamadı | Belgede CSV örneği | Var | Bulunamadı |
| API isteği | **Yeni** | Var | Var (REST, SOAP, GraphQL) | Bulunamadı | Var | Bulunamadı | Bulunamadı |
| PDF yazısı | **Yeni** | Bulunamadı | Bulunamadı | Bulunamadı | Bulunamadı | Bulunamadı | Bulunamadı |
| Seçici bozulunca yeniden bulma | Var | Bulunamadı | Var (Enterprise) | Yedek seçiciler | Bulunamadı | Bulunamadı | Görselle çalışır |
| Koşu videosu | Var, adım yazılı | Bulunamadı | Var | Bulunamadı | Var | Bulunamadı | Bulunamadı |
| HTML ve JUnit raporu | Var | Bulunamadı | Bulunamadı | JUnit | HTML | Bulunamadı | Bulunamadı |
| Parola kasası | Var (Windows hesabıyla) | Var | Bulunamadı | Bulunamadı | Bulunamadı | Bulunamadı | Bulunamadı |
| Zamanlama | Var | Var | Eklentiyle | Bulunamadı | CI ile | Bulunamadı | Bulunamadı |
| Paralel koşu | **Yok** | Bulunamadı | Var | Var | Var | Uzak ajan | Bulunamadı |
| Veritabanı | **Yok** | Bulunamadı | Var | Bulunamadı | Bulunamadı | SQL veri kaynağı | Bulunamadı |
| Gerçek telefon | **Yok** | Bulunamadı | Var | Bulunamadı | Taklit | Bulunamadı | Bulunamadı |

Kaynaklar: Playwright (playwright.dev/docs: codegen, trace-viewer, api-testing, videos, emulation, test-parameterize, test-cli), Selenium IDE (selenium.dev/selenium-ide: control-flow, command-line-runner), Katalon (docs.katalon.com: unique-capabilities, explore-katalon-studio, self-healing-tests; 11 sürüm notları), UiPath (docs.uipath.com: http-client, about-the-excel-activities-pack, get-robot-credential), Ranorex (support.ranorex.com: data sources, data-driven testing), SikuliX (github.com/RaiMan/SikuliX1; depo 2.0.5'te arşivlenmiş).

## Eksik yetenekler ve öncelikleri

| Yetenek | Öncelik | Etkisi | Durum veya çözüm |
|---|---|---|---|
| Excel dosyasından veri | Olmazsa olmaz | İş yerindeki listeler çoğunlukla Excel | **Eklendi** |
| API isteği ve yanıt kontrolü | Önemli | Arayüzün arkasındaki verinin doğruluğu | **Eklendi** |
| PDF'te yazı kontrolü | Önemli | Fatura ve raporlar | **Eklendi** |
| Taranmış PDF'i okumak | Güzel olur | Yazısı olmayan belgeler | Windows'un PDF çizicisi ve var olan yazı okuyucu birleştirilebilir |
| Paralel koşu | Önemli | Uzun setlerin süresi | Yalnız gizli tarayıcılı testler ayrı süreçlerde koşabilir; ekranı kullanan testler sırayla kalmalı |
| Veritabanı sorgusu | Güzel olur | Kaydın gerçekten yazıldığını görmek | ODBC ile tek bir "Sorgu çalıştır" adımı; o zamana kadar kütüphane işlevi |
| Excel'e yazmak | Güzel olur | Sonuç listesini hazır vermek | CSV yazma bunu bugün karşılıyor, Excel açar |
| Gerçek telefon | Güzel olur | Mobil uygulama | Kapsam dışı; telefon boyutlu tarayıcı var |
| Firefox | Güzel olur | Tarayıcı farkları | Daha önceki kararla kapsam dışı |

**Fark yaratabilecek fikirler** (yapılmadı): başarısız testi tek tuşla "geliştiriciye gönderilecek" pakete çevirmek (video, adımlar, sayfa bilgisi); iki koşunun videosunu yan yana izlemek; sık bozulan adımları haftalık özetle göstermek.

# Aşama 6: Düzeltmeler

Önce hatayı gösteren test yazıldı, sonra düzeltildi, sonra ilgili testler ve bütün takım yeniden çalıştı. 2. ve 3. aşamanın bulguları 4. aşamada, 5. aşamanınkiler burada düzeltildi. Kök nedenler:

| Kök neden | Belirtisi | Çözüm |
|---|---|---|
| Hata mesajı tek yerden, işleme bakılmadan üretiliyordu | "Sayfada" diye başlayan veya yanlış yeri gösteren mesajlar | Neden, öneri ve sorunun kimde olduğu işleme göre `automation/diagnosis.py` içinde seçilir |
| Video adım adım tutuluyor, süre ilk görüntüden sayılıyordu | Parça parça dosyalar, kayan işaretler | Test başına tek MP4; süre tarayıcı penceresi bulunduğu andan sayılır |
| Sonuç, video ve test ayrı ayrı yaşıyordu | Test silinince kayıtları ortada kalıyordu | Silerken sorulur, birlikte veya ayrı silinir |
| Dosya alanı yalnız düğmeyle seçileni kopyalıyordu | Yazılan yol başka bilgisayarda yok | Yazılan ve yapıştırılan yol da aynı yoldan geçer |
| Listenin seçimi ile panel ayrı yerlerden besleniyordu | İkisi farklı adımı gösterebiliyordu | Çalışma bitince panel ile liste eşitlenir |
| API adımı yönlendirmeyi koşulsuz izliyordu | Başlıktaki anahtar başka bir siteye de gidebilirdi | Anahtar yalnız aynı siteye gönderilir |
| Silme, dosya açık olabilir diye düşünülmeden sıralanmıştı | Video başka programda açıkken test silinip kaydı yarım kalabilirdi | Önce kayıtlar silinir; açık dosya varsa söylenir, test ve sonuç yerinde kalır |
| `numpy` her işlemci çekirdeği için, hiç kullanılmayan bir tampon ayırıyordu | 32 iş parçacıklı bilgisayarda her süreç 740 MB fazladan bellek ayırıyordu; belleği az bilgisayarda yavaşlık veya açılmama riski | Tek iş parçacığı yeter. Boştaki süreç 763 MB yerine 24 MB ayırıyor, bir test bunu koruyor |
| Boş hedef ile gömülü nesne ayırt edilmiyordu | Sayfa adımının adı kayboluyordu | Boş hedef nesne sayılmaz |

**Yeni yetenekler:** Excel, PDF, API, yazı boyutu, tek dosyalık koşu videosu ve klasörü, günlük ve hata raporu.

# Aşama 7: Temizlik

## Silinenler

| Ne | Boyut | Neden |
|---|---|---|
| `app/ui/components/labels.py` ve kullanılmayan çeviri satırları | 10 KB | Hiçbir yerden çağrılmıyordu. Artık bir test, kullanılmayan çeviriyi yakalıyor |
| Eski dosyalarda kalmış 78 yorum, açıklama ve tip ipucu | | `CLAUDE.md` kuralı. Programın yapısının değişmediği karşılaştırılarak doğrulandı |
| Geçici klasördeki 8.900 test ayarı klasörü | 6 MB | Test takımı bırakmıştı. Bırakmasına yol açan neden de düzeltildi |

Uygulama bundan sonra kendi geçici tarayıcı klasörlerini bir gün sonra siler, kullanımda olana dokunmaz.

## Sana kalan silme kararları

Bunlara dokunulmadı.

| Ne | Boyut | Not |
|---|---|---|
| `dist/Xtudio 0.5.0` ve ZIP'i | 1,3 GB + 546 MB | 0.7.0 çalışıyorsa gerekmez |
| `dist/Xtudio 0.6.0` ve ZIP'leri | 1,3 GB + 564 MB | Geri dönmek için bir süre tutulabilir |
| `dist/qa` | 3,6 MB | Eski deneme projeleri |
| `projects/Studio Demo` | 0,3 MB | Örnek proje menüden yeniden oluşturulur |
| Belgeler: `deneme`, `Varsayılan Proje` | 1,7 MB | Senin projelerin |
| `runtime`, `.dev` | 827 MB, 516 MB | **Silme**, paket üretmek için gerekli |

Örnek olarak tek proje yeterli: **Xtudio Örnekler** (Belgeler, 83 MB) veya menüdeki **Örnek projeyi aç**.

# Aşama 8: Dağıtıma hazırlık

## Sürüm kontrol listesi

| Madde | Durum |
|---|---|
| Sürüm tek yerde (`app/identity.py`), değişiklikler `CHANGELOG.md` içinde | Tamam |
| Koda gömülü kişisel yol yok | Tamam, arandı |
| Sabit bağımlılık sürümleri | Tamam, `requirements.txt` |
| Lisans listesi | Tamam, [LISANSLAR.md](docs/LISANSLAR.md). GPL lisanslı tek dosya grubu Tesseract'ın yanındaki `libjbig` |
| Günlük: seviyeli, en çok 4 MB, parolasız | Tamam, testle korunuyor |
| Beklenmeyen hatada açık mesaj ve rapor dosyası, klasörü menüden açma | Tamam |
| Kurulumsuz paket, temiz ve Türkçe karakterli klasörde deneme | Tamam. `İş Dosyaları (ığ)` klasöründe 3,1 saniyede açıldı, sayfa açtı, taradı, kendi denetiminden geçti |
| Önceki sürümden kayıpsız güncelleme | Tamam. 0.6.0 → 0.7.0 küçük paketle 3 saniye, projenin 40 dosyası bayt bayt aynı, eski test geçti, geri dönüş çalıştı |
| GitHub Actions: kod denetimi ve testler | Kuruldu, beş parçanın hepsi geçti (12 dakika). Oradaki makinede Türkçe yazı okuyucu ve geniş ekran yok; yazı okuma satırları ile üç yerleşim testi orada atlanır, bu bilgisayarda çalışır |
| Kullanım kılavuzu, hızlı başlangıç, işlem listesi, bilinen sınırlar | Tamam |
| Kod imzalama ve sürüm çıkarma adımları | Yazıldı, [DEPLOYMENT.md](docs/DEPLOYMENT.md). Sertifika olmadığı için denenmedi |

# Teslim özeti

- Xtudio 0.7.0 yayında. Sekiz aşamanın hepsi tamamlandı.
- Bulunan ve yeniden üretilebilen hataların hepsi düzeltildi. Bilinen açık hata yok; [bilinen sınırlar](docs/KNOWN_ISSUES.md) ayrı yazılı.
- "Sürekli yeni bir takılma" hissinin nedeni denenmemiş hata yollarıydı. Başta 144 eylemin 87'sinde hata durumu hiç denenmemişti. Şimdi 148 eylemin hepsinde olumlu, olumsuz ve sınır denemesi var ve bunu bir test zorunlu tutuyor. Tek istisna `web.dialog_text`: uyarı kutusu yoksa boş yazı verir, hata vermez.

## İşlem sonuçları

| Takım | Sonuç |
|---|---|
| Bütün testler | 581 test, 0 hata, 6 atlanan (elle açılan Windows örneğini veya ikinci ekranı isteyenler) |
| Tarayıcı işlemleri: olumlu, olumsuz, sınır | 351 deneme, hepsi geçti |
| Görsel, yazı okuma ve ekran işlemleri | 93 deneme, hepsi geçti |
| Veri, dosya, PDF, Excel ve API işlemleri | 131 deneme, beş turda da hepsi geçti |
| Windows işlemleri | 64 deneme, hepsi geçti (bütün testlerin içinde, ayrı bir masaüstünde) |

İşlem işlem liste: [işlem envanteri](docs/denetim/ISLEM_ENVANTERI.md), test satırları `tests/test_matrix_*.py`.

## Hesaba katılmamış olabilecek durumlar

- Şirket vekil sunucusu veya sertifika denetimi API adımını engelleyebilir. Adım Windows'ta elle girilmiş vekil ayarını kullanır, otomatik yapılandırma dosyasını okumaz. Gerçek bir şirket ağında denenmedi.
- Bilgisayar kilitliyken ekranı kullanan testler çalışamaz. Gizli tarayıcılı testler çalışır.
- Aynı bilgisayarda iki test aynı anda ekranı kullanamaz; ikincisi başlamaz ve nedenini söyler.
- Site tasarımı tamamen değişirse yedek seçiciler de bulamayabilir. Mesaj nesneyi yeniden seçmeyi önerir.

## Kalan riskler ve sana kalanlar

**Doğrulanamayanlar:**

- Windows 10. Bütün denemeler Windows 11'de yapıldı.
- Microsoft Excel'in kendi yazdığı dosya. Excel bu bilgisayarda kurulu değil; aynı biçimde hazırlanan örnekler kullanıldı.
- Farklı ölçekli iki ekran birlikte, gerçek kamera ve mikrofon.
- Şirket güvenlik yazılımının imzasız programa tepkisi.
- Gerçek SAP, Salesforce, Citrix gibi kurumsal sistemler.

**Sana kalanlar:**

1. İş bilgisayarında bir kez `scripts\doctor.bat --interactive` çalıştır. Eksik bir şey varsa adıyla söyler.
2. Güvenlik yazılımı uyarırsa bilgi işlemden klasöre izin iste.
3. Projeyi başkalarının kullanmasını istiyorsan bir lisans seç. Seçmezsen kimsenin kullanma izni yok.
4. Yukarıdaki silme listesine karar ver.
