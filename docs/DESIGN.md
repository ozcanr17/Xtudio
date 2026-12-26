# Tasarım dili

Xtudio tek bir koyu tema kullanır. Renk, yarıçap ve yazı boyutları [`app/ui/components/theme.py`](../app/ui/components/theme.py) içinde tanımlıdır; ekran kodunda ayrı renk yazılmaz.

- **Yüzeyler** Başlık, zemin, panel, kart ve giriş alanı aynı gri-mavi tonun komşu basamaklarıdır. Ayrım çizgiden çok tonla yapılır.
- **Köşeler** Düğme, giriş alanı ve seçili satır 8 px, metin kutusu 10 px, kart ve menü 12 px, panel 14 px. Durum etiketleri hap biçimindedir.
- **Vurgu** Sarı yalnızca sıradaki asıl işlem, mercan yalnızca kayıt, hata ve durak, kırmızı yalnızca testin bittiği yer, mavi seçim ve odak içindir. Seçim yumuşak dolguyla, klavye odağı ince çerçeveyle gösterilir.
- **Yazı** Figtree, 14 px, ikincil metin 13 px, normal metin orta kalınlıkta (`WEIGHT`). Yazı tipi Ayarlar’dan seçilir. Harfler FreeType ile renksiz yumuşatılır (`PLATFORM`); bu seçim komut satırıyla verilir ki test edilen uygulamalara geçmesin.
- **Düğmeler** [`app/ui/components/buttons.py`](../app/ui/components/buttons.py) yazıyı büyük harf yüksekliğine, simgeyi çizilen şeklinin ortasına göre yerleştirir. Simge ile yazı arası 7 px, yan boşluk 11 px’tir. Yeni düğmeler `button()` veya `glyph_button()` ile oluşturulur. `tests/test_buttons.py` ortalamayı piksel olarak ölçer.
- **Pencereler** Soru, uyarı ve formlar [`app/ui/components/sheet.py`](../app/ui/components/sheet.py) içindeki `ask`, `choose`, `notify` ve `prompt_*` ile açılır: çerçevesiz panel, ortada, arkası karartılmış, ana pencerenin dışına taşmaz. `QMessageBox` ve `QInputDialog` kullanılmaz.
- **Simgeler** Hepsi Xtudio’nun kendi çizimidir ve [`icons.json`](../app/assets/icons/icons.json) içindedir: 24 birimlik alan, 1,7 kalınlığında yuvarlak uçlu çizgi. `l` ana çizgi, `b` dolu ana şekil, `a` vurgu çizgisi, `f` dolu vurgu, `at` alanın ortasına kaydırma, `w` farklı kalınlıktır. Gri çizgi yeri veya aracı, sarı vurgu orada yapılan işi anlatır. Renkli düğme ve durumlarda (mavi, kırmızı, yeşil, sarı zemin, kapalı) simge tek renktir. Elle boyanan yerlerde `draw_icon` kullanılır; ekranın ölçeğinde çizer ve satırın ortasına yerleştirir.
- **Hatalar** Test hatası adım listesinin altındaki şeritte ([`result_strip.py`](../app/ui/steps/result_strip.py)), uygulama hatası ve çalıştırmayı engelleyen sorun alt çubukta durur. Hata metni göründüğü yerde seçilir ve kopyalanır. Ayrıntı penceresinin sırası: sonuç, neden, öneri, yanında görüntü, en altta kapalı teknik ayrıntı.
- **Ağaç** Yalnız girinti ve açma oku çizilir. Seçili nesnenin üst grupları odak rengindedir.
- **Kaydırma ve bölme** Kaydırma çubuğu 6 px, sessiz tondadır. Paneller arası tutamak yalnız üzerine gelince görünür (`Splitter`).
- **İşlem seçici** Arama, sık kullanılanlar ve gruplar tek listedir. İçine girilen grup, seçili satır dolgusuyla üstte durur.
- **Metinler** Türkçe yazılır ve `tr()` ile sarılır, İngilizcesi [`app/english.json`](../app/english.json) dosyasına eklenir. `tests/test_language.py` eksik çeviriyi bildirir.
