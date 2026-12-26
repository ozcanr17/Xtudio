import shutil
import zipfile
from functools import lru_cache
from pathlib import Path

from app.language import tr
from app.projects.project import read_json, write_text
from automation.reporting import FORMATS, all_steps, moment, page

FAILED = {"FAIL", "ERROR", "BLOCKED"}


@lru_cache(maxsize=2000)
def summary(path, modified):
    try:
        report = read_json(Path(path))
        cases = report["cases"]
        return {"path": path, "id": report["id"], "status": report["status"], "started": report["started"], "duration": report["duration"],
                "name": title(report), "cases": len(cases), "failed": sum(case["status"] in FAILED for case in cases),
                "suite": report.get("suite") or "", "source": report.get("source", ""), "trial": trial(report)}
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
    for suffix in (".json", *FORMATS):
        report.with_suffix(suffix).unlink(missing_ok=True)
    project.path(f"logs/{record['id']}.jsonl").unlink(missing_ok=True)
    shutil.rmtree(project.path(f"screenshots/{record['id']}"), ignore_errors=True)


def prune(project, limit):
    extra = runs(project)[limit:] if limit else []
    for record in extra:
        delete_run(project, record)
    return len(extra)


def screenshots(project, report):
    found = (step.get("screenshot") for case in report["cases"] for step in case.get("steps", []))
    return [path for relative in found if relative and (path := project.path(relative)).is_file()]


def export_run(project, record, destination):
    source, destination = Path(record["path"]), Path(destination)
    report = {**read_json(source), "root": str(project.root)}
    if destination.suffix == ".zip":
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr("rapor.html", page(report, source.parent, embed=True))
            for suffix in (".json", ".csv", ".xml"):
                if source.with_suffix(suffix).is_file():
                    bundle.write(source.with_suffix(suffix), "rapor" + suffix)
            for image in screenshots(project, report):
                bundle.write(image, f"goruntuler/{image.name}")
    elif destination.suffix == ".html":
        write_text(destination, page(report, source.parent, embed=True))
    else:
        shutil.copyfile(source.with_suffix(destination.suffix), destination)
    return destination
