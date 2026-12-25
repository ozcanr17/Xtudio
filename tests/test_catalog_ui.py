import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("RPA_STUDIO_TEST_RIGHT_MONITOR", "1")
from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.projects.project import Project, new_step, read_json
from app.projects.references import affected_tests, code_references, replace_in_code
from app.browser.web_catalog import display_name
from tests.test_catalog_model import raw


class CodeReferenceTests(unittest.TestCase):
    def test_renames_only_real_references(self):
        source = ('from automation import *\n# ana.ara eski ad\nana.ara.tikla()\naction("object.click", "web.ana.ara")\n'
                  'x.ana.ara\nana.arama.oku()\nmetin = "ana.ara düğmesi"\nif True: ana.ara.oku(); ana.ara.yaz("ğ")\n')
        updated = replace_in_code(source, [("ana.ara", "giris.bul")])
        self.assertEqual(updated, 'from automation import *\n# ana.ara eski ad\ngiris.bul.tikla()\n'
                         'action("object.click", "web.giris.bul")\nx.ana.ara\nana.arama.oku()\nmetin = "ana.ara düğmesi"\n'
                         'if True: giris.bul.oku(); giris.bul.yaz("ğ")\n')
        self.assertEqual(code_references("ara = 1\nprint(ara)\n", "ara"), [])
        self.assertEqual(code_references("def (:\n", "ara"), [])


class CatalogTreeTests(unittest.TestCase):
    def setUp(self):
        from app.ui.shell.studio import Studio
        self.app = QApplication.instance() or QApplication([])
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.project = Project.create(self.folder.name, "Katalog")
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.show()
        self.studio.open_project(self.project.root)
        self.project = self.studio.project
        self.panel = self.studio.inspector
        self.panel.engine_choice.setCurrentIndex(1)
        self.studio.show_inspector()
        rows = [raw(name, key, seen_visible=True, candidates=[]) for name, key in (("Arama", "q"), ("Ara", "go"), ("Sepet", "cart"))]
        self.panel.receive_entries(rows)
        self.tree = self.panel.navigation
        self.search, self.button, self.cart = self.panel.entries

    def pick(self, node):
        self.tree.setCurrentItem(self.tree.nodes[node["id"]])
        self.tree.setFocus()

    def test_rename_with_editor_keyboard_moves_delete_and_undo(self):
        self.pick(self.button)
        QTest.keyClick(self.tree, Qt.Key.Key_F2)
        editor = self.tree.findChild(type(self.panel.panel.key))
        editor.setText("Bul")
        QTest.keyClick(editor, Qt.Key.Key_Return)
        QTest.qWait(30)
        self.assertEqual(display_name(self.button), "Bul")
        self.assertEqual(self.button["variable"], "ana_sayfa.ara")
        self.pick(self.button)
        QTest.keyClick(self.tree, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        page = self.panel.catalog.path_of(self.button)[-1]
        self.assertEqual(self.tree.nodes[page["id"]].child(0).text(0), "Bul")
        self.assertIs(self.panel.entry(), self.button)
        QTest.keyClick(self.tree, Qt.Key.Key_Delete)
        self.assertNotIn(self.button["id"], self.tree.nodes)
        self.studio.undo()
        self.assertEqual(self.tree.nodes[page["id"]].child(0).text(0), "Bul")

    def test_group_selection_drop_positions_and_unchanged_rows(self):
        group = self.panel.catalog.create_group("Üst menü", self.panel.catalog.path_of(self.cart)[-1])
        self.panel.catalog_edited(group["id"])
        self.assertEqual(self.panel.panel.title.text(), "Üst menü")
        self.assertIsNone(self.panel.entry())
        self.tree.source_id = self.search["id"]
        rect = self.tree.visualItemRect(self.tree.nodes[group["id"]])
        middle = self.tree.target_at(QPoint(rect.left() + 5, rect.center().y()))
        above = self.tree.target_at(QPoint(rect.left() + 5, rect.top() + 1))
        self.assertEqual(middle[:2], (group["id"], "into"))
        self.assertEqual(above[:2], (group["id"], "before"))
        self.assertEqual(middle[3] - above[3], self.tree.indentation())
        self.tree.source_id = group["id"]
        self.assertIsNone(self.tree.target_at(rect.center()))
        self.panel.move_object(self.search["id"], group["id"], "into")
        self.assertEqual(self.tree.nodes[self.search["id"]].parent().text(0), "Üst menü")
        kept = dict(self.tree.nodes)
        self.panel.receive_entries([raw("Arama", "q", seen_visible=True, candidates=[])])
        self.assertTrue(all(self.tree.nodes[key] is item for key, item in kept.items()))
        self.assertEqual(self.tree.nodes[self.search["id"]].parent().text(0), "Üst menü")
        self.panel.flush_catalog()
        stored = read_json(self.project.path("configuration/web_catalog.json"))
        self.assertIn("Üst menü", [item["name"] for item in stored["groups"]])

    def test_variable_change_updates_steps_code_and_delete_warns(self):
        target = self.panel.add_catalog_target(self.search)["id"]
        steps = self.project.create_case("Adımlı")
        self.project.save(steps, {**read_json(self.project.path(steps)), "steps": [new_step("object.click", target)]})
        coded = self.project.create_case("Kodlu", "python")
        script = self.project.path(read_json(self.project.path(coded))["script"])
        script.write_text("from automation import *\nana_sayfa.arama.tikla()\n", encoding="utf-8")
        self.assertEqual({name for _, name in affected_tests(self.project, [self.search])}, {"Adımlı", "Kodlu"})
        self.pick(self.search)
        self.panel.panel.key.setText("giris.arama")
        self.panel.rename_object()
        self.assertEqual(self.search["variable"], "giris.arama")
        self.assertIn("giris.arama.tikla()", Path(script).read_text(encoding="utf-8"))
        self.assertEqual(self.project.lookup("objects", "web.giris.arama")[1]["id"], target)
        self.assertEqual(self.project.lookup("objects", "web.ana_sayfa.arama")[1]["id"], target)
        with patch.object(self.panel, "confirm_removal", return_value=False):
            self.panel.remove_object(self.search)
        self.assertIn(self.search, self.panel.catalog.items)
        self.assertEqual(len(affected_tests(self.project, [self.panel.catalog.path_of(self.search)[0],
                                                           *self.panel.catalog.descendants(self.panel.catalog.path_of(self.search)[0])])), 2)

    def test_renaming_a_branch_carries_the_prefix_into_code(self):
        target = self.panel.add_catalog_target(self.search)["id"]
        coded = self.project.create_case("Kodlu", "python")
        script = self.project.path(read_json(self.project.path(coded))["script"])
        script.write_text("from automation import *\nana_sayfa.arama.tikla()\n", encoding="utf-8")
        page = self.panel.catalog.path_of(self.search)[-1]
        site = self.panel.catalog.path_of(self.search)[0]
        self.panel.rename_node(page["id"], "Giriş sayfası")
        self.assertEqual((page["variable"], self.search["variable"]), ("giris_sayfasi", "giris_sayfasi.arama"))
        self.panel.rename_node(site["id"], "Dükkân")
        self.assertEqual((site["variable"], self.button["variable"]), ("dukkan", "dukkan.giris_sayfasi.ara"))
        self.assertIn("dukkan.giris_sayfasi.arama.tikla()", script.read_text(encoding="utf-8"))
        self.assertEqual(self.project.lookup("objects", "web.dukkan.giris_sayfasi.arama")[1]["id"], target)
        self.tree.setCurrentItem(self.tree.nodes[site["id"]])
        self.assertTrue(self.panel.panel.key.isVisible() and self.panel.panel.label.isVisible())
        self.assertEqual((self.panel.panel.label.text(), self.panel.panel.key.text()), ("Dükkân", "dukkan"))
        self.panel.panel.key.setText("magaza")
        self.panel.rename_object()
        self.assertEqual(self.search["variable"], "magaza.giris_sayfasi.arama")
        self.panel.panel.key.clear()
        self.panel.rename_object()
        self.assertNotIn("variable", site)
        self.assertEqual(self.search["variable"], "giris_sayfasi.arama")
        self.assertIn("\ngiris_sayfasi.arama.tikla()", script.read_text(encoding="utf-8"))

    def test_v1_project_is_converted_with_a_copy_of_the_original(self):
        from tests.test_catalog_model import v1_entry
        source = {"version": 1, "name": "Eski", "entries": [v1_entry("a" * 32, "Arama", "q", "arama")]}
        self.panel.flush_catalog()
        self.project.save("configuration/web_catalog.json", source)
        self.assertTrue(self.studio.close_project())
        self.studio.open_project(self.project.root)
        self.assertEqual([entry["id"] for entry in self.panel.entries], ["a" * 32])
        self.panel.flush_catalog()
        self.assertEqual(read_json(self.project.path("configuration/web_catalog.json"))["version"], 2)
        self.assertEqual(read_json(self.project.path(".studio/web_catalog_v1.json")), source)
