import os

from app.bootstrap import local_folder
from app.browser.browser_targets import monitors, right_monitor
from app.language import tr
from automation.highlight import COLOR_VARIABLE, SECONDS_VARIABLE, configure

SIZES = (("", tr("Varsayılan")), ("1440x900", "1440 × 900"), ("1920x1080", "1920 × 1080"),
         ("390x844", "390 × 844 (telefon)"), ("maximized", tr("Ekranı kapla")),
         ("fullscreen", tr("Tam ekran (F11)")), ("left", tr("Ekranın sol yarısı")), ("right", tr("Ekranın sağ yarısı")))
ZOOMS = tuple((str(value), f"%{value}") for value in (50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200))
LOCALES = (("", tr("Bilgisayarın dili")), ("tr-TR", "Türkçe"), ("en-US", "English (US)"), ("en-GB", "English (UK)"), ("de-DE", "Deutsch"),
           ("fr-FR", "Français"), ("es-ES", "Español"), ("ar-SA", "العربية"))
SCHEMES = (("", tr("Sitenin varsayılanı")), ("light", tr("Açık")), ("dark", tr("Koyu")))
SHOTS = (("failure", tr("Yalnızca hata olunca")), ("all", tr("Her adımdan sonra")), ("never", tr("Alma")))
VIDEOS = (("failure", tr("Yalnız geçmeyen testlerde sakla")), ("all", tr("Her testte sakla")), ("never", tr("Alma")))
FAILURES = (("stop", tr("Hatada dur")), ("continue", tr("Hatada devam et")))
AREAS = (("step", tr("Web adımında yalnız sayfa")), ("screen", tr("Her zaman tüm ekran")))
PACES = (("0", tr("Normal")), ("0.5", tr("Yavaş (adım arası 0,5 sn)")), ("1.5", tr("Çok yavaş (adım arası 1,5 sn)")))
KEEPS = (("0", tr("Hepsini sakla")), ("50", tr("Son 50 çalıştırma")), ("200", tr("Son 200 çalıştırma")))
DIALOGS = (("ask", tr("Bana sor")), ("accept", tr("Onayla")), ("dismiss", tr("Vazgeç")))
PERMISSIONS = (("deny", tr("Reddet")), ("allow", tr("İzin ver")), ("ask", tr("Bana sor")))
DOWNLOADS = (("project", tr("Proje klasörüne kaydet")), ("ask", tr("Bana sor")), ("block", tr("Engelle")))
HIGHLIGHTS = (("yellow", tr("Sarı")), ("orange", tr("Turuncu")), ("red", tr("Kırmızı")), ("green", tr("Yeşil")), ("blue", tr("Mavi")), ("pink", tr("Pembe")))
LENGTHS = (("0.5", tr("Yarım saniye")), ("1", tr("1 saniye")), ("2", tr("2 saniye")), ("3", tr("3 saniye")), ("5", tr("5 saniye")))
CONNECTIONS = (("own", tr("Xtudio’nun açtığı pencerede")), ("running", tr("Benim açık tarayıcımda")),
               ("address", tr("Adresini yazdığım oturumda")))
ONE_TAB = tr("Gidilecek sayfa açık değilse yeni sekme açılmaz, testin son kullandığı sekmede açılır. Diğer sekmelerine dokunulmaz.")
FLAGS = {"web_clean_session": True, "web_keep_open": True, "web_one_tab": False, "web_open_on_project": False, "web_quiet_prompts": True, "web_decline_cookie_notices": True,
         "web_ignore_https": False, "run_background": False, "show_code": False, "run_card": True,
         "web_scan_details": False, "web_scan_dialogs": True, "web_scan_frames": True, "web_scan_hidden": False}
CHOICES = {"web_dialogs": (DIALOGS, "dismiss"), "web_permissions": (PERMISSIONS, "deny"), "web_downloads": (DOWNLOADS, "project"),
           "web_zoom": (ZOOMS, "100"), "web_locale": (LOCALES, ""), "web_color_scheme": (SCHEMES, ""),
           "run_shots": (SHOTS, "failure"), "run_video": (VIDEOS, "failure"), "run_pace": (PACES, "0"), "run_failure": (FAILURES, "stop"), "run_shot_area": (AREAS, "step"), "run_keep": (KEEPS, "0"),
           "start_with": ((("last", tr("En son çalıştığım projeyle")), ("none", tr("Proje açmadan"))), "last"),
           "highlight_color": (HIGHLIGHTS, "yellow"), "highlight_seconds": (LENGTHS, "1"),
           "web_connect": (CONNECTIONS, "own"), "draft_failure": (FAILURES, "stop"),
           "web_scan_area": ((("page", tr("Tüm sayfa")), ("view", tr("Yalnızca görünen bölüm"))), "page")}


def shared(settings):
    return choice(settings, "web_connect") == "own" and flag(settings, "web_keep_open")


def flag(settings, key):
    return settings.value(key, FLAGS[key], type=bool)


def choice(settings, key):
    options, default = CHOICES[key]
    if key == "web_connect" and settings.value("web_endpoint", ""):
        default = "address"
    value = settings.value(key, default)
    return value if value in dict(options) else default


def apply_highlight(settings):
    configure(choice(settings, "highlight_color"), choice(settings, "highlight_seconds"))
    return {name: os.environ[name] for name in (COLOR_VARIABLE, SECONDS_VARIABLE)}


def screen(settings):
    if settings.contains("web_screen"):
        return settings.value("web_screen", "") or ""
    found = right_monitor() if settings.value("web_right_monitor", False, type=bool) else None
    return found["device"] if found else ""


def size(settings):
    if settings.contains("web_size"):
        value = settings.value("web_size", "") or ""
        return value if value in dict(SIZES) else ""
    return "maximized" if settings.value("web_maximized", False, type=bool) else ""


def screen_options():
    return [(item["device"], tr("Ekran {}", item['number']) + (tr(" (ana ekran)") if item["primary"] else "")) for item in monitors()]


def session(settings, kind, data_folder, downloads):
    clean, keep = flag(settings, "web_clean_session"), flag(settings, "web_keep_open") and kind != "ayri"
    carry_on, kind = kind != "test", "test" if keep else kind
    kind = "tarama" if kind == "ayri" else kind
    folder = local_folder(data_folder) / "browser"
    connect = choice(settings, "web_connect")
    return {"connect": connect, "open_folder": str(folder / "open"), "endpoint": settings.value("web_endpoint", "") if connect == "address" else "",
            "keep_open": str(folder / "open") if keep else "", "carry_on": carry_on, "one_tab": flag(settings, "web_one_tab"),
            "browser": settings.value("web_browser", "chrome"), "screen": screen(settings), "size": size(settings),
            "zoom": int(choice(settings, "web_zoom")), "locale": choice(settings, "web_locale"),
            "color_scheme": choice(settings, "web_color_scheme"), "ignore_https_errors": flag(settings, "web_ignore_https"),
            "quiet_prompts": flag(settings, "web_quiet_prompts"),
            "decline_cookie_notices": flag(settings, "web_decline_cookie_notices"),
            "kept_profile": "" if clean else str(folder / kind), "profile_folder": str(folder / kind),
            "dialogs": choice(settings, "web_dialogs"), "permissions": choice(settings, "web_permissions"),
            "downloads": choice(settings, "web_downloads"), "download_folder": str(downloads)}


def run_options(settings):
    return {"screenshots": choice(settings, "run_shots"), "video": choice(settings, "run_video"), "pause": float(choice(settings, "run_pace")),
            "on_failure": choice(settings, "run_failure"), "background": flag(settings, "run_background"), "shot_area": choice(settings, "run_shot_area")}


def scan_options(settings):
    return {"details": flag(settings, "web_scan_details"), "include_hidden": flag(settings, "web_scan_hidden"),
            "frames": flag(settings, "web_scan_frames"), "dialogs": flag(settings, "web_scan_dialogs"),
            "view_only": choice(settings, "web_scan_area") == "view"}
