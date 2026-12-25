import re

RULES = tuple((re.compile(pattern, re.DOTALL), message) for pattern, message in (
    (r"Missing web target|No locator is available|Missing target", "Nesne sayfada bulunamadı. Sayfayı yeniden tarayıp nesneyi kontrol edin."),
    (r"Locator matched (\d+) elements", r"Seçici \1 nesneyle eşleşti. Tek nesneyle eşleşen bir seçici kullanın."),
    (r"Multiple matches|is ambiguous", "Birden fazla nesne eşleşti. Tek nesneyle eşleşen bir seçici kullanın."),
    (r"net::ERR_(?:NAME_NOT_RESOLVED|INTERNET_DISCONNECTED)", "Site bulunamadı. Adresi ve internet bağlantısını kontrol edin."),
    (r"net::ERR_FILE_NOT_FOUND", "Dosya bulunamadı. Adresi kontrol edin."),
    (r"net::ERR_CONNECTION", "Siteye bağlanılamadı. Adresi kontrol edip yeniden deneyin."),
    (r"net::ERR_\w+|Cannot navigate to invalid URL", "Sayfa açılamadı. Adresi kontrol edip yeniden deneyin."),
    (r"Target (?:page, context or browser )?(?:has been )?closed|browser has been closed", "Tarayıcı kapandı. Sayfayı yeniden açın."),
    (r"Element is not an <input>|not an <input>, <textarea>", "Bu nesneye metin yazılamıyor. Bir metin alanı seçin."),
    (r"option being selected is not enabled", "Bu seçenek sayfada devre dışı. Başka bir seçenek seçin."),
    (r"did not find some options", "Seçenek listede bulunamadı. Seçenekleri yeniden okuyup listeden seçin."),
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
    (r"Test case exceeded its (\S+) second timeout", r"Test \1 saniyelik süreyi aştı."),
    (r"Another Studio execution owns", "Bu masaüstünde başka bir test çalışıyor. Bitmesini bekleyin."),
    (r"Windows locator matched (\d+) controls", r"Seçici \1 Windows nesnesiyle eşleşti."),
    (r"Windows control did not reach", "Windows nesnesi bulunamadı veya beklenen duruma geçmedi."),
    (r"Image was not confirmed|Image did not reach", "Görsel ekranda bulunamadı."),
    (r"OCR text was not found: (.*)", r"Yazı ekranda bulunamadı: \1"),
    (r"Expected HTML media", "Bu nesne ses veya video değil."),
    (r"Image file is unavailable|Could not read image|Invalid image", "Görsel dosyası okunamadı. Dosyayı kontrol edin."),
))


def explain(error):
    text = str(error).strip()
    for pattern, message in RULES:
        if match := pattern.search(text):
            return match.expand(message).splitlines()[0]
    line = text.splitlines()[0] if text else ""
    return re.sub(r"^(?:\w+(?:Error|Failure|Target|Exception)):\s*", "", line) or "İşlem tamamlanamadı."
