import shutil
from pathlib import Path

from app.language import tr
from app.projects.image_store import picture_path, records
from app.projects.project import Project
from automation import passwords
from automation.vision import monitor_number

PREFIX, SOURCE = "images.", "image_source"


def image_key(step):
    target = step.get("target")
    return target.removeprefix(PREFIX) if isinstance(target, str) and target.startswith(PREFIX) and "${" not in target else ""


def spare_key(step):
    return image_key({"target": (step.get("params") or {}).get("fallback")})


def region_key(step):
    region = (step.get("params") or {}).get("region")
    return region if isinstance(region, str) and region and "${" not in region and not monitor_number(region) else ""


def sound_key(step):
    sound = (step.get("params") or {}).get("sound")
    return sound if isinstance(sound, str) and "${" not in sound else ""


def opened(root):
    try:
        return Project(root)
    except (OSError, ValueError):
        return None


def find(project, folder, key):
    try:
        relative, item = project.lookup(folder, key)
    except (OSError, ValueError, AttributeError):
        return None
    return (relative, item) if folder != "images" or picture_path(project, item) else None


def source_of(step):
    source = step.get(SOURCE)
    return source if isinstance(source, dict) and source.get("target") == step.get("target") else None


def stamp(project, steps):
    for step in steps:
        if source_of(step):
            continue
        step.pop(SOURCE, None)
        found = find(project, "images", image_key(step)) if project and image_key(step) else None
        if found:
            step[SOURCE] = {"root": str(project.root), "id": found[1]["id"], "target": step["target"]}


def resolve(project, step, roots=()):
    key, source = image_key(step), source_of(step)
    if not key:
        return None
    found = find(project, "images", key) if project else None
    if found and (not source or found[1]["id"] == source["id"] or source["root"] == str(project.root)):
        return project, *found
    for root, wanted in ([(source["root"], source["id"])] if source else []) + [(root, key) for root in roots if not source]:
        other = opened(root)
        if found := other and find(other, "images", wanted):
            return other, *found
    return None


def picture_for(project, step):
    found = resolve(project, step)
    return picture_path(found[0], found[2]) if found else ""


def lack(project, step):
    if not step.get("enabled", True):
        return ""
    if image_key(step):
        found = resolve(project, step)
        if not found or project is None or found[0].root != project.root:
            name = step.get("object_name") or image_key(step).replace("_", " ")
            return tr("“{}” görseli bu projede yok, “{}” projesinde duruyor.", name, found[0].name) if found else tr("“{}” görseli projede bulunamadı.", name)
    if project and spare_key(step) and not find(project, "images", spare_key(step)):
        return tr("“{}” görseli projede bulunamadı.", spare_key(step).replace("_", " "))
    if project and region_key(step) and not find(project, "regions", region_key(step)):
        return tr("“{}” bölgesi projede bulunamadı.", Path(region_key(step)).stem)
    if project and sound_key(step) and not find(project, "sounds", sound_key(step)):
        return tr("“{}” sesi projede bulunamadı.", Path(sound_key(step)).stem)
    return passwords.lacking(step)


def copy_file(origin, project, file, folder="images"):
    relative = project.allocate(folder, Path(file).stem, Path(file).suffix)
    project.path(relative).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origin.path(file), project.path(relative))
    return relative


def bring_region(origin, project, key):
    if find(project, "regions", key):
        return key
    found = find(origin, "regions", key)
    if not found:
        return None
    relative = project.allocate("regions", Path(found[0]).stem)
    project.save(relative, {**found[1], "key": Path(relative).stem})
    return relative


def bring_sound(origin, project, key):
    found = find(origin, "sounds", key)
    if not found:
        return None
    if known := next((relative for relative, held in records(project, "sounds") if held["id"] == found[1]["id"]), None):
        return known
    relative = project.allocate("sounds", Path(found[0]).stem)
    project.save(relative, {**found[1], "key": Path(relative).stem, "file": copy_file(origin, project, found[1]["file"], "sounds")})
    return relative


def bring_image(origin, project, item):
    known = next((held for _, held in records(project, "images") if held["id"] == item["id"] and picture_path(project, held)), None)
    if known:
        return known["key"]
    copied = {**item, "file": copy_file(origin, project, item["file"])}
    for key in ("mask", "alternatives"):
        value = item.get(key)
        if isinstance(value, str) and value:
            copied[key] = copy_file(origin, project, value)
        elif isinstance(value, list):
            moved = {file: copy_file(origin, project, file) for file in value}
            copied[key] = [*moved.values()]
            if item.get("offsets"):
                copied["offsets"] = {moved[file]: point for file, point in item["offsets"].items() if file in moved}
    if isinstance(item.get("region"), str) and not monitor_number(item["region"]):
        copied["region"] = bring_region(origin, project, item["region"])
    broken = next((relative for relative, held in records(project, "images") if held["id"] == item["id"]), "")
    relative = broken or project.allocate("images", item["key"])
    copied["key"] = Path(relative).stem
    project.save(relative, copied)
    return copied["key"]


def bring(project, step, roots=()):
    plain = {key: value for key, value in step.items() if key != SOURCE}
    found = resolve(project, step, roots)
    if found and found[0].root != project.root:
        plain["target"] = PREFIX + bring_image(found[0], project, found[2])
    if (spare := spare_key(step)) and not find(project, "images", spare):
        origin = resolve(project, {"target": PREFIX + spare}, roots)
        if origin and origin[0].root != project.root:
            plain["params"] = {**step["params"], "fallback": PREFIX + bring_image(origin[0], project, origin[2])}
    region = region_key(step)
    if region and not find(project, "regions", region):
        origins = [found[0]] if found else filter(None, map(opened, roots))
        if copied := next(filter(None, (bring_region(origin, project, region) for origin in origins)), None):
            plain["params"] = {**plain["params"], "region": copied}
    sound = sound_key(step)
    if sound and not find(project, "sounds", sound):
        if copied := next(filter(None, (bring_sound(origin, project, sound) for origin in filter(None, map(opened, roots)))), None):
            plain["params"] = {**plain["params"], "sound": copied}
    return plain
