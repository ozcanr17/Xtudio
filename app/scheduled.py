import contextlib
import datetime as dt
import io
import json
import os
import sys
from pathlib import Path

from app.bootstrap import prepare

prepare()


class Tee(io.StringIO):
    def __init__(self, channel):
        super().__init__()
        self.channel = channel

    def write(self, text):
        self.channel.write(text)
        return super().write(text)

    def flush(self):
        self.channel.flush()


def usable(session, folder, asked):
    if asked or session.get("connect") != "running" or browser_ready(session, folder):
        return session
    return {**session, "connect": "own"}


def browser_ready(session, folder):
    from automation import browser_host

    channel = session.get("browser") or "chrome"
    address = browser_host.open_address(channel)
    return bool(address and browser_host.linked(browser_host.link_folder(folder, channel), address))


def main(root, identifier, *flags):
    from app.projects import schedules
    from app.projects.project import Project

    project = Project(root)
    plan = next((plan for plan in schedules.load(project) if plan["id"] == identifier), None)
    if plan is None:
        return 0
    started = dt.datetime.now().isoformat(timespec="seconds")
    os.environ["RPA_STUDIO_RUN_SOURCE"] = "schedule"
    os.environ["RPA_STUDIO_RUN_PLAN"] = plan["name"]
    live = "--events" in flags
    session = json.loads(os.environ.get("RPA_STUDIO_WEB_SESSION") or "{}") if live else plan.get("session")
    if session:
        os.environ["RPA_STUDIO_WEB_SESSION"] = json.dumps(usable(session, session.get("open_folder"), "--asked" in flags))
    if plan.get("options") and not live:
        os.environ["RPA_STUDIO_RUN_OPTIONS"] = json.dumps({**plan["options"], "background": False})
    kind = "--suite" if plan["target"].startswith("test_suites/") else "--test-case"
    arguments = ["run", "--project", str(project.root), kind, plan["target"], *(["--headless"] if plan.get("hidden") or "--headless" in flags else []), *(["--events"] if live else [])]
    from automation.__main__ import main as automation
    said, complaint = (Tee(sys.stdout), Tee(sys.stderr)) if live else (io.StringIO(), io.StringIO())
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(complaint):
        code = automation(arguments)
    lines = said.getvalue().strip().splitlines()
    try:
        report = json.loads(lines[-1]) if lines else {}
    except ValueError:
        report = {}
    if live:
        report["run"] = Path(report.get("report") or "").stem
    if not report.get("run"):
        report = {}
    problem = "" if report else (complaint.getvalue().strip().splitlines() or [""])[-1]
    schedules.note(project, identifier, {"started": started, "status": report.get("status", "ERROR"), "run": report.get("run", ""), "message": problem})
    return code


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
