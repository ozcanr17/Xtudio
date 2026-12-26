import ctypes
import unittest
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from automation import windows
from automation.errors import AssertionFailure
from automation.runtime import Runtime
from automation.vision import Match
from automation.geometry import Region


class StoreWindowTests(unittest.TestCase):
    def found(self, kinds):
        entries = [{"handle": handle, "title": "Hesap", "process": 1} for handle in kinds]
        with patch.object(windows.Windows, "list_windows", return_value=entries), patch.object(windows, "store_window", kinds.get):
            return [entry["handle"] for entry in windows.Window("Hesap").matches()]

    def test_one_store_app_is_one_window(self):
        self.assertEqual(self.found({1: "inner", 2: "frame"}), [2])
        self.assertEqual(self.found({1: "closed", 2: "closed"}), [])
        self.assertEqual(self.found({1: "inner"}), [1])
        self.assertEqual(self.found({1: "", 2: ""}), [1, 2])

    def test_a_usual_window_is_not_a_store_window(self):
        self.assertEqual(windows.store_window(ctypes.windll.user32.GetDesktopWindow()), "")

    def test_a_difference_reads_like_a_sentence(self):
        self.assertEqual(str(AssertionFailure("Bir", None)), "Beklenen: Bir. Bulunan: Nesne bulunamadı.")
        self.assertEqual(str(AssertionFailure(True, False)), "Beklenen: Evet. Bulunan: Hayır.")

    def test_place_of_a_found_image_is_readable(self):
        runtime = Runtime.__new__(Runtime)
        runtime.variables, runtime.secrets = {"yeri": Match(Region(10, 20, 40, 60), .9, 1, "a.png")}, set()
        self.assertEqual((runtime.lookup_variable("yeri.x"), runtime.lookup_variable("yeri.y"), runtime.lookup_variable("yeri.region.width")), (30, 50, 40))
        for name in ("yeri.yok", "yeri.__class__"):
            with self.assertRaises(Exception):
                runtime.lookup_variable(name)


if __name__ == "__main__":
    unittest.main()
