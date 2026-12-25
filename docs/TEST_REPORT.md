# Test report

## Yeni arayüz (yayımlanmadı)

- Düzenli takım 116 test çalıştırdı: 113 geçti, 3 atlandı, hata yok. Başlangıçta 30 test geçiyor, aynı 3 test atlanıyordu. Atlananlar fareyi ve ekranı kullanan `tests/test_windows.py` testleridir ve yeni arayüzle çalıştırılmadı.
- `tests/test_end_to_end.py` senaryonun tamamını internetsiz yürütür: sayfa açma, tarama, arama alanı ve ürün bağlantısını bulma, kayıt, değeri düzenleme, taslağı oynatma, teste aktarma, çalıştırma ve sonucu görme. Üst üste üç kez geçti. Tarayıcıdaki yazma ve tıklamaları test sürücüsü yapar.
- 500 nesnede ilk gösterim 102 ms, aynı içerik 30 ms, tek değişiklik 24 ms sürdü.
- Nesneler, Kayıt, Testler ve Ayarlar 1280 × 720 boyutunda Türkçe ve İngilizce gözle incelendi. Bu ekranlardaki 111 düğmenin yazı ve simge payı piksel olarak ölçüldü: yatay fark en çok 2 px, kesilen yazı yok.
- Denenmeyenler: taşınabilir paket, canlı internet siteleri, fareyle pencere boyutlandırma, damlalığın ekranda elle kullanımı, görünür tarayıcıda "Bana sor" kutusunun elle yanıtlanması.

## Amazon Türkiye recording 0.4.3

- Chrome and Studio were placed on the right monitor. The Studio toolbar recorded `usb c kablo`, Enter and a click on the Belkin result `B0F3JSB8PX`. An initial run reproduced a missed click on the newly loaded search page while the recording mode was still being handed to the document. The follow-up captured the click against the link using its full accessible name.
- The recorded click timeout was edited to 16 seconds. Recovery navigations to the recorded search and product URLs were removed, and a product title assertion was added. The saved Studio test passed all 11 steps without those recovery navigations.
- The catalog retained 285 objects across the home, results and product pages. The home page was reopened for the saved search field, where highlight, write and clear were verified. The local browser fixture verified cookie rejection without recording the programmatic click, quiet-profile settings and replay when the result link's query string changes. The Amazon session did not show a cookie banner.

## Catalog and recording 0.4.2

- A local page with 125 buttons, 125 link destinations, duplicate links, headings and hidden buttons was scanned three times per version. All 250 distinct actionable controls were found. The median decreased from 3.73 seconds with 0.4.1 to 1.31 seconds in compact mode. Result counts were 625 and 250 respectively.
- On the right-monitor Chrome session, opening Amazon Türkiye left the catalog idle. A manual compact scan found 93 controls on the loaded homepage. A WebPageTest scan found 40 controls and kept the Amazon page in the same catalog. An offline website scenario recorded six steps including a pause, then replayed into the Activity page.
- The automated checks cover preserving the catalog on navigation and project reopen, reopening a closed page for a scoped action, editing a catalog step in the test sidebar and retaining and replaying a recording after the last tab closes.

## Web inspection 0.4.1

- The browser fixture verifies that scanning skips structural wrappers, inaccessible copies, unnamed graphics and decoration within links. It retains a named standalone image, an icon link with an accessible name and a visible video with a generated player ID.
- The live fixture verifies that a control keeps its catalog ID after its HTML ID and label change, and is marked absent when removed. A browser action verifies the scroll position and yellow outline inside the target's click handler. A reordered positional match is rejected when its identifying details change.
- Chrome on the right monitor resolved 90 of 90 visible objects on the loaded Amazon Türkiye homepage and 51 of 51 on WebPageTest. The Amazon search field was outlined, filled, read and cleared. The WebPageTest home link was named and outlined. Counts reflect the page state at the time of each scan.

## Web workspace 0.4.0

- The local browser fixture checks object capture across a dialog, an iframe, and page navigation. The recording test checks typed values, elapsed waits, and replay in an isolated browser context without an open project.
- The catalog checks cover ASCII aliases, catalog renaming, reordering across groups, deletion, and JSON round-trip.
- A Chrome test on the right monitor opened Amazon Türkiye, captured 145 objects on the loaded page, and verified the search field outline, write, read, and clear operations. Amazon also served an initial HTTP 202 response before the homepage rendered.

## Object workspace 0.3.0

The startup test verifies that the first page is Nesneler and that the main window uses the custom caption. GUI checks cover live web capture without a project, searching and switching between object list and table, trying an operation and persisting it in a test. The interactive Windows fixture verifies native caption edge hit testing and selection of an actual UI Automation element behind the minimized Studio window. The object workspace was also visually inspected at 1276 × 710 and 900 × 580.

## Guided interface 0.2.0

Seventeen regular tests passed, plus both interactive Windows tests. Qt tests covered project creation and reopening, creating a new web test from the welcome screen, selecting a browser element, saving an operation, automatic browser setup, running the test and opening the results view. The appearance test applied and reset Noto Sans font size and 125% interface scale. The Inspector and its primary controls were also inspected at 960 × 620 with 125% interface scale.

## Test environment

Windows 11 x64, Python 3.13.14, installed Chrome, 1920×1080 physical desktop at 96 DPI, PySide6 Essentials 6.10.3 and Playwright 1.66.1.

The regular suite passed 15 tests. Both interactive Windows tests were skipped in that run and passed when run on the physical desktop. The release ZIP was extracted into a fresh directory with a different path. Its embedded interpreter passed the interactive diagnostic and its `start.bat` launcher opened the demo. The headless suite passed from that extracted copy and produced an HTML report. The demo runs the browser with network access disabled in its Playwright context.

## Verified scenarios

- Qt Studio creates and reopens the demo workspace. The step table adds, reorders and removes steps. The GUI launches the separate worker and consumes its report.
- The Inspector opens Chrome, scans the DOM and persists an operation chosen from an input’s type. The browser integration verifies single pick, live discovery, iframe and open Shadow DOM, visibility, ambiguous locator refusal, delayed alternative locators, a draggable panel and CSS color.
- Browser tests verify PCM from the offline fixture’s synthetic test tone and redact the password recorder payload.
- The native fixture verifies the Windows accessibility tree, point pick, editable fields, invoke, disabled controls, window geometry and screen capture. A hybrid test uses Windows, a screen pattern and headless Chrome in the same run.
- Runner tests cover scripts and libraries, structured execution, suites, data rows, cancellation, breakpoints, secret masking, failure screenshots, report formats, reference-safe project moves and ZIP export/import.
- Vision tests exercise negative coordinates, a 150% conversion, multi-scale localization and multi-frame detection over a local video with motion, noise and JPEG compression.

## Commands

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
py -3.13 -X utf8 -m unittest discover -s tests -v
Remove-Item Env:QT_QPA_PLATFORM
$env:RPA_INTERACTIVE_TESTS = '1'
py -3.13 -X utf8 -m unittest discover -s tests -p test_windows.py -v
```

## Sample measurements

`py -3.13 -X utf8 scripts/benchmark.py --display`, Qt offscreen with a physical 1920×1080 capture. These are single-host observations.

| Workload | Observed |
| --- | ---: |
| First Studio paint after Qt imports | 72.1 ms |
| Studio idle working set | 87.5 MiB |
| Studio idle CPU (500 ms window) | 0.0% |
| Active process tree including Chrome | 735.4 MiB |
| Scan and validate 63 DOM elements | 169.1 ms |
| Validate one locator | 0.8 ms |
| Match 720p image at one scale | 47.6 ms |
| Match 720p image at three scales | 134.4 ms |
| Screen capture | 21.3 ms |
| Load local demo project | 0.1 ms |
| 100 in-process steps with report writes | 9.5 ms |

Read [known issues](KNOWN_ISSUES.md) for environment-specific coverage.
