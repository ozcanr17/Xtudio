import ast
import re
import unittest

from app.bootstrap import ROOT, prepare
prepare()

from automation import errors
from automation.diagnosis import OWNER, OWNERS, SOURCES, EITHER, diagnose, origin
from automation.messages import PREFIX, describe, explain
from app.projects.project import new_step

ENGLISH = re.compile(r"\b(the|must|not|requires?|invalid|unknown|cannot|could|missing|select|between|already|expected|unsupported)\b", re.IGNORECASE)
QUIET = {"Cancelled", "Finished", "NotImplementedError", "SystemExit", "StopIteration", "AttributeError", "KeyError"}
TOLD = {"StepError", "ComputerError", "TargetError", "Mismatch", "ProjectError", "ValueError", "MissingTarget", "AmbiguousTarget", "NoPage", "StillThere"}
CAUGHT = {"DPAPI", "element is not editable"}


def text_of(node):
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else ""
    if isinstance(node, ast.JoinedStr):
        return "".join((text_of(part.value) if isinstance(part.value, ast.IfExp) else "") or "7" if isinstance(part, ast.FormattedValue) else part.value for part in node.values)
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and node.args:
        return text_of(node.args[0]).replace("{}", "7")
    if isinstance(node, ast.IfExp):
        return text_of(node.body)
    return ""


def raised():
    for folder in ("automation", "app"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
                    kind, text = getattr(node.exc.func, "id", ""), text_of(node.exc.args[0])
                    if kind and text and kind not in QUIET and text not in CAUGHT:
                        yield f"{path.relative_to(ROOT).as_posix()}:{node.lineno}", kind, text


class MessageTests(unittest.TestCase):
    def test_every_raised_message_is_turkish(self):
        found = list(raised())
        self.assertGreater(len(found), 250)
        loose = {"app/projects/project.py"}
        left = [(place, text, explain(text)) for place, _, text in found if ENGLISH.search(explain(text)) and not (place.split(":")[0] in loose and re.fullmatch(r"7: 7|7 7 reference: 7+", text))]
        self.assertEqual(left, [])

    def test_every_failure_names_its_source_and_a_remedy(self):
        step, blank = new_step("object.click"), []
        for place, kind, text in raised():
            if place.startswith("automation/") and kind in TOLD:
                found = diagnose(step, {"status": "ERROR", "message": f"{kind}: {text}"})
                if found["source"] == "unknown" and kind not in {"StillThere", "MissingTarget"} or not found["advice"]:
                    blank.append((place, kind, text, found["source"]))
        self.assertEqual(blank, [])

    def test_the_source_follows_the_kind_of_error(self):
        step = new_step("object.click")
        for kind, wanted in (("StepError", "test"), ("ProjectError", "test"), ("ComputerError", "computer"), ("TargetError", "target"), ("TypeError", "app"), ("Frozen", "target")):
            with self.subTest(kind):
                self.assertEqual(origin(diagnose(step, {"status": "ERROR", "message": f"{kind}: deneme"})), OWNERS[wanted])
        self.assertEqual(origin({"source": "object", "passed": None}), OWNERS["test"])
        self.assertEqual(origin({"source": "object", "passed": "2026-12-01T10:00:00+00:00"}), OWNERS["target"])
        self.assertEqual(set(SOURCES), set(OWNER) | EITHER | (set(OWNERS) - {"target"}))

    def test_the_kind_of_error_is_not_shown(self):
        kinds = [name for name, value in vars(errors).items() if isinstance(value, type) and issubclass(value, errors.AutomationError) and value is not errors.AutomationError
                 and not issubclass(value, errors.Cancelled)]
        self.assertGreater(len(kinds), 8)
        for kind in kinds:
            with self.subTest(kind):
                self.assertTrue(PREFIX.match(f"{kind}: x"))
        story = describe("StepError: Bu nesnede seçenek yok. Bir liste seç.")
        self.assertEqual((story.cause, story.advice, story.detail), ("Bu nesnede seçenek yok.", ("Bir liste seç.",), ""))

    def test_validation_keeps_the_details(self):
        self.assertEqual(explain("missing script test_cases/a.py"), "dosya bulunamadı: test_cases/a.py")
        self.assertEqual(explain("Resource still in use: test_cases/a.json"),
                         "Başka kayıtlar kullanıyor: test_cases/a.json. Önce oradan kaldır.")


if __name__ == "__main__":
    unittest.main()
