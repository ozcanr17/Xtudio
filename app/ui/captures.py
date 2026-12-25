import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QInputDialog

from app.project import new_id, read_json
from app.language import tr
from .widgets import choose_screenshot

BOUNDS = {tr("Pencerenin içi"): "client", tr("Tüm pencere"): "window"}


class Captures:
    def finish_capture(self, for_region):
        from automation.vision import Vision, write_image

        def capture():
            vision = Vision(self.project)
            try:
                bounds = vision.monitors()[0]
                pixels = vision.screenshot(region=bounds)
            finally:
                vision.close()
            return bounds, pixels

        try:
            result = self.call(capture)
        finally:
            self.show()
            self.activateWindow()
        if not result:
            return
        bounds, pixels = result
        chosen = choose_screenshot(self, pixels, bounds, for_region)
        if not chosen:
            return
        name = self.prompt(tr("Seçimi kaydet"), tr("Bölge adı") if for_region else tr("Görsel adı"))
        if not name:
            return
        x, y, width, height = chosen
        if for_region:
            def persist():
                relative = self.project.allocate("regions", name)
                self.project.save(relative, {"id": new_id(), "key": Path(relative).stem, "name": name,
                                             "type": "screen", "rect": chosen})
                return relative
        else:
            def persist():
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "capture.png"
                    left, top = x - bounds.x, y - bounds.y
                    write_image(path, pixels[top:top + height, left:left + width])
                    return self.project.import_image(path, name)
        relative = self.call(persist)
        if relative:
            self.refresh_project()
            self.open_editor(relative)

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Görsel içe aktar"), filter=tr("Görseller (*.png *.jpg *.jpeg *.bmp *.webp)"))
        if path:
            relative = self.call(lambda: self.project.import_image(path))
            if relative:
                self.refresh_project()
                self.open_editor(relative)

    def open_pattern_image(self, relative):
        data = self.call(lambda: read_json(self.project.path(relative)))
        if data:
            self.open_editor(data["file"])

    def test_image(self, relative):
        if not self.save_all():
            return
        from automation.vision import Pattern, Vision
        from automation.windows import Windows
        self.hide()

        def check():
            def check_match():
                data = read_json(self.project.path(relative))
                vision = Vision(self.project, Windows)
                try:
                    return vision.find_all(Pattern.from_record(data))
                finally:
                    vision.close()
            result = self.call(check_match)
            self.show()
            self.activateWindow()
            if result is not None:
                details = [f"{match.confidence:.3f} · {match.region.width}×{match.region.height} · "
                           f"({match.region.x}, {match.region.y}) · {match.scale:g}×" for match in result]
                self.message(tr("{} eşleşme", len(result)))
                self.show_problems(details or [tr("Benzerlik eşiğini geçen eşleşme yok.")])
        QTimer.singleShot(240, check)

    def new_region(self):
        from automation.windows import Windows
        available = self.call(Windows.list_windows)
        if not available:
            return
        title, accepted = QInputDialog.getItem(self, tr("Pencereye bağlı bölge"), tr("Hedef pencere"),
                                               [entry["title"] for entry in available], editable=False)
        if not accepted:
            return
        kind, accepted = QInputDialog.getItem(self, tr("Pencereye bağlı bölge"), tr("Alan"), list(BOUNDS), editable=False)
        if not accepted:
            return

        def save(name):
            path = self.project.allocate("regions", name)
            self.project.save(path, {"id": new_id(), "key": Path(path).stem, "name": name,
                                     "type": BOUNDS[kind], "window": title})
            return path

        self._resource(tr("Bölge adı"), save)

    def highlight_region(self, relative):
        from automation.vision import Vision
        from automation.windows import Windows
        if self.save_all():
            def show():
                vision = Vision(self.project, Windows)
                try:
                    Windows.highlight(vision.region(relative))
                finally:
                    vision.close()
            self.call(show)
