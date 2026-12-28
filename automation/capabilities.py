COMMON = ("exists", "visible", "enabled", "bounds", "highlight", "wait_exists", "wait_visible",
          "wait_hidden")
WEB_TYPES = {
    "textbox": ("write", "append", "clear", "read_value", "press"),
    "searchbox": ("write", "append", "clear", "read_value", "press"),
    "password": ("write", "clear", "press"),
    "date": ("write", "read_value", "clear"),
    "file": ("upload",),
    "combobox": ("select", "options", "read_value", "press"),
    "listbox": ("select", "options", "read_value", "press"),
    "checkbox": ("check", "uncheck", "checked", "press"),
    "radio": ("check", "checked", "press"),
    "switch": ("checked", "press"),
    "slider": ("write", "read_value", "press"),
    "spinbutton": ("write", "read_value", "press"),
    "button": ("press",),
    "link": ("open_tab", "press", "read_attribute"),
    "tab": ("selected", "press"),
    "table": ("row_count", "cell", "click_row", "scroll"),
    "grid": ("row_count", "cell", "click_row", "scroll"),
    "list": ("scroll",),
    "tree": ("scroll", "press"),
    "menu": ("press",),
    "menuitem": ("press",),
    "option": ("selected",),
    "dialog": ("press",),
}
WINDOWS_TYPES = {
    "Edit": ("write", "append", "clear", "read_value", "press"),
    "ComboBox": ("select", "options", "read_value", "press"),
    "List": ("options", "select"),
    "ListItem": ("selected",),
    "CheckBox": ("check", "uncheck", "checked"),
    "RadioButton": ("selected",),
    "Slider": ("read_value", "press"),
    "Spinner": ("read_value", "press"),
    "TreeItem": ("selected", "press"),
    "TabItem": ("selected", "press"),
    "Button": ("press",),
    "Document": ("read_value", "press"),
}


VISION_ACTIONS = ("flow.if_visible", "object.click", "object.click_if_visible", "object.double_click", "object.right_click", "object.middle_click", "object.hover", "object.exists", "object.visible",
                  "object.wait_visible", "object.wait_hidden", "object.write", "object.drag", "object.read_text", "assert.text_contains", "assert.exists", "assert.not_exists", "assert.visible", "assert.hidden")


def operations(engine, entry):
    role, tag = entry.get("role", ""), entry.get("tag", "")
    if engine == "web":
        if role == "family":
            return "list_click", "list_count", "highlight"
        specific = WEB_TYPES.get(role, ())
        input_type = entry.get("attributes", {}).get("type", "")
        if tag in {"input", "textarea"} and not specific:
            specific = ("upload",) if input_type == "file" else ("write", "read_value", "clear", "press")
        if tag == "select":
            specific = WEB_TYPES["combobox"]
        elif role in {"combobox", "listbox"} and tag != "select":
            attributes = entry.get("attributes", {})
            if attributes.get("aria-controls") or attributes.get("aria-owns"):
                specific = ("select", "options", "read_value", "press")
            else:
                specific = ("press", "read_value") if tag == "input" else ("press", "read_attribute")
        if entry.get("attributes", {}).get("contenteditable") == "true" and not specific:
            specific = WEB_TYPES["textbox"]
        if entry.get("sensitive"):
            specific = tuple(operation for operation in specific if operation != "read_value")
        if tag in {"audio", "video"}:
            specific = ("media_play", "media_pause", "media_seek", "media_volume", "media_state", "media_signal")
        extra = ("download",) if "download" in entry.get("attributes", {}) else ()
        return tuple(dict.fromkeys((*specific, *extra, "click", "click_if_visible", "set_open", "double_click", "right_click", "middle_click", "hold", "hover",
                "focus", "read_text", "read_attribute", "read_css", "read_color", "scroll_into_view", "drag", "drag_by",
                "screenshot", "wait_detached", *COMMON)))
    specific = WINDOWS_TYPES.get(role or tag, ())
    if entry.get("sensitive"):
        specific = tuple(operation for operation in specific if operation != "read_value")
    return tuple(dict.fromkeys((*specific, "click", "click_if_visible", "double_click", "right_click", "middle_click", "hover", "focus",
                               "read_text", "screenshot", *COMMON)))


def object_actions(engine, entry):
    if engine == "vision":
        return list(VISION_ACTIONS)
    supported = operations(engine, entry)
    assertions = {
        "exists": ("exists", "not_exists"), "visible": ("visible", "hidden"), "enabled": ("enabled", "disabled"),
        "read_text": ("text", "text_contains"), "read_value": ("value", "value_contains"), "read_attribute": ("attribute",),
        "read_css": ("css",), "read_color": ("object_color",), "screenshot": ("object_image",), "checked": ("checked",), "selected": ("selected",),
        "row_count": ("table_rows",), "cell": ("table_cell",), "media_signal": ("web_audio",), "list_count": ("list", "list_colors", "list_same"),
    }
    return [*(() if entry.get("role") == "family" else ("flow.if_visible",)), *(f"object.{name}" for name in supported),
            *(f"assert.{check}" for name in supported for check in assertions.get(name, ()))]
