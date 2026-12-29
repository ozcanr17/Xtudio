import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

import cv2
import numpy as np

from app.projects.project import new_step, read_json
from app.ui.components.picture_view import PictureView
from app.ui.steps.result_sheet import ResultSheet, told
from automation.errors import MissingTarget
from automation.reporting import page, told_short
from automation.runner import Runner
from test_feedback import StudioCase


class WantedTests(StudioCase):
    def failed_step(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        source = Path(folder.name) / "kaydet.png"
        cv2.imwrite(str(source), np.full((40, 90, 3), (40, 160, 60), np.uint8))
        self.project.import_image(source, "kaydet")
        relative = self.project.create_case("Aranan")
        self.project.save(relative, {**read_json(self.project.path(relative)), "steps": [new_step("object.click", "images.kaydet", timeout=1)]})
        from automation.vision import Vision
        with patch.object(Vision, "perform", side_effect=MissingTarget("Image did not reach visible: kaydet. Closest match: 40%")):
            report, _ = Runner(self.project, emit=lambda event: None, headless=True).run(cases=[relative])
        return report, report["cases"][0]["steps"][0]

    def test_the_searched_picture_is_kept_with_the_result(self):
        report, step = self.failed_step()
        self.assertEqual([(item["name"], item["kind"]) for item in step["wanted"]], [("kaydet", "image")])
        kept = self.project.path(step["wanted"][0]["picture"])
        self.assertTrue(kept.is_file())
        self.assertIn("kaydet", told_short(step))
        document = page({**report, "root": str(self.project.root)}, self.project.path("reports"))
        self.assertIn(kept.name, document)
        self.assertIn("Aranan: kaydet", document)
        sheet = ResultSheet(self.studio, step["description"], step["status"], message=step["message"], **told(step, self.project))
        self.addCleanup(sheet.deleteLater)
        self.assertEqual([view.path for view in sheet.findChildren(PictureView)], [str(kept)])


del StudioCase

if __name__ == "__main__":
    unittest.main()
