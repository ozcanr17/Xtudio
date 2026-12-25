from pathlib import Path

from app.browser_targets import monitors, right_monitor
from app.language import tr

SIZES = (("", tr("Varsayılan")), ("1440x900", "1440 × 900"), ("1920x1080", "1920 × 1080"),
         ("390x844", "390 × 844 (telefon)"), ("maximized", tr("Ekranı kapla")))
DIALOGS = (("ask", tr("Bana sor")), ("accept", tr("Onayla")), ("dismiss", tr("Vazgeç")))
PERMISSIONS = (("deny", tr("Reddet")), ("allow", tr("İzin ver")), ("ask", tr("Bana sor")))
DOWNLOADS = (("project", tr("Proje klasörüne kaydet")), ("ask", tr("Bana sor")), ("block", tr("Engelle")))
FLAGS = {"web_clean_session": True, "web_open_on_project": False, "web_quiet_prompts": True, "web_decline_cookie_notices": True,
         "web_scan_details": False, "web_scan_dialogs": True, "web_scan_frames": True, "web_scan_hidden": False}
CHOICES = {"web_dialogs": (DIALOGS, "dismiss"), "web_permissions": (PERMISSIONS, "deny"), "web_downloads": (DOWNLOADS, "project"),
           "web_scan_area": ((("page", tr("Tüm sayfa")), ("view", tr("Yalnızca görünen bölüm"))), "page")}


def flag(settings, key):
    return settings.value(key, FLAGS[key], type=bool)


def choice(settings, key):
    options, default = CHOICES[key]
    value = settings.value(key, default)
    return value if value in dict(options) else default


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
    clean = flag(settings, "web_clean_session")
    return {"browser": settings.value("web_browser", "chrome"), "screen": screen(settings), "size": size(settings),
            "quiet_prompts": flag(settings, "web_quiet_prompts"),
            "decline_cookie_notices": flag(settings, "web_decline_cookie_notices"),
            "kept_profile": "" if clean else str(Path(data_folder) / "browser" / kind),
            "dialogs": choice(settings, "web_dialogs"), "permissions": choice(settings, "web_permissions"),
            "downloads": choice(settings, "web_downloads"), "download_folder": str(downloads)}


def scan_options(settings):
    return {"details": flag(settings, "web_scan_details"), "include_hidden": flag(settings, "web_scan_hidden"),
            "frames": flag(settings, "web_scan_frames"), "dialogs": flag(settings, "web_scan_dialogs"),
            "view_only": choice(settings, "web_scan_area") == "view"}
