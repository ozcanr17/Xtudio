import tempfile
from itertools import count
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QLineEdit

from app.projects.image_store import drop_pictures, grouped, is_dynamic, looks_of, offsets_of, open_windows, region_source, save_region
from app.projects.project import read_json
from app.projects.sound_store import SOUNDS, replace_sound, save_sound
from app.language import tr
from app.ui.components.path_field import FILTERS
from app.ui.components.screen_overlay import choose_area, choose_pattern
from app.ui.components.sheet import Sheet
from app.ui.components.sound_view import RecordSheet
from app.ui.components.widgets import button, combo, muted
from automation.windows import Windows

FRAME = tr("Aranacak görseli sürükleyerek çerçevele. Vazgeçmek için Esc.")
REGION = tr("Aramanın yapılacağı bölgeyi sürükleyerek çerçevele. Vazgeçmek için Esc.")
INSIDE = tr("Kesik çizgili pencerenin içinde aranacak alanı sürükleyerek çerçevele. Vazgeçmek için Esc.")


class WindowRegionSheet(Sheet):
    def __init__(self, parent, titles, record):
        super().__init__(parent, tr("Dinamik bölge"), 520)
        self.whole = False
        self.windows, self.title = combo(titles), QLineEdit()
        for label, field in ((tr("Hangi pencere?"), self.windows), (tr("Başlığında geçen yazı"), self.title)):
            caption = muted(label)
            caption.setBuddy(field)
            field.setAccessibleName(label)
            self.body.addWidget(caption)
            self.body.addWidget(field)
        note = muted(tr("Pencerenin başlığı değişiyorsa yalnız değişmeyen kısmını bırak. Pencere nereye taşınırsa taşınsın bölge onunla gelir."))
        note.setWordWrap(True)
        self.body.addWidget(note)
        self.windows.currentTextChanged.connect(self.title.setText)
        known = record.get("window", "")
        self.windows.setCurrentIndex(max(0, next((index for index, title in enumerate(titles) if known and known.casefold() in title.casefold()), 0)))
        self.title.setText(known or self.windows.currentText())
        self.area_btn = button(tr("İçinde alan çiz"), lambda: self.finish(False), primary=True, glyph="resize")
        self.whole_btn = button(tr("Pencerenin tamamı"), lambda: self.finish(True), glyph="dialog")
        self.title.textChanged.connect(self.check)
        self.buttons(self.whole_btn, self.area_btn)
        self.check()

    def check(self, *_):
        fits = bool(self.title.text().strip()) and self.title.text().strip().casefold() in self.windows.currentText().casefold()
        for control in (self.area_btn, self.whole_btn):
            control.setEnabled(fits)

    def finish(self, whole):
        self.whole = whole
        self.accept()


class Captures:
    def free_name(self, folder, pattern):
        used = {item.get("name") for _, item in self.project.catalog(folder)}
        return next(name for number in count(1) if (name := pattern.format(number)) not in used)

    def stored_image(self, path, name=None, offset=(0, 0), key=""):
        relative = self.call(lambda: self.project.import_image(path, name, key))
        if not relative:
            return ""
        if any(offset):
            self.call(lambda: self.project.save(relative, {**read_json(self.project.path(relative)), "offset": list(offset)}))
        self.refresh_project()
        self.inspector.resources_changed.emit()
        return relative

    def take_pattern(self, name="", key=""):
        if not self.ensure_project_for_objects():
            return ""
        chosen = choose_pattern(self, FRAME, name or self.free_name("images", "image_{}"))
        if not chosen:
            return ""
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "image.png")
            chosen[1].save(path)
            return self.stored_image(path, chosen[3], chosen[2], key)

    def record_sound(self):
        sheet = self.call(lambda: RecordSheet(self))
        return self.call(sheet.record) if sheet else None

    def take_sound(self):
        samples = self.record_sound() if self.ensure_project_for_objects() else None
        if samples is None:
            return None
        name = self.free_name(SOUNDS, "ses_{}")
        relative = self.call(lambda: save_sound(self.project, name, samples))
        if relative:
            self.refresh_project()
        return (relative, name) if relative else None

    def retake(self, relative, record, former=None):
        if relative.startswith(f"{SOUNDS}/"):
            samples = self.record_sound()
            return samples is not None and self.call(lambda: replace_sound(self.project, relative, record, samples) or True)
        if is_dynamic(record):
            source = self.window_region(record)
            kept = {key: value for key, value in record.items() if key not in {"type", "window", "exact", "rect", "monitor_area"}}
            return bool(source) and self.call(lambda: self.project.save(relative, {**kept, **source}) or True)
        if record.get("type"):
            chosen = choose_area(self, REGION)
            return bool(chosen) and self.call(lambda: self.project.save(relative, {**record, **region_source(chosen[0], **{key: value for key, value in record.items() if key != "monitor_area"})}) or True)
        chosen = choose_pattern(self, FRAME)
        if not chosen:
            return False

        def persist():
            file = self.project.allocate("images", record["key"], ".png")
            if not chosen[1].save(str(self.project.path(file))):
                raise ValueError(tr("Görsel kaydedilemedi."))
            files, taken = looks_of(record), {**offsets_of(record), file: list(chosen[2])}
            replaced = files[0] if former is None and files else former
            self.project.save(relative, grouped(record, [file if held == replaced else held for held in files] if replaced else [*files, file], taken))
            drop_pictures(self.project, [replaced] if replaced else [])
            return True

        return self.call(persist)

    def choose_pattern(self, name="", key=""):
        if not self.ensure_project_for_objects():
            return ""
        path, _ = QFileDialog.getOpenFileName(self, tr("Görsel dosyası seç"), str(self.project.root), FILTERS["reference"])
        return self.stored_image(path, name or None, key=key) if path else ""

    def take_reference(self):
        chosen = self.ensure_project_for_objects() and choose_area(self, tr("Referans alanı sürükleyerek çerçevele. Vazgeçmek için Esc."))
        if not chosen:
            return ""
        relative = self.project.allocate("images", tr("Referans"), ".png")
        chosen[1].save(str(self.project.path(relative)))
        self.refresh_project()
        return relative

    def take_region(self):
        chosen = self.ensure_project_for_objects() and choose_area(self, REGION, name=self.free_name("regions", "region_{}"))
        if not chosen:
            return None
        name = chosen[2]
        relative = self.call(lambda: save_region(self.project, name, chosen[0]))
        if relative:
            self.refresh_project()
        return (relative, name) if relative else None

    def capture_image(self, for_region=False):
        relative = (self.take_region() or ("",))[0] if for_region else self.take_pattern()
        if relative:
            self.show_resource(relative)

    def import_image(self):
        if relative := self.choose_pattern():
            self.show_resource(relative)

    def show_resource(self, relative):
        if relative.split("/")[0] not in ("images", "regions", SOUNDS):
            self.open_editor(relative)
            return
        self.images_page.show_record(relative)
        self.pages.setCurrentWidget(self.images_page)

    def window_region(self, record=None, name=""):
        titles = self.call(open_windows)
        if titles is None:
            return None
        if not titles:
            self.message(tr("Açık pencere bulunamadı. Bölgeyi bağlayacağın pencereyi aç."), True)
            return None
        sheet = WindowRegionSheet(self, titles, record or {})
        if not sheet.exec():
            return None
        title, chosen = sheet.title.text().strip(), sheet.windows.currentText()
        source = {"type": "window", "window": title, **({} if title == chosen else {"exact": False})}
        if sheet.whole:
            return region_source(**source)
        target = Windows().window(title, exact=title == chosen)
        area = self.call(lambda: choose_area(self, INSIDE, target.raise_up, target.frame, name) or ())
        if not area:
            return None
        frame, rect = self.call(target.frame), area[0]
        return {**region_source((rect[0] - frame.x, rect[1] - frame.y, *rect[2:]), **source), **({"name": area[2]} if name else {})} if frame else None

    def new_sound(self):
        if chosen := self.take_sound():
            self.show_resource(chosen[0])

    def new_region(self):
        free = self.ensure_project_for_objects() and self.free_name("regions", "region_{}")
        source = free and self.window_region(name=free)
        if not source:
            return
        name = source.pop("name", free)
        if relative := self.call(lambda: save_region(self.project, name, **source)):
            self.refresh_project()
            self.show_resource(relative)
