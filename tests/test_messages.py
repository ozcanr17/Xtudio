import re
import unittest

from app.bootstrap import ROOT, prepare
prepare()

from automation.messages import explain

ENGLISH = re.compile(r"\b(the|must|not|requires?|invalid|unknown|cannot|could|missing|select|between|already)\b", re.IGNORECASE)
RAISED = re.compile(r'raise ProjectError\(f?"([^"]+)"')


class MessageTests(unittest.TestCase):
    def test_storage_and_runner_errors_are_turkish(self):
        shown = [text for name in ("app/projects/project.py", "automation/runner.py", "automation/runtime.py")
                 for text in RAISED.findall((ROOT / name).read_text(encoding="utf-8")) if ENGLISH.search(text)]
        self.assertGreater(len(shown), 25)
        internal = re.compile(r"case mode|window operation|Configuration|must be a JSON object|Setup and teardown|partial run")
        left = [text for text in shown if not internal.search(text) and ENGLISH.search(explain(re.sub(r"{[^}]*}", "x", text)))]
        self.assertEqual(left, [])

    def test_validation_keeps_the_details(self):
        self.assertEqual(explain("missing script test_cases/a.py"), "dosya bulunamadı: test_cases/a.py")
        self.assertEqual(explain("Resource still in use: test_cases/a.json"),
                         "Başka kayıtlar kullanıyor: test_cases/a.json. Önce oradan kaldırın.")


if __name__ == "__main__":
    unittest.main()
