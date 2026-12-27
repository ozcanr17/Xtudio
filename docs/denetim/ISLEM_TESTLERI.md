# İşlem testleri

Her eylemin denemeleri ve beş turun sonucu. Tablo test çıktısından üretildi, 27 Aralık 2026.

- **Olumlu, Olumsuz, Sınır**: o yönde kaç farklı deneme olduğu.
- **Beşte beş**: beş turun beşinde de beklenen sonucu veren deneme sayısı.
- **Takılan bulgular**: kalan denemelerin beşinde de yakaladığı bilinen hata. Açıklamaları [denetim raporunda](../../TEST_RAPORU.md).
- `web.dialog_text` yalnız okur, hata verebileceği bir durum yok. Bu yüzden olumsuz denemesi boş.

Denemeler `tests/test_matrix_web.py`, `test_matrix_data.py`, `test_matrix_screen.py` ve `test_matrix_windows.py` dosyalarında. Yeni bir eylem denemesiz eklenirse `test_matrix_complete.py` hata verir.

| Eylem | Olumlu | Olumsuz | Sınır | Beşte beş | Takılan bulgular |
|---|---|---|---|---|---|
| `web.close` | 1 | 1 | 1 | 3/3 | – |
| `web.dialog` | 1 | 1 | 1 | 2/3 | A2-54 |
| `web.dialog_text` | 1 | – | 1 | 2/2 | – |
| `web.history` | 1 | 1 | 1 | 3/3 | – |
| `web.navigate` | 1 | 2 | 2 | 5/5 | – |
| `web.open` | 1 | 2 | 2 | 5/5 | – |
| `web.pdf` | 1 | 1 | 1 | 3/3 | – |
| `web.press` | 1 | 1 | 1 | 1/3 | A2-54, A3-8 |
| `web.recorded_page` | 1 | 1 | 1 | 3/3 | – |
| `web.screenshot` | 1 | 1 | 1 | 3/3 | – |
| `web.scroll_to` | 1 | 1 | 1 | 3/3 | – |
| `web.storage` | 1 | 1 | 1 | 2/3 | A2-54 |
| `web.tab` | 2 | 2 | 2 | 4/6 | A2-53, A2-54 |
| `web.title` | 1 | 1 | 1 | 3/3 | – |
| `web.type` | 1 | 1 | 1 | 3/3 | – |
| `web.url` | 1 | 1 | 2 | 3/4 | A3-1 |
| `web.viewport` | 1 | 1 | 1 | 1/3 | A2-24, A3-11 |
| `web.wait_load` | 1 | 1 | 1 | 3/3 | – |
| `web.wait_text` | 1 | 2 | 1 | 4/4 | – |
| `web.wheel` | 1 | 1 | 1 | 2/3 | A2-54 |
| `web.window` | 1 | 1 | 1 | 3/3 | – |
| `web.zoom` | 1 | 1 | 1 | 2/3 | A2-24 |
| `object.append` | 2 | 1 | 1 | 4/4 | – |
| `object.bounds` | 2 | 1 | 1 | 4/4 | – |
| `object.cell` | 1 | 1 | 2 | 4/4 | – |
| `object.check` | 2 | 2 | 1 | 3/5 | A2-54, A3-7 |
| `object.checked` | 1 | 2 | 2 | 4/5 | A3-7 |
| `object.clear` | 2 | 1 | 1 | 4/4 | – |
| `object.click` | 3 | 8 | 6 | 16/17 | A3-4 |
| `object.click_if_visible` | 2 | 1 | 2 | 5/5 | – |
| `object.click_row` | 1 | 1 | 1 | 3/3 | – |
| `object.double_click` | 2 | 2 | 1 | 5/5 | – |
| `object.download` | 1 | 1 | 1 | 3/3 | – |
| `object.drag` | 2 | 1 | 1 | 4/4 | – |
| `object.drag_by` | 1 | 1 | 1 | 3/3 | – |
| `object.enabled` | 2 | 1 | 2 | 5/5 | – |
| `object.exists` | 2 | 1 | 2 | 5/5 | – |
| `object.focus` | 1 | 1 | 1 | 3/3 | – |
| `object.highlight` | 1 | 1 | 1 | 3/3 | – |
| `object.hold` | 1 | 1 | 1 | 2/3 | A2-24 |
| `object.hover` | 2 | 1 | 1 | 4/4 | – |
| `object.media_pause` | 1 | 1 | 1 | 3/3 | – |
| `object.media_play` | 1 | 1 | 1 | 3/3 | – |
| `object.media_seek` | 1 | 1 | 1 | 2/3 | A2-24 |
| `object.media_signal` | 1 | 1 | 1 | 3/3 | – |
| `object.media_state` | 1 | 1 | 1 | 3/3 | – |
| `object.media_volume` | 1 | 1 | 1 | 3/3 | – |
| `object.middle_click` | 2 | 2 | 1 | 5/5 | – |
| `object.open_tab` | 1 | 1 | 1 | 3/3 | – |
| `object.options` | 3 | 1 | 1 | 3/5 | A3-5 |
| `object.press` | 1 | 1 | 1 | 2/3 | A2-54 |
| `object.read_attribute` | 1 | 1 | 1 | 3/3 | – |
| `object.read_color` | 1 | 1 | 1 | 3/3 | – |
| `object.read_css` | 1 | 1 | 1 | 3/3 | – |
| `object.read_text` | 2 | 1 | 3 | 6/6 | – |
| `object.read_value` | 2 | 1 | 2 | 4/5 | A3-5 |
| `object.right_click` | 2 | 2 | 1 | 5/5 | – |
| `object.row_count` | 1 | 1 | 1 | 3/3 | – |
| `object.screenshot` | 2 | 1 | 1 | 4/4 | – |
| `object.scroll` | 1 | 1 | 1 | 2/3 | A2-54 |
| `object.scroll_element_to` | 1 | 1 | 1 | 3/3 | – |
| `object.scroll_into_view` | 1 | 1 | 1 | 3/3 | – |
| `object.select` | 3 | 2 | 2 | 5/7 | A3-5 |
| `object.selected` | 1 | 1 | 1 | 3/3 | – |
| `object.uncheck` | 2 | 1 | 1 | 3/4 | A2-54 |
| `object.upload` | 1 | 1 | 1 | 2/3 | A2-54 |
| `object.visible` | 2 | 1 | 3 | 6/6 | – |
| `object.wait_detached` | 1 | 1 | 1 | 3/3 | – |
| `object.wait_exists` | 1 | 1 | 1 | 3/3 | – |
| `object.wait_hidden` | 3 | 3 | 2 | 7/8 | A2-3 |
| `object.wait_visible` | 2 | 1 | 1 | 4/4 | – |
| `object.write` | 3 | 4 | 12 | 13/19 | A2-24, A2-28, A3-2, A3-7 |
| `assert.attribute` | 1 | 1 | 1 | 3/3 | – |
| `assert.audio` | 2 | 2 | 2 | 6/6 | – |
| `assert.checked` | 1 | 2 | 1 | 4/4 | – |
| `assert.color` | 1 | 1 | 1 | 3/3 | – |
| `assert.css` | 1 | 1 | 1 | 3/3 | – |
| `assert.dialog` | 1 | 1 | 3 | 3/5 | A3-1, A3-3 |
| `assert.disabled` | 2 | 1 | 1 | 4/4 | – |
| `assert.enabled` | 2 | 2 | 2 | 6/6 | – |
| `assert.equal` | 1 | 1 | 3 | 5/5 | – |
| `assert.exists` | 2 | 2 | 1 | 5/5 | – |
| `assert.file` | 1 | 2 | 2 | 4/5 | A2-5 |
| `assert.hidden` | 2 | 1 | 1 | 4/4 | – |
| `assert.image` | 1 | 1 | 1 | 3/3 | – |
| `assert.not_exists` | 2 | 1 | 1 | 4/4 | – |
| `assert.object_color` | 1 | 1 | 2 | 4/4 | – |
| `assert.object_image` | 1 | 2 | 1 | 3/4 | A2-7 |
| `assert.ocr` | 1 | 1 | 1 | 3/3 | – |
| `assert.page_text` | 1 | 1 | 2 | 4/4 | – |
| `assert.page_text_absent` | 1 | 1 | 1 | 3/3 | – |
| `assert.range` | 1 | 1 | 2 | 3/4 | A2-23 |
| `assert.response` | 1 | 2 | 2 | 3/5 | A2-54 |
| `assert.screenshot` | 1 | 1 | 1 | 2/3 | A2-7 |
| `assert.selected` | 1 | 1 | 1 | 3/3 | – |
| `assert.similarity` | 1 | 1 | 1 | 2/3 | A2-9 |
| `assert.table_cell` | 1 | 1 | 1 | 3/3 | – |
| `assert.table_rows` | 1 | 1 | 1 | 3/3 | – |
| `assert.text` | 2 | 1 | 2 | 4/5 | A2-24 |
| `assert.text_contains` | 1 | 1 | 1 | 3/3 | – |
| `assert.title` | 1 | 1 | 1 | 3/3 | – |
| `assert.title_contains` | 1 | 1 | 1 | 3/3 | – |
| `assert.url` | 1 | 1 | 1 | 2/3 | A3-1 |
| `assert.url_contains` | 1 | 1 | 2 | 3/4 | A3-1 |
| `assert.value` | 2 | 2 | 1 | 5/5 | – |
| `assert.value_contains` | 1 | 1 | 1 | 3/3 | – |
| `assert.visible` | 3 | 2 | 2 | 6/7 | A2-27 |
| `assert.web_audio` | 1 | 1 | 1 | 3/3 | – |
| `assert.window_exists` | 1 | 1 | 1 | 3/3 | – |
| `flow.each_row` | 1 | 2 | 5 | 8/8 | – |
| `flow.each_value` | 1 | 1 | 2 | 4/4 | – |
| `flow.else` | 1 | 1 | 1 | 3/3 | – |
| `flow.if_text` | 1 | 1 | 1 | 3/3 | – |
| `flow.if_value` | 1 | 2 | 3 | 5/6 | A2-23 |
| `flow.if_variable` | 1 | 1 | 3 | 5/5 | – |
| `flow.if_visible` | 1 | 1 | 1 | 3/3 | – |
| `flow.repeat` | 1 | 2 | 3 | 6/6 | – |
| `flow.shared` | 1 | 2 | 2 | 5/5 | – |
| `data.calculate` | 1 | 2 | 3 | 5/6 | A2-23 |
| `data.line` | 1 | 1 | 3 | 4/5 | A2-25 |
| `data.make` | 2 | 1 | 3 | 6/6 | – |
| `data.part` | 2 | 2 | 4 | 7/8 | A2-23 |
| `runtime.log` | 1 | 1 | 1 | 3/3 | – |
| `runtime.set` | 1 | 1 | 3 | 4/5 | A2-29 |
| `runtime.wait` | 1 | 1 | 2 | 3/4 | A2-24 |
| `library.call` | 1 | 3 | 2 | 6/6 | – |
| `vision.click_text` | 1 | 1 | 1 | 3/3 | – |
| `vision.color` | 1 | 1 | 1 | 3/3 | – |
| `vision.compare` | 1 | 1 | 1 | 3/3 | – |
| `vision.find` | 1 | 3 | 5 | 7/9 | A2-8, A3-9 |
| `vision.find_all` | 1 | 1 | 1 | 3/3 | – |
| `vision.find_text` | 1 | 1 | 1 | 3/3 | – |
| `vision.ocr` | 1 | 1 | 2 | 4/4 | – |
| `vision.screenshot` | 1 | 1 | 1 | 3/3 | – |
| `vision.video_find` | 1 | 2 | 1 | 4/4 | – |
| `vision.wait_text` | 1 | 1 | 1 | 3/3 | – |
| `windows.clipboard` | 1 | 1 | 1 | 2/3 | A2-54 |
| `windows.keyboard` | 1 | 1 | 1 | 2/3 | A3-10 |
| `windows.launch` | 1 | 1 | 1 | 2/3 | A2-54 |
| `windows.mouse` | 2 | 2 | 3 | 4/7 | A2-24, A2-54, A2-57 |
| `windows.type_text` | 1 | 1 | 1 | 3/3 | – |
| `windows.window` | 5 | 2 | 4 | 9/11 | A2-53, A2-54 |
| `audio.signal` | 2 | 2 | 2 | 5/6 | A2-54 |
| `audio.web_signal` | 1 | 1 | 1 | 3/3 | – |
