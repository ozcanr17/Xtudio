import re

from app.language import tr

RULES = tuple((re.compile(pattern, re.DOTALL), message) for pattern, message in (
    (r"Missing web target|No locator is available|Missing target", "Nesne sayfada bulunamadı. Sayfayı yeniden tarayıp nesneyi kontrol et."),
    (r"Locator matched (\d+) elements", r"Seçici sayfada \1 nesneye uyuyor. Yalnız istediğin nesneye uyan bir seçici seç."),
    (r"Multiple matches|is ambiguous", "Seçici sayfada birden çok nesneye uyuyor. Yalnız istediğin nesneye uyan bir seçici seç."),
    (r"net::ERR_(?:NAME_NOT_RESOLVED|INTERNET_DISCONNECTED)", "Site bulunamadı. Adresi ve internet bağlantısını kontrol et."),
    (r"(?:Target|Page) crashed", "Tarayıcı sekmesi çöktü. Testi yeniden çalıştır."),
    (r"net::ERR_CERT", "Sitenin güvenlik sertifikası geçersiz."),
    (r"net::ERR_FILE_NOT_FOUND", "Dosya bulunamadı. Adresi kontrol et."),
    (r"net::ERR_CONNECTION", "Siteye bağlanılamadı. Adresi kontrol edip yeniden dene."),
    (r"net::ERR_\w+|Cannot navigate to invalid URL", "Sayfa açılamadı. Adresi kontrol edip yeniden dene."),
    (r"Target (?:page, context or browser )?(?:has been )?closed|browser has been closed", "Tarayıcı kapandı, adım bu yüzden çalışamadı."),
    (r"Element is not an <input>|not an <input>, <textarea>", "Bu nesneye metin yazılamıyor. Bir metin alanı seç."),
    (r"option being selected is not enabled", "Bu seçenek sayfada devre dışı. Başka bir seçenek seç."),
    (r"did not find some options", "Seçenek listede bulunamadı. Seçenekleri yeniden okuyup listeden seç."),
    (r"element is not editable", "Alan salt okunur. Yazmaya açılmasını bekleyip yeniden dene."),
    (r"element is not enabled", "Nesne etkin değil. Etkinleşmesini bekleyip yeniden dene."),
    (r"intercepts pointer events", "Nesnenin önünde başka bir öğe var. Açık pencereyi kapatıp yeniden dene."),
    (r"element is not visible|to be visible", "Nesne görünür olmadı. Sayfadaki durumunu kontrol et."),
    (r"Timeout ([\d.]+)ms exceeded", "İşlem süresi doldu. Nesneyi kontrol et veya adımın en çok bekleme süresini artır."),
    (r"Unexpected browser dialog: (.*)", r"Sayfa bir uyarı penceresi açtı: \1"),
    (r"Open a browser session first|No active page", "Açık bir web sayfası yok. Bu adımdan önce tarayıcıyı ve sayfayı açan adımları ekle."),
    (r"Unknown objects reference: (.*)", r"Nesne projede bulunamadı: \1"),
    (r"Ambiguous objects reference: (.*)", r"Bu ada uyan birden fazla nesne var: \1"),
    (r"Unknown \w+ reference: (.*)", r"Kayıt projede bulunamadı: \1"),
    (r"Environment variable is not defined: (.*)", r"Ortam değişkeni tanımlı değil: \1"),
    (r"Variable is not defined: (.*)", r"Değişken tanımlı değil: \1"),
    (r"Library not found: (.*)", r"Kütüphane bulunamadı: \1. Adını kontrol et."),
    (r"Library function not found: (.*)", r"Kütüphane işlevi bulunamadı: \1. Adını kontrol et."),
    (r"Unknown (?:automation )?action: (.*)", r"Bilinmeyen işlem: \1"),
    (r"Unknown browser channel", "Bu tarayıcı desteklenmiyor. Ayarlar’dan Chrome veya Edge seç."),
    (r"Chromium distribution|is not found at", "Seçilen tarayıcı kurulu değil. Ayarlar’dan başka bir tarayıcı seç."),
    (r"Set RPA_TESSERACT", "Yazı okumak için Tesseract gerekli. RPA_TESSERACT değişkenine programın yolunu yaz."),
    (r"OCR language is not installed", "Windows bu dilde yazı okuyamıyor. Windows ayarlarındaki Dil bölümünden dili ekle veya adımdaki dili boş bırak."),
    (r"Windows text reader", "Windows yazı okuyucusu yanıt vermedi. Adımı yeniden dene."),
    (r"Screen text matched (\d+) places: (.*)", r"“\2” yazısı ekranda \1 yerde var. Adımda bir ekran bölgesi seç."),
    (r"Image is still on the screen", "Görsel hâlâ ekranda görünüyor, görünmemesi bekleniyordu."),
    (r"Image was not confirmed.*Closest match: (\d+)%", r"Aranan görsel videoda bulunamadı, en yakın benzerlik %\1."),
    (r"Image did not reach.*Closest match: (\d+)%", r"Aranan görsel ekranda bulunamadı, en yakın benzerlik %\1."),
    (r"Test case exceeded its (\S+) second timeout", r"Test \1 saniyelik süreyi aştı."),
    (r"Window is minimized: (.*)", r"“\1” penceresi simge durumunda. Pencereyi açıp yeniden dene."),
    (r"Window .(.+). ?: found 0 matches", r"“\1” penceresi açık değil. Öncesine programı açan bir adım ekle."),
    (r"Window .(.+).: found (\d+) matches", r"Başlığı “\1” olan \2 pencere var. Yalnız birini açık bırak."),
    (r"Monitor (\d+) is unavailable", r"\1. ekran bağlı değil. Ekranı bağla veya adımda başka bir ekran seç."),
    (r"Another Studio execution owns", "Bu masaüstünde başka bir test çalışıyor. Bitmesini bekle."),
    (r"Windows locator matched (\d+) controls", r"Seçici pencerede \1 nesneye uyuyor. Nesneyi yeniden seç."),
    (r"Windows control did not reach", "Nesne pencerede bulunamadı veya beklenen duruma geçmedi. Pencerenin açık olduğunu kontrol et."),
    (r"Image was not confirmed", "Aranan görsel videoda bulunamadı."),
    (r"Image did not reach", "Aranan görsel ekranda bulunamadı."),
    (r"Image matched (\d+) places", r"Görsel ekranda \1 yerde var. Bir ekran bölgesi seç veya görseli çevresiyle birlikte daha büyük al."),
    (r"Not a checkbox or radio button", "Bu nesne işaretlenemiyor. Bir onay kutusu seç."),
    (r"Cannot uncheck radio button", "Seçenek düğmesinin işareti kaldırılamaz. Aynı gruptan başka bir seçeneği işaretle."),
    (r"Use a duration of 0\.02", "Süre 0,02 ile 120 saniye arasında, ses eşiği 0’dan büyük ve en çok 1 olmalı."),
    (r"no visible bounds|no layout bounds", "Nesne sayfada yer kaplamıyor. Görünür olmasını bekleyip yeniden dene."),
    (r"Invalid web locator|Missing value for \w+ locator|Expected an image pattern", "Nesnenin seçicisi eksik. Nesneyi yeniden seç."),
    (r"Unsupported (?:web|Windows|image) operation: (.*)", r"Bu işlem bu nesnede kullanılamaz: \1"),
    (r"Unknown (?:mouse|window) operation: (.*)|Unknown Inspector mode: (.*)", r"Bilinmeyen işlem: \1\2"),
    (r"Could not determine (?:window|client) bounds", "Pencerenin yeri okunamadı. Pencerenin açık olduğunu kontrol et."),
    (r"Window did not reach the requested state: (.*)", r"“\1” penceresi beklenen duruma geçmedi. Pencerenin açık olduğunu kontrol et."),
    (r"Could not (?:enumerate the desktop|identify the Windows desktop)", "Windows masaüstüne ulaşılamadı. Ekran kilitliyse kilidini aç."),
    (r"Could not initialize COM|Typelib different|comtypes", "Windows nesnelerine ulaşılamadı. Uygulamayı yeniden başlatıp dene."),
    (r"requires a Windows session", "Bu işlem yalnız Windows’ta çalışır."),
    (r"A region needs positive|Coordinate scale must be", "Bölgenin genişliği ve yüksekliği sıfırdan büyük olmalı."),
    (r"Circular region reference|Unknown region type", "Ekran bölgesinin tanımı geçersiz. Bölgeyi yeniden seç."),
    (r"Video region falls outside", "Bölge videonun görüntüsünün dışında kalıyor."),
    (r"Could not encode image", "Görüntü kaydedilemedi. Diskte yer olduğunu kontrol et."),
    (r"image mask must match", "Görselin maskesi görselle aynı boyutta olmalı ve boş olmamalı."),
    (r"Provide up to 30 scales", "En çok 30 ölçek yazılabilir, her biri 0,05 ile 10 arasında olmalı."),
    (r"Match policy must be|Match strategy must be", "Görsel arama ayarı geçersiz. Eşleşme unique veya best, yöntem color, gray veya edge olmalı."),
    (r"Text reader did not answer", "Yazı okuyucusu yanıt vermedi. Adımı yeniden dene."),
    (r"Configuration (.*) requires a JSON object|(.*) must be a JSON object", r"Ayar dosyası bozuk: \1\2"),
    (r"Invalid (?:test )?case mode: (.*)", r"Testin türü tanınmıyor: \1"),
    (r"A partial run requires exactly one case", "Tek adım çalıştırmak için tek bir test seç."),
    (r"Setup and teardown expect", "Hazırlık ve kapanış bölümüne yalnız adım listesi veya kütüphane işlevi yazılabilir."),
    (r"Run this script inside", "Bu kod yalnız Xtudio içinden çalıştırılabilir."),
    (r"Unknown object engine: (.*)", r"Nesnenin türü tanınmıyor: \1"),
    (r"File name too long|\[Errno 36\]|\[WinError 206\]", "Dosyanın adı veya yolu çok uzun. Daha kısa bir ad yaz."),
    (r"OCR text was not found: (.*)", r"Yazı ekranda bulunamadı: \1"),
    (r"Media is (\S+) seconds long", r"Medya \1 saniye. Daha küçük bir süre yaz."),
    (r"Expected HTML media", "Bu nesne ses veya video değil."),
    (r"Image file is unavailable|Could not read image|Invalid image", "Görselin dosyası projede yok veya açılamıyor. Depo ekranında görseli yeniden al."),
    (r"Execution stopped", "Çalıştırma durduruldu."),
    (r"Invalid filename: (.*)", r"Bu ad kullanılamaz: \1. Harf veya rakam içeren başka bir ad yaz."),
    (r"Invalid project\.json", "Proje dosyası bozuk. Yedekten geri yükle."),
    (r"Unsupported project format: (.*)", r"Bu proje daha yeni bir Xtudio ile kaydedilmiş (biçim \1). Hiçbir şeyi değişmedi. Açmak için Xtudio'yu güncelle."),
    (r"The project needs a name", "Projeye bir ad ver."),
    (r"A project already exists in (.*)", r"Bu klasörde zaten bir proje var: \1"),
    (r"Path escapes project: (.*)|Expected a project-relative path: (.*)", "Dosya proje klasörünün içinde olmalı."),
    (r"Too many files named (.*)", r"\1 adıyla çok fazla dosya var. Başka bir ad yaz."),
    (r"Choose an engine and a logical object name", "Nesne için bir ad yaz."),
    (r"object already exists: (.*)", r"Bu adda bir nesne zaten var: \1"),
    (r"No readable text in the image", "Görsel bulundu ama üzerinde okunabilen yazı yok. Yazının tamamını içeren daha geniş bir görsel al."),
    (r"Unsupported image type: (.*)", r"Bu görsel türü desteklenmiyor: \1. PNG veya JPG seç."),
    (r"Move requires an existing file", "Yeni yol aynı uzantıyla bitmeli ve dosya yerinde durmalı."),
    (r"project\.json must stay|Cannot delete the project manifest", "Proje dosyası taşınamaz ve silinemez."),
    (r"Update Python path references before moving: (.*)", r"Önce şu Python dosyalarındaki yolu güncelle: \1"),
    (r"Resource still in use: (.*)", r"Başka kayıtlar kullanıyor: \1. Önce oradan kaldır."),
    (r"Save the archive outside", "Arşivi proje klasörünün dışına kaydet."),
    (r"Select a new or empty destination", "Yeni veya boş bir klasör seç."),
    (r"Invalid archive entry: (.*)", r"Arşivde geçersiz dosya var: \1"),
    (r"File is not a zip file", "Bu dosya bir proje arşivi değil."),
    (r"Test data must be JSON, CSV or TXT", "Test verisi JSON, CSV veya TXT olmalı."),
    (r"Invalid environment name", "Ortam adı geçersiz."),
    (r"Retry count must be between 0 and 20", "Yineleme sayısı 0 ile 20 arasında olmalı."),
    (r"Repeat count must be", "Tekrar sayısı 1 ile 1000 arasında olmalı."),
    (r"Partial step execution requires", "Python testlerinde tek adım çalıştırılamaz. Testin tamamını çalıştır."),
    (r"No test cases are selected|Choose a suite or case", "Çalıştırılacak test yok. Bir test veya set seç."),
    (r"Step selection is out of range", "Seçilen adım testte yok."),
    (r"A setup or teardown step failed", "Hazırlık veya kapanış adımı başarısız oldu. Önce o adımı düzelt."),
    (r"timeout must be positive", "En çok bekleme süresi sıfırdan büyük olmalı."),
    (r"Wait duration cannot be negative", "Bekleme süresi eksi olamaz."),
    (r"Select an object from the project repository", "Projeden bir nesne seç."),
    (r"Select a web media object", "Bir video veya ses nesnesi seç."),
    (r"Use library_name\.function_name", "İşlevi kütüphane.işlev biçiminde yaz."),
    (r"Both drag targets", "Sürüklenen nesne ve hedef aynı türden olmalı."),
    (r"six-digit RGB hex color", "Rengi #365F82 biçiminde yaz."),
    (r"Color tolerance must be", "Renk toleransı 0 ile 255 arasında olmalı."),
    (r"Similarity must be", "Benzerlik 0 ile 1 arasında olmalı."),
    (r"Region is outside", "Bölge ekranın dışında kalıyor. Bölgeyi yeniden seç."),
    (r"Tab index (\d+) is out of range", "Bu sırada bir sekme yok. Adımdaki sekme sırasını kontrol et."),
    (r"Zoom must be", "Yakınlaştırma yüzde 25 ile 500 arasında olmalı."),
    (r"CDP connection has no test context|Use a local CDP endpoint|connect_over_cdp", "Yerel tarayıcı oturumuna bağlanılamadı. Ayarlar’daki adresi ve tarayıcının açık olduğunu kontrol et."),
    (r"A browser session is already open", "Tarayıcı zaten açık. İkinci “Tarayıcıyı aç” adımını sil."),
    (r"Windows locator requires", "Windows nesnesinin penceresi veya seçicisi eksik. Nesneyi yeniden seç."),
    (r"Cannot move or resize this window", "Bu pencere taşınamıyor veya boyutlandırılamıyor."),
    (r"Sound file is unavailable|Unsupported sound file", "Adımın aradığı ses projede yok veya açılamıyor. Depo ekranında sesi yeniden kaydet veya adımda başka bir ses seç."),
    (r"recorded sound is silent", "Seçilen bölümde ses yok. Depo ekranında çizgileri sesin olduğu yere sürükle veya sesi yeniden kaydet."),
    (r"Application sound", "Bu Windows sürümünde tek uygulamanın sesi dinlenemiyor. Adımda bütün bilgisayarı dinle."),
    (r"default render endpoint|Audio endpoint", "Ses çıkış aygıtı bulunamadı. Hoparlör veya kulaklığın bağlı ve açık olduğunu kontrol et."),
    (r"Could not open camera: (.*)", r"Kamera açılamadı (\1). Takılı olduğundan ve başka bir uygulamanın kullanmadığından emin ol."),
    (r"Could not open video source: (.*)", r"Video açılamadı: \1. Dosyanın yerini ve türünü kontrol et."),
    (r"Frames must be", "Kare sayısı 1 ile 60 arasında olmalı, izin verilen hareket eksi olamaz."),
    (r"Frame stride must be", "Kare aralığı 1 ile 120 arasında olmalı."),
    (r"invalid literal for int\(\)[^:]*: '(.*)'|could not convert string to float: '(.*)'", r"Sayı beklenen yerde “\1\2” yazıyor. Adımdaki sayıyı düzelt."),
    (r"expected a JSON object", "dosya beklenen biçimde değil"),
    (r"duplicate ID also in (.*)", r"aynı kimlik şurada da var: \1"),
    (r"missing (?:script|data|file|mask) (.*)", r"dosya bulunamadı: \1"),
    (r"unknown action (.*)", r"bilinmeyen işlem: \1"),
    (r"(\S+) requires a target", "bir adımın nesnesi seçilmemiş"),
    (r"^([^:\n]+\.json): (?:Expecting|Extra data|Invalid|Unterminated|\[Errno)", r"\1 okunamadı. Dosya bozuk veya eksik."),
    (r"\[WinError 32\]|\[Errno 13\]", "Dosya başka bir programda açık veya erişim izni yok. O programı kapatıp yeniden dene."),
    (r"Protocol error \(", "Tarayıcı bir komutu kabul etmedi. Açık test tarayıcısını kapatıp yeniden dene."),
    (r"\[Errno 28\]", "Diskte yer kalmadı. Yer açıp yeniden dene."),
    (r"\[Errno 2\]|\[WinError [23]\]", "Dosya veya klasör bulunamadı. Yerini kontrol et."),
    (r"\[Errno 17\]|\[WinError 183\]", "Bu adda bir dosya veya klasör zaten var. Başka bir ad yaz."),
    (r"\[Errno 10061\]|\[WinError 10061\]|Connection refused", "Bağlantı kurulamadı. Karşıdaki programın veya sitenin açık olduğunu kontrol et."),
    (r"^timed out$|The read operation timed out", "Beklenen yanıt gelmedi. Bağlantını kontrol edip yeniden dene."),
    (r"codec can't decode", "Dosyadaki yazı okunamadı. Dosyayı UTF-8 olarak kaydedip yeniden dene."),
    (r"^(?:Expecting |Extra data|Unterminated string|Invalid control character)", "Dosyanın içi bozuk veya eksik, okunamadı."),
))


ADVICE = tuple((re.compile(pattern, re.DOTALL), lines) for pattern, lines in (
    (r"Missing web target|No locator is available|Missing target", (
        "Test bu adıma gelmeden önce sayfa değişmiş olabilir. Ekran görüntüsünde doğru sayfa açık mı, bak.",
        "Nesne geç geliyorsa adımın en çok bekleme süresini artır veya öncesine nesneyi bekleyen bir adım ekle.",
        "Site güncellendiyse Tıklayarak seç ile nesneyi yeniden seç.")),
    (r"Locator matched|Multiple matches|is ambiguous|locator matched", (
        "Sayfada aynı görünen birden çok nesne var. Nesneler ekranında bu nesneyi açıp daha belirgin bir seçici seç.",
        "Tıklayarak seç ile doğrudan istediğin nesneye tıklayıp adımın nesnesini değiştir.")),
    (r"intercepts pointer events", (
        "Çerez bildirimi, reklam veya açık bir pencere nesneyi örtüyor olabilir. Önce onu kapatan bir adım ekle.",
        "Sayfa hâlâ yükleniyorsa öncesine bir bekleme ekle.")),
    (r"element is not enabled|option being selected is not enabled", (
        "Zorunlu bir alan boş kalmış olabilir. Önceki adımların formu doldurduğunu kontrol et.",)),
    (r"element is not visible|to be visible", (
        "Nesne kapalı bir menüde veya sekmede olabilir. Önce onu açan bir adım ekle.",
        "Sayfanın yüklenmesi uzun sürüyorsa adımın en çok bekleme süresini artır.")),
    (r"Timeout ([\d.]+)ms exceeded", (
        "Ekran görüntüsünde sayfa hâlâ yükleniyor görünüyorsa adımın en çok bekleme süresini artır.",
        "Sayfa beklenmedik bir yerdeyse önceki adımları kontrol et.")),
    (r"net::ERR_", ("Adresi kendi tarayıcında aç. Orada da açılmıyorsa sorun testte değil, sitede veya bağlantıdadır.",)),
    (r"Open a browser session first|No active page", (
        "Testi baştan çalıştır veya önce sayfayı açan bir test çalıştır.",
        "Ayarlar, Tarayıcı bölümünde Test bitince tarayıcı açık kalsın seçiliyse tek adımlar açık sayfada çalışır.")),
    (r"browser has been closed|Target .*closed", ("Tarayıcıyı sen kapattıysan sorun yok, yeniden çalıştırman yeterli.",)),
))
PREFIX = re.compile(r"^(?:\w+(?:Error|Failure|Target|Exception)|Mismatch|NoPage|StillThere|Frozen|BrowserGone):\s*")
CODE_ERROR = re.compile(r"^(?:TypeError|AttributeError|KeyError|IndexError|NameError|RuntimeError|UnboundLocalError|AssertionError)\b")

BUGS = (AttributeError, TypeError, LookupError, NameError, ArithmeticError, ImportError, RecursionError)
BUG_TEXT = re.compile(r"object has no attribute|NoneType|not subscriptable|object is not (?:callable|iterable)|positional argument|unexpected keyword argument|index out of range$"
                      r"|values to unpack|has no len\(\)|unsupported operand|C\+\+ object")


def is_bug(error):
    return isinstance(error, BUGS) or bool(BUG_TEXT.search(str(error)))


OURS = tr("Bu, Xtudio'dan kaynaklanan bir hata. Son işlem tamamlanmadı, kayıtlı çalışmaların duruyor. Yeniden dene.")


class Story:
    __slots__ = ("cause", "advice", "detail")

    def __init__(self, cause, advice, detail):
        self.cause, self.advice, self.detail = cause, advice, detail


def bare(text):
    return PREFIX.sub("", text)


def explain(error):
    text = str(error).strip()
    for pattern, message in RULES:
        if match := pattern.search(text):
            return match.expand(tr(message)).splitlines()[0]
    if isinstance(error, BUGS):
        return OURS
    if CODE_ERROR.search(text):
        return tr("Adım çalışırken programda beklenmeyen bir sorun çıktı. Ayrıntısını sonuca tıklayarak görebilirsin.")
    if is_bug(text):
        return OURS
    line = text.splitlines()[0] if text else ""
    return bare(line) or tr("İşlem tamamlanamadı.")


def compares(text):
    return text.startswith(tr("Beklenen: {}. Bulunan: {}").partition("{}")[0])


def describe(error):
    text, said = str(error).strip(), explain(error)
    lines = next((lines for pattern, lines in ADVICE if pattern.search(text)), ())
    cause, _, remedy = (said, "", "") if compares(said) else said.partition(". ")
    advice = [part for part in (remedy, *map(tr, lines)) if part]
    return Story(cause.rstrip(".") + "." if remedy else said, tuple(advice), "" if bare(text) == said else text)
