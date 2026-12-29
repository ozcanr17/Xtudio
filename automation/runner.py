import json
import math
import os
import runpy
import shutil
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from functools import partial
from importlib import import_module
from datetime import datetime, timezone
from pathlib import Path

from app.browser.web_catalog import page_label, short_text, step_page
from app.language import tr
from app.projects.project import ProjectError, new_id, read_json
from .actions import ACTIONS, PICTURES
from .awaiting import awaited, patience
from .diagnosis import MISSING, History, address, diagnose, lost, misnamed, stamp
from .errors import AssertionFailure, AutomationError, BrowserGone, Cancelled, ComputerError, difference, Finished, Frozen, named, StepError, unmet
from .film import Film, film_place, filmed, wanted
from .hearing import listening
from .flow import load_rows, reachable
from .inspection import safe_url
from .labels import action_label
from .messages import explain
from .names import catalog_names, record_name
from .operations import IMAGE_TIMEOUT, describe_step, is_image
from .repair import similar
from .reporting import save_draft, save_report, step_title, thinned
from .run_profile import merged
from .objects import script_globals
from .privacy import secret_name, string_values
from .runtime import Runtime
from .survival import engine_of, needs_browser, pointless, worth_going_on
from .trail import object_state, plain, wanted_texts
from .steps import FIRST, LOOPS, NOT_NOW, SHARED, Walk, is_condition, is_header, orphans, running, settled, unchecked, finding

REPAIRABLE = {"site", "test", "unknown", "slow"}
GRACE, CLOSE = 4, 85
DRAFT_EVERY, SHORTEST, LOOK_LIMIT = 3, .25, 12
CARRIED = ("status", "message", "screenshot", "diagnosis", "evidence", "wanted")
CLICK_ACTIONS = {"object.click", "object.double_click", "object.right_click", "object.middle_click"}


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def elapsed(start):
    return round(time.monotonic() - start, 4)


class Control:
    def __init__(self, emit=lambda event: None):
        self.emit = emit
        self.condition = threading.Condition()
        self.paused = False
        self.stopped = self.finished = self.ending = False
        self.single = False
        self.pause_duration = 0.0

    def command(self, command):
        with self.condition:
            if command == "stop":
                self.stopped = True
            elif command == "finish" and self.paused:
                self.finished = self.ending = True
                self.paused = False
            elif command == "pause":
                self.paused = True
            elif command in {"continue", "step"}:
                self.single = command == "step"
                self.paused = False
            self.condition.notify_all()

    def checkpoint(self, *, boundary=False, breakpoint=False):
        with self.condition:
            if self.stopped:
                raise Cancelled("Execution stopped.")
            if breakpoint or (boundary and self.single):
                self.single = False
                self.paused = True
            if self.paused:
                started = time.monotonic()
                self.emit({"type": "state", "state": "PAUSED", **({"step": breakpoint} if isinstance(breakpoint, str) else {})})
                self.condition.wait_for(lambda: not self.paused or self.stopped)
                self.pause_duration += time.monotonic() - started
                if self.stopped:
                    raise Cancelled("Execution stopped.")
                self.emit({"type": "state", "state": "RUNNING"})
                if self.ending:
                    self.ending = False
                    raise Finished("Execution finished.")


def ended(code):
    return str(code) if isinstance(code, str) else tr("Python kodu {} çıkış koduyla bitti.", code)


class SharedFailure(AutomationError):
    def __init__(self, step):
        super().__init__(step.get("message") or difference(step.get("expected"), step.get("actual")))
        self.step = step


class DesktopLease:
    def __init__(self, emit):
        self.emit = emit
        self.stream = None
        self.acquire_on_use = True

    def acquire(self):
        if self.stream is not None or sys.platform != "win32":
            return
        import ctypes
        import msvcrt
        session = ctypes.c_ulong()
        if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)):
            raise ComputerError("Could not identify the Windows desktop session.")
        path = Path(tempfile.gettempdir()) / f"xtudio_desktop_{session.value}.lock"
        stream = path.open("a+b")
        try:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            stream.close()
            raise ComputerError("Another Studio execution owns this desktop session.") from exc
        self.stream = stream

    def close(self):
        if self.stream:
            self.stream.close()
            self.stream = None


def _dict(data, name):
    if not isinstance(data, dict):
        raise ProjectError(f"{name} must be a JSON object.")
    return data


def _suite_cases(project, suite):
    listed = suite.get("cases", [])
    tags = set(suite.get("tags", []))
    candidates = ([_found(project, "test_cases", key) for key in listed]
                  if listed else project.catalog("test_cases") if tags else [])
    return [(path, case) for path, case in candidates if not tags or "problem" in case or tags.intersection(case.get("tags", []))]


def _found(project, folder, key):
    try:
        return project.lookup(folder, key)
    except (OSError, ValueError) as exc:
        return key, {"id": "", "name": Path(key).stem, "problem": str(exc)}


def _status(cases):
    statuses = {case["status"] for case in cases}
    for status in ("CANCELLED", "ERROR", "FAIL", "BLOCKED", "PASS"):
        if status in statuses:
            return status
    return "SKIP"


class Runner:
    def __init__(self, project, *, environment=None, variables=None, headless=False, output=None,
                 emit=lambda event: None, control=None, debug=False, retry_override=None):
        self.project = project
        self.environment = environment
        self.overrides = variables or {}
        self.headless = headless
        self.output = Path(output).resolve() if output else project.path("reports")
        self.emit = emit
        self.control = control or Control(emit)
        self.debug = debug
        self.retry_override = retry_override
        self.lease = DesktopLease(emit)
        self.run_id = new_id()
        self.options = self.usual_options = json.loads(os.environ.get("RPA_STUDIO_RUN_OPTIONS") or "{}")
        self.runtime, self.order, self.total = None, 1, 1
        self.catalog_names = catalog_names(project)
        self.case_steps, self.open_steps = None, []
        self.rounds, self.step_output = [], None
        self.nest, self.prefix, self.number, self.inner = [], "", "", None
        self.history, self.case_id, self.last_click = History(self.output), "", None
        self.case_started = None
        self.case_timeout = None
        self.pause_at_case_start = 0.0
        self.until_empty, self.unfilled, self.gone, self.walked = False, "", False, ()
        self.report, self.case_result, self.drafted, self.overdue, self.film, self.film_name, self.case_size = None, None, 0, "", None, "", 0

    def checkpoint(self):
        self.control.checkpoint()
        if self.case_timeout and self.case_started is not None:
            active = elapsed(self.case_started) - (self.control.pause_duration - self.pause_at_case_start)
            if active >= self.case_timeout:
                raise StepError(f"Test case exceeded its {self.case_timeout:g} second timeout.")

    def _event(self, event):
        if self.nest and event["type"] in {"step_start", "step_end"}:
            if event["type"] == "step_end":
                self.emit({"type": "log", "level": event["status"], "message": f"{event['index']}  {event['description']}"})
            else:
                self.emit(self.runtime.redact({"type": "waiting", "awaits": event["description"]}))
            return
        self.emit(self.runtime.redact(event) if self.runtime else event)

    def _variables(self, suite):
        project = self.project
        environment = self.environment or suite.get("environment") or "local"
        global_file = project.path("variables/global.json")
        global_values = _dict(read_json(global_file), "Global variables") if global_file.exists() else {}
        if any(ch in environment for ch in "\\/:") or environment in {".", ".."}:
            raise ProjectError("Invalid environment name.")
        env_file = project.path(f"variables/environments/{environment}.json")
        if environment != "local" or env_file.exists():
            env_values = _dict(read_json(env_file), "Environment variables")
        else:
            env_values = {}
        return environment, {**global_values, **_dict(project.metadata.get("variables", {}), "Project variables"),
                             **env_values, **_dict(suite.get("variables", {}), "Suite variables"), **self.overrides}

    def _step_result(self, result, started):
        result["ended"] = timestamp()
        result["duration"] = elapsed(started)
        if self.film and "at" in result:
            result["until"] = self.film.moment()
        if self.inner:
            result["inner"], self.inner = self.inner, None
        safe = self.runtime.redact(result)
        self.case_steps.append(safe)
        self._event({"type": "step_end", **safe, **self._after()})
        if time.monotonic() - self.drafted > DRAFT_EVERY:
            self._draft()

    def _draft(self):
        self.drafted = time.monotonic()
        if not self.report:
            return
        running = [{**self.case_result, "steps": thinned(self.case_result["steps"]), "status": "CANCELLED", "duration": elapsed(self.case_started)}] if self.case_result and self.case_started else []
        cases = [*self.report["cases"], *running]
        try:
            save_draft(self.output, {**self.report, "cases": cases, "status": "CANCELLED", "duration": elapsed(self.began), "ended": timestamp()})
        except (OSError, ValueError) as exc:
            self.runtime.log(f"Draft report unavailable: {exc}")

    def _after(self):
        web = self.runtime._engines.get("web")
        try:
            return {"after": address} if web and web.page and not web.page.is_closed() and (address := safe_url(web.page.url)) else {}
        except Exception:
            return {}

    def _spoken(self, definition):
        if definition.get("condition"):
            return tr("Koşul: {}", self._spoken({key: value for key, value in definition.items() if key != "condition"}))
        if definition.get("description"):
            return definition["description"]
        operation, _ = describe_step(definition)
        if definition.get("action") == SHARED:
            return tr("Adım seti: {}", self._shared((definition.get("params") or {}).get("shared"))[1])
        name, target = self.catalog_names.get(definition.get("catalog_id")) or definition.get("object_name", ""), definition.get("target")
        if not name and isinstance(target, str) and target:
            try:
                name = record_name((self.project.lookup("images", target.removeprefix("images.")) if is_image(target) else self.project.lookup("objects", target))[1])
            except (OSError, ValueError):
                name = target.removeprefix("images.").replace("_", " ") if is_image(target) else target
        label = operation.label if operation else action_label(definition.get("action", ""))
        url = str((definition.get("params") or {}).get("url") or "")
        page = step_page(definition["page_title"], url) if definition.get("page_title") else page_label(url) if url else ""
        return " · ".join(str(part) for part in (label, short_text(name) or page) if part)

    def _on_screen(self, definition):
        return engine_of(self.project, definition) in {"vision", "windows"}

    def _screenshot(self, ordinal, passed=False):
        wanted = self.options.get("screenshots", "failure")
        if wanted == "never" or passed and wanted != "all" or not self.runtime.config("execution").get("screenshot_on_failure", True):
            return None
        with self._looking():
            return self.runtime.screenshot_failure(self._shot_place(ordinal), screen=self.on_screen or self.options.get("shot_area") == "screen")

    @contextmanager
    def _looking(self):
        try:
            with self.runtime.guarding("web", LOOK_LIMIT, {}, grace=0):
                yield
        except (Frozen, Cancelled):
            return

    def _shot_place(self, ordinal):
        return f"screenshots/{self.run_id}/{len(self.report['cases']) + 1}_{'_'.join(map(str, (ordinal, *self.rounds)))}.png"

    def _wanted(self, definition, ordinal):
        found, spare = [], (definition.get("params") or {}).get("fallback")
        named_spare = spare if isinstance(spare, dict) else {}
        for target, step in ((definition.get("target"), definition), (spare if self.runtime.spared else None, {"catalog_id": named_spare.get("catalog_id"), "object_name": named_spare.get("name")})):
            if not target:
                continue
            image = is_image(target)
            name = self.catalog_names.get(step.get("catalog_id")) or step.get("object_name") or ""
            try:
                record = self.project.lookup("images" if image else "objects", target.removeprefix("images."))[1] if isinstance(target, str) else {}
                item = {"name": self.runtime.redact(name or record_name(record)), "kind": "image" if image else "object"}
                if image:
                    source = self.project.path(record["file"])
                    item["picture"] = self._shot_place(ordinal).removesuffix(".png") + f"_wanted{len(found)}{source.suffix}"
                    place = self.project.path(item["picture"])
                    place.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, place)
            except (OSError, ValueError, KeyError):
                continue
            if item["name"]:
                found.append(item)
        return found

    def _start_film(self):
        runtime = self.runtime
        runtime.filming = filmed(self.options) and not self.until_empty
        if runtime.filming:
            self.film_name = film_place(self.project, runtime.redact(self.case_result["name"]))
            self.film = Film(self.project.path(self.film_name), runtime._engines, runtime.headless, runtime.resting,
                             lambda exc: runtime.warn(tr("Ekran videosu alınamadı: {}", exc)), sound=not runtime.headless or runtime.audible)

    def _on_film(self, definition, number, description):
        web, scene = self.runtime._engines.get("web"), self.film.scene
        scene.stage = engine_of(self.project, definition) or scene.stage
        if web and web.context and (web.filming or scene.covered):
            with self._looking():
                web.film_pages()
                web.pulse()
        self.film.say(self.runtime.redact(f"{step_title(number, self.case_size)}  \u00b7  {description}"))
        return {"at": self.film.moment()}

    def _end_film(self, status):
        film, self.film = self.film, None
        return {"video": self.film_name, "band": film.band} if film and film.finish(wanted(self.options.get("video", "failure"), status)) else {}

    def _shared(self, key):
        try:
            relative, data = self.project.lookup("shared_steps", str(key or ""))
        except (OSError, ValueError):
            return None, str(key or "")
        return data, data.get("name") or relative

    def _include(self, key):
        data, name = self._shared(key)
        if data is None:
            raise ProjectError(tr("Adım seti bulunamadı: {}. Adımda listeden başka birini seç.", name))
        if data["id"] in self.nest or data["id"] == self.case_id:
            raise ProjectError(tr("“{}” adım seti kendini çağırıyor. İçindeki bu adımı sil.", name))
        steps, before = settled(data.get("steps", [])), (self.case_steps, self.rounds, self.debug, self.prefix, self.number)
        walked = self.walked
        self.nest.append(data["id"])
        self.case_steps, self.debug, self.prefix, inner = [], False, f"{self.prefix}{self.step_id}/", []
        try:
            inner = self.case_steps
            self._walk(data, steps, set(range(len(steps))), False, [], f"{self.number}.")
        finally:
            self.nest.pop()
            self.walked = walked
            self.case_steps, self.rounds, self.debug, self.prefix, self.number = before
            self.inner, self.runtime.healing, self.on_screen = inner, None, False
        if any(step["status"] == "CANCELLED" for step in inner):
            raise Cancelled("Execution stopped.")
        if broken := next((step for step in inner if step["status"] in {"FAIL", "ERROR"}), None):
            raise SharedFailure(broken)
        return len(inner)

    def _awaits(self, definition):
        try:
            return {"awaits": awaited(definition, is_image(definition.get("target"))), "limit": patience(definition, self._patience(definition))}
        except Exception:
            return {}

    def _patience(self, definition):
        own = definition.get("timeout") or None
        if not self.case_timeout:
            return own
        left = self.case_timeout - elapsed(self.case_started) + self.control.pause_duration - self.pause_at_case_start
        return min(float(own or (IMAGE_TIMEOUT if is_image(definition.get("target")) else self.runtime.timeout)), max(SHORTEST, left))

    def _step(self, definition, ordinal, *, debug=False):
        runtime = self.runtime
        runtime.healing = runtime.renamed = None
        runtime.spared = ""
        action = definition.get("action", "")
        self.on_screen = self._on_screen(definition)
        description, self.step_output = self._spoken(definition), None
        if self.rounds:
            description += tr(" ({}. tur)", " / ".join(map(str, self.rounds)))
        self.step_id, self.number = definition.get("id"), ordinal
        result = {"id": f"{self.prefix}{definition['id']}" if self.prefix and definition.get("id") else definition.get("id"), "index": ordinal, "description": description,
                  "group": definition.get("group"), "action": action, "target": definition.get("target", ""),
                  "expected": definition.get("expected"), "started": timestamp(), "retries": []}
        result.update(self._setting(definition))
        if self.rounds:
            result["rounds"] = list(self.rounds)
        halted = debug and definition.get("breakpoint", False)
        if halted:
            self.control.checkpoint(breakpoint=definition.get("id") or True)
        start = time.monotonic()
        if not definition.get("enabled", True) or action == "comment":
            result["status"] = "SKIP"
            self._step_result(result, start)
            return "SKIP"
        if action == "web.open":
            self.gone = False
        elif self.gone and pointless(self.project, definition, self.walked):
            result.update(status="SKIP", message=tr("Tarayıcı kapandığı için atlandı."))
            self._step_result(result, start)
            return "SKIP"
        if self.film:
            result.update(self._on_film(definition, ordinal, description))
        self._event({"type": "step_start", **result, **self._awaits(definition)})
        note = ""
        try:
            self.control.checkpoint(boundary=debug and not halted)
            self.checkpoint()
            specification = ACTIONS.get(action)
            if specification is None:
                raise ProjectError(f"Unknown action: {action}")
            retries = int(self.retry_override if self.retry_override is not None else definition.get("retries", 0))
            if not 0 <= retries <= 20:
                raise ProjectError("Retry count must be between 0 and 20.")
            if not specification.retryable and not definition.get("retry_unsafe", False):
                retries = 0
            before = dict(runtime.variables)
            runtime.variables.update(_dict(definition.get("variables", {}), "Step variables"))
            capture = definition.get("store")
            output, conditional = None, is_condition(definition)
            runtime.picture_place = self.project.path(self._shot_place(ordinal)) if action in PICTURES else None
            try:
                for attempt in range(retries + 1):
                    try:
                        given = action, definition.get("target", ""), definition.get("params")
                        if conditional:
                            result["met"], output, why = runtime.meets(*given, definition.get("timeout"))
                        else:
                            output = runtime.action(*given, self._patience(definition))
                        self.checkpoint()
                        break
                    except (Cancelled, KeyboardInterrupt):
                        raise
                    except Exception as exc:
                        if attempt == retries:
                            raise
                        result["retries"].append({"attempt": attempt + 1, "message": str(exc)})
                        self.checkpoint()
                if action == "runtime.set" and result.get("met") is not False:
                    variable = runtime.expand(definition["params"]["name"])
                    before[variable] = runtime.variables[variable]
            finally:
                runtime.variables = dict(runtime.variables) if action == SHARED else before
                runtime.picture_place = None
            if capture and result.get("met") is not False:
                runtime.keep(capture, output)
            if conditional:
                self.step_output = result["met"]
                if definition.get("option"):
                    result.update({"status": "PASS", "actual": output} if result.pop("met") else {"status": "SKIP", "message": NOT_NOW, **({"why": why} if why else {})})
                else:
                    result.update(status="PASS", actual=tr("Koşul sağlandı") if result["met"] else tr("Koşul sağlanmadı"), **({"why": why} if why else {}))
            elif finding(output) is not output:
                result.update(expected=output["expected"], actual=output["actual"],
                              status="PASS" if output["passed"] else "FAIL")
                if result["status"] == "FAIL":
                    note = output.get("note", "")
                    result.update(screenshot=self._screenshot(ordinal), **({"message": note} if note else {}))
            else:
                self.step_output = output
                result.update(status="PASS", actual=self._decision(action, output) if is_header(definition) or action == SHARED else output)
            if action in PICTURES:
                result.update(ask=runtime.redact(runtime.asked), screenshot=self._shot_place(ordinal))
            elif result["status"] == "PASS" and (shot := self._screenshot(ordinal, passed=True)):
                result["screenshot"] = shot
            if pause := self.options.get("pause"):
                runtime.wait(pause)
        except SharedFailure as exc:
            result.update({key: exc.step[key] for key in CARRIED if key in exc.step}, message=str(exc),
                          inside=exc.step.get("inside") or f"{exc.step['index']}  {exc.step['description']}")
        except AssertionFailure as exc:
            note = exc.note
            result.update(status="FAIL", expected=exc.expected, actual=exc.actual, message=str(exc),
                          screenshot=self._screenshot(ordinal))
        except Finished:
            raise
        except Cancelled as exc:
            result.update(status="CANCELLED", message=str(exc))
        except Exception as exc:
            result.update(status="ERROR", message=named(exc),
                          screenshot=self._screenshot(ordinal))
        if result["status"] == "FAIL" and not note and (told := unmet(action, result.get("expected"), result.get("actual"), result["target"])):
            result["message"] = told
        if result["status"] in {"FAIL", "ERROR"} and not self.gone and self._closed(definition):
            result.update(status="ERROR", message=named(Frozen() if runtime.froze else BrowserGone()))
        if result["status"] in {"FAIL", "ERROR"} and "inside" not in result:
            with self._looking():
                self._investigate(definition, result)
            if wanted := self._wanted(definition, ordinal):
                result["wanted"] = wanted
        elif runtime.healing and result["status"] == "PASS":
            result["healed"] = runtime.healing
        if runtime.spared and result["status"] in {"PASS", "FAIL", "ERROR"}:
            result["spare"] = runtime.spared
        if runtime.renamed:
            result["renamed"] = list(runtime.renamed)
        if action in CLICK_ACTIONS and result["status"] == "PASS":
            self.last_click = ordinal
        self._step_result(result, start)
        return result["status"]

    def _closed(self, definition):
        web = self.runtime._engines.get("web")
        if not web or not needs_browser(self.project, definition, self.walked) or not web.vanished():
            return False
        web.disconnect()
        self.gone = True
        return True

    def _setting(self, definition):
        runtime, found = self.runtime, {"stamp": stamp(definition)}
        runtime.healing = None
        try:
            if "web" in runtime._engines and runtime.web.page and not runtime.web.page.is_closed():
                found["page"] = plain(runtime.web.page.url)
            if self.on_screen:
                screen = runtime.vision.monitors()[0]
                found["screen"] = [screen.width, screen.height]
        except Exception:
            return found
        return found

    def _investigate(self, definition, result):
        runtime, page = self.runtime, None
        try:
            web = runtime.web if "web" in runtime._engines else None
            if web and web.page and not web.page.is_closed() and not self.on_screen:
                page = web.trail.snapshot(web, wanted_texts((web.sought or ((), None))[0]) if str(definition.get("action")).startswith(("object.", "assert.", "flow.")) else ())
                result["evidence"] = page
            former = self.history.last_pass(self.case_id, result["id"], result.get("rounds"), self.report["cases"] if self.report else ())
            missing = page and web.sought and (lost(result) or MISSING.search(str(result.get("message") or "")))
            if missing:
                page["object"] = object_state(web, web.sought[0])
                if self._may_come(page, former):
                    page["late"] = self._late(web, definition)
            result["diagnosis"] = diagnose(definition, runtime.redact(result), former, page, self.last_click)
            if missing and (result["diagnosis"]["source"] in REPAIRABLE or not former and not page.get("login")) and not page["object"] and not page.get("late") and (offers := similar(web, web.sought[0])):
                result["repairs"] = offers
                if not former and result["diagnosis"]["source"] == "page" and offers[0]["score"] >= CLOSE:
                    result["diagnosis"] = misnamed(page["wanted"], offers[0]["name"])
        except Exception as exc:
            runtime.log(f"Diagnosis unavailable: {exc}")

    @staticmethod
    def _may_come(page, former):
        here = page.get("status") or 200
        return not page["object"] and here < 400 and not page.get("gate") and (not (former or {}).get("page") or address(former["page"]) == address(page["url"]))

    def _late(self, web, definition):
        started = time.monotonic()
        while (passed := time.monotonic() - started) < GRACE:
            self.runtime.checkpoint()
            if (object_state(web, web.sought[0]) or {}).get("visible"):
                return math.ceil(float(definition.get("timeout") or self.runtime.timeout) + passed) + 3
            web.active().wait_for_timeout(200)
        return 0

    @staticmethod
    def _decision(action, output):
        if action == SHARED:
            return tr("{} adım", output)
        if action in LOOPS:
            return tr("{} tur", len(output))
        if action == FIRST:
            return tr("{} alternatif", len(output))
        return tr("Koşul sağlanmadığı için çalıştı")

    @contextmanager
    def _python_step(self, description):
        ordinal, self.on_screen = len(self.case_steps) + len(self.open_steps) + 1, False
        result = {"id": new_id(), "index": ordinal, "description": description, "started": timestamp(),
                  "action": "python", "status": "PASS", **({"level": len(self.open_steps)} if self.open_steps else {})}
        self.open_steps.append(ordinal)
        if self.film:
            result.update(self._on_film(result, ordinal, description))
        start = time.monotonic()
        self._event({"type": "step_start", **result})
        before, telling, self.runtime.telling = len(self.runtime.soft_failures), self.runtime.telling, True
        try:
            self.control.checkpoint(boundary=self.debug)
            self.checkpoint()
            yield
            self.checkpoint()
            if len(self.runtime.soft_failures) > before:
                failure = self.runtime.soft_failures[-1]
                result.update(status="FAIL", expected=failure.expected, actual=failure.actual,
                              message=str(failure), screenshot=self._screenshot(ordinal))
        except AssertionFailure as exc:
            result.update(status="FAIL", expected=exc.expected, actual=exc.actual, message=str(exc),
                          screenshot=self._screenshot(ordinal))
            raise
        except Cancelled as exc:
            result.update(status="CANCELLED", message=str(exc))
            raise
        except SystemExit as exc:
            if exc.code:
                result.update(status="ERROR", message=ended(exc.code), screenshot=self._screenshot(ordinal))
            raise
        except Exception as exc:
            result.update(status="ERROR", message=named(exc), screenshot=self._screenshot(ordinal))
            raise
        finally:
            self.runtime.telling = telling
            self.open_steps.pop()
            self._step_result(result, start)

    def _script(self, script):
        first = len(self.case_steps)
        try:
            self._script_steps(script)
        finally:
            self.case_steps[first:] = sorted(self.case_steps[first:], key=lambda step: step["index"])

    def _script_steps(self, script):
        broken = None
        try:
            runpy.run_path(str(script), script_globals(self.runtime), "__main__")
        except (Exception, SystemExit) as exc:
            leaving = isinstance(exc, SystemExit)
            if isinstance(exc, Finished) or not (leaving and not exc.code) and self.case_steps and self.case_steps[-1]["status"] in {"FAIL", "ERROR", "CANCELLED"}:
                raise
            broken = exc if not leaving else AutomationError(ended(exc.code)) if exc.code else None
        if broken or not self.case_steps or self.runtime.soft_failures and all(step["status"] == "PASS" for step in self.case_steps):
            with self._python_step(script.name):
                if broken:
                    raise broken

    def _hook(self, reference):
        if not reference:
            return
        if isinstance(reference, str):
            self.runtime.library(reference)
        elif isinstance(reference, list):
            steps, first, walked, rounds = settled(reference), len(self.case_steps), self.walked, self.rounds
            try:
                self._walk({"failure_policy": "stop"}, steps, set(range(len(steps))), False, [], offset=first)
            finally:
                self.walked, self.rounds = walked, rounds
            statuses = {step["status"] for step in self.case_steps[first:]}
            if "CANCELLED" in statuses:
                raise Cancelled("Execution stopped.")
            if statuses & {"FAIL", "ERROR"}:
                raise StepError("A setup or teardown step failed.")
        else:
            raise ProjectError("Setup and teardown expect a library function or a step list.")

    def _attempts(self, suite, case, *arguments):
        profile, tried = merged(suite.get("run"), case.get("run")), []
        if self.until_empty:
            profile = {key: value for key, value in profile.items() if key not in {"keep", "retry"}}
        self.options = {**self.usual_options, **{key: profile[key] for key in ("pause", "on_failure") if key in profile}}
        self.runtime.use_profile(profile, self.hidden(profile))
        if not self.runtime.headless:
            self.lease.acquire()
        while True:
            result = self._case(case, *arguments, attempt=len(tried) + 1)
            if tried:
                result["tried"] = tried
            if result["status"] != "ERROR" or len(tried) >= profile.get("retry", 0) or self.control.stopped or self.control.finished:
                return result
            tried = [*tried, result["message"]]
            self._event({"type": "log", "level": "WARNING", "message": tr("“{}” yarım kaldı, baştan deneniyor: {}", case["name"], explain(result["message"]))})

    def _walk(self, case, steps, active, partial, waiting, prefix="", offset=0):
        if lost := sorted(index for index in orphans(steps) & active if steps[index].get("enabled", True)):
            raise ProjectError(tr("{}. adımdaki “Değilse (Else)” bir koşulun hemen altında olmalı.", lost[0] + 1))
        walk, reply, bound, covered = Walk(steps, active), None, {}, {}
        self.walked = steps
        visits, self.rounds = walk.visits(), walk.rounds
        while True:
            try:
                index, live = visits.send(reply)
            except StopIteration:
                return
            for name in bound.keys() - walk.bound.keys():
                self.runtime.variables.pop(name, None)
                if name in covered:
                    self.runtime.variables[name] = covered.pop(name)
            covered.update({name: self.runtime.variables[name] for name in walk.bound.keys() - bound.keys() if name in self.runtime.variables})
            bound = dict(walk.bound)
            self.runtime.variables.update(bound)
            definition, reply = steps[index], None
            if live and self.until_empty and not definition.get("action") and definition.get("enabled", True):
                self.unfilled = self.control.finished = definition.get("id") or True
                raise Finished("Execution finished.")
            status = self._step(walk.step(index) if live else {**definition, "enabled": False}, f"{prefix}{index + 1}" if prefix else offset + index + 1, debug=self.debug)
            if index in waiting:
                waiting.remove(index)
            if not live:
                continue
            failure = ""
            if status == "CANCELLED":
                return
            if status in {"FAIL", "ERROR"}:
                policy = definition.get("on_failure", case.get("failure_policy", self.options.get("on_failure", "stop")))
                failure = "continue" if policy == "continue" or (definition.get("params") or {}).get("soft", False) else "stop"
                if self.gone and not worth_going_on(self.project, steps, [steps[place] for place in sorted(active) if place > index]):
                    failure = "stop"
            if definition.get("finish") and not partial and failure != "stop" and (walk.phase != "option" or self.step_output):
                return
            reply = self.step_output, failure

    def hidden(self, profile):
        return self.headless or not self.until_empty and profile.get("background", self.usual_options.get("background", False))

    def _case(self, case, variables, row, row_index, selection, from_step, attempt=1):
        runtime = self.runtime
        runtime.soft_failures.clear()
        runtime.froze = False
        runtime.python_step, runtime.include = self._python_step, self._include
        self.nest, self.prefix, self.inner = [], "", None
        runtime.variables = {**variables, **_dict(case.get("parameters", {}), "Case parameters"),
                             **_dict(case.get("variables", {}), "Case variables"), **self.overrides}
        if row is not None:
            runtime.variables.update(data=row, data_index=row_index)
        runtime.secrets.update(value for key, item in runtime.variables.items()
                               if secret_name(key) for value in string_values(item) if value)
        started = time.monotonic()
        self.case_started, self.case_timeout = started, float(case.get("timeout") or 0)
        self.pause_at_case_start = self.control.pause_duration
        self.case_steps, self.rounds, self.case_id, self.last_click, self.gone = [], [], case["id"], None, False
        result = {"id": case["id"], "case_id": case.get("case_id") or case["id"], "name": case["name"],
                  "data_index": row_index if row is not None else None, "started": timestamp(),
                  "status": "SKIP", "steps": self.case_steps}
        self.case_result = result
        waiting = []
        result["size"] = self.case_size = size = len(case.get("steps") or ()) if case.get("mode", "steps") == "steps" else 0
        self._event({"type": "case_start", "id": case["id"], "name": case["name"], "attempt": attempt, "order": self.order, "total": self.total, "size": size})
        try:
            self.checkpoint()
            runtime.audible, places = listening(self.project, case)
            self._start_film()
            for place in places:
                runtime.listen(place)
            self._hook(case.get("setup"))
            mode = case.get("mode", "steps")
            if mode == "python":
                if selection or from_step is not None:
                    raise ProjectError("Partial step execution requires structured step mode.")
                script = self.project.path(case["script"])
                root = str(self.project.path("libraries"))
                if runtime.filming:
                    import_module("cv2")
                sys.path.insert(0, root)
                try:
                    self._script(script)
                finally:
                    sys.path.remove(root)
            elif mode == "steps":
                steps = settled(case.get("steps", []))
                active = running(steps, selection or (), from_step)
                waiting = sorted(active)
                self._walk(case, steps, active, bool(selection), waiting)
            else:
                raise ProjectError(f"Invalid test case mode: {mode}")
            runtime.finish()
        except Finished:
            pass
        except Cancelled as exc:
            result.update(status="CANCELLED", message=str(exc))
        except AssertionFailure as exc:
            result.update(status="FAIL", message=str(exc))
        except SystemExit as exc:
            if exc.code:
                result.update(status="ERROR", message=ended(exc.code))
        except Exception as exc:
            result.update(status="ERROR", message=named(exc))
        finally:
            self.case_timeout = None
            if not self.control.stopped:
                try:
                    self._hook(case.get("teardown"))
                except Exception as exc:
                    result.update(status="ERROR", message=f"Teardown: {exc}")
            result["status"] = _status([result, *self.case_steps])
            if result["status"] == "SKIP" and runtime.soft_failures:
                result["status"] = "FAIL"
            if result["status"] == "PASS" and not selection and from_step is None and unchecked(self.project, case):
                result["unchecked"] = True
            if "message" not in result:
                result["message"] = next((step["message"] for step in self.case_steps
                                          if step.get("message") and step["status"] in {"FAIL", "ERROR"}), "")
            result["remaining"] = [{"id": case["steps"][index].get("id"), "index": index + 1, "status": "NOT_RUN",
                                    "description": self._spoken(case["steps"][index])} for index in waiting]
            result.update(ended=timestamp(), duration=elapsed(started))
            result.update(self._end_film(result["status"]))
            runtime.close()
            self.case_started = self.case_result = None
        return {**runtime.redact({**result, "steps": [], "remaining": []}), "steps": thinned(self.case_steps),
                "remaining": [{**step, "description": runtime.redact(step["description"])} for step in result["remaining"]]}

    def _rows(self, case):
        if "problem" in case:
            return [(None, None, case["problem"])]
        if not case.get("data"):
            return [(0, None, "")]
        try:
            rows = load_rows(self.project, case["data"])
        except (OSError, ValueError) as exc:
            return [(None, None, str(exc))]
        return [(index, reachable(row), "") for index, row in enumerate(rows)] or [(None, None, tr("Veri dosyasında satır yok: {}", case["data"]))]

    def _unready(self, case, message):
        self._event({"type": "case_start", "id": case["id"], "name": case["name"], "attempt": 1, "order": self.order, "total": self.total, "size": 0})
        return {"id": case["id"], "case_id": case.get("case_id") or case["id"], "name": case["name"], "data_index": None, "started": timestamp(), "ended": timestamp(),
                "status": "ERROR", "duration": 0, "message": message, "steps": [], "remaining": []}

    def run(self, *, cases=(), suite_key=None, selection=(), from_step=None, repeat=1, every=False):
        if suite_key and cases:
            raise ProjectError("Choose a suite or case selection.")
        started = self.began = time.monotonic()
        suite = {"name": tr("Tüm testler"), "cases": self.project.every_test()} if every else self.project.lookup("test_suites", suite_key)[1] if suite_key else {}
        shared = {key for path, data in self.project.catalog("shared_steps") for key in (path, data["id"])}
        selected = _suite_cases(self.project, suite) if suite else [
            (self.project.lookup if len(cases) == 1 else partial(_found, self.project))("shared_steps" if case in shared else "test_cases", case) for case in cases]
        if not selected:
            raise ProjectError("No test cases are selected.")
        if (selection or from_step is not None) and len(selected) != 1:
            raise ProjectError("A partial run requires exactly one case.")
        if selection or from_step is not None:
            size = len(selected[0][1].get("steps", []))
            indices = list(selection) if from_step is None else [from_step]
            if any(not 0 <= index < size for index in indices):
                raise ProjectError("Step selection is out of range.")
            self._event({"type": "log", "level": "WARNING",
                         "message": "Partial run starts with fresh engines. Include prerequisite steps when needed."})
        environment, variables = self._variables(suite)
        self.report = {"id": self.run_id, "root": str(self.project.root), "project": self.project.name,
                       "suite": suite.get("name"), "environment": environment, "started": timestamp(), "cases": [],
                       **({"trial": int(repeat)} if int(repeat) > 1 else {}),
                       **({"partial": True} if selection or from_step is not None else {}),
                       **({"plan": plan} if (plan := os.environ.get("RPA_STUDIO_RUN_PLAN")) else {}),
                       **({"source": source} if (source := os.environ.get("RPA_STUDIO_RUN_SOURCE")) else {})}
        runtime = Runtime(self.project, headless=self.headless, checkpoint=self.checkpoint, emit=self._event)
        runtime.acquire_desktop = self.lease.acquire
        runtime.halted, runtime.resting = lambda: self.control.stopped, lambda: self.control.paused
        self.runtime = runtime
        problem = ""
        repetitions = int(suite.get("repeat", 1)) * int(repeat)
        if not 1 <= repetitions <= 1000:
            raise ProjectError("Repeat count must be between 1 and 1000.")
        self._event({"type": "state", "state": "RUNNING", "run_id": self.run_id})
        try:
            runtime.use_profile(merged(suite.get("run")), self.hidden(merged(suite.get("run"))))
            if not runtime.headless and any(not self.hidden(merged(suite.get("run"), case.get("run"))) for _, case in selected):
                self.lease.acquire()
            with runtime.activate():
                self.case_steps = []
                runtime.variables = variables.copy()
                try:
                    self._hook(suite.get("setup"))
                    variables = {**variables, **runtime.variables}
                    queue = [(case, *found) for _, case in selected for found in self._rows(case)] * repetitions
                    self.total = len(queue)
                    for self.order, (case, row_index, row, missing) in enumerate(queue, 1):
                        if self.control.stopped:
                            break
                        runtime.more = self.order < self.total
                        result = self._unready(case, runtime.redact(missing)) if missing else self._attempts(suite, case, variables, row, row_index, selection, from_step)
                        self.report["cases"].append(result)
                        self._event({"type": "case_end", **result})
                        self._draft()
                        if self.control.finished or result["status"] == "CANCELLED" or (
                                suite.get("stop_on_failure") and result["status"] in {"FAIL", "ERROR"}):
                            break
                except Cancelled:
                    self.control.stopped = True
                except (Exception, SystemExit) as exc:
                    problem = self._broke(suite, exc)
                if suite.get("teardown") and not self.control.stopped:
                    self.case_steps = []
                    runtime.variables = variables.copy()
                    self._hook(suite["teardown"])
        except Cancelled:
            self.control.stopped = True
        except (Exception, SystemExit) as exc:
            problem = self._broke(suite, exc)
        finally:
            self.lease.close()
        if self.overdue:
            problem = self._broke(suite, AutomationError(self.overdue))
        status = "ERROR" if self.overdue else "CANCELLED" if self.control.stopped else _status(self.report["cases"])
        if self.unfilled:
            self.report["partial"] = True
        self.report.update(status=status, duration=elapsed(started), ended=timestamp())
        location = save_report(self.output, self.report)
        self.emit({"type": "finished", "status": status, "report": str(location),
                   "cases": len(self.report["cases"]), "duration": self.report["duration"],
                   **({"message": problem} if problem else {}), **({"empty": self.unfilled} if self.unfilled else {})})
        return self.report, location

    def expire(self, seconds):
        self.overdue = tr("Koşu {} dakikalık toplam süre sınırına ulaştığı için durduruldu.", round(seconds / 60) or 1)
        self.control.command("stop")

    def _broke(self, suite, error):
        problem = self.runtime.redact(f"{type(error).__name__}: {error}")
        self.report["cases"].append({"id": "", "case_id": "", "name": suite.get("name") or "Execution",
                                     "status": "ERROR", "duration": 0, "message": problem, "steps": thinned(self.case_steps or [])})
        return problem
