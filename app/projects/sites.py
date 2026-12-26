from urllib.parse import urlsplit

from app.projects.project import read_json

RECENT, LIMIT = ".studio/addresses.json", 40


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
    return [url for url in listed if isinstance(url, str) and url] if isinstance(listed, list) else []


def remember(project, url):
    site = site_of(url)
    if url and not url.startswith("about:"):
        project.save(RECENT, [url, *(other for other in recent(project) if other != url and (not site or site_of(other) != site))][:LIMIT])


def used(project):
    for folder in ("test_cases", "shared_steps"):
        for _, data in project.catalog(folder):
            for step in data.get("steps") or ():
                if step.get("action") == "web.navigate":
                    yield (step.get("params") or {}).get("url")
    for _, item in project.catalog("objects/web"):
        yield (item.get("metadata") or {}).get("page_url")


def addresses(project):
    found = {}
    for url in (*recent(project), *used(project)) if project else ():
        if site := site_of(url):
            found.setdefault(site, url)
    return found


def first_address(project):
    return next(iter(recent(project)), "") or next(iter(addresses(project).values()), "")


def current_site(steps, row, objects):
    for step in reversed(steps[:row + 1]):
        url = (step.get("params") or {}).get("url") if step.get("action") in {"web.navigate", "web.recorded_page"} else objects.get(step.get("target")) if isinstance(step.get("target"), str) else ""
        if site := site_of(url):
            return site
    return ""
