from PySide6.QtCore import Signal
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QLabel, QWidget

from app.browser.browser_session import FAILURES, PACES, SIZES, ZOOMS, choice, flag, size
from app.browser.browser_targets import browsers
from app.language import tr
from app.ui.components.placement import explain_with
from app.ui.components.sheet import Sheet, text_label
from app.ui.components.theme import scaled
from app.ui.components.widgets import button, combo, heading

CAPTION = scaled(178)
BACKGROUND = ((False, tr("Tarayıcıyı göster")), (True, tr("Arka planda, göstermeden")))
SESSION = ((True, tr("Temiz oturumla başla")), (False, tr("Girişleri ve çerezleri koru")))
WAITS = tuple((seconds, tr("{} saniye", seconds)) for seconds in (5, 10, 20, 30, 60))
RETRIES = ((0, tr("Yeniden deneme yok")), (1, tr("Bir kez daha dene")), (2, tr("İki kez daha dene")))


def groups(settings):
    return ((tr("Tarayıcı"), (
        ("browser", tr("Tarayıcı"), browsers(), settings.value("web_browser", "chrome"), ""),
        ("window", tr("Pencere"), SIZES[1:], size(settings), tr("Testin tarayıcı penceresi bu boyutta açılır.")),
        ("background", tr("Görünürlük"), BACKGROUND, flag(settings, "run_background"), tr("Görsel arayan ve Windows programı kullanan adımlar için ekran gerekir.")),
        ("zoom", tr("Yakınlaştırma"), tuple((int(key), label) for key, label in ZOOMS), int(choice(settings, "web_zoom")), ""),
        ("clean", tr("Oturum"), SESSION, flag(settings, "web_clean_session"), ""))),
        (tr("Çalışma"), (
            ("pause", tr("Hız"), tuple((float(key), label) for key, label in PACES), float(choice(settings, "run_pace")), ""),
            ("wait", tr("Nesne için en çok bekle"), WAITS, 10, tr("Kendi süresi yazılı olmayan adımlarda, nesne bu süre boyunca aranır.")),
            ("on_failure", tr("Adım hata verince"), FAILURES, choice(settings, "run_failure"), ""),
            ("retry", tr("Test yarım kalırsa"), RETRIES, 0,
             tr("Nesne bulunamadığında veya tarayıcı kapandığında test baştan çalışır. Beklenen değer tutmadığında yeniden denenmez. Sipariş vermek gibi tekrarı sakıncalı testlerde açma.")))))


class RunFields(QWidget):
    changed = Signal()

    def __init__(self, settings, values, wide=False):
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
            grid.setColumnMinimumWidth(0, CAPTION)
            grid.setColumnStretch(1, 1)
            grid.addWidget(caption, 0, 0, 1, 2)
            for row, (key, label, options, usual, tip) in enumerate(entries, 1):
                field = self.fields[key] = combo()
                named = dict(options).get(usual)
                field.addItem(tr("Genel ayar ({})", named) if named else tr("Genel ayar"), None)
                for value, text in options:
                    field.addItem(text, value)
                if key in values:
                    found = next((index for index in range(1, field.count()) if field.itemData(index) == values[key]), None)
                    if found is None:
                        field.addItem(str(values[key]), values[key])
                        found = field.count() - 1
                    field.setCurrentIndex(found)
                field.setAccessibleName(label)
                name = QLabel(label)
                name.setBuddy(field)
                if tip:
                    explain_with(field, tip)
                    name.setToolTip(tip)
                grid.addWidget(name, row, 0)
                grid.addWidget(field, row, 1)
                field.currentIndexChanged.connect(lambda *_: self.changed.emit())
            self.columns.addLayout(grid, 1)
            self.columns.setAlignment(grid, Qt.AlignmentFlag.AlignTop)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        side = self.wide and self.width() >= scaled(940)
        self.columns.setDirection(QBoxLayout.Direction.LeftToRight if side else QBoxLayout.Direction.TopToBottom)
        self.columns.setSpacing(scaled(32 if side else 14))

    def values(self):
        return {key: field.currentData() for key, field in self.fields.items() if field.currentIndex()}


class RunSheet(Sheet):
    def __init__(self, parent, settings, name, values, advanced):
        super().__init__(parent, tr("Test ayarları"), 580)
        note = text_label(tr("“{}” için seçtiklerin yalnızca bu teste uygulanır. Diğerleri Ayarlar’daki gibi kalır.", name))
        note.setProperty("muted", True)
        self.body.addWidget(note)
        self.fields = RunFields(settings, values)
        self.body.addWidget(self.fields)
        save = button(tr("Kaydet"), self.accept, primary=True)
        save.setDefault(True)
        self.buttons(button(tr("Vazgeç"), self.reject), save, aside=button(tr("Gelişmiş"), lambda: (self.reject(), advanced()), quiet=True))
