import math

from app.language import tr

WINDOWS = ("fullscreen", "maximized", "left", "right", "1440x900", "1920x1080", "390x844")
KEYS = {"browser", "window", "background", "zoom", "clean", "pause", "on_failure", "wait", "retry", "start", "screen", "scheme", "locale", "keep", "connect", "one_tab"}
NAMES = {"screen": "screen", "scheme": "color_scheme", "locale": "locale", "connect": "connect", "one_tab": "one_tab"}
NUMERIC = {"zoom": (25, 500), "pause": (0, 60), "wait": (.1, 3600), "retry": (0, 5)}


def checked(profile):
    if profile is None:
        return {}
    if not isinstance(profile, dict) or set(profile) - KEYS:
        raise ValueError(tr("Çalışma ayarları okunamadı. Test ayarlarını açıp yeniden kaydet."))
    for key, (smallest, largest) in NUMERIC.items():
        value = profile.get(key, smallest)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not smallest <= value <= largest:
            raise ValueError(tr("Çalışma ayarlarında geçersiz bir sayı var: {}", key))
    if (profile.get("window", "maximized") not in WINDOWS or profile.get("browser", "chrome") not in {"chrome", "msedge"}
            or profile.get("on_failure", "stop") not in {"stop", "continue"} or any(not isinstance(profile.get(key, True), bool) for key in ("background", "clean", "keep", "one_tab"))
            or any(not isinstance(profile.get(key, ""), str) for key in ("start", "screen", "scheme", "locale")) or profile.get("scheme", "") not in {"", "light", "dark"}
            or profile.get("connect", "own") not in {"own", "running"}):
        raise ValueError(tr("Çalışma ayarları okunamadı. Test ayarlarını açıp yeniden kaydet."))
    return profile


def merged(*profiles):
    return {key: value for profile in profiles for key, value in checked(profile).items()}


def browser_config(config, profile):
    result = dict(config)
    if "window" in profile:
        result.update(size=profile["window"], chosen_window=True)
    if "browser" in profile:
        result.update(browser=profile["browser"], chosen_browser=profile["browser"])
    if "zoom" in profile:
        result.update(zoom=profile["zoom"], chosen_zoom=True)
    result.update({name: profile[key] for key, name in NAMES.items() if key in profile})
    if "keep" in profile:
        result["keep_open"] = result.get("open_folder", "") if profile["keep"] else ""
    if "clean" in profile:
        result["kept_profile"] = "" if profile["clean"] else result.get("profile_folder") or result.get("kept_profile", "")
    return result
