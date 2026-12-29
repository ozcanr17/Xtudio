# Inspector ve test yazımı

## Web

1. **Nesneler** ekranında hedef **Web sayfası** iken adresi yazıp **Aç** düğmesine basın. Taramak için proje gerekmez.
2. **Tara**, **Canlı tarama** veya **Tıklayarak seç** ile nesneleri toplayın. **Çoklu seç** siz durdurana kadar sayfada tıkladığınız her nesneyi ekler; sayfayı kullanmak için Ctrl ile tıklayın, bitirmek için Esc’e basın. Tıklayarak seçerken üzerine geldiğiniz nesne ince, listede ait olacağı grup kesik çizgiyle çerçevelenir. Katalog, açık projeye kaydedilir.
3. Nesneyi seçip işlemi belirleyin. **Şimdi çalıştır** sayfada dener. **Teste ekle** açık teste, test yoksa yeni teste ekler. **Test başında bu sayfayı aç** ilk adımda tarayıcı ve sayfa açma adımlarını da ekler.
4. Ağaçta bir siteyi, sayfayı veya grubu yeniden adlandırınca alttaki değişken adlarının öneki ve kodlar da değişir. Site düğümüne isterseniz bir değişken adı verebilirsiniz; boşsa önek eklenmez.
5. **Seçici ve teknik özellikler** bölümünde seçiciyi doğrulayın. Birden çok nesne eşleşirse işlem durur.

### Yazısı değişen düğme ve sekmeler

- **Yalnız sayısı değişiyorsa** (`Oturum süresi 3 dakika` → `6 dakika`, `Sepet (2)` → `Sepet (7)`) bir şey yapmanız gerekmez. Nesne yeni yazısıyla da bulunur, sonuç ayrıntısında eski ve yeni yazı görünür. Sayfada aynı kalıba uyan birden çok nesne varsa veya yazı `Sayfa 3` gibi bir sıra numarasıysa tahmin yapılmaz.
- **Sekmenin yanındaki değer değişiyorsa** (`Dil Türkçe` → `Dil English`) sekme sabit kalan bölümünden bulunur.
- **Yazısı tersine dönüyorsa** (`Paneli göster` ↔ `Paneli gizle`) iki hâlini de ayrı ayrı alabilirsiniz: ilkini tarayın, düğmeye basın, yeniden tarayın. İkincisi yeni nesne olur, ilki ve onu kullanan adımlar değişmez. Düğmenin sabit bir kimliği varsa tek nesne kalır ve adı `Paneli gizle / göster` olur; iki hâlinde de çalışır.
- **Hangi hâlde olursa olsun basılsın** istiyorsanız iki nesneyi Ctrl ile seçip sağ tıkta **Tek nesne olarak birleştir** deyin. Aynı yerde duran düğmenin başka hâlleri de alınmışsa nesnenin üstünde **Hâllerini birleştir** düğmesi çıkar. Açık, kapalı, Türkçe ve İngilizce hâlleri (en çok altı nesne) birleşebilir. Birkaçı birden sayfadaysa ilk sıradaki kullanılır.
- **Sayfanın dili değişiyorsa** yalnız simgesi olan düğme, sayfadaki yeri ve simgesi aynı kaldığı sürece öbür dilde de bulunur. Yazısı panelin ters hâlde olduğunu söylüyorsa kendiliğinden basılmaz. En sağlam yol, iki dildeki hâlleri birleştirmektir.
- **Panel mutlaka açık olsun** istiyorsanız **Aç veya kapat** kullanın. Panel zaten açıksa adım tıklamadan geçer. Düğmenin yazısında aç, kapat, göster, gizle gibi bir söz geçmelidir. Geçmiyorsa **Görünürse tıkla** adımında **Yalnız üzerinde şu yazı varken** alanını kullanın.
- Adım yine de nesneyi bulamazsa sonuç ayrıntısı benzerini önerir. **Bunu kullan** dediğinizde nesne iki yazısıyla da tanınır.

### Aynı adı taşıyan nesneler

Adımlar nesneyi adıyla değil kendi kimliğiyle tutar, bu yüzden aynı adlı nesneler karışmaz. Hangisi olduğu görünsün diye adın yanına yeri yazılır: önce ağaçtaki grubu, yoksa sayfadaki başlığı, o da yoksa sıra numarası (`Kaydet · Kargo`, `Kaydet 3`). Grubun adını değiştirince bu yazı da değişir. Koddaki adları da ayrıdır: `siparis.kaydet`, `siparis.kaydet_2`.

### Benzer nesneler: kameradaki işaretler, listedeki satırlar

1. Birini seçip üstteki **Benzerleriyle grupla (7)** düğmesine basın ve gruba ad verin: `Kameradaki işaretler`. Nesneler tek satırın içine girer; satırı açınca hepsi eskisi gibi tek tek kullanılır. Dağıtmak için sağ tıkta **Grubu dağıt** vardır.
2. Grubu seçince şu işlemler çıkar:
   - **Tarife uyana tıkla**: yazısını, rengini veya ikisini yazın. Birkaçı uyarsa ilk, son, en yeni veya hepsi seçilir. Uyan yoksa hata verir, gelmesini bekler veya adımı atlar. Benzerine hiçbir zaman kendiliğinden tıklamaz: `“kırmızı Kamyon” yok. Benzerleri: kırmızı Otobüs, yeşil Kamyon.`
   - **Var mı, kaç tane**: gelmesini veya gitmesini de bekler.
   - **Renklere göre sayısı**: `2 kırmızı, 1 yeşil, 4 mavi`. Yazmadığınız bir renk varsa adım başarısız olur.
   - **Başka bir grupla karşılaştır**: kameradaki her işaret listede aynı renkle var mı diye bakar, eksik ve fazla olanı söyler. **Ne aynı olmalı?** alanında **Simgesinin şekli ve rengi** seçilirse yıldız ile artı gibi aynı renkte ama farklı şekiller de ayrılır; boyut, sıra ve arka plan fark etmez. Aynı simgenin içi dolu ve içi boş çizimi farklı sayılır, yuvarlağa çok yakın köşeli şekiller karışabilir.
   - **Kaç tane olduğunu oku**: sayıyı veya renk dağılımını değişkene saklar.

Kesin sayı isteyen kontroller, sayfa o sırada değişiyorsa yanılmamak için peş peşe iki aynı okuma ister.

**Alarm örneği**: önce **Tarife uyana tıkla** veya **Var mı, kaç tane** ile kırmızı işaretin gelmesini bekleyin, ardından **Windows sesini kontrol et** adımıyla alarmı dinleyin.

**Sınırlar**: yalnız sayfada o an çizilmiş satırlar sayılır. Kaydırdıkça yüklenen uzun listede ekranda olmayan satırlar sayılmaz. İşaretler video veya canvas içine çizilmişse nesne olarak görünmezler, onlar için görsel arama kullanın.

### Site taranamıyorsa

Her taramada sayfanın teknik bilgileri de toplanır. Ağaçta sayfayı veya siteyi seçip **Bilgiler** sekmesini açın:

- **Engeller**: nesnelerin neden görünmediği. Örneğin kapalı shadow DOM, tek parça çizim (canvas), açılmayan gömülü sayfa, giriş ekranı, sunucu hatası, insan doğrulaması veya alınamayan tıklanabilir parçalar.
- **Neyle yazılmış** ve **Sunucu**: React, Angular, SAP, ASP.NET, Java gibi araçlar ve sürümleri.
- **Bilgileri kopyala** hepsini panoya alır. Geliştiriciye gönderdiğinizde sorunun yeri anlaşılır. Parola, form değeri, çerez değeri, sayfa metni ve adresin `?` sonrası bulunmaz; sayfanın adresi bulunur.

## Kayıt

- Adımlara sağ tıklayınca Testler’deki işlemlerin aynısı çıkar: **Yalnız seçili adımları çalıştır**, seçilenleri **adım setine** dönüştürme, koşula veya alternatiflere bağlama. Seçili adımlar açık sayfada kaldığı yerden çalışır.
- **Kayda devam et** yeni adımları taslağın sonuna ekler. Araya kaydetmek için adıma sağ tıklayıp **Buradan sonrasına kaydet** seçin.
- Her projenin taslağı ayrıdır ve proje değişince kendi taslağı açılır. Proje açık değilken kaydedilen taslak yeni projeyle birlikte taşınır; var olan bir projede boş Kayıt ekranındaki **Projesiz taslağı bu projeye taşı** düğmesiyle alınır. Taslak dışa aktarılan projeye girmez. **Taslağı sil** sağ üstteki **…** menüsündedir.
- **Adım ekle** seçili adımın altına elle adım ekler. Adımlar Ctrl+C, Ctrl+X ve Ctrl+V ile taslaklar ve testler arasında taşınır.
- Bekleme adımında **Sonraki nesne görünürse beklemeyi bitir** seçiliyse süre üst sınırdır.
- Bir tıklamanın açtığı sayfa geçişi, oynatmada o tıklamanın sonucunu bekler. Aynı sayfanın yalnızca sorgusu değişmişse yeni adres kabul edilir; geçiş olmazsa kayıtlı adres açılır.
- Parola alanına yazdığınız yazı kaydedilmez. Adım “Parola seçilmedi” diye uyarır, adımı açıp kayıtlı parolayı seçin.

Kayıt sürerken tarayıcı penceresi kapatılırsa kayıt biter ve son adıma **Tarayıcıyı kapat** eklenir. Bağlantı hatasında bu adım eklenmez.

## Testler ve kod

Adımı seçip sağdaki panelden nesneyi, işlemi ve değerleri değiştirin. Kod yazmanız gerekmez. İsterseniz sol üstteki menüde **Görünüm > Kod görünümü** ile veya **Ayarlar > Genel** bölümünden **Kod** görünümünü açabilirsiniz. Orada yazdığınız geçerli satır adım listesine yansır. Hatalı satır varken adımlar kilitlenir ve son geçerli hâlinde kalır. Döngü veya koşul gibi adım olamayan kod için **Python testine dönüştür** yeni bir test oluşturur, eskisi kalır.

İki adımın arasına en soldan tıklayınca veya adım seçiliyken **durak** düğmesine basınca seçili adımın altına durak eklenir: test orada bekler, **Teste devam et** ile sürer, **Testi burada bitir** ile o ana kadarki sonuçla kapanır. Durak yalnız Xtudio içinde geçerlidir, CLI beklemez. Testi belli bir adımda tamamen bitirmek için adımı seçip çubuktaki **bayrak** düğmesine basın, kaldırmak için yine aynı düğmeye basın; sonraki adımlar CLI dahil hiçbir çalıştırmada çalışmaz; yalnız seçili adımları çalıştırmak bundan etkilenmez.

**Yedekli adım**: tıklama, yazma, okuma ve bekleme adımında **Yedek ekle** ile ikinci bir nesne veya görsel seçin. Adım önce asıl hedefe bakar, yoksa yedeğini kullanır. Örneğin önce nesne, yoksa görseli. Oklu düğme ikisinin yerini değiştirir.

**Yıldızlama**: işlem listesinde bir işlemin sağındaki yıldıza basınca o işlem listenin başında ve **Adım ekle** menüsünde durur.

**İlk uygun alternatifi yap (Switch)** adımı, içindeki alternatifleri yukarıdan aşağı dener: ilk yapılabileni yapar, kalanları atlar ve teste devam eder. Eklemek için adımları seçip sağ tıkta **Alternatiflere bağla (Switch)** deyin veya **Aksiyon ekle**, **Koşul ve döngü** bölümünü açın. Alternatiflerden biri görünene kadar en çok yazdığınız süre beklenir. Hiçbiri yapılamazsa adım hata verir; isterseniz hata vermeden geçer. Bir alternatif birden çok adımdan oluşacaksa alternatif olarak bir koşul ekleyip adımları onun içine koyun.

**Adım ekle** boş bir adım koyar; sağdaki panelde işlemi arayın veya gruplardan seçin. Yanındaki ok üstüne adım, bekleme, not ve aksiyon ekleme menüsünü açar; aynı seçenekler sağ tıkta da vardır. Değişiklik **Kaydet** ile işlenir, başka adıma geçince de kendiliğinden kaydedilir. Yanlışsa **Geri al** eski hâline döndürür ve alt çubuk neyin geri alındığını yazar.

### Parolalar

Parola alanına yazan adımda **Yeni parola** düğmesine basın; ad, parola ve hangi siteye yazılacağı sorulur. Kayıtlı parolalar **Ayarlar > Parolalar** bölümünde listelenir; oradan değiştirilir veya silinir, ama parolanın kendisi bir daha gösterilmez.

- Parola bu bilgisayarda, Windows hesabınızla şifrelenir. Projeye, rapora, günlüğe ve dışa aktarılan dosyaya girmez; testte yalnız adı durur. Projeyi alan başkası aynı adla kendi parolasını kaydeder.
- Yalnız kayıtlı olduğu sitedeki (veya programdaki) gerçek parola alanına yazılır. Görünen bir kutuya, notlara, panoya, adrese veya başka bir siteye yazdırılmak istenirse adım hata verir.
- Sayfa parola alanını görünür yazıya çevirirse (örneğin **Göster** düğmesi) yazılan parola silinir.
- Python testinde `write(web.giris.parola, "${parola:Adı}")` yazılır. Veri tablosundaki bir sütun da `${parola:Adı}` tutabilir.
- **Sınırı:** Xtudio parolayı alana yazarken bir an için açmak zorundadır. Aynı Windows hesabında çalışan ve bunun için yazılmış bir program veya Python kodu da onu açabilir. Bu yüzden testlerde gerçek hesabınızı değil, test için açılmış bir hesabı kullanın.
- Ortam değişkeni kullanmak isteyenler alana `${env:DEGISKEN}` yazabilir.

### Kütüphaneler, ortamlar ve çevrimdışı

- **Kütüphane**, hazır işlemlerin yetmediği işler için projenin `libraries/` klasöründeki Python işlevleridir. **Kütüphane işlevini çalıştır** adımında işlev listeden seçilir, her değeri ayrı kutuda sorulur.
- **Ortam**, aynı testin farklı değerlerle çalışmasını sağlar; örneğin deneme sitesi ve canlı site adresi. Birden çok ortam varsa alt çubuktan seçilir.
- **Çevrimdışı**, yalnız test edilen sayfayı internetsiz bırakır. İnternetteki bir site açılacaksa işaretlenmez. Xtudio'nun kendisi internet olmadan da çalışır.

### Sonuç ayrıntısı

Başarısız adımın nedeni Kayıt, Testler, set ve Koşum ekranlarında listenin hemen altında yazar; metin fareyle seçilir veya kopyala düğmesiyle alınır, birden çok hata varsa ok sıradakine geçer. Sonuç etiketine veya **Ayrıntı** düğmesine tıklayınca neden, yapılabilecekler, ekran görüntüsü, aranan görsel veya nesne ve teknik ayrıntı bir pencerede açılır.

Alt çubuk yalnız uygulamanın kendi hatalarını ve testin başlamasını engelleyen sorunları gösterir: eksik görsel, boş adım, başlatılamayan çalıştırma. Test başka bir ekrandayken başarısız biterse yalnız kısa bir bildirim çıkar, tıklayınca **Koşum** açılır. Kayıt ekranındaki görüntüler geçicidir: taslak yeniden oynatılınca, silinince veya teste aktarılınca silinir.

### Test setleri

Soldaki listede **Test setleri**, **Testler** ve **Adım setleri** başlıkları açılıp kapanır; **Zamanlı testler** altta kendi alanında durur ve eklendikçe büyür. Boş yere veya bir satıra sağ tıklayınca yenisi eklenir. Satırlar sürüklenerek sıralanır; test bir setin üstüne bırakılınca sete girer, setten sete taşınır (Ctrl basılıyken kopyalanır), alttaki **Zamanlı testler** alanına bırakılınca zamanlanır. Adım seti bir testin üstüne bırakılınca o testin başına eklenir.

- **Adım setini teste eklemek:** testi aç, **Adım ekle**’nin yanındaki oktan **Adım seti ekle**’yi seç. Set, seçili adımın altına girer. Soldaki listeden adımların arasına sürüklemek de olur.
- **Hepsini çalıştırmak:** listenin üstündeki **Tüm testleri çalıştır** düğmesi **Testler** başlığı altındaki her testi bir kez çalıştırır. Test setleri, adım setleri ve zamanlamalar ayrıca çalışmaz; birkaç sette bulunan test de bir kez çalışır.
- **Boş teste adım eklemek:** yalnız eklediğin adım girer. Tarayıcıyı ve sayfayı açan adımlar kayıtla veya nesne panelindeki **Test başında bu sayfayı aç** kutusuyla gelir.

Test listesinde birkaç test seçip sağ tıklayın ve **Seçilenlerden set oluştur** deyin. Set ekranında testler sürüklenerek sıralanır, tıklanınca adımları açılır, çift tıklanınca testin kendisi açılır. Çalışırken biten test sayısı, süre ve şu anki adım görünür. **Ayarlar** sekmesinde tekrar sayısı, ortam ve ilk hatada durma seçilir.

## Depo: görsel, bölge ve ses

Ekrandan aldığınız **görseller** ve **bölgeler** ile bilgisayardan kaydettiğiniz **sesler** Depo ekranındadır. Üstteki üç düğme aralarında geçiş yapar; hepsi buradan denenir, yeniden adlandırılır, teste eklenir ve silinir.

Sol tuşla sürükleyerek alanı çizin. **Sağ tık** tıklanacak noktayı belirler, seçimin **dışına** sürüklemek yeniden seçer, **Enter** veya **Boşluk** kaydeder, **Esc** vazgeçer. Çizince seçimin yanında hazır adıyla bir ad kutusu çıkar: yazmaya başlarsanız ad değişir, **Enter** veya ✓ kaydeder. Görselin koddaki adı projeden gelir: `magaza.image_1`. Eski `gorseller.` ile başlayan kod çalışmaya devam eder.

**Görsel ekle** birkaç görseli bir **görsel grubu** yapar: aynı düğmenin başka dildeki, başka renkteki veya basılı görünüşü gibi. Gruptaki görseller eşittir. Adım hepsini arar, hangisini bulursa onunla işlem yapar; birkaçı birden ekrandaysa numarası küçük olanı kullanır. Görseller yandaki oklarla gezilir, altında adı ve sırası yazar (`Sepet simgesi 2`, `2 / 3`). Her görselin kendi tıklama noktası vardır. Düğme Depo ekranında ve görsel kullanan adımın içindedir.

**Statik** bölge ekranın sabit bir alanıdır. **Dinamik** bölge bir pencereye bağlıdır: pencerenin tamamı veya içinde çizilen alan seçilir, konum pencerenin sol üst köşesine göre saklanır ve pencere taşınınca bölge de taşınır. Adımlarda **Tüm ekranlar** ve tek tek her ekran da seçilebilir. Dinamik bölgede pencere açık olmalı, simge durumunda olmamalıdır.

**Farklı boyutlarda da ara** açıkken görsel, altındaki en küçük ve en büyük boyut arasında aranır. Başlangıç %75 – %150’dir, %25 – %400 arasında değiştirilir. Aralık genişledikçe arama yavaşlar ve yanlış eşleşme olasılığı artar.

**Ekranda ara** sırasında Xtudio ekrandan çekilir, işaretleme bittikten sonra geri gelir.

Gösterilen nesne, görsel ve bölgenin çerçeve rengi ve süresi **Ayarlar**’dadır. Birden çok görsel bulunursa en çok benzeyen en koyu görünür.

## Koşum

Her çalıştırma `reports/<kimlik>.json` olarak, ekran görüntüleri `screenshots/<kimlik>/`, olay günlüğü `logs/<kimlik>.jsonl` olarak projede saklanır. **Koşum** ekranı bunları listeler; ada ve sonuca göre süzülür. Seçilen çalıştırmanın adımları, hatanın nedeni ve görüntüsü sağda görünür.

- Adımın adına tıklayınca veya sağ tıkta **Testte bu adıma git** deyince test o adımda açılır. Sol üstteki **Koşuma dön** aynı yere geri getirir. Sonuç etiketi ayrıntı penceresini açar.
- **Dışa aktar** tek dosyalık HTML raporu, görüntüleriyle ZIP, CSV, JUnit XML veya ham JSON kaydeder.
- Bir testin seçili adımlarla veya durdurularak yapılan denemeleri gün içinde tek satırda toplanır, tıklayınca açılır. **Denemeler hariç** süzgeci yalnız tam çalıştırmaları gösterir.
- Ctrl, Shift veya Ctrl+A ile birden çok sonuç seçilir; Delete tuşu veya çöp kutusu düğmesi hepsini siler.
- **Sonucu sil** raporu, görüntülerini ve günlüğünü birlikte siler.
- Test koşarken ekranın altında küçük bir bildirim çıkar: test, adım, yapılan iş ve beklenen şey. Tıklamalar içinden geçer, ekran görüntüsünde ve videoda görünmez. Windows 10’un 2004 öncesi sürümlerinde videoda görünür ve görsel aranırken kısa süre kaybolur. **Ayarlar → Genel → Test koşarken ne yapıldığını ekranda göster** ile kapatılır.
- Xtudio en son çalışılan projeyle açılır. **Ayarlar → Genel → Xtudio nasıl açılsın?** ile projesiz açılması seçilebilir.
- Ayarlar → Çalıştırma bölümünde ekran görüntüsü alma sıklığı, görüntüye ne gireceği ve saklanacak çalıştırma sayısı seçilir. Başlangıçta hepsi saklanır.
- **Ekran videosu:** test çalışırken bulunduğu ekran çekilir. Testin tarayıcısından ve kullandığı programdan çıkan ses de videoya girer; başka programların sesi ve mikrofon girmez. Tarayıcı gizliyse ses yalnız ses kontrolü olan testlerde bulunur. Bütün test tek bir MP4 dosyasıdır (H.264, saniyede 8 kare); sakin sayfalarda dakikası yaklaşık 1 MB, sürekli hareket eden sayfada en çok 2–3 MB tutar. Görüntünün altındaki şeritte o anki adım yazar: `Adım 3 / 12 · Bekle`. O ekrandaki başka pencereler de videoda görünür; tarayıcı gizliyse yalnız sayfa çekilir. Bekletilen süre videoya girmez.
- Başlangıçta test geçerse video silinir, geçmezse saklanır. **Ayarlar → Çalıştırma → Ekran videosu al** ile her testte saklanabilir veya kapatılabilir.
- Video **Koşum** ekranındaki **Videoyu izle** düğmesiyle, Testler ekranında sonucun yanındaki **Videoyu izle** ile veya adımın sonuç penceresindeki **Videoda göster** ile açılır. Koşum listesinde videosu olan satırda video simgesi durur. Hoparlör düğmesi sesi kapatır, ses yalnız 1× hızda çalar. Boşluk oynatır ve duraklatır, sol ve sağ ok 5 saniye atlar, yukarı ve aşağı ok önceki ve sonraki adıma geçer. Çubuktaki işaretler adımları, kırmızı işaret hatalı adımı gösterir. Hatalı adımda ne olduğu videonun altında kısaca yazar, fareyi üzerine götürünce kaybolur.
- **Dosyalar nerede:** sol üstteki menüde **Ekran videoları klasörü** (`screenshots/videos/2026-12-28 00.48.16 Deneme.mp4`). Yanında kapladığı yer yazar. Dosyalar Windows Media Player gibi her oynatıcıda açılır, silinebilir veya taşınabilir; sonuçlar etkilenmez.
- **Silme:** izleme penceresindeki çöp kutusu yalnız videoyu, **Sonucu sil** sonucu görüntü ve videolarıyla siler. Test silinirken **Sonuçlarını ve videolarını da sil** kutusu çıkar; işaretlenmezse sonuçlar Koşum ekranında kalır.
- Geçen testte hiç kontrol adımı yoksa altta ve raporda **Geçti ama hiçbir şey kontrol edilmedi** yazar. Böyle bir test sayfa yanlış bilgi gösterse de geçer; sonuna bir kontrol ekleyin. Bir nesneyi veya yazıyı bekleyen adım da kontrol sayılır.
- **Hatada dur** testi ilk hatada bitirir, **Hatada devam et** ekran görüntüsünü alıp sonraki adıma geçer; test yine başarısız sayılır. Seçim Testler ekranının altında ve ayarlarda durur, adımın **Hata durumunda** ayarı varsa o geçerlidir.
- Görseli projede olmayan adım listede işaretlenir ve sağ altta yazar. Görsel son açılan projelerden birinde duruyorsa aynı yerden **Eksik görselleri projeye getir** ile kopyalanır. Çalıştırmadan önce ayrıca sorulur.

### Zamanlı testler

Sol alttaki **Zamanlı testler** alanında bir satıra tıklayınca zamanlamalar ortada, seçilenin ayarları sağda açılır. Değişiklik **Kaydet** ile işlenir, başka yere geçince de kendiliğinden kaydedilir. **Şimdi çalıştır** seçili zamanlamayı hemen başlatır. Yenisi artı düğmesiyle, **Zamanla…** ile veya testi alana sürükleyerek eklenir ve kaydedilince geçerli olur.

Zamanlama bir testi, bir seti ya da **Tüm testler**’i (sonradan eklenenler de girer) her gün, hafta içi, seçilen günlerde veya bir kez çalıştırır. Normalde Xtudio açık ve proje yüklü olmalıdır; bir saatten çok geciken koşu atlanır. **Xtudio kapalıyken de çalıştır** seçilirse zamanlama Windows Görev Zamanlayıcı’ya eklenir, silinince veya durdurulunca oradan da kalkar. Zamanlama, kaydedildiği andaki tarayıcı ayarlarını kullanır.

## Ayarlar

| Bölüm | Etkisi |
| --- | --- |
| Genel | Dil, yazı tipi, yazı boyutu ve otomatik kayıt. Dil ve yazı boyutu, uygulama yeniden açılınca değişir. |
| Tarayıcı | Kurulu Chrome veya Edge. **Her çalıştırmada temiz oturumla başla** kapalıyken çerezler ve girişler bu bilgisayarda saklanır; tarama ve test oturumları ayrıdır. **Test bitince tarayıcı açık kalsın** açıkken sonraki test aynı pencereden sürer. |
| Tarayıcı, açılış sayfası | Adres alanını doldurur, istenirse projeyle birlikte açılır. |
| Tarayıcı, ekran | Tarayıcının açılacağı ekran, pencere boyutu, tam ekran (F11) ve sayfa yakınlaştırması. Telefon boyutunda dokunmatik görünüm kullanılır. |
| Tarayıcı, siteye bildirilenler | Tercih edilen dil, açık veya koyu görünüm, geçersiz sertifikaların kabulü. |
| Parolalar | Kayıtlı parolalar: ekleme, değiştirme, silme. |
| Çalıştırma | Arka planda çalışma, adımlar arası bekleme, ekran görüntüsü, ekran videosu ve saklanacak sonuç sayısı. |
| Tarama | Görünen bölüm, site içi pencereler, iframe’ler, gizli nesneler, metin ve görseller. |
| Uyarılar ve izinler | Uyarı kutuları, konum ve bildirim izni, indirmeler, çerez panelleri. |
| Bağlantı | Xtudio penceresi, sizin açık tarayıcınız veya adresi yazılan CDP oturumu. Uygulanmayan ayarların yanında bu yazar. |

Tarayıcı gizli çalışırken **Bana sor** seçenekleri Vazgeç ve Reddet olarak uygulanır. İndirilen dosyalar projenin `downloads/` klasörüne, aynı ad varsa numarayla kaydedilir. Bir testteki tarayıcı açma adımı farklı bir tarayıcı seçiyorsa adımın seçimi geçerlidir. CLI bu ayarları değil, projenin `configuration/browser.json` dosyasını kullanır.

## Windows

**Windows penceresi** hedefi açıkken listeyi **Yenile** ile doldurabilir veya başlıktaki tarama düğmelerini kullanıp doğrudan hedefe tıklayabilirsiniz. Pencere seçimi sırasında Studio geçici olarak küçülür. Hedef seçildiğinde Nesneler ekranı geri gelir.

**Pencereyi yönet** adımında açık pencereler listeden seçilir ve yalnız seçilen işlemin alanları görünür: taşımada konum, boyutlandırmada genişlik ve yükseklik sorulur. Pencere adı değişiyorsa **Adında geçmesi yeter** seçilir. **Klavye kısayolu gönder** adımında alana tıklayıp tuşlara basın. **Fare işlemi yap** adımında **Ekranda göster** ile noktayı ekranda işaretleyin.

## Görünüm

Xtudio tek koyu temayla çalışır. Yazı tipi ve yazı boyutu (10–18, normali 14) **Ayarlar → Genel** bölümündedir; boyut uygulama yeniden açılınca değişir. Pencere en az 820 × 520 olabilir. Kurallar [tasarım dilinde](DESIGN.md).

## Excel, PDF ve API

- **Excel:** **Dosyadaki her satır için** adımında `.xlsx` dosyasını seçin. İlk görünen sayfa okunur, ilk satır sütun adlarıdır. İçindeki adımda `${satir.Ad}` yazın veya kutunun yanındaki düğmeden sütunu seçin. Tarihler `31.12.2026` biçiminde gelir. Eski `.xls` dosyalarını Excel’de `.xlsx` olarak kaydedin.
- **PDF:** **PDF’te yazı var mı** adımı indirilen dosyayı kontrol eder. Adı her seferinde değişiyorsa `downloads/*.pdf` yazın, en yenisi okunur. Harf büyüklüğü ve boşluklar önemli değildir. **PDF yazısını oku** bütün yazıyı verir; tutar gibi bir parçayı almak için ardından **Yazının bir bölümünü al** kullanın.
- **API:** **API isteği gönder** yanıtı verir, **API yanıtını kontrol et** doğrular. Yanıtın bir alanını noktayla seçin: `siparis.tutar`, listede `urunler.0.ad`. **Beklenen değer** boşsa yalnız isteğin başarılı olduğuna bakılır. Yanıtı saklarsanız sonraki adımlarda `${yanit.siparis.tutar}` yazabilirsiniz.
- Anahtarları adıma yazmayın. Windows’ta bir ortam değişkeni oluşturup başlıkta `Authorization: Bearer ${env:API_KEY}` yazın; değer raporda ve günlükte görünmez. Kayıtlı parolalar servislere gönderilmez.

## Ses, renk ve video

**Belirli bir sesin çalıp çalmadığını kontrol etmek:**

1. **Depo → Sesler → Ses kaydet** düğmesine basın. Yalnız bilgisayardan çıkan ses kaydedilir, mikrofon dinlenmez.
2. Beklediğiniz sesi çalın ve **Bitir** düğmesine basın. Kayıt en çok 5 dakika sürer. Baştaki ve sondaki sessizlik kendiliğinden dışarıda bırakılır; aranacak bölümü iki çizgiyi sürükleyerek değiştirebilirsiniz.
3. **Dinlemeyi başlat** ile denemek için sesi yeniden çalın; kayda yüzde kaç benzediği yazar. **Dinle** düğmesinin yanındaki çubuk yalnız dinlerken duyduğunuz sesi kısar, kaydı değiştirmez.
4. **Teste ekle** düğmesine basın. Aynı şey adım panelinde **Windows sesini kontrol et → Kaydettiğim ses çaldı** ile de yapılır, ses oradan da kaydedilebilir.

| Ayar | Ne işe yarar |
|---|---|
| Beklenen ses | Herhangi bir ses var, hiç ses yok, kaydettiğim ses çaldı, kaydettiğim ses çalmadı |
| En çok kaç saniye beklensin? | Ses bu sürede başlamalıdır. Çalar çalmaz adım geçer |
| En az benzerlik | Başlangıçta %80. Benzer sesler karışıyorsa artırın, üstüne başka ses biniyorsa azaltın |
| Ne zamandan beri? | **Son işlemden beri**: tıklamadan hemen sonra çalıp biten kısa ses de sayılır. **Bu adım başlayınca** yalnız sonrasını, **Testin başından beri** bütün testi (en çok son 10 dakikayı) sayar |
| En az kaç saniye sürsün? | Yalnız **Herhangi bir ses var** için. Boşsa bir anlık ses, örneğin bir bildirim de yeter |

- Adımın sonucunda sesin hangi uygulamadan ve kaç saniye sonra geldiği yazar. Adım beklediğinizden erken geçiyorsa buraya bakın.
- **Hangi uygulama?** ile neyin dinleneceği seçilir: **Bütün bilgisayar**, **Testin tarayıcısı** veya açık bir uygulama. Tek uygulama seçilince diğer sesler karışmaz; **Testin tarayıcısı** sizin açık Chrome'unuzu da dışarıda bırakır. Bütün bilgisayar dinlenirken çok daha yüksek bir müzik çalıyorsa aranan ses bulunamayabilir. Seçilen uygulama açık değilse adım hata verir.
- Ses kaydederken de aynı seçim yapılabilir.
- Ses düzeyi önemli değildir; kısık çalan aynı ses de tanınır. Hızı veya tonu değiştirilmiş ses tanınmaz.
- Tarayıcı gizli çalışırken de sesi duyulur; ses kontrolü olmayan gizli testler sessiz kalır.

Adım panelinde **Windows sesini ölç** seçin. `process` boşsa varsayılan ses uç noktası, doluysa PID veya `chrome.exe` gibi süreç adı ölçülür. `seconds` gözlem süresini, `threshold` 0–1 arası minimum PCM tepe seviyesini belirler. **Windows sesini doğrula** aynı ölçümü beklenen aktif/sessiz durum ile karşılaştırır.

HTML ses veya video öğesinde **Ses sinyalini ölç** seçeneği, desteklenen akışın örneklerini tarayıcı içindeki sessiz bir ses hedefinde inceler. Fixture’da **Play test tone** ile başlayabilirsiniz. **Oynatma durumunu oku** oynatma ve mute durumunu, **Ses sinyalini ölç** PCM sinyalini ayrı ayrı verir.

Ses kontrolündeki **Ne kadar ses yeterli?** alanı, hangi düzeyin “ses var” sayılacağını belirler. Emin değilseniz **Normal** kalsın. İsterseniz 0 ile 1 arasında sayı yazılır: 0 sessizlik, 1 en yüksek sestir, Normal 0,01’dir.

DOM renklerini **CSS özelliğini oku** veya **CSS özelliğini doğrula** ile okuyun. Fiziksel görüntüde **Ekran rengini oku** ve **Ekran rengini doğrula** kullanın. Bölge medyan rengi RGB olarak ölçülür. `minimum` en az benzerlik yüzdesidir ve varsayılanı 90’dır. `tolerance` verilirse kanal başına 0–255 arası fark kullanılır.

**Videoda görsel bul** adımında `source` proje içi video yolu veya kamera indeksi (alanın yanındaki kamera düğmesi bağlı kameraları listeler), `frames` art arda doğrulanacak kare sayısı, `movement` ise kareden kareye kabul edilen maksimum piksel kaymasıdır. Pattern’in `strategy` alanında `color`, `gray` veya `edge`; `scales` alanında birden fazla ölçek belirleyebilirsiniz. Masaüstünde canlı bir alanı izlerken **Ekranda görsel bul** adımında aynı ardışık kare ayarlarını kullanın.

## Bir sorun olursa

Uygulama beklenmeyen bir hata verirse alt çubukta yazar ve bir hata raporu kaydeder. Menüde **Yardım → Günlük ve hata raporları klasörü** ile açıp geliştiriciye gönderebilirsiniz. Raporda parola yoktur; proje ve dosya adları bulunabilir.
