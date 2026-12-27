import json
from urllib.parse import urlsplit

from app.identity import NAME, VERSION
from app.language import tr

NOTES = {
    "error": lambda text: tr("Tarama yarıda kaldı: {}", text),
    "status": lambda code: tr("Sunucu sayfa yerine {} hatası gönderdi. Adresi, oturumu ve erişim iznini kontrol et.", code),
    "captcha": lambda _: tr("Sayfada insan doğrulaması var. Tarayıcıda elle geç, sonra yeniden tara."),
    "guard": lambda names: tr("Site, otomasyonu ayıran bir koruma kullanıyor ({}). Sayfanın aslı yerine kontrol ekranı gelmiş olabilir.", names),
    "pdf": lambda: tr("Sayfada PDF açık. PDF’in içi ayrı nesnelerden oluşmaz; görsel arama veya yazı okuma kullan."),
    "loading": lambda: tr("Sayfa taranırken hâlâ yükleniyordu. Yüklenmesi bitince yeniden tara veya Canlı tarama’yı aç."),
    "empty": lambda count: tr("Sayfa neredeyse boş, yalnız {} öğe var. İçeriği gelmemiş olabilir.", count),
    "login": lambda: tr("Bu bir giriş ekranı. Arkasındaki sayfalar giriş yaptıktan sonra taranır."),
    "canvas": lambda share: tr("Ekranın %{} kadarı tek parça çizim (canvas). İçindekiler ayrı nesne değildir; görsel arama veya nesnenin bir noktasına tıklama kullan.", share),
    "closed": lambda count: tr("{} parça içini dışarıya kapatmış (kapalı shadow DOM). İçindeki nesneler seçilemez; görsel arama veya noktaya tıklama kullan.", count),
    "plugin": lambda kinds: tr("Sayfada tarayıcı eklentisiyle çalışan bir parça var ({}). İçindekiler okunamaz.", kinds),
    "cover": lambda: tr("Sayfanın önünü kaplayan bir katman var. Arkadaki nesnelere tıklamadan önce kapat."),
    "limit": lambda limit, total: tr("Sayfada {} nesne var, ilk {} tanesi alındı. Aradığın bölümü açıp Tıklayarak seç’i kullan.", total, limit),
    "frames_off": lambda count: tr("{} gömülü sayfa atlandı. Ayarlar’da “Gömülü sayfaları (iframe) tara” kapalı.", count),
    "frames_failed": lambda count: tr("{} gömülü sayfa okunamadı.", count),
    "frames_blocked": lambda count: tr("{} gömülü sayfa hiç açılmadı. Site başka bir sayfanın içinde gösterilmeye izin vermiyor olabilir.", count),
    "view": lambda: tr("Yalnız ekranda görünen bölüm tarandı. Ayarlar’da “Taranacak bölüm” böyle seçili."),
    "virtual": lambda: tr("Listeler yalnız görünen satırları sayfaya koyuyor. Diğer satırlar kaydırınca gelir."),
    "missed": lambda count: tr("Tıklanabilir görünen {} parça nesne olarak alınamadı. Bilgileri kopyalayıp geliştiriciye gönder.", count),
    "plain": lambda: tr("Sayfada tıklanacak veya doldurulacak bir şey görülmedi. Yazıları da görmek için Ayarlar’da “Metinleri ve görselleri de listele”yi aç."),
    "hidden": lambda count: tr("{} nesne sayfada gizli. Görmek için “Gizli nesneleri göster”i aç.", count),
}


def notes(facts):
    result = []
    for code, *values in facts.get("obstacles") or ():
        try:
            result.append(NOTES[code](*values))
        except (KeyError, TypeError):
            result.append(" ".join(map(str, (code, *values))))
    return result


def made_with(facts):
    names = [f"{name} {version}".strip() for name, version in facts.get("technologies") or ()]
    names += [facts["generator"]] if facts.get("generator") else []
    return ", ".join(name for index, name in enumerate(names) if not any(other != name and other.startswith(f"{name} ") for other in names) and name not in names[:index])


def site_rows(facts):
    if not facts:
        return []
    scan = facts.get("scan") or {}
    parts = [facts.get("time", ""), tr("{} nesne", scan.get("found", 0)), tr("{} gizli", scan["hidden"]) if scan.get("hidden") else "",
             tr("{} gömülü sayfa", len(facts["frames"])) if facts.get("frames") else ""]
    return [(tr("Engeller"), "\n".join(notes(facts)) or tr("Taramayı engelleyen bir şey görülmedi.")),
            (tr("Neyle yazılmış"), made_with(facts) or tr("Bilinen bir araç bulunamadı.")),
            (tr("Sunucu"), ", ".join(facts.get("server") or ()) or tr("Kendini belli etmiyor.")),
            (tr("Son tarama"), " · ".join(part for part in parts if part))]


def newest(groups):
    return max((group for group in groups if group.get("facts")), key=lambda group: group["facts"].get("time", ""), default=None)


def place(url):
    address = urlsplit(url or "")
    return address._replace(query="", fragment="").geturl()


def site_report(groups):
    lines = [f"{NAME} {VERSION}"]
    for group in groups:
        lines += ["", place(group.get("url")), *(f"{label}: {value}" for label, value in site_rows(group["facts"])), json.dumps(group["facts"], ensure_ascii=False, separators=(",", ":"))]
    return "\n".join(lines)
