from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QFontInfo
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QTabWidget, QVBoxLayout, QWidget

from app import browser_session
from app.browser_targets import browsers
from app.language import language, tr
from .object_panel import line, scroll_area
from .theme import font_choices
from .widgets import ask, button, combo, heading, muted, set_flag

LANGUAGES = (("tr", "Türkçe"), ("en", "English"))
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
UNAVAILABLE = tr("Yerel oturuma bağlanırken uygulanmaz; o tarayıcının kendi ayarı geçerlidir.")


def browser_session_options(studio, kind):
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    downloads = studio.project.root / "downloads" if studio.project else QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DownloadLocation)
    return browser_session.session(studio.settings, kind, location, downloads)


class StudioPreferences(QDialog):
    def __init__(self, studio, section=""):
        super().__init__(studio)
        self.studio = studio
        self.settings = studio.settings
        self.sections, self.flags, self.choices, self.local = {}, {}, {}, []
        self.setWindowTitle(tr("Ayarlar"))
        self.setMinimumSize(420, 300)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 6, 0, 0)
        outer.setSpacing(0)
        self.tabs = QTabWidget()
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.setAccessibleName(tr("Ayar sekmeleri"))
        outer.addWidget(self.tabs, 1)
        self.general_page()
        self.browser_page()
        self.scan_page()
        self.prompt_page()
        self.connection_page()
        for page in self.sections.values():
            page.layout().addStretch()
        outer.addWidget(line())
        footer = QHBoxLayout()
        footer.setContentsMargins(16, 10, 16, 10)
        footer.setSpacing(8)
        self.feedback = muted("" if self.browser.count() else tr("Kurulu bir Chrome veya Edge bulunamadı. Birini kurup Ayarlar’ı yeniden aç."))
        self.feedback.setWordWrap(True)
        footer.addWidget(self.feedback, 1)
        footer.addWidget(button(tr("Vazgeç"), self.reject))
        apply = button(tr("Ayarları kaydet"), self.save, primary=True)
        apply.setDefault(True)
        footer.addWidget(apply)
        outer.addLayout(footer)
        self.endpoint.textChanged.connect(self.session_changed)
        self.session_changed()
        self.resize(min(560, studio.width() - 80), min(400, studio.height() - 100))
        if section:
            self.show_section(section)

    def show_section(self, name):
        self.tabs.setCurrentIndex(list(self.sections).index(name))

    def section(self, name):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(18, 14, 18, 14)
        column.setSpacing(8)
        self.tabs.addTab(scroll_area(page), name)
        self.sections[name] = page
        return column

    @staticmethod
    def part(column, name):
        if column.count():
            column.addSpacing(8)
        column.addWidget(heading(name))

    @staticmethod
    def row(column, label, field):
        row = QHBoxLayout()
        row.setSpacing(16)
        caption = QLabel(label)
        caption.setBuddy(field)
        field.setAccessibleName(label)
        field.setMinimumWidth(150)
        row.addWidget(caption, 1)
        row.addWidget(field, 1)
        column.addLayout(row)
        return field

    def flag(self, column, key, label, tip=""):
        control = QCheckBox(label)
        control.setChecked(browser_session.flag(self.settings, key))
        control.setToolTip(tip)
        column.addWidget(control)
        self.flags[key] = control
        return control

    def select(self, column, label, options, value):
        field = combo()
        for key, text in options:
            field.addItem(text, key)
        field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        field.setCurrentIndex(max(0, field.findData(value)))
        return self.row(column, label, field)

    def choice(self, column, key, label):
        options = browser_session.CHOICES[key][0]
        self.choices[key] = self.select(column, label, options, browser_session.choice(self.settings, key))
        return self.choices[key]

    def local_note(self, column, *fields):
        note = muted(UNAVAILABLE)
        note.setWordWrap(True)
        column.addWidget(note)
        self.local.append((note, fields))

    def general_page(self):
        column = self.section(tr("Genel"))
        self.language = self.select(column, tr("Dil"), LANGUAGES, self.settings.value("language", "tr"))
        self.language.setObjectName("language")
        self.font_choice = self.select(column, tr("Yazı tipi"), font_choices(), self.settings.value("ui_font", "") or QFontInfo(self.font()).family())
        self.font_choice.setObjectName("fontChoice")
        self.font_choice.setToolTip(tr("Seçtiğin yazı tipi hemen görünür. Vazgeçersen eskisine döner."))
        self.font_choice.currentIndexChanged.connect(lambda: self.studio.apply_theme(self.font_choice.currentData()))
        self.autosave = QCheckBox(tr("Test ve belge değişikliklerini otomatik kaydet"))
        self.autosave.setChecked(self.settings.value("autosave", True, type=bool))
        column.addWidget(self.autosave)

    def browser_page(self):
        column = self.section(tr("Tarayıcı"))
        self.browser = self.select(column, tr("Testlerin açılacağı tarayıcı"), browsers(), self.settings.value("web_browser", "chrome"))
        clean = self.flag(column, "web_clean_session", tr("Her çalıştırmada temiz oturumla başla"),
                          tr("Kapalıyken çerezler ve girişler bu bilgisayarda saklanır. Testlerin oturumu tarama oturumundan ayrıdır."))
        self.local_note(column, self.browser, clean)

        self.part(column, tr("Açılış sayfası"))
        self.startup = self.row(column, tr("Web adresi"), QLineEdit(self.settings.value("web_startup", "")))
        self.startup.setPlaceholderText("https://")
        self.flag(column, "web_open_on_project", tr("Proje açılınca bu sayfayı da aç"))

        self.part(column, tr("Ekran"))
        saved = browser_session.screen(self.settings)
        options = [("", tr("Windows varsayılanı")), *browser_session.screen_options()]
        if saved not in dict(options):
            options.append((saved, tr("Kayıtlı ekran (şu an bağlı değil)")))
        self.screen_choice = self.select(column, tr("Tarayıcının açılacağı ekran"), options, saved)
        self.size_choice = self.select(column, tr("Pencere boyutu"), browser_session.SIZES, browser_session.size(self.settings))
        self.local_note(column, self.screen_choice, self.size_choice)

    def scan_page(self):
        column = self.section(tr("Tarama"))
        self.choice(column, "web_scan_area", tr("Taranacak bölüm"))
        self.flag(column, "web_scan_dialogs", tr("Site içi pencereleri tara"))
        self.flag(column, "web_scan_frames", tr("Gömülü sayfaları (iframe) tara"))
        self.flag(column, "web_scan_hidden", tr("Gizli nesneleri de listele"))
        self.flag(column, "web_scan_details", tr("Metinleri ve görselleri de listele"))

    def prompt_page(self):
        column = self.section(tr("İstemler"))
        self.choice(column, "web_dialogs", tr("Uyarı ve onay kutuları")).setToolTip(
            tr("“Bana sor” seçiliyken kutuyu tarayıcıda sen yanıtlarsın; adım süresi dolana kadar beklenir."))
        permissions = self.choice(column, "web_permissions", tr("Konum ve bildirim izinleri"))
        downloads = self.choice(column, "web_downloads", tr("Dosya indirme"))
        quiet = self.flag(column, "web_quiet_prompts", tr("Çeviri ve parola kaydetme istemlerini kapat"))
        self.local_note(column, permissions, downloads, quiet)
        self.flag(column, "web_decline_cookie_notices", tr("Çerez panellerinde isteğe bağlı çerezleri reddet"))
        note = muted(tr("Tarayıcı gizli çalışırken “Bana sor” yerine Vazgeç ve Reddet uygulanır, indirilen dosya proje klasörüne kaydedilir."))
        note.setWordWrap(True)
        column.addWidget(note)
        self.asking = note
        for field in (self.choices["web_dialogs"], permissions, downloads):
            field.currentIndexChanged.connect(self.asking_changed)
        self.asking_changed()

    def connection_page(self):
        column = self.section(tr("Bağlantı", context="ayar"))
        self.endpoint = self.row(column, tr("Yerel tarayıcı oturumu (CDP)"), QLineEdit(self.settings.value("web_endpoint", "")))
        self.endpoint.setPlaceholderText("http://127.0.0.1:9222")
        note = muted(tr("Hata ayıklama bağlantısı açık bir Chrome veya Edge’e bağlanır. Boş bırakırsan yeni tarayıcı açılır."))
        note.setWordWrap(True)
        column.addWidget(note)

    def asking_changed(self):
        self.asking.setVisible(any(self.choices[key].currentData() == "ask" for key in ("web_dialogs", "web_permissions", "web_downloads")))

    def session_changed(self):
        attached = bool(self.endpoint.text().strip())
        for note, fields in self.local:
            note.setVisible(attached)
            for field in fields:
                field.setEnabled(not attached)

    def refuse(self, section, field, text):
        self.show_section(section)
        self.feedback.setText(text)
        set_flag(self.feedback, "muted", False)
        set_flag(self.feedback, "error", True)
        set_flag(field, "invalid", True)
        field.setFocus()

    def reject(self):
        self.studio.apply_theme()
        super().reject()

    def save(self):
        for field in (self.startup, self.endpoint):
            set_flag(field, "invalid", False)
        raw = self.startup.text().strip()
        url = QUrl.fromUserInput(raw) if raw else QUrl()
        if raw and (not url.isValid() or url.scheme() not in {"http", "https", "file", "about"}):
            self.refuse(tr("Tarayıcı"), self.startup, tr("Web adresi geçersiz. https:// ile başlayan bir adres veya yerel bir HTML dosyası yaz."))
            return
        if not raw and self.flags["web_open_on_project"].isChecked():
            self.refuse(tr("Tarayıcı"), self.startup, tr("Proje açılınca açılacak sayfanın adresini yaz."))
            return
        endpoint = self.endpoint.text().strip()
        address = QUrl(endpoint)
        if endpoint and (address.scheme() not in {"http", "https", "ws", "wss"} or address.host() not in LOCAL_HOSTS):
            self.refuse(tr("Bağlantı", context="ayar"), self.endpoint, tr("Yalnızca bu bilgisayardaki bir oturuma bağlanılabilir. http://127.0.0.1:9222 gibi bir adres yaz."))
            return
        values = {"web_startup": url.toString(), "web_endpoint": endpoint, "web_screen": self.screen_choice.currentData(),
                  "web_size": self.size_choice.currentData(), "autosave": self.autosave.isChecked(),
                  "language": self.language.currentData(), "ui_font": self.font_choice.currentData(), **{key: field.isChecked() for key, field in self.flags.items()},
                  **{key: field.currentData() for key, field in self.choices.items()}}
        if self.browser.currentData():
            values["web_browser"] = self.browser.currentData()
        for key, value in values.items():
            self.settings.setValue(key, value)
        relaunch = values["language"] != language() and self.ask_relaunch()
        inspector = self.studio.inspector
        inspector.apply_browser_preferences(update_url=True)
        self.studio.message(tr("Ayarlar kaydedildi. Tarayıcı ayarları bir sonraki açılışta uygulanır.") if inspector.connected
                            else tr("Ayarlar kaydedildi."))
        self.accept()
        if relaunch:
            self.studio.relaunch()

    def ask_relaunch(self):
        return ask(self, tr("Dili değiştir"), tr("Dil değişikliği, Xtudio yeniden açılınca görünür."),
                   tr("Şimdi yeniden aç"), tr("Sonra"))
