from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from app.language import tr
from app.projects.image_store import drop_pictures, grouped, looks_of, offsets_of, picture_path, records
from app.projects.project import read_json
from app.ui.components.placement import explain_with
from app.ui.components.preview import framed, thumbnail
from app.ui.components.sheet import ask
from app.ui.components.widgets import Menu, button, glyph_button, muted
from app.ui.shell.footer import ElidedLabel


NOTCH = 120


class LookRow(QWidget):
    def __init__(self, studio, picture, changed, turned, before=lambda: None):
        super().__init__()
        self.studio, self.picture, self.changed, self.turned, self.before = studio, picture, changed, turned, before
        self.relative, self.files, self.chosen, self.rolled = "", [], "", 0
        layout, stage, line, self.tools = QVBoxLayout(self), QHBoxLayout(), QHBoxLayout(), QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.back_btn = glyph_button("left", tr("Önceki görsel"), lambda: self.turn(-1))
        self.next_btn = glyph_button("right", tr("Sonraki görsel"), lambda: self.turn(1))
        for control in (self.back_btn, self.next_btn):
            control.setProperty("side", True)
            control.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        stage.setSpacing(6)
        stage.addWidget(self.back_btn)
        stage.addWidget(picture, 1)
        stage.addWidget(self.next_btn)
        layout.addLayout(stage, 1)
        self.caption, self.name, self.count = QWidget(), ElidedLabel("", Qt.TextElideMode.ElideMiddle), muted("")
        self.caption.setLayout(line)
        line.setSpacing(16)
        line.addWidget(self.name, 1)
        line.addWidget(self.count)
        layout.addWidget(self.caption)
        self.add_btn = button(tr("Görsel ekle"), self.offer, quiet=True, glyph="add")
        explain_with(self.add_btn, tr("Aynı işin başka bir görselini ekler ve grup oluşturur, örneğin başka dilde, başka renkte veya basılıyken. Adım gruptaki görsellerin hepsini arar, hangisini bulursa onunla işlem yapar. Birkaçı birden ekrandaysa numarası küçük olanı kullanır. Bu görseli kullanan bütün adımlarda geçerli olur."))
        self.remove_btn = button(tr("Gruptan çıkar"), self.remove, quiet=True, glyph="close")
        self.tools.setSpacing(4)
        self.tools.addWidget(self.add_btn)
        self.tools.addWidget(self.remove_btn)
        self.tools.addStretch()
        layout.addLayout(self.tools)

    @property
    def project(self):
        return self.studio().project

    @property
    def place(self):
        return self.files.index(self.chosen) if self.chosen in self.files else 0

    def path(self):
        return picture_path(self.project, {"file": self.chosen}) if self.chosen else ""

    def record(self):
        return read_json(self.project.path(self.relative))

    def show_looks(self, relative):
        place, moved = self.place, relative != self.relative
        self.relative, record = relative, read_json(self.project.path(relative)) if relative else {}
        self.files = looks_of(record)
        if moved or self.chosen not in self.files:
            self.chosen = self.files[0 if moved else min(place, len(self.files) - 1)] if self.files else ""
        several = len(self.files) > 1
        for control in (self.back_btn, self.next_btn, self.caption, self.remove_btn):
            control.setVisible(several)
        self.add_btn.setVisible(bool(relative))
        edge = self.back_btn.sizeHint().width() + 6
        self.caption.layout().setContentsMargins(edge, 0, edge, 0)
        self.name.set_text(f'{record.get("name") or record.get("key", "")} {self.place + 1}')
        self.count.setText(f"{self.place + 1} / {len(self.files)}")

    def turn(self, direction):
        self.chosen = self.files[(self.place + direction) % len(self.files)]
        self.turned()

    def wheelEvent(self, event):
        sideways = event.angleDelta().x() or (event.angleDelta().y() if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 0)
        if not sideways or len(self.files) < 2:
            super().wheelEvent(event)
            return
        self.rolled += sideways
        if abs(self.rolled) >= NOTCH:
            self.turn(-1 if self.rolled > 0 else 1)
            self.rolled = 0
        event.accept()

    def offer(self):
        self.before()
        menu, held = Menu(parent=self), looks_of(self.record())
        menu.addAction(tr("Ekranda çerçevele"), self.take)
        others = [item for _, item in records(self.project, "images") if picture_path(self.project, item) and item["file"] not in held]
        if others:
            stored = Menu(tr("Depodan seç"), self)
            menu.addMenu(stored)
            for item in others:
                stored.addAction(QIcon(framed(thumbnail(picture_path(self.project, item), 64, 40))), item.get("name") or item["key"], lambda item=item: self.join(item))
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def take(self, former=""):
        held, record = looks_of(self.record()), self.record()
        if self.studio().retake(self.relative, record, former):
            self.chosen = next((file for file in looks_of(self.record()) if file not in held), self.chosen)
            self.changed()

    def join(self, item):
        record = self.record()
        added = [file for file in looks_of(item) if file not in looks_of(record)]
        self.keep([*looks_of(record), *added], {**offsets_of(item), **offsets_of(record)}, added[0])

    def keep(self, files, offsets, chosen=""):
        if self.studio().call(lambda: self.project.save(self.relative, grouped(self.record(), files, offsets)) or True):
            self.chosen = chosen or self.chosen
            self.changed()

    def remove(self):
        file = self.chosen
        if ask(self, tr("Gruptan çıkar"), tr("“{}” gruptan çıkarılsın mı? Öbür görseller kalır.", self.name.full), tr("Çıkar"), tr("Vazgeç"), danger=True):
            self.before()
            record = self.record()
            self.keep([other for other in looks_of(record) if other != file], offsets_of(record))
            drop_pictures(self.project, [file])
