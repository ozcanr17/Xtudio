import copy
import json
import os
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import test_results as base

from automation.errors import AutomationError
from automation.vision import image_agreement, read_image
from automation.web import Web

PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>{0}</title><body style="margin:0;height:3000px"><h1>{0}</h1>
<p style="margin:300px 0 0 40.4px;width:127.3px;height:90px;background:linear-gradient(45deg,#d33,#36c)" id="resim"></p><input id="ara" style="margin-top:1200px" value="eski">
<script>if(location.hash)addEventListener('scroll',()=>{{const i=document.getElementById('ara');if(i.value!=='eski')return;const y=document.createElement('input');y.id='ara';y.value='yeni';i.replaceWith(y)}});</script></html>"""


@unittest.skipUnless(base.CHROME, "Installed Chrome is unavailable")
class SteadyPageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("Bir", "İki"):
            (self.root / f"{name}.html").write_text(PAGE.format(name), encoding="utf-8")
        self.web = Web(headless=True, timeout=5)
        self.web.open()
        self.addCleanup(self.web.close)

    def address(self, name, mark=""):
        return (self.root / f"{name}.html").as_uri() + mark

    def test_an_object_picture_is_the_same_without_resizing_the_page(self):
        self.web.navigate(self.address("Bir"))
        self.web.viewport(900, 700)
        page, spot = self.web.active(), {"kind": "css", "value": "#resim"}
        page.locator("#resim").screenshot(path=self.root / "eski.png")
        with patch("playwright.sync_api.Locator.screenshot", side_effect=AssertionError):
            self.web.perform("screenshot", [spot], value=str(self.root / "yeni.png"))
        first, second = (read_image(self.root / name)[:, :, :3] for name in ("eski.png", "yeni.png"))
        self.assertEqual(first.shape, second.shape)
        self.assertEqual(image_agreement(first, second), 100)

    def test_going_back_waits_for_the_page_and_says_when_there_is_none(self):
        self.web.navigate(self.address("Bir"))
        with self.assertRaisesRegex(AutomationError, "Geri dönülecek"):
            self.web.history("back")
        self.web.navigate(self.address("İki"))
        self.assertEqual(self.web.history("back"), self.web.active().url)
        self.assertEqual(self.web.active().title(), "Bir")
        self.web.history("forward")
        self.assertEqual(self.web.active().title(), "İki")
        with self.assertRaisesRegex(AutomationError, "sonraki sayfa"):
            self.web.history("forward")

    def test_an_object_the_page_replaces_is_found_again(self):
        self.web.navigate(self.address("Bir", "#degisen"))
        self.web.perform("write", [{"kind": "css", "value": "#ara"}], value="kupa", highlight=True, timeout=5)
        self.assertEqual(self.web.active().locator("#ara").input_value(), "kupa")


class DividedRunsTests(base.ResultsPageTests):
    test_results_are_filtered_run_again_and_deleted = None

    def past(self, report, days):
        fresh, started = copy.deepcopy(report), datetime.now().astimezone() - timedelta(days=days)
        fresh.update(id=uuid.uuid4().hex, started=started.isoformat(timespec="milliseconds"))
        path = self.project.path(f"reports/{fresh['id']}.json")
        path.write_text(json.dumps(fresh), encoding="utf-8")
        os.utime(path, (started.timestamp(),) * 2)

    def test_many_runs_are_divided_into_days_and_months(self):
        page = self.page
        report = json.loads(Path(page.records[0]["path"]).read_text(encoding="utf-8"))
        for days in (1, 1):
            self.past(report, days)
        page.refresh()
        self.assertFalse(any(page.is_span(line) for line in page.lines))
        for days in (1, 1, 3, 3, 3, 40, 40, 80, 80):
            self.past(report, days)
        page.refresh()
        fresh, whole = len(page.records) - 11, len(page.records)
        heads = [page.line_cell(*line).text for line in page.lines if page.is_span(line)]
        self.assertEqual((heads[:2], len(heads), len(page.lines)), (["Bugün", "Dün"], 5, 5 + fresh))
        page.clicked(fresh + 1)
        self.assertEqual(len(page.lines), 5 + fresh + 4)
        page.clicked(0)
        self.assertEqual(len(page.lines), 5 + 4)
        page.list.selectRow(1)
        self.assertEqual((len(page.chosen()), page.record), (4, None))
        with patch("app.ui.pages.results_page.ask", return_value=True):
            page.remove()
        self.assertEqual(len(page.records), whole - 4)
        self.assertFalse(any(page.is_span(line) for line in page.lines))


if __name__ == "__main__":
    unittest.main()
