from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget

from app import browser_session
from app.browser_targets import browsers
from .object_panel import line, scroll_area
from .theme import DEFAULT_FONT_SIZE, SCALES, scaled
from .widgets import button, combo, heading, muted, set_flag

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
UNAVAILABLE = "Yerel oturuma bağlanırken uygulanmaz; o tarayıcının kendi ayarı geçerlidir."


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
        self.setWindowTitle("Ayarlar")
        self.setMinimumSize(scaled(660), 360)
        area = (studio.screen() or QApplication.primaryScreen()).availableGeometry()
        self.resize(min(scaled(960), area.width() - 40), min(scaled(860), area.height() - 80))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        self.area = scroll_area(content)
        outer.addWidget(self.area, 1)
        self.browser_sections()
        self.prompt_section()
        self.studio_sections()
        self.body.addStretch()
        outer.addWidget(line())
        footer = QHBoxLayout()
        footer.setContentsMargins(28, 12, 28, 12)
        footer.setSpacing(12)
        self.feedback = muted("" if self.browser.count() else "Kurulu bir Chrome veya Edge bulunamadı. Birini kurup Ayarlar’ı yeniden aç.")
        self.feedback.setWordWrap(True)
        footer.addWidget(self.feedback, 1)
        footer.addWidget(button("Vazgeç", self.reject))
        apply = button("Ayarları kaydet", self.save, primary=True)
        apply.setDefault(True)
        footer.addWidget(apply)
        outer.addLayout(footer)
        self.endpoint.textChanged.connect(self.session_changed)
        self.session_changed()
        if section:
            self.layout().activate()
            self.area.verticalScrollBar().setValue(self.sections[section].y())

    def section(self, name):
        if self.sections:
            self.body.addWidget(line())
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(28, 20, 28, 20)
        row.setSpacing(16)
        title = heading(name)
        title.setFixedWidth(scaled(180))
        row.addWidget(title, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(8)
        row.addLayout(column, 1)
        self.body.addWidget(page)
        self.sections[name] = page
        return column

    @staticmethod
    def row(column, label, field):
        row = QHBoxLayout()
        row.setSpacing(16)
        caption = QLabel(label)
        caption.setBuddy(field)
        field.setAccessibleName(label)
        field.setMinimumWidth(scaled(180))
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

    def browser_sections(self):
        column = self.section("Tarayıcı")
        self.browser = self.select(column, "Testlerin açılacağı tarayıcı", browsers(), self.settings.value("web_browser", "chrome"))
        clean = self.flag(column, "web_clean_session", "Her çalıştırmada temiz oturumla başla",
                          "Kapalıyken çerezler ve girişler bu bilgisayarda saklanır. Testlerin oturumu tarama oturumundan ayrıdır.")
        self.local_note(column, self.browser, clean)

        column = self.section("Açılış sayfası")
        self.startup = self.row(column, "Web adresi", QLineEdit(self.settings.value("web_startup", "")))
        self.startup.setPlaceholderText("https://")
        self.flag(column, "web_open_on_project", "Proje açılınca bu sayfayı da aç")

        column = self.section("Ekran")
        saved = browser_session.screen(self.settings)
        options = [("", "Windows varsayılanı"), *browser_session.screen_options()]
        if saved not in dict(options):
            options.append((saved, "Kayıtlı ekran (şu an bağlı değil)"))
        self.screen_choice = self.select(column, "Tarayıcının açılacağı ekran", options, saved)
        self.size_choice = self.select(column, "Pencere boyutu", browser_session.SIZES, browser_session.size(self.settings))
        self.local_note(column, self.screen_choice, self.size_choice)

        column = self.section("Tarama kapsamı")
        self.choice(column, "web_scan_area", "Taranacak bölüm")
        self.flag(column, "web_scan_dialogs", "Site içi pencereleri tara")
        self.flag(column, "web_scan_frames", "Gömülü sayfaları (iframe) tara")
        self.flag(column, "web_scan_hidden", "Gizli nesneleri de listele")
        self.flag(column, "web_scan_details", "Metinleri ve görselleri de listele")

    def prompt_section(self):
        column = self.section("Açılır istemler")
        self.choice(column, "web_dialogs", "Uyarı ve onay kutuları").setToolTip(
            "“Bana sor” seçiliyken kutuyu tarayıcıda sen yanıtlarsın; adım süresi dolana kadar beklenir.")
        permissions = self.choice(column, "web_permissions", "Konum ve bildirim izinleri")
        downloads = self.choice(column, "web_downloads", "Dosya indirme")
        quiet = self.flag(column, "web_quiet_prompts", "Çeviri ve parola kaydetme istemlerini kapat")
        self.local_note(column, permissions, downloads, quiet)
        self.flag(column, "web_decline_cookie_notices", "Çerez panellerinde isteğe bağlı çerezleri reddet")
        note = muted("Tarayıcı gizli çalışırken “Bana sor” yerine Vazgeç ve Reddet uygulanır, indirilen dosya proje klasörüne kaydedilir.")
        note.setWordWrap(True)
        column.addWidget(note)
        self.asking = note
        for field in (self.choices["web_dialogs"], permissions, downloads):
            field.currentIndexChanged.connect(self.asking_changed)
        self.asking_changed()

    def studio_sections(self):
        column = self.section("Görünüm")
        self.theme = self.select(column, "Tema", (("Dark", "Koyu"), ("Light", "Açık")), self.settings.value("theme", "Dark"))
        self.theme.setObjectName("themeChoice")
        self.weight = self.select(column, "Yazı ağırlığı", ((False, "Normal"), (True, "Orta")),
                                  self.settings.value("ui_font_medium", False, type=bool))
        self.weight.setObjectName("fontWeight")
        self.font_size = QSpinBox()
        self.font_size.setObjectName("fontSize")
        self.font_size.setRange(10, 19)
        self.font_size.setSuffix(" px")
        self.font_size.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.font_size.setValue(self.settings.value("ui_font_size", DEFAULT_FONT_SIZE, type=int))
        self.row(column, "Yazı boyutu", self.font_size)
        saved = self.settings.value("ui_scale", 100, type=int)
        self.scale = self.select(column, "Arayüz ölçeği", [(value, f"%{value}") for value in SCALES], saved if saved in SCALES else 100)
        self.scale.setObjectName("interfaceScale")
        column.addWidget(button("Varsayılana dön", self.reset_appearance), 0, Qt.AlignmentFlag.AlignLeft)

        column = self.section("Proje")
        self.autosave = QCheckBox("Test ve belge değişikliklerini otomatik kaydet")
        self.autosave.setChecked(self.settings.value("autosave", True, type=bool))
        column.addWidget(self.autosave)

        column = self.section("Gelişmiş")
        self.more = button("Göster", self.toggle_advanced, quiet=True, glyph="expand")
        self.more.setAccessibleName("Gelişmiş ayarları göster")
        column.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)
        self.advanced = QWidget()
        body = QVBoxLayout(self.advanced)
        body.setContentsMargins(0, 0, 0, 0)
        self.endpoint = self.row(body, "Yerel tarayıcı oturumu (CDP)", QLineEdit(self.settings.value("web_endpoint", "")))
        self.endpoint.setPlaceholderText("http://127.0.0.1:9222")
        note = muted("Hata ayıklama bağlantısı açık bir Chrome veya Edge’e bağlanır. Boş bırakırsan yeni tarayıcı açılır.")
        note.setWordWrap(True)
        body.addWidget(note)
        column.addWidget(self.advanced)
        self.advanced.setVisible(bool(self.endpoint.text()))
        self.more.setVisible(not self.endpoint.text())

    def toggle_advanced(self):
        self.advanced.show()
        self.more.hide()
        self.endpoint.setFocus()

    def asking_changed(self):
        self.asking.setVisible(any(self.choices[key].currentData() == "ask" for key in ("web_dialogs", "web_permissions", "web_downloads")))

    def session_changed(self):
        attached = bool(self.endpoint.text().strip())
        for note, fields in self.local:
            note.setVisible(attached)
            for field in fields:
                field.setEnabled(not attached)

    def reset_appearance(self):
        self.theme.setCurrentIndex(0)
        self.weight.setCurrentIndex(0)
        self.font_size.setValue(DEFAULT_FONT_SIZE)
        self.scale.setCurrentIndex(self.scale.findData(100))

    def refuse(self, field, text):
        self.feedback.setText(text)
        set_flag(self.feedback, "muted", False)
        set_flag(self.feedback, "error", True)
        set_flag(field, "invalid", True)
        field.setFocus()
        QTimer.singleShot(0, field, lambda: self.area.ensureWidgetVisible(field))

    def save(self):
        for field in (self.startup, self.endpoint):
            set_flag(field, "invalid", False)
        raw = self.startup.text().strip()
        url = QUrl.fromUserInput(raw) if raw else QUrl()
        if raw and (not url.isValid() or url.scheme() not in {"http", "https", "file", "about"}):
            self.refuse(self.startup, "Web adresi geçersiz. https:// ile başlayan bir adres veya yerel bir HTML dosyası yaz.")
            return
        if not raw and self.flags["web_open_on_project"].isChecked():
            self.refuse(self.startup, "Proje açılınca açılacak sayfanın adresini yaz.")
            return
        endpoint = self.endpoint.text().strip()
        address = QUrl(endpoint)
        if endpoint and (address.scheme() not in {"http", "https", "ws", "wss"} or address.host() not in LOCAL_HOSTS):
            self.toggle_advanced()
            self.refuse(self.endpoint, "Yalnızca bu bilgisayardaki bir oturuma bağlanılabilir. http://127.0.0.1:9222 gibi bir adres yaz.")
            return
        values = {"web_startup": url.toString(), "web_endpoint": endpoint, "web_screen": self.screen_choice.currentData(),
                  "web_size": self.size_choice.currentData(), "autosave": self.autosave.isChecked(),
                  "ui_font_medium": self.weight.currentData(), "ui_font_size": self.font_size.value(),
                  "ui_scale": self.scale.currentData(), **{key: field.isChecked() for key, field in self.flags.items()},
                  **{key: field.currentData() for key, field in self.choices.items()}}
        if self.browser.currentData():
            values["web_browser"] = self.browser.currentData()
        for key, value in values.items():
            self.settings.setValue(key, value)
        inspector = self.studio.inspector
        inspector.apply_browser_preferences(update_url=True)
        self.studio.apply_theme(self.theme.currentData())
        self.studio.message("Ayarlar kaydedildi. Tarayıcı ayarları bir sonraki açılışta uygulanır." if inspector.connected
                            else "Ayarlar kaydedildi.")
        self.accept()
