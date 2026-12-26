import unittest

from app.bootstrap import prepare
prepare()

from app.browser.object_info import rows
from automation.actions import ACTIONS
from automation.inspection import ascii_key
from automation.operations import IMAGE_NAMES, CHECK, describe, element_type, object_operations, registry


IMAGE_PARAMS = ("similarity", "region", "any_size")


class OperationTests(unittest.TestCase):
    def test_every_action_is_reachable_and_round_trips(self):
        reached = set()
        for name, operation in registry().items():
            self.assertEqual(ascii_key(name), name)
            self.assertEqual(len({field.name for field in operation.fields}), len(operation.fields), name)
            for variant, action in operation.actions.items():
                self.assertIn(action, ACTIONS)
                values = {field.name: field.default if field.default is not None else field.choices[0][0] if field.choices else "7"
                          for field in operation.fields}
                if operation.selector:
                    values[operation.selector] = variant
                built, params = operation.build(values)
                self.assertEqual(built, action)
                unset = {field.name for field in operation.fields if field.to_param(values[field.name]) is None or not operation.active(field, values)}
                self.assertEqual(operation.read(built, params), {key: value for key, value in values.items() if key not in unset}, name)
                self.assertLessEqual(set(params), {*ACTIONS[action].params, *(IMAGE_PARAMS if name in IMAGE_NAMES else ())}, name)
                reached.add(action)
        self.assertEqual(set(ACTIONS) - reached, set())

    def test_frequent_operations_follow_the_object_type(self):
        def names(entry):
            uses, checks, others = object_operations("web", entry)
            self.assertFalse({item.name for item in uses + checks} & {item.name for item in others})
            self.assertTrue(all(item.group == CHECK for item in checks))
            return [item.name for item in uses], [item.name for item in checks]
        self.assertEqual(names({"role": "textbox", "tag": "input"})[0], ["yaz", "temizle", "degeri_oku", "tus_gonder", "odaklan"])
        self.assertEqual(names({"role": "combobox", "tag": "select"})[0], ["sec", "secili_degeri_oku", "secenekleri_oku"])
        self.assertEqual(names({"tag": "video"}), (["oynat", "duraklat", "sureye_git", "ses_duzeyini_ayarla"],
                                                 ["durumu_kontrol_et", "sesi_kontrol_et", "gorseli_karsilastir"]))
        self.assertIn("adresi_oku", names({"role": "link", "tag": "a"})[0])
        self.assertNotIn("degeri_oku", names({"role": "textbox", "tag": "input", "sensitive": True})[0])
        self.assertEqual(element_type({"role": "Edit"}), "metin_alani")

    def test_missing_and_unknown_values_are_explained(self):
        with self.assertRaisesRegex(ValueError, "Yeni değer"):
            registry()["yaz"].build({})
        self.assertEqual(registry()["yaz"].build({"deger": ""}), ("object.write", {"value": ""}))
        with self.assertRaisesRegex(ValueError, "Tıklama türü"):
            registry()["tikla"].build({"tur": "uzun"})
        self.assertEqual(describe("object.read_attribute", {"value": "href"})[0].name, "adresi_oku")
        self.assertNotEqual(describe("object.read_attribute", {"value": "title"})[0].name, "adresi_oku")
        self.assertEqual(describe("object.read_value", {}, ("secili_degeri_oku",))[0].name, "secili_degeri_oku")

    def test_information_hides_secrets_and_shows_real_values(self):
        secret = dict(rows({"role": "textbox", "sensitive": True, "value": "x", "enabled": True}))
        self.assertEqual(secret["Değer"], "Gizli")
        media = {"paused": True, "ended": False, "muted": False, "volume": .8, "time": 0, "duration": 42, "tracks": 0}
        self.assertEqual(rows({"tag": "video"}, {"media": media}), [
            ("Oynatma", "Duraklatıldı"), ("Konum", "0 / 42 saniye"), ("Ses düzeyi", "%80"), ("Altyazı", "Yok")])
        listed = dict(rows({"role": "combobox"}, {"options": [{"label": "A", "selected": True}, {"label": "B"}], "enabled": True}))
        self.assertEqual((listed["Seçili değer"], listed["Seçenekler"]), ("A", "A, B"))
