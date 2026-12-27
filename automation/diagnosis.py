import hashlib
import json
import re

from app.language import tr
from app.projects.project import read_json
from .messages import describe

HISTORY = 30
SOURCES = {
    "site": tr("Site değişmiş"), "server": tr("Sorun sitede"), "network": tr("Bağlantı sorunu"), "page": tr("Beklenen sayfa açık değil"), "cover": tr("Sayfada bir engel var"),
    "image": tr("Görsel ekranda farklı"), "absent": tr("Görsel ekranda yok"), "object": tr("Seçici tek nesneyi göstermiyor"), "test": tr("Testte düzeltilecek bir şey var"), "slow": tr("Site yavaş kalmış"),
    "computer": tr("Bu bilgisayardan kaynaklanıyor"), "app": tr("Xtudio’dan kaynaklanıyor"), "value": tr("Sayfadaki değer değişmiş"),
    "busy": tr("Nesne şu an kullanılamıyor"), "hidden": tr("Nesne sayfada gizli"), "unknown": tr("Neden kesin değil"),
}
OWNERS = {"test": tr("Test"), "target": tr("Test edilen site veya program"), "network": tr("İnternet bağlantısı veya adres"), "computer": tr("Bu bilgisayar"), "app": tr("Xtudio"),
          "unknown": tr("Kesin değil")}
OWNER = {"site": "target", "server": "target", "value": "target", "slow": "target", "cover": "target", "page": "test"}
EITHER = {"object", "absent", "image", "hidden", "busy"}
RAISED = re.compile(r"^(StepError|ProjectError|ValueError|ComputerError|OSError|PermissionError|FileNotFoundError|TargetError|Mismatch|MissingTarget|AmbiguousTarget|StillThere|NoPage): ")
OWN = re.compile(r"^(?:TypeError|AttributeError|KeyError|IndexError|NameError|UnboundLocalError|RecursionError|ImportError|ModuleNotFoundError)\b")
MISSING = re.compile(r"Missing web target|to be visible|not visible|Timeout [\d.]+ms exceeded|TimeoutError")


def stamp(step):
    text = json.dumps([step.get(key) for key in ("action", "target", "params")], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def address(url):
    return re.sub(r"\d+|[0-9a-f]{8,}", "#", str(url or "")).rstrip("/")


def shown(url):
    text = re.sub(r"^\w+://", "", str(url or ""))
    return text if len(text) < 60 else "…" + text[-58:]


def flattened(steps):
    for step in steps:
        yield step
        yield from flattened(step.get("inner") or [])


class History:
    def __init__(self, folder):
        self.folder, self.reports = folder, None

    def load(self):
        if self.reports is None:
            files = sorted(self.folder.glob("*.json"), key=lambda path: path.stat().st_mtime_ns, reverse=True)[:HISTORY] if self.folder.is_dir() else []
            self.reports = []
            for path in files:
                try:
                    self.reports.append(read_json(path)["cases"])
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        return self.reports

    def last_pass(self, case, step, rounds=None, current=()):
        spare = None
        for cases in (current, *self.load()):
            for item in reversed(cases):
                if item.get("id") == case:
                    for found in reversed(list(flattened(item.get("steps") or []))):
                        if found.get("id") == step and found.get("status") == "PASS":
                            if found.get("rounds") == rounds:
                                return found
                            spare = spare or {key: value for key, value in found.items() if key not in {"actual", "expected"}}
        return spare


class Verdict:
    __slots__ = ("source", "sure", "text", "advice")

    def __init__(self, source, text, *advice, sure=False):
        self.source, self.text, self.advice, self.sure = source, text, [item for item in advice if item], sure

    def data(self, former):
        return {"source": self.source, "sure": self.sure, "text": self.text, "advice": self.advice, "passed": (former or {}).get("ended")}


def heading(verdict):
    label = SOURCES.get(verdict.get("source"), SOURCES["unknown"])
    return label if verdict.get("sure") or verdict.get("source") == "unknown" else tr("Büyük olasılıkla: {}", label)


def origin(verdict):
    source = verdict.get("source")
    return OWNERS[OWNER.get(source) or (("target" if verdict.get("passed") else "test") if source in EITHER else source if source in OWNERS else "unknown")]


def lost(result):
    return result.get("status") == "FAIL" and "actual" in result and result["actual"] is None


def diagnose(step, result, former=None, page=None, click=None):
    former, page, message = former or {}, page or {}, "Missing web target" if lost(result) and (page or {}).get("url") else str(result.get("message") or "")
    verdict = network(message) or outside(message) or environment(message, former, result)
    verdict = verdict or test_error(message, former, page, step) or image(message, former, result)
    verdict = verdict or value(result, former, step, page) or web(message, former, page, step, click)
    return (verdict or raised(message, former) or unknown(former, step)).data(former)


def raised(message, former):
    kind = found[1] if (found := RAISED.search(message)) else ""
    advice = describe(message).advice
    if kind in {"StepError", "ProjectError", "ValueError", "NoPage"}:
        return Verdict("test", tr("Adım bu hâliyle çalışamaz. İşleminde, nesnesinde veya değerinde düzeltilecek bir şey var."), *(advice or [tr("Adımı aç, işlemini ve değerini kontrol et.")]), sure=True)
    if kind in {"ComputerError", "OSError", "PermissionError", "FileNotFoundError"}:
        return Verdict("computer", tr("Adımın gerektirdiği dosya, ekran, tarayıcı veya Windows bileşeni bu bilgisayarda kullanılamadı."), *(advice or [tr("Eksik olanı hazırlayıp testi yeniden çalıştır.")]), sure=True)
    if kind == "TargetError":
        return Verdict("site", tr("Site veya program adımı kabul etmedi ya da yarım bıraktı."), *(advice or [tr("Aynı işi elinle dene. Orada da olmuyorsa testin gerçek bir hata bulmuş olabilir.")]))
    if kind == "Mismatch":
        return Verdict("value" if former else "test", tr("Okunan yazı, adımın beklediği biçimde değil."), *(advice or [tr("Sayfadaki yazıya bakıp adımdaki değeri düzelt.")]))
    if kind == "StillThere":
        return Verdict("site" if former else "unknown", tr("Nesnenin gitmesi bekleniyordu ama yerinde duruyor."), *(advice or [tr("Geç kayboluyorsa adımın en çok bekleme süresini artır.")]))
    if kind == "AmbiguousTarget":
        return Verdict("object", tr("Adımın aradığı şey birden çok yere uyuyor.") + (tr(" Son geçtiğinde tekti.") if former else ""), *(advice or [tr("Nesneyi yeniden seç.")]), sure=True)
    if kind == "MissingTarget":
        return Verdict("site" if former else "test", tr("Adımın aradığı şey yerinde değil.") + (tr(" Daha önce bulunuyordu.") if former else ""),
                       *(advice or [tr("Ekran görüntüsünde doğru yerin açık olduğuna bak, sonra nesneyi yeniden seç.")]))
    return None


def network(message):
    if re.search(r"net::ERR_(?:INTERNET_DISCONNECTED|NAME_NOT_RESOLVED|PROXY|NETWORK|ADDRESS)", message):
        return Verdict("network", tr("Sitenin adresine ulaşılamadı. İnternet bağlantısı kesik ya da adres yanlış."), tr("Adresi kendi tarayıcında aç. Orada da açılmıyorsa bağlantıyı kontrol et."), sure=True)
    if "net::ERR_CERT" in message:
        return Verdict("server", tr("Sitenin güvenlik sertifikası geçersiz veya süresi dolmuş. Tarayıcı bu yüzden sayfayı açmadı."), tr("Siteyi yönetenlere haber ver. Bu, testte düzeltilecek bir şey değil."), sure=True)
    if re.search(r"net::ERR_(?:CONNECTION|TIMED_OUT|EMPTY_RESPONSE|SSL|HTTP)", message):
        return Verdict("server", tr("Site bağlantıyı kabul etmedi veya yanıt vermedi. Sorun testte değil."), tr("Biraz sonra yeniden çalıştır. Sürerse siteyi yönetenlere haber ver."), sure=True)
    if "net::ERR_" in message and "ERR_FILE" not in message:
        return Verdict("network", tr("Tarayıcı bu adresi açamadı. Adres yanlış yazılmış ya da engellenmiş olabilir."), tr("Adresi kendi tarayıcında aç. Orada da açılmıyorsa bağlantıyı kontrol et."))
    return None


def outside(message):
    if OWN.search(message):
        return Verdict("app", tr("Adım çalışırken programda beklenmeyen bir hata oluştu. Sayfayla ilgili görünmüyor."),
                       tr("Testi bir kez daha çalıştır. Aynı hata çıkarsa Kopyala ile ayrıntıyı alıp bize ilet."))
    return None


def environment(message, former, result):
    if re.search(r"browser has been closed|Target .*closed|Browser closed", message):
        return Verdict("computer", tr("Test sürerken tarayıcı penceresi kapandı."), tr("Test bitene kadar tarayıcı penceresini açık bırak."), sure=True)
    if message.startswith("Frozen:"):
        return Verdict("server", tr("Sayfa dondu ve yanıt vermedi. Test bu yüzden sürdürülemedi."), tr("Sayfayı kendi tarayıcında aç. Orada da donuyorsa siteyi yönetenlere haber ver."),
                       tr("Orada açılıyorsa açık programları azaltıp testi yeniden çalıştır."))
    if re.search(r"(?:Target|Page) crashed", message):
        return Verdict("computer", tr("Tarayıcının sekmesi çöktü. Genelde bellek dolunca veya sayfa çok ağır olunca olur. Test veya site değişmiş değil."),
                       tr("Açık programları azaltıp testi yeniden çalıştır."), tr("Aynı sayfada hep oluyorsa Ayarlar’dan başka bir tarayıcı seçip dene."), sure=True)
    if re.search(r"Monitor \d+ is unavailable|Another Studio execution|audio endpoint|Tesseract|OCR language", message, re.I):
        return Verdict("computer", tr("Adımın gerektirdiği ekran, ses aygıtı veya Windows bileşeni bu bilgisayarda hazır değil."), *describe(message).advice, sure=True)
    return None


def test_error(message, former, page, step):
    if re.search(r"Variable is not defined|Environment variable|Unknown \w+ reference|Unknown action|Library|Path escapes|Veri dosyası|Data file|requires a target|boş\.|empty", message):
        return Verdict("test", tr("Adım, projede olmayan bir kayda, dosyaya veya değere bakıyor. Siteyle ilgisi yok."), *(describe(message).advice or [tr("Adımı aç, eksik kaydı veya değeri düzelt.")]), sure=True)
    options = (page.get("object") or {}).get("options")
    if options is not None and "did not find some options" in message:
        listed = ", ".join(options[:6]) + ("…" if len(options) > 6 else "")
        return Verdict("site" if former and former.get("stamp") == stamp(step) else "test", tr("“{}” seçeneği listede yok. Listede şunlar var: {}.", text_of((step.get("params") or {}).get("value", "")), listed or tr("hiçbir seçenek")),
                       tr("Adımda listedeki seçeneklerden birini seç."), sure=True)
    if re.search(r"not an <input>|option being selected|did not find some options", message):
        return Verdict("test", tr("Adımdaki işlem veya seçenek bu nesneye uymuyor."), tr("Adımı aç, işlemini ve değerini kontrol et."), sure=True)
    return None


def image(message, former, result):
    if re.search(r"Image file is unavailable|Could not read image|Invalid image", message):
        return Verdict("test", tr("Adımın aradığı görselin dosyası projede yok veya açılamıyor. Siteyle ilgisi yok."), tr("Görseller ekranında görseli yeniden al veya adımda başka bir görsel seç."), sure=True)
    if "Image is still" in message:
        return Verdict("site" if former else "unknown", tr("Görselin kaybolması bekleniyordu ama ekranda durmaya devam etti."), tr("Geç kayboluyorsa adımın en çok bekleme süresini artır."))
    if not re.search(r"(?:^|: )(?:Image (?:is|was|did|matched)\b|OCR text was not found)", message):
        return None
    if former.get("screen") and result.get("screen") and former["screen"] != result["screen"]:
        return Verdict("computer", tr("Ekranın boyutu değişmiş. Son geçtiğinde {}, şimdi {}.", "×".join(map(str, former["screen"])), "×".join(map(str, result["screen"]))),
                       tr("Testi önceki ekran boyutunda çalıştır veya görseli bu ekranda yeniden al."))
    near = re.search(r"Closest match: (\d+)%", message)
    percent = int(near[1]) if near else 0
    if percent >= 75:
        return Verdict("image", tr("Görsele çok benzeyen bir yer var, benzerlik %{}. Rengi, yazısı veya boyutu biraz değişmiş.", percent),
                       tr("Yeni görünüm doğruysa görseli Görseller ekranında yeniden al."))
    if "OCR" in message:
        return Verdict("site" if former else "unknown", tr("Beklenen yazı bu adımda ekranda okunamadı."), tr("Yazı ekran görüntüsünde görünüyorsa adımda daha dar bir ekran bölgesi seç."))
    return Verdict("absent", tr("Testin beklediği görsel bu adımda ekranda değildi.") + (tr(" Daha önce görünüyordu.") if former else ""),
                   tr("Görselin burada görünmemesi artık doğruysa bu adımı kaldırabilirsin."), sure=True)


def text_of(item):
    return " ".join(str(item).split())[:80]


def quoted(item):
    return f"“{found}”" if (found := text_of(item)) else tr("boş")


def compare_with(step):
    action = str(step.get("action"))
    if action == "assert.pdf_text":
        return tr("PDF’i açıp yazının nasıl geçtiğine bak. Okunan yazı Teknik ayrıntı bölümündedir.")
    if action == "assert.request":
        return tr("Beklenen değeri servisin yanıtıyla karşılaştır. Alanın adını da kontrol et.")
    return tr("Beklenen değeri ekran görüntüsüyle karşılaştır.")


def value(result, former, step, page):
    if result.get("status") != "FAIL" or "actual" not in result or lost(result) and page.get("url"):
        return None
    if former and former.get("stamp") != result.get("stamp"):
        return Verdict("test", tr("Bu kontrol son geçtiğinden beri değiştirilmiş. Yeni beklenen değer sayfadakiyle uyuşmuyor."), compare_with(step))
    if "expected" in former and former["expected"] != result.get("expected"):
        return Verdict("test", tr("Beklenen değer son geçtiğindekiyle aynı değil. Değer bir değişkenden veya dosyadan geliyor olabilir."), compare_with(step))
    if isinstance(result.get("expected"), bool) and (result["actual"] is None or isinstance(result["actual"], bool)):
        return Verdict("site" if former else "unknown", tr("Bu kontrol daha önce geçiyordu, sayfanın durumu şimdi farklı. Testin sitede gerçek bir hata bulmuş olabilir.") if former else
                       tr("Sayfa bu adımda beklenen durumda değildi. Testin sitede gerçek bir hata bulmuş olabilir."))
    before, now = former.get("actual"), result["actual"]
    broken = tr(" Tıklamadan sonra sayfanın kendi kodu da hata verdi, işlem bu yüzden tamamlanmamış olabilir.") if page.get("broken") else ""
    simple = all(isinstance(item, (str, int, float, bool)) for item in (before, now))
    if "actual" in former and simple and before != now and not isinstance(now, bool) and not str(step.get("action")).endswith("object_image"):
        return Verdict("value", tr("Son geçtiğinde: {}. Şimdi: {}.", quoted(before), quoted(now)) + broken,
                       tr("Değişiklik bekleniyorsa adımdaki değeri güncelle."), tr("Beklenmiyorsa testin sitede gerçek bir hata bulmuş olabilir."), sure=True)
    return None if result.get("message") and MISSING.search(str(result["message"])) else Verdict(
        "site" if former else "test", tr("Bu kontrol daha önce geçiyordu, sayfanın durumu şimdi farklı.") if former else tr("Bu kontrol henüz hiç geçmedi. Beklenen değer baştan yanlış yazılmış olabilir."),
        tr("Değişiklik bekleniyorsa adımdaki değeri güncelle.") if former else compare_with(step),
        tr("Beklenmiyorsa testin sitede gerçek bir hata bulmuş olabilir.") if former else "")


def web(message, former, page, step, click):
    if not page.get("url"):
        return None
    status, own = page.get("status") or 0, [item for item in page.get("problems", ()) if item.get("own") and (item.get("status") or 599) >= 500]
    action, thing = str(step.get("action")), page.get("object") or {}
    if action.startswith("web.") and "Timeout" in message:
        return Verdict("slow", tr("Sayfa verilen sürede açılmadı. Site yavaş yanıt veriyor."), tr("Adımın en çok bekleme süresini artır."), tr("Adresi kendi tarayıcında aç. Orada da yavaşsa sorun testte değil."), sure=True)
    if status >= 500:
        return Verdict("server", tr("Site bu sayfada hata verdi (HTTP {}). Sorun testte değil.", status), tr("Biraz sonra yeniden çalıştır. Sürerse siteyi yönetenlere haber ver."), sure=True)
    if status in {404, 410}:
        return Verdict("site", tr("Açık sayfa artık yok (HTTP {}): {}", status, shown(page["url"])), tr("Sayfanın yeni adresini bulup adımı güncelle."), sure=True)
    if page.get("gate"):
        return Verdict("cover", tr("Site bir güvenlik doğrulaması gösteriyor. Test bu ekranı geçemez."), tr("Doğrulamayı kendin tamamlayıp oturumu saklayarak çalıştır veya siteyi test ortamında dene."))
    if page.get("silent") and (step.get("params") or {}).get("must_change") and not MISSING.search(message):
        return Verdict("site", tr("Tıklandı ama sayfa hiç tepki vermedi.") + (tr(" Sayfanın kendi kodu bu sırada hata verdi.") if page.get("broken") else ""),
                       tr("Aynı düğmeye kendi tarayıcında tıkla. Orada da çalışmıyorsa testin sitede gerçek bir hata bulmuş olabilir."), tr("Orada çalışıyorsa öncesine sayfanın yüklenmesini bekleyen bir adım ekle."))
    if "intercepts pointer events" in message:
        return Verdict("cover", tr("Nesne sayfada var ama üzerini başka bir şey örtüyor. Genelde çerez bildirimi veya açılan bir penceredir."),
                       tr("Öncesine o pencereyi kapatan bir Görünürse tıkla adımı ekle."), sure=True)
    if re.search(r"matched \d+ elements|Multiple matches|ambiguous", message, re.I):
        return Verdict("object", tr("Nesneyi tarif eden bilgi sayfada birden çok yere uyuyor.") + (tr(" Son geçtiğinde tekti.") if former else ""), tr("Tıklayarak seç ile nesneyi yeniden seç."), sure=True)
    if "not editable" in message:
        return Verdict("busy", tr("Alan sayfada var ama salt okunur, yazı yazılamıyor."), tr("Alanın önce açılması gerekiyorsa, örneğin Düzenle düğmesiyle, öncesine o adımı ekle."), sure=True)
    if "not enabled" in message:
        return Verdict("busy", tr("Nesne sayfada var ama henüz kullanılamıyor. Önceki bir alan boş kalmış olabilir."), tr("Önceki adımların formu eksiksiz doldurduğunu kontrol et."), sure=True)
    if page.get("late"):
        return Verdict("slow", tr("Nesne süre dolduktan hemen sonra geldi. Sayfa geç yükleniyor."), tr("Adımın en çok bekleme süresini {} sn yap.", page["late"]), sure=True)
    if thing.get("visible") is False and MISSING.search(message):
        return Verdict("hidden", tr("Nesne sayfada duruyor ama görünmüyor. Kapalı bir menüde veya sekmede olabilir."), tr("Öncesine onu görünür yapan adımı ekle, örneğin menüyü açan tıklamayı."),
                       tr("Site onu bilerek gizlediyse adımı devre dışı bırak veya sil.") if former else "", sure=True)
    if not MISSING.search(message):
        return None
    if former and former.get("stamp") != stamp(step):
        return Verdict("test", tr("Bu adım son geçtiğinden beri değiştirilmiş."), tr("Yeni seçilen nesneyi ve değeri kontrol et."), tr("Eski hâline dönmek için Geri al düğmesini kullanabilirsin."))
    if page.get("ready") != "complete" or page.get("empty"):
        return Verdict("slow", tr("Sayfa süre dolduğunda hâlâ yükleniyordu.") if not page.get("empty") else tr("Sayfa boş göründü, içeriği gelmemiş."), tr("Adımın en çok bekleme süresini artır."),
                       tr("Sık oluyorsa Test ayarlarından yarım kalan testin yeniden denenmesini aç."))
    if own:
        return Verdict("server", tr("Sayfa açıldı ama sitenin bir isteği hata verdi: {}", shown(own[-1]["text"])), tr("Biraz sonra yeniden çalıştır. Sürerse siteyi yönetenlere haber ver."))
    if page.get("silent") and click:
        return Verdict("page", tr("{}. adımdaki tıklamadan sonra sayfada görünür bir değişiklik olmadı. Tıklama işe yaramamış olabilir.", click),
                       tr("{}. adımdan önce sayfanın yüklenmesini bekleyen bir adım ekle.", click), tr("{}. adımın doğru nesneye tıkladığını kontrol et.", click))
    if former.get("page") and address(former["page"]) != address(page["url"]):
        login = tr(" Site giriş istiyor olabilir.") if page.get("login") else ""
        return Verdict("page", tr("Son geçtiğinde {} açıktı, şimdi {} açık.", shown(former["page"]), shown(page["url"])) + login, tr("Bu sayfaya götüren önceki adımları kontrol et."))
    if page.get("login") and former:
        return Verdict("page", tr("Site giriş istiyor. Oturum kapanmış olabilir."), tr("Teste giriş adımları ekle veya Ayarlar’da oturumu sakla."))
    if former and page.get("wanted") and page.get("present") is False:
        return Verdict("site", tr("Doğru sayfa açık ama “{}” yazısı artık sayfada yok. Nesne kaldırılmış veya adı değişmiş.", text_of(page["wanted"])), tr("Nesnenin yeni hâlini Tıklayarak seç ile seç."))
    if former and page.get("present"):
        return Verdict("site", tr("“{}” yazısı sayfada duruyor ama nesnenin yapısı değişmiş.", text_of(page["wanted"])), tr("Tıklayarak seç ile aynı nesneyi yeniden seç."))
    if former:
        return Verdict("site", tr("Aynı sayfa açık ama nesne eski yerinde değil. Sayfanın düzeni değişmiş."), tr("Tıklayarak seç ile nesneyi yeniden seç."))
    if page.get("wanted") and page.get("present") is False:
        login = tr(" Site giriş istiyor olabilir.") if page.get("login") else ""
        return Verdict("page", tr("“{}” yazısı açık olan sayfada yok ({}).", text_of(page["wanted"]), shown(page["url"])) + login,
                       tr("Ekran görüntüsünde doğru sayfa açık mı, bak. Değilse önceki adımları kontrol et."), tr("Doğru sayfaysa nesneyi Tıklayarak seç ile yeniden seç."))
    return None


def misnamed(wanted, found):
    return Verdict("test", tr("Adım “{}” yazısını arıyor ama sayfada “{}” yazıyor.", text_of(wanted), text_of(found)), tr("Aşağıdaki nesne doğruysa Bunu kullan’a bas.")).data(None)


def unknown(former, step):
    if former:
        return Verdict("unknown", tr("Bu adım daha önce geçti. Ne değiştiği eldeki bilgilerden anlaşılamadı."), tr("Testi bir kez daha çalıştır. Bu kez geçerse Kararlılık denemesi ile kaç kez geçtiğine bak."))
    return Verdict("unknown", tr("Bu adım henüz hiç geçmedi, karşılaştıracak bir sonuç yok."), tr("Adımın nesnesini ve değerini ekran görüntüsüyle karşılaştır."))
