"""Shared action definitions for the step editor, Python and execution engine."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    label: str
    target: str = ""
    params: tuple = ()
    retryable: bool = True


ACTIONS = {
    "web.open": Action("Open browser", params=("browser", "endpoint", "profile", "offline"), retryable=False),
    "web.close": Action("Close browser", retryable=False),
    "web.navigate": Action("Navigate", params=("url",), retryable=False),
    "web.recorded_page": Action("Open or switch to recorded page", params=("index", "url", "follow"), retryable=False),
    "web.scroll_to": Action("Scroll page to position", params=("point",), retryable=False),
    "web.tab": Action("Manage tabs", params=("operation", "index", "url", "match"), retryable=False),
    "web.history": Action("Browser history", params=("direction",), retryable=False),
    "web.viewport": Action("Set browser viewport", params=("width", "height")),
    "web.zoom": Action("Set page zoom", params=("percent",)),
    "web.window": Action("Set browser window state", params=("state",)),
    "web.press": Action("Press key on page", params=("keys",), retryable=False),
    "web.dialog": Action("Set dialog policy", params=("policy", "text")),
    "web.storage": Action("Browser storage", params=("area", "operation", "key", "value"), retryable=False),
    "web.screenshot": Action("Browser screenshot", params=("path", "full_page")),
    "web.url": Action("Read page URL"),
    "web.title": Action("Read page title"),
    "audio.signal": Action("Measure Windows audio", params=("process", "seconds", "threshold")),
    "audio.web_signal": Action("Measure web media audio", "object", ("seconds", "threshold")),
    "assert.audio": Action("Assert Windows audio", params=("process", "seconds", "threshold", "expected", "soft")),
    "assert.web_audio": Action("Assert web media audio", "object", ("seconds", "threshold", "expected", "soft")),
    "assert.color": Action("Assert visual color", params=("expected", "region", "tolerance", "minimum", "soft")),
    "vision.color": Action("Read visual color", params=("region",)),
    "vision.video_find": Action("Find image in video", "pattern", ("source", "region", "frames", "movement", "stride")),
    "windows.launch": Action("Launch application", params=("executable", "args"), retryable=False),
    "windows.window": Action("Manage window", "window", ("operation", "x", "y", "width", "height"), False),
    "windows.keyboard": Action("Send keyboard shortcut", params=("keys",), retryable=False),
    "windows.clipboard": Action("Read or write clipboard", params=("text",), retryable=False),
    "windows.mouse": Action("Physical mouse action", params=("operation", "x", "y"), retryable=False),
    "vision.find": Action("Find image", "pattern", ("region", "frames", "movement")),
    "vision.find_all": Action("Find all images", "pattern", ("region",)),
    "vision.screenshot": Action("Capture screenshot", params=("path", "region")),
    "vision.ocr": Action("Read OCR text", params=("region", "lang")),
    "vision.find_text": Action("Find OCR text", params=("value", "region", "lang")),
    "vision.click_text": Action("Click OCR text", params=("value", "operation", "region", "lang"), retryable=False),
    "vision.wait_text": Action("Wait for OCR text", params=("value", "region", "lang")),
    "vision.compare": Action("Compare images", params=("reference", "actual", "region")),
    "library.call": Action("Call library function", "function", ("args", "kwargs"), False),
    "runtime.set": Action("Set runtime variable", params=("name", "value")),
    "runtime.log": Action("Write log message", params=("message",)),
    "runtime.wait": Action("Wait", params=("seconds", "until_next", "until")),
    "assert.equal": Action("Assert equal", params=("expected", "actual", "soft")),
    "assert.range": Action("Assert numeric range", params=("minimum", "maximum", "actual", "soft")),
    "assert.url": Action("Assert URL", params=("expected", "soft")),
    "assert.url_contains": Action("Assert URL contains", params=("expected", "soft")),
    "assert.title_contains": Action("Assert page title contains", params=("expected", "soft")),
    "assert.page_text": Action("Assert page shows text", params=("expected", "soft")),
    "assert.page_text_absent": Action("Assert page does not show text", params=("expected", "soft")),
    "assert.title": Action("Assert page title", params=("expected", "soft")),
    "assert.window_exists": Action("Assert window exists", "window", ("soft",)),
    "assert.image": Action("Assert image exists", "pattern", ("region", "soft")),
    "assert.similarity": Action("Assert image similarity", "pattern", ("expected", "region", "soft")),
    "assert.ocr": Action("Assert OCR text", params=("expected", "region", "lang", "soft")),
    "assert.screenshot": Action("Assert screenshot", params=("expected", "reference", "actual", "region", "soft")),
    "assert.response": Action("Assert HTTP response status", params=("url", "expected", "soft")),
}
for name, label, parameters, retryable in (
    ("click", "Click", (), False), ("click_if_visible", "Click if visible", ("seconds",), False), ("double_click", "Double click", (), False),
    ("right_click", "Right click", (), False), ("open_tab", "Open in new tab", (), False), ("hover", "Hover", (), True),
    ("focus", "Focus", (), True), ("write", "Write", ("value",), False),
    ("append", "Append", ("value",), False), ("clear", "Clear", (), False),
    ("press", "Press key", ("value",), False), ("read_text", "Read text", (), True),
    ("read_value", "Read value", (), True), ("read_attribute", "Read attribute", ("value",), True),
    ("read_css", "Read CSS property", ("value",), True), ("bounds", "Read bounds", (), True),
    ("check", "Check", (), False), ("uncheck", "Uncheck", (), False),
    ("select", "Select option", ("value", "by"), False), ("options", "Read options", (), True),
    ("scroll", "Scroll", ("value",), False), ("scroll_into_view", "Scroll into view", (), True),
    ("scroll_element_to", "Scroll element to position", ("point",), False),
    ("drag", "Drag and drop", ("destination",), False), ("upload", "Upload file", ("value",), False),
    ("drag_by", "Move by offset", ("x", "y"), False),
    ("download", "Download file", ("value",), False), ("screenshot", "Capture element", ("value",), True),
    ("media_play", "Play media", (), False), ("media_pause", "Pause media", (), False),
    ("media_seek", "Seek media", ("seconds",), False), ("media_volume", "Set media volume", ("percent",), False),
    ("read_color", "Read color", ("value",), True), ("media_state", "Read media state", (), True), ("media_signal", "Measure media audio", ("seconds", "threshold"), True),
    ("exists", "Check existence", (), True), ("visible", "Check visibility", (), True),
    ("enabled", "Check enabled state", (), True), ("checked", "Check checked state", (), True),
    ("selected", "Check selected state", (), True), ("wait_exists", "Wait for element", (), True),
    ("wait_visible", "Wait for visibility", (), True), ("wait_hidden", "Wait for disappearance", (), True),
    ("wait_detached", "Wait for removal", (), True), ("highlight", "Highlight", (), True),
    ("row_count", "Read table row count", (), True), ("cell", "Read table cell", ("row", "column"), True),
):
    ACTIONS[f"object.{name}"] = Action(label, "object", parameters, retryable)

for name, label, parameters in (
    ("exists", "Assert exists", ()), ("not_exists", "Assert absent", ()),
    ("visible", "Assert visible", ()), ("hidden", "Assert hidden", ()),
    ("enabled", "Assert enabled", ()), ("disabled", "Assert disabled", ()),
    ("text", "Assert text", ("expected",)), ("text_contains", "Assert text contains", ("expected",)),
    ("value", "Assert value", ("expected",)), ("value_contains", "Assert value contains", ("expected",)),
    ("object_color", "Assert object color", ("expected", "value", "tolerance", "minimum")),
    ("object_image", "Assert object image", ("reference", "minimum")), ("attribute", "Assert attribute", ("value", "expected")),
    ("css", "Assert CSS property", ("value", "expected")),
    ("checked", "Assert checked", ("expected",)), ("selected", "Assert selected", ("expected",)),
    ("table_rows", "Assert table row count", ("expected",)),
    ("table_cell", "Assert table cell", ("row", "column", "expected")),
):
    ACTIONS[f"assert.{name}"] = Action(label, "object", (*parameters, "soft"))
