import json

from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import QApplication

from app.projects.draft import copies
from app.projects.image_links import bring, bring_sound, image_key, opened, sound_key, stamp
from app.projects.project import ProjectError
from automation.steps import reach_of

FORMAT = "application/x-xtudio-steps"


def copy_steps(steps, lines, project=None):
    data = QMimeData()
    data.setData(FORMAT, json.dumps([embedded(project, step) for step in steps], ensure_ascii=False).encode("utf-8"))
    data.setText("\n".join(lines))
    QApplication.clipboard().setMimeData(data)


def can_paste():
    data = QApplication.clipboard().mimeData()
    return bool(data and data.hasFormat(FORMAT))


def pasted_steps(project=None):
    if not can_paste():
        return []
    try:
        steps = json.loads(bytes(QApplication.clipboard().mimeData().data(FORMAT)).decode("utf-8"))
        return copies([linked(project, {"target": "", "params": {}, **step}) for step in steps])
    except (AttributeError, TypeError, ValueError):
        return []


def loose_target(project, key):
    try:
        _, item = project.lookup("objects", key)
    except ProjectError:
        return key
    metadata = item.get("metadata") or {}
    return {"engine": item["engine"], "locator": item["locator"], "alternatives": item.get("alternatives", []), **reach_of(item),
            "catalog_id": metadata.get("id") or item["id"], "name": metadata.get("name") or item.get("name") or item["key"]}


def embedded(project, step):
    if project and isinstance(spare := (step.get("params") or {}).get("fallback"), str) and not image_key({"target": spare}):
        step = {**step, "params": {**step["params"], "fallback": loose_target(project, spare)}}
    target = step.get("target")
    if image_key(step):
        stamp(project, [step := {**step}])
        return step
    if project and sound_key(step):
        return {**step, "heard_in": str(project.root)}
    if not project or not isinstance(target, str) or not target:
        return step
    try:
        _, item = project.lookup("objects", target)
    except ProjectError:
        return step
    metadata = item.get("metadata") or {}
    source = {"id": item["id"], "root": str(project.root)}
    return {**step, "target": {"engine": item["engine"], "locator": item["locator"], "alternatives": item.get("alternatives", []), **reach_of(item)},
            "catalog_id": metadata.get("id") or item["id"], "object_name": metadata.get("name") or item.get("name") or item["key"],
            "copied_from": source}


def linked(project, step):
    source, heard_in = step.pop("copied_from", None), step.pop("heard_in", None)
    if project and heard_in and heard_in != str(project.root):
        origin = opened(heard_in)
        brought = bring_sound(origin, project, sound_key(step)) if origin else None
        return {**step, "params": {**step["params"], "sound": brought}} if brought else step
    if project and source and source["root"] == str(project.root):
        return {**{key: value for key, value in step.items() if key not in {"catalog_id", "object_name"}}, "target": source["id"]}
    return bring(project, step) if project and image_key(step) else step
