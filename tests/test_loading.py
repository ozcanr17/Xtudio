import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

from app.bootstrap import ROOT

ENTRANCES = ("automation.__main__", "automation.inspection", "automation.web", "automation.runner", "automation.operations", "automation.awaiting",
             "app.scheduled", "app.run_notice", "app.browser.inspector_backend", "app.browser.web_recording", "app.ui.components.run_card", "app.ui.shell.studio")


def loaded(name):
    return subprocess.run([sys.executable, "-c", f"from app.bootstrap import prepare\nprepare()\nimport {name}"], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class LoadingTests(unittest.TestCase):
    def test_every_entrance_loads_on_its_own(self):
        with ThreadPoolExecutor(4) as pool:
            for name, done in zip(ENTRANCES, pool.map(loaded, ENTRANCES)):
                with self.subTest(name):
                    self.assertEqual(done.returncode, 0, done.stderr[-600:])
