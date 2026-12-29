import threading
import time

from PySide6.QtCore import QEvent, QPointF, QPropertyAnimation, QRectF, QSignalBlocker, QSize, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from app.projects.image_store import (checked_name, delete_image, delete_region, is_dynamic, looks_of, offsets_of, picture_path, records, region_choices, region_place, region_text,
                                      search_screen, show_region, usages)
from app.projects.sound_store import SOUNDS, delete_sound, samples_of
from app.language import folded, tr
from app.browser.object_info import seconds
from app.ui.steps.step_view import decimal
from app.projects.project import new_step, read_json
from app.projects.uses import used_steps, without_steps
from automation.errors import Cancelled
from automation.messages import explain
from automation.geometry import REACH, REACH_LIMITS, reach_of
from automation.vision import SAME_SIZE, SCALES
from automation.hearing import ALIKE, RATE, Ear, recorded, section
from automation.operations import IMAGE_MATCH, IMAGE_OPERATIONS, IMAGE_TIMEOUT, registry
from app.ui.components.delegates import SelectionDelegate
from app.ui.shell.footer import ElidedLabel
from app.ui.objects.object_panel import line, scroll_area
from app.ui.steps.look_row import LookRow
from app.ui.steps.operation_form import FlowLayout
from app.ui.components.placement import explain_with
from app.ui.components.preview import framed, paint_plus, read_pixmap, thumbnail
from app.ui.components.screen_overlay import exclude_from_capture
from app.ui.components.sheet import ask, choose
from app.ui.components.player import Player
from app.ui.components.slide import VolumeControl
from app.ui.components.sound_view import SoundWave
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import GlideRow, Menu, Splitter, blank_page, button, combo, glyph_button, heading, muted, set_flag

ROLE = Qt.ItemDataRole.UserRole
IMAGES, REGIONS = "images", "regions"
SECTIONS = (tr("Görseller"), IMAGES), (tr("Bölgeler"), REGIONS), (tr("Sesler"), SOUNDS)
EMPTY = {
    IMAGES: (tr("Henüz görsel yok"), tr("Ekrandan al düğmesine bas ve aranacak yeri çerçevele. Görseller, seçici bulunamayan yerlerde ekrandaki görüntüye bakarak tıklamanı ve kontrol etmeni sağlar.")),
    REGIONS: (tr("Henüz bölge yok"), tr("Bölge, aramanın ekranın hangi kısmında yapılacağını söyler. Aynı görüntü birkaç yerde varsa doğru olanı seçmeni sağlar ve aramayı hızlandırır.")),
    SOUNDS: (tr("Henüz ses yok"), tr("Ses kaydet düğmesine bas ve beklediğin sesi bilgisayarda çal. Test, aynı ses çaldı mı diye bakar.")),
}
LISTENED = 15
AWAY, APPEAR, SPARE = 250, 180, 90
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
        explain_with(self, tr("Tıklama noktasını değiştirmek için görselin üstüne veya çevresine tıkla."))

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
        paint_plus(painter, point)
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
    found = Signal(object, object, object)
    heard = Signal(object, object, object)

    def __init__(self, studio):
        super().__init__()
        self.studio, self.relative, self.record, self.folder, self.edits = studio, "", None, IMAGES, {}
        self.searching = self.maximized = False
        self.found.connect(self.search_finished)
        self.heard.connect(self.listen_finished)
        self.player, self.samples, self.listening = Player(), None, None
        self.playing = QTimer(self, interval=40, timeout=self.follow)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 8)
        outer.setSpacing(8)
        self.back = None
        self.back_btn = button("", self.go_back, outline=True, glyph="left")
        self.back_btn.hide()
        outer.addWidget(self.back_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.split = Splitter()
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
        self.pages.addWidget(scroll_area(self.build_sound()))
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
        top = GlideRow()
        top.setContentsMargins(14, 12, 14, 8)
        top.setSpacing(0)
        self.folders = QButtonGroup(self)
        for index, (label, folder) in enumerate(SECTIONS):
            control = button(label, lambda _=False, folder=folder: self.open_folder(folder))
            control.setCheckable(True)
            control.setProperty("segment", ("first", "middle", "last")[index])
            self.folders.addButton(control, index)
            top.addWidget(control, 1)
        self.folders.button(0).setChecked(True)
        layout.addLayout(top)
        actions = GlideRow()
        actions.setContentsMargins(14, 4, 14, 10)
        actions.setSpacing(8)
        self.take_btn = button(tr("Ekrandan al"), self.take, outline=True, glyph="capture")
        self.file_btn = glyph_button("open", tr("Dosyadan görsel seç"), self.studio.import_image)
        self.file_btn.setProperty("tool", True)
        self.fixed_btn = button(tr("Statik"), self.take, outline=True, glyph="region")
        self.fixed_btn.setToolTip(tr("Ekranda bir alan çizersin. Bölge hep ekranın aynı yerinde kalır."))
        self.moving_btn = button(tr("Dinamik"), self.studio.new_region, outline=True, glyph="follow")
        self.moving_btn.setToolTip(tr("Bir pencere seçersin. Pencere taşınınca bölge de onunla gider."))
        self.sound_btn = button(tr("Ses kaydet"), self.take, outline=True, glyph="audio")
        self.sound_btn.setToolTip(tr("Bilgisayardan çıkan sesi kaydeder. Mikrofonu dinlemez."))
        for control, share in ((self.take_btn, 1), (self.file_btn, 0), (self.fixed_btn, 1), (self.moving_btn, 1), (self.sound_btn, 1)):
            actions.addWidget(control, share)
        layout.addLayout(actions)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("Adına göre ara"))
        self.filter.setAccessibleName(tr("Depoda ara"))
        self.filter.textChanged.connect(lambda *_: self.refresh())
        search = QHBoxLayout()
        search.setContentsMargins(14, 0, 14, 10)
        search.addWidget(self.filter)
        layout.addLayout(search)
        layout.addWidget(line())
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Depodaki kayıtlar"))
        self.list.setProperty("inset", True)
        self.list.setItemDelegate(SelectionDelegate(self.list))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setIconSize(QSize(64, 40))
        self.list.currentItemChanged.connect(lambda item, _: self.open_record(item.data(ROLE) if item else ""))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.open_menu)
        rename = QShortcut(QKeySequence("F2"), self.list, self.rename_here)
        rename.setContext(Qt.ShortcutContext.WidgetShortcut)
        layout.addWidget(self.list, 1)
        return side

    def build_empty(self):
        page, layout, self.empty_title, self.empty_lead = blank_page()
        layout.addStretch()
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
        self.looks = LookRow(lambda: self.studio, self.picture, self.announce, lambda: self.show_picture(False), self.apply)
        visual.addWidget(self.looks, 1)
        aim = QHBoxLayout()
        aim.setSpacing(8)
        aim.addWidget(muted(tr("Tıklama noktası")))
        self.offsets = []
        for label in (tr("Ortadan yatay uzaklık"), tr("Ortadan dikey uzaklık")):
            field = QSpinBox()
            field.setRange(-5000, 5000)
            field.setSuffix(" px")
            field.setAccessibleName(label)
            explain_with(field, label)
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
        explain_with(self.match, tr("Ekrandaki görüntü bu görsele en az bu kadar benziyorsa bulunmuş sayılır."))
        self.match.valueChanged.connect(lambda value: self.edit(similarity=value / 100))
        self.region = combo()
        self.region.setAccessibleName(tr("Aranacak yer"))
        self.region.activated.connect(lambda *_: self.edit(region=self.region.currentData()))
        self.ambiguity, self.strategy = combo(), combo()
        for control, choices, key, label in ((self.ambiguity, AMBIGUITY, "ambiguity", tr("Birden çok bulunursa")),
                                             (self.strategy, STRATEGIES, "strategy", tr("Karşılaştırma"))):
            for text, value in choices:
                control.addItem(text, value)
            control.setAccessibleName(label)
            control.activated.connect(lambda *_, control=control, key=key: self.edit(**{key: control.currentData()}))
        self.scales = QCheckBox(tr("Farklı boyutlarda da ara"))
        explain_with(self.scales, tr("Görsel aynı boyutta bulunamazsa alttaki aralıktaki boyutlarda da aranır. Boyut değişince görüntü yeniden çizildiği için yalnız o zaman en az eşleşmenin 4 puan altı da kabul edilir, ama %90’ın altına inilmez."))
        self.scales.clicked.connect(self.switch_sizes)
        self.rows(grid, ((tr("Görünen ad"), self.name), (tr("Koddaki adı"), self.key), (tr("En az eşleşme"), self.match),
                         (tr("Aranacak yer"), self.region), (tr("Birden çok bulunursa"), self.ambiguity), (tr("Karşılaştırma"), self.strategy)))
        grid.addLayout(self.build_choices(), 6, 0, 1, 2)
        grid.addWidget(self.build_reach(), 7, 0, 1, 2)
        grid.setRowStretch(8, 1)
        layout.addWidget(self.build_search())
        layout.addWidget(self.build_use())
        layout.addStretch()
        self.stacked = None
        self.arrange()
        return page

    def build_reach(self):
        area = QWidget()
        row = QHBoxLayout(area)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.reach = []
        for label, lowest, highest in ((tr("En küçük boyut"), REACH_LIMITS[0], 100), (tr("En büyük boyut"), 100, REACH_LIMITS[1])):
            field = QSpinBox()
            field.setRange(lowest, highest)
            field.setSingleStep(5)
            field.setPrefix("%")
            field.setAccessibleName(label)
            explain_with(field, tr("Kaydettiğin görsele göre boyut. %100 aynı boyut, %200 iki katı demektir. Aralık genişledikçe arama yavaşlar ve yanlış eşleşme olasılığı artar."))
            field.valueChanged.connect(lambda *_: self.edit(size_range=[field.value() for field in self.reach]))
            row.addWidget(muted(label))
            row.addWidget(field)
            self.reach.append(field)
        row.addStretch()
        self.reach_area = area
        return area

    def switch_sizes(self, on):
        self.edit(scales=list(SCALES) if on else [1.0])
        self.reach_area.setVisible(on)

    def build_choices(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        self.choices = QWidget()
        kept = self.choices.sizePolicy()
        kept.setRetainSizeWhenHidden(True)
        self.choices.setSizePolicy(kept)
        pair = QHBoxLayout(self.choices)
        pair.setContentsMargins(6, 0, 0, 0)
        pair.setSpacing(6)
        self.apply_btn = button(tr("Uygula"), self.apply, primary=True)
        self.cancel_btn = button(tr("Vazgeç"), self.discard)
        pair.addWidget(self.apply_btn)
        pair.addWidget(self.cancel_btn)
        self.choices.hide()
        row.addWidget(self.scales)
        row.addWidget(self.choices)
        row.addStretch()
        return row

    def show_choices(self):
        shown = bool(self.edits)
        if shown == (not self.choices.isHidden()):
            return
        self.choices.setVisible(shown)
        if shown:
            effect = QGraphicsOpacityEffect(self.choices)
            self.choices.setGraphicsEffect(effect)
            self.appearing = QPropertyAnimation(effect, b"opacity", self.choices)
            self.appearing.setDuration(APPEAR)
            self.appearing.setStartValue(0.0)
            self.appearing.setEndValue(1.0)
            self.appearing.finished.connect(lambda: self.choices.setGraphicsEffect(None))
            self.appearing.start()

    def edit(self, **values):
        if self.record is not None:
            absent = {"region": None, "ambiguity": "unique", "strategy": "color", "scales": [1.0], "offset": [0, 0], "size_range": list(REACH)}
            self.edits.update(values)
            self.edits = {key: value for key, value in self.edits.items() if value != self.record.get(key, absent.get(key))}
            self.show_choices()

    def apply(self, *_):
        edits, self.edits = self.edits, {}
        if edits and self.project and self.project.path(self.relative).is_file() and self.store(**edits):
            self.studio.saved(self.title.full)
        self.show_choices()

    def discard(self, *_):
        self.edits = {}
        self.show_picture(False)

    def hideEvent(self, event):
        super().hideEvent(event)
        if not event.spontaneous():
            self.apply()
            self.quiet()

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
        self.search_text = tr("Ekranda ara")
        self.search_btn = button(self.search_text, self.search, outline=True, glyph="scan")
        flow.addWidget(self.timeout)
        flow.addWidget(self.search_btn)
        self.answer = QLabel(tr("Arama sürerken Xtudio ekrandan çekilir, bitince geri gelir."))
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
        self.region_retake = button(tr("Yeniden al"), self.retake, glyph="resize")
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

    def build_sound(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.sound_title = ElidedLabel("")
        self.play_btn = button(tr("Dinle"), self.play, outline=True, glyph="run")
        self.volume = VolumeControl(self.player)
        self.head(layout, self.sound_title, (self.volume, self.play_btn, button(tr("Yeniden kaydet"), self.retake, glyph="audio"), glyph_button("trash", tr("Sesi sil"), self.delete)))
        self.sound_note = muted("")
        self.sound_note.setWordWrap(True)
        layout.addWidget(self.sound_note)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        self.sound_name = self.name_field(tr("Görünen ad"))
        self.rows(grid, ((tr("Görünen ad"), self.sound_name),))
        layout.addLayout(grid)
        self.wave = SoundWave()
        self.wave.trimmed.connect(self.trim)
        layout.addWidget(self.wave, 1)
        hint = muted(tr("Testte yalnız iki çizginin arasındaki bölüm aranır. Gereksiz yerleri dışarıda bırakmak için çizgileri sürükle."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        card, column, flow = self.card(tr("Şu an çalıyor mu?"))
        self.listen_btn = button(tr("Dinlemeyi başlat"), self.listen_now, outline=True, glyph="audio")
        flow.addWidget(self.listen_btn)
        self.sound_answer = muted("")
        self.sound_answer.setWordWrap(True)
        column.addWidget(self.sound_answer)
        layout.addWidget(card)
        card, _, flow = self.card(tr("Adım olarak ekle"))
        self.sound_step = combo()
        self.sound_step.setAccessibleName(tr("İşlem"))
        for text, value in ((tr("Bu ses çaldı mı"), "kayitli"), (tr("Bu ses çalmadı mı"), "kayitsiz")):
            self.sound_step.addItem(text, value)
        self.sound_step.setMinimumWidth(scaled(210))
        for control in (self.sound_step, button(tr("Teste ekle"), self.add_to_test, outline=True), button(tr("Taslağa ekle"), self.add_to_draft)):
            flow.addWidget(control)
        layout.addWidget(card)
        return page

    def arrange(self):
        stacked = self.pages.width() < sum(part.minimumSizeHint().width() for part in (self.visual, self.fields)) + SPARE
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
        self.folders.button([name for _, name in SECTIONS].index(folder)).setChecked(True)
        self.relative = ""
        self.refresh()

    def start_over(self):
        self.edits = {}
        with QSignalBlocker(self.filter):
            self.filter.clear()
        self.offer_return()
        self.open_folder(IMAGES)

    def refresh(self, select=None):
        wanted = select or self.relative
        query, entries = folded(self.filter.text()), records(self.project, self.folder)
        self.list.setIconSize(QSize(64, 40) if self.folder == IMAGES else QSize(scaled(18), scaled(18)))
        with QSignalBlocker(self.list):
            self.list.clear()
            for relative, item in entries:
                name = item.get("name") or item.get("key") or relative
                if query and query not in folded(name):
                    continue
                row = QListWidgetItem(name)
                row.setData(ROLE, relative)
                row.setToolTip(f"{name}\n{region_text(item)}" if self.folder == REGIONS else name)
                if self.folder == REGIONS:
                    row.setIcon(icon("follow" if is_dynamic(item) else "region", colors()["muted"], size=scaled(18)))
                elif self.folder == SOUNDS:
                    row.setIcon(icon("audio", colors()["muted"], size=scaled(18)))
                else:
                    row.setSizeHint(QSize(0, scaled(50)))
                    if len(looks_of(item)) > 1:
                        row.setText(f"{name} ({len(looks_of(item))})")
                    if path := picture_path(self.project, item):
                        row.setIcon(QIcon(framed(thumbnail(path, 64, 40))))
                self.list.addItem(row)
            chosen = next((self.list.item(row) for row in range(self.list.count()) if self.list.item(row).data(ROLE) == wanted), None)
            chosen = chosen or (self.list.item(0) if self.list.count() else None)
            self.list.setCurrentItem(chosen)
        for index, (label, folder) in enumerate(SECTIONS):
            total = len(records(self.project, folder))
            self.folders.button(index).setText(f"{label} ({total})" if total else label)
        for control, folder in ((self.take_btn, IMAGES), (self.file_btn, IMAGES), (self.fixed_btn, REGIONS), (self.moving_btn, REGIONS), (self.sound_btn, SOUNDS)):
            control.setVisible(folder == self.folder)
        self.filter.setVisible(bool(entries))
        title, lead = (tr("Bu adla kayıt yok"), tr("Aramayı değiştir veya temizle.")) if entries else EMPTY[self.folder]
        self.empty_title.setText(title)
        self.empty_lead.setText(lead)
        self.open_record(chosen.data(ROLE) if chosen else "")

    def offer_return(self, back=None, number=0):
        self.back = back
        self.back_btn.setText(tr("{}. adıma dön", number) if number else tr("Geri dön"))
        self.back_btn.setVisible(back is not None)

    def go_back(self):
        back = self.back
        if back and not back():
            self.studio.show_tests()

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
        changed = relative != self.relative
        if changed:
            self.apply()
            self.quiet()
        self.relative, self.record = relative, None
        if relative:
            try:
                self.record = read_json(self.project.path(relative))
            except (OSError, ValueError):
                self.relative = ""
        if self.record is None:
            self.pages.setCurrentIndex(0)
        elif self.folder == IMAGES:
            self.show_picture(changed)
        elif self.folder == SOUNDS:
            self.show_sound(changed)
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
        record = {**self.record, **self.edits}
        self.title.set_text(record.get("name") or record.get("key", ""))
        self.usage.set_text(self.used_text())
        self.looks.show_looks(self.relative)
        offset = offsets_of(record).get(self.looks.chosen, (0, 0))
        self.picture.show_image(self.looks.path(), offset)
        controls = (self.match, self.region, self.ambiguity, self.strategy, self.scales, *self.reach, *self.offsets)
        blockers = [QSignalBlocker(control) for control in controls]
        self.name.setText(self.title.full)
        self.key.setText(code_name(self.project, record))
        self.match.setValue(round(record.get("similarity", IMAGE_MATCH / 100) * 100))
        self.region.clear()
        for value, label in region_choices(self.project, record.get("region")):
            self.region.addItem(label, value)
        self.region.setCurrentIndex(max(0, self.region.findData(record.get("region"))))
        self.ambiguity.setCurrentIndex(max(0, self.ambiguity.findData(record.get("ambiguity", "unique"))))
        self.strategy.setCurrentIndex(max(0, self.strategy.findData(record.get("strategy", "color"))))
        self.scales.setChecked(len(record.get("scales") or ()) > 1)
        self.reach_area.setVisible(self.scales.isChecked())
        for field, value in zip(self.reach, reach_of(record)):
            field.setValue(value)
        for field, value in zip(self.offsets, offset):
            field.setValue(value)
        del blockers
        if changed:
            set_flag(self.answer, "error", False)
            self.answer.setText(tr("Arama sürerken Xtudio ekrandan çekilir, bitince geri gelir."))
        self.show_choices()
        self.pages.setCurrentIndex(1)

    def show_area(self):
        record = self.record
        self.region_title.set_text(record.get("name") or self.relative)
        self.region_name.setText(self.region_title.full)
        self.region_note.setText(f"{region_text(record)}. {self.used_text()}.")
        self.sketch.show_region(region_place(self.project, record))
        self.pages.setCurrentIndex(2)

    def show_sound(self, changed):
        record = self.record
        self.sound_title.set_text(record.get("name") or self.relative)
        self.sound_name.setText(self.sound_title.full)
        self.samples = samples_of(self.project, record)
        length = 0 if self.samples is None else len(self.samples) / RATE
        start, end = record.get("start", 0), record.get("end") or length
        self.wave.show_sound(self.samples, start, end)
        self.play_btn.setEnabled(self.samples is not None)
        self.listen_btn.setEnabled(self.samples is not None)
        self.sound_note.setText(tr("{} saniyelik ses. {}.", decimal(round(end - start, 1)), self.used_text()))
        if changed and not self.listening:
            set_flag(self.sound_answer, "error", False)
            self.sound_answer.setText(tr("Dinlemeyi başlat, sonra sesi çal. Kayıtla ne kadar benzediğini yüzde olarak görürsün."))
        self.pages.setCurrentIndex(3)

    def trim(self, start, end):
        self.quiet()
        if self.store(start=start, end=end):
            self.studio.saved(self.sound_title.full)
            self.show_sound(False)

    def play(self):
        if self.playing.isActive():
            self.quiet()
        elif self.samples is not None:
            self.player.play(section(self.samples, self.record))
            self.play_btn.setText(tr("Durdur"))
            self.playing.start()

    def follow(self):
        self.wave.place = self.player.place()
        self.wave.update()
        if self.wave.place is None:
            self.quiet()

    def quiet(self):
        if self.playing.isActive():
            self.playing.stop()
            self.player.stop()
            self.play_btn.setText(tr("Dinle"))
            self.wave.place = None
            self.wave.update()

    def listen_now(self):
        if self.listening:
            self.listening.set()
            return
        self.quiet()
        project, relative, halted = self.project, self.relative, threading.Event()
        self.listening = halted
        self.listen_btn.setText(tr("Dinlemeyi durdur"))
        set_flag(self.sound_answer, "error", False)
        self.sound_answer.setText(tr("Dinleniyor. Şimdi sesi çal."))

        def go_on():
            if halted.is_set():
                raise Cancelled("Execution stopped.")

        def run():
            ear = None
            try:
                _, voice = recorded(project, relative)
                ear = Ear()
                result = ear.hunt(voice, ear.index(), LISTENED, ALIKE / 100, go_on), None
            except Exception as exc:
                result = None, exc
            finally:
                if ear:
                    ear.close()
            self.heard.emit(*result, relative)

        threading.Thread(target=run, daemon=True).start()

    def listen_finished(self, result, error, asked):
        self.listening = None
        self.listen_btn.setText(tr("Dinlemeyi başlat"))
        if asked != self.relative or isinstance(error, Cancelled):
            self.sound_answer.setText("")
            return
        score = int(result["score"] * 100) if result else 0
        set_flag(self.sound_answer, "error", error is not None or score < ALIKE)
        self.sound_answer.setText(explain(error) if error is not None else tr("Çaldı. Benzerlik %{}.", score) if score >= ALIKE else
                                  tr("Çalmadı. En çok benzeyen ses %{}.", score) if result["loud"] else tr("Bu sürede bilgisayardan hiç ses çıkmadı."))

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
        field = {IMAGES: self.name, REGIONS: self.region_name, SOUNDS: self.sound_name}[self.folder]
        try:
            name = checked_name(field.text())
        except ValueError as exc:
            field.setText(self.record.get("name", ""))
            self.studio.footer.message(explain(exc), 6000, True)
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
        if self.looks.place:
            self.edit(offsets={**(self.edits.get("offsets") or self.record.get("offsets") or {}), self.looks.chosen: offset})
        else:
            self.edit(offset=offset)

    def take(self):
        if self.folder == REGIONS:
            chosen = self.studio.take_region()
            relative = chosen[0] if chosen else ""
        elif self.folder == SOUNDS:
            self.quiet()
            relative = (self.studio.take_sound() or ("",))[0]
        else:
            relative = self.studio.take_pattern()
        if relative:
            self.refresh(relative)

    def open_menu(self, position):
        item = self.list.itemAt(position)
        if not item:
            return
        menu = Menu(parent=self)
        menu.addAction(tr("Yeniden adlandır"), self.rename_here).setShortcut("F2")
        menu.addAction(tr("Yeniden kaydet") if self.folder == SOUNDS else tr("Yeniden al"), self.retake)
        menu.addAction(tr("Çoğalt"), self.duplicate)
        menu.addSeparator()
        menu.addAction(tr("Sil"), self.delete)
        menu.exec(self.list.viewport().mapToGlobal(position))

    def rename_here(self):
        if self.record and (name := self.studio.prompt(tr("Yeniden adlandır"), tr("Görünen ad"), self.record.get("name", ""))) and self.store(name=name):
            self.announce()

    def duplicate(self):
        if relative := self.studio.call(lambda: self.project.duplicate(self.relative)):
            self.studio.inspector.resources_changed.emit()
            self.refresh(relative)

    def retake(self):
        self.apply()
        self.quiet()
        relative, record = self.relative, self.record
        if record and self.folder == IMAGES:
            self.looks.take(self.looks.chosen)
        elif record and self.studio.retake(relative, record):
            self.studio.inspector.resources_changed.emit()
            self.refresh(relative)

    def delete(self):
        if self.record is None:
            return
        name = self.record.get("name") or self.relative
        drafted = self.folder == IMAGES and f"images.{self.record.get('key')}" in [step.get("target") for step in self.studio.recording_page.steps]
        if usages(self.project, self.relative) or drafted:
            self.release(name, drafted)
            return
        if not ask(self, tr("Sil"), tr("“{}” silinsin mi? Bu işlem geri alınamaz.", name), tr("Sil"), tr("Vazgeç"), danger=True):
            return
        self.remove()

    def remove(self):
        self.quiet()
        project, relative, record = self.project, self.relative, self.record
        self.studio.call({IMAGES: lambda: delete_image(project, relative, record), REGIONS: lambda: delete_region(project, relative), SOUNDS: lambda: delete_sound(project, relative, record)}[self.folder])
        self.relative = ""
        self.announce()

    def release(self, name, drafted):
        if not self.studio.save_all():
            return
        used, image, sound = used_steps(self.project, self.relative), self.folder == IMAGES, self.folder == SOUNDS
        count = sum(map(len, used.values()))
        places = [*map(self.studio.title_of, sorted(usages(self.project, self.relative))), *((tr("Kayıt ekranındaki taslak"),) if drafted else ())]
        detail = tr("Kullanıldığı yerler: {}", ", ".join(places)) + "\n" + (
            tr("Silersen bu adımlar görselsiz kalır ve sarı görünür. Görseli sonradan yeniden alabilirsin.") if image else
            tr("Silersen bu adımların arayacağı sesi yeniden seçmen gerekir.") if sound else
            tr("Silersen bu adımların aranacağı yeri yeniden seçmen gerekir."))
        also = QCheckBox(tr("Kullanan {} adımı da testlerden sil", count)) if count else None
        answer = choose(self, tr("Kullanılan görsel") if image else tr("Kullanılan ses") if sound else tr("Kullanılan bölge"), tr("“{}” kullanılıyor. Ne yapmak istersin?", name),
                        (("retake", tr("Yeniden kaydet") if sound else tr("Yeniden al")), ("delete", tr("Yine de sil")), ("", tr("Vazgeç"))),
                        detail=detail, glyph="warning", role="logo", risky="delete", extra=also)
        if answer == "retake":
            self.retake()
        elif answer == "delete" and (not (also and also.isChecked()) or self.studio.rewrite(without_steps(self.project, used))):
            self.remove()

    def step(self):
        if self.folder == SOUNDS:
            operation = registry()["windows_sesini_dogrula"]
            action, params = operation.build({**operation.defaults(), "beklenen_deger": self.sound_step.currentData(), "ses": self.relative})
            return new_step(action, params=params)
        operation = next(item for item in IMAGE_OPERATIONS if item.name == self.operation.currentData())
        action, params = operation.build({**operation.defaults(), "eslesme": self.match.value()})
        return new_step(action, target=f"images.{self.record['key']}", params=params)

    def trials(self):
        return self.show_btn, self.play_btn

    def add_to_test(self):
        self.apply()
        if self.record and self.studio.add_steps([self.step()]):
            self.studio.show_tests()

    def add_to_draft(self):
        self.apply()
        page = self.studio.recording_page
        if self.record and page.editable:
            page.insert_steps([self.step()], len(page.steps))
            self.studio.message(tr("Taslağa eklendi. Kayıt ekranında görebilirsin."))

    def in_background(self, work, searching=False):
        self.searching, asked = True, self.relative
        self.halted = threading.Event()
        self.search_btn.setText(tr("Aramayı durdur") if searching else self.search_text)
        self.search_btn.setEnabled(searching)
        self.show_btn.setEnabled(False)
        self.maximized = self.studio.isMaximized()
        rest = 0 if exclude_from_capture(True) else AWAY
        self.studio.showMinimized()

        def run():
            try:
                result = work(), None
            except Exception as exc:
                result = None, exc
            time.sleep(rest / 1000)
            self.found.emit(*result, asked)
        QTimer.singleShot(rest, lambda: threading.Thread(target=run, daemon=True).start())

    def search(self):
        if self.searching:
            self.halted.set()
            self.search_btn.setEnabled(False)
        elif self.record:
            project, record, timeout = self.project, {**self.record, **self.edits}, self.timeout.value()
            set_flag(self.answer, "error", False)
            self.answer.setText(tr("Aranıyor…"))
            self.in_background(lambda: search_screen(project, record, timeout, self.go_on), True)

    def go_on(self):
        if self.halted.is_set():
            raise Cancelled("Execution stopped.")

    def highlight(self):
        if self.record and not self.searching:
            project, relative = self.project, self.relative
            self.in_background(lambda: show_region(project, relative))

    def search_finished(self, result, error, asked):
        self.searching = False
        self.search_btn.setText(self.search_text)
        exclude_from_capture(False)
        self.studio.showMaximized() if self.maximized else self.studio.showNormal()
        self.studio.raise_()
        self.studio.activateWindow()
        self.search_btn.setEnabled(True)
        self.show_btn.setEnabled(True)
        if isinstance(error, Cancelled):
            self.studio.footer.message(tr("Arama durduruldu."))
            if asked == self.relative:
                self.answer.setText("")
            return
        if asked != self.relative:
            self.studio.footer.message(tr("Arama bitti ama başka bir kayıt açık. Sonucu görmek için o kayda dönüp yeniden ara."), 8000)
            return
        if error is not None:
            self.studio.footer.message(explain(error), 8000, True)
            if self.folder == IMAGES:
                set_flag(self.answer, "error", True)
                self.answer.setText(explain(error))
            return
        if result is None:
            return
        count, score, spent, scale = result
        percent = int(score * 100)
        set_flag(self.answer, "error", not count)
        if count == 1:
            took = seconds(max(.1, round(spent, 1)))
            text = tr("Bulundu. Eşleşme %{}, {} saniyede.", percent, took) if abs(scale - 1) < SAME_SIZE else tr("Bulundu. Ekranda %{} boyutunda, eşleşme %{}, {} saniyede.", round(scale * 100), percent, took)
        elif count:
            text = tr("{} yerde bulundu, en iyisi %{}. Arama bölgesi seçersen doğru olanı bulmak kolaylaşır.", count, percent)
        elif percent:
            text = tr("Bulunamadı. En çok benzeyen yer %{} eşleşiyor, aranan en az %{}.", percent, self.match.value())
        else:
            text = tr("Bulunamadı. Ekranda buna benzeyen bir yer yok.")
        self.answer.setText(text)
