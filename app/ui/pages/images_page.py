import threading

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, QSize, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QSpinBox, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from app.projects.image_store import (SCALES, checked_name, delete_image, picture_path, records, region_text, search_screen, show_region, usages)
from app.language import tr
from app.browser.object_info import seconds
from app.projects.project import new_step, read_json
from automation.messages import explain
from automation.operations import IMAGE_MATCH, IMAGE_OPERATIONS, IMAGE_TIMEOUT
from app.ui.components.delegates import SelectionDelegate
from app.ui.shell.footer import ElidedLabel
from app.ui.objects.object_panel import line, scroll_area
from app.ui.steps.operation_form import FlowLayout
from app.ui.components.preview import framed, read_pixmap, thumbnail
from app.ui.components.screen_overlay import exclude_from_capture
from app.ui.components.sheet import ask
from app.ui.components.theme import colors, scaled
from app.ui.components.widgets import Menu, button, combo, glyph_button, heading, muted, set_flag

ROLE = Qt.ItemDataRole.UserRole
IMAGES, REGIONS = "images", "regions"
AMBIGUITY = ((tr("Hata ver"), "unique"), (tr("En çok benzeyeni kullan"), "best"))
STRATEGIES = ((tr("Renkli"), "color"), (tr("Siyah beyaz"), "gray"), (tr("Yalnız kenar çizgileri"), "edge"))
SIMPLE = ("gorsele_tikla", "gorseli_bekle", "gorselin_kaybolmasini_bekle", "gorselin_uzerine_gel", "gorseli_kontrol_et")


def code_name(project, record):
    from automation.names import CodeNames
    try:
        return CodeNames(project).name_of({"target": f"images.{record['key']}"}) or ""
    except (KeyError, OSError, ValueError):
        return ""


class OffsetPicture(QWidget):
    changed = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.image, self.offset = None, (0, 0)
        self.setMinimumSize(220, 190)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setAccessibleName(tr("Görsel ve tıklama noktası"))
        self.setToolTip(tr("Tıklama noktasını değiştirmek için görselin üstüne veya çevresine tıkla."))

    def show_image(self, path, offset):
        self.image, self.offset = read_pixmap(path) if path else None, tuple(offset)
        self.update()

    def frame(self):
        room, size = self.rect().adjusted(28, 24, -28, -24), self.image.size()
        factor = min(room.width() / max(1, size.width()), room.height() / max(1, size.height()), 4)
        box = QRectF(0, 0, size.width() * factor, size.height() * factor)
        box.moveCenter(QPointF(self.rect().center()))
        return box, factor

    def paintEvent(self, event):
        palette, painter = colors(), QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(QPen(QColor(palette["line"]), 1))
        painter.setBrush(QColor(palette["input"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 10, 10)
        if self.image is None or self.image.isNull():
            painter.setPen(QColor(palette["muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Görsel dosyası bulunamadı"))
            painter.end()
            return
        box, factor = self.frame()
        painter.drawPixmap(box, self.image, QRectF(self.image.rect()))
        point = box.center() + QPointF(*self.offset) * factor
        area = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        point = QPointF(min(area.right(), max(area.left(), point.x())), min(area.bottom(), max(area.top(), point.y())))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for color, width in ((palette["chrome"], 5), (palette["next"], 2)):
            painter.setPen(QPen(QColor(color), width))
            painter.drawEllipse(point, 7, 7)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                painter.drawLine(point + QPointF(dx, dy) * 4, point + QPointF(dx, dy) * 12)
        painter.end()

    def mousePressEvent(self, event):
        if self.image is None or self.image.isNull() or event.button() != Qt.MouseButton.LeftButton:
            return
        box, factor = self.frame()
        moved = (event.position() - box.center()) / factor
        self.offset = round(moved.x()), round(moved.y())
        self.update()
        self.changed.emit(*self.offset)


class RegionSketch(QWidget):
    def __init__(self):
        super().__init__()
        self.region = None
        self.setMinimumSize(220, 190)
        self.setAccessibleName(tr("Bölgenin ekrandaki yeri"))

    def show_region(self, rect):
        self.region = rect if rect and len(rect) == 4 else None
        self.update()

    def paintEvent(self, event):
        palette, painter = colors(), QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        screens = []
        for screen in QGuiApplication.screens():
            area, ratio = screen.geometry(), screen.devicePixelRatio()
            screens.append(QRectF(area.x(), area.y(), area.width() * ratio, area.height() * ratio))
        whole = screens[0]
        for screen in screens[1:]:
            whole = whole.united(screen)
        room = QRectF(self.rect()).adjusted(16, 16, -16, -16)
        factor = min(room.width() / whole.width(), room.height() / whole.height())
        start = room.center() - whole.center() * factor
        for screen in screens:
            painter.setPen(QPen(QColor(palette["line"]), 1))
            painter.setBrush(QColor(palette["input"]))
            painter.drawRoundedRect(QRectF(start + screen.topLeft() * factor, screen.size() * factor).adjusted(2, 2, -2, -2), 7, 7)
        if self.region:
            x, y, width, height = self.region
            painter.setPen(QPen(QColor(palette["focus"]), 2))
            painter.setBrush(QColor(palette["selection"]))
            painter.drawRect(QRectF(start + QPointF(x, y) * factor, QSizeF(width, height) * factor))
        painter.end()


class ImagesPage(QWidget):
    found = Signal(object, object)

    def __init__(self, studio):
        super().__init__()
        self.studio, self.relative, self.record, self.folder = studio, "", None, IMAGES
        self.searching, self.window_hidden = False, False
        self.found.connect(self.search_finished)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 8)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(12)
        outer.addWidget(self.split)
        self.split.addWidget(self.build_list())
        panel = QFrame()
        panel.setProperty("panel", True)
        holder = QVBoxLayout(panel)
        holder.setContentsMargins(1, 1, 1, 1)
        self.pages = QStackedWidget()
        holder.addWidget(self.pages)
        self.pages.addWidget(self.build_empty())
        self.pages.addWidget(scroll_area(self.build_image()))
        self.pages.addWidget(scroll_area(self.build_region()))
        self.split.addWidget(panel)
        self.pages.installEventFilter(self)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([330, 860])
        self.refresh()

    @property
    def project(self):
        return self.studio.project

    def build_list(self):
        side = QFrame()
        side.setProperty("panel", True)
        side.setMinimumWidth(230)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(14, 10, 10, 6)
        top.setSpacing(0)
        self.folders = QButtonGroup(self)
        for index, (label, folder) in enumerate(((tr("Görseller"), IMAGES), (tr("Bölgeler"), REGIONS))):
            control = button(label, lambda _=False, folder=folder: self.open_folder(folder))
            control.setCheckable(True)
            control.setProperty("segment", ("first", "last")[index])
            self.folders.addButton(control, index)
            top.addWidget(control)
        self.folders.button(0).setChecked(True)
        top.addStretch()
        self.count = muted("")
        top.addWidget(self.count)
        layout.addLayout(top)
        actions = QHBoxLayout()
        actions.setContentsMargins(14, 4, 10, 10)
        actions.setSpacing(6)
        self.take_btn = button(tr("Ekrandan al"), self.take, outline=True, glyph="capture")
        self.more_btn = glyph_button("expand", tr("Diğer ekleme yolları"), self.open_more)
        actions.addWidget(self.take_btn, 1)
        actions.addWidget(self.more_btn)
        layout.addLayout(actions)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("Adına göre ara"))
        self.filter.setAccessibleName(tr("Görsel ara"))
        self.filter.textChanged.connect(lambda *_: self.refresh())
        search = QHBoxLayout()
        search.setContentsMargins(14, 0, 10, 10)
        search.addWidget(self.filter)
        layout.addLayout(search)
        layout.addWidget(line())
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Görsel ve bölge listesi"))
        self.list.setProperty("inset", True)
        self.list.setItemDelegate(SelectionDelegate(self.list))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setIconSize(QSize(64, 40))
        self.list.currentItemChanged.connect(lambda item, _: self.open_record(item.data(ROLE) if item else ""))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.open_menu)
        layout.addWidget(self.list, 1)
        return side

    def build_empty(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(36, 28, 36, 28)
        layout.setSpacing(10)
        layout.addStretch()
        self.empty_title = QLabel()
        self.empty_title.setProperty("hero", True)
        self.empty_lead = QLabel()
        self.empty_lead.setProperty("lead", True)
        for label in (self.empty_title, self.empty_lead):
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addStretch(2)
        return page

    def name_field(self, title):
        field = QLineEdit()
        field.setAccessibleName(title)
        field.editingFinished.connect(self.rename)
        return field

    @staticmethod
    def head(layout, name, actions):
        row = QHBoxLayout()
        row.setSpacing(8)
        name.setProperty("title", True)
        row.addWidget(name, 1)
        for action in actions:
            row.addWidget(action)
        layout.addLayout(row)

    @staticmethod
    def rows(grid, entries, start=0):
        for row, (title, control) in enumerate(entries, start):
            grid.addWidget(muted(title), row, 0)
            grid.addWidget(control, row, 1)

    def build_image(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.title = ElidedLabel("")
        self.retake_btn = button(tr("Yeniden al"), self.retake, glyph="capture")
        self.delete_btn = glyph_button("trash", tr("Görseli sil"), self.delete)
        self.head(layout, self.title, (self.retake_btn, self.delete_btn))
        self.usage = ElidedLabel("")
        self.usage.setProperty("muted", True)
        layout.addWidget(self.usage)
        self.columns = QGridLayout()
        self.columns.setHorizontalSpacing(24)
        self.columns.setVerticalSpacing(16)
        layout.addLayout(self.columns)
        self.visual, self.fields = QWidget(), QWidget()
        visual = QVBoxLayout(self.visual)
        visual.setContentsMargins(0, 0, 0, 0)
        visual.setSpacing(8)
        self.picture = OffsetPicture()
        self.picture.changed.connect(self.offset_picked)
        visual.addWidget(self.picture, 1)
        aim = QHBoxLayout()
        aim.setSpacing(8)
        aim.addWidget(muted(tr("Tıklama noktası")))
        self.offsets = []
        for label in (tr("Ortadan yatay uzaklık"), tr("Ortadan dikey uzaklık")):
            field = QSpinBox()
            field.setRange(-5000, 5000)
            field.setSuffix(" px")
            field.setAccessibleName(label)
            field.setToolTip(label)
            field.valueChanged.connect(self.offset_typed)
            self.offsets.append(field)
            aim.addWidget(field)
        self.center_btn = button(tr("Ortala"), lambda: self.offset_picked(0, 0), quiet=True)
        aim.addWidget(self.center_btn)
        aim.addStretch()
        visual.addLayout(aim)
        grid = QGridLayout(self.fields)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        self.name = self.name_field(tr("Görünen ad"))
        self.key = QLineEdit(readOnly=True)
        self.key.setAccessibleName(tr("Koddaki adı"))
        self.match = QSpinBox()
        self.match.setRange(1, 100)
        self.match.setPrefix("%")
        self.match.setAccessibleName(tr("En az eşleşme"))
        self.match.setToolTip(tr("Ekrandaki görüntü bu görsele en az bu kadar benziyorsa bulunmuş sayılır."))
        self.match.valueChanged.connect(lambda value: self.store(similarity=value / 100))
        self.region = combo()
        self.region.setAccessibleName(tr("Aranacak yer"))
        self.region.activated.connect(lambda *_: self.store(region=self.region.currentData()))
        self.ambiguity, self.strategy = combo(), combo()
        for control, choices, key, label in ((self.ambiguity, AMBIGUITY, "ambiguity", tr("Birden çok bulunursa")),
                                             (self.strategy, STRATEGIES, "strategy", tr("Karşılaştırma"))):
            for text, value in choices:
                control.addItem(text, value)
            control.setAccessibleName(label)
            control.activated.connect(lambda *_, control=control, key=key: self.store(**{key: control.currentData()}))
        self.scales = QCheckBox(tr("Farklı boyutlarda da ara"))
        self.scales.setToolTip(tr("Ekran ölçeği değişirse görsel yine bulunur. Arama biraz yavaşlar."))
        self.scales.clicked.connect(lambda on: self.store(scales=SCALES if on else [1.0]))
        self.rows(grid, ((tr("Görünen ad"), self.name), (tr("Koddaki adı"), self.key), (tr("En az eşleşme"), self.match),
                         (tr("Aranacak yer"), self.region), (tr("Birden çok bulunursa"), self.ambiguity), (tr("Karşılaştırma"), self.strategy)))
        grid.addWidget(self.scales, 6, 1)
        grid.setRowStretch(7, 1)
        layout.addWidget(self.build_search())
        layout.addWidget(self.build_use())
        layout.addStretch()
        self.stacked = None
        self.arrange()
        return page

    def card(self, title):
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(9)
        layout.addWidget(heading(title))
        holder, flow = QWidget(), FlowLayout()
        holder.setLayout(flow)
        layout.addWidget(holder)
        return card, layout, flow

    def build_search(self):
        card, layout, flow = self.card(tr("Şu an ekranda var mı?"))
        self.timeout = QSpinBox()
        self.timeout.setRange(0, 600)
        self.timeout.setValue(IMAGE_TIMEOUT)
        self.timeout.setSuffix(tr(" sn bekle"))
        self.timeout.setAccessibleName(tr("En çok bekleme (sn)"))
        self.search_btn = button(tr("Ekranda ara"), self.search, outline=True, glyph="scan")
        flow.addWidget(self.timeout)
        flow.addWidget(self.search_btn)
        self.answer = QLabel(tr("Xtudio penceresi aramaya katılmaz, arkasındaki ekrana bakılır."))
        self.answer.setProperty("muted", True)
        self.answer.setWordWrap(True)
        self.answer.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.answer)
        return card

    def build_use(self):
        card, _, flow = self.card(tr("Adım olarak ekle"))
        self.operation = combo()
        self.operation.setAccessibleName(tr("İşlem"))
        for item in IMAGE_OPERATIONS:
            if item.name in SIMPLE:
                self.operation.addItem(item.label, item.name)
        self.operation.setMinimumWidth(scaled(210))
        self.test_btn = button(tr("Teste ekle"), self.add_to_test, outline=True)
        self.draft_btn = button(tr("Taslağa ekle"), self.add_to_draft)
        for control in (self.operation, self.test_btn, self.draft_btn):
            flow.addWidget(control)
        return card

    def build_region(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.region_title = ElidedLabel("")
        self.show_btn = button(tr("Ekranda göster"), self.highlight, outline=True, glyph="target")
        self.region_retake = button(tr("Yeniden al"), self.retake, glyph="capture")
        self.region_delete = glyph_button("trash", tr("Bölgeyi sil"), self.delete)
        self.head(layout, self.region_title, (self.show_btn, self.region_retake, self.region_delete))
        self.region_note = muted("")
        self.region_note.setWordWrap(True)
        layout.addWidget(self.region_note)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        self.region_name = self.name_field(tr("Görünen ad"))
        self.rows(grid, ((tr("Görünen ad"), self.region_name),))
        layout.addLayout(grid)
        self.sketch = RegionSketch()
        layout.addWidget(self.sketch, 1)
        return page

    def arrange(self):
        stacked = self.pages.width() < scaled(620)
        if stacked == self.stacked:
            return
        self.stacked = stacked
        for widget in (self.visual, self.fields):
            self.columns.removeWidget(widget)
        self.columns.addWidget(self.visual, 0, 0)
        self.columns.addWidget(self.fields, 1 if stacked else 0, 0 if stacked else 1)
        self.columns.setColumnStretch(0, 1)
        self.columns.setColumnStretch(1, 0 if stacked else 1)

    def eventFilter(self, watched, event):
        if watched is self.pages and event.type() == QEvent.Type.Resize:
            self.arrange()
        return super().eventFilter(watched, event)

    def open_folder(self, folder):
        self.folder = folder
        self.folders.button(0 if folder == IMAGES else 1).setChecked(True)
        self.relative = ""
        self.refresh()

    def refresh(self, select=None):
        wanted = select or self.relative
        query, entries = self.filter.text().strip().casefold(), records(self.project, self.folder)
        with QSignalBlocker(self.list):
            self.list.clear()
            for relative, item in entries:
                name = item.get("name") or item.get("key") or relative
                if query and query not in name.casefold():
                    continue
                row = QListWidgetItem(name)
                row.setData(ROLE, relative)
                row.setToolTip(name if self.folder == IMAGES else f"{name}\n{region_text(item)}")
                if self.folder == IMAGES:
                    row.setSizeHint(QSize(0, scaled(50)))
                    if path := picture_path(self.project, item):
                        row.setIcon(QIcon(framed(thumbnail(path, 64, 40))))
                self.list.addItem(row)
            chosen = next((self.list.item(row) for row in range(self.list.count()) if self.list.item(row).data(ROLE) == wanted), None)
            chosen = chosen or (self.list.item(0) if self.list.count() else None)
            self.list.setCurrentItem(chosen)
        self.count.setText(str(len(entries)) if entries else "")
        images = self.folder == IMAGES
        self.empty_title.setText(tr("Henüz görsel yok") if images else tr("Henüz bölge yok"))
        self.empty_lead.setText(tr("Ekrandan al düğmesine bas ve aranacak yeri çerçevele. Görseller, seçici bulunamayan yerlerde ekrandaki görüntüye bakarak tıklamanı ve kontrol etmeni sağlar.") if images else
                                tr("Bölge, aramanın ekranın hangi kısmında yapılacağını söyler. Aynı görüntü birkaç yerde varsa doğru olanı seçmeni sağlar ve aramayı hızlandırır."))
        self.open_record(chosen.data(ROLE) if chosen else "")

    def show_image(self, target):
        key = target.removeprefix("images.")
        relative = next((relative for relative, item in records(self.project, IMAGES) if key in (item.get("key"), item.get("id"), relative)), "")
        self.filter.clear()
        self.folder = IMAGES
        self.folders.button(0).setChecked(True)
        self.refresh(relative)

    def show_record(self, relative):
        self.filter.clear()
        self.open_folder(relative.partition("/")[0])
        self.refresh(relative)

    def open_record(self, relative):
        changed, self.relative, self.record = relative != self.relative, relative, None
        if relative:
            try:
                self.record = read_json(self.project.path(relative))
            except (OSError, ValueError):
                self.relative = ""
        if self.record is None:
            self.pages.setCurrentIndex(0)
        elif self.folder == IMAGES:
            self.show_picture(changed)
        else:
            self.show_area()
        self.studio.update_guide()

    def used_text(self):
        places = usages(self.project, self.relative)
        names = []
        for path in places:
            try:
                names.append(read_json(self.project.path(path)).get("name") or path)
            except (OSError, ValueError, AttributeError):
                names.append(path)
        return tr("Kullanıldığı yerler: {}", ", ".join(names)) if names else tr("Henüz hiçbir testte kullanılmıyor")

    def show_picture(self, changed):
        record = self.record
        self.title.set_text(record.get("name") or record.get("key", ""))
        self.usage.set_text(self.used_text())
        offset = record.get("offset") or (0, 0)
        self.picture.show_image(picture_path(self.project, record), offset)
        controls = (self.match, self.region, self.ambiguity, self.strategy, self.scales, *self.offsets)
        blockers = [QSignalBlocker(control) for control in controls]
        self.name.setText(self.title.full)
        self.key.setText(code_name(self.project, record))
        self.match.setValue(round(record.get("similarity", IMAGE_MATCH / 100) * 100))
        self.region.clear()
        self.region.addItem(tr("Bütün ekran"), None)
        for relative, item in records(self.project, REGIONS):
            self.region.addItem(item.get("name") or relative, relative)
        self.region.setCurrentIndex(max(0, self.region.findData(record.get("region"))))
        self.ambiguity.setCurrentIndex(max(0, self.ambiguity.findData(record.get("ambiguity", "unique"))))
        self.strategy.setCurrentIndex(max(0, self.strategy.findData(record.get("strategy", "color"))))
        self.scales.setChecked(len(record.get("scales") or ()) > 1)
        for field, value in zip(self.offsets, offset):
            field.setValue(value)
        del blockers
        if changed:
            set_flag(self.answer, "error", False)
            self.answer.setText(tr("Xtudio penceresi aramaya katılmaz, arkasındaki ekrana bakılır."))
        self.pages.setCurrentIndex(1)

    def show_area(self):
        record = self.record
        self.region_title.set_text(record.get("name") or self.relative)
        self.region_name.setText(self.region_title.full)
        self.region_note.setText(f"{region_text(record)}. {self.used_text()}.")
        self.region_retake.setVisible(record.get("type", "screen") == "screen")
        self.sketch.show_region(record.get("rect") if record.get("type", "screen") == "screen" else None)
        self.pages.setCurrentIndex(2)

    def store(self, **values):
        if self.record is None:
            return False
        updated = {**self.record, **values}
        if updated.get("region") is None:
            updated.pop("region", None)
        if updated == self.record:
            return False
        if self.studio.call(lambda: self.project.save(self.relative, updated) or True) is None:
            return False
        self.record = updated
        return True

    def rename(self):
        if self.record is None:
            return
        field = self.name if self.folder == IMAGES else self.region_name
        try:
            name = checked_name(field.text())
        except ValueError as exc:
            field.setText(self.record.get("name", ""))
            self.studio.footer.message(str(exc), 6000, True)
            return
        if self.store(name=name):
            self.announce()

    def announce(self):
        self.studio.inspector.resources_changed.emit()
        self.refresh()

    def offset_picked(self, x, y):
        for field, value in zip(self.offsets, (x, y)):
            with QSignalBlocker(field):
                field.setValue(value)
        self.offset_typed()

    def offset_typed(self, *_):
        offset = [field.value() for field in self.offsets]
        self.picture.offset = tuple(offset)
        self.picture.update()
        self.store(offset=offset)

    def take(self):
        if self.folder == REGIONS:
            chosen = self.studio.take_region()
            relative = chosen[0] if chosen else ""
        else:
            relative = self.studio.take_pattern()
        if relative:
            self.refresh(relative)

    def open_more(self):
        menu = Menu(parent=self)
        if self.folder == IMAGES:
            menu.addAction(tr("Dosyadan seç…"), self.studio.import_image)
        else:
            menu.addAction(tr("Pencereye bağlı bölge…"), self.studio.new_region)
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def open_menu(self, position):
        item = self.list.itemAt(position)
        if not item:
            return
        menu = Menu(parent=self)
        menu.addAction(tr("Yeniden al"), self.retake).setEnabled(self.folder == IMAGES or self.record.get("type", "screen") == "screen")
        menu.addAction(tr("Çoğalt"), self.duplicate)
        menu.addSeparator()
        menu.addAction(tr("Sil"), self.delete)
        menu.exec(self.list.viewport().mapToGlobal(position))

    def duplicate(self):
        if relative := self.studio.call(lambda: self.project.duplicate(self.relative)):
            self.studio.inspector.resources_changed.emit()
            self.refresh(relative)

    def retake(self):
        relative, record = self.relative, self.record
        if record and self.studio.retake(relative, record):
            self.studio.inspector.resources_changed.emit()
            self.refresh(relative)

    def delete(self):
        if self.record is None:
            return
        name = self.record.get("name") or self.relative
        drafted = f"images.{self.record.get('key')}" in [step.get("target") for step in self.studio.recording_page.steps]
        if usages(self.project, self.relative) or drafted:
            place = tr("Kayıt ekranındaki taslakta kullanılıyor") if drafted else self.used_text()
            self.studio.message(tr("“{}” silinemez. {}. Önce o adımları değiştir.", name, place), True)
            return
        if not ask(self, tr("Sil"), tr("“{}” silinsin mi? Bu işlem geri alınamaz.", name), tr("Sil"), tr("Vazgeç"), danger=True):
            return
        remove = (lambda: delete_image(self.project, self.relative, self.record)) if self.folder == IMAGES else (lambda: self.project.delete(self.relative))
        self.studio.call(remove)
        self.relative = ""
        self.announce()

    def step(self):
        operation = next(item for item in IMAGE_OPERATIONS if item.name == self.operation.currentData())
        action, params = operation.build({**operation.defaults(), "eslesme": self.match.value()})
        return new_step(action, target=f"images.{self.record['key']}", params=params)

    def add_to_test(self):
        if self.record and self.studio.add_steps([self.step()]):
            self.studio.show_tests()

    def add_to_draft(self):
        page = self.studio.recording_page
        if self.record and page.editable:
            page.insert_steps([self.step()], len(page.steps))
            self.studio.message(tr("Taslağa eklendi. Kayıt ekranında görebilirsin."))

    def in_background(self, work):
        self.searching = True
        self.search_btn.setEnabled(False)
        self.show_btn.setEnabled(False)
        self.window_hidden = not exclude_from_capture(True)
        if self.window_hidden:
            self.studio.showMinimized()

        def run():
            try:
                self.found.emit(work(), None)
            except Exception as exc:
                self.found.emit(None, exc)
        QTimer.singleShot(260 if self.window_hidden else 60, lambda: threading.Thread(target=run, daemon=True).start())

    def search(self):
        if self.record and not self.searching:
            project, record, timeout = self.project, dict(self.record), self.timeout.value()
            set_flag(self.answer, "error", False)
            self.answer.setText(tr("Aranıyor…"))
            self.in_background(lambda: search_screen(project, record, timeout))

    def highlight(self):
        if self.record and not self.searching:
            project, relative = self.project, self.relative
            self.in_background(lambda: show_region(project, relative))

    def search_finished(self, result, error):
        self.searching = False
        exclude_from_capture(False)
        if self.window_hidden:
            self.studio.showNormal()
        self.search_btn.setEnabled(True)
        self.show_btn.setEnabled(True)
        if error is not None:
            self.studio.footer.message(explain(error), 8000, True)
            if self.folder == IMAGES:
                set_flag(self.answer, "error", True)
                self.answer.setText(explain(error))
            return
        if result is None:
            return
        count, score, spent = result
        percent = int(score * 100)
        set_flag(self.answer, "error", not count)
        if count == 1:
            text = tr("Bulundu. Eşleşme %{}, {} saniyede.", percent, seconds(round(spent, 1)))
        elif count:
            text = tr("{} yerde bulundu, en iyisi %{}. Arama bölgesi seçersen doğru olanı bulmak kolaylaşır.", count, percent)
        elif percent:
            text = tr("Bulunamadı. En çok benzeyen yer %{} eşleşiyor, aranan en az %{}.", percent, self.match.value())
        else:
            text = tr("Bulunamadı. Ekranda buna benzeyen bir yer yok.")
        self.answer.setText(text)
