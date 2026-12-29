import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from app.projects.image_store import delete_image, save_region, search_screen, usages
from app.projects.uses import used_steps, without_steps
from app.projects.project import Project, new_id, new_step, read_json
from automation import highlight
from automation.inspection import ascii_key
from automation.names import CodeNames
from automation.script import generate, parse, reconcile
from automation.geometry import REACH, REACH_LIMITS, reach_of
from automation.vision import SCALES, Pattern, Vision, locate_all, read_image
from app.ui.steps.step_table import CELL, Cell


def drawing(path, mark="#F3C875"):
    image = QImage(60, 30, QImage.Format.Format_RGB32)
    image.fill(QColor("#20232D"))
    painter = QPainter(image)
    painter.fillRect(QRect(8, 6, 14, 16), QColor(mark))
    painter.fillRect(QRect(30, 12, 20, 5), QColor("#96D9B6"))
    painter.end()
    image.save(str(path))
    return image


class ImageStepTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project.create(folder.name, "Görsel")
        path = Path(folder.name) / "Giriş.png"
        drawing(path)
        self.relative = self.project.import_image(path)
        self.record = read_json(self.project.path(self.relative))
        self.target = f"images.{self.record['key']}"

    def test_image_and_empty_steps_survive_the_code_view(self):
        steps = [new_step("object.click", self.target, {"similarity": 95}), new_step("object.write", self.target, {"value": "kupa"}),
                 new_step("assert.hidden", self.target, {"similarity": 90}), {**new_step("assert.visible", self.target), "timeout": 4},
                 new_step("web.recorded_page", params={"url": "https://a.test/", "follow": True, "index": 1}), new_step("")]
        names = CodeNames(self.project)
        source = generate("Deneme", steps, names)
        self.assertIn(".gorsele_tikla(", source)
        self.assertIn("bos_adim()", source)
        statements, issues = parse(source, names)
        self.assertEqual(issues, [])
        after = reconcile(steps, statements, names, new_id, lambda entry: "", {})
        self.assertEqual([(step["id"], step["action"], step.get("timeout")) for step in after], [(step["id"], step["action"], step.get("timeout")) for step in steps])
        self.assertEqual([step["params"] for step in after], [step["params"] for step in steps])

    def test_similarity_is_adjustable_and_defaults_to_95(self):
        self.assertEqual(self.record["similarity"], .95)
        scene_path = self.project.path("images/sahne.png")
        drawing(scene_path, "#E0B468")
        scene, vision = read_image(scene_path), Vision(self.project)
        score = vision.find_all(Pattern.from_record(self.record).similar(.5), scene=scene)[0].confidence
        self.assertLess(score, 1)
        with patch.object(vision, "region", return_value=None), patch.object(vision, "screenshot", return_value=scene), \
                patch.object(vision, "find_all", wraps=lambda pattern, region=None, limit=30: Vision.find_all(vision, pattern, None, scene, limit)):
            self.assertTrue(vision.perform("exists", self.target, similarity=50))
            self.assertEqual(vision.perform("exists", self.target, similarity=100), False)

    def test_used_images_can_be_deleted_with_or_without_their_steps(self):
        case = self.project.create_case("Arama")
        self.project.save(case, {**read_json(self.project.path(case)), "steps": [new_step("object.click", self.target)]})
        self.assertEqual(usages(self.project, self.relative), [case])
        used = used_steps(self.project, self.relative)
        self.assertEqual(used, {case: [0]})
        self.assertEqual(without_steps(self.project, used)[case]["steps"], [])
        delete_image(self.project, self.relative, self.record)
        self.assertFalse(self.project.path(self.record["file"]).exists())


    def test_images_are_named_after_the_project_and_former_names_still_work(self):
        key, names = self.record["key"], CodeNames(self.project)
        self.assertEqual(names.by_target[self.target], f"gorsel.{ascii_key(key)}")
        statements, issues = parse(f"gorseller.{ascii_key(key)}.gorsele_tikla()\n", names)
        self.assertEqual((issues, len(statements)), ([], 1))
        self.assertNotIn("gorseller", names.children())
        self.project.rename("Yeni Mağaza")
        self.assertEqual(CodeNames(self.project).by_target[self.target], f"yeni_magaza.{ascii_key(key)}")

    def test_a_step_can_search_other_sizes(self):
        vision, seen = Vision(self.project, None), []
        self.addCleanup(vision.close)
        with patch.object(vision, "find_all", side_effect=lambda pattern, region=None, limit=None: seen.append(pattern.scales) or []):
            for wanted in (None, True, False):
                vision.perform("exists", self.target, any_size=wanted)
        self.assertEqual([len(scales) for scales in seen], [6, 6, 1])

    def test_better_matches_are_shaded_darker(self):
        low, middle, high = (sum(highlight.shade(strength)) for strength in highlight.strengths([.8, .9, 1]))
        self.assertTrue(low > middle > high)
        self.assertEqual(highlight.strengths([.97]), [.5])
        highlight.configure("red", "2")
        self.addCleanup(highlight.configure, "yellow", "1")
        self.assertEqual((highlight.color(), highlight.seconds()), (highlight.COLORS["red"], 2))


class SizeSearchTests(unittest.TestCase):
    COLORS = ((190, 120, 60), (60, 150, 90), (70, 70, 200), (160, 60, 150))

    def scene(self, scale, colors=COLORS):
        import cv2
        import numpy as np
        picture = np.full((2800, 4000, 3), (45, 35, 32), np.uint8)
        for row, text in enumerate(("Sepete ekle", "Sepeti sil", "Giris yap", "Kaydol")):
            left, top = 320 + 840 * row, 360 + 520 * row
            cv2.rectangle(picture, (left, top), (left + 600, top + 160), colors[row], -1)
            cv2.putText(picture, text, (left + 48, top + 104), cv2.FONT_HERSHEY_SIMPLEX, 2.4, (250, 250, 250), 6, cv2.LINE_AA)
        picture = cv2.resize(picture, (round(1000 * scale), round(700 * scale)), interpolation=cv2.INTER_AREA)
        return picture

    def test_a_button_is_found_at_other_sizes(self):
        whole = self.scene(1)
        for row in range(4):
            left, top = 77 + 210 * row, 87 + 130 * row
            sample = whole[top:top + 47, left:left + 157].copy()
            for scale in (.75, 1, 1.25, 1.5):
                with self.subTest(row=row, scale=scale):
                    hits = locate_all(self.scene(scale), sample, pattern=Pattern("a", .93, SCALES), every=False)
                    self.assertEqual(len(hits), 1)
                    self.assertAlmostEqual(hits[0].region.x, left * scale, delta=5)
                    self.assertAlmostEqual(hits[0].region.y, top * scale, delta=5)
                    self.assertAlmostEqual(hits[0].scale, scale, delta=.04)

    def test_the_searched_sizes_can_be_chosen(self):
        whole = self.scene(1)
        sample = whole[87:134, 77:234].copy()
        found = lambda scale, reach: [round(hit.scale, 1) for hit in locate_all(self.scene(scale), sample, pattern=Pattern("a", .93, SCALES, reach=reach), every=False)]
        self.assertEqual([found(2.4, REACH), found(2.4, (75, 260)), found(.5, REACH), found(.5, (45, 150)), found(1.4, (90, 120))], [[], [2.4], [], [.5], []])
        self.assertEqual([reach_of(record) for record in ({}, {"size_range": [40, 300]}, {"size_range": [1, 9000]}, {"size_range": "x"})], [REACH, (40, 300), REACH_LIMITS, REACH])

    def test_equal_buttons_are_reported_together_and_alike_ones_are_told_apart(self):
        alike = [(190, 120, 60)] * 4
        sample, scene = self.scene(1, alike)[217:264, 287:444].copy(), self.scene(.75, alike)
        search = lambda: locate_all(scene, sample, pattern=Pattern("a", .9, SCALES), every=False)
        self.assertEqual([round(hit.region.x / .75) in range(282, 293) for hit in search()], [True])
        scene[20:55, 500:618] = scene[163:198, 215:333]
        self.assertEqual(len(search()), 2)

    def test_any_look_is_found_and_the_first_one_wins(self):
        import numpy as np
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        project = Project.create(Path(folder.name) / "p", "p")
        files = "images/tr.png", "images/en.png"
        for file, mark in zip(files, ("#F3C875", "#3060E0")):
            drawing(project.path(file), mark)
        vision, pattern = Vision(project), Pattern(files[0], .95, alternatives=files[1:])
        self.addCleanup(vision.close)
        looks = [read_image(project.path(file))[:, :, :3] for file in files]

        def seen(*shown):
            scene = np.full((60, 400, 3), 255, np.uint8)
            for place, look in enumerate(shown):
                scene[10:40, 20 + 120 * place:80 + 120 * place] = looks[look]
            return [hit.file for hit in vision.first_look(pattern, vision.find_all(pattern, scene=scene, limit=2), scene=scene)]

        self.assertEqual([seen(1), seen(0), seen(1, 0), seen(0, 1), seen()], [[files[1]], [files[0]], [files[0]], [files[0]], []])
        self.assertEqual((len(seen(0, 0, 1)), seen(1, 1, 0)), (2, [files[0]]))

    def test_a_missing_button_is_not_invented(self):
        scene, sample = self.scene(1.25), self.scene(1)[87:134, 77:234].copy()
        scene[100:180, 80:310] = (45, 35, 32)
        self.assertEqual(locate_all(scene, sample, pattern=Pattern("a", .95, SCALES), every=False), [])

    def test_stripes_give_the_same_answer_as_one_piece(self):
        import numpy as np
        from automation.vision import _agreement
        scene = np.random.default_rng(3).integers(0, 255, (1080, 1920, 3), np.uint8)
        sample = scene[531:571, 700:790].copy()
        self.assertTrue(np.allclose(_agreement(scene, sample, None), _agreement(scene, sample, None, False), atol=1e-4))


class ImagesPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from app.ui.shell.studio import Studio
        settings = tempfile.TemporaryDirectory()
        self.addCleanup(settings.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, settings.name)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.project = Path(folder.name), Project.create(Path(folder.name) / "proje", "Görsel")
        asking = patch("app.ui.shell.studio.unsaved", return_value="save")
        asking.start()
        self.addCleanup(asking.stop)
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.show()
        self.studio.open_project(self.project.root)
        self.page = self.studio.images_page
        self.studio.pages.setCurrentWidget(self.page)

    def test_images_are_listed_as_soon_as_a_project_is_opened(self):
        other = Project.create(self.folder / "eski", "Eski")
        drawing(self.folder / "b.png").save(str(self.folder / "b.png"))
        other.import_image(self.folder / "b.png", "Sepet")
        self.studio.open_project(other.root)
        self.assertEqual(self.page.list.count(), 1)
        self.studio.open_project(self.project.root)
        self.assertEqual(self.page.list.count(), 0)

    def test_capture_edit_and_use_an_image(self):
        page, picture = self.page, drawing(self.folder / "a.png")
        self.assertEqual(page.pages.currentIndex(), 0)
        with patch("app.ui.pages.captures.choose_pattern", return_value=((0, 0, 60, 30), picture, (20, 3), "image_1")):
            QTest.mouseClick(page.take_btn, Qt.MouseButton.LeftButton)
        self.assertEqual((page.list.count(), page.name.text(), page.match.value(), page.timeout.value()), (1, "image_1", 95, 2))
        self.assertEqual([field.value() for field in page.offsets], [20, 3])
        self.assertEqual(page.key.text(), "gorsel.image_1")
        page.name.setText("Sepet simgesi")
        page.name.editingFinished.emit()
        page.match.setValue(88)
        box, factor = page.picture.frame()
        QTest.mouseClick(page.picture, Qt.MouseButton.LeftButton, pos=box.center().toPoint() + QPoint(round(10 * factor), 0))
        self.assertEqual((read_json(self.project.path(page.relative))["similarity"], page.choices.isHidden()), (.95, False))
        page.cancel_btn.click()
        self.assertEqual((page.match.value(), page.offsets[0].value(), page.choices.isHidden()), (95, 20, True))
        page.match.setValue(88)
        QTest.mouseClick(page.picture, Qt.MouseButton.LeftButton, pos=box.center().toPoint() + QPoint(round(10 * factor), 0))
        page.apply_btn.click()
        self.assertTrue(page.choices.isHidden())
        stored = read_json(self.project.path(page.relative))
        self.assertEqual((stored["name"], stored["similarity"], len(stored["scales"])), ("Sepet simgesi", .88, 6))
        self.assertAlmostEqual(stored["offset"][0], 10, delta=1)
        region = save_region(self.project, "Üst", (0, 0, 400, 200))
        page.refresh()
        page.region.setCurrentIndex(page.region.findData(region))
        page.region.activated.emit(page.region.currentIndex())
        page.apply_btn.click()
        self.assertEqual(read_json(self.project.path(page.relative))["region"], region)
        page.add_to_draft()
        step = self.studio.recording_page.steps[-1]
        self.assertEqual((step["action"], step["params"]["similarity"]), ("object.click", 88))
        case = self.studio.open_editor(self.project.create_case("Arama"))
        page.operation.setCurrentIndex(page.operation.findData("gorseli_kontrol_et"))
        page.add_to_test()
        self.assertIs(self.studio.pages.currentWidget(), self.studio.tests_page)
        self.assertEqual(case.steps.grid.item(0, 2).text(), "Sepet simgesi")
        self.assertTrue(Cell(*case.steps.grid.item(0, 2).data(CELL)).picture)
        self.assertEqual(Cell(*case.steps.grid.item(0, 3).data(CELL)).lead, "Görsel ekranda var mı")
        case.show_view(1)
        self.assertIn("gorsel.image_1.gorseli_kontrol_et(eslesme=88)", case.code.editor.toPlainText())
        with patch("app.ui.pages.images_page.choose", return_value=None) as asked:
            page.delete()
        self.assertEqual((asked.call_count, page.list.count()), (1, 1))
        self.studio.recording_page.clear()

    def test_images_in_a_group_are_equal(self):
        page, pictures = self.page, []
        for name in "abc":
            drawing(self.folder / f"{name}.png").save(str(self.folder / f"{name}.png"))
            pictures.append(drawing(self.folder / f"{name}2.png"))
        other = self.project.import_image(self.folder / "b.png", "Eski simge")
        relative = self.project.import_image(self.folder / "a.png", "Simge")
        page.refresh(relative)
        with patch("app.ui.pages.captures.choose_pattern", return_value=((0, 0, 60, 30), pictures[0], (9, 9), "")):
            page.looks.take()
        page.looks.join(read_json(self.project.path(other)))
        stored = read_json(self.project.path(relative))
        self.assertEqual((len(stored["alternatives"]), stored.get("offset") or [0, 0]), (2, [0, 0]))
        self.assertEqual(stored["offsets"][stored["alternatives"][0]], [9, 9])
        seen = []
        for _ in range(3):
            seen.append((page.looks.name.full, page.looks.count.text(), Path(page.looks.path()).relative_to(self.project.root).as_posix()))
            page.looks.next_btn.click()
        files = [stored["file"], *stored["alternatives"]]
        self.assertEqual(seen, [(f"Simge {place}", f"{place} / 3", files[place - 1]) for place in (3, 1, 2)])
        page.offset_picked(4, -3)
        page.apply()
        stored = read_json(self.project.path(relative))
        self.assertEqual([look.offset for look in Vision(self.project).pattern(f"images.{stored['key']}").looks()], [(0, 0), (9, 9), (4, -3)])
        self.assertEqual(Vision(self.project).pattern(f"images.{stored['key']}").alternatives, tuple(stored["alternatives"]))
        with patch("app.ui.steps.look_row.ask", return_value=True):
            page.looks.remove_btn.click()
            page.looks.remove_btn.click()
        self.assertEqual([self.project.path(file).is_file() for file in stored["alternatives"]], [False, True])
        self.assertEqual((page.looks.files, page.looks.chosen, page.looks.next_btn.isHidden()), ([stored["file"]], stored["file"], True))

    def test_regions_follow_the_window_and_screens_stay_selectable(self):
        from types import SimpleNamespace
        from app.projects.image_store import region_choices
        from automation.geometry import Region
        from automation.vision import Vision, screens
        window = SimpleNamespace(bounds=lambda client=False: Region(8, 30, 584, 370), frame=lambda: Region(200, 100, 600, 400))
        vision = Vision(self.project, lambda: SimpleNamespace(window=lambda title, exact=True: window))
        self.addCleanup(vision.close)
        inner = save_region(self.project, "İç", (10, 20, 30, 40), type="window", window="Hesap")
        whole = save_region(self.project, "Tüm", type="window", window="Hesap")
        self.assertEqual(vision.region(inner), Region(210, 120, 30, 40))
        self.assertEqual(vision.region(whole), Region(200, 100, 600, 400))
        self.assertEqual(vision.region("monitor:1"), screens()[0])
        offered = [value for value, _ in region_choices(self.project)]
        self.assertEqual((offered[0], len([value for value in offered if str(value).startswith("monitor:")])),
                         (None, len(screens()) if len(screens()) > 1 else 0))
        self.assertLessEqual({inner, whole}, set(offered))
        page = self.page
        page.folders.button(1).click()
        self.assertEqual([control.isVisible() for control in (page.take_btn, page.file_btn, page.fixed_btn, page.moving_btn)], [False, False, True, True])
        with patch.object(self.studio, "prompt", return_value="Yeni ad"):
            page.rename_here()
        self.assertEqual(read_json(self.project.path(page.relative))["name"], "Yeni ad")
        with patch("app.ui.pages.captures.choose_area", return_value=((5, 6, 70, 80), None, "region_1")):
            QTest.mouseClick(page.fixed_btn, Qt.MouseButton.LeftButton)
        self.assertEqual({key: read_json(self.project.path(page.relative))[key] for key in ("type", "rect")}, {"type": "screen", "rect": [5, 6, 70, 80]})

    def test_window_steps_aside_while_the_screen_is_searched(self):
        page, seen = self.page, []
        page.in_background(lambda: seen.append(self.studio.isMinimized()) or (0, 0, 0, 1))
        limit = time.monotonic() + 5
        while page.searching and time.monotonic() < limit:
            self.app.processEvents()
            time.sleep(.02)
        self.assertEqual((seen, self.studio.isMinimized()), ([True], False))

    def test_shortcut_names_stay_plain(self):
        from PySide6.QtCore import QCoreApplication
        from app.ui.components.keys import KeyNames, key_text
        names = KeyNames(self.app)
        self.app.installTranslator(names)
        self.addCleanup(self.app.removeTranslator, names)
        self.assertEqual((key_text("Ctrl+Shift+S"), QCoreApplication.translate("QShortcut", "Ctrl")), ("Ctrl+Shift+S", "Ctrl"))

    def test_screen_search_finds_what_is_shown(self):
        picture = drawing(self.folder / "b.png")
        shown = QLabel()
        shown.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.ToolTip)
        screen = max(QApplication.screens(), key=lambda item: item.geometry().x())
        shown.move(screen.geometry().topLeft() + QPoint(300, 260))
        from PySide6.QtGui import QPixmap
        shown.setPixmap(QPixmap.fromImage(picture))
        shown.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        record = {"file": self.project.relative(self.project.path("images/b.png")), "similarity": .95}
        picture.save(str(self.project.path("images/b.png")))
        self.assertEqual(search_screen(self.project, record, 0)[0], 0)
        shown.show()
        self.addCleanup(shown.close)
        QTest.qWait(150)
        count, score, spent, scale = search_screen(self.project, record, 2)
        self.assertEqual((scale, spent < 1), (1, True))
        self.assertEqual(count, 1)
        self.assertGreater(score, .95)

    def test_marks_cover_the_match_and_leave_no_window_behind(self):
        import threading
        import win32gui
        import win32process
        from automation.geometry import Region
        screen = max(QApplication.screens(), key=lambda item: item.geometry().x())
        corner = screen.geometry().topLeft() + QPoint(500, 300)
        area, seen = Region(corner.x(), corner.y(), 80, 40), []
        before = screen.grabWindow(0).toImage().pixelColor(540, 320)
        worker = threading.Thread(target=highlight.show, args=([(area, .5)],), kwargs={"fill": True, "duration": 1})
        worker.start()
        time.sleep(.5)
        image = screen.grabWindow(0).toImage()
        seen = image.pixelColor(540, 320), image.pixelColor(540, 300 - highlight.MARGIN - 2)
        worker.join()
        self.assertNotEqual(seen[0].name(), before.name())
        self.assertEqual(seen[1].getRgb()[:3], highlight.shade(.5))
        found = []
        win32gui.EnumWindows(lambda window, _: found.append(window) if win32gui.GetClassName(window).startswith(highlight.CLASS)
                             and win32process.GetWindowThreadProcessId(window)[1] == os.getpid() else None, None)
        self.assertEqual(found, [])

    def test_help_history_and_messages_stay_inside_the_window(self):
        studio, draft = self.studio, self.studio.recording_page
        studio.pages.setCurrentWidget(draft)
        self.assertFalse(studio.caption.undo.isEnabled())
        draft.append_step(new_step("object.click", {"engine": "web", "locator": {"kind": "id", "value": "a"}, "alternatives": []}))
        self.assertTrue(studio.caption.undo.isEnabled())
        QTest.mouseClick(studio.caption.undo, Qt.MouseButton.LeftButton)
        self.assertEqual((draft.steps, studio.caption.undo.isEnabled(), studio.caption.redo.isEnabled()), ([], False, True))
        with patch("app.ui.shell.studio.QDesktopServices.openUrl") as outside:
            studio.show_help()
        self.assertEqual((outside.call_count, studio.pages.currentWidget()), (0, studio.help_page))
        studio.help_page.search.setText("görsel")
        self.assertGreater(studio.help_page.list.count(), 1)
        studio.help_page.search.setText("zzz")
        self.assertEqual(studio.help_page.list.count(), 0)
        studio.help_page.leave()
        self.assertIs(studio.pages.currentWidget(), draft)
        studio.footer.message("Bağlantı koptu", error=True)
        self.assertEqual((studio.footer.note.full, studio.footer.level, studio.footer.past_btn.text()), ("Bağlantı koptu", "error", "1 hata"))

    def test_clicking_a_notice_opens_the_image_it_is_about(self):
        page, studio = self.page, self.studio
        for name in ("a", "b"):
            drawing(self.folder / f"{name}.png")
            page.refresh(self.project.import_image(self.folder / f"{name}.png"))
        first = page.relative
        for _ in range(3):
            studio.footer.message("Görsel bulunamadı", error=True)
        self.assertEqual([(item.text, item.count) for item in studio.footer.past][0], ("Görsel bulunamadı", 3))
        page.list.setCurrentRow(0)
        self.assertNotEqual(page.relative, first)
        studio.show_tests()
        studio.footer.follow(studio.footer.past[0])
        self.assertEqual((studio.pages.currentWidget(), page.relative), (page, first))

    def test_long_tips_and_lists_stay_inside_the_window(self):
        from PySide6.QtGui import QFontMetricsF
        from app.ui.components.placement import TIP_WIDTH, broken_lines, show_tip
        from app.ui.components.widgets import combo
        metrics = QFontMetricsF(self.app.font())
        lines = broken_lines("https://a.test/" + "x" * 900 + " son", metrics)
        self.assertLessEqual(len(lines), 6)
        self.assertTrue(all(metrics.horizontalAdvance(line) <= TIP_WIDTH + 30 for line in lines))
        area = self.studio.frameGeometry()
        show_tip(self.studio.caption.settings, area.bottomRight() - QPoint(10, 10), "uzun " * 200)
        tip = next(item for item in self.app.topLevelWidgets() if type(item).__name__ == "Tip" and item.isVisible())
        self.assertTrue(area.contains(tip.frameGeometry()), (area, tip.frameGeometry()))
        choices = combo(["Bir", "İki"], editable=True)
        choices.setParent(self.studio)
        choices.move(40, 60)
        choices.show()
        QTest.mouseClick(choices.lineEdit(), Qt.MouseButton.LeftButton)
        self.assertTrue(choices.view().isVisible())
        QTest.keyClicks(choices.view(), "Ü")
        self.assertEqual((choices.view().isVisible(), choices.lineEdit().text()), (False, "Ü"))


if __name__ == "__main__":
    unittest.main()
