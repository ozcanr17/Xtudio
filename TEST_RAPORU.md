# Xtudio denetim raporu

Dal: `audit/release-ready`. Başlangıç: `eb62128`, sürüm 0.5.0. Bu rapor her aşamada tamamlanır.

| Aşama | Durum |
|---|---|
| 1. Keşif ve envanter | Tamamlandı, 27 Aralık 2026 |
| 2. Kod incelemesi | Tamamlandı, 27 Aralık 2026 |
| 3. İşlem testleri | Onay bekliyor |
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
