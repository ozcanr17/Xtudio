import tempfile
from itertools import count
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from app.projects.image_store import save_region, usages
from app.projects.project import new_id, read_json
from app.language import tr
from app.ui.components.path_field import IMAGES
from app.ui.components.screen_overlay import choose_area, choose_pattern
from app.ui.components.sheet import prompt_item

FRAME = tr("Aranacak görseli sürükleyerek çerçevele. Vazgeçmek için Esc.")
REGION = tr("Aramanın yapılacağı bölgeyi sürükleyerek çerçevele. Vazgeçmek için Esc.")
BOUNDS = {tr("Pencerenin içi"): "client", tr("Tüm pencere"): "window"}


class Captures:
    def free_name(self, folder, pattern):
        used = {item.get("name") for _, item in self.project.catalog(folder)}
        return next(name for number in count(1) if (name := pattern.format(number)) not in used)

    def stored_image(self, path, name=None, offset=(0, 0)):
        relative = self.call(lambda: self.project.import_image(path, name))
        if not relative:
            return ""
        if any(offset):
            self.call(lambda: self.project.save(relative, {**read_json(self.project.path(relative)), "offset": list(offset)}))
        self.refresh_project()
        self.inspector.resources_changed.emit()
        return relative

    def take_pattern(self):
        if not self.ensure_project_for_objects():
            return ""
        chosen = choose_pattern(self, FRAME)
        if not chosen:
            return ""
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "gorsel.png")
            chosen[1].save(path)
            return self.stored_image(path, self.free_name("images", tr("Görsel {}")), chosen[2])

    def retake(self, relative, record):
        if record.get("type"):
            chosen = choose_area(self, REGION)
            return bool(chosen) and self.call(lambda: self.project.save(relative, {**record, "rect": list(chosen[0])}) or True)
        chosen = choose_pattern(self, FRAME)
        if not chosen:
            return False

        def persist():
            file = self.project.allocate("images", record["key"], ".png")
            if not chosen[1].save(str(self.project.path(file))):
                raise ValueError(tr("Görsel kaydedilemedi."))
            self.project.save(relative, {**record, "file": file, "offset": list(chosen[2])})
            if record.get("file") and not usages(self.project, record["file"]):
                self.project.path(record["file"]).unlink(missing_ok=True)
            return True

        return self.call(persist)

    def choose_pattern(self):
        if not self.ensure_project_for_objects():
            return ""
        path, _ = QFileDialog.getOpenFileName(self, tr("Görsel dosyası seç"), str(self.project.root), IMAGES)
        return self.stored_image(path) if path else ""

    def take_reference(self):
        chosen = self.ensure_project_for_objects() and choose_area(self, tr("Referans alanı sürükleyerek çerçevele. Vazgeçmek için Esc."))
        if not chosen:
            return ""
        relative = self.project.allocate("images", tr("Referans"), ".png")
        chosen[1].save(str(self.project.path(relative)))
        self.refresh_project()
        return relative

    def take_region(self):
        chosen = self.ensure_project_for_objects() and choose_area(self, REGION)
        if not chosen:
            return None
        name = self.free_name("regions", tr("Bölge {}"))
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
        self.images_page.show_record(relative)
        self.pages.setCurrentWidget(self.images_page)

    def new_region(self):
        from automation.windows import Windows
        available = self.call(Windows.list_windows)
        if not available:
            return
        title, accepted = prompt_item(self, tr("Pencereye bağlı bölge"), tr("Hedef pencere"),
                                               [entry["title"] for entry in available])
        if not accepted:
            return
        kind, accepted = prompt_item(self, tr("Pencereye bağlı bölge"), tr("Alan"), list(BOUNDS))
        if not accepted:
            return

        name = self.prompt(tr("Pencereye bağlı bölge"), tr("Bölge adı"), title[:40])
        if not name:
            return

        def save():
            path = self.project.allocate("regions", name)
            self.project.save(path, {"id": new_id(), "key": Path(path).stem, "name": name,
                                     "type": BOUNDS[kind], "window": title})
            return path

        if relative := self.call(save):
            self.refresh_project()
            self.show_resource(relative)
