from pathlib import Path

from app.language import alphabetic, tr
from app.projects.project import ProjectError, new_id
from automation.geometry import Region
from automation.highlight import show_matches
from automation.vision import monitor_number, screens


def records(project, folder):
    if project is None:
        return []
    return sorted(((relative, item) for relative, item in project.catalog(folder) if isinstance(item, dict)),
                  key=lambda pair: alphabetic(pair[1].get("name") or pair[0]))


def usages(project, relative):
    return sorted({path for path, _, _ in project.search(relative, references=True) if path != "project.json"})


def picture_path(project, record):
    try:
        path = project.path(record["file"])
        return str(path) if path.is_file() else ""
    except (KeyError, TypeError, OSError, ValueError):
        return ""


def delete_image(project, relative, record):
    project.delete(relative, used=True)
    drop_pictures(project, looks_of(record))


def looks_of(record):
    return [file for file in (record.get("file"), *(record.get("alternatives") or ())) if file]


def offsets_of(record):
    point = list(record.get("offset") or (0, 0))
    return {**dict.fromkeys(looks_of(record), point), **(record.get("offsets") or {})}


def grouped(record, files, offsets):
    first, *others = files
    kept = {key: value for key, value in record.items() if key not in {"alternatives", "offsets"}}
    group = {"alternatives": others, "offsets": {file: list(offsets.get(file, (0, 0))) for file in others}} if others else {}
    return {**kept, "file": first, "offset": list(offsets.get(first, (0, 0))), **group}


def drop_pictures(project, files):
    kept = {file for _, item in project.catalog("images") if isinstance(item, dict) for file in looks_of(item)}
    for file in files:
        if file not in kept and Path(file).parent.parts[:1] == ("images",) and not usages(project, file):
            project.path(file).unlink(missing_ok=True)


def delete_region(project, relative):
    needles = project.keys_for(relative)
    for path, item in project.catalog("images"):
        if item.get("region") in needles:
            project.save(path, {key: value for key, value in item.items() if key != "region"})
    project.delete(relative, used=True)


def save_region(project, name, rect=None, **source):
    relative = project.allocate("regions", name)
    project.save(relative, {"id": new_id(), "key": Path(relative).stem, "name": name, **region_source(rect, **source)})
    return relative


def region_source(rect=None, **source):
    record = {"type": "screen", **source, **({"rect": list(rect)} if rect else {})}
    if rect and record["type"] == "screen":
        middle = Region(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2, 1, 1)
        if area := next((item for item in screens() if middle.intersect(item)), None):
            record["monitor_area"] = [area.x, area.y, area.width, area.height]
    return record


def is_dynamic(record):
    return record.get("type", "screen") in {"window", "client"}


def screen_label(number, areas=()):
    label = tr("{}. ekran", number)
    if not 0 < number <= len(areas):
        return label
    area = areas[number - 1]
    if (area.x, area.y) == (0, 0):
        return tr("{} (ana ekran)", label)
    side = tr("solda") if area.x < 0 else tr("sağda") if area.x > 0 else tr("üstte") if area.y < 0 else tr("altta")
    return f"{label} ({side})"


def region_choices(project, chosen=None):
    areas = screens()
    result = [(None, tr("Tüm ekranlar") if len(areas) > 1 else tr("Tüm ekran"))]
    if len(areas) > 1:
        result += [(f"monitor:{number}", screen_label(number, areas)) for number in range(1, len(areas) + 1)]
    result += [(relative, item.get("name") or relative) for relative, item in records(project, "regions")]
    if monitor_number(chosen) and chosen not in dict(result):
        result.append((chosen, tr("{} (bağlı değil, tüm ekranda aranır)", screen_label(monitor_number(chosen)))))
    return result


def open_windows():
    import ctypes
    import os

    from automation.windows import Windows
    found, cloaked = [], ctypes.c_int()
    for entry in Windows.list_windows():
        ctypes.windll.dwmapi.DwmGetWindowAttribute(entry["handle"], 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if entry["process"] != os.getpid() and not cloaked.value and entry["title"] != "Program Manager" and entry["title"] not in found:
            found.append(entry["title"])
    return found


def region_place(project, record):
    from automation.vision import Vision
    from automation.windows import Windows
    vision = Vision(project, Windows)
    try:
        area = vision.region(record)
        return area.x, area.y, area.width, area.height
    except (OSError, ValueError, RuntimeError):
        return None
    finally:
        vision.close()


def region_text(record):
    kind, rect = record.get("type", "screen"), record.get("rect") or []
    if is_dynamic(record):
        title = record.get("window", "")
        return tr("Dinamik. “{}” penceresinin sol üst köşesinden {}, {} uzakta {} × {} piksel", title, *rect) if len(rect) == 4 else tr("Dinamik. “{}” penceresinin tamamı", title)
    if kind == "screen" and len(rect) == 4:
        return tr("Statik. Ekranın {}, {} noktasından {} × {} piksel", *rect)
    return tr("Özel bölge")


def search_screen(project, record, timeout, checkpoint=lambda: None):
    import time

    from automation.vision import Pattern, Vision
    from automation.windows import Windows
    vision, pattern = Vision(project, Windows, checkpoint), Pattern.from_record(record)
    started = time.monotonic()
    try:
        while True:
            checkpoint()
            hits = vision.find_all(pattern, limit=5) or vision.find_by_wording(pattern)
            spent = time.monotonic() - started
            if hits:
                show_matches(hits)
            if hits or time.monotonic() - started >= timeout:
                near = hits or vision.find_all(pattern.similar(min(.4, pattern.similarity)), limit=1, every=True)
                return len(hits), near[0].confidence if near else 0, spent, near[0].scale if near else 1
            time.sleep(.12)
    finally:
        vision.close()


def show_region(project, relative):
    from automation.vision import Vision
    from automation.windows import Windows
    vision = Vision(project, Windows)
    try:
        bounds = vision.region(relative)
        Windows.highlight(bounds)
    finally:
        vision.close()


def checked_name(name):
    if not name.strip():
        raise ProjectError(tr("Görünen ad boş olamaz."))
    return name.strip()
