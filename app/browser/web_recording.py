"""Turn captured browser events into independently editable replay steps."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from app.projects.project import new_step
from automation.passwords import UNSET
from automation.steps import CONDITIONS, LOOPS, OTHERWISE, bounded_wait, idle, is_condition, is_header, level_of, loop_name, reach_of, tidied
from app.language import tr

CLICKS = {"click": "object.click", "contextmenu": "object.right_click", "dblclick": "object.double_click"}
TEXT_EVENTS = {"input", "change"}
SENSITIVE_VALUE = UNSET
CLOCK_GROUP = 1800
PAGE_ACTIONS = {"web.navigate", "web.recorded_page"}
CAUSED_WITHIN = 8000
CLOSED_WITHIN = 2000
POPUP_WITHIN = 3000
STILL = .5
CAUSES = {"click", "dblclick", "keydown", "change", "input"}


@dataclass
class BrowserRecording:
    browser: str = "chrome"
    url: str = ""
    started: int = 0
    initial_tab: int = 0
    events: list = field(default_factory=list)
    continued: bool = False
    tabs: dict | None = None
    tab: int = 0
    last_url: str = ""
    final_tabs: dict | None = None
    final_tab: int = 0
    closed: bool = False

    @staticmethod
    def drop_tab(tab_map, index):
        gone = tab_map.pop(index)
        for key, place in tab_map.items():
            tab_map[key] = place - (place > gone)

    def without_closing(self):
        while self.events and self.events[-1].get("type") == "tab_closed":
            self.events.pop()
        self.closed = True

    def append(self, events):
        self.events.extend(events)

    def steps(self):
        if not self.url:
            return []
        output = [] if self.continued else [
            new_step("web.open", params={"browser": self.browser}),
            new_step("web.navigate", params={"url": self.url}),
        ]
        titles = {entry["page_url"]: entry["page_title"] for entry in self.events if entry.get("page_url") and entry.get("page_title")}
        tab_map = dict(self.tabs or {self.initial_tab: self.tab})
        known_tabs = max(tab_map.values()) + 1
        if self.initial_tab not in tab_map:
            tab_map[self.initial_tab] = known_tabs
            known_tabs += 1
        active = tab_map[self.initial_tab]
        if self.continued and self.events:
            if active != self.tab:
                output.append(new_step("web.recorded_page", params={"index": active, "url": self.url}))
            elif self.url != self.last_url:
                output.append(new_step("web.navigate", params={"url": self.url}))
        last = self.started
        groups = []
        for entry in sorted(self.events, key=lambda item: item.get("time") or self.started):
            kind = entry.get("type")
            prior = groups[-1] if groups else None
            when = entry.get("time") or self.started
            input_value = kind in TEXT_EVENTS and not entry.get("selectedValues") and entry.get("kind") not in {
                "checkbox", "radio", "select-one", "select-multiple"
            }
            previous_value = prior and prior.get("_text")
            if input_value and previous_value and prior.get("token") == entry.get("token") and when - prior["_last"] <= CLOCK_GROUP:
                if kind == "change" and prior.get("value") == entry.get("value") and not entry.get("sensitive"):
                    continue
                groups[-1] = {**{key: prior[key] for key in ("reach",) if key in prior}, **entry, "_text":True, "_first":prior["_first"], "_last":when}
            elif kind == "dblclick" and prior and prior.get("type") == "click" and prior.get("token") == entry.get("token"):
                previous = groups[-2] if len(groups) >= 2 else None
                if previous and previous.get("type") == "click" and previous.get("token") == entry.get("token"):
                    groups.pop()
                    prior = previous
                groups[-1] = {**{key: prior[key] for key in ("reach",) if key in prior}, **entry, "_first":prior["_first"], "_last":when}
            else:
                groups.append({**entry, "_text":input_value, "_first":when, "_last":when})

        cause = None
        for entry in groups:
            kind = entry["type"]
            index = entry.get("index", self.initial_tab)
            if kind == "tab_closed" and index not in tab_map:
                continue
            if index not in tab_map:
                tab_map[index] = known_tabs
                known_tabs += 1
            tab = tab_map[index]
            target = {}
            params = {}
            if kind in {"tab", "navigation"}:
                if not entry.get("url"):
                    continue
                operation = "web.recorded_page"
                params = {"index": tab, "url": entry["url"]}
                if kind == "navigation" and cause and cause[0] == index and entry["_first"] - cause[1] <= CAUSED_WITHIN:
                    params["follow"] = True
                    cause = index, entry["_first"]
                elif kind == "tab" and cause and tab and entry["_first"] - cause[1] <= POPUP_WITHIN:
                    params["follow"] = True
                    cause = index, entry["_first"]
                else:
                    cause = None
            elif kind == "window":
                operation, params = "web.window", {"state": entry["state"]}
            elif kind == "zoom":
                operation, params = "web.zoom", {"percent": entry["percent"]}
            elif kind == "tab_closed":
                operation, params = "web.tab", {"operation": "close"}
                if cause and entry["_first"] - cause[1] <= CLOSED_WITHIN:
                    self.drop_tab(tab_map, index)
                    known_tabs -= 1
                    active = None if active == tab else active - (active is not None and active > tab)
                    continue
            elif kind == "scroll_page":
                operation = "web.scroll_to"
                params = {"point": entry["point"]}
            elif kind == "unresolved" or not entry.get("locators"):
                if kind in {"click", "contextmenu", "dblclick", "change", "input", "keydown", "drag_by", "upload", "unresolved"}:
                    operation = "comment"
                    params = {}
                else:
                    continue
            else:
                locators = entry["locators"]
                target = {"engine":"web","locator":copy.deepcopy(locators[0]),
                          "alternatives":copy.deepcopy(locators[1:]), **{key: copy.deepcopy(entry[key]) for key in ("place", "reach") if entry.get(key)}}
                if kind in TEXT_EVENTS:
                    if "selectedValues" in entry:
                        value = entry["selectedValues"]
                        operation = "object.select"
                        params = {"value":value, "by":"value"}
                    elif entry.get("kind") in {"checkbox", "radio"}:
                        operation = "object.check" if entry.get("checked") else "object.uncheck"
                    else:
                        operation = "object.write"
                        params = {"value": SENSITIVE_VALUE if entry.get("sensitive") else
                                  (entry.get("value") if entry.get("value") is not None else "")}
                elif kind == "keydown":
                    operation, params = "object.press", {"value":entry.get("pressed", "")}
                elif kind == "upload":
                    operation, params = "object.upload", {"value":"${upload_file}"}
                elif kind == "drag_by":
                    operation, params = "object.drag_by", {"x":entry["x"], "y":entry["y"]}
                elif kind == "scroll_element":
                    operation, params = "object.scroll_element_to", {"point":entry["point"]}
                else:
                    operation = CLICKS.get(kind)
                    if not operation:
                        continue
            if entry.get("at") and operation.startswith("object."):
                params["at"] = ", ".join(map(str, entry["at"]))
            if kind in CAUSES:
                cause = index, entry["_last"]
            delay = round(max(0, entry["_first"] - last) / 1000, 3)
            if delay >= STILL and output and output[-1]["action"].startswith("object.") and (
                    operation == "web.tab" or operation == "web.recorded_page" and not params.get("follow")):
                output.append(tidied({**new_step("runtime.wait", params={"seconds": delay}), "measured":delay}))
            last = max(last, entry["_last"])
            if operation not in {"web.recorded_page", "web.window"} and tab != active:
                output.append(new_step("web.recorded_page", params={"index":tab, "url":entry.get("page_url") or entry.get("url") or ""}))
                active = tab
            if operation == "web.recorded_page":
                active = tab
            step = new_step(operation, target, params)
            if entry.get("catalog_id"):
                step["catalog_id"] = entry["catalog_id"]
            if operation == "comment":
                step["description"] = tr("Benzersiz seçici bulunamadı · {}", entry.get("name") or entry.get("tag") or tr("Nesne"))
                step["missing"] = kind
            elif target and entry.get("name"):
                step["object_name"] = entry["name"]
            output.append(step)
            if kind == "tab_closed":
                self.drop_tab(tab_map, index)
                known_tabs -= 1
                active = None
        if self.closed and self.events:
            output.append(new_step("web.close"))
        for step in output:
            if step["action"] in PAGE_ACTIONS and (title := titles.get(step["params"].get("url"))):
                step["page_title"] = title
        self.final_tabs, self.final_tab = tab_map, active or 0
        return output


def repaired(step, entry, name):
    first, *others = copy.deepcopy(entry["locators"])
    fixed = {key: value for key, value in step.items() if key not in {"description", "missing"}}
    return {**fixed, "action": CLICKS.get(step.get("missing"), "object.click"), "params": {}, "catalog_id": entry["id"], "object_name": name,
            "target": {"engine": "web", "locator": first, "alternatives": others, **reach_of(entry)}}


def python_script(steps, catalog):
    aliases = {key: name.replace(".", "_") for key, name in catalog.aliases().items()}
    reserved = set(aliases.values()) | {"action"}
    variables = {}
    lines = ["from automation import action", ""]
    commands = []

    def variable(key, source, name):
        if key not in variables:
            from automation.inspection import ascii_key
            alias = aliases.get(key) or ascii_key(name, "nesne")
            if key not in aliases:
                base, count = alias, 2
                while alias in reserved:
                    alias = f"{base}_{count}"
                    count += 1
                reserved.add(alias)
            variables[key] = alias
            lines.append(f"{alias} = {source!r}")
        return variables[key]

    waiting, unused = 0, idle(steps)
    for index, step in enumerate(steps):
        level = level_of(step)
        if waiting > level:
            commands.append("    " * waiting + "pass")
            waiting = 0
        if not step.get("enabled", True) or index in unused:
            continue
        step = bounded_wait(steps, index)
        operation, params = step["action"], dict(step.get("params", {}))
        target = step.get("target") or ""
        if operation == "comment":
            commands.extend("    " * level + f"# {line}" for line in step.get("description", tr("Not")).splitlines())
            continue
        if isinstance(target, dict):
            argument = ", " + variable(step.get("catalog_id") or step["id"], {key: value for key, value in target.items() if key != "place"}, step.get("object_name"))
        else:
            argument = f", {target!r}" if target else ""
        if step.get("timeout") is not None:
            argument += f", timeout={step['timeout']!r}"
        if is_condition(step) and operation not in CONDITIONS:
            argument += ", condition=True"
        if operation == "runtime.wait":
            until = params.pop("until", None)
            params.pop("until_next", None)
            if isinstance(until, dict):
                owner = next(item for item in steps[index + 1:] if item.get("target") == until)
                until = variable(owner.get("catalog_id") or owner["id"], {key: value for key, value in until.items() if key != "place"}, owner.get("object_name"))
            elif until:
                until = repr(until)
            argument += f", until={until}" if until else ""
        call = f"action({operation!r}{argument}" + (f", **{params!r}" if params else "") + ")"
        call = f"if {call}:" if is_condition(step) else "else:" if operation == OTHERWISE else f"for {loop_name(operation, params)} in {call}:" if operation in LOOPS else call
        commands.append("    " * level + call)
        waiting = level + 1 if is_header(step) else 0
    if waiting:
        commands.append("    " * waiting + "pass")
    return "\n".join([*lines, "", *commands]) + "\n"
