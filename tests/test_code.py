import copy
import tempfile
import unittest
from pathlib import Path

from app.code_completion import Completer
from app.projects.project import Project, new_id, new_step, read_json
from automation.names import CodeNames
from automation.script import IssueError, generate, parse, reconcile, render


def saved(project, key, role, tag, name, **metadata):
    relative = project.capture_object("web", key, {"kind": "testid", "value": key}, {"name": name, "role": role, "tag": tag, **metadata})
    return read_json(project.path(relative))["id"]


class CodeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "Mağaza")
        page = "https://magaza.example.com/"
        self.search = saved(self.project, "ana_sayfa.arama_alani", "searchbox", "input", "Arama alanı", page_url=page)
        self.button = saved(self.project, "ana_sayfa.ara_dugmesi", "button", "button", "Ara")
        self.password = saved(self.project, "ana_sayfa.parola", "textbox", "input", "Parola", sensitive=True)
        self.sort = saved(self.project, "sonuclar.siralama", "combobox", "select", "Sıralama")
        embedded = {"engine": "web", "locator": {"kind": "css", "value": "#x"}, "alternatives": []}
        self.steps = [
            {**new_step("web.navigate", params={"url": page}), "timeout": 30},
            {**new_step("object.write", self.search, {"value": "seramik \"kupa\"\nçğ"}), "description": "Kupa yaz", "retries": 2},
            new_step("object.append", self.search, {"value": ""}),
            {**new_step("object.write", self.password, {"value": "acik-parola"})},
            new_step("object.double_click", self.button),
            {**new_step("assert.disabled", self.button, {"soft": True}), "breakpoint": True},
            new_step("assert.text", self.button, {"expected": "Ara"}),
            new_step("object.select", self.sort, {"value": ["a", "b"], "by": "value"}),
            {**new_step("object.click", embedded), "object_name": "Seramik kupa", "catalog_id": "c1", "measured": 1.5},
            {**new_step("comment"), "description": "Tek satır"}, {**new_step("comment"), "description": "İki\nsatır"},
            {**new_step("comment"), "description": ""},
            {**new_step("runtime.wait", params={"seconds": .5, "until_next": True}), "enabled": False},
            {**new_step("object.read_text", self.button), "store": "metin"},
            new_step("runtime.set", params={"name": "ad", "value": {"a": [1, None, True]}}),
            new_step("web.open", params={"browser": "chrome"}), new_step("library.call", "ornek.islev", {"args": [1], "kwargs": {}}),
            new_step("object.click", "web.yok"),
            new_step("assert.attribute", self.button, {"value": "href", "expected": "x", "fazla": 1}),
        ]

    def names(self, steps=None):
        names = CodeNames(self.project)
        names.add_steps(self.steps if steps is None else steps)
        return names

    def apply(self, source, steps=None, removed=None):
        names = self.names()
        statements, issues = parse(source, names)
        self.assertEqual([(item.line, item.message) for item in issues], [])
        return reconcile(self.steps if steps is None else steps, statements, names, new_id, self.fail, removed)

    def test_design_spelling(self):
        lines = generate("Ürün arama", self.steps, self.names()).splitlines()
        self.assertEqual(lines[0], "def test_urun_arama():")
        self.assertEqual(lines[1], '    ana_sayfa.ac("https://magaza.example.com/", zaman_asimi=30)')
        self.assertIn('    ana_sayfa.ara_dugmesi.tikla(tur="cift")', lines)
        self.assertIn("    ana_sayfa.ara_dugmesi.durumu_kontrol_et(Durum.DEVRE_DISI, devam_et=True)", lines)
        self.assertIn('    ana_sayfa.ara_dugmesi.metni_kontrol_et("Ara", karsilastirma="esit")', lines)
        self.assertIn("    seramik_kupa.tikla()", lines)
        self.assertNotIn("acik-parola", "\n".join(lines))

    def test_unchanged_code_changes_nothing(self):
        before = copy.deepcopy(self.steps)
        self.assertEqual(self.apply(generate("T", self.steps, self.names())), before)
        self.assertEqual(self.apply(generate("T", [], self.names()), []), [])

    def test_every_action_survives_the_round_trip(self):
        from automation.actions import ACTIONS
        steps = []
        for action, definition in ACTIONS.items():
            target = self.button if definition.target == "object" else "hedef" if definition.target else ""
            steps.append(new_step(action, target, {param: 1 for param in definition.params if param != "soft"}))
        source = generate("T", steps, self.names())
        self.assertEqual(self.apply(source, steps), steps)
        rebuilt = self.apply(source, [])
        for old, new in zip(steps, rebuilt, strict=True):
            with self.subTest(old["action"]):
                self.assertEqual((new["action"], new["target"]), (old["action"], old["target"]))
                self.assertEqual({key: new["params"].get(key) for key in old["params"]}, old["params"])

    def test_edits_keep_identity_and_hidden_fields(self):
        steps = self.steps[:9]
        source = generate("T", steps, self.names())
        lines = source.splitlines()
        edited = "\n".join([*lines[:2], lines[2][:-1] + ", zaman_asimi=7)", "", *lines[3:]]) + "\n"
        result = self.apply(edited, steps)
        self.assertEqual([item["id"] for item in result], [item["id"] for item in steps])
        self.assertEqual({**steps[1], "timeout": 7}, result[1])
        secret = self.apply(source.replace("gizli_deger", "gizli_deger, zaman_asimi=3"), steps)
        self.assertEqual((secret[3]["params"]["value"], secret[3]["timeout"]), ("acik-parola", 3))
        moved = self.apply("\n".join([*lines[:2], *lines[3:], lines[2]]) + "\n", steps)
        self.assertEqual(moved, [steps[0], *steps[2:], steps[1]])
        added = self.apply("\n".join([*lines[:5], "    ana_sayfa.ara_dugmesi.tikla()", *lines[5:]]) + "\n", steps)
        known = {step["id"] for step in steps}
        self.assertEqual([item for item in added if item["id"] in known], steps)
        self.assertEqual((added[4]["action"], added[4]["target"]), ("object.click", self.button))
        removed = {}
        shorter = self.apply("\n".join([*lines[:2], *lines[3:]]) + "\n", steps, removed)
        self.assertEqual(len(shorter), 8)
        self.assertEqual(self.apply(source, shorter, removed), steps)

    def test_unsupported_lines_are_explained(self):
        cases = {"for x in range(3):\n    ana_sayfa.ara_dugmesi.tikla()": ("Döngü", True), "if 1:\n    pass": ("Koşul", True),
                 "x = 1": ("kaydet", True), "ana_sayfa.ara_dugmesi.tikla(": ("Parantez", False), "yok.nesne.tikla()": ("kataloğunda yok", False),
                 "ana_sayfa.ara_dugmesi.tikla(tur=\"iki\")": ("\"cift\"", False), "ana_sayfa.ara_dugmesi.tikla(hiz=1)": ("parametresi yok", False),
                 "ana_sayfa.ara_dugmesi.tikla()  # not": ("Satır sonundaki", False), "benim_islevim()": ("Python testine", True),
                 "ana_sayfa.parola.yaz(\"abc\")": ("Parolayı", False), "ana_sayfa.arama_alani.yaz(deger)": ("sabit değer", True),
                 "bekle(1, zaman_asimi=0)": ("sıfırdan büyük", False)}
        for source, (message, convertible) in cases.items():
            with self.subTest(source):
                _, issues = parse("bekle(1)\n" + source + "\n", self.names())
                self.assertEqual((issues[0].line, issues[0].convertible), (2, convertible))
                self.assertIn(message, issues[0].message)
        with self.assertRaises(IssueError):
            self.apply("ana_sayfa.parola.yaz(gizli_deger)", [])
        steps = self.apply('action("object.write", "web.ana_sayfa.arama_alani", value="x", timeout=4)', [])
        self.assertEqual((steps[0]["target"], steps[0]["timeout"], steps[0]["params"]), (self.search, 4, {"value": "x"}))

    def test_completion_stages(self):
        completer = Completer(self.names())

        def texts(line):
            found = completer.complete(line)
            return found.stage, [item.text for item in found.items], found
        stage, items, _ = texts("    ana")
        self.assertEqual((stage, items[0]), (0, "ana_sayfa"))
        stage, items, _ = texts("    ana_sayfa.")
        self.assertEqual((stage, items), (0, ["ara_dugmesi", "arama_alani", "parola", "ac"]))
        self.assertEqual(texts("    ana_sayfa.arama_alanı")[1], ["arama_alani"])
        self.assertIn("sonuclar.siralama", texts("    sıra")[1])
        stage, items, found = texts("    ana_sayfa.arama_alani.")
        self.assertEqual((stage, items[0], found.done, found.items[0].kind), (1, "yaz", "Nesne", "Kullan"))
        self.assertNotIn("sec", items)
        self.assertEqual(texts("    ana_sayfa.arama_alani.değeri_k")[1], ["degeri_kontrol_et"])
        self.assertIn("sec", texts("    sonuclar.siralama.")[1])
        stage, items, found = texts("    ana_sayfa.ara_dugmesi.metni_kontrol_et(")
        self.assertEqual((stage, items, found.done), (2, ['beklenen=""', 'karsilastirma="icerir"', "zaman_asimi=10", ")"], "Nesne, işlem"))
        self.assertEqual(texts('    ana_sayfa.ara_dugmesi.metni_kontrol_et("Ara", ')[1], [")", 'karsilastirma="icerir"', "zaman_asimi=10"])
        self.assertEqual(texts("    ana_sayfa.ara_dugmesi.tikla(tur=")[1], ['tur="tek"', 'tur="cift"', 'tur="sag"', 'tur="orta"'])
        self.assertEqual(texts('    ana_sayfa.ac(')[1][0], 'url="https://magaza.example.com/"')
        self.assertTrue(texts("    ana_sayfa.ara_dugmesi.tikla()")[2].closed)
        self.assertEqual(texts('    ana_sayfa.arama_alani.yaz("ana')[1], [])
        self.assertEqual(texts("    # ana")[1], [])

    def test_suggested_operations_exist_on_the_object(self):
        names = self.names()
        completer = Completer(names)
        for name in ("ana_sayfa.ara_dugmesi", "sonuclar.siralama", "ana_sayfa.arama_alani"):
            for item in completer.complete(name + ".").items:
                owner, header = name.rpartition(".")[0], item.example.startswith("if ")
                line = f"if {owner}.{item.example[3:]}\n    pass" if header else f"{owner}.{item.example}"
                with self.subTest(line):
                    messages = [issue.message for issue in parse(line, names)[1]]
                    self.assertEqual([message for message in messages if "alanını doldurun" not in message], [])

    def test_missing_object_keeps_the_old_spelling(self):
        self.assertEqual(render(new_step("object.click", "web.yok"), self.names()), 'action("object.click", "web.yok")')


class PythonLayerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(Path(folder.name) / "p", "Mağaza")
        self.button = saved(self.project, "ana_sayfa.ara_dugmesi", "button", "button", "Ara")

    def run_script(self, source):
        from unittest.mock import patch
        from automation.runner import Runner
        relative = self.project.create_case("Kod", "python")
        self.project.path(read_json(self.project.path(relative))["script"]).write_text(source, encoding="utf-8")
        calls = []

        def action(runtime, name, target="", params=None, timeout=None):
            calls.append((name, target, params, timeout))
            return "sonuç"
        with patch("automation.runtime.Runtime.action", action):
            report, _ = Runner(self.project, headless=True).run(cases=[relative])
        return calls, report["cases"][0]

    def test_named_calls_become_runtime_actions(self):
        calls, case = self.run_script(
            "from automation import *\n\n\ndef test_x():\n    ana_sayfa.ac('https://a.test', zaman_asimi=30)\n"
            "    for _ in range(2):\n        ana_sayfa.ara_dugmesi.tikla(tur='cift')\n"
            "    ana_sayfa.ara_dugmesi.durumu_kontrol_et(Durum.ETKIN)\n    ana_sayfa.ara_dugmesi.tikla(etkin=False)\n"
            "    nesne('ana_sayfa.ara_dugmesi').metni_oku(kaydet='m')\n    assert var('m') == 'sonuç'\n    bekle(0.5)\n"
            "    action('object.click', 'web.ana_sayfa.ara_dugmesi', timeout=3)\n\n\ntest_x()\n")
        self.assertEqual(case["status"], "PASS", case)
        self.assertEqual(calls, [("web.navigate", "", {"url": "https://a.test"}, 30), *[("object.double_click", self.button, {}, None)] * 2,
                                 ("assert.enabled", self.button, {}, None), ("object.read_text", self.button, {}, None),
                                 ("runtime.wait", "", {"seconds": .5}, None), ("object.click", "web.ana_sayfa.ara_dugmesi", {}, 3)])
        self.assertIn("Tıkla: Ara", [step["description"] for step in case["steps"]])

    def test_wrong_name_is_explained(self):
        _, case = self.run_script("from automation import *\nana_sayfa.olmayan.tikla()\n")
        self.assertEqual(case["status"], "ERROR")
        self.assertIn("ana_sayfa.olmayan", case["message"])

    def test_conversion_registers_recorded_objects(self):
        from app.projects.conversion import convert
        steps = [new_step("object.click", self.button), {**new_step("object.click", {
            "engine": "web", "locator": {"kind": "css", "value": "#x"}, "alternatives": []}), "object_name": "Seramik kupa"}]
        names = CodeNames(self.project)
        names.add_steps(steps)
        source = generate("Ürün", steps, names).replace("def ", "x = 1\n\n\ndef ")
        relative = convert(self.project, {"id": "a", "name": "Ürün", "steps": steps, "parameters": {"p": 1}}, source, names, self.fail)
        data = read_json(self.project.path(relative))
        self.assertEqual((data["mode"], data["name"], data["parameters"], data["steps"]), ("python", "Ürün (Python)", {"p": 1}, []))
        text = self.project.path(data["script"]).read_text(encoding="utf-8")
        self.assertIn("    seramik_kupa.tikla()\n\n\ntest_urun()\n", text)
        self.assertIn("seramik_kupa", CodeNames(self.project).objects)
        with self.assertRaises(ValueError):
            convert(self.project, data, "ana_sayfa.ara_dugmesi.yaz(gizli_deger)", names, self.fail)
