from pathlib import Path

from app.language import tr
from app.projects.project import ProjectError, new_id

SCALES = [1.0, .9, 1.1, .8, 1.25, 1.5]


def records(project, folder):
    if project is None:
        return []
    return sorted(((relative, item) for relative, item in project.catalog(folder) if isinstance(item, dict)),
                  key=lambda pair: str(pair[1].get("name") or pair[0]).casefold())


def usages(project, relative):
    return sorted({path for path, _, _ in project.search(relative, references=True) if path != "project.json"})


def picture_path(project, record):
    try:
        path = project.path(record["file"])
        return str(path) if path.is_file() else ""
    except (KeyError, TypeError, OSError, ValueError):
        return ""


def delete_image(project, relative, record):
    project.delete(relative)
    file = record.get("file")
    shared = any(file in (item.get("file"), *(item.get("alternatives") or ())) for _, item in project.catalog("images") if isinstance(item, dict))
    if file and not shared and Path(file).parent.parts[:1] == ("images",) and not usages(project, file):
        project.path(file).unlink(missing_ok=True)


def save_region(project, name, rect):
    relative = project.allocate("regions", name)
    project.save(relative, {"id": new_id(), "key": Path(relative).stem, "name": name, "type": "screen", "rect": list(rect)})
    return relative


def region_text(record):
    kind = record.get("type", "screen")
    if kind in {"window", "client"}:
        return tr("“{}” penceresini izler", record.get("window", ""))
    rect = record.get("rect") or []
    if kind == "screen" and len(rect) == 4:
        return tr("Ekranın {}, {} noktasından {} × {} piksel", *rect)
    return tr("Özel bölge")


def search_screen(project, record, timeout, checkpoint=lambda: None):
    import time

    from automation.vision import Pattern, Vision
    from automation.windows import Windows
    vision, pattern = Vision(project, Windows, checkpoint), Pattern.from_record(record)
    started = time.monotonic()
    try:
        while True:
            hits = vision.find_all(pattern, limit=5)
            if hits:
                Windows.highlight(hits[0].region)
            if hits or time.monotonic() - started >= timeout:
                near = hits or vision.find_all(pattern.similar(min(.4, pattern.similarity)), limit=1)
                return len(hits), near[0].confidence if near else 0, time.monotonic() - started
            time.sleep(.12)
    finally:
        vision.close()


def show_region(project, relative):
    from automation.vision import Vision
    from automation.windows import Windows
    vision = Vision(project, Windows)
    try:
        bounds = vision.region(relative)
        for _ in range(2):
            Windows.highlight(bounds)
    finally:
        vision.close()


def checked_name(name):
    if not name.strip():
        raise ProjectError(tr("Görünen ad boş olamaz."))
    return name.strip()
