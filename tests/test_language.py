import ast
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from app.bootstrap import ROOT, prepare
prepare()

from PySide6.QtWidgets import QApplication

from app.language import tr
from automation.labels import ACTION_NAMES, FIELD_NAMES, OBJECT_OPERATIONS, STATUS_NAMES
from automation.messages import ADVICE, RULES

ENGLISH = json.loads((ROOT / "app/english.json").read_text(encoding="utf-8"))
NAMES = '''
from app.bootstrap import prepare
prepare()
import json
from automation.operations import registry
print(json.dumps([[name, [[field.name, [choice[0] for choice in field.choices]] for field in operation.fields]]
                  for name, operation in registry().items()]))
'''
SCREEN = '''
import tempfile
from app.bootstrap import prepare
prepare()
from PySide6.QtWidgets import QApplication, QWidget
from app.projects.project import Project
from app.ui.pages.browser_preferences import StudioPreferences
from app.ui.shell.studio import Studio
application = QApplication([])
with tempfile.TemporaryDirectory() as folder:
    project = Project.create(folder, "Shop")
    case = project.create_case("Search")
    studio = Studio()
    studio.show()
    studio.open_project(project.root)
    studio.open_editor(case)
    settings = StudioPreferences(studio)
    for widget in application.allWidgets():
        for name in ("text", "placeholderText", "accessibleName", "toolTip", "windowTitle"):
            if callable(getattr(widget, name, None)):
                print(ascii(str(getattr(widget, name)())))
        for action in QWidget.actions(widget):
            print(ascii(action.text()))
    settings.deleteLater()
    studio.close()
'''


def written():
    code = {node.value for root in ("app", "automation", "scripts") for path in (ROOT / root).rglob("*.py")
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    pages = "\n".join(path.read_text(encoding="utf-8", errors="replace") for root in ("app", "automation", "examples")
                      for path in (ROOT / root).rglob("*") if path.suffix in {".js", ".html", ".css"})
    return lambda text: text in code or text in pages


def run(code, language):
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60,
                            stdin=subprocess.DEVNULL, env={**os.environ, "RPA_STUDIO_LANGUAGE": language, "PYTHONIOENCODING": "utf-8"})
    if result.returncode:
        raise AssertionError(result.stderr)
    return result.stdout


class LanguageTests(unittest.TestCase):
    def test_no_translation_is_left_without_its_text(self):
        used = written()
        self.assertEqual([text for text in ENGLISH if not used(text)], [])

    def test_every_text_has_an_english_counterpart(self):
        texts = {value for names in (ACTION_NAMES, OBJECT_OPERATIONS, FIELD_NAMES, STATUS_NAMES) for value in names.values()}
        texts |= {message for _, message in RULES} | {line for _, lines in ADVICE for line in lines}
        for path in [*ROOT.glob("app/**/*.py"), *ROOT.glob("automation/*.py")]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr" and node.args:
                    if isinstance(node.args[0], ast.Constant):
                        texts.add(node.args[0].value)
        self.assertEqual(sorted(texts - set(ENGLISH)), [])
        self.assertEqual([key for key, value in ENGLISH.items() if key.count("{") != value.count("{")], [])

    def test_english_forms(self):
        with patch("app.language.translations", return_value=ENGLISH), patch("app.language.language", return_value="en"):
            self.assertEqual([tr("{} adım", count) for count in (0, 1, 2, 11)], ["0 steps", "1 step", "2 steps", "11 steps"])
            self.assertEqual(tr("Bağlantı"), "Link")
        self.assertEqual((tr("{} adım", 1), tr("Bağlantı")), ("1 adım", "Bağlantı"))

    def test_code_names_do_not_depend_on_the_language(self):
        self.assertEqual(run(NAMES, "en"), run(NAMES, "tr"))

    def test_english_window_shows_no_turkish(self):
        shown = {ast.literal_eval(line) for line in run(SCREEN, "en").splitlines() if line[:1] in "'\""}
        self.assertTrue({"Objects", "Record", "Tests", "Save settings", "Add the first step"} <= shown, sorted(shown)[:80])
        self.assertEqual([text for text in shown if set(text) & set("çğıöşüÇĞİÖŞÜ") and text != "Türkçe"], [])

    def test_changing_the_language_offers_to_reopen(self):
        from app.ui.pages.browser_preferences import StudioPreferences
        from app.ui.shell.studio import Studio
        application = QApplication.instance() or QApplication([])
        studio = Studio()
        self.addCleanup(studio.close)
        for wanted, answer, reopened in (("tr", True, 0), ("en", False, 0), ("en", True, 1)):
            dialog = StudioPreferences(studio)
            dialog.language.setCurrentIndex(dialog.language.findData(wanted))
            with patch("app.ui.pages.browser_preferences.ask", return_value=answer) as asked, patch.object(studio, "relaunch") as relaunch:
                dialog.save()
            self.assertEqual((asked.called, relaunch.call_count), (wanted == "en", reopened))
        with patch("app.ui.shell.studio.QProcess.startDetached") as started:
            studio.relaunch()
        self.assertEqual(started.call_args.args[1], [str(ROOT / "main.py")])
        self.assertFalse(studio.isVisible())
        studio.settings.setValue("language", "tr")
        application.processEvents()
