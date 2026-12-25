# Automation API

The structured action catalog and Python entry points share a runtime. Use logical object names or stable IDs with `click`, `write`, and assertions. Import from `automation` in Python test scripts and libraries.

```python
from automation import *

with step("Apply configuration"):
    wait_visible("web.apply", timeout=8)
    click("web.apply", timeout=5)
    expect_text("web.status", "Active")

with step("Inspect camera frame"):
    hit = action("vision.video_find", "images.ready_mark",
                 source="resources/test_data/camera.avi", frames=3, movement=20)
    log(hit.confidence)
```

- Supported target forms include an object ID, a unique logical name or an engine-qualified name such as `web.apply`. Pass a `Pattern` for direct image targets. `Pattern.similar()`, `scale()` and `target_offset()` return configured patterns.
- Use `${env:RPA_TEST_PASSWORD}` in structured JSON or `var("env:RPA_TEST_PASSWORD")` in Python. Variables are resolved during execution. `data.column` points into the current JSON or CSV row.
- Use `action("audio.signal", process="chrome.exe", seconds=2, threshold=.01)` for Windows render sessions. Omit process to measure the default endpoint. For HTML media, use `action("audio.web_signal", "web.media", seconds=2)`.
- Use `action("assert.css", "web.status", value="color", expected="rgb(0, 128, 0)")` for DOM computed styles and `action("assert.color", region="regions/status.json", expected="#008000", tolerance=10)` for a physical region.
- Type-driven Inspector actions and structured steps are defined in `automation/actions.py`. Run setup or teardown via a step list or a `library.function` reference.
