import re
from urllib.parse import urlsplit

from app.projects.project import read_json
from automation.steps import SHARED

RECENT, LIMIT, SHOWN, DEPTH = ".studio/addresses.json", 40, 15, 6
GIVEN = re.compile(r"\$(?:\{|%7B)([\w.]+)(?:\}|%7D)", re.IGNORECASE)


def site_of(url):
    try:
        parts = urlsplit(str(url or ""))
        port = f":{parts.port}" if parts.port else ""
    except ValueError:
        return ""
    return (parts.hostname or "").removeprefix("www.") + port if parts.scheme in {"http", "https"} else ""


def recent(project):
    path = project.path(RECENT)
    try:
        listed = read_json(path) if path.is_file() else []
    except (OSError, ValueError):
        return []
    return [url for url in listed if isinstance(url, str) and url and not GIVEN.search(url)] if isinstance(listed, list) else []


def remember(project, url):
    if url and not url.startswith("about:"):
        project.save(RECENT, [url, *(other for other in recent(project) if other != url)][:LIMIT])


def used(project):
    for folder in ("test_cases", "shared_steps"):
        for _, data in project.catalog(folder):
            for step in data.get("steps") or ():
                if step.get("action") == "web.navigate":
                    yield (step.get("params") or {}).get("url")
    for _, item in project.catalog("objects/web"):
        yield (item.get("metadata") or {}).get("page_url")


def values_of(project, case=None):
    found = {}
    for source in ("variables/global.json", "variables/environments/local.json"):
        path = project.path(source)
        try:
            found.update(read_json(path) if path.is_file() else {})
        except (OSError, ValueError, TypeError):
            continue
    for source in (project.metadata.get("variables"), (case or {}).get("parameters"), (case or {}).get("variables")):
        found.update(source if isinstance(source, dict) else {})
    return found


def filled(url, values):
    for _ in range(DEPTH):
        url = GIVEN.sub(lambda match: str(values[match[1]]) if isinstance(values.get(match[1]), (str, int, float)) else match[0], url)
    if not GIVEN.search(url):
        return url
    parts = urlsplit(url[:GIVEN.search(url).start()])
    return f"{parts.scheme}://{parts.netloc}/" if parts.scheme in {"http", "https"} and parts.netloc and parts.path else ""


def addresses(project):
    found, values = {}, values_of(project) if project else {}
    for url in (*recent(project), *(filled(str(url or ""), values) for url in used(project))) if project else ():
        if site := site_of(url):
            found.setdefault(site, url)
    return found


def typed_address(text):
    text = text.strip()
    bare = text and "." in text.split("/")[0] and not re.match(r"[a-z][\w+.-]*:|[\\/]|\d+\.\d+\.\d+\.\d+", text, re.IGNORECASE)
    return f"https://{text}" if bare else text


def offered_addresses(project):
    typed = recent(project)[:SHOWN] if project else []
    known = set(map(site_of, typed))
    return typed, [url for site, url in addresses(project).items() if site not in known][:SHOWN]


def first_address(project):
    return next(iter(recent(project)), "") or next(iter(addresses(project).values()), "")


def current_site(steps, row, objects):
    for step in reversed(steps[:row + 1]):
        url = (step.get("params") or {}).get("url") if step.get("action") in {"web.navigate", "web.recorded_page"} else objects.get(step.get("target")) if isinstance(step.get("target"), str) else ""
        if site := site_of(url):
            return site
    return ""


def moves(step):
    params = step.get("params") or {}
    return params.get("url") if step.get("action") in {"web.navigate", "web.recorded_page"} or step.get("action") == "web.tab" and params.get("operation") == "open" else ""


def same_step(first, second):
    return all(first.get(key) == second.get(key) for key in ("action", "target", "params"))


def page_at(project, steps, row, objects, seen=(), depth=0, start=""):
    seen, own = dict(seen), objects.get(steps[row].get("target")) if row < len(steps) and isinstance(steps[row].get("target"), str) else ""
    for place in range(min(row, len(steps)) - 1, -1, -1):
        step = steps[place]
        if not step.get("enabled", True):
            continue
        if step["id"] in seen and same_step(seen[step["id"]][0], step):
            return seen[step["id"]][1]
        if own:
            return own
        if step.get("action") == "web.close":
            return ""
        if start and step.get("action") == "web.open":
            return start
        if url := moves(step) or isinstance(step.get("target"), str) and objects.get(step["target"]):
            return url
        if step.get("action") == SHARED and project and depth < DEPTH:
            try:
                inner = project.lookup("shared_steps", (step.get("params") or {}).get("shared"))[1].get("steps") or []
            except (OSError, ValueError):
                continue
            if url := page_at(project, inner, len(inner), objects, (), depth + 1):
                return url
    return own or ""
