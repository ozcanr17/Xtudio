import tempfile
import unittest
from pathlib import Path

from app.bootstrap import ROOT
from app.browser.inspector_backend import InspectorWorker
from app.projects.project import Project, read_json
from app.browser.web_catalog import WebCatalog, display_name
from app.browser.web_recording import BrowserRecording, python_script
from automation.inspection import WebInspector, ascii_key
from automation.errors import MissingTarget
from automation.runtime import Runtime
from automation.web import Web


class CatalogTests(unittest.TestCase):
    def test_rename_drag_delete_and_round_trip(self):
        catalog = WebCatalog("Çalışma Alanı")
        def object_named(name, key, scopes=()):
            return catalog.ingest({"name":name,"page_title":"Başlangıç","page_url":"https://example.test/",
                "role":"button","scopes":list(scopes),"locators":[{"kind":"testid","value":key}]})
        first = object_named("Şık ürün seç", "first")
        second = object_named("Ayrıntılar", "second", [{"key":"dialog", "name":"Açılır pencere"}])
        self.assertEqual(ascii_key("İŞ ığüşöç"), "is_igusoc")
        before = catalog.aliases()
        self.assertEqual(before[first["id"]], "ana_sayfa.sik_urun_sec")
        catalog.rename("Yeni Ürün")
        self.assertTrue(all(alias.isascii() and all(part.isidentifier() for part in alias.split("."))
                            for alias in catalog.aliases().values()))
        self.assertTrue(catalog.move(first, second, "after"))
        self.assertEqual(catalog.children(second["parent"]), [second, first])
        self.assertEqual([display_name(group) for group in catalog.path_of(first)], ["Ana sayfa", "Açılır pencere"])
        self.assertEqual(catalog.aliases(), before)
        reopened = WebCatalog.from_document(catalog.document())
        self.assertEqual(reopened.aliases(), catalog.aliases())
        catalog.remove(first)
        self.assertIsNone(object_named("Şık ürün seç", "first"))


class TimedRecordingTests(unittest.TestCase):
    def test_scan_drops_wrappers_and_decorations_and_tracks_dynamic_controls(self):
        web = Web(headless=True, timeout=4)
        inspector = WebInspector(web)
        self.addCleanup(inspector.close)
        inspector.open("about:blank")
        page = web.active()
        page.set_content("""
            <ul><li role="listitem"><a href="/moda"><img src="missing" width="20" height="20" alt="">Moda</a></li></ul>
            <svg width="20" height="20"><path d="M 0 0 L20 20"/></svg>
            <a href="#"><svg width="20" height="20"></svg></a>
            <a href="https://example.test/"><svg width="20" height="20"></svg></a>
            <a href="https://example.test/help"><img src="missing" alt="Destek" width="20" height="20"></a>
            <img src="missing" alt="Yerleşim planı" width="20" height="20">
            <video id="player-180319" role="application" width="80" height="60"></video>
            <input name="search_key" id="web-search">
            <div aria-hidden="true"><button id="hidden-copy">Kopya</button></div>
            <button id="hidden-button" hidden>Gizli</button>
            <button id="loading" style="opacity:0">Yükleniyor</button>
            <div role="listitem" tabindex="0"><a href="/group">Grup</a></div>
            <button id="transient">İlk etiket</button>
        """)
        compact = inspector.scan(details=False)
        self.assertNotIn("Yerleşim planı", [row["name"] for row in compact])
        self.assertTrue(all(row["visible"] for row in compact))
        rows = inspector.scan(include_hidden=True)
        by_name = {row["name"]:row for row in rows}
        self.assertIn("Moda", by_name)
        self.assertEqual(by_name["Ana sayfa"]["role"], "link")
        self.assertEqual(by_name["Destek"]["role"], "link")
        self.assertEqual(by_name["Video"]["role"], "video")
        self.assertTrue(by_name["Video"]["locators"][0]["fragile"])
        field = by_name["search_key"]
        self.assertEqual(field["attributes"]["id"], "web-search")
        self.assertEqual(field["locators"][0], {"kind":"id","value":"web-search"})
        self.assertEqual([row["name"] for row in rows if row["tag"] == "img"], ["Yerleşim planı"])
        self.assertFalse({row["tag"] for row in rows} & {"svg","li","div"})
        self.assertNotIn("Kopya", by_name)
        self.assertFalse(by_name["Gizli"]["visible"])
        self.assertFalse(by_name["Yükleniyor"]["visible"])
        inspector.mode("live")
        catalog = WebCatalog()
        for row in inspector.poll():
            catalog.ingest(row)
        initial = next(row for row in catalog.items if row["name"] == "İlk etiket")
        original_locator, *alternatives = initial["locators"]
        page.locator("#transient").evaluate("el => el.id='renamed'")
        self.assertIsNotNone(web.highlight(original_locator, alternatives=alternatives, timeout=1))
        for row in inspector.poll():
            catalog.ingest(row)
        self.assertEqual(initial["locators"][0]["value"], "renamed")
        page.locator("#renamed").evaluate("el => el.textContent='Yeni etiket'")
        for row in inspector.poll():
            catalog.ingest(row)
        self.assertEqual(initial["name"], "Yeni etiket")
        self.assertEqual(initial["locators"][0]["value"], "renamed")
        page.locator("#renamed").evaluate("el => el.remove()")
        for row in inspector.poll():
            catalog.ingest(row)
        self.assertFalse(initial["present"])
        self.assertFalse(initial["visible"])

    def test_scrolls_outlined_node_before_action_and_refuses_changed_structure(self):
        web = Web(headless=True, timeout=4)
        inspector = WebInspector(web)
        self.addCleanup(inspector.close)
        inspector.open("about:blank")
        page = web.active()
        page.set_content("""
            <div style="height:2400px"></div>
            <button id="target">Aşağıdaki düğme</button>
            <section><button>İlk</button><button>İkinci</button></section>
            <script>
            document.getElementById('target').onclick = e => window.observed =
              [scrollY, getComputedStyle(e.currentTarget).outlineColor, e.currentTarget.getBoundingClientRect().top];
            </script>
        """)
        target = [{"kind":"id", "value":"target"}]
        self.assertEqual(page.evaluate("scrollY"), 0)
        web.perform("click", target, highlight=True)
        scroll, color, top = page.evaluate("window.observed")
        self.assertGreater(scroll, 1200)
        self.assertEqual(color, "rgb(255, 219, 57)")
        self.assertLess(top, page.evaluate("innerHeight"))
        second = next(row for row in inspector.scan() if row["name"] == "İkinci")
        positional = next(spec for spec in second["locators"] if spec.get("fragile"))
        page.locator("section").evaluate("el => el.prepend(el.lastElementChild)")
        with self.assertRaises(MissingTarget):
            web.perform("click", [positional], highlight=True, timeout=.12)

    def test_browser_records_input_then_navigation_and_replays_without_project(self):
        worker = InspectorWorker()
        worker.web = WebInspector(Web(headless=True, timeout=5))
        self.addCleanup(worker.process, "shutdown", None)
        url = (ROOT / "examples/demo_web_app/index.html").as_uri() + "#dashboard"
        worker.web.open(url)
        start = worker.process("mode", {"mode":"record","engine":"web"})
        page = worker.web.web.active()
        field = page.get_by_label("Comments")
        field.fill("test draft")
        page.wait_for_timeout(245)
        page.get_by_role("button", name="Open movable panel").click()
        page.get_by_test_id("operator-note").fill("dialog content")
        page.wait_for_timeout(255)
        page.get_by_role("link", name="Activity").click()
        data = worker.process("mode", {"mode":"","engine":"web"})["events"]
        self.assertTrue(any(entry["type"] == "navigation" for entry in data), data)
        self.assertTrue(any(entry["type"] == "click" and entry.get("name") == "Activity" for entry in data), data)
        recording = BrowserRecording("chrome", url, start["time"], start["index"])
        recording.append(data)
        steps = recording.steps()
        writes = [step for step in steps if step["action"] == "object.write"]
        self.assertEqual([step["params"]["value"] for step in writes], ["test draft","dialog content"])
        self.assertTrue(any(step["params"]["seconds"] >= .2 for step in steps if step["action"] == "runtime.wait"))
        compile(python_script(steps, WebCatalog()), "<recording>", "exec")
        worker.process("replay_begin", {"project":""})
        for step in steps[1:]:
            if step["action"] not in {"comment", "runtime.wait"}:
                worker.process("replay_step", step)
        replay = worker.replay_runtime.web.active()
        self.assertIn("activity.html", replay.url)
        self.assertIn("activity.html", page.url)
        self.assertIsNot(replay.context, page.context)

    def test_recording_survives_last_tab_closing(self):
        worker = InspectorWorker()
        worker.web = WebInspector(Web(headless=True, timeout=5))
        self.addCleanup(worker.process, "shutdown", None)
        url = (ROOT / "examples/demo_web_app/index.html").as_uri() + "#dashboard"
        worker.web.open(url)
        start = worker.process("mode", {"mode":"record", "engine":"web"})
        page = worker.web.web.active()
        page.get_by_label("Comments").fill("saved before close")
        page.close()
        stopped = worker.process("mode", {"mode":"", "engine":"web"})
        self.assertTrue(stopped["closed"])
        draft = BrowserRecording("chrome", url, start["time"], start["index"])
        draft.append(stopped["events"])
        steps = draft.steps()
        self.assertIn("saved before close", [step["params"].get("value") for step in steps])
        worker.process("replay_begin", {"project":"", "browser":"chrome"})
        for step in steps[1:]:
            if step["action"] != "runtime.wait":
                worker.process("replay_step", step)
        self.assertEqual(worker.replay_runtime.web.active().get_by_label("Comments").input_value(), "saved before close")

    def test_click_during_recording_navigation_and_optional_cookie_rejection(self):
        worker = InspectorWorker()
        worker.web = WebInspector(Web(headless=True, timeout=5, config={
            "quiet_prompts": True, "decline_cookie_notices": True,
        }))
        self.addCleanup(worker.process, "shutdown", None)
        with tempfile.TemporaryDirectory() as folder:
            product = Path(folder) / "product.html"
            product.write_text("<h1>Product detail</h1>", encoding="utf-8")
            results = Path(folder) / "results.html"
            title = "A long product title " * 12 + "clear ending"
            results.write_text(f'<title>Results</title><a href="product.html?rank=1"><h2>{title}</h2></a>', encoding="utf-8")
            worker.web.open(results.as_uri())
            web = worker.web.web
            preferences = read_json(Path(web._temporary_profile.name) / "Default/Preferences")
            self.assertFalse(preferences["credentials_enable_service"])
            self.assertFalse(preferences["translate"]["enabled"])
            self.assertEqual(preferences["profile"]["default_content_setting_values"]["notifications"], 2)
            worker.process("mode", {"mode":"record", "engine":"web"})
            page = web.active()
            page.evaluate("""() => {
                const notice = document.createElement('aside');
                notice.innerHTML = `<button id="sp-cc-rejectall-link">Reject</button><button id="accept">Accept</button>`;
                notice.querySelector('#accept').onclick = () => window.accepted = true;
                notice.querySelector('#sp-cc-rejectall-link').onclick = () => { window.rejected = true; notice.remove(); };
                document.body.append(notice);
            }""")
            page.wait_for_function("window.rejected === true")
            self.assertIsNone(page.evaluate("window.accepted"))
            page.evaluate("window.__studioInspector.mode = 'pending'")
            page.get_by_role("heading", name=title).click()
            page.wait_for_url("**/product.html?rank=1")
            events = worker.process("mode", {"mode":"", "engine":"web"})["events"]
            clicks = [event for event in events if event["type"] == "click"]
            self.assertEqual(len(clicks), 1)
            self.assertEqual(clicks[0]["role"], "link")
            self.assertEqual(clicks[0]["page_url"], results.as_uri())
            locators = clicks[0]["locators"]
            web.navigate(results.as_uri())
            page.get_by_role("link").evaluate("el => el.href = 'product.html?rank=2'")
            web.perform("click", locators, highlight=True)
            page.wait_for_url("**/product.html?rank=2")

    def test_navigation_keeps_catalog_routes_and_actions_reopen_closed_pages(self):
        worker = InspectorWorker()
        worker.web = WebInspector(Web(headless=True, timeout=5))
        self.addCleanup(worker.process, "shutdown", None)
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(folder, "Web routes")
            first = project.path("resources/index.html")
            second = project.path("resources/sub.html")
            for file, title in [(first, "Start"), (second, "Settings")]:
                file.write_text(f'<title>{title}</title><input data-testid="shared" aria-label="{title}">', encoding="utf-8")
            worker.web.open(first.as_uri())
            web = worker.web.web
            catalog = WebCatalog()
            for row in worker.web.scan():
                catalog.ingest(row)
            original = catalog.items[0]
            web.navigate(second.as_uri())
            for row in worker.web.scan():
                catalog.ingest(row)
            self.assertEqual([entry["name"] for entry in catalog.items], ["Start", "Settings"])
            self.assertTrue(original["visible"])
            paths = [[display_name(group) for group in catalog.path_of(entry)] for entry in catalog.items]
            self.assertEqual(paths, [["Yerel sayfalar", "Start"], ["Yerel sayfalar", "Settings"]])
            web.tab("open")
            web.context.pages[0].close()
            value = worker.process("act", {"engine":"web", "operation":"write", "locator":original["locators"][0],
                                           "scope":{"page_url":original["page_url"]}, "params":{"value":"restored"}})
            self.assertIsNone(value)
            self.assertEqual(web.active().url, first.as_uri())
            self.assertEqual(web.active().get_by_test_id("shared").input_value(), "restored")
            relative = project.capture_object("web", "settings", catalog.items[1]["locators"][0],
                                              {"page_url":"project:resources/sub.html"})
            stored = read_json(Path(folder) / relative)
            runtime = Runtime(project, web_session=web)
            self.assertEqual(runtime.operate("read_attribute", stored["id"], value="aria-label"), "Settings")
            self.assertEqual(web.active().url, second.as_uri())

    def test_dialog_frame_and_browser_actions(self):
        web = Web(headless=True, timeout=5)
        inspector = WebInspector(web)
        self.addCleanup(inspector.close)
        inspector.open((ROOT / "examples/demo_web_app/index.html").as_uri() + "#dashboard")
        page = web.active()
        page.get_by_role("button", name="Open movable panel").click()
        rows = inspector.scan()
        mode = next(item for item in rows if item.get("attributes", {}).get("data-testid") == "mode")
        self.assertEqual(mode["name"], "Mode")
        note = next(item for item in rows if item.get("attributes", {}).get("data-testid") == "operator-note")
        self.assertEqual(note["scopes"][-1]["name"], "Movable settings")
        field = next(item for item in rows if item.get("attributes", {}).get("data-testid") == "frame-note")
        self.assertTrue(field["frames"])
        web.highlight(note["locators"][0])
        self.assertEqual(page.get_by_test_id("operator-note").evaluate("el => getComputedStyle(el).outlineColor"),
                         "rgb(255, 219, 57)")
        web.perform("write", note["locators"], value="draft", highlight=True)
        self.assertEqual(web.perform("read_value", note["locators"]), "draft")
        dropdown = [{"kind":"id","value":"custom-trigger"}]
        self.assertTrue(web.perform("options", dropdown))
        web.perform("select", dropdown, value="South", highlight=True)
        self.assertEqual(web.perform("read_text", dropdown), "South")
