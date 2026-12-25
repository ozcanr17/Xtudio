"""Studio preferences in one dialog."""
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from app.browser_targets import browsers, right_monitor_bounds
from .theme import DEFAULT_FONT_SIZE, SCALES
from .widgets import button, combo, heading, muted

AMAZON = "https://www.amazon.com.tr/"


class StudioPreferences(QDialog):
    def __init__(self, studio, section=0):
        super().__init__(studio)
        self.studio = studio
        self.settings = studio.settings
        self.setWindowTitle("Ayarlar")
        self.resize(590, 364)
        layout = QVBoxLayout(self)
        layout.addWidget(heading("Ayarlar"))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        form = self.form_tab("Tarayıcı")
        self.browser = combo()
        options = browsers()
        for key, label in options:
            self.browser.addItem(label, key)
        index = self.browser.findData(self.settings.value("web_browser", "chrome"))
        self.browser.setCurrentIndex(max(0, index))
        form.addRow("Kurulu tarayıcı", self.browser)
        self.startup = QLineEdit(self.settings.value("web_startup", ""))
        self.startup.setPlaceholderText("Örneğin https://www.amazon.com.tr/")
        address = QHBoxLayout()
        address.addWidget(self.startup, 1)
        address.addWidget(button("Amazon Türkiye", lambda: self.startup.setText(AMAZON)))
        form.addRow("Açılış sayfası", address)
        self.screen = combo(["Windows varsayılanı", "Sağ ekran"])
        self.screen.setCurrentIndex(int(self.settings.value("web_right_monitor", False, type=bool)))
        form.addRow("Tarayıcı ekranı", self.screen)
        self.maximized = QCheckBox("Pencereyi büyüt")
        self.maximized.setChecked(self.settings.value("web_maximized", False, type=bool))
        form.addRow(self.maximized)
        self.endpoint = QLineEdit(self.settings.value("web_endpoint", ""))
        self.endpoint.setPlaceholderText("İsteğe bağlı, ör. http://127.0.0.1:9222")
        form.addRow("Yerel oturuma bağlan", self.endpoint)
        self.quiet = QCheckBox("Çeviri, parola kaydetme ve bildirim istemlerini kapat")
        self.quiet.setChecked(self.settings.value("web_quiet_prompts", True, type=bool))
        self.quiet.setToolTip("Studio’nun açtığı geçici tarayıcı profillerinde uygulanır.")
        form.addRow(self.quiet)
        self.cookies = QCheckBox("Desteklenen çerez panellerinde isteğe bağlı çerezleri reddet")
        self.cookies.setChecked(self.settings.value("web_decline_cookie_notices", True, type=bool))
        form.addRow(self.cookies)

        form = self.form_tab("Tarama")
        self.details = combo(["Etkileşimli nesneler", "Etkileşimli nesneler, metinler ve görseller"])
        self.details.setCurrentIndex(int(self.settings.value("web_scan_details", False, type=bool)))
        form.addRow("Bulunacak nesneler", self.details)
        note = muted("Tara açık sayfayı inceler. Canlı Tarama sayfada gezinirken kataloğu günceller.")
        note.setWordWrap(True)
        form.addRow(note)

        form = self.form_tab("Görünüm")
        self.theme = combo(["Koyu", "Açık"])
        self.theme.setObjectName("themeChoice")
        self.theme.setCurrentIndex(int(self.settings.value("theme", "Dark") == "Light"))
        form.addRow("Tema", self.theme)
        form.addRow("Yazı tipi", QLabel(QApplication.font().family()))
        self.weight = combo(["Normal", "Orta"])
        self.weight.setObjectName("fontWeight")
        self.weight.setCurrentIndex(int(self.settings.value("ui_font_medium", False, type=bool)))
        form.addRow("Yazı ağırlığı", self.weight)
        self.font_size = QSpinBox()
        self.font_size.setObjectName("fontSize")
        self.font_size.setRange(10, 19)
        self.font_size.setSuffix(" px")
        self.font_size.setValue(self.settings.value("ui_font_size", DEFAULT_FONT_SIZE, type=int))
        form.addRow("Yazı boyutu", self.font_size)
        self.scale = combo()
        self.scale.setObjectName("interfaceScale")
        for value in SCALES:
            self.scale.addItem(f"%{value}", value)
        index = self.scale.findData(self.settings.value("ui_scale", 100, type=int))
        self.scale.setCurrentIndex(index if index >= 0 else self.scale.findData(100))
        form.addRow("Arayüz ölçeği", self.scale)
        form.addRow(button("Varsayılana dön", self.reset_appearance))

        form = self.form_tab("Proje")
        self.autosave = QCheckBox("Test ve belge değişikliklerini otomatik kaydet")
        self.autosave.setChecked(self.settings.value("autosave", True, type=bool))
        form.addRow(self.autosave)
        self.tabs.setCurrentIndex(section)
        self.feedback = muted("" if options else "Sistemde desteklenen bir Chrome veya Edge kurulumu bulunamadı.")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("Vazgeç", self.reject))
        apply = button("Uygula", self.save, primary=True)
        apply.setDefault(True)
        actions.addWidget(apply)
        layout.addLayout(actions)

    def form_tab(self, name):
        page = QWidget()
        form = QFormLayout(page)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.tabs.addTab(page, name)
        return form

    def reset_appearance(self):
        self.theme.setCurrentIndex(0)
        self.weight.setCurrentIndex(0)
        self.font_size.setValue(DEFAULT_FONT_SIZE)
        self.scale.setCurrentIndex(self.scale.findData(100))

    def save(self):
        raw = self.startup.text().strip()
        url = QUrl.fromUserInput(raw) if raw else QUrl()
        if raw and (not url.isValid() or url.scheme() not in {"http", "https", "file", "about"}):
            self.tabs.setCurrentIndex(0)
            self.feedback.setText("Geçerli bir web adresi veya yerel HTML dosyası girin.")
            return
        endpoint = self.endpoint.text().strip()
        if endpoint:
            address = QUrl(endpoint)
            if address.scheme() not in {"http", "https", "ws", "wss"} or address.host() not in {"localhost", "127.0.0.1", "::1"}:
                self.tabs.setCurrentIndex(0)
                self.feedback.setText("CDP adresi yerel bir tarayıcı oturumunu göstermelidir.")
                return
        if self.screen.currentIndex() and right_monitor_bounds() is None:
            self.tabs.setCurrentIndex(0)
            self.feedback.setText("Sağda kullanılabilir bir ekran yok. Windows varsayılanını seçin.")
            return
        if self.browser.currentData():
            self.settings.setValue("web_browser", self.browser.currentData())
        self.settings.setValue("web_startup", url.toString())
        self.settings.setValue("web_right_monitor", bool(self.screen.currentIndex()))
        self.settings.setValue("web_maximized", self.maximized.isChecked())
        self.settings.setValue("web_endpoint", endpoint)
        self.settings.setValue("web_quiet_prompts", self.quiet.isChecked())
        self.settings.setValue("web_decline_cookie_notices", self.cookies.isChecked())
        self.settings.setValue("web_scan_details", bool(self.details.currentIndex()))
        self.settings.setValue("autosave", self.autosave.isChecked())
        self.settings.setValue("ui_font_medium", bool(self.weight.currentIndex()))
        self.settings.setValue("ui_font_size", self.font_size.value())
        self.settings.setValue("ui_scale", self.scale.currentData())
        self.studio.inspector.apply_browser_preferences(update_url=True)
        self.studio.apply_theme("Light" if self.theme.currentIndex() else "Dark")
        self.accept()
