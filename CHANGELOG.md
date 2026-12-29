# Changelog

## 0.8.2

- **Eski testler**: kimliği her ziyarette değişen sayılar taşıyan nesneler 0.8.0 ve 0.8.1’de bulunamıyor, eski testler süre sonunda hata veriyordu. Düzeltildi.
- **Tek nesne ağacı**: web sayfaları ve Windows uygulamaları aynı listede durur. Soldaki kutu yalnız nerenin taranacağını seçer. Kayıt’ta, Testler’de ve adım panelinde ikisi birlikte listelenir, test tarayıcı açmadan da başlayabilir.
- **Kayıt**: seçili adımlar tek başına çalıştırılır (**Yalnız seçili adımları çalıştır**) ve **adım setine** dönüştürülür. Taslağa adım seti de eklenir.
- **Yedekli adım**: tıklama, yazma, okuma ve bekleme adımlarına **Yedek ekle** ile ikinci bir nesne veya görsel verilir. Asıl hedef yoksa yedeği kullanılır, sonuçta bunu yazar.
- **Yerleşik adlar**: Koşul (If), Değilse (Else), Sağlanırsa (Then), Döngü (Loop), Alternatifler (Switch / Case).
- **Yıldızlı işlemler**: işlem listesinde yıldıza basılan işlem hep en üstte durur.
- **Videoda hata açıklaması**: hatalı adıma gelince ne olduğu videonun altında kısaca yazar, fare üzerine gelince kaybolur.
- **Aranan buydu**: hatalı adımın sonucunda ve raporda aranan görsel veya nesne gösterilir.
- **Test bildirimi** Windows 10’un eski sürümlerinde de çıkar. Orada görsel aranırken kısa süre kaybolup geri gelir ve ekran videosunda görünür.
- **Koşum’dan teste**: adımın adına tıklayınca veya sağ tıkta **Testte bu adıma git** deyince o adım açılır, sol üstteki **Koşuma dön** aynı yere geri getirir. Test setlerinde de aynıdır.
- **Boyut aralığı**: görselin hangi boyutlarda aranacağı seçilir (%25 – %400, başlangıçta %75 – %150).
- **Simge karşılaştırma**: iki grup, simgelerinin şekli ve rengiyle de karşılaştırılır. Önceden yalnız renk ve yazı karşılaştırılıyordu.

## 0.8.1

- **Test bildirimi**: test koşarken ekranın altında hangi testin kaçıncı adımında olunduğu, ne yapıldığı ve neyin beklendiği görünür. Tıklamalar içinden geçer; ekran görüntüsünde ve videoda çıkmaz. **Ayarlar > Genel** içinden kapatılır. Windows 10’un 2004 öncesi sürümlerinde açılmaz.

## 0.8.0

- **Benzerler grubu**: kameradaki işaretler veya listedeki satırlar gibi birbirine benzeyen nesneler **Benzerleriyle grupla** ile tek satırda toplanır. İçindekiler ayrı ayrı durur, hiçbiri silinmez. Sonradan gelen benzerleri gruba kendiliğinden girer.
- **Tarife uyana tıkla**: "yazısı Kamyon, rengi kırmızı olan" gibi seçilir. Uyan yoksa benzerine tıklanmaz, neler olduğu söylenir.
- **Sayma ve karşılaştırma**: grupta kaç öğe olduğu, her renkten kaç tane olduğu (`2 kırmızı, 1 yeşil, 4 mavi`) ve iki grubun birbirini tutup tutmadığı kontrol edilir.
- **Yanlış nesneye tıklama** giderildi: canlı listede silinen satırın yerine kayan komşusu artık onun yerine kullanılmaz.
- **Dil değişince düğmeler**: İngilizce alınan simge düğmesi sayfa Türkçeye geçince de bulunur. Yazısı panelin ters hâlde olduğunu söylüyorsa kendiliğinden kullanılmaz, önerilir.
- **Hâllerini birleştir**: aynı düğmenin açık, kapalı, Türkçe ve İngilizce hâlleri tek tıkla tek nesne olur. Altı nesneye kadar elle de birleştirilir.
- **Aç veya kapat**: paneli istenen hâle getirir, zaten o hâldeyse tıklamaz.
- **Görsel grubu**: birden çok görsel tek adımda birlikte aranır, hangisi bulunursa işlem onunla yapılır. Depo ekranında ve adımın içinde **Görsel ekle** ile oluşturulur, oklarla gezilir (`2 / 3`). Her görselin kendi tıklama noktası vardır.
- **Aynı adlı nesneler** adımlarda ve sonuçlarda yerleriyle yazılır: `Kaydet · Kargo`, `Kaydet · Teslimat adresi`. Ağaçta grubun adı değişince yazı da değişir.
- **Adım paneli** üç bölüm oldu: **Neyin üzerinde?**, **Ne yapılacak?**, **Ayrıntılar**. Nesne gerektirmeyen işlemde ilk bölüm çıkmaz. Kalabalık işlem listeleri ara başlıklarla bölündü.
- **Adım listesi** aynı sırayla okunur: tür, neyin üzerinde, ne yapılacak, sonuç, görüntü. İşlem ile seçeneği arasında ok vardır, bekleme süresi açık sarı yazılır.
- **Alırken ad verme**: görsel veya bölge çizildiğinde yanında ad kutusu çıkar. Yazmaya başlamak yeter, Enter kaydeder.
- **Görseldeki yazı**: **Görseldeki yazıyı oku** ve **Görselde bu yazı var mı** eklendi. Görsel seçiliyken yalnız görselle yapılabilen işlemler listelenir.
- **Kod görünümü** isteğe bağlı oldu. Testler adımlarla açılır, isteyen menüden **Görünüm > Kod görünümü** veya **Ayarlar > Genel** ile açar.
- **Kısayollar bulunduğun ekrana göre çalışır**: **F5** Testler’de testi, Kayıt’ta taslağı, Koşum’da son testi çalıştırır, Nesneler’de sayfayı tarar. **F6** durdurur. **Ctrl+1** tıklayarak seçer, **Ctrl+2** çoklu seçer, **Ctrl+3** canlı tarar.
- **Sağ tık menüsü** test akışını kurar: **Bir koşula bağla**, **Seçeneklere bağla**, seçeneklerin üzerinde **Seçenek ekle**. Durak zaten listenin üstündeki düğmede olduğu için menüden kalktı.
- **Kısa satırlar**: `Açılana kadar bekle`, `max. 10 sn`. Süre yazısı daha okunur.
- **Dinleme sesi**: ses kaydını ve videoyu dinlerken ses kısılıp açılır. Kayıt değişmez.
- **Açılışta son proje**: Xtudio en son çalışılan projeyle açılır. **Ayarlar > Genel** içinden projesiz açılacak şekilde değiştirilir.
- **Giderilen hatalar**: ekranın altında kalan düğmede **Tıkladıktan sonra sayfa değişmeli** yanlışlıkla geçiyordu. Ses aygıtı olmayan bilgisayarda ses kaydını açmak hata veriyordu. Ses kaydı penceresi art arda açılınca uygulama kapanabiliyordu. Son adımdaki indirme tıklamadan biraz sonra başlıyorsa veya sunucu geç yanıt veriyorsa dosya kaydedilmeden test geçti sayılıyordu. Proje açık değilken zamanlı testlerdeki **+** hata veriyordu. Testler arasında gezerken bir an küçük pencereler beliriyordu. Açık menü başka programın önünde kalabiliyordu. Zamanlama menüsü açıkken liste yenilenirse veya bölge alınacak pencere kapanırsa hata çıkıyordu.

## 0.7.2

- **Yazısı değişen düğme ve sekmeler**: yalnız sayısı değişen nesne (`3 dakika` → `6 dakika`) ve yanındaki değer değişen sekme kendiliğinden bulunur.
- **Göster / gizle düğmeleri**: iki hâli de ayrı nesne olarak alınır, ikincisini almak ilkini ve onu kullanan adımları değiştirmez. **Aynı düğme olarak birleştir** ikisini tek nesne yapar.
- **Görünürse tıkla** yalnız düğmenin üzerinde istenen yazı varken tıklayabilir. Paneli açık tutmak için uygundur.
- **İlk uygun olanı yap**: içindeki seçeneklerden ilk yapılabileni yapar, kalanları atlar.
- **Bunu kullan** ile seçilen benzer nesne artık iki yazısıyla da tanınır. Aynı yerde duran nesne önce önerilir.
- **Ses kaydı**: bilgisayardan çıkan ses kaydedilir (mikrofon dinlenmez), testte aynı sesin çalıp çalmadığı kontrol edilir. Dalga üzerinde kırpılır, dinlenir ve denenir.
- **Tek uygulamayı dinleme**: ses kontrolü ve ses kaydı bütün bilgisayarı, yalnız testin tarayıcısını veya seçilen bir uygulamayı dinler.
- **Hangi uygulama?** alanında listeden seçilen uygulama kaydedilmiyor, adım bütün bilgisayarı dinliyordu. Düzeltildi. Bu alanı daha önce listeden seçtiysen adımı açıp yeniden seç.
- **Kalan değişken adı**: değer okuyan bir adım başka bir işleme çevrilince değişken adı adımda kalıyor, sonuçta uzun bir metin görünüyordu. Artık ad silinir. Eski adımlarda alan görünür ve temizlenebilir.
- **Kontrolü olmayan test**: hiçbir şeyi kontrol etmeden geçen testte bunu söyleyen bir uyarı çıkar.
- **Windows sesini kontrol et**: sesin en az kaç saniye süreceği seçilebilir. Sonuçta sesin hangi uygulamadan ve kaç saniye sonra geldiği yazar.
- Ses kontrolü olan testler tarayıcı gizliyken de sesi duyar.
- **Tüm testleri çalıştır**: listedeki her test bir kez çalışır. Setler ve zamanlamalar ayrıca çalışmaz. Zamanlamada da **Tüm testler** seçilebilir. Komut satırında `--all`.
- **Ortak adımlar** adı **Adım setleri** oldu. Teste eklemek için **Adım ekle** menüsünde **Adım seti ekle** var.
- **Boş teste adım eklemek** artık tarayıcı açma adımlarını kendiliğinden eklemez.
- **Videoda ses**: testin tarayıcısından ve kullandığı programdan çıkan ses ekran videosuna girer. Başka programların sesi girmez.
- **Videoyu izle** test sayfasında yazılı düğme oldu. Koşum listesinde videosu olan çalıştırma video simgesiyle görünür.
- **Hata iletileri**: Python'un ham hata yazıları gösterilmez. Xtudio'dan kaynaklanan hata açıkça söylenir ve hata raporuna yazılır.
- **Görseller** sekmesinin adı **Depo** oldu: görseller, bölgeler ve sesler bir arada.
- Ekran videosu açıkken kodla yazılmış testin nadiren `list.remove(x)` hatasıyla bitmesi giderildi.
- Adım sürüklerken liste üst ve alt kenarda kendiliğinden kayar.

## 0.7.1

- **Başka bilgisayarda "Typelib different than module" hatası** giderildi. Görsele tıklama, Windows nesneleri, fare ve klavye adımları bu yüzden çalışmıyordu. Gerekli dosya artık her bilgisayarda yerinde üretilir.
- **Tarayıcı açılırken "Failed to find browser context" hatası** giderildi. Şirket ayarıyla yalnız gizli pencere açan tarayıcıda da tarama, kayıt ve testler çalışır.
- **Ağ sürücüsündeki profil klasörü**: şirket kullanıcı klasörünü ağa taşıdıysa test tarayıcısının bilgileri bu bilgisayarın diskinde tutulur. Chrome'un ağ sürücüsü uyarısı çıkmaz.
- **Benim açık tarayıcımda** seçeneği Chrome veya Edge 144 ister. Tarayıcı daha eskiyse Xtudio bunu söyler ve ne yapılacağını gösterir.

## 0.7.0

- **Excel**: `.xlsx` dosyası olduğu gibi veri dosyası olur. İlk görünen sayfa okunur, ilk satır sütun adlarıdır.
- **PDF**: **PDF yazısını oku** ve **PDF’te yazı var mı** adımları indirilen faturayı veya raporu kontrol eder.
- **API**: **API isteği gönder** ve **API yanıtını kontrol et** adımları bir servisi tarayıcı açmadan dener. Başlıktaki anahtarlar raporda ve günlükte görünmez, servis başka bir siteye yönlendirirse oraya gönderilmez.
- **Koşu videosu** bütün test için tek MP4 dosyasıdır ve adıyla anlaşılır: `2026-12-28 00.48.16 Deneme.mp4`. Görüntünün altında o anki adım yazar. İzlerken yukarı ve aşağı ok bir önceki ve sonraki adıma geçer.
- **Ekran videoları klasörü** sol üstteki menüden açılır, yanında kapladığı yer yazar. Dosyalar silinebilir veya taşınabilir; sonuçlar bozulmaz.
- Test silinirken sonuçlarının ve videolarının da silinip silinmeyeceği sorulur. Video, sonucu silmeden tek başına da silinir.
- **Yazı boyutu** Ayarlar, Genel bölümünden 10 ile 18 arasında seçilir.
- **Hata mesajları** işleme göre yazıldı: ne olmadığını, ne yapılabileceğini ve sorunun testten mi, siteden mi, bilgisayardan mı, uygulamadan mı geldiğini söyler.
- İşlem araması günlük sözlerle de bulur (fatura, mobil, veri, python, parola). Tek kalan ada uymayan arama seçimi bozmaz.
- **Günlük ve hata raporu**: günlük en çok 4 MB yer tutar, parolalar yazılmaz. Beklenmeyen bir hatada rapor dosyası kaydedilir. Klasör Yardım menüsünden açılır.
- **Adım paneli**: dosya alanına bilgisayardaki bir yol yapıştırılınca dosya projeye kopyalanır. Boş alan uyarısı alan elden geçtikten veya **Kaydet**’e basıldıktan sonra çıkar. Nesne listesi klavyeyle de gezilir.
- **Bellek**: çok çekirdekli bilgisayarda her süreç 700 MB'a kadar daha az bellek ayırır.
- Yarıda kalan geçici tarayıcı klasörleri bir gün sonra kendiliğinden silinir. Ayarlar pencere kapanırken hemen diske yazılır.

## 0.6.0

- **Güncelleme**: yeni paketteki `Kur.bat` kurulu Xtudio'yu bulur, önce yedek alır, yalnız programı değiştirir ve dener. Bir şey ters giderse eski sürüm geri gelir; istenirse bir önceki sürüme dönülür.
- **Proje yapısı sabitlendi**: hangi bilginin nerede durduğu `docs/PROJE_YAPISI.md` içinde yazılıdır. Eski projeyi açmak hiçbir dosyayı değiştirmez, bilinmeyen alanlar korunur. Daha yeni sürümün projesine dokunulmaz.
- **Site bilgileri**: tarama, sayfanın neyle yazıldığını ve nesnelerin neden görünmediğini site ve sayfa nesnesine yazar. **Bilgileri kopyala** ile gönderilir.
- Kendi adıyla yazılmış tıklanabilir parçalar (`<urun-karti>` gibi) da nesne olarak görünür. Okunamayan bir gömülü sayfa taramayı durdurmaz.
- **Koşu videosu**: test çalışırken ekran çekilir, test geçmezse saklanır. Ayarlardan her testte saklanması veya hiç alınmaması seçilir. Uygulamanın içinde oynatılır, sarılır, adımlar çubukta görünür. Dakikası yaklaşık 1 MB yer tutar.
- **Kayıtlı parolalar**: parola Windows hesabınla şifrelenir, yalnız kaydedildiği yerdeki gizli parola alanına yazılır; raporda ve günlükte görünmez.
- Kontroller yanlışlıkla "Geçti" demez: yazılan değer geri okunur, liste ve onay kutusu işlemleri doğrulanır, geç değişen sayfa beklenir.
- Yarıda kesilen koşunun biten testleri kaybolmaz. Donan sayfada da Durdur ve süre sınırı çalışır.
- Dışarıda değişen dosya sorulmadan ezilmez. Bozuk dosya kenara alınır ve söylenir. Aynı proje iki pencerede açılırsa uyarılır.
- Uzun testler, çok koşumlu projeler ve ayarları kaydetme belirgin biçimde hızlandı.

## 0.5.0

- **Koşum** listesi kalabalıklaşınca günlere, eski sonuçlar aylara ayrılır. Son gün açık gelir, bir günün sonuçları birlikte silinebilir.
- **Nesneler** ağacında site ile ana sayfası tek satırdır; diğer sayfalar altında durur.
- Görüntü alınırken sayfa artık titremez. Bir iki piksellik boyut farkı görsel karşılaştırmayı bozmaz.
- **Önceki sayfaya dön** adımı sayfa hafızadan açılınca boşuna beklemez; dönülecek sayfa yoksa bunu söyler. Sitenin o anda yenilediği nesne yeniden bulunur.
- **Bakılacak görüntüler**: sayfanın, nesnenin veya ekranın bir bölgesinin görüntüsünü alan adıma soru yazılır. Test bitince görüntüye bakıp **Uygun** veya **Sorunlu** dersin, yorum eklersin; karar rapora da geçer.
- **Tablolar**: satır ve sütun, içindeki yazı veya başlıkla seçilir; satırdaki düğmeye tıklanır. **Dosyaya satır ekle** okunan değerleri CSV dosyasında biriktirir. Görsel arama adımlarında en az eşleşme yüzdesi seçilir.
- Kalabalık sayfalar çok daha hızlı taranır; 300 satırlık bir tablo yaklaşık yarım saniyede okunur.
- **Tek sayfada çalışan siteler**: sayfa içindeki pencereler ile sol ve sağ paneller ayrı gruplanır. React gibi araçlarla yazılmış tıklanabilir öğeler ve haritadaki işaretler görünür. Adres sayfa yenilenmeden değişse de sayfa yeniden açılmaz.
- **Nesnenin bir noktasına tıklama**: tek parça çizilmiş harita veya canlı görüntüde tıklanan nokta kayda geçer ve aynı noktaya tıklanır. **Sayfaya git** adımında sayfa zaten açıksa olduğu gibi bırakılabilir.
- **Sayfa geçişini bekle** adımı elle de eklenir: tıklamadan sonra açılan adresi kontrol eder, istenirse yanlış sayfada hata verir. Yeni adımlar: sayfanın yüklenmesini veya bir yazıyı bekle, sonraki sayfaya git, diğer sekmeleri kapat, klavyeden yaz, fare tekerleğini çevir, basılı tut, orta tuşla ve Ctrl, Shift veya Alt ile tıkla, uyarı kutusunun yazısını oku ve kontrol et, sayfayı PDF olarak kaydet, dosya var mı.
- **Hep aynı sekmede devam et** ayarı: açıkken test yeni sekme açmaz, son kullandığı sekmede sürer. Test ayarlarından da seçilir.
- **Nesne ağacı** çoklu seçimi destekler: birlikte taşınır, gruplanır, silinir. Ada göre sıralama, grubu dağıtma, nesneyi sayfada yeniden seçme, kullanan testleri görme ve kendi CSS veya XPath seçicini yazma eklendi.
- Proje açılınca **Görseller** hemen listelenir. Boş ekranlar aynı düzendedir.
- **Kurulumsuz paket**: `Xtudio.exe` çift tıklanınca açılır. Python, gerekli Windows kitaplıkları, yedek tarayıcı ve yedek yazı okuyucu paketin içindedir.
- Tarayıcıda çeviri, parola, bildirim, konum, eşitleme ve "denetleniyor" uyarıları sayfanın önüne gelmez; çerez pencereleri reddedilir. Kendi tarayıcında çalışırken adres ve bağlantı seçilen tarayıcıya (Chrome veya Edge) göredir.
- **Kaydedildi** yalnız gerçekten değişen bir şey olunca yazar. Bağlı olmayan ekrana ait arama bölgesi eldeki ekrana uyarlanır.
- **Koşum** listesinde setler testleriyle birlikte tek kart olarak görünür, ok da açar. Yer değiştiren düğmeler kayarak yerine gider.
- Uygulamanın ve projenin adı Xtudio oldu. Eski adla kayıtlı ayarlar ve taslak ilk açılışta bir kez taşınır, eski kopya silinmez. Pencere, görev çubuğu ve masaüstü kısayolu uygulamanın logosunu kullanır (`scripts/desktop_shortcut.py`).
- **Nesneler** tek panelde sayfadan okunan bilgileri, türüne göre işlemleri ve teknik özellikleri gösterir. Gruplar kalıcıdır; ağaçta taşıma, silme ve geri alma vardır. Değişken adları kalıcıdır ve elle değiştirilebilir.
- Yeni kontroller: durum, değer, renk, görsel karşılaştırma, medya süresi ve ses düzeyi.
- **Kayıt** kaldığı yerden devam eder, adımlar yerinde düzenlenir, bekleme sonraki nesne görününce bitebilir, taslak uygulama kapanınca kaybolmaz. Tıklamanın açtığı sayfa, aranan metin düzenlense de izlenir.
- **Testler** adımları, düzenleme panelini ve sonuçları aynı ekranda gösterir. Satırlar hep aynı yüksekliktedir; hatanın nedeni listenin altında yazar.
- **Kod** görünümü adımlarla iki yönlü eşlenir: `ana_sayfa.arama_alani.yaz("kupa")`. Nesne, işlem ve parametre tamamlaması vardır. Adım listesine sığmayan kod ayrı bir Python testine dönüştürülür.
- **Ayarlar** ve **Yardım** uygulamanın içinde sayfa olarak açılır. Ekran, pencere boyutu, kalıcı oturum, tarama kapsamı, uyarı kutuları, izinler ve indirmeler gerçek davranışa bağlıdır. "Sağ ekran" ayarı seçilen ekrana dönüşür.
- **Dil** Ayarlar’dan Türkçe veya İngilizce seçilir ve uygulama yeniden açılınca değişir. Koddaki işlem ve parametre adları iki dilde de aynıdır.
- **Görünüm** tek koyu temadır. Yumuşak renkler, yuvarlak köşeler ve ortalanmış düğmeler ortak bir tasarım diline bağlıdır (`docs/DESIGN.md`). Açık tema ve ölçek ayarı kaldırıldı. Yazı tipi Ayarlar’dan seçilir; yazı tipleri lisanslarıyla uygulamanın içindedir.
- **Görseller** ekranı arama görsellerini, tıklama noktasını, eşleşme yüzdesini ve arama bölgelerini yönetir.
- **Koşum** ekranı geçmiş çalıştırmaları adımları ve ekran görüntüleriyle saklar. Sonuç yeniden çalıştırılır, HTML, ZIP, CSV, XML veya JSON olarak dışa aktarılır, istenirse silinir. HTML raporu uygulamanın dilindedir.
- **Adım ekleme** boş adım veya hazır adımla yapılır. İşlemler tarayıcı, sayfa, kontrol, bekleme gibi gruplara ayrılır ve aranabilir. Tarayıcı kapatma, yenileme, geri dönme, pencere durumu, çerez temizleme, klavye tuşu, sayfada yazı, adres ve başlık kontrolü eklendi.
- Sağ tık menüsü ve **Adım ekle** yanındaki ok yeniden açılır; eksik bir simge ikisini de durduruyordu. Durak ve bitiş adım çubuğunda düğme oldu.
- Durak ve bitiş düğmeleri seçili adımın altına işaret koyar; durak satırın solundan da eklenip kaldırılır, bitiş yalnız çubuktaki bayrak düğmesindedir. İşaret koyunca liste yerinde kalır. Devre dışı adım soluk görünür, çalıştırmadan sonra **Atlandı** yazar; sırası gelmeyen adımın sonucu boş kalır. Sonuç yazıları dar pencerede de okunur. Sağ tık menüsündeki eklemeler **Ekle** altındadır.
- **Bölgeler** statik veya bir pencereyle taşınan dinamik olabilir. Arama bölgesinde tüm ekranlar ve her ekran seçilebilir. **Ekranda ara** sırasında uygulama ekrandan çekilir.
- Kayıt bağlantı hatasıyla bitse de taslak kaydedilir ve ekran **Kaydedildi** durumuna geçer. **Teste aktar** sağ altta, Python seçenekleri taslağın **…** menüsündedir.
- **Taslak** her projeye ayrıdır. Projesiz kaydedilen taslak projeye taşınabilir. **Taslağı sil** **…** menüsündedir.
- **Koşum** nesneleri Testler ekranındaki adlarıyla yazar. Ortam seçimi yalnız birden çok ortam varsa görünür. CDP adresi ve tarayıcı profili **Tüm ayarlar** içindedir.
- **Test setleri** test paketlerinin yerini aldı. Test listesi ağaçtır, seçilen testlerden set oluşturulur, set ekranı ilerlemeyi test ve adım düzeyinde canlı gösterir.
- **Zamanlanmış koşular** bir testi veya seti seçilen gün ve saatte çalıştırır; istenirse Windows Görev Zamanlayıcı ile Xtudio kapalıyken de.
- **Koşum** kısmi ve durdurulan denemeleri tek satırda toplar, birden çok sonucu birlikte siler.
- **Tarayıcı** test bitince açık kalır, sonraki test aynı sayfadan sürer. Kullanıcının kendi açık tarayıcısında çalışma seçeneği eklendi. "Ekranı kapla" ayarı uygulanır, uyarı çubuğu çıkmaz, kapanan tarayıcı kayıt başlatılınca kendiliğinden açılır.
- **Kayıt** pencereyi büyütmeyi, sayfa yakınlaştırmasını ve sekme kapatmayı da adım olarak yazar.
- **Test hataları** adım listesinin altında yazar ve oradan kopyalanır; alt çubuk uygulama hatalarına ve çalıştırmayı engelleyen sorunlara ayrıldı. Sonuç etiketine tıklayınca nedeni, çözüm önerisini, ekran görüntüsünü ve teknik ayrıntıyı gösteren pencere açılır.
- Nesneler ekranında yeniden adlandırma ve silmeyi durduran `'Combo' object is not callable` hatası düzeltildi.
- **Sonuç penceresi** yeniden düzenlendi: solda ne olduğu, nedeni ve çözümü, sağda ekran görüntüsü. İşaretin yazısı görüntünün boş bir yerine, her zaman aynı küçük oranda yazılır; geçen adımda yalnız çerçeve görünür.
- **Test listesi** tek ağaç oldu: testler, ortak adımlar, test setleri ve zamanlı testler. Sağ tıkla eklenir, sürükleyerek sıralanır, setler arasında taşınır ve zamanlanır.
- **Yerleşim** sadeleşti: set ayarları iki sütunda, menüler en çok iki katlı, boş sayfalar aynı düzende.
- **Koşul ve tekrar** adımları kod yazmadan eklenir: nesne görünüyorsa, sayfada yazı varsa, değer uyuyorsa, değilse; belirli sayıda, listedeki her değer veya dosyadaki her satır için. İç içe kullanılabilir, kod görünümünde `if` ve `for` olarak yazılır. Okunan değer adıyla saklanıp sonraki adımlarda kullanılabilir.
- **Hatanın kaynağı** yorumlanır: adım son geçtiği koşuyla karşılaştırılır ve sorunun sitede, sayfada, görselde, testte, bilgisayarda veya Xtudio'da olduğu öneriyle birlikte yazılır. Kesin olmayan yorum **Büyük olasılıkla** diye başlar. Kalan adımın sayfa adresi, tarayıcı hataları ve yanıt vermeyen istekleri **Teknik ayrıntı** altında saklanır.
- **Yeri değişmiş** nesne bulunduğunda adım işaretlenir; yeni yeri yalnız onay verilince kaydedilir, eskisi yedek kalır.
- **Kararlılık denemesi** testi arka arkaya çalıştırır ve bazen kalan adımları gösterir. **Tıkla** adımında istenirse tıkladıktan sonra sayfanın değişmesi de aranır.
- **Ortak adımlar** bir kez yazılır, her testte tek adım olarak kullanılır. Seçili adımlar sağ tıkla ortak adıma dönüşür; seçilen testlerin başına birlikte eklenir. Hata, içindeki adımın adıyla gösterilir.
- **Sayfadaki benzer nesneler**: bulunamayan nesneye benzeyenler hata penceresinde listelenir, **Bunu kullan** ile adıma bağlanır. Ekran görüntüleri arasında ok tuşlarıyla gezilir.
- Hata yorumları gerçek sitelerde denenerek düzeltildi: gizli, salt okunur, geç gelen ve listeden kalkan nesneler ayrı ayrı söylenir; geç gelende gereken bekleme süresi yazılır. **Tıkladıktan sonra sayfa değişmeli** kontrolü artık hiç çalışmayan düğmeyi de yakalar.
- **Test ve set ayarları**: her testin ve setin kendi tarayıcısı, penceresi (tam ekran, yarım ekran), görünürlüğü, yakınlaştırması, oturumu, hızı ve bekleme süresi olabilir. Yarım kalan test istenirse baştan denenir; tutmayan kontrol yeniden denenmez.
- **Ekrandaki yazı** Windows'un kendi okuyucusuyla bulunur, tıklanır ve kontrol edilir; ek program gerekmez. **Görünürse tıkla** adımı bazen çıkan pencereler içindir.
- **Nesne bulma**: yeri değişen nesne metni ve adresinden yeniden bulunur, sayfa değişirken yapılan arama hata sayılmaz, yenilenen nesne yeniden seçilir. Gizli çalışan tarayıcı görünür olanla aynı boyutta açılır.
- Hata sonucunda aranan yer ekran görüntüsünde işaretlidir, görüntü tıklayınca öne gelir ve tekerlekle yakınlaşır. Pencereler dışarı tıklayınca veya Esc ile kapanır.
- Nesne, değişken ve sayfa adları kısaldı. Testler ve setler ayrı bölümlerde listelenir. Zamanlama penceresi yeniden düzenlendi.
- Yazılar daha yumuşak ve bir kademe kalın çizilir, varsayılan yazı tipi Figtree oldu.
- Bütün simgeler Xtudio için yeniden çizildi: gri çizgi, sarı vurgu. Üst menüdeki ekranlar da simge aldı.
- **Çoklu Seç** Nesneler ekranında durdurulana kadar tıklanan her nesneyi listeye ekler. Tıklayarak seçerken nesne ince, ait olduğu grup kesik çizgiyle çerçevelenir.
- **Eksik görseller** proje açılınca ve çalıştırmadan önce bildirilir. Taslak görselin hangi projeden geldiğini bilir; teste aktarınca veya yapıştırınca görsel de projeye kopyalanır.
- **Hatada dur** veya **Hatada devam et** seçilebilir. Ekran görüntüsü adımın sayfasını veya hep tüm ekranı kapsar.
- İpuçları iki saniye bekleyince, yuvarlak köşeli çıkar. Tuş adları Ctrl, Shift ve Alt olarak yazılır.
- **İşlem seçici** arama, sık kullanılanlar ve gruplardan oluşan tek listedir.
- **Ekrandan alma** seçimi korur: sağ tık tıklama noktasını, dışına sürükleme yeni alanı, Enter veya Boşluk kaydı yapar. Görseller kodda `proje_adi.image_1` olarak görünür, eski adlar çalışır.
- **Vurgulama** rengi ve süresi Ayarlar’dan seçilir; daha iyi eşleşen görsel daha koyu gösterilir. Farklı boyutlarda arama adımda da seçilebilir.
- Bildirime tıklamak ilgili adımı, sayfayı veya nesneyi açar. Başka bir test masaüstünü kullanırken başlayan test artık nedenini yazar; önceden sessizce kapanıyordu. Beklenmeyen hatalar alt çubukta görünür ve `logs/errors.log` dosyasına yazılır.
- **Durak** testi bekletir ve kaldığı yerden sürdürür. **Testi bu adımdan sonra bitir** ise sonraki adımları hiç çalıştırmaz.
- **Adım değişiklikleri** Kaydet ile işlenir. Başka adıma veya ekrana geçince kendiliğinden kaydedilir. Geri alınan veya yinelenen iş alt çubukta yazar.
- **Tarayıcı ayarları** tam ekran, sayfa yakınlaştırması, tercih edilen dil, açık veya koyu görünüm ve sertifika seçeneğini de içerir. **Çalıştırma** bölümü arka planda çalışma, hız, ekran görüntüsü ve saklanacak sonuç sayısını belirler.
- Sorular, uyarılar ve küçük formlar Windows penceresi yerine uygulamanın içinde açılır. Yalnız dosya ve klasör seçicileri Windows'a aittir.
- Nesne ağacında seçili nesnenin bağlı olduğu site, sayfa ve grup renkle belirir.
- Proje klasörü sadeleşti: arayüz, proje ve tarayıcı kodu ayrı klasörlerdedir, yardımcı komutlar `scripts/` içindedir. Sürüm numarası `app/identity.py` dosyasındadır.
- Pencere kenarlarından ve köşelerinden boyutlandırılır. Proje menüsü sekmelerin yanındadır.
- Adımlar testte ve taslakta araya eklenebilir, silinebilir, testler ile taslaklar arasında kopyalanabilir. Kayıt, seçili adımdan sonrasına yapılabilir.
- **Tıklayarak seç** yeni adımın nesnesini ve işlemini tarayıcıda tıklanan öğeden alır. Dosya, klasör ve program alanlarında gezgin ve yol tamamlama vardır.
- Renk ekrandan damlalıkla alınır ve adımda renkli gösterilir, görselin küçük önizlemesi tıklanınca büyür.
- **Davranış değişikliği** Renk kontrolü, tolerans veya benzerlik verilmemişse en az %90 benzerlik arar. Kayıtlı `tolerance` değerleri aynen çalışır.
- Ağaçta bir dalı yeniden adlandırmak alttaki değişken adlarını ve kod dosyalarını da günceller. Site düğümünün adı ve değişken adı düzenlenebilir. Aynı adlı sayfalar adresleriyle ayrılır.
- Sayfa stillerini ad olarak alan ve benzer renk düğmelerini seçicisiz bırakan kayıt hatası düzeltildi.
- Hata iletileri uygulamanın dilindedir. Çalıştırıcı, süre sonunda başarısız olan doğrulamayı ERROR yerine FAIL olarak bildirir.
- **Adım alanları** seçilen işleme göre değişir: pencereyi küçültmek için koordinat, taşımak için boyut sorulmaz. Açık pencereler ve çalışan uygulamalar listeden seçilir, kısayol tuşlara basılarak yazılır, ekrandaki nokta gösterilerek alınır, kütüphane işlevinin her değeri ayrı kutudadır.
- Fareye çift tıklama, sağ ve orta tuş, üzerine gelme, sürükleme ve tekerlek işlemleri; panoya okuma ve yazma seçimi eklendi.
- Kayıt sırasında tarayıcı kapatılırsa son adıma **Tarayıcıyı kapat** eklenir.
- Çalışmayan işlemler düzeltildi: çerez ve depolama işlemleri, ekrandaki yazıya tıklama, Windows kısayolları, çift tıklama, yüzdeyle yapılan görsel karşılaştırmalar, sayı karşılaştırmaları ve programı seçenekle açma. Nesne sayfada yokken “devre dışı” veya “işaretsiz” kontrolü artık geçmez.
- Test listesi içeriğine göre genişler, boş başlıklar gizlenir, sayılar birimiyle yazar. Menü ve küçük yazılar daha kalındır.
- **Zamanlı testler** sol panelin altında kendi alanında durur. Birine tıklayınca bütün zamanlamalar ortada, ayarları sağda açılır; ayrı pencere kalktı. Test listesi sırası: test setleri, testler, ortak adımlar.
- **Koşul ve tekrar** adımları ok ile açılıp kapanır, içindeki adımlar ağaç gibi içeriden başlar. Sağ paneldeki **İçine adım ekle** ve **Alttaki adımı içine al** düğmeleri içini doldurur.
- Adım listesinin sütunları yazıya göre genişler, başlıktaki kenarından sürüklenir ve seçtiğin genişlik hatırlanır. Kenara çift tıklamak ilk hâline döndürür.
- **Görseli kaldır** adımı boşaltır ve bütün işlemleri yeniden açar. **Görsel ayarları**ndan geldiğin adıma tek düğmeyle dönülür. Videoda görsel aranırken bağlı kameralar adıyla listelenir.
- Kayıt yapılırken ve test koşarken üstte akan renkli bir şerit görünür.

## 0.4.3

- Recording captures clicks immediately after a document changes and keeps linked headings associated with their actionable links. An implicit submit from Enter is recorded once.
- Browser settings can suppress Chrome and Edge prompts in temporary Studio profiles and reject optional cookies in supported website banners without adding recording steps.
- Headed test runs use the right-monitor preference.

## 0.4.2

- Opening a browser leaves the catalog idle. Compact scanning keeps visible controls and groups scanned pages under their site, with a detailed scanning option in Settings.
- The project stores the accumulated catalog and can reopen an object's recorded page when an action needs it.
- Recording keeps the actions captured before a browser closes and can replay the resulting draft in a fresh browser session.
- One settings window groups browser, scan, appearance and project preferences. Test editors offer a catalog action panel and Python completion for action names, object names and parameters.

## 0.4.1

- Web scanning focuses on actionable and readable controls and uses HTML identifiers for unnamed targets and variable names.
- Live scanning tracks updated and removed elements while preserving catalog references.
- Web operations scroll to the verified target and show a thin yellow outline before acting. Positional selectors require matching element details.

## 0.4.0

- Web-first capture workspace with browser settings and type-specific object controls.
- Page and dialog object hierarchy, ASCII Python aliases, and drag-to-reorder with an insertion line.
- Editable recording drafts with recorded waits, isolated replay, and optional Python export.
- Thin yellow outlines when showing objects or applying web actions.

## 0.3.0

- Object Studio-inspired frameless shell with integrated window controls.
- Objects open at startup, with live capture and click-to-pick available without a project.
- Filterable object list and table, separate summary, properties, selector and action views.
- Tests, export, execution history and help remain available inside the same window.

## 0.2.0

- Turkish guided project, test and target-inspection flows.
- Task-specific step forms and automatic browser setup for the first captured web step.
- Noto Sans typography, saved appearance settings, and resizable Object Studio-inspired panels.

## 0.1.0

- Windows Qt IDE, portable workspace and structured or Python tests.
- Live web and Windows inspectors, object persistence, step authoring and reports.
- Screen capture, multiscale and temporal matching, audio measurements, color assertions and native fixtures.
- CLI suites, breakpoint controls, diagnostics and portable packaging.
