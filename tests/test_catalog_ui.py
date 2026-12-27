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
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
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
        self.tree.sources = [self.search["id"]]
        rect = self.tree.visualItemRect(self.tree.nodes[group["id"]])
        middle = self.tree.target_at(QPoint(rect.left() + 5, rect.center().y()))
        above = self.tree.target_at(QPoint(rect.left() + 5, rect.top() + 1))
        self.assertEqual(middle[:2], (group["id"], "into"))
        self.assertEqual(above[:2], (group["id"], "before"))
        self.assertEqual(middle[3] - above[3], self.tree.indentation())
        self.tree.sources = [group["id"]]
        self.assertIsNone(self.tree.target_at(rect.center()))
        self.panel.move_object([self.search["id"]], group["id"], "into")
        self.assertEqual(self.tree.nodes[self.search["id"]].parent().text(0), "Üst menü")
        kept = dict(self.tree.nodes)
        self.panel.receive_entries([raw("Arama", "q", seen_visible=True, candidates=[])])
        self.assertTrue(all(self.tree.nodes[key] is item for key, item in kept.items()))
        self.assertEqual(self.tree.nodes[self.search["id"]].parent().text(0), "Üst menü")
        self.panel.flush_catalog()
        stored = read_json(self.project.path("configuration/web_catalog.json"))
        self.assertIn("Üst menü", [item["name"] for item in stored["groups"]])

    def names(self, group):
        return [display_name(node) for node in self.panel.catalog.children(group["id"])]

    def test_several_objects_are_grouped_moved_sorted_and_deleted_together(self):
        page = self.panel.catalog.path_of(self.search)[-1]
        self.pick(self.search)
        self.tree.nodes[self.cart["id"]].setSelected(True)
        self.assertEqual([node["id"] for node in self.panel.nodes()], [self.search["id"], self.cart["id"]])
        self.assertFalse(self.panel.rename_btn.isEnabled())
        self.panel.group_chosen()
        group = self.panel.node()
        self.assertEqual((self.names(group), self.names(page)), (["Arama", "Sepet"], ["Yeni grup", "Ara"]))
        self.panel.dissolve_group(group)
        self.assertEqual(self.names(page), ["Arama", "Sepet", "Ara"])
        self.panel.sort_nodes(page["id"])
        self.assertEqual(self.names(page), ["Ara", "Arama", "Sepet"])
        self.panel.undo_catalog()
        self.panel.undo_catalog()
        self.assertEqual(self.names(self.panel.catalog.node(group["id"])), ["Arama", "Sepet"])
        self.panel.move_object([self.button["id"], self.cart["id"]], "", "into")
        self.assertEqual([self.panel.catalog.node(node["id"]).get("parent") for node in (self.button, self.cart)], [None, None])
        self.assertEqual({node["id"] for node in self.panel.nodes()}, {self.button["id"], self.cart["id"]})
        self.tree.setFocus()
        QTest.keyClick(self.tree, Qt.Key.Key_Delete)
        self.assertEqual([item["id"] for item in self.panel.catalog.items], [self.search["id"]])
        self.panel.undo_catalog()
        self.assertEqual(len(self.panel.catalog.items), 3)

    def test_tree_menu_offers_groups_and_tests_of_an_object(self):
        target = self.panel.add_catalog_target(self.search)["id"]
        case = self.project.create_case("Adımlı")
        self.project.save(case, {**read_json(self.project.path(case)), "steps": [new_step("object.click", target)]})
        self.panel.catalog.create_group("Üst menü")
        self.panel.catalog_edited()
        self.pick(self.search)
        menu = self.panel.build_catalog_menu()
        inner = {action.text(): action.menu() for action in menu.actions() if action.menu()}
        inner["Taşı"].aboutToShow.emit()
        inner["Kullanan testler"].aboutToShow.emit()
        self.assertEqual([action.text() for action in inner["Kullanan testler"].actions()], ["Adımlı"])
        next(action for action in inner["Taşı"].actions() if action.text() == "Üst menü").trigger()
        self.assertEqual(display_name(self.panel.catalog.path_of(self.search)[-1]), "Üst menü")

    def test_an_object_is_picked_again_without_losing_its_name_or_steps(self):
        target = self.panel.add_catalog_target(self.search)["id"]
        old = self.search["locators"][0]
        self.panel.catalog.rename_item(self.search, "Arama kutusu")
        with patch.object(self.panel, "request_capture"), patch.object(self.panel, "check_picking"):
            self.pick(self.search)
            self.panel.pick_again()
        found = self.panel.receive_entries([raw("Yeni arama", "yeni", seen_visible=True, candidates=[])], select=True)
        self.panel.picking_finished(found)
        entry = self.panel.catalog.node(self.search["id"])
        stored = self.project.lookup("objects", target)[1]
        self.assertEqual((display_name(entry), entry["variable"], len(self.panel.catalog.items)), ("Arama kutusu", self.search["variable"], 3))
        self.assertEqual(stored["locator"], found["locators"][0])
        self.assertNotEqual(stored["locator"], old)
        self.panel.undo_catalog()
        self.assertEqual(self.project.lookup("objects", target)[1]["locator"], old)

    def test_own_selector_leads_and_survives_a_new_scan(self):
        target = self.panel.add_catalog_target(self.search)["id"]
        self.pick(self.search)
        self.panel.connected = True
        with patch.object(self.panel, "send") as sent:
            self.panel.panel.own_value.setText("#benim")
            self.panel.panel.add_own()
        self.assertEqual([call.args[1]["operation"] for call in sent.call_args_list if call.args[0] == "act"], ["validate"])
        self.panel.proved({"count": 1, "unique": True})
        own = {"kind": "css", "value": "#benim"}
        self.assertEqual((self.search["locators"][0], self.project.lookup("objects", target)[1]["locator"]), (own, own))
        self.panel.receive_entries([raw("Arama", "q", seen_visible=True, candidates=[])])
        self.assertEqual((len(self.panel.catalog.items), self.search["locators"][0]), (3, own))
        self.panel.connected = False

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
