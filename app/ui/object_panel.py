from PySide6.QtCore import QRectF, QSignalBlocker, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPlainTextEdit, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app.object_info import rows
from automation.operations import CHECK, USE, object_operations, type_label
from app.language import tr
from .delegates import paint_brackets
from .operation_form import FlowLayout, OperationForm
from .theme import colors, icon_pixmap, scaled
from .widgets import Menu, button, format_json, heading, muted, set_flag, set_glyph

STEPS = ((tr("Sayfayı aç"), tr("Adresi yaz, Aç düğmesine bas.")),
         (tr("Nesneleri tara"), tr("Tara tek sefer çalışır. Canlı Tarama sen gezindikçe ağacı günceller.")),
         (tr("Bir nesne seç"), tr("Ağaçtan seç veya Tıklayarak Seç ile sayfada üzerine tıkla.")))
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
        actions = QHBoxLayout()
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
        self.shown_id = None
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
        content = QWidget()
        self.columns = QGridLayout(content)
        self.columns.setContentsMargins(19, 14, 19, 14)
        self.columns.setHorizontalSpacing(20)
        self.columns.setVerticalSpacing(18)
        self.information, self.work = QWidget(), QWidget()
        self.build_information()
        self.build_work()
        self.scroll = scroll_area(content)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(line())
        self.build_technical(layout)
        self.shares = None
        self.arrange()

    def build_header(self, layout):
        header = QVBoxLayout()
        header.setContentsMargins(19, 14, 19, 14)
        header.setSpacing(6)
        layout.addLayout(header)
        top = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("objectTitle")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.highlight_btn = button(tr("Göster"), self.inspector.highlight, outline=True, glyph="target")
        top.addWidget(self.title, 1)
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
        header.addSpacing(4)
        self.identity = QWidget()
        identity = QGridLayout(self.identity)
        identity.setContentsMargins(0, 0, 0, 0)
        identity.setHorizontalSpacing(10)
        identity.setVerticalSpacing(8)
        identity.setColumnStretch(1, 1)
        self.label = QLineEdit()
        self.label.setAccessibleName(tr("Katalogdaki adı"))
        self.label.returnPressed.connect(self.inspector.rename_shown)
        self.label.textEdited.connect(lambda text: self.label_btn.setVisible(text.strip() != self.title.text()))
        self.label_btn = button(tr("Adı uygula"), self.inspector.rename_shown)
        for column, control in enumerate((muted(tr("Katalogdaki adı")), self.label, self.label_btn)):
            identity.addWidget(control, 0, column)
        identity.addWidget(muted(tr("Değişken adı")), 1, 0)
        self.key = QLineEdit()
        self.key.setProperty("mono", True)
        self.key.setAccessibleName(tr("Değişken adı"))
        self.key.returnPressed.connect(self.inspector.rename_object)
        self.key.textEdited.connect(lambda text: self.apply_btn.setVisible(text.strip() != ((self.node or {}).get("variable") or "")))
        self.apply_btn = button(tr("Adı uygula"), self.inspector.rename_object)
        self.copy_btn = button(tr("Kopyala"), self.inspector.copy_alias)
        for column, control in enumerate((self.key, self.apply_btn, self.copy_btn), start=1):
            identity.addWidget(control, 1, column)
        header.addWidget(self.identity)

    def build_information(self):
        layout = QVBoxLayout(self.information)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(heading(tr("Bilgiler")), 1)
        self.refresh_btn = button(tr("Yeniden oku"), self.refresh_requested.emit, quiet=True)
        top.addWidget(self.refresh_btn)
        layout.addLayout(top)
        self.facts = QVBoxLayout()
        self.facts.setSpacing(0)
        layout.addLayout(self.facts)
        layout.addStretch()

    def build_work(self):
        layout = QVBoxLayout(self.work)
        layout.setContentsMargins(0, 4, 0, 0)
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
        self.start_page.setChecked(True)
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

    def build_technical(self, layout):
        self.technical_btn = button(tr("Seçici ve teknik özellikler"), self.toggle_technical, quiet=True, glyph="right")
        self.technical_btn.setProperty("disclosure", True)
        layout.addWidget(self.technical_btn)
        self.technical = QWidget()
        grid = QFormLayout(self.technical)
        grid.setContentsMargins(19, 0, 19, 14)
        grid.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.locators = QListWidget()
        self.locators.setAccessibleName(tr("Seçici adayları"))
        self.locators.setProperty("mono", True)
        self.locators.setMaximumHeight(92)
        self.locators.currentRowChanged.connect(self.locator_changed)
        self.match, self.bounds = QLabel(), QLabel()
        self.validate_btn = button(tr("Seçiciyi doğrula"), self.inspector.validate_locator)
        self.timeout = QLineEdit("5")
        self.timeout.setAccessibleName(tr("Zaman aşımı (sn)"))
        self.timeout.setMaximumWidth(90)
        checks = QHBoxLayout()
        checks.addWidget(self.match, 1)
        checks.addWidget(self.validate_btn)
        self.metadata = QPlainTextEdit()
        self.metadata.setReadOnly(True)
        self.metadata.setProperty("mono", True)
        self.metadata.setAccessibleName(tr("Ham özellikler"))
        for title, field in ((tr("Seçici"), self.locators), (tr("Eşleşme"), checks), (tr("Konum ve boyut"), self.bounds),
                             (tr("Zaman aşımı (sn)"), self.timeout), (tr("Ham özellikler"), self.metadata)):
            grid.addRow(muted(title), field)
        self.technical_area = scroll_area(self.technical)
        self.technical_area.setMaximumHeight(250)
        self.technical_area.hide()
        layout.addWidget(self.technical_area)

    def arrange(self):
        shares = (1, 0) if self.width() < scaled(640) else (34, 66) if self.width() < scaled(880) else (39, 61)
        if shares == self.shares:
            return
        self.shares, stacked = shares, shares[1] == 0
        for widget in (self.information, self.work):
            self.columns.removeWidget(widget)
        self.columns.addWidget(self.work, 0, 0 if stacked else 1)
        self.columns.addWidget(self.information, 1 if stacked else 0, 0)
        for column, share in enumerate(shares):
            self.columns.setColumnStretch(column, share)
        self.columns.setHorizontalSpacing(0 if stacked else 20)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def toggle_technical(self):
        visible = self.technical_area.isHidden()
        self.technical_area.setVisible(visible)
        set_glyph(self.technical_btn, "expand" if visible else "right")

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
        self.technical_btn.setVisible(entry is not None)
        self.technical_area.setVisible(entry is not None and self.technical_btn.property("glyphName") == "expand")
        self.work.setVisible(entry is not None or node.get("kind") in {"site", "page"})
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
                    value = candidate.get("value") or candidate.get("name") or candidate.get("auto_id", "")
                    self.locators.addItem(f'{candidate.get("kind", candidate.get("control_type", ""))}: {value}')
                row = next((index for index, candidate in enumerate(entry.get("candidates", []))
                            if candidate.get("health", {}).get("unique")), 0)
                self.locators.setCurrentRow(row)
        self.show_match()
        bounds = [f"{value:.0f}" for value in entry.get("bounds") or []]
        self.bounds.setText(tr("x {}, y {}, {} × {} px").format(*bounds) if len(bounds) == 4 else "")
        raw = {key: value for key, value in entry.items() if key not in {"candidates", "locators", "_identity"}
               and not (key == "value" and entry.get("sensitive"))}
        text = format_json(raw)
        if self.metadata.toPlainText() != text:
            self.metadata.setPlainText(text)

    def locator_changed(self, *_):
        self.show_match()
        self.inspector.update_buttons()

    def show_match(self):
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
            uses, checks, self.others = object_operations(self.inspector.engine, self.entry)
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
        for group in (USE, CHECK):
            menu.addSection(group)
            for operation in sorted((item for item in self.others if item.group == group), key=lambda item: item.label):
                menu.addAction(operation.label, lambda key=operation.name: self.pick(key))
        menu.exec(self.others_btn.mapToGlobal(self.others_btn.rect().bottomLeft()))

    def pick(self, name):
        self.choose(name)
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
        elif values is None and self.operation.name == "sayfaya_git" and self.node:
            values = {"sayfa_adresi": self.inspector.group_address(self.node)}
        elif values is None and self.operation.name == "rengi_kontrol_et" and self.info:
            values = {"beklenen": self.info.get("color", "")}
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
