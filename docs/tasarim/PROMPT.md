# Görev: RPA Studio X arayüzünü yeni tasarıma geçir ve uçtan uca çalışır hâle getir

Bu depo, web ve Windows uygulamalarındaki nesneleri bulan, düzenleyen ve bunlarla test yazıp çalıştıran bir masaüstü uygulaması (Python 3.13, PySide6, Playwright, UI Automation). Motor büyük ölçüde hazır. Senden iki şey istiyorum:

1. Arayüzü `docs/tasarim/` altındaki tasarıma sadık kalarak yeniden kur.
2. Tasarımda görünen her kontrolü gerçek davranışa bağla. Kodda karşılığı olmayanları yaz, hatalı olanları düzelt.

Bittiğinde şu senaryo uygulamanın içinden, elle dosya düzenlemeden çalışmalı: **bir web sayfası aç, tara, arama alanını ve bir ürün bağlantısını bul, senaryoyu kaydet, bir adımı düzenle, taslağı oynat, teste aktar, testi çalıştır, sonucu gör.**

## Tasarım dosyaları

- `docs/tasarim/ekranlar/*.png`: hedef görünüm. 1440×900 mantıksal boyut, 2x çözünürlük. Bazılarının açık temalı hâli de var.
- `docs/tasarim/html/*.html`: aynı ekranların tarayıcıda açılan durağan hâli. Ölçü, boşluk ve yazı boyutunu buradan oku.
- `docs/tasarim/html/studio.css`: koyu ve açık tema renkleri ile ortak bileşenler.
- `docs/tasarim/kaynak/*.dc.html`: etkileşimlerin mantığı ve ikon çizimleri. Tarayıcıda tek başına açılmaz, davranış referansı olarak oku.

Önce bütün PNG'lere bak. Öncelik sırası: bu dosyadaki kurallar, PNG'ler, HTML/CSS, kaynak. Tasarımdaki mağaza verileri örnektir, koda gömme. HTML'yi Qt'ye gömme: arayüz Qt Widgets ile kalacak, QtWebEngine ekleme.

## Başlamadan önce

1. `AGENTS.md`, `README.md` ve `docs/` altını oku. `AGENTS.md` kuralları geçerli.
2. **Depoda henüz hiç commit yok.** Kod değiştirmeden önce mevcut hâli bir başlangıç commit'i olarak kaydet, sonra `yeni-arayuz` dalında çalış. `.dev/`, `dist/`, `runtime/` ve `projects/` commit'e girmesin.
3. `py -3.13 -m unittest discover -s tests -v` çalıştır, başlangıç sonucunu yaz.
4. Aşağıdaki tespitleri kodda doğrula. Yanlış veya eskimiş bulursan kodu esas al ve bana söyle.
5. Kısa bir faz planı yaz ve devam et. Yalnızca veri kaybı riski olan veya geri alınamayan bir kararda durup sor.

## Korunacaklar

- `app/project.py`, `automation/` ve arayüz ayrımı; ayrı süreçte çalışan inspector ve test çalıştırıcı. Arayüz iş parçacığında Playwright veya UIA çağrısı yapma.
- Mevcut projeler, kataloglar, kayıtlı testler, CLI ve `from automation import *` API'si çalışmaya devam etsin. Biçim değişirse eski sürümü okuyup dönüştür, dönüşümü testle doğrula.
- Benzersiz eşleşme zorunluluğu, parola gizleme ve kayıtta `${env:...}` kullanımı.
- Tasarımda görünmeyen özellikler: Windows hedefi, CDP bağlantısı, test paketleri, kütüphaneler, ortam değişkenleri, görüntü desenleri ve bölgeler, hata ayıklama, rapor, dışa ve içe aktarma. Hiçbirini silme, aşağıdaki yerlere taşı.

## Görsel sistem

Renkleri `app/ui/theme.py` içindeki `PALETTES` yapısına anlamlarıyla taşı. Bugün tek bir `accent` rengi hem ana düğme, hem seçim, hem odak için kullanılıyor; bunları ayır:

| Anlam | Koyu | Açık |
|---|---|---|
| Başlık ve alt şerit | `#14161D` | `#DFE3EC` |
| Zemin | `#1A1D26` | `#ECEFF5` |
| Panel | `#222632` | `#FFFFFF` |
| Yükseltilmiş yüzey | `#2C3140` | `#F0F2F7` |
| Giriş alanı | `#171A22` | `#FFFFFF` |
| Çizgi | `#3D4457` | `#C3CAD8` |
| Metin / ikincil metin | `#EEF0F5` / `#AEB5C6` | `#1A1E2A` / `#525A6C` |
| Sıradaki eylem (dolgu / yazı) | `#F5C04A` / `#1D1705` | aynı |
| Seçim ve odak (çizgi / zemin) | `#9CBCFF` / `#2A385C` | `#1D51BC` / `#DDE7FD` |
| Kayıt düğmesi (dolgu / yazı) | `#FF8C75` / `#2A0B05` | aynı |
| Hata (yazı / zemin) | `#FF8C75` / `#46272A` | `#AE2F1B` / `#FBE2DD` |
| Başarı (yazı / zemin) | `#83D9A8` / `#1E3B30` | `#19683F` / `#DBF1E4` |

- **Sarı dolgulu düğme her ekranda en fazla bir tanedir** ve sıradaki eylemi gösterir. Diğer düğmeler nötr kalır.
- **Seçili satır** mavi zemin ve dört köşe işaretiyle çizilir. Bunu ağaç, adım listesi ve test listesinde ortak bir delegate ile yap.
- Durum hiçbir zaman yalnızca renkle anlatılmaz: ikon ve yazı birlikte olsun.
- `catalog_tree.py` içindeki sabit `#68d5b6` gibi renkleri temaya bağla.
- Noto Sans 400, 500, 600, 700 ve kod için Noto Sans Mono. Depoda yalnızca Regular ve Medium var; eksik dosyaları OFL lisanslarıyla `app/assets/fonts` altına ekle. Çalışma anında indirme yapma.
- İkonları kaynak dosyalardaki 24×24 çizgilerden al, `theme.icon` düzenine uyarla. Emoji veya sistem ikonu kullanma.
- Kullanıcının tema, yazı boyutu ve ölçek ayarları (%85–150) çalışmaya devam etsin.

**Pencere boyutu:** Varsayılan 1280×720, en küçük 820×520. Tasarım 1440×900 çizildi ve küçük pencereye olduğu gibi sığmıyor. Başlık, adres satırı ve alt şerit sabit kalsın; ağaç, adım listesi ve sağ panel kendi içinde kaysın. Dar pencerede Testler'deki sol liste daralsın, sağ panel açılır kapanır olsun. Hiçbir düğme kesilmesin.

## Ortak kabuk

- 52 px başlık: logo, ad, **Nesneler / Kayıt / Testler**, proje adı, dişli, küçült, büyüt, kapat. Mevcut sürükleme, kenardan boyutlandırma ve çift tıklama davranışını (`frame.py`) koru.
- Proje adı bir menü düğmesi olsun: yeni, aç, son projeler, örnek proje, içe ve dışa aktar, yedekle, kütüphaneler, ortamlar, görüntü kaynakları, doğrula, yardım. Bugünkü Dışa Aktar ve Yardım sekmeleri buraya taşınır.
- Alt şerit her ekranda **Buradasın**, **Seçili** ve **Sıradaki** bilgisini gerçek durumdan üretir. Bu mantığı tek bir yerde tut ve test et.
- İşlem Geçmişi, konsol ve sorunlar Testler ekranından açılan bir alt panel olsun.

## Nesneler

Referans: `01`–`04`, `15`.

- Adres satırı: **Aç** yalnızca sayfayı açar, taramayı başlatmaz. **Tara**, **Canlı Tarama** ve **Tıklayarak Seç** ayrı düğmelerdir. Sayfa açık değilken bu üçü pasif olsun. "Web adresi" etiketinin yerinde küçük bir hedef seçici olsun: Web sayfası veya Windows penceresi. Windows seçilince adres alanı pencere seçiciye dönüşür. Sekme değiştirme bu satırdan erişilebilir kalsın.
- İlk açılışta `01` ekranı görünür. Sarı düğme Aç olur. Sayfa açıldı ama taranmadıysa sarı düğme Tara olur.
- Ağaç: site, sayfa, site içi pencere (dialog), çerçeve, grup, nesne. Bugün gruplar `placement` ve `group_path` üzerinden türetiliyor; bu yüzden boş grup oluşturulamıyor, gruplar taşınamıyor, adlandırılamıyor ve silinemiyor. Grupları kalıcı kimliği, adı, üst öğesi ve sırası olan gerçek kayıtlara çevir, katalog `version: 1` belgelerini dönüştür.
- Nesne ve gruplar sürüklenerek, düğmeyle ve klavyeyle taşınır; adlandırılır (F2, çift tıklama) ve silinir (Delete). Hepsi geri alınabilir. Sürüklerken hedef yer sarı yatay çizgiyle, girintisi yeni seviyeyi gösterecek biçimde belli olur. Bir grup kendi içine bırakılamaz. Yeniden tarama kullanıcının düzenini ve verdiği adları bozmaz.
- Testte kullanılan bir nesne veya grup silinirken kaç testin etkilendiğini göster ve onay iste.
- **Değişken adı kalıcı olsun.** `aliases()` adı her seferinde sayfa, kapsam ve sıradan yeniden türetiyor; `_2` gibi sonekler başka bir nesne silinince kayabilir. İlk üretilen adı sakla. Taşımak, yeniden adlandırmak veya taramak onu değiştirmesin. Kullanıcı değişken adını ayrıca değiştirirse test adımlarındaki ve koddaki kullanımları birlikte güncelle.
- Sağ panel: ad, durum, tür, sayfa, değişken adı, **Göster**. Altında solda **Bilgiler**, sağda **… ile yapılabilecekler**. Sayfa önizlemesi koyma. Bugünkü Özet, Özellikler, Seçici, Seçenekler ve İşlem sekmelerinin yerini bu düzen alır. Seçici adayları, doğrulama ve ham özellikler altta kapalı duran **Seçici ve teknik özellikler** bölümüne gider.
- Bilgiler türe göre değişir ve gerçek değeri gösterir. Bir işlem çalışınca veya **Yeniden oku** denince güncellenir.
- İşlemleri `automation/capabilities.py` üzerinden üret. **Kullan ve oku** ile **Kontrol et** gruplarında en sık kullanılanları göster, kalanları **Diğer işlemler** menüsüne koy. Seçilen işlemin yalnızca kendi alanları açılır. **Şimdi çalıştır** canlı hedefte dener, **Teste ekle** adımı ekler.
- Açılır listede seçenekler hedeften okunur ve seçim listesi olarak gösterilir.

İşlem karşılıkları. "Var" yazanları yeniden yazma, arayüze bağla:

| Tasarımdaki işlem | Durum |
|---|---|
| Yaz, Temizle, Oku, Tuş gönder, Odaklan, Tıkla (tek, çift, sağ), Üzerine gel, Seç, Oynat, Duraklat | Var: `object.*` |
| Durumu kontrol et | Var: `assert.visible/hidden/enabled/disabled` |
| Metni kontrol et | Var: `assert.text`, `assert.text_contains` |
| Değeri kontrol et | Eşittir var. "İçerir" için `assert.value_contains` ekle |
| Rengi kontrol et | `assert.css` tam metin karşılaştırıyor. Yazı rengi ve arka plan için hex ile `rgb()/rgba()` değerlerini denkleştiren, toleranslı bir nesne rengi kontrolü ekle |
| Görseli karşılaştır | `compare_images` ekran bölgesi veya dosya karşılaştırıyor, boyut farklıysa 0 dönüyor. Nesnenin kendi görüntüsünü referansla karşılaştıran bir kontrol ekle; "Şu anki hâlini referans yap" seçeneği olsun; boyut farkını açık bir mesajla bildir |
| Sesi kontrol et | Var: `assert.web_audio` |
| Süreye git, Ses düzeyini ayarla | Yok. Medya nesneleri için ekle |

Yeni eylemleri `actions.py`, `capabilities.py`, `runtime.py`, `labels.py` ve `docs/AUTOMATION_API.md` içinde birlikte tanımla. Böylece arayüz, Python ve CLI aynı şeyi görsün.

## Kayıt

Referans: `05`–`07`.

- Tek bir belirgin düğme: Kaydı başlat, Kaydı durdur, Kayda devam et. Kayıt sürerken şeridin zemini renklenir ve adımlar listeye canlı düşer.
- **Kayda devam et taslağın sonuna ekler.** Bugün `finish_recording`, `set_steps` ile taslağın tamamını değiştiriyor; bu veri kaybı olur. Eklenen bölümde `web.open` tekrarlanmasın.
- Bir adım seçilince sağda düzenlenir: yazılan değer, adres, tıklama türü veya bekleme süresi. Bugünkü modal pencereyi kaldır. Geçersiz değer yazılırsa alanın altında açıkla, önceki geçerli değeri koru.
- Bekleme adımında "Sonraki nesne görünürse beklemeyi bitir" seçeneği yeni bir davranış: süre üst sınır olur, sonraki adımın nesnesi görünür görünmez devam edilir. Taslak oynatma, test çalıştırıcı ve Python çıktısı aynı davransın. Varsayılanı kapalı olsun.
- Taşıma (düğme ve sürükleme), silme, geri alma, bekleme ekleme. Taslağı silmeden önce onay iste veya geri alma sun.
- **Taslağı oynat** kaydetmeyi gerektirmez, o an çalışan adımı gösterir, hatada durur ve nedeni adımın altında yazar.
- **Teste aktar** hedef testi sorar (yeni veya mevcut), ardından Testler ekranını o testle açar. Bugün `add_steps` kullanıcıyı Nesneler ekranına döndürüyor.
- Python dosyası olarak dışa aktarma bir menüde kalsın. Taslak uygulama kapanınca kaybolmasın.

## Testler

Referans: `08`–`13`.

- Sol: test ve test paketi listesi. Orta: adımlar. Sağ: **Nesneyi seç, İşlemi seç, Parametreleri gir**.
- `CatalogActions` bugün yalnızca parametre adlarını yazıp `StepDialog` açıyor. Parametreleri doğrudan panelde düzenlenir yap. Mevcut adım seçiliyse değişiklik adıma hemen işlenir; **Yeni adım** modunda **Adımı ekle** ile seçili adımın altına eklenir. Nesne gerektirmeyen eylemlere (bekleme, sayfa açma, değişken, kütüphane, görüntü) aynı panelden ulaşılabilsin.
- Her satırda sıra, işlem, nesne, parametre özeti, zaman aşımı ve sonuç görünür. Sürükleyerek sıralama, çoğaltma, kapatma ve kesme noktası bağlam menüsünde kalır.
- Çalıştırınca **Testler ekranında kal**. Bugün `run` ve `run_event` geçmiş sayfasına atlıyor. Adımlar tek tek Çalışıyor, Geçti, Başarısız, Hata, Çalışmadı durumuna geçer. Başarısız adımın altında beklenen ve gerçek değer, varsa ekran görüntüsü bağlantısı görünür. `step_end` olayında `expected`, `actual` ve `screenshot` zaten geliyor, arayüz yalnızca durumu saklıyor.
- Bir adım değişince eski sonuçlar geçersiz sayılır: "Son değişiklikten sonra çalışmadı".

### Kod görünümü ve otomatik tamamlama

- Tasarımdaki yazım: `ana_sayfa.arama_alani.yaz("seramik kupa", zaman_asimi=10)`. Bunu mevcut çalıştırma çekirdeğine (`Runtime.action`) çevrilen ince bir katman olarak yaz. `action("object.write", "web.apply", ...)` yazımı ve eski dosyalar aynen çalışsın.
- Tamamlama üç aşamalı: nesne, işlem, parametre. Öneriler gerçek katalogdan ve nesnenin türüne göre `capabilities.py` üzerinden gelir. Listede tür, yanda kısa açıklama ve örnek görünür. Yukarı/aşağı, Enter/Tab, Esc ve Ctrl+Boşluk çalışır. Türkçe karakter yazılsa da eşleşir.
- Adım testlerinde kod bugün salt okunur bir önizleme. Kod ile adım listesi iki yönlü eşlensin: kodu `ast` ile ayrıştır, çalıştırarak yorumlama. Değişmeyen adımların kimlikleri korunsun. Kodda adım olarak gösterilemeyen bir yapı varsa (döngü, koşul, fonksiyon) hiçbir şeyi silme: adım listesini son geçerli hâlinde tut, satırı açıkla ve "Python testine dönüştür" seçeneğini sun. Sözdizimi hatası adımları bozmasın.

## Ayarlar

Referans: `14`. Tek pencere: Tarayıcı, Açılış sayfası, Ekran, Tarama kapsamı, Açılır istemler. Bunların altına bugünkü ayarların kaybolmaması için **Görünüm**, **Proje** ve kapalı duran **Gelişmiş** (yerel CDP adresi) bölümlerini aynı biçimde ekle.

- Tarayıcı listesinde yalnızca kurulu ve desteklenen tarayıcılar olsun. Tasarımda Firefox görünüyor ama uygulama Chrome ve Edge destekliyor; Firefox'u ekleme.
- Ekran listesi bağlı monitörlerden gelsin. Bugün yalnızca "Sağ ekran" seçeneği var; kayıtlı ayarı dönüştür.
- Pencere boyutu, uyarı kutuları, konum ve bildirim izinleri, dosya indirme, iframe ve gizli nesne seçenekleri gerçek davranışa bağlansın. Mevcut çerez reddetme ve sessiz profil ayarlarını Açılır istemler altında koru.
- Bir seçenek belirli bir oturum türünde (örneğin CDP bağlantısı) uygulanamıyorsa bunu alanın yanında yaz.

## Kalite

- Metinler Türkçe, kısa ve eylemi söyleyen biçimde. `actions.py` içindeki İngilizce etiketler ve İngilizce hata mesajları kullanıcıya görünmesin. Sayfadan okunan veri çevrilmez.
- Hata mesajı ne olduğunu ve ne yapılacağını söyler. Tarama, açma ve çalıştırma sırasında arayüz donmaz, süren iş görünür ve durdurulabilir.
- Klavyeyle gezinme, görünür odak ve ikon düğmelerinde erişilebilir ad zorunlu.
- 500 nesneli katalogda arama, seçim ve ağaç güncelleme akıcı kalsın. Canlı taramada bütün ağacı yeniden kurma, değişen satırları güncelle.
- `inspector.py` (1550 satır) ve `studio.py` (1366 satır) büyümesin. Dokunduğun bölümleri ekran ve bileşen dosyalarına ayır; ilgisiz yeniden yazım yapma. Yeni çalışma zamanı bağımlılığı ekleme.

## Sıra

1. Başlangıç commit'i, test sonucu, tespitlerin doğrulanması, plan.
2. Tema, yazı tipleri, ikonlar, ortak bileşenler, başlık ve alt şerit.
3. Katalog modeli: kalıcı gruplar, kalıcı değişken adları, dönüştürme, geri alma.
4. Nesneler ekranı ve eksik eylemler.
5. Kayıt ekranı.
6. Testler ekranı ve yerinde sonuçlar.
7. Kod katmanı, iki yönlü eşleme, otomatik tamamlama.
8. Ayarlar ve taşınan özellikler.
9. Uçtan uca kontrol, belgeler, `CHANGELOG`.

Her fazın sonunda uygulama açılabilir durumda olsun, testler geçsin ve ayrı bir commit at.

## Doğrulama

- Mevcut testleri koru. Düzen değiştiği için bozulan bir testi yeni arayüze uyarla ama kontrol ettiği davranışı zayıflatma. Gerekçesiz test silme veya atlama yapma.
- Yeni testler: v1 katalog dönüşümü; grup taşıma, silme, geri alma; değişken adının kalıcılığı; kayda devam etme; erken biten bekleme; renk, görsel ve medya eylemleri; koddan adıma ve geri dönüşümde kayıpsızlık; tamamlama aşamaları; sonuçların Testler ekranında görünmesi.
- Uçtan uca senaryoyu `examples/demo_web_app` üzerinde, internet gerektirmeden otomatik test yap. Arama alanı ve ürün bağlantısı yoksa örneğe ekle.
- Her ekranın görüntüsünü koyu ve açık temada, 1440×900 ve 1280×720 boyutunda al. PNG'lerle yan yana karşılaştır, farkları düzelt. 820×520 boyutunu ve %125 ölçeği de kontrol et.
- Çalıştıramadığın kontrolü yapılmış gibi yazma.

Sonunda bana şunları yaz: ne değişti, uçtan uca senaryonun sonucu, test sayıları (önce ve sonra), tasarımdan bilerek ayrıldığın yerler ve nedenleri, kalan eksikler.
