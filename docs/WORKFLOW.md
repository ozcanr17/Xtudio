# Inspector ve test yazımı

## Web

1. **Nesneler** sekmesinde hedef türünü **Web sayfası** olarak seçin. Taramak için proje gerekmez.
2. Adresi girin ve **Aç** ile oturum başlatın. **Tara** düğmesine bastığınızda açık sayfa taranır. Tarayıcı, açılış sayfası ve yerel CDP adresi başlıktaki **Ayarlar** penceresindedir.
3. **Canlı Tarama**, hedefte gezinirken nesneleri site ve sayfa dallarında biriktirir. Bir proje açıldığında katalog projeye kaydedilir. **Tıklayarak Seç** hedefteki sonraki tıklamayı seçim olarak yakalar. **Ayarlar → Tarama** bölümünde kapsamı metinleri ve görselleri de içerecek şekilde genişletebilirsiniz.
4. Sağdaki **İşlem** sekmesinden bir işlem seçin. **Hedefte dene** canlı hedefe uygular. **Teste ekle** öğeyi ve işlemi kaydeder. İlk web adımını eklerken **Test başında bu sayfayı aç** seçeneği tarayıcı ve sayfa açma adımlarını ekler.
5. **Seçici** sekmesinden adayları inceleyebilir ve eşleşmeyi doğrulayabilirsiniz. Birden çok eşleşme varsa eylem durur. **Zaman aşımı (sn)** canlı denemede ve kaydedilen adımda kullanılır.
6. **Teste dön** ile adımları görün. Sağdaki **Nesne işlemleri** panelinden katalog nesnesini ve aksiyonunu seçip parametreleri girin. Kayıtlı sayfa kapalıysa Studio işlem için sekmeyi açar. Mevcut adımı düzenlemek için satırına çift tıklayın.

**Kayıt** düğmesine basıp tarayıcıda senaryonuzu uygulayın. **Kaydı Durdur** seçildiğinde işlemler ve aralarındaki beklemeler düzenlenebilir bir taslağa dönüşür. Taslağı çalıştırabilir veya bir teste aktarabilirsiniz.

**Ayarlar → Tarayıcı** bölümünde çeviri, parola kaydetme ve bildirim istemlerini kapatabilirsiniz. Bu ayar Studio’nun oluşturduğu geçici tarayıcı profillerine uygulanır. Desteklenen çerez panellerinde isteğe bağlı çerezleri reddetme ayarı ayrıdır. Studio’nun yaptığı bu ret işlemleri kayıtta adım oluşturmaz.

Taşınabilen web paneli için başlık tutamağını seçin. **Piksel kadar taşı** işleminde X ve Y değerlerini CSS pikseli olarak girin. Panel içindeki kontrolleri erişilebilir adlarıyla yakalayabilirsiniz.

## Windows

**Windows penceresi** hedefi açıkken listeyi **Yenile** ile doldurabilir veya başlıktaki tarama düğmelerini kullanıp doğrudan hedefe tıklayabilirsiniz. Pencere seçimi sırasında Studio geçici olarak küçülür. Hedef seçildiğinde Nesneler ekranı geri gelir.

## Görünüm

Varsayılan yazı tipi **Noto Sans**, boyut **13 px** ve arayüz ölçeği **%100**. İlk pencere boyutu ekrana sığdığında 1280 × 720. Pencereyi başlıktaki boş alandan taşıyabilir veya kenarlarından boyutlandırabilirsiniz. Dişli simgesinden **Ayarlar** penceresinin **Görünüm** sekmesine geçebilirsiniz.

## Ses, renk ve video

Structured adımda **Measure Windows audio** seçin. `process` boşsa varsayılan ses uç noktası, doluysa PID veya `chrome.exe` gibi süreç adı ölçülür. `seconds` gözlem süresini, `threshold` 0–1 arası minimum PCM tepe seviyesini belirler. **Assert Windows audio** aynı ölçümü beklenen aktif/sessiz durum ile karşılaştırır.

HTML ses veya video öğesinde **Measure media audio** seçeneği, desteklenen akışın örneklerini tarayıcı içindeki sessiz bir ses hedefinde inceler. Fixture’da **Play test tone** ile başlayabilirsiniz. **Read media state** oynatma ve mute durumunu, **Measure media audio** PCM sinyalini ayrı ayrı verir.

DOM renklerini **Read CSS property** veya **Assert CSS property** ile okuyun. Fiziksel görüntüde **Read visual color** ve **Assert visual color** kullanın. Bölge medyan rengi RGB olarak ölçülür. `tolerance` kanal başına 0–255 arası farktır.

**Find image in video** adımında `source` proje içi video yolu veya kamera indeksi, `frames` art arda doğrulanacak kare sayısı, `movement` ise kareden kareye kabul edilen maksimum piksel kaymasıdır. Pattern’in `strategy` alanında `color`, `gray` veya `edge`; `scales` alanında birden fazla ölçek belirleyebilirsiniz. Masaüstünde canlı bir alanı izlerken **Find image** adımında aynı ardışık kare ayarlarını kullanın.
