import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from app.browser.browser_session import CONNECTIONS, FAILURES, LOCALES, ONE_TAB, PACES, SCHEMES, SIZES, ZOOMS, choice, flag, screen, screen_options, size
from app.browser.browser_targets import browsers
from app.language import tr
from app.projects.sites import offered_addresses, typed_address
from app.ui.components.address_field import AddressField
from app.ui.components.placement import explain_with
from app.ui.components.sheet import SPACE, Sheet, text_label
from app.ui.components.theme import scaled
from app.ui.components.widgets import CodeEdit, button, combo, format_json, heading, muted, set_glyph

CAPTION = 178
BACKGROUND = ((False, tr("Tarayıcıyı göster")), (True, tr("Arka planda, göstermeden")))
SESSION = ((True, tr("Temiz oturumla başla")), (False, tr("Girişleri ve çerezleri koru")))
TABS = ((True, tr("Evet")), (False, tr("Hayır")))
KEEP = ((True, tr("Açık kalsın")), (False, tr("Kapansın")))
WAITS = tuple((seconds, tr("{} saniye", seconds)) for seconds in (5, 10, 20, 30, 60))
RETRIES = ((0, tr("Yeniden deneme yok")), (1, tr("Bir kez daha dene")), (2, tr("İki kez daha dene")))


def groups(settings):
    return ((tr("Tarayıcı"), (
        ("start", tr("Açılış adresi"), None, "", tr("Tarayıcı bu adreste açılır. Boşsa testin ilk adımındaki adrese gidilir.")),
        ("connect", tr("Nerede çalışsın"), CONNECTIONS[:2], choice(settings, "web_connect"), tr("Kendi tarayıcında çalışırken girişlerin ve eklentilerin yerinde kalır.")),
        ("browser", tr("Tarayıcı"), browsers(), settings.value("web_browser", "chrome"), ""),
        ("window", tr("Pencere"), SIZES[1:], size(settings), tr("Testin tarayıcı penceresi bu boyutta açılır.")),
        ("screen", tr("Ekran"), (("", tr("Ana ekran")), *screen_options()), screen(settings), tr("Tarayıcı penceresinin açılacağı ekran.")),
        ("zoom", tr("Yakınlaştırma"), tuple((int(key), label) for key, label in ZOOMS), int(choice(settings, "web_zoom")), ""),
        ("scheme", tr("Açık / koyu görünüm"), SCHEMES, choice(settings, "web_color_scheme"), tr("Koyu görünümü destekleyen sitelerde geçerlidir.")),
        ("locale", tr("Site dili"), LOCALES, choice(settings, "web_locale"), ""))),
        (tr("Çalışma"), (
            ("keep", tr("Test bitince tarayıcı"), KEEP, flag(settings, "web_keep_open"), ""),
            ("one_tab", tr("Aynı sekmede devam et"), TABS, flag(settings, "web_one_tab"), ONE_TAB),
            ("background", tr("Görünürlük"), BACKGROUND, flag(settings, "run_background"), tr("Görsel arayan ve Windows programı kullanan adımlar için ekran gerekir.")),
            ("clean", tr("Oturum"), SESSION, flag(settings, "web_clean_session"), ""),
            ("pause", tr("Hız"), tuple((float(key), label) for key, label in PACES), float(choice(settings, "run_pace")), ""),
            ("wait", tr("Nesne için en çok bekle"), WAITS, 10, tr("Kendi süresi yazılı olmayan adımlarda, nesne bu süre boyunca aranır.")),
            ("on_failure", tr("Adım hata verince"), FAILURES, choice(settings, "run_failure"), ""),
            ("retry", tr("Test yarım kalırsa"), RETRIES, 0,
             tr("Nesne bulunamadığında veya tarayıcı kapandığında test baştan çalışır. Beklenen değer tutmadığında yeniden denenmez. Sipariş vermek gibi tekrarı sakıncalı testlerde açma.")))))


class RunFields(QWidget):
    changed = Signal()

    def __init__(self, settings, values, wide=False, project=None):
        super().__init__()
        self.wide, self.fields = wide, {}
        self.columns = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.columns.setContentsMargins(0, 0, 0, 0)
        self.columns.setSpacing(scaled(14))
        for title, entries in groups(settings):
            caption = heading(title)
            grid = QGridLayout()
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(8)
            grid.setColumnMinimumWidth(0, scaled(CAPTION))
            grid.setColumnStretch(1, 1)
            grid.addWidget(caption, 0, 0, 1, 2)
            for row, (key, label, options, usual, tip) in enumerate(entries, 1):
                if options is None:
                    field = self.fields[key] = AddressField(lambda: offered_addresses(project), label)
                    field.setPlaceholderText(tr("Boşsa testteki adres"))
                    field.setText(values.get(key, ""))
                    field.textChanged.connect(lambda *_: self.changed.emit())
                    self.place(grid, row, label, field, tip)
                    continue
                field = self.fields[key] = combo()
                field.addItem(tr("Genel: {}", {**dict(SIZES[:1]), **dict(CONNECTIONS), **dict(options)}.get(usual) or tr("Varsayılan")), None)
                for value, text in options:
                    field.addItem(text, value)
                if key in values:
                    found = next((index for index in range(1, field.count()) if field.itemData(index) == values[key]), None)
                    if found is None:
                        field.addItem(str(values[key]), values[key])
                        found = field.count() - 1
                    field.setCurrentIndex(found)
                field.setAccessibleName(label)
                self.place(grid, row, label, field, tip)
                field.currentIndexChanged.connect(lambda *_: self.changed.emit())
            self.columns.addLayout(grid, 1)
            self.columns.setAlignment(grid, Qt.AlignmentFlag.AlignTop)

    def place(self, grid, row, label, field, tip):
        name = QLabel(label)
        name.setBuddy(field)
        if tip:
            explain_with(field, tip)
            name.setToolTip(tip)
        grid.addWidget(name, row, 0)
        grid.addWidget(field, row, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange(self.width())

    def arrange(self, width):
        side = self.wide and width >= scaled(860)
        self.columns.setDirection(QBoxLayout.Direction.LeftToRight if side else QBoxLayout.Direction.TopToBottom)
        self.columns.setSpacing(scaled(32 if side else 14))

    def values(self):
        address = typed_address(self.fields["start"].text())
        return {**({"start": address} if address else {}),
                **{key: field.currentData() for key, field in self.fields.items() if key != "start" and field.currentIndex()}}


class RunSheet(Sheet):
    careful = True

    def __init__(self, parent, settings, name, values, details, project, advanced=False):
        super().__init__(parent, tr("Test ayarları"), 1020)
        self.details = details
        self.fields = RunFields(settings, values, wide=True, project=project)
        self.fields.arrange(min(self.wanted[0], parent.window().width() - 2 * SPACE) - 40)
        self.code = CodeEdit(format_json(details), "json")
        self.code.setAccessibleName(tr("Gelişmiş ayarlar"))
        self.error = text_label("")
        self.error.setProperty("error", True)
        self.error.hide()
        self.views = QStackedWidget()
        for note, *controls in ((tr("“{}” için seçtiklerin yalnızca bu teste uygulanır. Diğerleri Ayarlar’daki gibi kalır.", name), self.fields),
                                (tr("Testin adı, açıklaması, etiketleri (tags) ve değişkenleri (variables) burada JSON olarak durur."), self.code, self.error)):
            view = QWidget()
            column = QVBoxLayout(view)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(12)
            column.addWidget(muted(note))
            for control in controls:
                column.addWidget(control)
            self.views.addWidget(view)
        self.body.addWidget(self.views)
        save = button(tr("Kaydet"), self.accept, primary=True)
        save.setDefault(True)
        self.switch = button("", self.turn, quiet=True)
        self.switch.setAutoDefault(False)
        self.buttons(button(tr("Vazgeç"), self.reject), save, aside=self.switch)
        self.show_view(advanced)

    def show_view(self, advanced):
        self.views.setCurrentIndex(int(advanced))
        self.switch.setText(tr("Geri dön") if advanced else tr("Gelişmiş"))
        set_glyph(self.switch, "left" if advanced else "settings")
        self.setWindowTitle(tr("Gelişmiş ayarlar") if advanced else tr("Test ayarları"))
        self.title.setText(self.windowTitle())

    def turn(self):
        self.show_view(not self.views.currentIndex())

    def accept(self):
        try:
            details = json.loads(self.code.toPlainText())
            if not isinstance(details, dict) or not str(details.get("name") or "").strip():
                raise ValueError(tr("Test ayarlarında bir ad olmalı."))
        except ValueError as exc:
            problem = tr("{}. satır okunamadı. Virgülleri ve tırnakları kontrol et.", exc.lineno) if isinstance(exc, json.JSONDecodeError) else str(exc)
            self.error.setText(problem)
            self.error.show()
            self.show_view(True)
            return
        self.details = details
        super().accept()
