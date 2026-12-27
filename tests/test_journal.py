import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from app import journal
from automation.leftovers import DAY, sweep


class JournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(journal.stop)
        self.folder = Path(folder.name)

    def text(self):
        return (self.folder / journal.FILE).read_text(encoding="utf-8")

    def test_the_log_says_when_and_how_serious(self):
        journal.start(self.folder)
        journal.LOG.warning("Dosya açılamadı")
        first, last = self.text().splitlines()
        self.assertRegex(first, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  INFO     Xtudio ")
        self.assertIn("WARNING  Dosya açılamadı", last)

    def test_the_log_never_grows_without_end(self):
        with patch.object(journal, "SIZE", 2000):
            journal.start(self.folder)
            for number in range(400):
                journal.LOG.info("satır %s", number)
        files = sorted(self.folder.glob("xtudio.log*"))
        self.assertEqual(len(files), journal.KEPT + 1)
        self.assertLess(max(file.stat().st_size for file in files), 2100)
        self.assertIn("satır 399", self.text())

    def test_a_second_window_does_not_stop_the_log(self):
        with patch.object(journal, "SIZE", 500), (self.folder / journal.FILE).open("a", encoding="utf-8"):
            journal.start(self.folder)
            for number in range(60):
                journal.LOG.info("satır %s", number)
            self.assertIn("satır 59", self.text())

    def test_secrets_are_not_written(self):
        journal.start(self.folder)
        journal.LOG.error("%s", "password=abc123 {'token': 'zxcv99'} Authorization: Bearer qwe777 parola: gizli1")
        for secret in ("abc123", "zxcv99", "qwe777", "gizli1"):
            self.assertNotIn(secret, self.text())

    def test_only_the_last_reports_stay(self):
        for number in range(25):
            (self.folder / f"{journal.REPORT} 2025-01-01 00.00.{number:02}.txt").write_text("eski", encoding="utf-8")
        try:
            raise RuntimeError("deneme")
        except RuntimeError as error:
            path = journal.report(self.folder, RuntimeError, error, error.__traceback__, "tests")
        self.assertTrue(path.is_file())
        self.assertEqual(len(list(self.folder.glob(f"{journal.REPORT} *.txt"))), journal.REPORTS)


class LeftoverTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def folder(self, name, age):
        place = self.root / name
        place.mkdir()
        (place / "dosya.txt").write_text("x", encoding="utf-8")
        os.utime(place, (time.time() - age,) * 2)
        return place

    def test_only_old_folders_of_the_app_are_removed(self):
        old, fresh, other = self.folder("rpa-browser-abc", DAY * 2), self.folder("rpa-browser-yeni", 60), self.folder("baskasinin", DAY * 9)
        self.assertEqual(sweep(self.root), 1)
        self.assertEqual([place.exists() for place in (old, fresh, other)], [False, True, True])

    def test_a_folder_in_use_is_left_alone(self):
        old = self.folder("xtudio-text-abc", DAY * 2)
        with (old / "dosya.txt").open("a", encoding="utf-8"):
            self.assertEqual(sweep(self.root), 0)
            self.assertTrue((old / "dosya.txt").is_file())


if __name__ == "__main__":
    unittest.main()
