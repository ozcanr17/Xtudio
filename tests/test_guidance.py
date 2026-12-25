import unittest

from app.bootstrap import prepare
prepare()

from app.ui.guidance import WorkState, guide


class GuidanceTests(unittest.TestCase):
    def check(self, expected, **state):
        result = guide(WorkState(**state))
        self.assertEqual((result.hint, result.owner, result.action), expected)
        return result

    def test_objects_flow_moves_the_single_next_action(self):
        first = self.check(("Adresi yaz ve Aç düğmesine bas", "open", ""))
        self.assertEqual((first.here, first.selected), ("Nesneler", "Yok"))
        self.check(("Tara düğmesine bas", "scan", ""), connected=True)
        ready = self.check(("Senaryoyu kaydet", "footer", "show_recording"), connected=True, objects=4,
                           page_name="Ana sayfa", selected="Arama alanı")
        self.assertEqual((ready.here, ready.selected), ("Nesneler, Ana sayfa", "Arama alanı"))
        self.check(("Hedefte bir nesneye tıkla", "", ""), connected=True, mode="pick")
        self.check(("Pencereyi seç ve Tara düğmesine bas", "scan", ""), engine="windows")

    def test_recording_flow(self):
        self.check(("Kaydı başlat", "", ""), page="recording")
        self.check(("İşlemleri tarayıcıda yap, sonra kaydı durdur", "", ""), page="recording", mode="record", draft=3)
        self.check(("Taslağın bitmesini bekle", "", ""), page="recording", replaying=True, draft=3)
        self.check(("Teste aktar", "footer", "transfer"), page="recording", draft=3)

    def test_tests_flow(self):
        self.check(("Bir test seç veya oluştur", "", ""), page="tests")
        self.check(("İlk adımı ekle", "", ""), page="tests", test="Ürün arama")
        state = {"page": "tests", "test": "Ürün arama", "steps": 8, "runnable": True}
        self.check(("Testi çalıştır", "footer", "run"), **state)
        self.check(("Testi yeniden çalıştır", "footer", "run"), **state, finished=True)
        self.check(("Testi durdur", "footer", "stop"), **state, running=True)
        self.assertEqual(guide(WorkState(**state, code=True)).here, "Testler, Ürün arama, kod")
