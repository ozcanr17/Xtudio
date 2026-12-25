"""Turn captured browser events into independently editable replay steps."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from app.project import new_step

TEXT_EVENTS = {"input", "change"}
SENSITIVE_VALUE = "${env:RPA_TEST_PASSWORD}"
CLOCK_GROUP = 1800


@dataclass
class BrowserRecording:
    browser: str = "chrome"
    url: str = ""
    started: int = 0
    initial_tab: int = 0
    events: list = field(default_factory=list)

    def append(self, events):
        self.events.extend(events)

    def steps(self):
        if not self.url:
            return []
        output = [
            new_step("web.open", params={"browser": self.browser}),
            new_step("web.navigate", params={"url": self.url}),
        ]
        tab_map = {self.initial_tab: 0}
        active = 0
        known_tabs = 1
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
                groups[-1] = {**entry, "_text":True, "_first":prior["_first"], "_last":when}
            elif kind == "dblclick" and prior and prior.get("type") == "click" and prior.get("token") == entry.get("token"):
                previous = groups[-2] if len(groups) >= 2 else None
                if previous and previous.get("type") == "click" and previous.get("token") == entry.get("token"):
                    groups.pop()
                    prior = previous
                groups[-1] = {**entry, "_first":prior["_first"], "_last":when}
            else:
                groups.append({**entry, "_text":input_value, "_first":when, "_last":when})

        for entry in groups:
            kind = entry["type"]
            index = entry.get("index", self.initial_tab)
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
                          "alternatives":copy.deepcopy(locators[1:])}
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
                    operation = {"click":"object.click", "contextmenu":"object.right_click",
                                 "dblclick":"object.double_click"}.get(kind)
                    if not operation:
                        continue
            delay = round(max(0, entry["_first"] - last) / 1000, 3)
            if delay >= .05:
                output.append(new_step("runtime.wait", params={"seconds":delay}))
            last = max(last, entry["_last"])
            if operation != "web.recorded_page" and tab != active:
                output.append(new_step("web.recorded_page", params={"index":tab, "url":entry.get("page_url") or ""}))
                active = tab
            if operation == "web.recorded_page":
                active = tab
            step = new_step(operation, target, params)
            if entry.get("catalog_id"):
                step["catalog_id"] = entry["catalog_id"]
            if operation == "comment":
                step["description"] = f'Benzersiz seçici bulunamadı · {entry.get("name") or entry.get("tag") or "Nesne"}'
            elif target and entry.get("name"):
                step["object_name"] = entry["name"]
            output.append(step)
        return output


def python_script(steps, catalog):
    aliases = {key: name.replace(".", "_") for key, name in catalog.aliases().items()}
    reserved = set(aliases.values()) | {"action"}
    variables = {}
    lines = ["from automation import action", ""]
    commands = []
    for step in steps:
        if not step.get("enabled", True):
            continue
        operation, params = step["action"], step.get("params", {})
        target = step.get("target") or ""
        if operation == "comment":
            commands.extend(f"# {line}" for line in step.get("description", "Not").splitlines())
            continue
        if isinstance(target, dict):
            key = step.get("catalog_id") or step["id"]
            if key not in variables:
                from automation.inspection import ascii_key
                alias = aliases.get(key) or ascii_key(step.get("object_name"), "nesne")
                if key not in aliases:
                    base, count = alias, 2
                    while alias in reserved:
                        alias = f"{base}_{count}"
                        count += 1
                    reserved.add(alias)
                variables[key] = alias
                lines.append(f"{alias} = {target!r}")
            argument = ", " + variables[key]
        else:
            argument = f", {target!r}" if target else ""
        if step.get("timeout") is not None:
            argument += f", timeout={step['timeout']!r}"
        commands.append(f"action({operation!r}{argument}" + (f", **{params!r}" if params else "") + ")")
    return "\n".join([*lines, "", *commands]) + "\n"
