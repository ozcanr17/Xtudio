import unittest

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from app.ui.steps.operation_picker import CAPTION, starred
from app.ui.components.widgets import Menu
from test_feedback import StudioCase


class StarTests(StudioCase):
    def rows(self, picker):
        return [(row.kind, row.key or row.text) for index in range(picker.list.count()) if (row := picker.list.item(index).data(Qt.ItemDataRole.UserRole))]

    def test_a_starred_action_stays_on_top_everywhere(self):
        page = self.studio.recording_page
        self.studio.pages.setCurrentWidget(page)
        page.add_step()
        picker = page.editor.picker
        picker.finder.setText("sayfayı yenile")
        item = picker.item("sayfayi_yenile")
        place = picker.list.visualItemRect(item)
        QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(place.right() - 12, place.center().y()))
        self.assertEqual((starred(), page.steps[0]["action"], page.editor.operation), (["sayfayi_yenile"], "", None))
        picker.finder.clear()
        self.assertEqual(self.rows(picker)[:2], [(CAPTION, "Yıldızladıkların"), (1, "sayfayi_yenile")])
        menu = Menu()
        page.fill_ready_menu(menu)
        self.assertEqual(menu.actions()[0].text(), picker.item("sayfayi_yenile").data(Qt.ItemDataRole.UserRole).text)
        place = picker.list.visualItemRect(picker.item("sayfayi_yenile"))
        QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(place.right() - 12, place.center().y()))
        self.assertEqual((starred(), self.rows(picker)[0][1] == "Yıldızladıkların"), ([], False))
        picker.finder.setText("sayfayı yenile")
        place = picker.list.visualItemRect(picker.item("sayfayi_yenile"))
        QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(place.left() + 60, place.center().y()))
        self.assertEqual(page.editor.operation.name, "sayfayi_yenile")


del StudioCase

if __name__ == "__main__":
    unittest.main()
