import tempfile
import time
import unittest
from pathlib import Path

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtCore import QPoint, QSettings, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.browser.browser_targets import browsers
from app.projects.draft import Draft
from app.projects.project import Project, new_step, read_json
from app.browser.web_catalog import WebCatalog
from app.browser.web_recording import BrowserRecording, python_script
from app.ui.steps.step_view import value_text
from app.ui.steps.step_table import CELL, Cell
from automation.runner import Runner
from automation.runtime import Runtime
from automation.steps import bounded_wait
from automation.web import Web

SHOP = ROOT / "examples/demo_web_app/shop.html"
LATE = """<title>Geç</title><button onclick="setTimeout(() => document.body.insertAdjacentHTML('beforeend',
    '<a id=late href=#ok>Geldi</a>'), 300)" id="start">Başlat</button>"""


def click(key, at, **values):
    return {"type": "click", "time": at, "token": key, "name": key, "index": 0, "page_url": "https://a.test/",
            "locators": [{"kind": "id", "value": key}], **values}


def target(key):
    return {"engine": "web", "locator": {"kind": "id", "value": key}, "alternatives": []}


class DraftTests(unittest.TestCase):
    def record(self, draft, events, **values):
        recording = BrowserRecording(**{"browser": "chrome", "url": "https://a.test/", "started": 1000, **values}, **draft.continuation())
        draft.begin()
        for count in range(1, len(events) + 1):
            recording.events = events[:count]
            draft.record(recording.steps())
        return draft.finish(recording.final_tabs, recording.final_tab)

    def test_continuing_appends_without_reopening_the_browser(self):
        draft = Draft()
        self.assertTrue(self.record(draft, [click("one", 1020), click("two", 2520)]))
        self.assertEqual([step["action"] for step in draft.steps],
                         ["web.open", "web.navigate", "object.click", "object.click"])
        before = [step["id"] for step in draft.steps]
        self.assertTrue(self.record(draft, [click("three", 1010)]))
        self.assertEqual([step["id"] for step in draft.steps[:4]], before)
        self.assertEqual([step["action"] for step in draft.steps[4:]], ["object.click"])
        self.record(draft, [click("four", 1010)], url="https://a.test/other")
        self.assertEqual([step["action"] for step in draft.steps[5:]], ["web.navigate", "object.click"])
        self.record(draft, [click("five", 1010, index=1)], initial_tab=1)
        self.assertEqual(draft.steps[7]["action"], "web.recorded_page")
        self.assertEqual(draft.steps[7]["params"]["index"], 1)
        self.assertEqual(sum(step["action"] == "web.open" for step in draft.steps), 1)
        self.assertFalse(self.record(draft, []))
        size = len(draft.steps)
        self.assertTrue(draft.undo())
        self.assertLess(len(draft.steps), size)

    def test_edits_undo_and_storage(self):
        draft = Draft([new_step("object.click", target(name)) for name in "abc"])
        names = lambda: [step["target"]["locator"]["value"] for step in draft.steps]
        self.assertTrue(draft.move(0, 2))
        self.assertFalse(draft.move(0, 3))
        self.assertEqual(names(), ["b", "c", "a"])
        for value in ("1", "12", "123"):
            draft.update(0, {**draft.steps[0], "timeout": int(value)})
        draft.undo()
        self.assertNotIn("timeout", draft.steps[0])
        draft.redo()
        self.assertEqual(draft.steps[0]["timeout"], 123)
        draft.clear()
        self.assertEqual(draft.steps, [])
        draft.undo()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sub/draft.json"
            draft.save(path)
            self.assertEqual(Draft.load(path).steps, draft.steps)
            Draft().save(path)
            self.assertFalse(path.exists())
            path.write_text('{"version": 1, "steps": [{"id": 1}]}', encoding="utf-8")
            with self.assertRaises(ValueError):
                Draft.load(path)


class BoundedWaitTests(unittest.TestCase):
    def steps(self, url, until=True, key="late"):
        wait = {"seconds": 4 if until else .6, **({"until_next": True} if until else {})}
        return [new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": url}),
                new_step("object.click", target("start")), new_step("runtime.wait", params=wait),
                {**new_step("comment"), "description": "Not"}, new_step("object.click", target(key))]

    def test_wait_needs_an_object_in_the_next_step(self):
        steps = self.steps("x")
        self.assertEqual(bounded_wait(steps, 3)["params"]["until"], target("late"))
        self.assertNotIn("until", steps[3]["params"])
        steps.insert(4, new_step("web.recorded_page", params={"index": 0, "url": "y"}))
        self.assertNotIn("until", bounded_wait(steps, 3)["params"])
        self.assertNotIn("until", bounded_wait(self.steps("x", False), 3)["params"])

    def test_page_opened_by_a_click_follows_an_edited_search(self):
        shop = SHOP.as_uri()
        moved = {"type": "navigation", "index": 0, "url": shop + "?q=bez"}
        steps = BrowserRecording("chrome", shop, 1000, events=[click("ara", 1010), {**moved, "time": 1200},
                                                               {**moved, "time": 60000}]).steps()
        pages = [step["params"] for step in steps if step["action"] == "web.recorded_page"]
        self.assertEqual(pages, [{"index": 0, "url": moved["url"], "follow": True}, {"index": 0, "url": moved["url"]}])
        web = Web(headless=True, timeout=5)
        self.addCleanup(web.close)
        web.open("chrome")
        web.navigate(shop)
        search, submit = ([{"kind": "testid", "value": key}] for key in ("search", "search-button"))
        web.perform("write", search, value="defter")
        web.perform("click", submit)
        self.assertTrue(web.recorded_page(**pages[0]).endswith("?q=defter"))
        web.navigate(shop)
        started = time.monotonic()
        self.assertTrue(web.recorded_page(**pages[1]).endswith("?q=bez"))
        self.assertLess(time.monotonic() - started, 2)
        web.perform("focus", search)
        web.departure = web.active().url
        self.assertTrue(web.recorded_page(0, shop.replace("shop", "elements"), follow=True).endswith("elements.html"))

    def test_a_late_window_is_followed_and_a_growing_page_is_scrolled(self):
        with tempfile.TemporaryDirectory() as folder:
            page, opened = Path(folder) / "ana.html", Path(folder) / "yeni.html"
            opened.write_text("<title>Yeni</title>", encoding="utf-8")
            page.write_text("<button data-testid='ac' onclick=\"setTimeout(() => open('yeni.html'), 500)\">Aç</button><script>"
                            "setTimeout(() => document.body.style.height = '4000px', 1200)</script>", encoding="utf-8")
            web = Web(headless=True, timeout=5)
            self.addCleanup(web.close)
            web.open("chrome")
            web.navigate(page.as_uri())
            web.scroll_to([0, 2000])
            self.assertEqual(web.active().evaluate("scrollY"), 2000)
            web.perform("click", [{"kind": "testid", "value": "ac"}])
            self.assertEqual(web.recorded_page(1, opened.as_uri(), follow=True), opened.as_uri())
            web.active().wait_for_timeout(700)
            self.assertEqual(len(web.pages), 2)

    def test_runner_and_python_output_finish_early(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(folder, "Bekleme")
            project.path("resources/late.html").write_text(LATE, encoding="utf-8")
            url = "project:resources/late.html"
            relative = project.create_case("Erken")
            project.save(relative, {**read_json(project.path(relative)), "steps": self.steps(url)})
            events = []
            Runner(project, emit=events.append, headless=True).run(cases=[relative])
            waits = [event for event in events if event["type"] == "step_end" and event["action"] == "runtime.wait"]
            self.assertEqual([event["status"] for event in events if event["type"] == "step_end"],
                             ["PASS", "PASS", "PASS", "PASS", "SKIP", "PASS"])
            self.assertGreater(waits[0]["duration"], .15)
            self.assertLess(waits[0]["duration"], 3)
            code = python_script(self.steps(url), WebCatalog())
            self.assertIn("until=", code)
            runtime = Runtime(project, headless=True, web_session=Web(headless=True, timeout=5))
            started = time.monotonic()
            with runtime.activate():
                exec(compile(code, "<taslak>", "exec"), {})
                self.assertIn("#ok", runtime.web.active().url)
                self.assertLess(time.monotonic() - started, 10)
                started = time.monotonic()
                runtime.action("runtime.wait", params={"seconds": .4, "until": target("missing")})
                self.assertGreaterEqual(time.monotonic() - started, .4)
                runtime.action("runtime.wait", params={"seconds": .3, "until_next": True})


@unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
class RecordingPageTests(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.config = tempfile.TemporaryDirectory()
        self.addCleanup(self.config.cleanup)
        self.app.setOrganizationName("Xtudio Tests")
        self.app.setApplicationName("Recording " + Path(self.config.name).name)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, self.config.name)
        self.open_studio = lambda: Studio()
        self.studio = self.open_studio()
        self.addCleanup(lambda: self.studio.close())
        self.studio.resize(1280, 720)
        self.studio.show()
        self.page, self.inspector = self.studio.recording_page, self.studio.inspector

    def wait_for(self, callback, detail=lambda: ""):
        for _ in range(400):
            if callback():
                return
            QTest.qWait(25)
        self.fail(detail() or self.inspector.status.text())

    def fill(self, name, value):
        editor = self.page.editor.form.fields[name].editor
        editor.selectAll()
        QTest.keyClicks(editor, value)
        self.page.editor.save()

    def test_missing_element_is_repaired_by_picking(self):
        page = self.page
        note = {**new_step("comment", description="Benzersiz seçici bulunamadı · Sepet"), "missing": "contextmenu"}
        page.insert_steps([note], 0)
        self.studio.pages.setCurrentWidget(page)
        page.grid.selectRow(0)
        self.assertIn("seçici bulunamadı", page.editor.note.text())
        page.editor.receive_pick({"id": "sepet1", "tag": "button", "role": "button", "name": "Sepet", "page_url": "https://a.test/",
                                  "locators": [{"kind": "id", "value": "sepet"}]})
        self.assertEqual((page.steps[0]["action"], page.editor.dirty), ("comment", True))
        QTest.mouseClick(page.editor.save_btn, Qt.MouseButton.LeftButton)
        step = page.steps[0]
        self.assertEqual((step["id"], step["action"], step["target"]["locator"]["value"]), (note["id"], "object.right_click", "sepet"))
        self.assertNotIn("missing", step)

    def test_a_point_picked_on_a_drawing_is_kept_in_the_step(self):
        page = self.page
        page.add_step()
        self.studio.pages.setCurrentWidget(page)
        page.editor.receive_pick({"id": "harita1", "tag": "canvas", "role": "", "name": "Çizim alanı", "page_url": "https://a.test/", "at": [150, -50],
                                  "locators": [{"kind": "css", "value": "canvas"}]})
        page.editor.choose("tikla")
        self.assertEqual(page.editor.form.fields["nokta"].value(), "150, -50")
        page.editor.save()
        step = next(step for step in page.steps if step["action"] == "object.click")
        self.assertEqual(step["params"], {"at": "150, -50"})
        self.assertEqual(value_text(step), "Tek tıklama, seçilen noktaya")

    def test_play_waits_for_running_work_and_empty_steps_are_refused(self):
        page, inspector, sent = self.page, self.studio.inspector, []
        page.insert_steps([new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": "https://a.test/"})])
        page.append_step(new_step("object.click", target("q")))
        inspector.send = lambda command, payload=None: sent.append(command)
        inspector.mode = "live"
        page.play()
        self.assertEqual((page.queued, page.running, inspector.mode), (True, False, ""))
        self.assertEqual(inspector.status.text(), "Tarama durduruldu.")
        page.idle()
        self.assertEqual((page.queued, page.running, sent[-1]), (False, True, "replay_begin"))
        page.stop()
        page.add_step()
        page.play()
        self.assertFalse(page.running)
        self.assertEqual(page.grid.currentRow(), len(page.steps) - 1)
        self.assertIn("boş", page.notice)
        page.clear()

    def test_draft_can_go_on_after_a_failed_step(self):
        page = self.page
        for name in ("a", "b"):
            page.insert_steps([new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": "https://a.test/"})])
            page.append_step(new_step("object.click", target(name)))
        self.studio.inspector.send = lambda command, payload=None: None
        first, second = page.steps[-2]["id"], page.steps[-1]["id"]
        for choice, reached in (("continue", True), ("stop", False)):
            self.studio.settings.setValue("draft_failure", choice)
            page.play()
            page.received("replay_begin")
            self.wait_for(lambda: page.index and page.snapshot[page.index - 1]["id"] == first or page.received("replay_step"))
            page.error("Nesne bulunamadı")
            if reached:
                self.wait_for(lambda: page.snapshot[page.index - 1]["id"] == second)
                page.received("replay_step")
                self.wait_for(lambda: not page.running)
                self.assertIn("1 adım hata verdi", page.notice)
            self.assertFalse(page.running)
            self.assertEqual((page.results[first], page.results.get(second)), ("error", "passed" if reached else None))
            self.assertEqual(page.steps[page.grid.currentRow()]["id"], first)
        self.studio.settings.remove("draft_failure")

    def test_inline_editor_order_undo_and_restore(self):
        page = self.page
        page.insert_steps([new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": "https://a.test/"})])
        page.append_step(new_step("object.write", target("q"), {"value": "eski"}))
        self.studio.pages.setCurrentWidget(page)
        self.assertEqual(self.inspector.record_btn.text(), "Kayda devam et")
        self.fill("deger", "seramik kupa")
        self.assertEqual(page.steps[2]["params"]["value"], "seramik kupa")
        self.assertEqual(page.grid.item(2, 3).text(), "“seramik kupa”")
        page.add_wait()
        self.assertEqual(page.steps[3]["action"], "runtime.wait")
        self.fill("sure", "2,4")
        self.assertEqual(page.steps[3]["params"]["seconds"], 2.4)
        self.fill("sure", "uzun")
        self.assertEqual(page.steps[3]["params"]["seconds"], 2.4)
        self.assertIn("sayı", page.editor.form.fields["sure"].error.text())
        self.fill("sure", "2,4")
        QTest.mouseClick(page.up_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(page.steps[2]["action"], "runtime.wait")
        self.assertTrue(page.steps[2]["params"]["until_next"])
        self.assertEqual(Cell(*page.grid.item(2, 3).data(CELL)).wait, "En çok 2,4 saniye")
        page.editor.form.fields["sonraki_nesneyi_bekle"].editor.click()
        self.assertTrue(page.steps[2]["params"]["until_next"])
        QTest.mouseClick(page.editor.save_btn, Qt.MouseButton.LeftButton)
        self.assertFalse(page.steps[2]["params"]["until_next"])
        self.assertEqual(Cell(*page.grid.item(2, 3).data(CELL)).wait, "2,4 saniye")
        page.grid.drop(2, 4)
        self.assertEqual(page.steps[3]["action"], "runtime.wait")
        page.delete()
        self.assertEqual(len(page.steps), 3)
        QTest.mouseClick(self.studio.caption.undo, Qt.MouseButton.LeftButton)
        self.assertEqual(len(page.steps), 4)
        page.clear()
        self.assertEqual(page.steps, [])
        page.undo()
        kept = [step["id"] for step in page.steps]
        self.studio.close()
        self.studio = self.open_studio()
        self.assertEqual([step["id"] for step in self.studio.recording_page.steps], kept)
        self.studio.recording_page.clear()

    def test_record_continue_play_and_transfer(self):
        page, inspector = self.page, self.inspector
        self.inspector.url.setText(SHOP.as_uri())
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(folder, "Kayıt")
            self.studio.open_project(project.root)
            self.inspector.url.setText(SHOP.as_uri())
            self.studio.record()
            self.wait_for(lambda: page.recording)
            self.assertIs(self.studio.pages.currentWidget(), page)
            self.assertEqual(page.title.text(), "Kaydediliyor")
            self.assertFalse(page.play_btn.isEnabled())
            base = {"index": 0, "page_url": SHOP.as_uri()}
            started = inspector.recording.started
            inspector.collect_recording([click("search", started + 10, **base, locators=[{"kind": "testid", "value": "search"}])])
            self.assertEqual(len(page.steps), 3)
            QTest.mouseClick(inspector.record_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: not page.recording and not inspector.mode)
            self.assertEqual(page.title.text(), "Kaydedildi")
            self.assertEqual((self.studio.footer.next_btn.isVisible(), self.studio.footer.next_btn.text()), (True, "Teste aktar"))
            before = [step["id"] for step in page.steps]
            QTest.mouseClick(inspector.record_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: page.recording)
            inspector.collect_recording([click("none", inspector.recording.started + 10, **base,
                                               locators=[{"kind": "testid", "value": "not-there"}])])
            QTest.mouseClick(inspector.record_btn, Qt.MouseButton.LeftButton)
            self.wait_for(lambda: not page.recording and not inspector.mode)
            self.assertEqual([step["id"] for step in page.steps[:3]], before)
            self.assertEqual([step["action"] for step in page.steps[3:]], ["object.click"])
            page.steps[3]["timeout"] = .4
            page.play()
            self.wait_for(lambda: not page.running, page.feedback.text)
            self.assertEqual(page.results[page.steps[2]["id"]], "passed")
            self.assertEqual(page.results[page.steps[3]["id"]], "error")
            self.assertIn("bulunamadı", page.notes[page.steps[3]["id"]])
            self.assertEqual(page.grid.rowHeight(3), page.grid.rowHeight(2))
            page.grid.selectRow(3)
            page.delete()
            page.play()
            self.wait_for(lambda: not page.running, page.feedback.text)
            self.assertEqual(page.feedback.text(), "Taslak başarıyla çalıştı.")
            second = page.grid.rowViewportPosition(2)
            self.assertIsNone(page.grid.mark_at(QPoint(200, second + 4)))
            self.assertEqual(page.grid.mark_at(QPoint(10, second + 4)), 2)
            QTest.mouseClick(page.grid.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(10, second + 4))
            self.assertEqual((page.steps[2]["breakpoint"], page.grid.stops), (True, {2}))
            page.play()
            self.wait_for(lambda: page.paused, page.feedback.text)
            self.assertEqual((page.title.text(), page.play_btn.text(), page.grid.waiting), ("Durakta bekliyor", "Devam et", 2))
            self.assertNotIn(page.steps[2]["id"], page.results)
            page.stop()
            page.toggle("finish", 1)
            page.play()
            self.wait_for(lambda: not page.running, page.feedback.text)
            self.assertEqual(page.feedback.text(), "Taslak 2. adımda bitti, sonraki adımlar çalışmadı.")
            page.toggle_mark("finish", 2)
            page.play()
            self.wait_for(lambda: page.paused, page.feedback.text)
            page.play()
            self.wait_for(lambda: not page.running, page.feedback.text)
            self.assertEqual(page.results[page.steps[2]["id"]], "passed")
            QTest.mouseClick(page.grid.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(10, second + 4))
            self.assertEqual((page.grid.stops, page.grid.ends), (set(), set()))
            QTimer.singleShot(0, lambda: QApplication.activeModalWidget().accept_btn.click())
            page.transfer()
            self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
            editor = self.studio.current_editor()
            self.assertEqual(editor.data["name"], "Yeni senaryo")
            stored = read_json(project.path(editor.relative))["steps"]
            self.assertEqual([step["action"] for step in stored], ["web.open", "web.navigate", "object.click"])
            self.assertEqual(page.title.text(), "Taslak teste aktarıldı")
            self.assertTrue(self.studio.transfer_steps(page.draft.copies(), editor.relative, ""))
            self.assertEqual(len(read_json(project.path(editor.relative))["steps"]), 6)
            self.studio.close_project()
