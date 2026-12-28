import argparse
import json
import os
import sys
import threading
from contextlib import redirect_stdout
from pathlib import Path

from app.projects.project import Project, read_json
from .channel import incoming
from .runner import Control, Runner


def parser():
    root = argparse.ArgumentParser(prog="python -m automation")
    commands = root.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run a case or suite")
    run.add_argument("--project", required=True)
    targets = run.add_mutually_exclusive_group(required=True)
    targets.add_argument("--test-case", action="append", default=[])
    targets.add_argument("--suite")
    targets.add_argument("--all", action="store_true", help="Run every test case once")
    targets.add_argument("--rerun", metavar="REPORT")
    run.add_argument("--environment")
    run.add_argument("--variables", type=json.loads, default={})
    run.add_argument("--headless", action="store_true")
    run.add_argument("--report-dir")
    run.add_argument("--log-level", choices=("debug", "info", "warning", "error"), default="info")
    run.add_argument("--retry", type=int)
    run.add_argument("--repeat", type=int, default=1)
    run.add_argument("--step", type=int, action="append", default=[], help="One-based step index")
    run.add_argument("--from-step", type=int, help="Start from a one-based step index")
    run.add_argument("--events", action="store_true", help=argparse.SUPPRESS)
    run.add_argument("--debug", action="store_true", help=argparse.SUPPRESS)
    run.add_argument("--until-empty", action="store_true", help=argparse.SUPPRESS)
    validate = commands.add_parser("validate", help="Check project references")
    validate.add_argument("--project", required=True)
    doctor = commands.add_parser("doctor", help="Check local dependencies and capabilities")
    doctor.add_argument("--project")
    doctor.add_argument("--interactive", action="store_true")
    return root


def _controls(control):
    for line in incoming():
        command = line.strip()
        if command in {"stop", "pause", "continue", "step", "finish"}:
            control.command(command)


def main(argv=None, watch=None):
    args = parser().parse_args(argv)
    if args.command == "doctor":
        from app.doctor import diagnose
        errors, diagnostics = diagnose(args.project, args.interactive)
        print(json.dumps(diagnostics, ensure_ascii=True, indent=2))
        return 2 if errors else 0
    try:
        project = Project(args.project)
        if args.command == "validate":
            issues = project.validate()
            print(json.dumps({"project": project.name, "issues": issues}, ensure_ascii=True, indent=2))
            return 2 if issues else 0
        cases = args.test_case
        if args.rerun:
            previous = read_json(Path(args.rerun))
            cases = list(dict.fromkeys(case["id"] for case in previous["cases"]
                                      if case["id"] and case["status"] in {"FAIL", "ERROR", "BLOCKED"}))
        channel = sys.stdout
        severity = {"debug": 0, "info": 1, "warning": 2, "error": 3}

        writing = threading.Lock()

        def emit(event):
            if watch:
                watch(event)
            if args.events:
                line = json.dumps(event, ensure_ascii=True) + "\n"
                with writing:
                    channel.write(line)
                    channel.flush()
            elif event["type"] == "log" and severity.get(event.get("level", "").lower(), 1) >= severity[args.log_level]:
                print(event["message"], file=sys.stderr)

        control = Control(emit)
        control.single = args.debug
        if args.events or args.debug:
            threading.Thread(target=_controls, args=(control,), daemon=True).start()
        runner = Runner(project, environment=args.environment, variables=args.variables, headless=args.headless,
                        output=args.report_dir, emit=emit, control=control, debug=args.debug or args.events,
                        retry_override=args.retry)
        runner.until_empty = args.until_empty
        if limit := float(os.environ.get("RPA_STUDIO_RUN_LIMIT") or 0):
            clock = threading.Timer(limit, runner.expire, (limit,))
            clock.daemon = True
            clock.start()
        with redirect_stdout(sys.stderr):
            report, location = runner.run(cases=cases, suite_key=args.suite, every=args.all, repeat=args.repeat,
                                          selection=[step - 1 for step in args.step],
                                          from_step=None if args.from_step is None else args.from_step - 1)
        if not args.events:
            print(json.dumps({"status": report["status"], "report": str(location), "run": report["id"]},
                             ensure_ascii=True))
        return {"PASS": 0, "FAIL": 1, "ERROR": 2, "BLOCKED": 2, "SKIP": 3, "CANCELLED": 130}[report["status"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
