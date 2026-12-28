import os
import re
import shutil
import time
import zipfile
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path

from app.language import tr
from app.projects.project import read_json, write_text
from automation.reporting import ABANDONED, FORMATS, all_steps, draft_path, looks, moment, page, save_report
from automation.film import FILMS, PART

FAILED = {"FAIL", "ERROR", "BLOCKED"}
RUN = re.compile(r"[0-9a-f]{32}")


@lru_cache(maxsize=2000)
def summary(path, modified):
    try:
        report = read_json(Path(path))
        cases = report["cases"]
        waiting, flawed = looks(report)
        return {"waiting": waiting, "flawed": flawed, "path": path, "id": report["id"], "status": report["status"], "started": report["started"], "duration": report["duration"],
                "name": title(report), "cases": len(cases), "failed": sum(case["status"] in FAILED for case in cases),
                "suite": report.get("suite") or "", "source": report.get("source", ""), "trial": trial(report),
                "plan": report.get("plan", ""), "ids": [case.get("id") or "" for case in cases], "films": [case["video"] for case in cases if case.get("video")], "names": [(case["name"], case["status"], case.get("duration") or 0) for case in cases]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def trial(report):
    if report.get("partial") or report["status"] == "CANCELLED":
        return True
    if len(report["cases"]) != 1:
        return False
    numbers = sorted({step["index"] for step in all_steps(report["cases"][0]) if isinstance(step.get("index"), int) and step["index"] and step.get("action") != "python"})
    return bool(numbers) and numbers != list(range(1, len(numbers) + 1))


def grouped(records):
    groups = {}
    for record in records:
        day = moment(record["started"]).split()[0]
        groups.setdefault((record["name"], day) if record["trial"] else record["id"], []).append(record)
    return [(key, members) for key, members in groups.items()]


def title(report):
    names = list(dict.fromkeys(case["name"] for case in report["cases"]))
    if report.get("suite") or not names:
        return report.get("suite") or tr("Boş çalıştırma")
    return names[0] if len(names) == 1 else tr("{} ve {} test daha", names[0], len(names) - 1)


def runs(project):
    folder = project.path("reports")
    files = sorted(((path.stat().st_mtime_ns, str(path)) for path in folder.glob("*.json")), reverse=True) if folder.is_dir() else []
    return [found for modified, path in files if (found := summary(path, modified))]


def delete_run(project, record):
    report = Path(record["path"])
    if report.parent != project.path("reports") or not record["id"].isalnum():
        raise ValueError(tr("Bu sonuç proje klasöründe değil."))
    for film in record["films"]:
        project.path(film).unlink(missing_ok=True)
    for suffix in (".json", *FORMATS):
        report.with_suffix(suffix).unlink(missing_ok=True)
    project.path(f"logs/{record['id']}.jsonl").unlink(missing_ok=True)
    shutil.rmtree(project.path(f"screenshots/{record['id']}"), ignore_errors=True)


def prune(project, limit):
    extra = [record for record in runs(project)[limit:] if not record["waiting"]] if limit else []
    for record in extra:
        delete_run(project, record)
    sweep(project)
    return len(extra)


def sweep(project):
    for item in project.path(FILMS).glob("*" + PART):
        if time.time() - item.stat().st_mtime > ABANDONED:
            item.unlink(missing_ok=True)
    for folder in ("screenshots", "logs"):
        place = project.path(folder)
        for item in list(place.iterdir()) if place.is_dir() else []:
            known = (project.path(f"reports/{item.stem}.json"), draft_path(project.path("reports"), item.stem))
            if RUN.fullmatch(item.stem) and not any(path.is_file() for path in known) and time.time() - item.stat().st_mtime > ABANDONED:
                shutil.rmtree(item, ignore_errors=True) if item.is_dir() else item.unlink(missing_ok=True)


def runs_of(project, identifier):
    return [record for record in runs(project) if identifier in record["ids"]]


def runs_of_set(project, name):
    alone = sum(data.get("name") == name for _, data in project.catalog("test_suites")) == 1
    return [record for record in runs(project) if record["suite"] == name] if alone and name else []


def weight(project, records):
    kept = {path for record in records for path in (*project.path(f"screenshots/{record['id']}").glob("*"), *map(project.path, record["films"]))}
    return sum(path.stat().st_size for path in kept if path.is_file())


def films_folder(project):
    places = (project.path(FILMS), project.path("screenshots"))
    return next((place for place in places if any(place.rglob("*.mp4"))), None)


def films_weight(project):
    return sum(path.stat().st_size for path in project.path("screenshots").rglob("*.mp4") if path.is_file())


def size_text(size):
    return tr("{} MB", max(1, round(size / 1048576)))


def films_in(project, record, number=None):
    cases = read_json(Path(record["path"]))["cases"]
    return [case["video"] for index, case in enumerate(cases) if number in {None, index} and film_of(project, case)]


def rewrite(project, place, report):
    seen = place.stat()
    save_report(place.parent, {**report, "root": str(project.root)})
    os.utime(place, ns=(seen.st_atime_ns, seen.st_mtime_ns + 1000))


def erase(project, holder, key):
    project.path(holder[key]).unlink(missing_ok=True)
    del holder[key]


def drop_films(project, films):
    for record in runs(project):
        if not set(record["films"]) & set(films):
            continue
        place = Path(record["path"])
        report = read_json(place)
        try:
            for case in report["cases"]:
                if case.get("video") in films:
                    erase(project, case, "video")
        finally:
            rewrite(project, place, report)


def forget_case(project, identifier):
    for record in runs_of(project, identifier):
        if set(record["ids"]) == {identifier}:
            delete_run(project, record)
            continue
        place = Path(record["path"])
        report = read_json(place)
        try:
            for case in report["cases"]:
                if case.get("id") == identifier:
                    for holder, key in ((case, "video"), *((step, "screenshot") for step in all_steps(case))):
                        if holder.get(key):
                            erase(project, holder, key)
        finally:
            rewrite(project, place, report)


def report_of(project, step):
    return project.path(f"reports/{Path(step['screenshot']).parent.name}.json")


def judge(project, step, fine, text):
    place = report_of(project, step)
    report, opinion = read_json(place), {"fine": fine, "text": text, "when": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for case in report["cases"]:
        for item in all_steps(case):
            if item.get("screenshot") == step["screenshot"]:
                item["opinion"] = opinion
    rewrite(project, place, report)
    step["opinion"] = opinion


def film_of(project, case):
    path = project.path(case["video"]) if project and (case or {}).get("video") else None
    return str(path) if path and path.is_file() else ""


def outcome_of(case):
    return {key: case.get(key) for key in ("status", "message", "tried", "unchecked", "size", "video", "band", *(("steps",) if case.get("video") else ()))}


def screenshots(project, report):
    found = dict.fromkeys(step.get("screenshot") for case in report["cases"] for step in all_steps(case))
    return [path for relative in found if relative and (path := project.path(relative)).is_file()]


def export_run(project, record, destination):
    source, destination = Path(record["path"]), Path(destination)
    report = {**read_json(source), "root": str(project.root)}
    if destination.suffix == ".zip":
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr("rapor.html", page(report, source.parent, embed=True, films="kayitlar"))
            for suffix in (".json", ".csv", ".xml"):
                if source.with_suffix(suffix).is_file():
                    bundle.write(source.with_suffix(suffix), "rapor" + suffix)
            for image in screenshots(project, report):
                bundle.write(image, f"goruntuler/{image.name}")
            for film in filter(None, (film_of(project, case) for case in report["cases"])):
                bundle.write(film, f"kayitlar/{Path(film).name}")
    elif destination.suffix == ".html":
        write_text(destination, page(report, source.parent, embed=True))
    else:
        shutil.copyfile(source.with_suffix(destination.suffix), destination)
    return destination
