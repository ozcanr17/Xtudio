import ast
import importlib
import inspect
import unittest

from app.bootstrap import ROOT, prepare

prepare()

from PySide6.QtCore import QObject


def assigned(node):
    for item in ast.walk(node):
        targets = item.targets if isinstance(item, ast.Assign) else []
        for target in targets:
            for part in target.elts if isinstance(target, ast.Tuple) else [target]:
                if isinstance(part, ast.Attribute) and isinstance(part.value, ast.Name) and part.value.id == "self":
                    yield part.attr


KNOWN = {"CatalogTree.collapsed", "Editor.layout", "ObjectPanel.scroll", "StepPanel.scroll", "Studio.actions"}


class QtNameTests(unittest.TestCase):
    def test_no_attribute_hides_a_qt_method(self):
        hidden = []
        for path in ROOT.glob("app/ui/**/*.py"):
            module = importlib.import_module(".".join(path.relative_to(ROOT).with_suffix("").parts))
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                owner = getattr(module, node.name, None) if isinstance(node, ast.ClassDef) else None
                if not inspect.isclass(owner):
                    continue
                families = [kind for kind in [owner, *owner.__subclasses__()] if issubclass(kind, QObject)]
                bases = {base for kind in families for base in kind.__mro__ if base.__module__.startswith("PySide6")}
                hidden += [f"{owner.__name__}.{name}" for name in set(assigned(node)) if any(callable(vars(base).get(name)) for base in bases)]
        self.assertEqual(sorted(set(hidden) - KNOWN), [])


if __name__ == "__main__":
    unittest.main()
