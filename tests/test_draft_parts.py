import unittest
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtTest import QTest

from app.projects.project import new_step, read_json
from app.browser.browser_targets import browsers
from automation.steps import SHARED
from test_feedback import StudioCase

PAGE = "<title>Say</title><button data-testid='say' onclick='this.innerText = +this.innerText + 1'>0</button>"


def place(value="say"):
    return {"engine": "web", "locator": {"kind": "testid", "value": value}}


class DraftPartTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.page = self.studio.recording_page
        self.studio.pages.setCurrentWidget(self.page)

    def wait_for(self, callback):
        for _ in range(1600):
            if callback():
                return
            QTest.qWait(25)
        self.fail(self.page.feedback.text())

    def play(self, *rows, partial="selection"):
        if rows:
            self.page.grid.selectRow(rows[0])
            self.page.grid.select_rows(rows[0], rows[-1])
            self.page.run_part(partial)
        else:
            self.page.play()
        self.wait_for(lambda: not self.page.running)
        return [self.page.results.get(step["id"]) for step in self.page.steps]

    def read(self, value):
        return new_step("assert.text", place(), params={"expected": value})

    @unittest.skipUnless(any(channel == "chrome" for channel, _ in browsers()), "Installed Chrome is unavailable")
    def test_chosen_steps_go_on_from_the_page_that_is_open(self):
        path = self.project.path("resources/say.html")
        path.parent.mkdir(exist_ok=True)
        path.write_text(PAGE, encoding="utf-8")
        page = self.page
        page.set_steps([new_step("web.open", params={"browser": "chrome"}), new_step("web.navigate", params={"url": "project:resources/say.html"}),
                        new_step("object.click", place()), self.read("2")])
        page.steps[3]["timeout"] = .4
        self.assertEqual(self.play(2), [None, None, "passed", None], page.feedback.text())
        self.assertIn("Seçtiğin", page.feedback.text())
        self.assertEqual(self.play(2, 3), [None, None, "passed", "passed"], page.notes)
        self.assertEqual(self.play(3, partial="from"), [None, None, None, "passed"], page.notes)
        self.assertEqual(self.play(), ["passed", "passed", "passed", "error"])

        page.grid.selectRow(2)
        page.grid.select_rows(2, 3)
        with patch("app.ui.steps.step_list.prompt_text", return_value=("Say", True)):
            page.make_shared()
        self.assertEqual([step["action"] for step in page.steps], ["web.open", "web.navigate", SHARED])
        self.assertEqual(page.step_names().object(page.steps[2]), "Say")
        relative, data = self.project.lookup("shared_steps", page.steps[2]["params"]["shared"])
        self.assertEqual([step["action"] for step in data["steps"]], ["object.click", "assert.text"])
        self.assertEqual(self.play()[-1], "error")
        self.assertIn("“Say” adım setinin 2. adımı", page.notes[page.steps[2]["id"]])
        data = read_json(self.project.path(relative))
        data["steps"][1]["params"]["expected"] = "1"
        self.project.save(relative, data)
        self.assertEqual(self.play(), ["passed"] * 3, page.notes)
        labels = [entry[0] for entry in (*page.extra_commands(), *page.run_commands())]
        for label in ("Adım setini aç", "Tüm ayarlar…", "Yalnız seçili adımları çalıştır"):
            self.assertIn(label, labels)
        page.open_shared(page.steps[2]["params"]["shared"])
        self.assertEqual(self.studio.current_editor().relative, relative)

    def test_a_draft_without_web_steps_opens_no_browser(self):
        sent = []
        self.page.set_steps([new_step("runtime.log", params={"message": "a"}), new_step("runtime.log", params={"message": "b"})])
        send = self.studio.inspector.send
        with patch.object(self.studio.inspector, "send", side_effect=lambda command, payload=None: (sent.append(payload), send(command, payload))):
            self.assertEqual(self.play(), ["passed", "passed"], self.page.notes)
        self.assertTrue(sent[0]["browserless"])
        self.assertEqual(self.play(1), [None, "passed"])


del StudioCase

if __name__ == "__main__":
    unittest.main()
