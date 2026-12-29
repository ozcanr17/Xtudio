import copy
import re
from collections import namedtuple

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.projects.image_store import looks_of
from app.projects.project import new_step, read_json
from app.browser.web_catalog import display_name, engine_of
from app.projects.sites import current_site, filled, page_at, site_of, values_of
from app.projects.image_links import SOURCE, image_key
from automation.actions import SPARABLE
from automation.operations import (CHECK, SPARE, IMAGE_NAMES, IMAGE_TIMEOUT, KEYWORDS, READERS, READING, TYPES, USE, describe_step, element_type, free_operations,
                                   object_operations, registry, sections, type_label)
from automation import passwords
from automation.script import NOTE
from automation.flow import assigned, offered
from automation.inspection import ascii_key
from automation.steps import CONDITIONS, FIRST, HEADERS, LOOPS, OTHERWISE, PLAIN, block_end, chain_end, is_condition, is_header, level_of, nested, options_of, patience, reach_of, wait_params
from app.browser.web_recording import repaired
from app.language import alphabetic, folded, tr
from app.ui.components.delegates import RowTree, TreeDelegate
from app.ui.shell.footer import ElidedLabel
from app.ui.objects.object_panel import line, scroll_area
from app.ui.steps.operation_form import Missing, OperationForm, read_timeout
from app.ui.steps.operation_picker import OperationPicker, operation_row
from app.ui.steps.step_clipboard import embedded, loose_target
from app.ui.steps.spare_row import SpareRow
from app.ui.steps.step_dialog import called, target_options
from app.ui.components.passwords import home_of
from app.ui.components.placement import explain_with, keep_inside
from app.ui.components.preview import ImagePreview, PictureStage
from app.ui.steps.look_row import LookRow
from app.ui.steps.step_view import UNTIMED, decimal, default_timeout, kind as step_kind, picture_of
from app.ui.components.theme import colors, icon, icon_pixmap, scaled
from app.ui.components.widgets import GlideRow, Menu, button, combo, glyph_button, heading, muted, set_flag, way_button
from automation.messages import explain

ROLE = Qt.ItemDataRole.UserRole
FREE = ("tikla", "yaz", "sayfaya_git", "sayfanin_acilmasini_bekle", "bekle", "sayfada_yaziyi_kontrol_et", "durumu_kontrol_et", "metni_oku", "tarayici_ac")
IMAGE_TWINS = {"gorunuyorsa": "gorsel_gorunuyorsa", "gorunurse_tikla": "gorsel_gorunurse_tikla", "tikla": "gorsele_tikla", "yaz": "gorsele_yaz", "uzerine_gel": "gorselin_uzerine_gel", "durumu_kontrol_et": "gorseli_kontrol_et", "metni_oku": "gorseldeki_yaziyi_oku", "metni_kontrol_et": "gorseldeki_yaziyi_kontrol_et",
               "gorunmesini_bekle": "gorseli_bekle"}
OBJECT_TWINS = {image: plain for plain, image in IMAGE_TWINS.items()}
SHARED_FIELDS = {"deger", "tur", "basili_tus", "saniye"}
PAGE_USES = {"sayfaya_git": "sayfa_adresi", "yeni_sekme_ac": "sayfa_adresi", "sayfanin_acilmasini_bekle": "adres", "sayfa_adresini_dogrula": "beklenen_deger"}
WAITED, WAITED_FOR = {"izle": True, "acilmazsa": "hata"}, {"sayfanin_acilmasini_bekle"}
ASKED = ("gorunuyorsa", "gorsel_gorunuyorsa", "sayfada_yazi_varsa", "degisken_varsa", "deger_uyuyorsa", "tikla", "durumu_kontrol_et", "metni_kontrol_et")
TARGETS = {"pattern": tr("Görsel"), "function": tr("Kütüphane işlevi"), "window": tr("Pencere")}
NAMED = {"web.url": "adres", "web.title": "baslik", "vision.ocr": "ekran_yazisi", "data.part": "parca", "data.calculate": "sonuc", "data.make": "uretilen"}
BY_CLICK, CHANGE, CLOSE = tr("Tıklayarak"), tr("Değiştir"), tr("Kapat")
NEW, NUMBERED = tr("Yeni adım ekle"), tr("{}. adım")


Place = namedtuple("Place", "url near tested")


class Choice:
    __slots__ = ("key", "label", "kind", "engine", "entry", "target", "url", "shown")

    def __init__(self, key, label, kind, engine="", entry=None, target="", url="", shown=""):
        self.key, self.label, self.kind, self.engine = key, label, kind, engine
        self.entry, self.target, self.url, self.shown = entry, target, url, shown or label


def cleaned(name):
    return re.sub(r"\W+", "_", str(name).strip()).strip("_")


def section(title):
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 15, 16, 17)
    layout.setSpacing(11)
    top = GlideRow()
    top.addWidget(heading(title), 1)
    layout.addLayout(top)
    return box, layout, top


def pressable(label, control):
    label.setCursor(Qt.CursorShape.PointingHandCursor)
    label.clicked.connect(control.click)


def change_button(callback, hint):
    control = button(CHANGE, callback, outline=True)
    control.setToolTip(hint)
    return control


class StepPanel(QFrame):
    applied = Signal(dict)
    edited = Signal()
    created = Signal(dict)
    add_requested = Signal()
    settings_requested = Signal(str)
    dialog_requested = Signal()
    inside_requested = Signal()
    take_requested = Signal()
    otherwise_requested = Signal()
    read_requested = Signal()
    choice_changed = Signal()
    closed = Signal()

    def __init__(self, project, inspector=None, *, add_label=tr("Adımı ekle"), only_new=False, embed=False):
        super().__init__()
        self.setProperty("panel", True)
        self.project, self.inspector, self.only_new, self.embed = project, inspector, only_new, embed
        self.step = self.saved = None
        self.invalid, self.around, self.travelled = False, None, None
        self.number, self.lonely, self.begun = 0, False, ""
        self.fresh, self.when = only_new, False
        self.choices, self.items, self.captions = {}, {}, []
        self.choice = self.operation = None
        self.operations = {}
        self.changing_object = self.choosing = False
        self.setMinimumWidth(scaled(394))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        top = GlideRow()
        top.setContentsMargins(16, 9, 14, 9)
        self.title = heading("")
        self.title.setMinimumHeight(30)
        self.subtitle = ElidedLabel("")
        self.subtitle.setProperty("muted", True)
        top.addWidget(self.title)
        top.addSpacing(6)
        top.addWidget(self.subtitle, 1)
        self.close_btn = glyph_button("close", tr("Paneli kapat"), self.closed.emit)
        self.close_btn.hide()
        top.addWidget(self.close_btn)
        outer.addLayout(top)
        outer.addWidget(line())
        self.body = QWidget()
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.build_objects(layout)
        self.build_operations(layout)
        self.details = QWidget()
        details = QVBoxLayout(self.details)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(0)
        layout.addWidget(self.details)
        self.build_parameters(details)
        self.build_block(details)
        details.addWidget(self.more_area)
        layout.addStretch(1)
        self.blank = QWidget()
        blank = QVBoxLayout(self.blank)
        blank.setContentsMargins(16, 18, 16, 18)
        blank.setSpacing(12)
        note = muted(tr("Düzenlemek için listeden bir adım seç. Yeni bir adım eklersen önce boş gelir, ne yapacağını burada seçersin."))
        note.setWordWrap(True)
        blank.addWidget(note)
        self.new_btn = button(tr("Adım ekle"), self.add_requested.emit, outline=True, glyph="add")
        blank.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignLeft)
        blank.addStretch()
        self.scroll = scroll_area(self.body)
        outer.addWidget(self.scroll, 1)
        outer.addWidget(self.blank, 1)
        self.build_footer(outer, add_label)
        if inspector:
            inspector.catalog_changed.connect(self.refresh)
            inspector.resources_changed.connect(self.refresh)
            inspector.picking_changed.connect(self.show_picking)
        self.refresh()
        if only_new:
            self.start_new()
        else:
            self.show_step(None)

    def build_objects(self, layout):
        self.object_box = QWidget()
        around = QVBoxLayout(self.object_box)
        around.setContentsMargins(0, 0, 0, 0)
        around.setSpacing(0)
        around.addWidget(caption := heading(tr("Neyin üzerinde?")))
        caption.setContentsMargins(16, 13, 16, 0)
        self.ways = QWidget()
        ways = QHBoxLayout(self.ways)
        ways.setContentsMargins(12, 10, 12, 10)
        ways.setSpacing(6)
        self.pick_btn = way_button("pick", BY_CLICK, tr("Tıklayarak seç: tarayıcıda veya bir uygulamada öğeye tıkla. Yeni adımda işlem kendiliğinden eklenir."), self.pick_main)
        self.list_btn = way_button("list", tr("Listeden"), tr("Listeden seç: kayıtlı nesnelerden veya görsellerden birini kullan."), self.toggle_list)
        self.capture_btn = way_button("capture", tr("Ekrandan"), tr("Ekrandan görsel al: ekran donar, aranacak parçayı çerçevelersin."), lambda: self.use_image(self.inspector.studio.take_pattern(*self.lost_image())))
        self.file_btn = way_button("open", tr("Dosyadan"), tr("Dosyadan seç: bilgisayarındaki bir görseli kullan. Adım onu ekranda arar."), lambda: self.use_image(self.inspector.studio.choose_pattern(*self.lost_image())))
        for control in (self.pick_btn, self.list_btn, self.capture_btn, self.file_btn):
            ways.addWidget(control)
            if control is not self.list_btn and self.inspector is None:
                control.hide()
        self.chosen_box = QWidget()
        content = QVBoxLayout(self.chosen_box)
        content.setContentsMargins(16, 10, 16, 13)
        content.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(9)
        self.chosen_icon = QLabel()
        row.addWidget(self.chosen_icon)
        self.chosen = ElidedLabel("")
        self.chosen.setProperty("strong", True)
        self.chosen_kind = muted("")
        row.addWidget(self.chosen, 1)
        row.addWidget(self.chosen_kind)
        row.addSpacing(3)
        self.object_btn = change_button(lambda: self.show_ways(not self.changing_object), tr("Bu adımın nesnesini veya görselini değiştir"))
        row.addWidget(self.object_btn)
        content.addLayout(row)
        pressable(self.chosen, self.object_btn)
        self.picture = PictureStage()
        shown = QVBoxLayout()
        shown.setSpacing(4)
        self.image_btn = button(tr("Görsel ayarları"), lambda: self.settings_requested.emit(self.choice.target), quiet=True, glyph="settings")
        self.image_btn.setToolTip(tr("Görünen adı, tıklama noktasını ve eşleşme yüzdesini Depo ekranında değiştir."))
        self.looks = LookRow(lambda: self.inspector.studio, self.picture, self.show_chosen_looks, self.show_chosen_looks)
        shown.addWidget(self.looks)
        content.addLayout(shown)
        self.spare, self.seeking = None, False
        self.spare_row = SpareRow()
        self.spare_row.ways = (*((("pick", tr("Tıklayarak nesne seç"), "pick"),) if self.inspector else ()), ("list", tr("Listeden nesne veya görsel seç"), "list"),
                               *((("capture", tr("Ekrandan görsel al"), "capture"), ("file", tr("Dosyadan görsel seç"), "open")) if self.inspector else ()))
        self.spare_row.asked.connect(self.seek_spare)
        self.spare_row.dropped.connect(lambda: self.set_spare(None))
        self.spare_row.swapped.connect(self.swap_spare)
        content.addWidget(self.spare_row)
        self.drop_btn = button("", self.clear_step, quiet=True, glyph="close")
        self.drop_btn.setToolTip(tr("Adımı boşaltır, bütün işlemler yeniden seçilebilir. Vazgeç dersen eski hâline döner."))
        self.looks.tools.insertWidget(1, self.image_btn)
        self.looks.remove_btn.setText("")
        self.looks.remove_btn.setToolTip(tr("Gruptan çıkar"))
        self.looks.remove_btn.setAccessibleName(tr("Gruptan çıkar"))
        self.drop_box = QWidget()
        dropping = QHBoxLayout(self.drop_box)
        dropping.setContentsMargins(8, 0, 16, 10)
        dropping.addWidget(self.drop_btn)
        dropping.addStretch()
        self.catalog_box = QWidget(self, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.catalog_box.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.catalog_box.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        frame = QFrame()
        frame.setProperty("popup", True)
        holder = QVBoxLayout(self.catalog_box)
        holder.setContentsMargins(0, 0, 0, 0)
        holder.addWidget(frame)
        content = QVBoxLayout(frame)
        content.setContentsMargins(12, 12, 12, 12)
        content.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Nesne ara"))
        self.search.setAccessibleName(tr("Nesne ara"))
        self.search.textChanged.connect(self.filter)
        self.search.installEventFilter(self)
        content.addWidget(self.search)
        self.list = RowTree()
        self.list.setAccessibleName(tr("Nesne kataloğu"))
        self.list.setHeaderHidden(True)
        self.list.setColumnCount(2)
        self.list.setRootIsDecorated(False)
        self.list.setIndentation(0)
        self.list.setUniformRowHeights(True)
        self.list.setItemDelegate(TreeDelegate(self.list))
        self.list.setProperty("framed", True)
        self.list.header().setStretchLastSection(False)
        self.list.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.list.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setProperty("roomy", True)
        self.list.itemClicked.connect(self.take)
        self.list.itemActivated.connect(self.take)
        self.list.currentItemChanged.connect(self.picked)
        content.addWidget(self.list)
        self.empty = muted(tr("Bu adla nesne yok. Nesneler ekranından ekleyebilirsin."))
        self.empty.setWordWrap(True)
        self.empty.hide()
        content.addWidget(self.empty)
        around.addWidget(self.chosen_box)
        around.addWidget(self.ways)
        around.addWidget(self.drop_box)
        around.addWidget(line())
        layout.addWidget(self.object_box)

    def image_buttons(self, label, use):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        capture = button(label, lambda: use(self.inspector.studio.take_pattern()), glyph="capture")
        capture.setToolTip(tr("Ekran donar, aranacak parçayı çerçevelersin. Adım o görseli ekranda bulur ve işlemi üzerinde yapar."))
        row.addWidget(capture, 1)
        row.addWidget(button(tr("Dosyadan seç"), lambda: use(self.inspector.studio.choose_pattern()), glyph="open"), 1)
        if self.inspector is None:
            holder.hide()
        return holder

    def adopt(self, relative):
        if not relative:
            return ""
        self.project = self.inspector.studio.project
        self.refresh()
        return "images." + read_json(self.project.path(relative))["key"]

    def lost_image(self):
        lost = self.choice and self.choice.key == "missing" and image_key({"target": self.choice.target})
        return (self.choice.label, lost) if lost else ()

    def use_image(self, relative):
        if key := self.adopt(relative):
            if self.choice is self.choices[key] or self.step and self.step.get("target") == key:
                self.show_step(self.saved, self.number, self.lonely)
            else:
                self.choose_object(self.choices[key])

    def use_pattern(self, relative):
        if key := self.adopt(relative):
            self.fill_targets("pattern", key)
            self.commit()

    def show_target(self, *_):
        kind = self.operation.target_kind if self.operation else ""
        self.target_picture.show_path(picture_of({"target": self.target.currentData()}, self.project) if kind == "pattern" else "")

    def fill_targets(self, kind, chosen=None):
        with QSignalBlocker(self.target):
            self.target.clear()
            for label, value in target_options(self.project, kind):
                self.target.addItem(label, value)
            index = -1 if chosen is None else self.target.findData(chosen)
            self.target.setCurrentIndex(index)
            if index < 0:
                self.target.setEditText(str(chosen or ""))
        self.target.before_popup = (lambda: self.fill_targets(kind, self.chosen_target())) if kind == "window" else None
        self.show_target()

    def build_operations(self, layout):
        box, content, top = section(tr("Ne yapılacak?"))
        self.asking = top.itemAt(0).widget()
        self.current_box = QWidget()
        row = GlideRow(self.current_box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(9)
        self.current_icon = QLabel()
        row.addWidget(self.current_icon)
        self.current = ElidedLabel("")
        self.current.setProperty("strong", True)
        row.addWidget(self.current, 1)
        self.current_btn = change_button(lambda: self.unfold(not self.choosing), tr("Bu adımda yapılacak işlemi değiştir"))
        row.addWidget(self.current_btn)
        pressable(self.current, self.current_btn)
        content.addWidget(self.current_box)
        self.picker = OperationPicker()
        self.picker.chosen.connect(self.choose)
        self.picker.dismissed.connect(lambda: self.unfold(False))
        content.addWidget(self.picker)
        self.when_box = QCheckBox(tr("Koşul olarak kullan"))
        self.when_box.setToolTip(tr("Bu işlem olursa içine koyduğun adımlar çalışır. Olmazsa test hata vermez, “Değilse (Else)” adımlarına veya alttaki adıma geçer."))
        self.when_box.toggled.connect(self.switch_condition)
        content.addWidget(self.when_box)
        layout.addWidget(box)
        layout.addWidget(line())

    def build_parameters(self, layout):
        self.settings_box, content, _ = section(tr("Ayrıntılar"))
        box = self.settings_box
        self.target_box = QWidget()
        target = QVBoxLayout(self.target_box)
        target.setContentsMargins(0, 0, 0, 0)
        target.setSpacing(5)
        self.target_label = muted("")
        target.addWidget(self.target_label)
        self.target = combo(editable=True)
        self.target.currentTextChanged.connect(self.show_arguments)
        self.target.currentTextChanged.connect(lambda *_: self.commit())
        self.target.currentTextChanged.connect(self.show_target)
        target.addWidget(self.target)
        self.target_images = self.image_buttons(tr("Ekrandan al"), self.use_pattern)
        target.addWidget(self.target_images)
        self.target_picture = ImagePreview()
        target.addWidget(self.target_picture, 0, Qt.AlignmentFlag.AlignLeft)
        content.addWidget(self.target_box)
        self.timeout_box = QWidget()
        timing = QVBoxLayout(self.timeout_box)
        timing.setContentsMargins(0, 0, 0, 0)
        timing.setSpacing(5)
        timing.addWidget(muted(tr("En çok bekleme (sn)")))
        self.timeout = QLineEdit()
        self.timeout.setAccessibleName(tr("En çok bekleme (sn)"))
        explain_with(self.timeout, tr("Adım bu süre içinde tamamlanmazsa hata verir. Boş bırakırsan soluk yazan varsayılan süre kullanılır."))
        self.timeout.textEdited.connect(lambda *_: self.commit())
        timing.addWidget(self.timeout)
        self.form = OperationForm(tail=self.timeout_box)
        self.form.reading.connect(self.read_requested)
        self.form.changed.connect(self.show_store)
        self.form.changed.connect(self.commit)
        content.addWidget(self.form)
        self.store_box = QWidget()
        storing = QVBoxLayout(self.store_box)
        storing.setContentsMargins(0, 0, 0, 0)
        storing.setSpacing(5)
        storing.addWidget(muted(tr("Değişkenin adı")))
        self.store = QLineEdit()
        self.store.setAccessibleName(tr("Değişkenin adı"))
        self.store.setPlaceholderText(tr("Örnek: kullanici_adi"))
        explain_with(self.store, tr("Sakladığın değeri sonraki adımlarda ve koşullarda kullanabilirsin. Boş bırakırsan değer saklanmaz."))
        self.store.textEdited.connect(lambda *_: self.commit())
        self.store.textChanged.connect(self.show_usage)
        storing.addWidget(self.store)
        self.usage = muted("")
        self.usage.setWordWrap(True)
        storing.addWidget(self.usage)
        content.addWidget(self.store_box)
        layout.addWidget(box)
        layout.addWidget(line())
        self.more_area = QWidget()
        extra = QVBoxLayout(self.more_area)
        extra.setContentsMargins(8, 8, 16, 12)
        self.dialog_btn = button(tr("Tüm ayarlar…"), self.dialog_requested.emit, quiet=True, glyph="settings")
        self.dialog_btn.setToolTip(tr("Yeniden deneme, sonucu değişkene kaydetme, açıklama ve hata davranışı"))
        extra.addWidget(self.dialog_btn, 0, Qt.AlignmentFlag.AlignLeft)

    def build_block(self, layout):
        self.block_box, content, top = section(tr("İçindeki adımlar"))
        self.block_title = top.itemAt(0).widget()
        self.block_note = muted("")
        self.block_note.setWordWrap(True)
        content.addWidget(self.block_note)
        self.inside_btn = button(tr("Buraya adım ekle"), self.inside_requested.emit, outline=True, glyph="add")
        self.take_btn = button(tr("Alttaki adımı içine al"), self.take_requested.emit, glyph="right")
        self.otherwise_btn = button(tr("Buraya adım ekle"), self.otherwise_requested.emit, outline=True, glyph="add")
        for control in (self.inside_btn, self.take_btn):
            content.addWidget(control)
        self.block_line = line()
        layout.addWidget(self.block_box)
        layout.addWidget(self.block_line)
        self.else_box, content, _ = section(tr("Değilse (Else)"))
        self.else_note = muted("")
        self.else_note.setWordWrap(True)
        content.addWidget(self.else_note)
        content.addWidget(self.otherwise_btn)
        self.else_line = line()
        layout.addWidget(self.else_box)
        layout.addWidget(self.else_line)

    def show_block(self):
        action, condition = (self.step or {}).get("action"), is_condition(self.step or {})
        shown = is_header(self.step or {}) and self.around is not None and not self.fresh
        for control, visible in ((self.block_box, shown), (self.block_line, shown), (self.else_box, shown and condition), (self.else_line, shown and condition)):
            control.setVisible(visible)
        if not shown:
            return
        steps, row = list(self.around[0]), self.around[1]
        steps[row] = {**self.step, "level": level_of(steps[row])}
        end = block_end(steps, row)
        size, others = end - row - 1, chain_end(steps, row) - end - 1
        self.block_title.setText(tr("Sağlanırsa (Then)") if condition else tr("Değilse (Else)") if action == OTHERWISE else tr("Alternatifler") if action == FIRST else tr("Her turda"))
        self.inside_btn.setText(tr("Alternatif ekle (Case)") if action == FIRST else tr("Buraya adım ekle"))
        if condition:
            text = tr("Koşul sağlanırsa {} adım çalışır.", size) if size else tr("Henüz adım yok. Koşul sağlanınca yapılacakları ekle.")
            self.else_note.setText(tr("Koşul sağlanmazsa {} adım çalışır.", others) if others > 0 else tr("Adım eklemezsen test durmaz, koşulun altındaki adımdan sürer."))
        elif action == OTHERWISE:
            text = tr("Koşul sağlanmazsa {} adım çalışır.", size) if size else tr("Şu an içi boş. Koşul sağlanmazsa çalışacak adımları buraya ekle.")
        elif action == FIRST:
            count = len(list(options_of(steps, row)))
            text = tr("{} alternatif var. Yukarıdan aşağı denenir, ilk yapılabilen yapılır, kalanlar atlanır.", count) if count else tr("Şu an içi boş. Aralarından biri yapılacak adımları buraya ekle.")
        else:
            text = tr("Her turda {} adım çalışır.", size) if size else tr("Şu an içi boş. Tekrarlanacak adımları buraya ekle.")
        self.block_note.setText(text)
        self.take_btn.setVisible(end < len(steps) and nested(steps, [end], 1) is not None)

    def switch_condition(self, used):
        self.when = used
        self.show_choice(self.operation, self.form.values(focus=False) if self.operation and not self.invalid else None)
        self.commit()

    def show_when(self):
        action = next(iter(self.operation.actions.values())) if self.operation else ""
        with QSignalBlocker(self.when_box):
            self.when_box.setChecked(self.when)
        self.when_box.setVisible(self.operation is not None and not self.choosing and not self.fresh and self.around is not None and action not in {*HEADERS, *PLAIN})
        self.asking.setText(tr("Koşul: ne olursa?") if self.when else tr("Ne yapılacak?"))

    def clear_step(self):
        if self.fresh:
            self.start_new()
            return
        self.step = {**new_step(""), **{key: self.step[key] for key in ("id", "level", "enabled", "breakpoint", "finish", "condition") if key in self.step}}
        self.invalid = False
        self.show_error("")
        self.render(self.step)
        self.show_changes()
        self.choice_changed.emit()

    def build_footer(self, layout, add_label):
        self.footer = QWidget()
        outer = QVBoxLayout(self.footer)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(line())
        content = QVBoxLayout()
        outer.addLayout(content)
        content.setContentsMargins(16, 12, 16, 14)
        content.setSpacing(8)
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        content.addWidget(self.error)
        self.add_btn = button(add_label, self.add, primary=True, glyph="add")
        content.addWidget(self.add_btn)
        self.save_bar = QWidget()
        saving = QVBoxLayout(self.save_bar)
        saving.setContentsMargins(0, 0, 0, 0)
        saving.setSpacing(8)
        saving.addWidget(muted(tr("Değişiklik henüz kaydedilmedi")))
        choices = QHBoxLayout()
        choices.setSpacing(8)
        self.save_btn = button(tr("Kaydet"), self.save, primary=True, glyph="check")
        self.save_btn.setToolTip(tr("Değişikliği adıma kaydet (Ctrl+S)"))
        self.discard_btn = button(tr("Vazgeç"), self.discard)
        self.discard_btn.setToolTip(tr("Adımı son kaydedilen hâline döndür"))
        choices.addWidget(self.save_btn, 1)
        choices.addWidget(self.discard_btn)
        saving.addLayout(choices)
        self.save_bar.hide()
        content.addWidget(self.save_bar)
        self.note = muted("")
        self.note.setWordWrap(True)
        content.addWidget(self.note)
        layout.addWidget(self.footer)

    def seek_spare(self, way):
        studio = self.inspector.studio if self.inspector else None
        if way in {"capture", "file"}:
            if key := self.adopt((studio.take_pattern if way == "capture" else studio.choose_pattern)()):
                self.set_spare(key)
            return
        self.seeking = True
        if way == "list":
            self.toggle_list()
            self.seeking = True
        else:
            self.pick()

    def set_spare(self, spare):
        self.seeking = False
        self.spare = spare
        self.show_spare()
        self.commit()
        self.choice_changed.emit()

    def spare_from(self, choice):
        if choice.target:
            return choice.target if not self.embed or choice.engine == "vision" else loose_target(self.project, choice.target)
        if not self.embed:
            return self.inspector.add_catalog_target(choice.entry, choice.engine)["id"]
        first, *others = choice.entry["locators"]
        return {"engine": choice.engine, "locator": first, "alternatives": others, **reach_of(choice.entry), "catalog_id": choice.entry["id"], "name": choice.label}

    def spare_choice(self):
        if isinstance(self.spare, dict):
            key = self.spare.get("catalog_id")
            linked = self.choices.get(key) or next((choice for choice in self.choices.values() if key and (choice.entry or {}).get("id") == key), None)
            return linked or Choice("embedded", self.spare.get("name") or tr("Adsız nesne"), tr("Nesne"), self.spare.get("engine", "web"), {}, self.spare)
        key = self.aliases.get(self.spare, self.spare)
        return self.choices.get(key) or Choice("missing", str(self.spare).removeprefix("images.").replace("_", " "), tr("Projede yok"), "vision" if image_key({"target": self.spare}) else "web", {}, self.spare)

    def show_spare(self):
        fits = self.operation is not None and SPARE in self.operation.fields and self.choice is not None and self.choice.entry is not None
        self.spare_row.setVisible(fits)
        if fits:
            choice = self.spare_choice() if self.spare else None
            self.spare_row.show_spare(choice.shown if choice else "", "image" if choice and choice.engine == "vision" else "target")

    def swap_spare(self):
        choice, former = self.spare_choice(), self.choice
        if choice.key == "missing":
            return
        self.spare = former.target if former.key == "embedded" else self.spare_from(former)
        self.choose_object(choice)

    def toggle_list(self, *_):
        self.seeking = False
        self.refresh()
        self.search.clear()
        width = self.width() - 28
        height = min(400, 90 + 29 * max(4, self.list.topLevelItemCount()))
        corner = self.ways.mapToGlobal(self.ways.rect().bottomLeft())
        self.catalog_box.setGeometry(corner.x() + 13, corner.y() - 3, width, height)
        keep_inside(self.catalog_box, self)
        self.catalog_box.show()
        self.search.setFocus()


    def show_ways(self, shown):
        self.changing_object = shown
        chosen = bool(self.choice) and bool(self.choice.key)
        for control, visible in ((self.chosen_box, chosen), (self.ways, shown or not chosen), (self.drop_box, shown and chosen)):
            control.setVisible(visible)
        self.object_btn.setText(CLOSE if shown else CHANGE)

    def show_picking(self):
        active = self.inspector.picking_for == self
        self.pick_btn.setText(tr("Bırak") if active else BY_CLICK)
        set_flag(self.pick_btn, "active", active)

    def pick_main(self):
        self.seeking = False
        self.pick()

    def pick(self):
        inspector = self.inspector
        if inspector.picking_for == self or inspector.engine == "web" and not any(engine_of(item) == "windows" for item in inspector.catalog.items):
            inspector.pick_for(self)
            return
        menu = Menu(parent=self)
        for engine, label, glyph in (("web", tr("Web sayfasından"), "page"), ("windows", tr("Windows uygulamasından"), "dialog")):
            menu.addAction(icon(glyph, colors()["muted"]), label, lambda engine=engine: self.pick_from(engine))
        menu.exec(self.pick_btn.mapToGlobal(self.pick_btn.rect().bottomLeft()))

    def pick_from(self, engine):
        self.inspector.aim_at(engine)
        self.inspector.pick_for(self)

    def receive_pick(self, entry):
        self.refresh()
        choice = next((item for item in self.choices.values() if item.entry and
                       entry["id"] in {item.key, item.entry.get("id")}), None)
        choice = choice or next((item for item in self.choices.values() if item.key and item.key == entry.get("project_id")), None)
        if choice is None and entry.get("locators"):
            choice = Choice(entry["id"], display_name(entry), type_label(entry), engine_of(entry), entry)
        if choice is not None and self.seeking:
            self.set_spare(self.spare_from(choice))
            return
        if choice is None:
            self.show_error(tr("Bu öğe için benzersiz bir seçici bulunamadı. Yakınındaki başka bir öğeyi dene."))
            return
        if self.step and self.step.get("missing") and entry.get("locators"):
            self.step = repaired(self.step, entry, display_name(entry))
            if not self.embed:
                self.step.update(target=self.inspector.add_catalog_target(entry)["id"])
            self.render(self.step)
            self.show_changes()
            return
        self.choice = None if self.fresh else self.choice
        self.choose_object(choice)
        if self.fresh:
            self.add()

    def catalog(self, kind):
        return self.project.catalog(kind) if self.project else []

    def collect(self):
        result = [Choice("", tr("Nesne gerekmiyor"), tr("Genel"))]
        saved = set()
        catalog = self.inspector.catalog if self.inspector else None
        if catalog:
            for group in catalog.groups.values():
                if group.get("kind") == "page" and group.get("url"):
                    result.append(Choice("page:" + group["id"], display_name(group), tr("Sayfa"), url=self.inspector.replay_url(group["url"])))
        try:
            objects = self.catalog("objects")
            images = self.catalog("images")
        except ValueError:
            objects = images = []
        entries, apart = [], catalog.told_apart() if catalog else {}
        apart.update({entry["project_id"]: apart[entry["id"]] for entry in (catalog.items if catalog else ()) if entry["id"] in apart and entry.get("project_id")})
        for _, item in objects:
            if item["engine"] in {"web", "windows"}:
                entry = item.get("metadata") or {}
                saved.add(item["id"])
                entries.append(Choice(item["id"], entry.get("name") or item.get("name") or item["key"], type_label(entry),
                                      item["engine"], entry, item["id"], shown=apart.get(item["id"], "")))
        for entry in catalog.items if catalog else ():
            if entry.get("locators") and entry.get("project_id") not in saved:
                entries.append(Choice(entry["id"], display_name(entry), type_label(entry), engine_of(entry), entry, shown=apart.get(entry["id"], "")))
        entries += [Choice(f'images.{item["key"]}', item.get("name") or item["key"], tr("Görsel grubu") if len(looks_of(item)) > 1 else tr("Görsel"), "vision", {}, f'images.{item["key"]}')
                    for _, item in images]
        return result + sorted(entries, key=lambda choice: alphabetic(choice.shown))

    def refresh(self):
        try:
            choices = self.collect()
        except RuntimeError:
            return
        self.aliases = {}
        for _, item in self.catalog("objects"):
            self.aliases[f'{item["engine"]}.{item["key"]}'] = item["id"]
        with QSignalBlocker(self.list):
            self.list.clear()
            self.choices = {choice.key: choice for choice in choices}
            self.items = {}
            for choice in choices:
                item = QTreeWidgetItem([choice.shown, choice.kind])
                item.setData(0, ROLE, choice.key)
                item.setToolTip(0, choice.shown)
                self.items[choice.key] = item
            self.captions = []
            for title, keys in self.by_site(choices):
                if title:
                    caption = QTreeWidgetItem([title])
                    caption.setFlags(Qt.ItemFlag.NoItemFlags)
                    caption.setForeground(0, QColor(colors()["muted"]))
                    caption.setData(0, ROLE + 5, "site")
                    self.captions.append((caption, keys))
                    self.list.addTopLevelItem(caption)
                self.list.addTopLevelItems([self.items[key] for key in keys])
            if self.choice:
                key = self.choice.key if self.choice.key in self.choices else (self.choice.entry or {}).get("project_id", "")
                self.choice = self.choices.get(key, self.choice) if key or not self.choice.key else self.choice
                self.mark_choice()
        self.filter()

    @staticmethod
    def site(choice):
        if choice.engine == "windows":
            return tr("{} · Windows", (choice.entry or {}).get("window") or tr("Uygulama"))
        return site_of(choice.url or (choice.entry or {}).get("page_url")) if choice.engine == "web" or choice.url else ""

    def by_site(self, choices):
        groups = {}
        for choice in choices:
            title = self.site(choice) or ("" if not choice.key else tr("Görseller") if choice.engine == "vision" else tr("Yerel sayfalar"))
            groups.setdefault(title, []).append(choice.key)
        if len({self.site(choice) for choice in choices} - {""}) < 2 and not any(choice.engine == "windows" for choice in choices):
            return [("", [choice.key for choice in choices])]
        here = current_site(*self.around, {choice.key: choice.entry.get("page_url") for choice in choices if choice.entry}) if self.around else ""
        sites = {self.site(choice) for choice in choices}
        return sorted(groups.items(), key=lambda group: (group[0] != "", group[0] != here, group[0] not in sites, group[0]))

    def filter(self, *_):
        words = folded(self.search.text()).split()
        found = 0
        for key, item in self.items.items():
            choice = self.choices[key]
            text = folded(f"{choice.shown} {choice.kind} {(choice.entry or {}).get('variable', '')} {self.site(choice)}")
            visible = all(word in text for word in words)
            item.setHidden(not visible)
            found += visible
        for caption, keys in self.captions:
            caption.setHidden(all(self.items[key].isHidden() for key in keys))
        self.empty.setVisible(not found)
        if words:
            self.point_at(next(iter(self.listed()), None))

    def listed(self):
        return [item for index in range(self.list.topLevelItemCount()) if not (item := self.list.topLevelItem(index)).isHidden() and item.data(0, ROLE) in self.choices]

    def point_at(self, item):
        with QSignalBlocker(self.list):
            self.list.setCurrentItem(item)
        if item:
            self.list.scrollToItem(item)

    def point(self, direction):
        shown, now = self.listed(), self.list.currentItem()
        if shown:
            self.point_at(shown[max(0, min(len(shown) - 1, shown.index(now) + direction))] if now in shown else shown[0])

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in {Qt.Key.Key_Down, Qt.Key.Key_Up}:
                self.point(1 if event.key() == Qt.Key.Key_Down else -1)
                return True
            if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
                self.take(self.list.currentItem())
                return True
        return super().eventFilter(watched, event)

    def take(self, item, *_):
        if item in self.listed():
            self.catalog_box.hide()
            self.picked(item)

    def mark_choice(self):
        with QSignalBlocker(self.list):
            item = self.items.get(self.choice.key) if self.choice else None
            self.list.setCurrentItem(item)
            if item:
                self.list.scrollToItem(item)
        label, kind = (self.choice.shown, self.choice.kind) if self.choice and self.choice.key else (tr("Nesne seçilmedi"), "")
        self.chosen.set_text(label)
        self.chosen_kind.setText(kind)
        image = bool(self.choice) and self.choice.engine == "vision"
        self.show_ways(self.changing_object)
        self.drop_btn.setText(tr("Görseli kaldır") if image else tr("Nesneyi kaldır"))
        self.image_btn.setVisible(bool(self.choice) and self.choice.engine == "vision" and self.choice.key != "missing" and self.inspector is not None)
        self.picture.show_path(picture_of({"target": self.choice.target, SOURCE: (self.saved or {}).get(SOURCE)}, self.project) if self.choice and self.choice.engine == "vision" else "")
        self.show_chosen_looks()
        name = "page" if self.choice and self.choice.url else TYPES[element_type(self.choice.entry or {})][1] if kind else "target"
        self.chosen_icon.setPixmap(icon_pixmap(name, colors()["focus" if kind else "faint"], 17))

    def show_chosen_looks(self):
        relative = ""
        if self.inspector and self.project and self.choice and self.choice.engine == "vision" and self.choice.key != "missing":
            try:
                relative = self.project.lookup("images", self.choice.target.removeprefix("images."))[0]
            except (OSError, ValueError):
                relative = ""
        self.looks.show_looks(relative)
        if relative:
            self.picture.show_path(self.looks.path())

    def resolve(self, step):
        target = step.get("target")
        if isinstance(target, dict) and target:
            key = step.get("catalog_id")
            if key in self.choices:
                return self.choices[key]
            linked = next((choice for choice in self.choices.values() if (choice.entry or {}).get("id") == key and key), None)
            return linked or Choice("embedded", step.get("object_name") or tr("Adsız nesne"), tr("Nesne"), target.get("engine", "web"), {}, target)
        if isinstance(target, str) and target and (operation := describe_step(step)[0]) and operation.target_kind == "object":
            key = self.aliases.get(target, target)
            lost = image_key(step)
            return self.choices.get(key) or Choice("missing", step.get("object_name") or lost.replace("_", " ") or target, tr("Projede yok"),
                                                   "vision" if lost else "web", {}, target)
        return self.choices[""]

    def shows(self, step, number):
        if self.dirty and self.saved["id"] == step["id"]:
            return True
        return not self.fresh and self.saved == step and self.number == number

    @property
    def dirty(self):
        return not self.fresh and self.saved is not None and (self.invalid or self.step != self.saved)

    def show_changes(self):
        self.save_bar.setVisible(self.dirty)
        self.show_block()
        self.fit_footer()
        self.edited.emit()

    def save(self, *_):
        self.form.settle()
        if not self.dirty:
            return True
        self.commit(focus=True)
        if self.invalid:
            return False
        self.saved = copy.deepcopy(self.step)
        self.show_changes()
        self.applied.emit(copy.deepcopy(self.step))
        return True

    def discard(self, *_):
        if self.dirty:
            shown = self.operation
            self.show_step(self.saved, self.number, self.lonely)
            if self.operation is not shown:
                self.scroll.verticalScrollBar().setValue(0)

    def set_project(self, project):
        if self.project is not project:
            self.project = project
            self.refresh()

    def place(self):
        if not self.around:
            return None
        steps, row = self.around
        objects = {key: choice.entry.get("page_url") for key, choice in self.choices.items() if choice.entry}
        objects |= {alias: objects.get(key) for alias, key in self.aliases.items()}
        tested = self.travelled is not None
        seen, ran, case = self.travelled() if tested else ((), "", None)
        near = row > 0 and steps[row - 1]["id"] == ran if tested else all(step.get("action") == "web.close" for step in steps[row + 1:])
        url = page_at(self.project, steps, row, objects, seen, start=((case or {}).get("run") or {}).get("start", ""))
        return Place(filled(url, values_of(self.project, case)) if self.project else url, near, tested)

    def offer(self, steps, row):
        self.form.offers = offered(self.project, steps, row)
        self.around = (steps, row)
        if self.step and self.step["id"] == steps[row]["id"]:
            self.show_block()

    def show_step(self, step, number=0, lonely=False):
        same = bool(step) and bool(self.saved) and self.saved["id"] == step["id"]
        self.fresh, self.saved, self.invalid, self.number, self.lonely = False, copy.deepcopy(step), False, number, lonely
        self.step, self.when = copy.deepcopy(step), is_condition(step or {})
        self.show_error("")
        self.render(step)
        self.show_changes()
        if step and not same:
            self.scroll.verticalScrollBar().setValue(0)

    def render(self, step):
        number = self.number
        self.title.setText(NUMBERED.format(number) if step else tr("Adım seçilmedi"))
        self.subtitle.set_text(step_kind(step)[0] if step else "")
        self.scroll.setVisible(step is not None)
        self.blank.setVisible(step is None)
        self.add_btn.hide()
        self.more_area.setVisible(step is not None and not self.embed)
        self.footer.hide()
        if step is None:
            self.choice = None
            return
        if not step["action"]:
            self.begun = step["id"]
        self.choice = self.resolve(step)
        self.spare, self.seeking = (step.get("params") or {}).get("fallback"), False
        operation, values = (NOTE, {"metin": step.get("description", "")}) if step["action"] == "comment" else describe_step(step)
        self.show_choice(operation, values)
        if operation and operation.target_kind in TARGETS:
            self.fill_targets(operation.target_kind, step.get("target") or "")
            self.show_arguments(params=step.get("params") or {})
        self.timeout.setText("" if step.get("timeout") is None else decimal(step["timeout"]))
        self.store.setText(step.get("store") or "")

    def start_new(self):
        self.fresh, self.step, self.saved, self.invalid, self.when = True, None, None, False, False
        self.save_bar.hide()
        self.title.setText(NEW)
        self.subtitle.set_text("")
        self.scroll.show()
        self.blank.hide()
        self.footer.show()
        self.more_area.hide()
        self.add_btn.show()
        self.choice, self.spare, self.seeking = self.choices[""], None, False
        self.timeout.clear()
        self.store.clear()
        self.show_choice()
        self.choice_changed.emit()

    def available(self):
        choice = self.choice
        if choice.entry is None:
            names = registry()
            uses = [names[name] for name in (PAGE_USES if choice.url else FREE) if name in names]
            plain = [item for item in names.values() if item.target_kind == "object" and (item.topic != tr("Diğer") or item.name in KEYWORDS) and item.name not in IMAGE_NAMES]
            return uses, [item for item in (*free_operations(), *plain) if item not in uses]
        uses, checks, others = object_operations(choice.engine, choice.entry)
        if choice.engine == "web" and element_type(choice.entry) == "nesne":
            known = {item.name for item in (*uses, *checks, *others)}
            others = others + [item for item in registry().values() if item.target_kind == "object" and item.name not in known]
        return uses + checks, others

    def show_choice(self, operation=None, values=None):
        self.changing_object = False
        self.mark_choice()
        frequent, others = self.available()
        self.operations = {item.name: item for item in (*frequent, *others)}
        if operation:
            self.operations.setdefault(operation.name, operation)
        if self.when:
            fitting = {name: item for name, item in self.operations.items() if item is operation or not set(item.actions.values()) & {*LOOPS, OTHERWISE, FIRST}}
            first = [fitting[name] for name in ASKED if name in fitting and (self.browsing or set(fitting[name].actions.values()) & CONDITIONS)]
            self.operations = {item.name: item for item in (*first, *fitting.values())}
            frequent = first if self.browsing else [*first, *(item for item in frequent if item not in first)]
            others = [item for item in fitting.values() if item not in frequent]
        usual = tr("Sık kullanılan koşullar") if self.when else tr("Sık kullanılanlar")
        groups = [] if self.browsing else [(usual, frequent)] if self.when else [
            (title, [item for item in frequent if item.group == group])
            for title, group in ((tr("Bir işlem yap"), USE), (tr("Sonucu kontrol et"), CHECK))]
        self.picker.show_operations(groups, [("frequent", usual, "star", frequent), *sections(self.operations.values())] if self.browsing else sections(others))
        self.show_operation(operation, values)
        self.unfold(False)

    @property
    def browsing(self):
        return self.choice is not None and self.choice.entry is None

    def unfold(self, shown):
        self.choosing = shown and self.operation is not None
        self.picker.setVisible(shown or self.operation is None)
        self.current_box.setVisible(self.operation is not None)
        self.details.setVisible(not self.choosing)
        self.show_when()
        if self.operation:
            self.current.set_text(self.operation.label)
            self.current_icon.setPixmap(icon_pixmap(operation_row(self.operation).glyph, colors()["focus"], 17))
            self.current_btn.setText(CLOSE if shown else CHANGE)
            self.picker.mark(self.operation.name)
        if self.choosing:
            self.picker.finder.setFocus()

    def show_operation(self, operation, values=None):
        self.operation = operation
        self.show_error("")
        entry = self.choice.entry or {}
        home = home_of(self.project, self.choice.engine, entry) if entry.get("sensitive") else ""
        if operation:
            if values is None and (operation.topic == READING or operation.name in READERS) and not self.store.text().strip():
                self.store.setText(self.suggested())
            if values is None and operation.name in PAGE_USES and self.choice.url:
                values = {PAGE_USES[operation.name]: self.choice.url, **(WAITED if operation.name in WAITED_FOR else {})}
            elif values is None and operation.name == "bekle":
                values = operation.read("runtime.wait", wait_params())
            elif values is None and operation.name == "sayfanin_acilmasini_bekle":
                values = WAITED
            elif values is None and operation.name in IMAGE_NAMES:
                values = {"eslesme": self.image_match()}
            elif values is None and entry.get("at") and operation.name == "tikla":
                values = {"nokta": ", ".join(map(str, entry["at"]))}
            elif values is None and entry.get("sensitive") and operation.name == "yaz":
                found = passwords.fitting(home)
                values = {"deger": passwords.reference(found[0]) if len(found) == 1 else passwords.UNSET}
        self.form.address = home
        self.form.show_operation(operation, values, options=entry.get("options") or (), secret=bool(entry.get("sensitive")), project=self.project)
        kind = operation.target_kind if operation else ""
        self.target_box.setVisible(kind in TARGETS)
        self.object_box.setVisible(self.fresh or operation is None or kind == "object" or bool(self.step) and self.step["id"] == self.begun
                                   or bool(self.step) and bool(self.step.get("missing")))
        if kind in TARGETS:
            self.target_label.setText(TARGETS[kind])
            self.target.setAccessibleName(TARGETS[kind])
            self.target_images.setVisible(kind == "pattern" and self.inspector is not None)
            self.target.lineEdit().setPlaceholderText({"pattern": tr("Kayıtlı görsellerden seç"), "window": tr("Açık pencerelerden seç"), "function": tr("Listeden seç")}[kind])
            self.fill_targets(kind)
        actions = set(operation.actions.values()) if operation else {self.step["action"]} if self.step else set()
        self.timeout_box.setVisible(bool(actions - {""}) and not actions & UNTIMED)
        self.show_store()
        self.show_spare()
        self.settings_box.setVisible(not self.store_box.isHidden() or kind in TARGETS or bool(self.form.fields) or not self.timeout_box.isHidden())
        self.timeout.setPlaceholderText(decimal(patience({"action": next(iter(actions), ""), "condition": self.when}, IMAGE_TIMEOUT if self.choice.engine == "vision" else default_timeout(self.project))))
        self.note.setText(self.advice())
        self.note.setVisible(bool(self.note.text()))
        self.fit_footer()

    def show_usage(self, *_):
        name = cleaned(self.store.text())
        self.usage.setText(tr("Sonraki adımlarda ${{{}}} yazarak veya alanın yanındaki değişken düğmesinden seçerek kullanırsın.", name) if name else
                           tr("Ad yazmazsan okunan değer saklanmaz."))

    def suggested(self):
        entry, action = self.choice.entry or {}, next(iter(self.operation.actions.values()))
        base = NAMED.get(action) or (ascii_key(self.choice.label) if element_type(entry) in {"metin_alani", "liste", "tablo"} and len(self.choice.label) <= 24 else "yazi")
        taken = {name for step in (self.around or ((), 0))[0] if not self.step or step["id"] != self.step["id"] for name in assigned(self.project, step)}
        return next(name for name in (base, *(f"{base}_{number}" for number in range(2, 999))) if name not in taken)

    def show_store(self):
        self.show_usage()
        self.store_box.setVisible(self.operation is not None and (self.operation.reads({**self.form.extra, **self.form.chosen()}) or self.holds_name()))

    def holds_name(self):
        step = self.step or {}
        return bool(step.get("store")) and step.get("action") in self.operation.actions.values()

    def show_arguments(self, *_, params=None):
        if self.operation and self.operation.target_kind == "function":
            operation = called(self.project, self.operation, self.chosen_target())
            values = operation.read("library.call", params or {})
            if values is None:
                operation, values = self.operation, self.operation.read("library.call", params)
            self.form.show_operation(operation, values, project=self.project)

    def chosen_target(self):
        index, text = self.target.currentIndex(), self.target.currentText().strip()
        return self.target.itemData(index) if index >= 0 and self.target.itemText(index).strip() == text else text

    def image_match(self):
        try:
            return round(self.project.lookup("images", self.choice.target.removeprefix("images."))[1].get("similarity", .95) * 100)
        except (AttributeError, OSError, ValueError):
            return 95

    def advice(self):
        step, name = self.step or {}, self.operation.name if self.operation else ""
        if not name:
            return "" if step.get("action") else tr("Neyi beklediğini seç: bir nesnenin veya görselin görünmesi, bir tıklama, bir kontrol. Her işlem koşul olabilir.") if self.when else tr("Bu adım henüz boş. Bir nesne veya görsel seç, sonra ne yapılacağını belirle.")
        if step.get("missing"):
            return tr("Kayıtta öğe için seçici bulunamadı. Tıklayarak seç ile öğeyi tarayıcıda göster, not tıklama adımına dönüşsün.")
        if name == NOTE.name:
            return tr("Not adımı çalıştırılmaz.")
        parts = []
        if name == "bekle":
            if step.get("measured") is not None:
                parts.append(tr("Kayıtta {} saniye ölçüldü.", decimal(round(step["measured"], 1))))
            if self.lonely:
                parts.append(tr("Sonraki adımın nesnesi yok, sürenin tamamı beklenir."))
        elif passwords.asked((step.get("params") or {}).get("value")):
            parts.append(tr("Parola bu adımda durmaz, çalışırken yalnız kayıtlı sitesindeki parola alanına yazılır."))
        elif str((step.get("params") or {}).get("value", "")).startswith("${env:") and not passwords.lacking(step):
            parts.append(tr("Gizli değer kaydedilmez, çalışırken ortam değişkeninden okunur."))
        elif name == "sayfanin_acilmasini_bekle":
            parts.append(self.operation.description)
        return " ".join(parts)

    def picked(self, item, _=None):
        if item is None:
            return
        if self.seeking:
            choice = self.choices[item.data(0, ROLE)]
            if choice.entry is not None and choice is not self.choice:
                self.set_spare(self.spare_from(choice))
            return
        self.choose_object(self.choices[item.data(0, ROLE)])

    def choose_object(self, choice):
        if choice is self.choice:
            return
        self.choice = choice
        frequent, others = self.available()
        known = {item.name: item for item in (*frequent, *others)}
        wanted = self.operation.name if self.operation else ""
        keep = known.get(wanted) or known.get((IMAGE_TWINS if choice.engine == "vision" else OBJECT_TWINS).get(wanted, ""))
        values = None
        if keep:
            try:
                values = self.form.values(focus=False)
            except ValueError:
                values = None
            if choice.url or (choice.entry or {}).get("sensitive"):
                values = None
            elif keep is not self.operation:
                values = {name: value for name, value in (values or {}).items() if name in SHARED_FIELDS and keep.field(name)} or None
                if values and choice.engine == "vision":
                    values["eslesme"] = self.image_match()
        usual = next((known[name] for name in ASKED if name in known), None) if self.when else None
        self.show_choice(keep or (usual or (frequent or others)[0] if choice.key else None), values)
        self.commit()
        self.choice_changed.emit()

    def choose(self, name):
        if self.operation is None or self.operation.name != name:
            self.show_operation(self.operations[name])
            self.when = self.when and not set(self.operation.actions.values()) & PLAIN or bool(set(self.operation.actions.values()) & CONDITIONS)
            self.unfold(False)
            self.commit()
            self.choice_changed.emit()
            self.form.focus_first()
        else:
            self.unfold(False)

    def fit_footer(self):
        self.footer.setVisible(self.fresh or self.dirty or bool(self.note.text() or self.error.text()))

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        self.fit_footer()
        set_flag(self.timeout, "invalid", tr("Zaman aşımı") in message)

    def step_target(self):
        kind = self.operation.target_kind
        if kind == "object":
            if self.kept():
                return self.step["target"]
            if self.choice.entry is None:
                raise ValueError(tr("Şimdi yukarıdan bir görsel seç veya ekrandan al.") if self.operation.name in IMAGE_NAMES else
                                 tr("Şimdi yukarıdan bir nesne veya görsel seç."))
            if self.embed:
                return self.embedded_target()["target"]
            if not self.choice.target:
                stored = self.inspector.add_catalog_target(self.choice.entry, self.choice.engine)
                return stored["id"]
            return self.choice.target
        if kind in TARGETS:
            value = self.chosen_target()
            if not value:
                raise ValueError(tr("{} seç.", TARGETS[kind]))
            return value
        return ""

    def kept(self):
        return bool(self.step) and bool(self.step.get("target")) and self.resolve(self.step).key == self.choice.key

    def embedded_target(self):
        choice = self.choice
        if choice.target:
            return {"object_name": choice.label, **embedded(self.project, {"target": choice.target})}
        first, *others = choice.entry["locators"]
        return {"target": {"engine": choice.engine, "locator": first, "alternatives": others, **reach_of(choice.entry)},
                "catalog_id": choice.entry["id"], "object_name": choice.label}

    def built(self, *, focus=False):
        if self.operation is None:
            raise ValueError(tr("Önce bir işlem seç."))
        action, params = self.form.operation.build(self.form.values(focus=focus))
        params.pop("fallback", None)
        if self.spare and action in SPARABLE and self.choice.entry is not None:
            params["fallback"] = self.spare
        if action == "runtime.wait" and isinstance(params["seconds"], (int, float)) and params["seconds"] > 86400:
            self.form.fields["sure"].show_error(tr("Bekleme 0 ile 86400 saniye arasında olmalı."))
            raise ValueError
        if action == "runtime.set":
            params["name"] = cleaned(params["name"])
        timeout = None if self.timeout_box.isHidden() else read_timeout(self.timeout.text())
        if (self.choice.entry or {}).get("sensitive") and action in {"object.write", "object.append"}:
            before = (self.step or {}).get("params", {}).get("value")
            if params["value"] != before and not str(params["value"]).startswith("${"):
                raise ValueError(tr("Parola teste yazılmaz. “Yeni parola” düğmesiyle kaydet, adım yalnız adını tutar."))
        step = copy.deepcopy(self.step) if self.step else new_step(action)
        if self.operation is NOTE:
            return {**step, "action": action, "target": "", "params": {}, "description": params["description"]}
        target, kept = self.step_target(), self.kept()
        if step.get("target") != target:
            for key in ("catalog_id", "object_name"):
                step.pop(key, None)
        if (step.get("params") or {}).get("soft") is not None and action.startswith("assert."):
            params["soft"] = step["params"]["soft"]
        step.update(action=action, target=target, params=params)
        step.pop("timeout", None)
        step.pop("condition", None)
        if self.when and action not in {*HEADERS, *PLAIN}:
            step["condition"] = True
        if timeout is not None:
            step["timeout"] = timeout
        if self.store_box.isHidden():
            if self.step and self.step.get("action") != action:
                step.pop("store", None)
        else:
            step.pop("store", None)
            if name := cleaned(self.store.text()):
                if not name.isidentifier():
                    raise ValueError(tr("Adda yalnız harf, rakam ve alt çizgi kullan. Örnek: toplam_fiyat"))
                step["store"] = name
        if step.get("page_title") and params.get("url") != (self.step.get("params") or {}).get("url"):
            del step["page_title"]
        if self.embed and self.operation.target_kind == "object" and not kept:
            step.update({key: value for key, value in self.embedded_target().items() if key != "copied_from"})
        return step

    def commit(self, focus=False):
        if self.fresh or self.step is None:
            self.show_error("")
            return
        if self.operation is None and not self.step.get("action"):
            self.invalid = False
            self.show_error("")
            self.show_changes()
            return
        try:
            step = self.built(focus=focus)
        except (OSError, ValueError) as exc:
            shown = any(not editor.error.isHidden() for editor in self.form.fields.values())
            self.invalid = True
            self.show_error("" if shown or isinstance(exc, Missing) else explain(exc))
            self.show_changes()
            return
        self.invalid = False
        self.show_error("")
        self.step = copy.deepcopy(step)
        self.subtitle.set_text(step_kind(step)[0])
        self.note.setText(self.advice())
        self.note.setVisible(bool(self.note.text()))
        self.show_changes()

    def add(self):
        self.form.settle()
        try:
            step = self.built(focus=True)
        except (OSError, ValueError) as exc:
            shown = any(not editor.error.isHidden() for editor in self.form.fields.values())
            self.show_error("" if shown else explain(exc))
            return
        self.show_error("")
        self.created.emit(step)
