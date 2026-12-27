import copy
import json
import unittest

from app.bootstrap import prepare
prepare()

from app.projects.project import ProjectError
from app.browser.web_catalog import WebCatalog, is_front, display_name, legacy_path

HOME = "https://magaza.test/"


def raw(name, key, url=HOME, title="Ana sayfa", scopes=(), **extra):
    return {"name": name, "page_title": title, "page_url": url, "site_key": "magaza.test", "site_url": HOME,
            "site_title": "Ana sayfa", "role": "button", "scopes": list(scopes), "visible": True, "enabled": True,
            "locators": [{"kind": "testid", "value": key}], **extra}


def v1_entry(identifier, name, key, stem, **extra):
    return {**raw(name, key, **extra), "id": identifier, "stem": stem}


class CatalogModelTests(unittest.TestCase):
    def setUp(self):
        self.catalog = WebCatalog()
        self.search = self.catalog.ingest(raw("Arama alanı", "q"))
        self.button = self.catalog.ingest(raw("Ara", "go"))
        self.accept = self.catalog.ingest(raw("Tümünü kabul et", "ok", scopes=[{"key": "c", "name": "Çerez tercihleri"}]))
        self.result = self.catalog.ingest(raw("Kupa", "cup", HOME + "ara", "Arama sonuçları"))

    def names(self, node):
        return [display_name(item) for item in self.catalog.path_of(node)]

    def layout(self):
        def walk(parent):
            return [(display_name(node), walk(node["id"])) for node in self.catalog.children(parent)]
        return walk(None)

    def test_scan_builds_groups_and_dotted_variables(self):
        self.assertEqual(self.names(self.accept), ["magaza.test", "Ana sayfa", "Çerez tercihleri"])
        self.assertEqual([group["kind"] for group in self.catalog.path_of(self.accept)], ["site", "page", "dialog"])
        self.assertEqual(self.names(self.result), ["magaza.test", "Arama sonuçları"])
        self.assertEqual(self.search["variable"], "ana_sayfa.arama_alani")
        self.assertEqual(self.accept["variable"], "ana_sayfa.cerez_tercihleri.tumunu_kabul_et")
        self.assertEqual(self.result["variable"], "arama_sonuclari.kupa")

    def test_variable_survives_move_rename_scan_and_deleted_sibling(self):
        first = self.catalog.ingest(raw("Sil", "a"))
        second = self.catalog.ingest(raw("Sil", "b"))
        self.assertEqual((first["variable"], second["variable"]), ("ana_sayfa.sil", "ana_sayfa.sil_2"))
        self.catalog.remove(first)
        self.catalog.move(second, self.result, "after")
        self.catalog.rename_item(second, "Kaydı sil")
        self.catalog.rename("Başka katalog")
        self.catalog.ingest(raw("Sil (3)", "b"))
        self.assertEqual(second["variable"], "ana_sayfa.sil_2")
        self.assertEqual(display_name(second), "Kaydı sil")
        self.assertEqual(self.names(second), ["magaza.test", "Arama sonuçları"])
        self.assertEqual(self.catalog.ingest(raw("Sil", "c"))["variable"], "ana_sayfa.sil")

    def test_empty_group_move_delete_undo_and_redo(self):
        original = self.layout()
        page = self.catalog.path_of(self.search)[-1]
        group = self.catalog.create_group("Üst menü", page)
        self.assertTrue(self.catalog.move(self.search, group, "into"))
        self.assertEqual(self.names(self.search)[-1], "Üst menü")
        target = self.catalog.path_of(self.result)[-1]
        self.assertTrue(self.catalog.move(group, target, "before"))
        moved = self.layout()
        self.catalog.remove(group)
        self.assertNotIn(self.search, self.catalog.items)
        self.assertIsNone(self.catalog.ingest(raw("Arama alanı", "q")))
        self.catalog.undo()
        self.assertEqual(self.layout(), moved)
        self.assertIn(self.search, self.catalog.items)
        for _ in range(3):
            self.catalog.undo()
        self.assertEqual(self.layout(), original)
        self.assertFalse(self.catalog.can_undo)
        for _ in range(3):
            self.catalog.redo()
        self.assertEqual(self.layout(), moved)

    def test_group_cannot_enter_itself_or_its_children(self):
        page = self.catalog.path_of(self.accept)[-2]
        dialog = self.catalog.path_of(self.accept)[-1]
        before = self.layout()
        for target, where in ((page, "into"), (dialog, "into"), (self.accept, "after"), (dialog, "before")):
            self.assertFalse(self.catalog.move(page, target, where))
        self.assertFalse(self.catalog.move(self.search, self.button, "into"))
        self.assertEqual(self.layout(), before)
        self.assertFalse(self.catalog.can_undo)

    def test_keyboard_moves(self):
        self.assertTrue(self.catalog.shift(self.button, -1))
        page = self.catalog.path_of(self.button)[-1]
        self.assertEqual(self.catalog.children(page["id"])[:2], [self.button, self.search])
        self.assertFalse(self.catalog.shift(self.button, -1))
        dialog = self.catalog.path_of(self.accept)[-1]
        extra = self.catalog.ingest(raw("Sepet", "cart"))
        self.assertTrue(self.catalog.indent(extra))
        self.assertEqual(extra["parent"], dialog["id"])
        self.assertTrue(self.catalog.outdent(extra))
        self.assertEqual(extra["parent"], page["id"])

    def test_rescan_keeps_layout_and_undo_keeps_new_scan_results(self):
        page = self.catalog.path_of(self.search)[-1]
        self.catalog.rename_item(page, "Giriş")
        self.catalog.move(self.search, self.result, "before")
        late = self.catalog.ingest(raw("Yardım", "help", HOME + "yardim", "Yardım sayfası"))
        self.catalog.ingest(raw("Arama alanı", "q", value="kupa"))
        self.assertEqual(self.names(self.search), ["magaza.test", "Arama sonuçları"])
        self.assertEqual(self.names(self.button)[-1], "Giriş")
        self.catalog.undo()
        self.assertIn(late, self.catalog.items)
        self.assertEqual(self.names(late), ["magaza.test", "Yardım sayfası"])
        self.assertEqual(self.names(self.search)[-1], "Giriş")

    def test_document_round_trip_keeps_empty_groups_and_deletions(self):
        self.catalog.create_group("Boş")
        self.catalog.remove(self.button)
        data = json.loads(json.dumps(self.catalog.document()))
        reopened = WebCatalog.from_document(data)
        self.assertEqual(reopened.document(), self.catalog.document())
        self.assertIsNone(reopened.ingest(raw("Ara", "go")))
        self.assertEqual(reopened.ingest(raw("Arama alanı", "q"))["id"], self.search["id"])

    def test_v1_document_keeps_ids_layout_and_first_variables(self):
        entries = [v1_entry("1" * 32, "Arama", "q", "arama"),
                   v1_entry("2" * 32, "Kupa", "cup", "kupa", url=HOME + "urun/kupa", title="Kupa sayfası"),
                   v1_entry("3" * 32, "Taşınan", "moved", "tasinan")]
        entries[2]["placement"] = [list(part) for part in legacy_path(entries[1])]
        source = {"version": 1, "name": "Web Kataloğu", "entries": entries}
        untouched = copy.deepcopy(source)
        catalog = WebCatalog.from_document(source)
        self.assertEqual(source, untouched)
        self.assertEqual([item["id"] for item in catalog.items], [item["id"] for item in entries])
        self.assertEqual(catalog.items[0]["variable"], "web_katalogu_ana_sayfa_button_arama")
        labels = [[display_name(group) for group in catalog.path_of(item)] for item in catalog.items]
        self.assertEqual(labels[0], ["magaza.test", "Ana sayfa"])
        self.assertEqual(labels[1], ["magaza.test", "Ana sayfa", "urun", "Kupa sayfası"])
        self.assertEqual(labels[2], labels[1])
        again = catalog.ingest(raw("Kupa", "cup", HOME + "urun/kupa", "Kupa sayfası"))
        self.assertEqual(again["id"], "2" * 32)
        added = catalog.ingest(raw("Sepete ekle", "add", HOME + "urun/kupa", "Kupa sayfası"))
        self.assertEqual(added["parent"], again["parent"])
        self.assertEqual(catalog.document()["version"], 2)
        self.assertEqual(WebCatalog.from_document(catalog.document()).aliases(), catalog.aliases())

    def test_variable_change_is_checked_and_reaches_children(self):
        page = self.catalog.path_of(self.search)[-1]
        changes = self.catalog.variable_changes(page, "giris")
        self.catalog.apply_variables(changes)
        self.assertEqual(self.accept["variable"], "giris.cerez_tercihleri.tumunu_kabul_et")
        self.assertEqual(self.search["variable"], "giris.arama_alani")
        for invalid in ("", "Büyük Ad", "1ad", "giris.", "action", "giris.ara"):
            with self.assertRaises(ProjectError):
                self.catalog.variable_changes(self.search, invalid)

    def test_damaged_group_cycle_is_repaired_without_losing_objects(self):
        data = self.catalog.document()
        site, page = data["groups"][0], data["groups"][1]
        site["parent"] = page["id"]
        catalog = WebCatalog.from_document(data)
        reachable = [item for root in catalog.children() for item in catalog.objects_under(root)]
        self.assertEqual({item["id"] for item in reachable}, {item["id"] for item in catalog.items})

    def test_pages_and_regions_never_repeat_the_name_above(self):
        site = "https://www.amazon.test/"

        def entry(title, path, name, scopes=()):
            return raw(name, name, site + path, title, scopes) | {"site_key": "www.amazon.test", "site_url": site}

        catalog = WebCatalog()
        rows = [entry("Amazon", "", "bir", [{"key": "nav", "name": "Ana sayfa", "dialog": False}]),
                entry("Amazon.test: Mavi kupa", "dp/B01", "iki"), entry("Amazon.test: Mavi kupa", "dp/B02", "uc"),
                entry("Amazon", "s?k=kupa", "dort")]
        paths = [[display_name(group) for group in catalog.path_of(catalog.ingest(row))] for row in rows]
        self.assertEqual(paths, [["www.amazon.test", name] for name in ("Ana sayfa", "Mavi kupa", "Mavi kupa · B02", "s k=kupa")])
        self.assertEqual(catalog.items[0]["variable"], "ana_sayfa.bir")
        pages = [group for group in catalog.groups.values() if group["kind"] == "page"]
        for group in pages:
            group["name"] = "Amazon"
        self.assertEqual([catalog.shown_name(group) for group in pages], ["www.amazon.test", "B01", "B02", "s k=kupa"])

    def test_a_site_and_its_front_page_are_one_row(self):
        site = "https://www.film.test/"
        catalog = WebCatalog()
        for name, path in (("Giriş", "tr/tr"), ("Ara", "tr/tr/filmler")):
            catalog.ingest(raw(name, name, site + path, name) | {"site_key": "www.film.test", "site_url": site})
        whole = next(group for group in catalog.groups.values() if group["kind"] == "site")
        front, inner = catalog.children(whole["id"])
        branches = catalog.shown_tree()
        self.assertEqual((branches[None], branches[front["id"]]), ([front], [catalog.items[0], inner]))
        self.assertEqual((catalog.shown_name(front), catalog.carrier(front), catalog.carrier(inner)), ("www.film.test", whole, inner))
        self.assertEqual(catalog.shown_path(catalog.items[1]), [front, inner])
        catalog.remove(catalog.carrier(front))
        self.assertEqual((catalog.items, catalog.shown_tree()), ([], {}))
        self.assertEqual([is_front(site + path) for path in ("", "tr", "en-us", "tr/tr", "urunler", "tr/urun", "tr?q=1")], [True, True, True, True, False, False, False])
