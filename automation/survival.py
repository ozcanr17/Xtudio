from app.projects.project import ProjectError
from .operations import is_image
from .steps import SHARED

PAGE_CHECKS = {"assert.url", "assert.title", "assert.url_contains", "assert.title_contains", "assert.page_text", "assert.page_text_absent",
               "assert.web_audio", "audio.web_signal"}
IDLE = {"", "comment", "runtime.wait"}


def found(project, kind, key):
    try:
        return project.lookup(kind, str(key or ""))[1] if project else {}
    except (OSError, ValueError, ProjectError):
        return {}


def engine_of(project, step):
    action, target = str(step.get("action") or ""), step.get("target")
    if is_image(target) or action.startswith("vision."):
        return "vision"
    if action.startswith("windows.") or action == "assert.window_exists":
        return "windows"
    if action.startswith("web.") or action in PAGE_CHECKS:
        return "web"
    item = target if isinstance(target, dict) else found(project, "objects", target) if target else {}
    return item.get("engine") or ("web" if target or action.startswith("object.") else "")


def inner_steps(project, step, seen):
    key = (step.get("params") or {}).get("shared")
    return [] if key in seen else found(project, "shared_steps", key).get("steps") or []


def needs_browser(project, step, steps, seen=()):
    if step.get("action") == SHARED:
        inside, path = inner_steps(project, step, seen), (*seen, (step.get("params") or {}).get("shared"))
        return bool(inside) and all(needs_browser(project, item, inside, path) for item in inside if item.get("action") not in IDLE)
    engine = engine_of(project, step)
    return engine == "web" or engine == "vision" and not any(engine_of(project, item) == "windows" for item in steps)


def worth_going_on(project, steps, rest, reopens=True):
    return any(step.get("enabled", True) and step.get("action", "") not in IDLE and
               (reopens and step["action"] == "web.open" or not needs_browser(project, step, steps)) for step in rest)


def pointless(project, step, steps):
    if step.get("action") != "runtime.wait":
        return needs_browser(project, step, steps)
    place = next((index for index, item in enumerate(steps) if item.get("id") == step.get("id")), len(steps))
    following = next((item for item in steps[place + 1:] if item.get("enabled", True) and item.get("action", "") not in IDLE), None)
    return following is None or needs_browser(project, following, steps)
