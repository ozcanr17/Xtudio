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
- Use `${parola:Name}` as the value of `object.write` to write a password saved under Settings > Passwords. It is only opened for a real password field on the site or program it was saved for; every other use raises `AutomationError`.
- Use `${env:RPA_TEST_PASSWORD}` in structured JSON or `var("env:RPA_TEST_PASSWORD")` in Python. Variables are resolved during execution. `data.column` points into the current JSON, CSV or Excel row.
- Use `action("audio.signal", process="chrome.exe", seconds=2, threshold=.01)` for Windows render sessions. Omit process to measure the default endpoint. For HTML media, use `action("audio.web_signal", "web.media", seconds=2)`.
- Use `action("assert.audio", sound="sounds/bell.json", expected="match", seconds=10)` to wait for a recorded sound; `expected="no_match"` checks that it was not played. `similarity` defaults to 80, `process` limits listening to one application (`"chrome.exe"`, a PID, or `"browser"` for the browser opened by the test). `since` is `"acted"` (default), `"now"` or `"test"`. With `expected=True`, `lasting` is the shortest continuous sound that counts, in seconds.
- Use `action("assert.css", "web.status", value="color", expected="rgb(0, 128, 0)")` for DOM computed styles and `action("assert.color", region="regions/status.json", expected="#008000", tolerance=10)` for a physical region.
- Object checks share the same names in steps, Python and the CLI: `action("assert.value_contains", target, expected="kupa")`; `action("assert.object_color", target, expected="#1A1E2A", value="background-color", minimum=90)`, where `value` is `color` (default) or `background-color`, expected accepts hex or `rgb()/rgba()`, and a transparent background resolves to the first painted ancestor, `minimum` is the similarity percentage (90 when omitted) and `tolerance` (0–255 per channel) is used instead when given; `action("assert.object_image", target, reference="images/cup.png", minimum=95)`, which compares the object's own capture and reports different sizes explicitly. For images `minimum` is the percentage of pixels whose color channels differ by at most 16.
- `action("data.pdf_text", path="downloads/*.pdf")` returns the text of the newest match; `action("assert.pdf_text", path=..., expected="Fatura")` ignores case and spaces. `action("data.request", url=..., method="POST", body='{"ad": "Ayşe"}', field="id", headers="Authorization: Bearer ${env:API_KEY}", status=201)` returns the answer or one field; `assert.request` also takes `expected`. Without `status` any 2xx code passes.
- Media objects support `action("object.media_seek", target, seconds=10)` and `action("object.media_volume", target, percent=50)`. Volume does not change the muted state. `action("object.read_color", target, value="color")` returns a hex color.
- Page checks wait until the condition holds: `action("assert.url_contains", expected="/sepet")`, `action("assert.title_contains", expected="Sepet")`, `action("assert.page_text", expected="Teşekkürler")` and `assert.page_text_absent`. `action("web.window", state="fullscreen")` accepts `fullscreen`, `maximized` or `normal`; `action("web.press", keys="Escape")` sends a key to the page.
- `action("vision.click_text", value="Kaydet")` finds visible text on the screen and clicks it; `operation` accepts `click`, `double_click` or `right_click`, and `region` limits the search. `vision.find_text`, `vision.wait_text`, `vision.ocr` and `assert.ocr` use the same reader. `action("object.click_if_visible", target, seconds=2)` clicks an object that appears only sometimes and passes when it does not.
- Shared steps live in `shared_steps/` as step documents with the same shape as a step test. `flow.shared` (`shared`: the document's `case_id`) runs them inside a test and shares its variables; in code it is `ortak_adimlar("Siteyi_ac")`. Report steps keep the inner results under `inner`.
- A web object whose locator has `"many": true` stands for every matching visible item. `object.list_count` (`value`: `count`, `colors` or `texts`), `object.list_click` (`text`, `color`, `which`: `first`, `last`, `newest` or `all`; `part`; `absent`: `fail`, `wait` or `skip`; `seconds`), `assert.list` (`compare`: `some`, `none`, `exact`, `least` or `most`; `expected`), `assert.list_colors` (`expected`: `2 red, 1 green`) and `assert.list_same` (`destination`; `by`: `count`, `color` or `text`) work on such an object. An item that only resembles the description is never clicked.
- `object.set_open` (`open`) puts a panel in the wanted state and returns whether it clicked. The button's text must say what it does, such as show or hide.
- An image record may list the other images of its group in `alternatives`, with their click points in `offsets`. The first image in order that is on the screen is used.
- Conditions and repeats are ordinary steps in the flat list. A step's `level` tells how deep it sits; the steps after a header with a higher level belong to it. Conditions: `flow.if_visible` (`visible`, `seconds`), `flow.if_text` (`expected`, `present`, `seconds`), `flow.if_value` (`left`, `compare`, `right`; `compare` is `equal`, `different`, `contains`, `lacks`, `greater`, `less`, `empty` or `filled`), each optionally followed by `flow.else`. Repeats: `flow.each_row` (`file`: Excel, CSV, JSON or TXT), `flow.each_value` (`values`), `flow.repeat` (`count`). The current item is `${satir.column}`, `${deger}` or `${sira}`; `name` changes that name. `on_error` is `stop` or `next`. In Python they are written `if deger_uyuyorsa(…):` and `for satir in dosyadaki_her_satir_icin("resources/liste.csv"):`. `on_error="next"` applies to step tests only.
- `flow.first` (`seconds`, `on_none`: `fail` or `next`) is a header whose direct children are options. They are tried in order, the first one that works is done and the rest are skipped. A condition is an option together with the steps inside it. In the code view it is `with ilk_uygun_olani_yap(saniye=5):`; converting to a Python test writes the same thing as `if` / `else`.
- `object.click_if_visible` takes `caption`: it clicks only while the object's text contains it.
- A role locator may hold `parts` instead of `name`: fixed words, with `null` where the text may change (`["Dil", null]`).
- A test or set file may hold `run`: `window` (`fullscreen`, `maximized`, `left`, `right`, `1440x900`, `1920x1080`, `390x844`), `browser`, `background`, `zoom`, `clean`, `pause`, `wait`, `on_failure` and `retry`. The test's value wins over the set's, and the set's over Settings. `retry` repeats a test that ended in `ERROR`; a failed check is never retried.
- `RPA_STUDIO_RUN_OPTIONS` takes JSON with `screenshots` (`failure`, `all`, `never`) and `pause` (seconds between steps).
- Type-driven Inspector actions and structured steps are defined in `automation/actions.py`. Run setup or teardown via a step list or a `library.function` reference.

## Erken biten bekleme

`runtime.wait` adımında `until_next` açıksa `seconds` üst sınırdır. Sonraki etkin adım bir nesne kullanıyorsa bekleme, o nesne
görünür görünmez biter. Sonraki adımın nesnesi yoksa sürenin tamamı beklenir. Python kodunda nesne doğrudan verilir:

```python
action("runtime.wait", seconds=5, until="web.ana_sayfa.sepet")
```

## Nesne adlarıyla yazım

Testler ekranındaki **Kod** görünümü ve Python testleri katalogdaki değişken adlarını doğrudan kullanır:

```python
def test_urun_arama():
    tarayici_ac(tarayici="chrome")
    ana_sayfa.ac()
    ana_sayfa.arama_alani.yaz("seramik kupa", zaman_asimi=5)
    ana_sayfa.ara.tikla()
    arama_sonuclari.seramik_kupa.durumu_kontrol_et(Durum.GORUNUR)
```

- Her işleme `zaman_asimi`, `etkin`, `kaydet` ve `devam_et` verilebilir.
- Karşılığı olmayan işlemler `action("…", …)` biçiminde yazılır.
- Düz metin parola koda yazılmaz; yerinde `gizli_deger` görünür. `${env:…}` kullanın.
- Python testlerinde `nesne("ana_sayfa.arama_alani")` aynı nesneyi adıyla bulur.
