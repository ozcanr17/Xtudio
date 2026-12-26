import unittest

from app.bootstrap import prepare
prepare()

from app.ui.shell.guidance import WorkState, guide


class GuidanceTests(unittest.TestCase):
    def check(self, expected, **state):
        result = guide(WorkState(**state))
        self.assertEqual((result.hint, result.owner, result.action), expected)
        return result

    def test_objects_flow_moves_the_single_next_action(self):
        first = self.check(("Adresi yaz ve Aç düğmesine bas", "open", ""))
        self.assertEqual((first.status, first.level), ("Tarayıcı kapalı", "muted"))
        self.check(("Tara düğmesine bas", "scan", ""), connected=True)
        ready = self.check(("Senaryoyu kaydet", "footer", "show_recording"), connected=True, objects=4, selected=True)
        self.assertEqual((ready.status, ready.level), ("Tarayıcı açık, 4 nesne listede", "success"))
        self.check(("Hedefte bir nesneye tıkla", "", ""), connected=True, mode="pick")
        self.check(("Pencereyi seç ve Tara düğmesine bas", "scan", ""), engine="windows")

    def test_recording_flow(self):
        self.check(("Kaydı başlat", "", ""), page="recording")
        self.check(("Senaryoyu bitirince kaydı durdur", "", ""), page="recording", mode="record", draft=3)
        self.check(("Taslağın bitmesini bekle", "", ""), page="recording", replaying=True, draft=3)
        self.check(("Teste aktar", "footer", "transfer"), page="recording", draft=3)
        self.check(("Yeni kaydı başlat veya testi aç", "", ""), page="recording", draft=3, moved=True)

    def test_images_flow(self):
        self.check(("Ekrandan al düğmesine bas", "", ""), page="images")
        self.check(("Listeden bir görsel seç", "", ""), page="images", images=2)
        self.check(("Ekranda ara veya teste ekle", "", ""), page="images", images=2, image=True)

    def test_tests_flow(self):
        self.check(("Bir test seç veya oluştur", "", ""), page="tests")
        self.check(("İlk adımı ekle", "", ""), page="tests", test="Ürün arama")
        state = {"page": "tests", "test": "Ürün arama", "steps": 8, "runnable": True}
        self.check(("Testi çalıştır", "footer", "run"), **state)
        self.check(("Testi yeniden çalıştır", "footer", "run"), **state, finished=True)
        self.check(("Testi durdur", "footer", "stop"), **state, running=True)
        self.assertEqual(guide(WorkState(**state, broken=4)).status, "Kodda 4. satır düzeltilmeli")
        blank = self.check(("Boş adımın işlemini seç", "", ""), **state, empty=2)
        self.assertEqual((blank.status, blank.level), ("2 adım boş, çalıştırmadan önce işlemini seç", "warning"))
        self.assertEqual(guide(WorkState(**state, outcome="FAIL")).level, "muted")
