import re

from app.language import tr

RULES = tuple((re.compile(pattern, re.DOTALL), message) for pattern, message in (
    (r"Missing web target|No locator is available|Missing target", "Nesne sayfada bulunamadı. Sayfayı yeniden tarayıp nesneyi kontrol edin."),
    (r"Locator matched (\d+) elements", r"Seçici \1 nesneyle eşleşti. Tek nesneyle eşleşen bir seçici kullanın."),
    (r"Multiple matches|is ambiguous", "Birden fazla nesne eşleşti. Tek nesneyle eşleşen bir seçici kullanın."),
    (r"net::ERR_(?:NAME_NOT_RESOLVED|INTERNET_DISCONNECTED)", "Site bulunamadı. Adresi ve internet bağlantısını kontrol edin."),
    (r"(?:Target|Page) crashed", "Tarayıcı sekmesi çöktü. Testi yeniden çalıştırın."),
    (r"net::ERR_CERT", "Sitenin güvenlik sertifikası geçersiz."),
    (r"net::ERR_FILE_NOT_FOUND", "Dosya bulunamadı. Adresi kontrol edin."),
    (r"net::ERR_CONNECTION", "Siteye bağlanılamadı. Adresi kontrol edip yeniden deneyin."),
    (r"net::ERR_\w+|Cannot navigate to invalid URL", "Sayfa açılamadı. Adresi kontrol edip yeniden deneyin."),
    (r"Target (?:page, context or browser )?(?:has been )?closed|browser has been closed", "Tarayıcı kapandı. Sayfayı yeniden açın."),
    (r"Element is not an <input>|not an <input>, <textarea>", "Bu nesneye metin yazılamıyor. Bir metin alanı seçin."),
    (r"option being selected is not enabled", "Bu seçenek sayfada devre dışı. Başka bir seçenek seçin."),
    (r"did not find some options", "Seçenek listede bulunamadı. Seçenekleri yeniden okuyup listeden seçin."),
    (r"element is not editable", "Alan salt okunur. Yazmaya açılmasını bekleyip yeniden deneyin."),
    (r"element is not enabled", "Nesne etkin değil. Etkinleşmesini bekleyip yeniden deneyin."),
    (r"intercepts pointer events", "Nesnenin önünde başka bir öğe var. Açık pencereyi kapatıp yeniden deneyin."),
    (r"element is not visible|to be visible", "Nesne görünür olmadı. Sayfadaki durumunu kontrol edin."),
    (r"Timeout ([\d.]+)ms exceeded", "İşlem süresi doldu. Nesneyi kontrol edin veya zaman aşımını artırın."),
    (r"Unexpected browser dialog: (.*)", r"Sayfa bir uyarı penceresi açtı: \1"),
    (r"Open a browser session first|No active page", "Önce bir web sayfası açın."),
    (r"Unknown objects reference: (.*)", r"Nesne projede bulunamadı: \1"),
    (r"Ambiguous objects reference: (.*)", r"Bu ada uyan birden fazla nesne var: \1"),
    (r"Unknown \w+ reference: (.*)", r"Kayıt projede bulunamadı: \1"),
    (r"Environment variable is not defined: (.*)", r"Ortam değişkeni tanımlı değil: \1"),
    (r"Variable is not defined: (.*)", r"Değişken tanımlı değil: \1"),
    (r"Library not found: (.*)", r"Kütüphane bulunamadı: \1"),
    (r"Library function not found: (.*)", r"Kütüphane işlevi bulunamadı: \1"),
    (r"Unknown (?:automation )?action: (.*)", r"Bilinmeyen işlem: \1"),
    (r"Unknown browser channel", "Bu tarayıcı desteklenmiyor. Ayarlar’dan Chrome veya Edge seçin."),
    (r"Chromium distribution|is not found at", "Seçilen tarayıcı kurulu değil. Ayarlar’dan başka bir tarayıcı seçin."),
    (r"Set RPA_TESSERACT", "Yazı okumak için Tesseract gerekli. RPA_TESSERACT değişkenine programın yolunu yazın."),
    (r"OCR language is not installed", "Windows bu dilde yazı okuyamıyor. Windows ayarlarındaki Dil bölümünden dili ekleyin veya adımdaki dili boş bırakın."),
    (r"Windows text reader", "Windows yazı okuyucusu yanıt vermedi. Adımı yeniden deneyin."),
    (r"Screen text matched (\d+) places: (.*)", r"“\2” yazısı ekranda \1 yerde var. Adımda bir ekran bölgesi seçin."),
    (r"Image is still on the screen", "Görsel hâlâ ekranda görünüyor."),
    (r"Image did not reach.*Closest match: (\d+)%", r"Görsel ekranda bulunamadı. En yakın benzerlik %\1."),
    (r"Test case exceeded its (\S+) second timeout", r"Test \1 saniyelik süreyi aştı."),
    (r"Window is minimized: (.*)", r"“\1” penceresi simge durumunda. Pencereyi açıp yeniden deneyin."),
    (r"Window .(.+). ?: found 0 matches", r"“\1” penceresi açık değil."),
    (r"Window .(.+).: found (\d+) matches", r"Başlığı “\1” olan \2 pencere var. Yalnız birini açık bırakın."),
    (r"Monitor (\d+) is unavailable", r"\1. ekran bağlı değil."),
    (r"Another Studio execution owns", "Bu masaüstünde başka bir test çalışıyor. Bitmesini bekleyin."),
    (r"Windows locator matched (\d+) controls", r"Seçici \1 Windows nesnesiyle eşleşti."),
    (r"Windows control did not reach", "Windows nesnesi bulunamadı veya beklenen duruma geçmedi."),
    (r"Image was not confirmed|Image did not reach", "Görsel ekranda bulunamadı."),
    (r"OCR text was not found: (.*)", r"Yazı ekranda bulunamadı: \1"),
    (r"Media is (\S+) seconds long", r"Medya \1 saniye. Daha küçük bir süre yazın."),
    (r"Expected HTML media", "Bu nesne ses veya video değil."),
    (r"Image file is unavailable|Could not read image|Invalid image", "Görsel dosyası okunamadı. Dosyayı kontrol edin."),
    (r"Execution stopped", "Çalıştırma durduruldu."),
    (r"Invalid filename: (.*)", r"Bu ad kullanılamaz: \1. Harf veya rakam içeren başka bir ad yazın."),
    (r"Invalid project\.json", "Proje dosyası bozuk. Yedekten geri yükleyin."),
    (r"Unsupported project format: (.*)", r"Proje biçimi desteklenmiyor (\1). Uygulamayı güncelleyin."),
    (r"The project needs a name", "Projeye bir ad verin."),
    (r"A project already exists in (.*)", r"Bu klasörde zaten bir proje var: \1"),
    (r"Path escapes project: (.*)|Expected a project-relative path: (.*)", "Dosya proje klasörünün içinde olmalı."),
    (r"Too many files named (.*)", r"\1 adıyla çok fazla dosya var. Başka bir ad yazın."),
    (r"Choose an engine and a logical object name", "Nesne için bir ad yazın."),
    (r"object already exists: (.*)", r"Bu adda bir nesne zaten var: \1"),
    (r"Unsupported image type: (.*)", r"Bu görsel türü desteklenmiyor: \1. PNG veya JPG seçin."),
    (r"Move requires an existing file", "Yeni yol aynı uzantıyla bitmeli ve dosya yerinde durmalı."),
    (r"project\.json must stay|Cannot delete the project manifest", "Proje dosyası taşınamaz ve silinemez."),
    (r"Update Python path references before moving: (.*)", r"Önce şu Python dosyalarındaki yolu güncelleyin: \1"),
    (r"Resource still in use: (.*)", r"Başka kayıtlar kullanıyor: \1. Önce oradan kaldırın."),
    (r"Save the archive outside", "Arşivi proje klasörünün dışına kaydedin."),
    (r"Select a new or empty destination", "Yeni veya boş bir klasör seçin."),
    (r"Invalid archive entry: (.*)", r"Arşivde geçersiz dosya var: \1"),
    (r"File is not a zip file", "Bu dosya bir proje arşivi değil."),
    (r"Test data must be JSON, CSV or TXT", "Test verisi JSON, CSV veya TXT olmalı."),
    (r"Invalid environment name", "Ortam adı geçersiz."),
    (r"Retry count must be between 0 and 20", "Yineleme sayısı 0 ile 20 arasında olmalı."),
    (r"Repeat count must be", "Tekrar sayısı 1 ile 1000 arasında olmalı."),
    (r"Partial step execution requires", "Python testlerinde tek adım çalıştırılamaz. Testin tamamını çalıştırın."),
    (r"No test cases are selected|Choose a suite or case", "Çalıştırılacak test yok. Bir test veya set seçin."),
    (r"Step selection is out of range", "Seçilen adım testte yok."),
    (r"A setup or teardown step failed", "Hazırlık veya kapanış adımı başarısız oldu."),
    (r"timeout must be positive", "Zaman aşımı sıfırdan büyük olmalı."),
    (r"Wait duration cannot be negative", "Bekleme süresi eksi olamaz."),
    (r"Select an object from the project repository", "Projeden bir nesne seçin."),
    (r"Select a web media object", "Bir video veya ses nesnesi seçin."),
    (r"Use library_name\.function_name", "İşlevi kütüphane.işlev biçiminde yazın."),
    (r"Both drag targets", "Sürüklenen nesne ve hedef aynı türden olmalı."),
    (r"six-digit RGB hex color", "Rengi #365F82 biçiminde yazın."),
    (r"Color tolerance must be", "Renk toleransı 0 ile 255 arasında olmalı."),
    (r"Similarity must be", "Benzerlik 0 ile 1 arasında olmalı."),
    (r"Monitor (\d+) is unavailable", r"Ekran \1 bağlı değil."),
    (r"Region is outside", "Bölge ekranın dışında kalıyor."),
    (r"Tab index (\d+) is out of range", "Bu sırada bir sekme yok."),
    (r"Zoom must be", "Yakınlaştırma yüzde 25 ile 500 arasında olmalı."),
    (r"CDP connection has no test context|Use a local CDP endpoint|connect_over_cdp", "Yerel tarayıcı oturumuna bağlanılamadı. Ayarlar’daki adresi ve tarayıcının açık olduğunu kontrol edin."),
    (r"A browser session is already open", "Tarayıcı zaten açık. İkinci “Tarayıcıyı aç” adımını silin."),
    (r"Windows locator requires", "Windows nesnesinin penceresi veya seçicisi eksik. Nesneyi yeniden seçin."),
    (r"Cannot move or resize this window", "Bu pencere taşınamıyor veya boyutlandırılamıyor."),
    (r"default render endpoint|Audio endpoint", "Ses çıkış aygıtı bulunamadı."),
    (r"Could not open camera: (.*)", r"Kamera açılamadı (\1). Takılı olduğundan ve başka bir uygulamanın kullanmadığından emin ol."),
    (r"Could not open video source: (.*)", r"Video açılamadı: \1"),
    (r"expected a JSON object", "dosya beklenen biçimde değil"),
    (r"duplicate ID also in (.*)", r"aynı kimlik şurada da var: \1"),
    (r"missing (?:script|data|file|mask) (.*)", r"dosya bulunamadı: \1"),
    (r"unknown action (.*)", r"bilinmeyen işlem: \1"),
    (r"(\S+) requires a target", "bir adımın nesnesi seçilmemiş"),
    (r"^([^:\n]+\.json): (?:Expecting|Extra data|Invalid|Unterminated|\[Errno)", r"\1 okunamadı. Dosya bozuk veya eksik."),
    (r"\[WinError 32\]|\[Errno 13\]", "Dosya başka bir programda açık veya erişim izni yok."),
    (r"\[Errno 28\]", "Diskte yer kalmadı."),
))


ADVICE = tuple((re.compile(pattern, re.DOTALL), lines) for pattern, lines in (
    (r"Missing web target|No locator is available|Missing target", (
        "Test bu adıma gelmeden önce sayfa değişmiş olabilir. Ekran görüntüsünde doğru sayfa açık mı, bak.",
        "Nesne geç geliyorsa adımın zaman aşımını artır veya öncesine nesneyi bekleyen bir adım ekle.",
        "Site güncellendiyse Tıklayarak Seç ile nesneyi yeniden seç.")),
    (r"Locator matched|Multiple matches|is ambiguous|locator matched", (
        "Sayfada aynı görünen birden çok nesne var. Nesneler ekranında bu nesneyi açıp daha belirgin bir seçici seç.",
        "Tıklayarak Seç ile doğrudan istediğin nesneye tıklayıp adımın nesnesini değiştir.")),
    (r"intercepts pointer events", (
        "Çerez bildirimi, reklam veya açık bir pencere nesneyi örtüyor olabilir. Önce onu kapatan bir adım ekle.",
        "Sayfa hâlâ yükleniyorsa öncesine bir bekleme ekle.")),
    (r"element is not enabled|option being selected is not enabled", (
        "Zorunlu bir alan boş kalmış olabilir. Önceki adımların formu doldurduğunu kontrol et.",)),
    (r"element is not visible|to be visible", (
        "Nesne kapalı bir menüde veya sekmede olabilir. Önce onu açan bir adım ekle.",
        "Sayfanın yüklenmesi uzun sürüyorsa adımın zaman aşımını artır.")),
    (r"Timeout ([\d.]+)ms exceeded", (
        "Ekran görüntüsünde sayfa hâlâ yükleniyor görünüyorsa zaman aşımını artır.",
        "Sayfa beklenmedik bir yerdeyse önceki adımları kontrol et.")),
    (r"net::ERR_", ("Adresi kendi tarayıcında aç. Orada da açılmıyorsa sorun testte değil, sitede veya bağlantıdadır.",)),
    (r"Open a browser session first|No active page", (
        "Testi baştan çalıştır veya önce sayfayı açan bir test çalıştır.",
        "Ayarlar, Tarayıcı bölümünde Test bitince tarayıcı açık kalsın seçiliyse tek adımlar açık sayfada çalışır.")),
    (r"browser has been closed|Target .*closed", ("Test çalışırken tarayıcı penceresini kapatma.",)),
))
CODE_ERROR = re.compile(r"^(?:TypeError|AttributeError|KeyError|IndexError|NameError|RuntimeError|UnboundLocalError|AssertionError)\b")


class Story:
    __slots__ = ("cause", "advice", "detail")

    def __init__(self, cause, advice, detail):
        self.cause, self.advice, self.detail = cause, advice, detail


def explain(error):
    text = str(error).strip()
    for pattern, message in RULES:
        if match := pattern.search(text):
            return match.expand(tr(message)).splitlines()[0]
    if CODE_ERROR.search(text):
        return tr("Adım çalışırken programda beklenmeyen bir sorun çıktı. Ayrıntısını sonuca tıklayarak görebilirsin.")
    line = text.splitlines()[0] if text else ""
    return re.sub(r"^(?:\w+(?:Error|Failure|Target|Exception)):\s*", "", line) or tr("İşlem tamamlanamadı.")


def describe(error):
    text, said = str(error).strip(), explain(error)
    lines = next((lines for pattern, lines in ADVICE if pattern.search(text)), ())
    cause, _, remedy = said.partition(". ")
    advice = [part for part in (remedy, *map(tr, lines)) if part]
    return Story(cause.rstrip(".") + "." if remedy else said, tuple(advice), "" if text == said else text)
