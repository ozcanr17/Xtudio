import ctypes
import json
import os
import queue
import tempfile
import threading
import time
from pathlib import Path

from app.browser.browser_targets import placement
from app.projects.project import Project
from automation import browser_host
from automation.actions import PICTURES
from automation.errors import BrowserGone, Cancelled, StepError
from automation.messages import explain
from automation.steps import Walk, is_condition, settled
from automation.survival import needs_browser
from automation.channel import incoming
from automation.inspection import WebInspector
from automation.runtime import Runtime
from automation.web import Web, beside
from app.language import tr


SESSION = {"quiet_prompts": True, "decline_cookie_notices": True}


class InspectorWorker:

    def __init__(self):
        self.web = None
        self.session = None
        self.native = None
        self.engine = "web"
        self.window = ""
        self.windows_seen = {}
        self.record_down = False
        self.replay_context = None
        self.replay_browser = None
        self.replay_runtime = None
        self.replay_storage = None
        self.scratch = None
        self.cancelled = threading.Event()

    def close_replay(self):
        if self.replay_runtime:
            self.replay_runtime.deafen()
        try:
            if self.replay_browser:
                self.replay_browser.close()
            elif self.replay_context:
                self.replay_context.close()
        finally:
            self.replay_browser = None
            self.replay_context = self.replay_runtime = None
            if self.replay_storage:
                self.replay_storage.cleanup()
                self.replay_storage = None

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled("Execution stopped.")

    def begin_replay(self, payload):
        ready = self.resume_replay(payload) or self.prepare_replay(payload)
        self.replay_runtime.include, self.nest = self.include, []
        self.replay_runtime.checkpoint = self.replay_runtime.web.checkpoint = self.check
        self.replay_runtime.halted = self.cancelled.is_set
        for place in payload.get("places", ()):
            self.replay_runtime.listen(place)
        return ready

    def resume_replay(self, payload):
        if not payload.get("partial"):
            return ""
        web = self.replay_runtime._engines.get("web") if self.replay_runtime else None
        if web and web.context and not web.vanished() and str(self.replay_runtime.project.root) == payload.get("project"):
            return tr("Hazır")
        return ""

    def prepare_replay(self, payload):
        self.close_replay()
        try:
            if payload.get("project"):
                project = Project(payload["project"])
            else:
                self.replay_storage = tempfile.TemporaryDirectory(prefix="rpa-web-draft-")
                project = Project.create(self.replay_storage.name, "Web draft")
            if payload.get("browserless"):
                self.replay_runtime = Runtime(project)
                return tr("Hazır")
            session = self.session_of(payload)
            if session.get("keep_open") and session.get("connect", "own") == "own":
                return self.replay_here(project, payload.get("browser") or "chrome", session)
            active = self.web.web if self.web else None
            headless = active.headless if active else os.environ.get("RPA_STUDIO_TEST_HEADLESS") == "1"
            if active and active.context and (active.attached or payload.get("partial") and not active.vanished()):
                active.config["highlight"], active.visiting = True, True
                self.replay_runtime = Runtime(project, web_session=active)
                return tr("Hazır")
            play = Web(headless=headless, timeout=6, config={"highlight": True, **session, "keep_open": "", "audible": payload.get("audible", False)})
            if not self.share_browser(active, play):
                if self.web:
                    self.web.close()
                self.replay_browser = play
                play.open(payload.get("browser") or "chrome")
            self.replay_runtime = Runtime(project, web_session=play)
            if payload.get("partial") and payload.get("start"):
                self.replay_runtime.action("web.navigate", "", {"url": payload["start"]})
        except Exception:
            self.close_replay()
            raise
        return tr("Hazır")

    @staticmethod
    def session_of(payload):
        session = {**SESSION, **payload.get("session", {})}
        return {**session, "keep_open": ""} if os.environ.get("RPA_STUDIO_TEST_HEADLESS") == "1" else session

    def replay_here(self, project, browser, session):
        inspector = self.inspector()
        if inspector.guest or not inspector.alive() or not inspector.web.kept:
            inspector.web.config = session
            inspector.open("", browser)
            self.session = None
        web = inspector.web
        web.start_over(clean=not session.get("kept_profile"))
        web.config["highlight"] = True
        self.replay_runtime = Runtime(project, web_session=web)
        return {"shared": True}

    def perform(self, step):
        given = step["action"], step.get("target", ""), step.get("params", {}), step.get("timeout")
        if step.get("condition"):
            return self.replay_runtime.meets(*given)
        return True, self.replay_runtime.action(*given), ""

    def include(self, key):
        runtime = self.replay_runtime
        _, data = runtime.project.lookup("shared_steps", str(key or ""))
        if data["id"] in self.nest:
            raise StepError(tr("“{}” adım seti kendini çağırıyor. İçindeki bu adımı sil.", data["name"]))
        steps = settled(data.get("steps", []))
        walk, reply, bound, broken = Walk(steps, set(range(len(steps)))), None, {}, None
        visits = walk.visits()
        self.nest.append(data["id"])
        try:
            while True:
                try:
                    index, live = visits.send(reply)
                except StopIteration:
                    break
                for name in bound.keys() - walk.bound.keys():
                    runtime.variables.pop(name, None)
                bound = dict(walk.bound)
                runtime.variables.update(bound)
                step, reply = walk.step(index), None
                if not live:
                    continue
                if step.get("action", "") in {"", "comment", "web.open"} or not step.get("enabled", True):
                    reply = is_condition(step), ""
                    continue
                self.check()
                try:
                    met, result, _ = self.perform(step)
                except Cancelled:
                    raise
                except Exception as exc:
                    broken = broken or (index, exc)
                    if step.get("on_failure") != "continue":
                        break
                    reply = None, "continue"
                    continue
                if step.get("store") and met:
                    runtime.keep(step["store"], result)
                reply = (met if step.get("condition") else result), ""
                if step.get("finish") and (not step.get("option") or met):
                    break
        finally:
            self.nest.pop()
        if broken:
            raise StepError(tr("“{}” adım setinin {}. adımı: {}", data["name"], broken[0] + 1, explain(broken[1]))) from broken[1]
        return len(steps)

    def shoot(self, payload):
        if payload.get("shot"):
            Path(payload["shot"]).parent.mkdir(parents=True, exist_ok=True)
            self.replay_runtime.shoot(Path(payload["shot"]), payload.get("shot_area") == "screen")

    def share_browser(self, active, play):
        if not (active and active.browser and active.browser.is_connected() and active.context.pages):
            return False
        from playwright.sync_api import Error as PlaywrightError

        place = placement(play.config)
        try:
            kept = {"storage_state": active.context.storage_state()} if play.config.get("kept_profile") else {}
            self.replay_context = active.browser.new_context(**kept, **play.context_options(place["dimensions"]))
        except PlaywrightError:
            return False
        play.context = self.replay_context
        play.prepare_context()
        play.processes = active.processes
        return True

    def run_action(self, payload):
        if payload.get("project"):
            project = Project(payload["project"])
        else:
            if self.scratch is None:
                self.scratch = tempfile.TemporaryDirectory(prefix="rpa-inspect-")
                Project.create(self.scratch.name, tr("Deneme"))
            project = Project(self.scratch.name)
        definition = {key: payload[key] for key in ("engine", "locator", "alternatives", "reach", "look") if key in payload}
        web = payload["engine"] == "web"
        runtime = Runtime(project, web_session=self.web.web if web and self.web else None)
        action, params, config = payload["action"], dict(payload["params"]), None
        if web:
            if self.web is None:
                raise ValueError(tr("Önce bir web sayfası aç."))
            self.web.web.page = self.web.page_for(payload.get("scope", {}), navigate=True, timeout=payload["timeout"])
            config = self.web.web.config
            before = config.get("highlight", False)
            config["highlight"] = action.startswith("object.") and action != "object.screenshot"
        else:
            runtime._engines["windows"] = self._windows()
        if action == "object.download":
            project.path(params["value"]).parent.mkdir(parents=True, exist_ok=True)
        try:
            result = runtime.action(action, definition, params, payload["timeout"])
        finally:
            if config is not None:
                config["highlight"] = before
        return runtime.redact(result)

    def read_info(self, payload):
        try:
            specs = [payload["locator"], *payload["alternatives"]]
            if payload["engine"] == "web":
                page = self.web.page_for(payload["scope"])
                web, active = self.web.web, self.web.web.page
                web.page = page
                try:
                    info = web.perform("info", specs, timeout=1.5, highlight=False)
                finally:
                    web.page = active
            else:
                native = self._windows()
                info = {"enabled": native.perform("enabled", specs, timeout=1), "text": native.perform("read_text", specs, timeout=1)}
        except Exception:
            return None
        return {"id": payload["id"], "info": info}

    def _windows(self):
        if self.native is None:
            from automation.windows import Windows
            self.native = Windows()
        return self.native

    def join(self, payload, lead):
        if not any(beside(url, payload["url"], lead.get("near")) for url in browser_host.open_pages(lead["folder"])):
            return ""
        self.session = None
        return self.inspector().join(lead["folder"], self.session_of(payload), payload["url"], lead.get("near"))

    def inspector(self):
        if self.web is None:
            self.web = WebInspector(Web(timeout=7, headless=os.environ.get("RPA_STUDIO_TEST_HEADLESS") == "1"), self.cancelled.is_set)
        return self.web

    def configure_scan(self, payload):
        self.web.scan_details = payload.get("details", True)
        self.web.scan_hidden = payload.get("include_hidden", False)
        self.web.scan_frames = payload.get("frames", True)
        self.web.scan_dialogs = payload.get("dialogs", True)
        self.web.scan_view = payload.get("view_only", False)

    def process(self, command, payload):
        if command == "shutdown":
            self.close_replay()
            if self.web:
                self.web.close(leave=True)
            if self.native:
                self.native.close()
            if self.scratch:
                self.scratch.cleanup()
                self.scratch = None
            return None
        if command == "web_open":
            self.close_replay()
            self.engine = "web"
            session, lead = [payload["browser"], payload.get("endpoint"), payload.get("session", {})], payload.get("lead") or {}
            if self.web and self.web.guest:
                self.web.close()
                self.session = None
            if lead.get("folder") and (joined := self.join(payload, lead)):
                return {"url": joined, "guest": True}
            if lead and not payload["url"]:
                if self.web and self.web.alive():
                    return self.web.foreground_page().url
                raise ValueError(tr("Bu adımın hangi sayfada olduğu bilinmiyor. Üstüne bir durak koyup testi oraya kadar çalıştır, sonra yeniden seç."))
            if payload.get("stay") and payload["url"] and session == self.session and self.web and self.web.alive():
                page = self.web.foreground_page()
                self.web.pause()
                self.web.web.page = page
                if not lead or not beside(page.url, payload["url"], lead.get("stay")):
                    self.web.web.navigate(payload["url"])
                return self.web._page_details(self.web.web.active())["page_url"] or self.web.web.active().url
            self.session = session
            self.inspector().web.config.update(self.session_of(payload))
            self.web.web.dialog_policy = self.web.web.config.get("dialogs", "dismiss")
            return self.web.open(payload["url"], payload["browser"], payload.get("endpoint"))
        if command == "replay_begin":
            return self.begin_replay(payload)
        if command == "replay_step":
            if self.replay_runtime is None:
                raise ValueError(tr("Önce taslağı başlat."))
            for name in payload.get("unbound", ()):
                self.replay_runtime.variables.pop(name, None)
            self.replay_runtime.variables.update(payload.get("bound", {}))
            try:
                self.replay_runtime.picture_place = Path(payload["shot"]) if payload.get("shot") and payload["action"] in PICTURES else None
                met, result, why = self.perform(payload)
            except Exception as exc:
                runtime = self.replay_runtime
                web = runtime._engines.get("web")
                if web and needs_browser(runtime.project, payload, [payload]) and (web.context is None or web.vanished()):
                    web.disconnect()
                    raise BrowserGone() from exc
                if payload.get("shots") != "never":
                    self.shoot(payload)
                raise
            if payload.get("store") and met:
                self.replay_runtime.keep(payload["store"], result)
            if payload.get("shots") == "all" and payload["action"] not in PICTURES:
                self.shoot(payload)
            return {"met": met, "why": why} if payload.get("condition") else self.replay_runtime.redact(result) if payload.get("store") else result
        if command == "replay_visible":
            return bool(self.replay_runtime and self.replay_runtime.visible_now(payload["target"]))
        if command == "web_leave":
            if self.web:
                self.close_replay()
                self.web.close(leave=True)
                self.session = None
            return None
        if command == "web_close":
            if self.web:
                self.web.guest, self.session = False, None
                self.web.close()
            return None
        if command == "alive":
            return self.web.alive() if self.web else 0
        if command == "windows":
            return self._windows().list_windows()
        if command == "scan":
            self.engine = payload["engine"]
            if self.engine == "web":
                if not self.web:
                    raise ValueError("Open a browser session first.")
                self.configure_scan(payload)
                try:
                    entries, problem = self.web.scan(), ""
                except Exception as exc:
                    if not self.web.sites:
                        raise
                    entries, problem = [], str(exc)
                return {"entries":entries, "total":self.web.scan_total, "sites":self.web.sites, "problem":problem}
            self.window = payload["window"]
            return self._windows().inspect(self.window)
        if command == "mode":
            self.engine = payload["engine"]
            mode = payload["mode"]
            events = []
            tab_index = 0
            if self.engine == "web":
                if not self.web:
                    if not mode:
                        return {"mode": "", "url": ""}
                    raise ValueError("Open a browser session first.")
                if mode:
                    if not self.web._pages():
                        return {"mode":"", "url":"", "closed":True, "events":[]}
                    self.configure_scan(payload)
                    self.web.mode(mode)
                elif self.web.web.context:
                    if self.web.active_mode in {"record", "collect"}:
                        events = self.web.poll(stopping=True)
                    self.web.pause()
                pages = self.web._pages()
                if pages:
                    tab_index = self.web.record_tabs.get(self.web.web.active(), 0) if mode == "record" else 0
                else:
                    return {"mode":"", "url":"", "closed":True, "events":events}
            else:
                self.window = payload["window"]
                self.windows_seen.clear()
                self.record_down = False
            return {"mode": mode, "url": self.web.web.active().url if mode == "record" and self.engine == "web" else "",
                    "index":tab_index, "time":round(time.time() * 1000), "events":events}
        if command == "poll":
            if payload["engine"] == "web":
                if not self.web:
                    return [{"type":"connection_closed"}]
                if self.web.active_mode == "live":
                    self.configure_scan(payload)
                events = self.web.poll()
                if not self.web._pages():
                    events.append({"type":"connection_closed"})
                    self.web.pause()
                return events
            if payload["mode"] == "record":
                down = bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
                capture = down and not self.record_down
                self.record_down = down
                if not capture:
                    return []
                entry = self._windows().pick(*payload["position"])
                if entry["window"] != self.window:
                    return []
                return [{"type": "click", **entry}]
            if payload["mode"] == "pick":
                entry = self._windows().pick(*payload["position"])
                return [{"type": "pick", **entry}]
            result = []
            for entry in self._windows().inspect(self.window):
                if entry["locators"]:
                    identity = json.dumps(entry["locators"][0], sort_keys=True)
                    state = (entry.get("visible"), entry.get("enabled"), entry.get("name"))
                    if self.windows_seen.get(identity) != state:
                        self.windows_seen[identity] = state
                        result.append({"type": "live", **entry})
            return result
        if command == "bulk_validate":
            outcomes = []
            for key, locator in payload["objects"]:
                target = self.web.web if payload["engine"] == "web" else self._windows()
                try:
                    outcomes.append({"key": key, **target.validate(locator)})
                except Exception as exc:
                    outcomes.append({"key": key, "status": str(exc).splitlines()[0]})
            return outcomes
        if command == "run":
            return self.run_action(payload)
        if command == "info":
            return self.read_info(payload)
        engine, operation, locator = payload["engine"], payload["operation"], payload["locator"]
        engine = self.web.web if engine == "web" else self._windows()
        if isinstance(engine, Web):
            engine.page = self.web.page_for(payload.get("scope", {}), navigate=True, timeout=payload.get("timeout"))
        if operation == "validate":
            return engine.validate(locator)
        if operation == "highlight" and isinstance(engine, Web):
            return engine.highlight(locator, alternatives=payload.get("alternatives", []),
                                    timeout=payload.get("timeout", 4))
        if operation in {"highlight", "screenshot"} and not isinstance(engine, Web):
            from automation.geometry import Region
            region = Region(*engine.perform("bounds", [locator], timeout=2))
            if operation == "highlight":
                return engine.highlight(region)
            from automation.vision import Vision
            vision = Vision(None)
            try:
                vision.screenshot(Path(payload["params"]["value"]), region)
                return payload["params"]["value"]
            finally:
                vision.close()
        specs = [locator, *payload.get("alternatives", [])]
        options = {"highlight": True} if isinstance(engine, Web) else {}
        result = engine.perform(operation, specs, timeout=payload.get("timeout", 4), **options, **payload["params"])
        return f"Screenshot saved ({len(result)} bytes)" if isinstance(result, bytes) else result


def read_lines(lines, cancelled):
    for line in incoming():
        if line.startswith('["cancel"'):
            cancelled.set()
        else:
            lines.put(line)
    lines.put(None)


def main():
    worker, lines = InspectorWorker(), queue.SimpleQueue()
    threading.Thread(target=read_lines, args=(lines, worker.cancelled), daemon=True).start()
    try:
        while (line := lines.get()) is not None:
            try:
                command, payload, *marking = json.loads(line)
                os.environ.update(*marking)
                if command == "shutdown":
                    return
                if command != "poll":
                    worker.cancelled.clear()
                reply = [command, worker.process(command, payload)]
            except Exception as exc:
                reply = ["error", f"{type(exc).__name__}: {exc}"]
            print(json.dumps(reply, ensure_ascii=True, default=str), flush=True)
    finally:
        worker.process("shutdown", None)


if __name__ == "__main__":
    main()
