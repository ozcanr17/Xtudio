import contextlib
import datetime as dt
import io
import json
import os
import sys

from app.bootstrap import prepare

prepare()


def main(root, identifier):
    from app.projects import schedules
    from app.projects.project import Project

    project = Project(root)
    plan = next((plan for plan in schedules.load(project) if plan["id"] == identifier), None)
    if plan is None:
        return 0
    started = dt.datetime.now().isoformat(timespec="seconds")
    os.environ["RPA_STUDIO_RUN_SOURCE"] = "schedule"
    if plan.get("session"):
        os.environ["RPA_STUDIO_WEB_SESSION"] = json.dumps({**plan["session"], "keep_open": ""})
    if plan.get("options"):
        os.environ["RPA_STUDIO_RUN_OPTIONS"] = json.dumps({**plan["options"], "background": False})
    kind = "--suite" if plan["target"].startswith("test_suites/") else "--test-case"
    arguments = ["run", "--project", str(project.root), kind, plan["target"], *(["--headless"] if plan.get("hidden") else [])]
    from automation.__main__ import main as automation
    said, complaint = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(complaint):
        code = automation(arguments)
    lines = said.getvalue().strip().splitlines()
    try:
        report = json.loads(lines[-1]) if lines else {}
    except ValueError:
        report = {}
    problem = "" if report else (complaint.getvalue().strip().splitlines() or [""])[-1]
    schedules.note(project, identifier, {"started": started, "status": report.get("status", "ERROR"), "run": report.get("run", ""), "message": problem})
    return code


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
