from PySide6.QtCore import QRectF, QSignalBlocker, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPlainTextEdit, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app.browser.object_info import rows
from automation.listing import is_list
from automation.operations import CHECK, USE, object_operations, sections, type_label
from app.language import tr
from app.ui.components.delegates import SelectionDelegate, paint_brackets
from app.ui.components.passwords import home_of
from app.ui.steps.operation_form import FlowLayout, OperationForm
from app.ui.components.theme import colors, icon, icon_pixmap, scaled
from app.ui.components.widgets import GlideRow, Menu, button, format_json, glyph_button, heading, muted, set_flag, set_glyph

STEPS = ((tr("Sayfayı aç"), tr("Adresi yaz, Aç düğmesine bas.")),
         (tr("Nesneleri tara"), tr("Tara tek sefer çalışır. Canlı tarama sen gezindikçe ağacı günceller.")),
         (tr("Bir nesne seç"), tr("Ağaçtan seç veya Tıklayarak seç ile sayfada üzerine tıkla.")))
INTRO = ((tr("Bir web sayfası açarak başla"), tr("Adresi yukarıdaki alana yaz. Sayfa ayrı bir tarayıcı penceresinde açılır, tarama ise sen isteyince başlar.")),
         (tr("Şimdi sayfadaki nesneleri tara"), tr("Sayfa açık. Tara düğmesi görünen nesneleri ağaca ekler.")),
         (tr("Ağaçtan bir nesne seç"), tr("Seçtiğin nesnenin bilgileri ve yapılabilecekler burada görünür.")))
WINDOWS_INTRO = (tr("Bir Windows penceresi seçerek başla"), tr("Yukarıdaki listeden açık bir pencere seç, sonra Tara düğmesine bas."))


def scroll_area(content):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content.setProperty("scrollBody", True)
    area.setWidget(content)
    return area


def line():
    result = QFrame()
    result.setProperty("divider", True)
    result.setFixedHeight(1)
    return result


KINDS = {"testid": tr("Test kimliği"), "id": tr("Kimlik (id)"), "name": tr("Alan adı"), "role": tr("Rol ve ad"), "label": tr("Etiket"),
         "text": tr("Yazı"), "placeholder": tr("İpucu yazısı"), "css": "CSS", "xpath": "XPath"}


def locator_value(candidate):
    if candidate.get("kind") == "role":
        return " ".join(filter(None, (candidate.get("value"), f"“{candidate['name']}”" if candidate.get("name") else "")))
    return str(candidate.get("value") or candidate.get("name") or candidate.get("auto_id") or candidate.get("title") or candidate.get("control_type") or "")


class PageSketch(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(220, 210)
        self.setMaximumSize(360, 340)

    def paintEvent(self, event):
        palette, painter = colors(), QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        painter.setPen(QColor(palette["line"]))
        painter.setBrush(QColor(palette["input"]))
        painter.drawRoundedRect(QRectF(.5, .5, width - 1, height - 1), 14, 14)
        painter.setPen(Qt.PenStyle.NoPen)
        blocks = ((.05, .08, .12, .09), (.83, .08, .12, .09), (.05, .24, .9, .28),
                  (.05, .56, .27, .38), (.365, .56, .27, .38), (.68, .56, .27, .38))
        for role, items in (("surface", blocks), ("selection", ((.225, .08, .55, .09),))):
            painter.setBrush(QColor(palette[role]))
            for x, y, w, h in items:
                painter.drawRoundedRect(QRectF(x * width, y * height, w * width, h * height), 7, 7)
        frame = QRectF(.225 * width - 8, .08 * height - 8, .55 * width + 16, .09 * height + 16).toRect()
        paint_brackets(painter, frame, QColor(palette["focus"]))
        painter.end()


class IntroPage(QWidget):
    def __init__(self, sample, open_project):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(36, 16, 36, 16)
        row.setSpacing(44)
        column = QVBoxLayout()
        column.setSpacing(10)
        row.addLayout(column, 3)
        column.addStretch()
        self.title = QLabel()
        self.title.setProperty("hero", True)
        self.lead = QLabel()
        self.lead.setProperty("lead", True)
        for label in (self.title, self.lead):
            label.setWordWrap(True)
            column.addWidget(label)
        column.addSpacing(8)
        self.numbers, self.texts = [], []
        for index, (name, detail) in enumerate(STEPS):
            column.addWidget(line())
            step = QHBoxLayout()
            step.setSpacing(14)
            number = QLabel(str(index + 1))
            number.setProperty("number", True)
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setFixedSize(28, 28)
            self.numbers.append(number)
            step.addWidget(number, 0, Qt.AlignmentFlag.AlignTop)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            strong = QLabel(name)
            strong.setProperty("strong", True)
            note = muted(detail)
            note.setWordWrap(True)
            texts.addWidget(strong)
            texts.addWidget(note)
            self.texts.append((strong, note))
            step.addLayout(texts, 1)
            column.addLayout(step)
        column.addWidget(line())
        actions = GlideRow()
        self.sample_btn = button(tr("Örnek adresi doldur"), sample)
        self.project_btn = button(tr("Kayıtlı projeyi aç"), open_project, quiet=True)
        actions.addWidget(self.sample_btn)
        actions.addWidget(self.project_btn)
        actions.addStretch()
        column.addSpacing(6)
        column.addLayout(actions)
        column.addStretch()
        self.sketch = PageSketch()
        row.addWidget(self.sketch, 2, Qt.AlignmentFlag.AlignVCenter)

    def show_stage(self, stage, windows=False):
        title, lead = WINDOWS_INTRO if windows and stage == 0 else INTRO[stage]
        self.title.setText(title)
        self.lead.setText(lead)
        first = (tr("Pencereyi seç"), tr("Listeden seç veya başlığını yaz.")) if windows else STEPS[0]
        for label, text in zip(self.texts[0], first):
            label.setText(text)
        for index, number in enumerate(self.numbers):
            set_flag(number, "current", index == stage)
        for control in (self.sample_btn, self.project_btn):
            control.setVisible(stage == 0 and not windows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sketch.setVisible(self.width() >= scaled(700))


class ObjectPanel(QFrame):
    run_requested = Signal()
    refresh_requested = Signal()
    reference_requested = Signal()
    operation_changed = Signal()

    def __init__(self, inspector):
        super().__init__()
        self.setProperty("panel", True)
        self.inspector = inspector
        self.node = self.entry = self.info = None
        self.shown_id, self.fallback = None, False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages)
        self.intro = IntroPage(inspector.fill_sample, inspector.studio.choose_project)
        self.pages.addWidget(scroll_area(self.intro))
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.pages.addWidget(body)
        self.build_header(layout)
        layout.addWidget(line())
        self.information, self.work, self.technical = QWidget(), QWidget(), QWidget()
        self.build_information()
        self.build_work()
        self.build_technical()
        self.scroll = scroll_area(self.work)
        self.views = QStackedWidget()
        for view in (self.scroll, scroll_area(self.information), scroll_area(self.technical)):
            self.views.addWidget(view)
        layout.addWidget(self.views, 1)
        self.narrow = None
        self.arrange()

    def build_header(self, layout):
        header = QVBoxLayout()
        header.setContentsMargins(19, 12, 19, 10)
        header.setSpacing(5)
        layout.addLayout(header)
        top = GlideRow()
        self.title = QLabel()
        self.title.setObjectName("objectTitle")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.highlight_btn = button(tr("Göster"), self.inspector.highlight, outline=True, glyph="target")
        self.alike_btn = button("", self.inspector.group_alike, quiet=True, glyph="group")
        self.alike_btn.setToolTip(tr("Bu nesnenin benzerlerini tek satırda toplar. İçindekiler ayrı ayrı durur, hiçbiri silinmez. Sonra kaç tane olduğunu sayabilir, yazısına ve rengine göre seçebilirsin."))
        self.states_btn = button("", self.inspector.join_states, quiet=True, glyph="link")
        self.states_btn.setToolTip(tr("Aynı yerde duran bu düğme birkaç yazıyla görülmüş, örneğin açıkken ve kapalıyken ya da iki dilde. Birleştirirsen hepsinde tek nesne olarak bulunur."))
        top.addWidget(self.title, 1)
        top.addWidget(self.states_btn, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.alike_btn, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.highlight_btn, 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(top)
        facts = QHBoxLayout()
        facts.setSpacing(14)
        self.badge = QWidget()
        self.badge.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.badge.setProperty("badge", "success")
        badge = QHBoxLayout(self.badge)
        badge.setContentsMargins(8, 2, 9, 2)
        badge.setSpacing(5)
        self.badge_icon, self.badge_text = QLabel(), QLabel()
        badge.addWidget(self.badge_icon)
        badge.addWidget(self.badge_text)
        self.kind, self.page = QLabel(), muted("")
        facts.addWidget(self.badge)
        facts.addWidget(self.kind)
        facts.addWidget(self.page, 1)
        header.addLayout(facts)
        self.identity = QWidget()
        self.fields = QGridLayout(self.identity)
        self.fields.setContentsMargins(0, 4, 0, 2)
        self.fields.setHorizontalSpacing(8)
        self.fields.setVerticalSpacing(7)
        self.label = QLineEdit()
        self.label.setAccessibleName(tr("Görünen ad"))
        self.label.returnPressed.connect(self.inspector.rename_shown)
        self.label.textEdited.connect(lambda text: self.label_btn.setVisible(text.strip() != self.title.text()))
        self.label_btn = button(tr("Uygula"), self.inspector.rename_shown)
        self.key = QLineEdit()
        self.key.setAccessibleName(tr("Değişken adı"))
        self.key.returnPressed.connect(self.inspector.rename_object)
        self.key.textEdited.connect(lambda text: self.apply_btn.setVisible(text.strip() != ((self.node or {}).get("variable") or "")))
        self.apply_btn = button(tr("Uygula"), self.inspector.rename_object)
        self.copy_btn = glyph_button("copy", tr("Değişken adını kopyala"), self.inspector.copy_alias)
        self.name_rows = ((muted(tr("Görünen ad")), self.label, self.label_btn), (muted(tr("Değişken adı")), self.key, self.apply_btn, self.copy_btn))
        header.addWidget(self.identity)
        self.tabs = QButtonGroup(self)
        self.tab_row = QWidget()
        tabs = GlideRow(self.tab_row)
        tabs.setContentsMargins(0, 4, 0, 0)
        tabs.setSpacing(4)
        for index, name in enumerate((tr("İşlemler"), tr("Bilgiler"), tr("Seçici"))):
            control = button(name, lambda _=False, index=index: self.show_view(index), quiet=True)
            control.setCheckable(True)
            control.setProperty("stage", True)
            self.tabs.addButton(control, index)
            tabs.addWidget(control)
        tabs.addStretch()
        header.addWidget(self.tab_row)

    def build_information(self):
        layout = QVBoxLayout(self.information)
        layout.setContentsMargins(19, 12, 19, 14)
        layout.setSpacing(6)
        top = GlideRow()
        top.addWidget(heading(tr("Bilgiler")), 1)
        self.facts_btn = button(tr("Bilgileri kopyala"), self.inspector.copy_facts, quiet=True, glyph="copy")
        self.facts_btn.setToolTip(tr("Sitenin neyle yazıldığını ve taramanın ayrıntılarını kopyalar. Parola, form değeri ve sayfa metni içermez."))
        top.addWidget(self.facts_btn)
        self.refresh_btn = button(tr("Yeniden oku"), self.refresh_requested.emit, quiet=True)
        top.addWidget(self.refresh_btn)
        layout.addLayout(top)
        self.facts = QVBoxLayout()
        self.facts.setSpacing(0)
        layout.addLayout(self.facts)
        layout.addStretch()

    def build_work(self):
        layout = QVBoxLayout(self.work)
        layout.setContentsMargins(19, 14, 19, 14)
        layout.setSpacing(8)
        self.work_title = heading("")
        layout.addWidget(self.work_title)
        self.flows, self.captions = {}, {}
        for name in (USE, CHECK):
            caption = self.captions[name] = muted(name)
            layout.addWidget(caption)
            holder = QWidget()
            self.flows[name] = FlowLayout()
            holder.setLayout(self.flows[name])
            layout.addWidget(holder)
        self.card = QFrame()
        self.card.setProperty("card", True)
        card = QVBoxLayout(self.card)
        card.setContentsMargins(14, 12, 14, 12)
        card.setSpacing(9)
        self.card_title = heading("")
        card.addWidget(self.card_title)
        self.form = OperationForm()
        self.form.changed.connect(self.clear_result)
        card.addWidget(self.form)
        self.start_page = QCheckBox(tr("Test başında bu sayfayı aç"))
        card.addWidget(self.start_page)
        holder, actions = QWidget(), FlowLayout()
        holder.setLayout(actions)
        self.run_btn = button(tr("Şimdi çalıştır"), self.run_requested.emit, outline=True)
        self.add_btn = button(tr("Teste ekle"), self.inspector.add_to_test, outline=True)
        self.draft_btn = button(tr("Taslağa ekle"), self.inspector.add_to_draft, quiet=True)
        for control in (self.run_btn, self.add_btn, self.draft_btn):
            actions.addWidget(control)
        card.addWidget(holder)
        result = QHBoxLayout()
        self.result_icon, self.result = QLabel(), QLabel()
        self.result.setTextFormat(Qt.TextFormat.PlainText)
        self.result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.result.setWordWrap(True)
        result.addWidget(self.result_icon, 0, Qt.AlignmentFlag.AlignTop)
        result.addWidget(self.result, 1)
        card.addLayout(result)
        layout.addWidget(self.card)
        layout.addStretch()
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.others = []

    def build_technical(self):
        layout = QVBoxLayout(self.technical)
        layout.setContentsMargins(19, 14, 19, 14)
        layout.setSpacing(9)
        about = muted(tr("Seçici, nesnenin sayfadaki adresidir. Xtudio test çalışırken nesneyi bununla bulur. Yanında “Tek eşleşme” yazanlar güvenilirdir, genelde değiştirmen gerekmez."))
        about.setWordWrap(True)
        layout.addWidget(about)
        self.locators = QListWidget()
        self.locators.setAccessibleName(tr("Seçici adayları"))
        self.locators.setProperty("inset", True)
        self.locators.setItemDelegate(SelectionDelegate(self.locators))
        self.locators.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.locators.currentRowChanged.connect(self.locator_changed)
        layout.addWidget(self.locators)
        self.own_box = QWidget()
        own = QHBoxLayout(self.own_box)
        own.setContentsMargins(0, 0, 0, 0)
        own.setSpacing(8)
        self.own_kind = QComboBox()
        self.own_kind.setAccessibleName(tr("Seçici türü"))
        for kind in ("css", "xpath"):
            self.own_kind.addItem(KINDS[kind], kind)
        self.own_value = QLineEdit()
        self.own_value.setPlaceholderText(tr("Kendi seçicini yaz, örneğin #sepet button"))
        self.own_value.setAccessibleName(tr("Kendi seçicin"))
        self.own_btn = button(tr("Dene ve ekle"), self.add_own, outline=True, glyph="add")
        self.own_value.returnPressed.connect(self.add_own)
        own.addWidget(self.own_kind)
        own.addWidget(self.own_value, 1)
        own.addWidget(self.own_btn)
        checks = QHBoxLayout()
        checks.setSpacing(8)
        self.match, self.bounds = QLabel(), QLabel()
        self.validate_btn = button(tr("Sayfada dene"), self.inspector.validate_locator, outline=True, glyph="target")
        self.validate_btn.setToolTip(tr("Seçili seçicinin sayfada kaç nesne bulduğunu sayar."))
        self.locator_btn = button(tr("Seçiciyi kopyala"), self.copy_locator, glyph="copy")
        checks.addWidget(self.validate_btn)
        checks.addWidget(self.locator_btn)
        checks.addWidget(self.match, 1)
        layout.addLayout(checks)
        layout.addWidget(self.own_box)
        layout.addWidget(line())
        grid = self.sizes = QFormLayout()
        grid.setVerticalSpacing(8)
        self.timeout = QLineEdit("5")
        self.timeout.setAccessibleName(tr("En çok bekleme (sn)"))
        self.timeout.setMaximumWidth(90)
        grid.addRow(muted(tr("En çok bekleme (sn)")), self.timeout)
        grid.addRow(muted(tr("Konum ve boyut")), self.bounds)
        layout.addLayout(grid)
        self.raw_btn = button(tr("Ham özellikleri göster"), self.toggle_raw, quiet=True, glyph="right")
        layout.addWidget(self.raw_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.metadata = QPlainTextEdit()
        self.metadata.setReadOnly(True)
        self.metadata.setProperty("mono", True)
        self.metadata.setAccessibleName(tr("Ham özellikler"))
        self.metadata.setMinimumHeight(220)
        self.metadata.hide()
        layout.addWidget(self.metadata, 1)
        layout.addStretch()

    def add_own(self):
        self.inspector.add_locator(self.own_kind.currentData(), self.own_value.text())

    def toggle_raw(self):
        shown = self.metadata.isHidden()
        self.metadata.setVisible(shown)
        self.raw_btn.setText(tr("Ham özellikleri gizle") if shown else tr("Ham özellikleri göster"))
        set_glyph(self.raw_btn, "expand" if shown else "right")

    def copy_locator(self):
        row, candidates = self.locators.currentRow(), (self.entry or {}).get("candidates") or []
        if 0 <= row < len(candidates):
            QApplication.clipboard().setText(locator_value(candidates[row]))
            self.inspector.studio.message(tr("Seçici kopyalandı"))

    def show_view(self, index):
        self.views.setCurrentIndex(index)
        self.tabs.button(index).setChecked(True)

    def arrange(self):
        narrow = self.width() < scaled(620)
        if narrow == self.narrow:
            return
        self.narrow = narrow
        for row, controls in enumerate(self.name_rows):
            for place, control in enumerate(controls):
                self.fields.removeWidget(control)
                self.fields.addWidget(control, row if narrow else 0, place if narrow else place + row * 3)
        for column in range(7):
            self.fields.setColumnStretch(column, int(column == 1 or not narrow and column == 4))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def show_stage(self, stage, windows):
        self.intro.show_stage(stage, windows)

    def show_node(self, node, entry):
        changed = (node or {}).get("id") != self.shown_id
        self.node, self.entry, self.shown_id = node, entry, (node or {}).get("id")
        self.pages.setCurrentIndex(1 if node else 0)
        if not node:
            return
        self.title.setText(self.inspector.catalog.shown_name(node))
        self.label.setText(self.title.text())
        self.label_btn.hide()
        self.apply_btn.hide()
        self.key.setText(node.get("variable") or "")
        self.key.setPlaceholderText("" if entry else tr("Boş: alttaki değişken adlarına önek eklenmez"))
        self.copy_btn.setVisible(bool(node.get("variable")))
        self.kind.setText(type_label(entry) if entry else self.inspector.describe(node)[1])
        self.show_page_name(node, entry)
        self.badge.setVisible(entry is not None)
        self.highlight_btn.setVisible(entry is not None)
        states = self.inspector.catalog.states(entry) if entry and self.inspector.shown_engine() == "web" else ()
        self.states_btn.setVisible(bool(states))
        self.states_btn.setText(tr("Hâllerini birleştir ({})", len(states) + 1))
        self.alike_btn.setVisible(entry is not None and self.inspector.groupable(entry))
        self.alike_btn.setText(tr("Benzerleriyle grupla ({})", (entry or {}).get("kin", {}).get("count", 0)))
        works = entry is not None or node.get("kind") in {"site", "page"}
        self.tabs.button(0).setVisible(works)
        self.tabs.button(2).setVisible(entry is not None)
        allowed = [index for index in range(3) if index == 1 or index == 0 and works or index == 2 and entry is not None]
        current = self.views.currentIndex()
        self.show_view(current if current in allowed and not (changed and current == 1 and works and self.fallback) else allowed[0])
        self.fallback = not works
        if entry:
            self.show_state(entry)
            self.show_technical(entry, changed)
        if changed:
            self.info = None
            self.clear_result()
            self.show_operations()
        self.show_information()

    def show_page_name(self, node, entry):
        page = next((group for group in reversed(self.inspector.catalog.path_of(node)) if group["kind"] in {"page", "window"}), None)
        self.page.setText(f"{tr('Pencere') if page['kind'] == 'window' else tr('Sayfa')}: {self.inspector.catalog.shown_name(page)}" if page else "")

    def show_state(self, entry):
        present, visible = entry.get("present") is not False, bool(entry.get("visible"))
        text = tr("Sayfada yok") if not present else tr("Gizli") if not visible else tr("Görünür") if entry.get("enabled") else tr("Görünür, devre dışı")
        good = present and visible
        palette = colors()
        set_flag(self.badge, "badge", "success" if good else "muted")
        self.badge_text.setText(text)
        self.badge_icon.setPixmap(icon_pixmap("check" if good else "minimize", palette["success" if good else "muted"], scaled(14)))
        self.badge_text.setStyleSheet(f"color: {palette['success' if good else 'muted']};")

    def apply_colors(self):
        if self.entry:
            self.show_state(self.entry)

    def show_technical(self, entry, changed):
        if changed or self.locators.count() != len(entry.get("candidates") or []):
            with QSignalBlocker(self.locators):
                self.locators.clear()
                for candidate in entry.get("candidates", []):
                    kind, value = candidate.get("kind", ""), locator_value(candidate)
                    health = candidate.get("health") or {}
                    count = health.get("count")
                    badge = tr("Tek eşleşme") if health.get("unique") and not candidate.get("many") else tr("Denenmedi") if count is None else tr("Bulunamadı") if not count else tr("{} eşleşme", count)
                    self.locators.addItem(f"{KINDS.get(kind, kind or tr('Pencere öğesi'))}:  {value}   ({badge})")
                    self.locators.item(self.locators.count() - 1).setToolTip(value)
                rows_shown = min(6, max(1, self.locators.count()))
                self.locators.setFixedHeight(rows_shown * scaled(31) + 12)
                row = next((index for index, candidate in enumerate(entry.get("candidates", []))
                            if candidate.get("health", {}).get("unique")), 0)
                self.locators.setCurrentRow(row)
        self.own_box.setVisible(self.inspector.shown_engine() == "web" and not is_list(next(iter(entry.get("locators") or ()), None)))
        if changed:
            self.own_value.clear()
        self.show_match()
        bounds = [f"{value:.0f}" for value in entry.get("bounds") or []]
        self.bounds.setText(tr("x {}, y {}, {} × {} px").format(*bounds) if len(bounds) == 4 else "")
        self.sizes.setRowVisible(self.bounds, len(bounds) == 4)
        raw = {key: value for key, value in entry.items() if key not in {"candidates", "locators", "_identity"}
               and not (key == "value" and entry.get("sensitive"))}
        text = format_json(raw)
        if self.metadata.toPlainText() != text:
            self.metadata.setPlainText(text)

    def locator_changed(self, *_):
        self.show_match()
        self.inspector.update_buttons()

    def show_match(self, note=""):
        if note:
            self.match.setText(note)
            return
        row = self.locators.currentRow()
        candidates = (self.entry or {}).get("candidates") or []
        count = candidates[row].get("health", {}).get("count") if 0 <= row < len(candidates) else None
        self.match.setText(tr("Benzersiz seçici yok") if not candidates else tr("Henüz doğrulanmadı") if count is None
                           else tr("Sayfada {} nesne", count))

    def show_information(self):
        while self.facts.count():
            widget = self.facts.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        self.facts_btn.setVisible(not self.entry and bool(self.inspector.described(self.node)))
        facts = rows(self.entry, self.info) if self.entry else self.inspector.group_rows(self.node)
        for label, value in facts:
            self.facts.addWidget(line())
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 9, 0, 9)
            row.setSpacing(12)
            title = muted(label)
            title.setFixedWidth(scaled(128))
            content = QLabel(value)
            content.setTextFormat(Qt.TextFormat.PlainText)
            content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            content.setWordWrap(True)
            content.setProperty("strong", True)
            row.addWidget(title, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(content, 1)
            self.facts.addWidget(holder)

    def update_info(self, info):
        self.info = info
        self.show_information()
        editor = self.form.fields.get("secenek")
        if editor and info and info.get("options") and [item[0] for item in editor.choices] != [
                option["label"] for option in info["options"]]:
            focused = editor.editor.hasFocus()
            self.fill_form({"secenek": editor.editor.currentText()} if editor.editor.currentText() else None)
            if focused:
                self.form.fields["secenek"].editor.setFocus()

    def show_operations(self):
        for flow in self.flows.values():
            flow.clear()
        for control in self.group.buttons():
            self.group.removeButton(control)
        if self.entry:
            uses, checks, self.others = object_operations(self.inspector.shown_engine(), self.entry)
        else:
            uses, checks, self.others = self.inspector.group_operations(self.node), [], []
        self.work_title.setText(tr("{} ile yapılabilecekler", self.kind.text()))
        self.operations = {operation.name: operation for operation in (*uses, *checks, *self.others)}
        for name, entries in ((USE, uses), (CHECK, checks)):
            self.captions[name].setVisible(bool(entries))
            for operation in entries:
                control = button(operation.label, lambda _=False, key=operation.name: self.pick(key))
                control.setCheckable(True)
                control.setProperty("operationName", operation.name)
                self.group.addButton(control)
                self.flows[name].addWidget(control)
        if self.others:
            self.others_btn = button(tr("Diğer işlemler"), self.open_others, quiet=True, glyph="expand")
            self.flows[CHECK if checks else USE].addWidget(self.others_btn)
        if uses or checks:
            self.choose((uses or checks)[0].name)
        else:
            self.card.hide()

    def open_others(self):
        menu = Menu(parent=self)
        for _, title, glyph, items in sections(self.others):
            part = menu.addMenu(title)
            part.setIcon(icon(glyph, colors()["muted"], size=scaled(17)))
            for operation in items:
                part.addAction(operation.label, lambda key=operation.name: self.pick(key))
        menu.exec(self.others_btn.mapToGlobal(self.others_btn.rect().bottomLeft()))

    def pick(self, name):
        self.choose(name)
        self.show_view(0)
        QTimer.singleShot(0, self.card, lambda: self.scroll.ensureWidgetVisible(self.card, 0, 12))

    def choose(self, name):
        self.operation = self.operations[name]
        chosen = next((control for control in self.group.buttons() if control.property("operationName") == name), None)
        if chosen:
            chosen.setChecked(True)
        else:
            self.group.setExclusive(False)
            for control in self.group.buttons():
                control.setChecked(False)
            self.group.setExclusive(True)
        self.card.show()
        self.card_title.setText(self.operation.label)
        self.fill_form()
        self.clear_result()
        self.operation_changed.emit()

    def fill_form(self, values=None):
        if values is None and self.operation.name == "yaz" and self.entry and not self.entry.get("sensitive"):
            values = {"deger": str((self.info or self.entry).get("value") or "")}
        elif values is None and self.operation.name in {"sayfaya_git", "yeni_sekme_ac"} and self.node:
            values = {"sayfa_adresi": self.inspector.group_address(self.node)}
        elif values is None and self.operation.name == "tikla" and (self.entry or {}).get("at"):
            values = {"nokta": ", ".join(map(str, self.entry["at"]))}
        elif values is None and self.operation.name == "rengi_kontrol_et" and self.info:
            values = {"beklenen": self.info.get("color", "")}
        self.form.address = home_of(self.inspector.project, self.inspector.shown_engine(), self.entry) if (self.entry or {}).get("sensitive") else ""
        self.form.show_operation(self.operation, values, options=(self.info or {}).get("options") or (),
                                 secret=bool((self.entry or {}).get("sensitive")), project=self.inspector.project,
                                 capture=self.reference_requested.emit)

    def clear_result(self):
        self.result.clear()
        self.result_icon.clear()

    def show_result(self, text, failed=False):
        palette = colors()
        self.result_icon.setPixmap(icon_pixmap("close" if failed else "check", palette["error" if failed else "success"], scaled(16)))
        set_flag(self.result, "error", failed)
        self.result.setText(text)
        QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(self.result, 0, 24))
