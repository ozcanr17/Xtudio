from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from app.identity import VERSION
from app.language import folded, tr
from app.ui.components.keys import key_text
from app.ui.objects.object_panel import line, scroll_area
from app.ui.components.side_page import ROLE, SidePage
from app.ui.components.theme import colors, draw_icon, scaled
from app.ui.components.widgets import button, heading, muted

TOPICS = (
    ("run", tr("5 dakikada ilk testin"), tr("Bir sayfayı aç, yaptıklarını kaydet, test olarak çalıştır. Hepsi bu."), "objects", (
        ("browser", tr("Sayfayı aç"), tr("Nesneler ekranında adresi yaz ve Aç düğmesine bas. Sayfa ayrı bir tarayıcı penceresinde açılır.")),
        ("record", tr("Yaptıklarını kaydet"), tr("Kayıt ekranında Kaydı başlat düğmesine bas, sonra tarayıcıda her zamanki gibi gezin. Her tıklama ve yazı bir adım olur.")),
        ("run", tr("Bir kez oynat"), tr("Kaydı durdur ve Taslağı oynat düğmesine bas. Xtudio aynı işlemleri senin yerine yapar.")),
        ("arrow", tr("Teste aktar"), tr("Beğendiysen Teste aktar de. Testler ekranında istediğin zaman F5 ile çalıştırırsın."))),
     tr("Nereden başlayacağını bilmiyorsan alt çubuğa bak. Solda sıradaki iş yazar, sağdaki sarı düğme onu yapar.")),
    ("objects", tr("Nesneler"), tr("Nesne, sayfadaki bir düğme, kutu veya yazıdır. Xtudio onları bulup ada göre listeler."), "objects", (
        ("scan", tr("Tara"), tr("Görünen nesneleri bir kez listeler. Canlı tarama ise sen gezindikçe listeyi yeniler.")),
        ("pick", tr("Tıklayarak seç"), tr("Aradığını listede bulmak zorsa tarayıcıda üzerine tıkla, listede seçili gelir.")),
        ("collect", tr("Çoklu seç"), tr("Sen durdurana kadar tıkladığın her nesne listeye eklenir. Bir menüyü açmak veya sayfa değiştirmek için Ctrl ile tıkla, bitirmek için Esc tuşuna bas.")),
        ("run", tr("Şimdi çalıştır"), tr("Bir işlemi teste eklemeden önce hemen deneyebilirsin. Sonucu düğmenin altında görürsün.")),
        ("text", tr("Adını değiştir"), tr("Görünen ad listede ve adımlarda, değişken adı kodda kullanılır. Anlaşılır adlar testi okumayı kolaylaştırır.")),
        ("group", tr("Ağacı düzenle"), tr("Ctrl veya Shift ile birkaç nesne seç, birlikte taşı, grupla veya sil. Sağ tık menüsünde sıralama, grubu dağıtma ve nesneyi kullanan testler de var.")),
        ("target", tr("Yeniden seç"), tr("Site değişince nesneye sağ tıkla ve Sayfada yeniden seç de. Adı ve testlerdeki adımları aynı kalır.")),
        ("site", tr("Site taranamıyorsa"), tr("Ağaçta sayfayı veya siteyi seç, Bilgiler sekmesine bak. Neyle yazıldığı ve nesnelerin neden görünmediği orada yazar. Bilgileri kopyala düğmesiyle geliştiriciye gönderebilirsin.")),
        ("link", tr("Seçici sekmesi"), tr("Nesnenin sayfadaki adresini gösterir. Bir adım nesneyi bulamıyorsa buradan başka bir seçici deneyebilir veya kendi seçicini yazabilirsin."))),
     tr("Windows uygulamaları için hedef türünü Windows penceresi yap.")),
    ("image", tr("Depo"), tr("Ekrandan aldığın görseller ve bölgeler ile bilgisayardan kaydettiğin sesler burada durur."), "images", (
        ("capture", tr("Ekrandan al"), tr("Aranacak yeri sürükleyerek çerçevele. İstersen tıklanacak noktayı seç, sonra Enter ile kaydet.")),
        ("target", tr("Tıklama noktası"), tr("Normalde görselin ortasına tıklanır. Örneğin bir etiketin sağındaki kutuya tıklamak için noktayı dışarı taşıyabilirsin.")),
        ("check", tr("Eşleşme yüzdesi"), tr("Başlangıçta %95. Bulunamıyorsa biraz düşür, yanlış yeri buluyorsa yükselt. Ekranda ara ile hemen deneyebilirsin.")),
        ("region", tr("Bölge"), tr("Aramayı ekranın bir kısmıyla sınırlar. Statik bölge ekranda sabit kalır, dinamik bölge seçtiğin pencereyle birlikte taşınır.")),
        ("audio", tr("Ses"), tr("Ses kaydet düğmesine bas, sesi çal ve bitir. Testte Windows sesini kontrol et adımı aynı ses çaldı mı diye bakar. Mikrofon dinlenmez."))),
     tr("Küçük ve ayırt edici bir parça seç. Değişen yazıları ve boş arka planı çerçevenin dışında bırak.")),
    ("recording", tr("Kayıt"), tr("Tarayıcıda yaptıkların adım adım yazılır. Taslak proje olmadan da saklanır."), "recording", (
        ("record", tr("Kaydet"), tr("Kayıt sürerken yaptığın her işlem listeye eklenir. Şifreler kaydedilmez.")),
        ("site", tr("Birden çok site"), tr("Kaydın başlayacağı adresi üstteki alana yaz. Alana tıklayınca daha önce açtığın adresler çıkar, yazdıkça süzülür. Kayıt sürerken başka bir siteye geçersen o da adım olur.")),
        ("add", tr("Araya kaydet"), tr("Bir adıma sağ tıkla ve Buradan sonrasına kaydet de. Yeni işlemler tam oraya girer.")),
        ("clock", tr("Beklemeler"), tr("Her adım kendi nesnesini zaten bekler, bu yüzden kayda ara bekleme yazılmaz. Yalnız adres değiştirme veya sekme kapatma gibi nesnesi olmayan bir işlemden önce beklediysen süre adım olarak eklenir.")),
        ("arrow", tr("Teste aktar"), tr("Taslağı yeni bir teste veya var olan bir testin sonuna ekler."))), ""),
    ("tests", tr("Adımları düzenleme"), tr("Kayıt ve Testler ekranındaki liste aynı şekilde çalışır. Soldan adımı seç, sağdan değiştir."), "tests", (
        ("add", tr("Adım ekle"), tr("Seçili adımın altına boş bir adım koyar. Sağdaki panelden ne yapılacağını ara veya gruplardan seç. Yanındaki ok hazır adımları açar.")),
        ("save", tr("Kaydet"), tr("Sağdaki değişiklik, panelin altındaki Kaydet düğmesine basınca adıma işlenir. Başka adıma geçersen kendiliğinden kaydedilir, istemezsen Geri al.")),
        ("more", tr("Sağ tık"), tr("Ekle menüsünden üstüne veya altına adım, bekleme ya da not koyabilirsin. Çoğaltma, taşıma ve kapatma da burada.")),
        ("check", tr("Kontrol adımları"), tr("Testin asıl değeri buradadır. Görünüyor mu, metni doğru mu, görsel ekranda var mı gibi soruları adım olarak ekle.")),
        ("page", tr("Doğru sayfa açıldı mı"), tr("Tıklama adımından sonra Sayfa geçişini bekle adımını ekle ve beklediğin adresi yaz. Adresin bir bölümü de yeterlidir. O sayfa açılmazsa adım hata verir.")),
        ("pick", tr("Haritada veya resimde bir nokta"), tr("Haritadaki işaret listede varsa onu seç. Harita veya görüntü tek parça çizimse Tıklayarak ile o noktaya tıkla. Adım, nesnenin tam o noktasına tıklar.")),
        ("image", tr("Gözünle bakman gerekenler"), tr("Testin yorumlayamadığı yerlere Sayfanın, Nesnenin veya Ekranın görüntüsünü al adımını koy ve neye bakacağını yaz. Test bitince Koşum ekranında Bakılacak yazar. Görüntüyü açıp Uygun ya da Sorunlu de, istersen yorum ekle. Kararın testin kendi sonucunu değiştirmez.")),
        ("page", tr("PDF, Excel ve API"), tr("İndirilen faturada bir yazının geçtiğini PDF’te yazı var mı ile, bir servisin yanıtını API yanıtını kontrol et ile doğrularsın. Excel’deki her satır için de testi yineleyebilirsin.")),
        ("table", tr("Tabloda satır bulmak"), tr("Satırı sırasıyla değil, içinde geçen yazıyla seç. Örnek: “Ayşe” satırındaki “Sil” düğmesi veya “Ayşe” satırının “Tutar” sütunu. Satırların yeri değişse de doğru satır bulunur.")),
        ("download", tr("Değerleri dosyada toplamak"), tr("Okuduğun değeri değişkende sakla, sonra Dosyaya satır ekle adımında ${ad} yazarak kullan. Dosya Excel’de açılır.")),
        ("clock", tr("En çok bekleme"), tr("Adım bu süre içinde tamamlanmazsa hata verir. Boş bırakırsan varsayılan süre kullanılır.")),
        ("undo", tr("Geri al"), tr("Yanlış bir şey yaparsan üstteki oklar veya Ctrl+Z ile geri dönebilirsin."))),
     tr("Adımları sürükleyerek de sıralayabilirsin.")),
    ("tree", tr("Koşul ve tekrar"), tr("Bazı adımlar yalnız gerektiğinde, bazıları birden çok kez çalışabilir. Kod yazman gerekmez."), "tests", (
        ("add", tr("Ekle"), tr("Adım ekle düğmesinin yanındaki oku aç, Aksiyon ekle altında Koşul ve tekrar grubundan seç. Sonra sağdaki İçine adım ekle veya Alttaki adımı içine al düğmesini kullan.")),
        ("tree", tr("Koşul"), tr("Bazen çıkan bir çerez penceresi gibi, olup olmayacağını bilmediğin durumlar içindir. Sağlanırsa içindeki adımlar çalışır, sağlanmazsa test durmadan alttaki adımdan devam eder.")),
        ("refresh", tr("Tekrar"), tr("İçindeki adımlar yazdığın sayı kadar, listendeki her değer için veya bir dosyanın her satırı için çalışır.")),
        ("table", tr("Satırdaki değeri kullan"), tr("Tekrarın içindeki adımda, kutunun yanındaki tablo düğmesine bas ve sütunu seç. Her turda o satırın değeri yazılır.")),
        ("right", tr("İçeri al, dışarı çıkar"), tr("Üstteki sol ve sağ oklarla adımı bir koşulun içine alır veya dışına çıkarırsın. Sürükleyerek de olur."))),
     tr("Excel dosyasını olduğu gibi kullanabilirsin. İlk sayfası okunur, ilk satırı sütun adlarıdır.")),
    ("group", tr("Adım setleri"), tr("Siteyi açmak, giriş yapmak gibi her testte yinelenen adımları bir kez yaz."), "tests", (
        ("add", tr("Oluştur"), tr("Adımları seç, sağ tıkla ve Adım setine dönüştür’ü seç. Yerlerine tek bir adım gelir.")),
        ("tests", tr("Testlere ekle"), tr("Testi aç, Adım ekle’nin yanındaki oka basıp Adım seti ekle’yi seç. Soldaki listeden sürükleyebilirsin de. Birçok teste birden eklemek için testleri seçip sağ tıkla.")),
        ("right", tr("İçine bak"), tr("Adımın solundaki oka basınca içindeki adımlar altında açılır. Orada yalnız okunur.")),
        ("pen", tr("Değiştir"), tr("Soldaki Adım setleri bölümünden aç. Değişiklik onu kullanan bütün testlere yansır."))), ""),
    ("debug", tr("Çalıştırma ve hata bulma"), tr("Bir adım başarısız olursa satırı işaretlenir ve nedeni adım listesinin altında yazar. Metni oradan seçip kopyalayabilirsin."), "tests", (
        ("run", tr("Testi çalıştır"), tr("F5 bütün testi çalıştırır. Test seçeneklerinden seçili adımları veya bir adımdan sonrasını da çalıştırabilirsin.")),
        ("halt", tr("Durak"), tr("İki adımın arasına en soldan tıkla veya adımı seçip durak düğmesine bas. Test orada bekler, sayfaya rahatça bakarsın. Teste devam et ile sürdür veya Testi burada bitir ile kapat. Aynı yere tıklamak durağı kaldırır.")),
        ("target", tr("Yarım testi sürdür"), tr("Boş adımın üstüne durak koyup testi çalıştır. Test oraya kadar gelir, sayfa açık kalır, boş adımın nesnesini o sayfada tıklayarak seçersin.")),
        ("flag", tr("Testi burada bitir"), tr("Adımı seçip üstteki bayrak düğmesine bas, kaldırmak için yine aynı düğmeye bas. Kırmızı çizgiden sonraki adımlar hiç çalışmaz.")),
        ("debug", tr("Adım adım"), tr("Duruşta F10 yalnız sonraki adımı çalıştırır, F8 devam eder.")),
        ("image", tr("Ekran görüntüsü"), tr("Geçti veya Hata yazısına tıkla. Ne olduğu, ne yapabileceğin ve o andaki ekran görüntüsü açılır.")),
        ("help", tr("Sorun kimde?"), tr("Hata penceresi adımı son geçtiği koşuyla karşılaştırır. Site mi değişti, test mi, yoksa bilgisayar mı, yorum olarak yazar.")),
        ("refresh", tr("Kararlılık denemesi"), tr("Testin … menüsündedir. Testi arka arkaya çalıştırır, bazen kalan adımları gösterir."))),
     tr("En alttaki çubuk uygulamanın kendi hatalarını gösterir. Bunların raporu menüde Yardım altındaki Günlük ve hata raporları klasöründe durur.")),
    ("set", tr("Test setleri"), tr("Birden çok testi bir araya getirip tek düğmeyle sırayla çalıştırırsın."), "tests", (
        ("add", tr("Set oluştur"), tr("Test listesinde Ctrl ile birkaç test seç, sağ tıkla ve Seçilenlerden set oluştur de. Set, testlerini altında gösterir.")),
        ("menu", tr("Sırala"), tr("Testleri soldaki listede setin içine veya bir setten diğerine sürükle. Ctrl basılıyken test iki sette de kalır.")),
        ("run", tr("Takip et"), tr("Çalışırken kaç testin bittiğini, hangi adımda olduğunu ve başarısız olanları aynı ekranda görürsün.")),
        ("calendar", tr("Zamanla"), tr("Testler ekranında sol alttaki Zamanlı testler alanından bir testi veya seti her gece, hafta içi veya seçtiğin günlerde çalıştır."))),
     tr("Zamanlanmış koşunun Xtudio kapalıyken de başlaması için zamanlamada bu seçeneği işaretle.")),
    ("browser", tr("Tarayıcı seçimi"), tr("Xtudio kendi tarayıcı penceresini açar veya senin açık tarayıcında çalışır. Seçim Ayarlar, Tarayıcı bölümündedir."), "", (
        ("save", tr("Açık kalan pencere"), tr("Test bitince pencere kapanmaz, sonraki test aynı sayfadan sürer. Kapatmak için teste Tarayıcıyı kapat adımı ekle.")),
        ("settings", tr("Teste özel"), tr("Testin üstündeki Test ayarları düğmesinden tarayıcı, ekran, boyut, koyu görünüm ve açılış adresi yalnız o test için değişir.")),
        ("site", tr("Kendi tarayıcın"), tr("Girişlerin ve eklentilerin hazır olur. Tarayıcı ilk bağlantıda senden izin ister.")),
        ("settings", tr("Girişleri hatırla"), tr("Xtudio penceresinde yaptığın girişler kalsın istiyorsan Ayarlar, Tarayıcı bölümünde temiz oturumla başlamayı kapat."))), ""),
    ("results", tr("Koşum"), tr("Her çalıştırma saklanır. Ne zaman, hangi adımda, neden başarısız olduğunu sonradan da görürsün."), "results", (
        ("page", tr("Geçmişe bak"), tr("Soldan bir çalıştırma seç. Adımları, süreleri ve ekran görüntüleri sağda görünür. Görüntüye tıklayınca büyür.")),
        ("trash", tr("Sil"), tr("Ctrl veya Shift ile birden çok sonuç seç, Delete tuşuna bas. Birkaç adımlık denemeler aynı gün için tek satırda toplanır.")),
        ("save", tr("Paylaş"), tr("Dışa aktar düğmesi görüntüleri içinde taşıyan tek bir HTML dosyası veya ZIP oluşturur. Alıcının Xtudio kurması gerekmez.")),
        ("run", tr("Yeniden çalıştır"), tr("Seçili sonuçtaki testleri bugünkü hâlleriyle yeniden çalıştırır.")),
        ("video", tr("Videosunu izle"), tr("Bütün test tek bir MP4 dosyasıdır, altında o anki adım yazar. Yukarı ve aşağı oklarla adım adım gezebilirsin. Dosyalar menüdeki Ekran videoları klasöründe durur.")),
        ("settings", tr("Ne kadar saklansın"), tr("Ayarlar, Çalıştırma bölümünden görüntü ve videoların ne zaman saklanacağını, kaç sonucun tutulacağını seçebilirsin."))), ""),
    ("text", tr("Kod görünümü"), tr("Kod yazman gerekmez. Yine de istersen menüdeki Görünüm bölümünden veya Ayarlar’dan aç, aynı test kod olarak da görünür."), "tests", (
        ("text", tr("Yazmaya başla"), tr("Birkaç harf yaz, önerilerden seç. Önce nesne, sonra işlem, sonra değer gelir.")),
        ("warning", tr("Yanlış satır"), tr("Düzeltilmesi gereken satır işaretlenir. Adımlar bu sırada son geçerli hâlinde bekler.")),
        ("copy", tr("Python testine dönüştür"), tr("Adım listesine sığmayan kod gerekiyorsa testin Python kopyasını oluştur. Adım testi olduğu gibi kalır."))), ""),
    ("project", tr("Proje ve dosyalar"), tr("Proje sıradan bir klasördür. Kopyalayabilir, yedekleyebilir veya ekiple paylaşabilirsin."), "", (
        ("group", "test_cases, test_suites", tr("Testlerin ve test setlerin.")),
        ("object", "objects", tr("Kaydedilen web ve Windows nesneleri.")),
        ("image", "images, regions", tr("Aranacak görseller, tıklama noktaları ve arama bölgeleri.")),
        ("save", "variables, configuration", tr("Ortamlara göre değişen değerler ve çalışma ayarları.")),
        ("page", "reports", tr("Çalıştırma sonuçları ve ekran görüntüleri."))),
     tr("Menüdeki ZIP olarak dışa aktar, projeyi tek dosyada toplar.")),
    ("refresh", tr("Güncelleme"), tr("Kurulu sürüm: Xtudio {}. Güncelleme yalnız programı değiştirir; projelerin, ayarların ve kayıtlı parolaların yerinde kalır.", VERSION), "", (
        ("download", tr("Yeni paketi çıkar"), tr("Yeni sürümün ZIP dosyasını boş bir klasöre çıkar. Kurulu klasörün üzerine çıkarma.")),
        ("run", tr("Kur.bat dosyasını aç"), tr("Xtudio’yu kapat, çıkardığın klasördeki Kur.bat dosyasına çift tıkla. Kurulu Xtudio’yu kendisi bulur, önce yedek alır, sonra günceller.")),
        ("check", tr("Kendini dener"), tr("Yeni sürüm bu bilgisayarda açılmazsa eski sürüm kendiliğinden geri gelir.")),
        ("undo", tr("Eski sürüme dön"), tr("Kurulu klasördeki Kur.bat dosyasını aç. Bir önceki sürüme dönmeyi sorar, projelerin yine değişmez."))),
     tr("Yedekler %LOCALAPPDATA%\\Xtudio\\yedek klasöründe durur. İstediğin zaman silebilirsin.")),
)
KEYS = ((tr("Testler: testi çalıştır"), "F5"), (tr("Kayıt: taslağı oynat"), "F5"), (tr("Nesneler: sayfayı tara"), "F5"), (tr("Koşum: yeniden çalıştır"), "F5"),
        (tr("Depo: ekranda göster veya dinle"), "F5"), (tr("Duraklat veya devam et"), "F8"), (tr("Sonraki adım"), "F10"),
        (tr("Testi, kaydı veya taslağı durdur"), "F6"), (tr("Geri al"), "Ctrl+Z"), (tr("Yinele"), "Ctrl+Y"), (tr("Tıklayarak seç"), "Ctrl+1"), (tr("Çoklu seç"), "Ctrl+2"),
        (tr("Canlı tarama"), "Ctrl+3"), (tr("Görüntü yakala"), "Ctrl+Shift+C"), (tr("İşlemleri kaydet"), "Ctrl+Shift+R"),
        (tr("Adımı taşı"), "Alt+Up"), (tr("Komut ara"), "Ctrl+P"), (tr("Kaydet"), "Ctrl+S"), (tr("Bu sayfa"), "F1"))


class HelpSign(QWidget):
    def __init__(self, glyph):
        super().__init__()
        self.glyph = glyph
        self.setFixedSize(scaled(36), scaled(36))

    def paintEvent(self, event):
        painter, palette = QPainter(self), colors()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette["selection"]))
        painter.drawRoundedRect(QRectF(self.rect()), 11, 11)
        size = scaled(18)
        draw_icon(painter, self.glyph, palette["text"], (self.width() - size) / 2, self.rect(), size)
        painter.end()


class KeyCap(QLabel):
    def __init__(self, keys):
        super().__init__(key_text(keys))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumWidth(scaled(54))
        self.setContentsMargins(9, 3, 9, 3)

    def paintEvent(self, event):
        painter, palette = QPainter(self), colors()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(palette["line"]), 1))
        painter.setBrush(QColor(palette["surface"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 7, 7)
        painter.end()
        super().paintEvent(event)


def wrapped(label):
    label.setWordWrap(True)
    return label


class HelpPage(SidePage):
    def __init__(self):
        super().__init__(tr("Yardım"), tr("Yardımı kapat"), tr("Yardım konuları"))
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Ne yapmak istiyorsun?"))
        self.search.setAccessibleName(tr("Yardımda ara"))
        self.search.textChanged.connect(self.filter)
        field = QHBoxLayout()
        field.setContentsMargins(14, 0, 14, 10)
        field.addWidget(self.search)
        self.menu.insertLayout(1, field)
        self.menu.insertWidget(2, line())
        self.list.currentItemChanged.connect(lambda item, _: item and self.show_topic(item.data(ROLE)))
        self.area = None
        self.filter("")

    @staticmethod
    def words(index):
        if index == len(TOPICS):
            return folded(" ".join([tr("Klavye kısayolları"), *(word for pair in KEYS for word in pair)]))
        _, title, lead, _, cards, tip = TOPICS[index]
        return folded(" ".join([title, lead, tip, *(word for card in cards for word in card[1:])]))

    def filter(self, text):
        query = folded(text).split()
        self.list.clear()
        for index in range(len(TOPICS) + 1):
            words = self.words(index)
            if all(word in words for word in query):
                glyph, title = TOPICS[index][:2] if index < len(TOPICS) else ("keyboard", tr("Klavye kısayolları"))
                self.add_choice(glyph, title, index)
        if self.list.count():
            self.list.setCurrentRow(0)
        else:
            self.show_missing()

    def fresh(self):
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(30, 24, 30, 24)
        column = QWidget()
        column.setMaximumWidth(scaled(760))
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        outer.addWidget(column, 10)
        outer.addStretch(1)
        if self.area is not None:
            self.content.removeWidget(self.area)
            self.area.hide()
            self.area.deleteLater()
        self.area = scroll_area(page)
        self.content.addWidget(self.area)
        return layout

    def head(self, layout, title, lead):
        big = wrapped(QLabel(title))
        big.setProperty("hero", True)
        intro = wrapped(QLabel(lead))
        intro.setProperty("lead", True)
        layout.addWidget(big)
        layout.addWidget(intro)
        layout.addSpacing(6)

    def show_missing(self):
        layout = self.fresh()
        self.head(layout, tr("Bununla ilgili bir konu yok"), tr("Daha kısa bir kelime dene, örneğin “görsel” veya “bekleme”."))
        layout.addStretch()

    def show_topic(self, index):
        layout = self.fresh()
        if index == len(TOPICS):
            self.head(layout, tr("Klavye kısayolları"), tr("F5 bulunduğun ekranın asıl işini yapar. Hepsini ezberlemen gerekmez."))
            for label, keys in KEYS:
                row = QHBoxLayout()
                row.addWidget(QLabel(label), 1)
                row.addWidget(KeyCap(keys))
                layout.addLayout(row)
                layout.addWidget(line())
            layout.addStretch()
            return
        _, title, lead, page, cards, tip = TOPICS[index]
        self.head(layout, title, lead)
        for glyph, name, text in cards:
            card = QFrame()
            card.setProperty("card", True)
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 12, 16, 12)
            row.setSpacing(14)
            row.addWidget(HelpSign(glyph), 0, Qt.AlignmentFlag.AlignTop)
            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(heading(name))
            texts.addWidget(wrapped(QLabel(text)))
            row.addLayout(texts, 1)
            layout.addWidget(card)
        if tip:
            layout.addWidget(wrapped(muted(tr("İpucu: {}", tip))))
        actions = QHBoxLayout()
        if page:
            actions.addWidget(button(tr("Bu ekrana git"), lambda: self.opened.emit(page), outline=True, glyph="arrow"))
        if index + 1 <= len(TOPICS):
            following = TOPICS[index + 1][1] if index + 1 < len(TOPICS) else tr("Klavye kısayolları")
            actions.addWidget(button(tr("Sıradaki konu: {}", following), lambda: self.open_topic(index + 1), quiet=True))
        actions.addStretch()
        layout.addSpacing(4)
        layout.addLayout(actions)
        layout.addStretch()

    def open_topic(self, index):
        self.search.clear()
        self.list.setCurrentRow(index)
