import unittest

from app.bootstrap import prepare
prepare()

from PySide6.QtTest import QTest

from app.browser.web_catalog import WebCatalog, engine_of
from app.projects.project import read_json
from test_catalog_model import raw
from test_feedback import StudioCase


def control(name, window="Hesap Makinesi", **values):
    return {"window": window, "name": name, "tag": "Button", "role": "Button", "class_name": "Button", "automation_id": name, "visible": True, "enabled": True, "sensitive": False,
            "locators": [{"window": window, "control_type": "Button", "name": name}], "candidates": [{"window": window, "control_type": "Button", "name": name, "health": {"count": 1, "unique": True}}], **values}


class OneTreeTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.inspector = self.studio.inspector
        self.inspector.receive_entries([raw("Sepet", "sepet"), control("Topla"), control("Kaydet", "Not Defteri")])

    def test_sites_and_applications_share_one_tree(self):
        tree = self.inspector.navigation
        self.assertEqual({"Sepet", "Topla", "Kaydet"}, {entry["name"] for entry in self.inspector.entries})
        for engine in (0, 1):
            self.inspector.engine_choice.setCurrentIndex(engine)
            self.assertEqual({"Hesap Makinesi", "Not Defteri"} - {tree.topLevelItem(index).text(0) for index in range(tree.topLevelItemCount())}, set())
            self.assertEqual(len(self.inspector.entries), 3)
            while self.inspector.pending:
                QTest.qWait(20)

    def test_an_application_object_works_from_every_screen(self):
        entry = next(item for item in self.inspector.entries if item["name"] == "Topla")
        self.inspector.reveal(entry["id"])
        self.assertEqual((self.inspector.engine, self.inspector.shown_engine()), ("web", "windows"))
        self.assertEqual(self.inspector.target_payload()["engine"], "windows")
        self.assertNotIn("css_oku", [operation.name for operation in self.inspector.panel.others])
        self.inspector.add_to_draft()
        draft = self.studio.recording_page
        self.assertEqual(draft.steps[-1]["target"]["engine"], "windows")
        choice = next(item for item in draft.editor.collect() if item.label == "Topla")
        self.assertEqual((choice.engine, draft.editor.site(choice)), ("windows", "Hesap Makinesi · Windows"))

    def test_applications_survive_a_restart(self):
        self.inspector.flush_catalog()
        document = read_json(self.project.path("configuration/web_catalog.json"))
        catalog = WebCatalog.from_document(document)
        self.assertEqual({entry["name"]: engine_of(entry) for entry in catalog.items}, {"Sepet": "web", "Topla": "windows", "Kaydet": "windows"})
        again = catalog.ingest(control("Topla"))
        self.assertEqual((len(catalog.items), again["present"] if "present" in again else True), (3, True))
        catalog.left_window("Hesap Makinesi", [])
        self.assertEqual({entry["name"]: entry.get("present", True) for entry in catalog.items}, {"Sepet": True, "Topla": False, "Kaydet": True})


del StudioCase

if __name__ == "__main__":
    unittest.main()
