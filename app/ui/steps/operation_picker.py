from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QLineEdit, QListWidget, QListWidgetItem, QStyle, QVBoxLayout, QWidget

from app.language import folded, tr
from app.ui.components.delegates import SelectionDelegate, paint_selection
from app.ui.components.theme import RADIUS, STRONG, WEIGHT, colors, draw_icon, scaled
from app.ui.components.widgets import clearable
from automation.operations import KEYWORDS, SECTIONS, section_of, shelves

ROLE = Qt.ItemDataRole.UserRole
CAPTION, OPERATION, SECTION, BACK, EMPTY = range(5)
PLAIN, HEIGHTS = 33, {CAPTION: 28, BACK: 40}
GLYPHS = {
    "tikla": "pick", "gorsele_tikla": "pick", "yaz": "textbox", "gorsele_yaz": "textbox", "temizle": "close", "sec": "combobox",
    "sayfaya_git": "arrow", "yeni_sekme_ac": "tabs", "sekmeye_gec": "tabs", "sekmeyi_kapat": "tabs", "yeni_sekmede_ac": "tabs",
    "tusa_bas": "keyboard", "tus_gonder": "keyboard", "sayfayi_yenile": "refresh", "onceki_sayfaya_don": "undo", "sonraki_sayfaya_git": "redo", "diger_sekmeleri_kapat": "tabs", "fare_tekerlegini_cevir": "down", "sayfayi_kaydir": "down",
    "klavyeden_yaz": "textbox", "dosyayi_kontrol_et": "check", "pdf_yazisini_oku": "text", "api_istegi_gonder": "link", "sayfayi_pdf_olarak_kaydet": "download", "basili_tut": "pick",
    "uzerine_gel": "pick", "gorselin_uzerine_gel": "pick", "gorseli_surukle": "arrow", "metni_oku": "text", "gorseldeki_yaziyi_oku": "text", "degeri_oku": "text", "secili_degeri_oku": "text", "hucreyi_oku": "table", "satirda_tikla": "pick", "dosyaya_yaz": "download", "ekrandaki_yaziyi_oku": "image", "islem_gunlugune_yaz": "text",
    "adresi_oku": "link", "dosya_yukle": "upload", "dosya_indir": "download", "isaretle": "check", "oynat": "run", "duraklat": "pause",
}


def begins(text, words):
    return all(any(part.startswith(word) for part in text.split()) for word in words)


def closeness(item, words):
    label = folded(item.label)
    known = f"{label} {KEYWORDS.get(item.name, '')}"
    return not label.startswith(words[0]), not begins(label, words), not begins(known, words), not all(word in label for word in words), not all(word in known for word in words)


class Row:
    __slots__ = ("kind", "key", "text", "glyph", "side")

    def __init__(self, kind, key="", text="", glyph="", side=""):
        self.kind, self.key, self.text, self.glyph, self.side = kind, key, text, glyph, side


def operation_row(operation, side=""):
    return Row(OPERATION, operation.name, operation.label, GLYPHS.get(operation.name) or SECTIONS[section_of(operation)][1], side)


class RowDelegate(SelectionDelegate):
    def paint(self, painter, option, index):
        row, palette, rect = index.data(ROLE), colors(), QRect(option.rect)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(option.widget.font())
        pad, size = scaled(10), scaled(17)
        if row.kind in {CAPTION, EMPTY}:
            font.setPixelSize(font.pixelSize() - 1)
            painter.setFont(font)
            painter.setPen(QColor(palette["muted"]))
            painter.drawText(rect.adjusted(2, 0, 0, -4 if row.kind == CAPTION else 0),
                             Qt.AlignmentFlag.AlignLeft | (Qt.AlignmentFlag.AlignBottom if row.kind == CAPTION else Qt.AlignmentFlag.AlignVCenter), row.text)
            painter.restore()
            return
        if option.state & QStyle.StateFlag.State_Selected:
            paint_selection(painter, rect, option.widget)
        elif row.kind == BACK:
            painter.setPen(QPen(QColor(palette["ring"]), 1))
            painter.setBrush(QColor(palette["selection"]))
            painter.drawRoundedRect(QRectF(rect).adjusted(.5, .5, -.5, -5.5), RADIUS, RADIUS)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette["surface"]))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), RADIUS, RADIUS)
        inner = rect.adjusted(pad, 0, -pad, -5 if row.kind == BACK else 0)
        for glyph, tone in ((("left", "text"),) if row.kind == BACK else ()) + ((row.glyph, "muted"),):
            draw_icon(painter, glyph, palette[tone], inner.left(), inner, size)
            inner.setLeft(inner.left() + size + scaled(11))
        if row.kind == SECTION:
            arrow = scaled(12)
            draw_icon(painter, "right", palette["faint"], inner.right() - arrow, inner, arrow)
            inner.setRight(inner.right() - arrow - scaled(8))
        if row.side:
            painter.setPen(QColor(palette["faint"]))
            width = min(painter.fontMetrics().horizontalAdvance(row.side), inner.width() // 2)
            painter.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             painter.fontMetrics().elidedText(row.side, Qt.TextElideMode.ElideRight, width))
            inner.setRight(inner.right() - width - scaled(8))
        font.setWeight(STRONG if row.kind == BACK else WEIGHT)
        painter.setFont(font)
        painter.setPen(QColor(palette["text"]))
        painter.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(row.text, Qt.TextElideMode.ElideRight, inner.width()))
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(0, scaled(HEIGHTS.get(index.data(ROLE).kind, PLAIN)))


class OperationPicker(QWidget):
    chosen = Signal(str)
    dismissed = Signal()

    def __init__(self):
        super().__init__()
        self.groups, self.sections, self.opened, self.current = [], [], "", ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.finder = QLineEdit()
        self.finder.setPlaceholderText(tr("İşlem ara: tıkla, yaz, bekle, kontrol…"))
        self.finder.setAccessibleName(tr("İşlem ara"))
        clearable(self.finder)
        self.finder.textChanged.connect(lambda *_: self.fill())
        self.finder.installEventFilter(self)
        layout.addWidget(self.finder)
        self.list = QListWidget()
        self.list.setAccessibleName(tr("İşlemler"))
        self.list.setMouseTracking(True)
        self.list.setItemDelegate(RowDelegate(self.list))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self.activate)
        self.list.installEventFilter(self)
        layout.addWidget(self.list)

    def show_operations(self, groups, sections):
        self.groups, self.sections, self.opened, self.current = groups, sections, "", ""
        self.finder.blockSignals(True)
        self.finder.clear()
        self.finder.blockSignals(False)
        self.fill()

    def mark(self, name):
        self.current = name
        shown = {item.name for _, items in self.groups for item in items}
        self.opened = "" if name in shown else next((key for key, _, _, items in self.sections if len(items) > 1 and name in {item.name for item in items}), "")
        self.fill()

    def entries(self):
        words = folded(self.finder.text()).split()
        if words:
            places = {item.name: title for _, title, _, items in self.sections for item in items}
            known = {item.name: item for group in (*(items for _, items in self.groups), *(items for *_, items in self.sections)) for item in group}
            found = [item for item in known.values() if all(word in folded(f"{places.get(item.name, '')} {item.label} {item.description} {KEYWORDS.get(item.name, '')}") for word in words)]
            found.sort(key=lambda item: closeness(item, words))
            return [operation_row(item, places.get(item.name, "")) for item in found] or [Row(EMPTY, text=tr("Böyle bir işlem yok"))]
        if self.opened:
            title, glyph, items = next((title, glyph, items) for key, title, glyph, items in self.sections if key == self.opened)
            rows = [Row(BACK, text=title, glyph=glyph, side=tr("Tüm işlemler"))]
            for caption, inside in shelves(items):
                rows += [*([Row(CAPTION, text=caption)] if caption else ()), *(operation_row(item) for item in inside)]
            return rows
        rows = []
        for title, items in self.groups:
            if items:
                rows += [Row(CAPTION, text=title), *(operation_row(item) for item in items)]
        if self.sections:
            rows.append(Row(CAPTION, text=tr("Tüm işlemler") if len(self.groups) < 2 else tr("Diğer işlemler")))
            rows += [Row(SECTION, key, title, glyph, str(len(items))) if len(items) > 1 else operation_row(items[0]) for key, title, glyph, items in self.sections]
        return rows

    def fill(self):
        hints = {item.name: item.description for group in (*(items for _, items in self.groups), *(items for *_, items in self.sections)) for item in group}
        labels = {key: ", ".join(item.label for item in items) for key, _, _, items in self.sections}
        self.list.clear()
        chosen, height = None, 0
        for row in self.entries():
            item = QListWidgetItem()
            item.setData(ROLE, row)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, row.text)
            item.setToolTip(hints.get(row.key) or labels.get(row.key, "") if row.kind in {OPERATION, SECTION} else "")
            if row.kind in {CAPTION, EMPTY}:
                item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
            height += scaled(HEIGHTS.get(row.kind, PLAIN))
            if row.kind == OPERATION and row.key == self.current:
                chosen = item
        if chosen is None and self.finder.text().strip():
            chosen = self.list.item(0) if self.list.item(0).flags() else None
        if chosen:
            self.list.setCurrentItem(chosen)
        self.list.setFixedHeight(height + 4)

    def item(self, key):
        return next((self.list.item(index) for index in range(self.list.count())
                     if self.list.item(index).data(ROLE).kind in {OPERATION, SECTION} and self.list.item(index).data(ROLE).key == key), None)

    def activate(self, item):
        row = item.data(ROLE) if item else None
        if row is None or row.kind in {CAPTION, EMPTY}:
            return
        if row.kind == OPERATION:
            self.chosen.emit(row.key)
            return
        self.opened = row.key if row.kind == SECTION else ""
        self.fill()

    def step(self, direction):
        index = self.list.currentRow() + direction
        while 0 <= index < self.list.count():
            if self.list.item(index).flags():
                self.list.setCurrentRow(index)
                return
            index += direction

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in {Qt.Key.Key_Down, Qt.Key.Key_Up}:
                self.step(1 if key == Qt.Key.Key_Down else -1)
                return True
            if key in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
                self.activate(self.list.currentItem())
                return True
            if key == Qt.Key.Key_Escape:
                if not (self.finder.text() or self.opened):
                    self.dismissed.emit()
                    return True
                self.opened = ""
                self.finder.clear()
                self.fill()
                return True
        return super().eventFilter(watched, event)
