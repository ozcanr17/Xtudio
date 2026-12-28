import threading

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QFontInfo, QGuiApplication
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from app.browser import browser_session
from app.browser.browser_targets import browsers
from app.language import language, tr
from app.ui.objects.object_panel import line, scroll_area
from app.ui.components.passwords import SAFE, PasswordList
from app.ui.components.placement import explain_with
from app.ui.components.side_page import SidePage
from app.ui.steps.operation_form import swatch_icon
from automation import browser_host
from automation.highlight import COLORS as HIGHLIGHT
from app.ui.components.sheet import ask
from app.ui.components.theme import FONT_SIZE, FONT_SIZES, font_choices, font_size, scaled
from app.ui.components.widgets import button, combo, heading, muted, set_flag

LANGUAGES = (("tr", "Türkçe"), ("en", "English"))
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
UNAVAILABLE = tr("Açık tarayıcında çalışırken tarayıcının kendi ayarı geçerli olur.")


def browser_session_options(studio, kind):
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    downloads = studio.project.root / "downloads" if studio.project else QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DownloadLocation)
    return browser_session.session(studio.settings, kind, location, downloads)


class StudioPreferences(SidePage):
    def __init__(self, studio, section=""):
        super().__init__(tr("Ayarlar"), tr("Ayarları kapat"), tr("Ayar bölümleri"))
        self.studio = studio
        self.settings = studio.settings
        self.sections, self.flags, self.choices, self.local = {}, {}, {}, []
        self.views = QStackedWidget()
        self.content.addWidget(self.views, 1)
        self.general_page()
        self.browser_page()
        self.run_page()
        self.scan_page()
        self.prompt_page()
        self.password_page()
        for page in self.sections.values():
            page.layout().addStretch()
        self.list.currentRowChanged.connect(self.views.setCurrentIndex)
        self.list.setCurrentRow(0)
        self.content.addWidget(line())
        footer = QHBoxLayout()
        footer.setContentsMargins(30, 12, 30, 12)
        footer.setSpacing(8)
        self.feedback = muted("" if self.browser.count() else tr("Kurulu bir Chrome veya Edge bulunamadı. Birini kurup Ayarlar’ı yeniden aç."))
        self.feedback.setWordWrap(True)
        footer.addWidget(self.feedback, 1)
        self.cancel_btn = button(tr("Vazgeç"), self.give_up)
        self.save_btn = button(tr("Ayarları kaydet"), self.save, primary=True, glyph="check")
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.save_btn)
        self.content.addLayout(footer)
        self.connection.currentIndexChanged.connect(self.session_changed)
        self.session_changed()
        self.kept = self.values()
        if section:
            self.show_section(section)

    @property
    def dirty(self):
        return self.values() != self.kept

    def give_up(self, *_):
        self.kept = self.values()
        self.leave()

    def show_section(self, name):
        self.list.setCurrentRow(list(self.sections).index(name))

    def section(self, glyph, name):
        page, body = QWidget(), QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(30, 22, 30, 22)
        body.setMaximumWidth(scaled(680))
        outer.addWidget(body, 10)
        outer.addStretch(1)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        title = QLabel(name)
        title.setProperty("hero", True)
        column.addWidget(title)
        self.views.addWidget(scroll_area(page))
        self.sections[name] = body
        self.add_choice(glyph, name, name)
        return column

    @staticmethod
    def part(column, name):
        column.addSpacing(10)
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
        explain_with(control, tip)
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
        column = self.section("settings", tr("Genel"))
        self.language = self.select(column, tr("Dil"), LANGUAGES, self.settings.value("language", "tr"))
        self.language.setObjectName("language")
        self.font_choice = self.select(column, tr("Yazı tipi"), font_choices(), self.settings.value("ui_font", "") or QFontInfo(self.font()).family())
        self.font_choice.setObjectName("fontChoice")
        self.font_choice.setToolTip(tr("Yeni yazı tipi, Ayarları kaydet düğmesine basınca uygulanır."))
        sizes = [(size, tr("{} (normal)", size) if size == FONT_SIZE else str(size)) for size in FONT_SIZES]
        self.size_of_text = self.select(column, tr("Yazı boyutu"), sizes, font_size())
        self.size_of_text.setToolTip(tr("Yeni boyut, Xtudio yeniden açılınca görünür."))
        self.choice(column, "start_with", tr("Xtudio nasıl açılsın?"))
        self.flag(column, "show_code", tr("Testlerde kod görünümünü göster"), tr("Test ekranının üstüne Adımlar ve Kod düğmeleri gelir."))
        self.flag(column, "run_card", tr("Test koşarken ne yapıldığını ekranda göster"),
                  tr("Ekranın altında küçük bir bildirim çıkar. Tıklamalar içinden geçer, testi etkilemez. Ekran görüntüsünde ve videoda görünmez."))
        self.autosave = QCheckBox(tr("Test ve belge değişikliklerini otomatik kaydet"))
        self.autosave.setChecked(self.settings.value("autosave", True, type=bool))
        column.addWidget(self.autosave)

    def browser_page(self):
        column = self.section("browser", tr("Tarayıcı"))
        self.browser = self.select(column, tr("Testlerin açılacağı tarayıcı"), browsers(), self.settings.value("web_browser", "chrome"))
        self.connection_part(column)
        self.flag(column, "web_one_tab", tr("Hep aynı sekmede devam et"), browser_session.ONE_TAB)
        self.part(column, tr("Oturum"))
        clean = self.flag(column, "web_clean_session", tr("Her çalıştırmada temiz oturumla başla"),
                          tr("Kapalıyken çerezler ve girişler bu bilgisayarda saklanır. Testlerin oturumu tarama oturumundan ayrıdır."))
        keep = self.flag(column, "web_keep_open", tr("Test bitince tarayıcı açık kalsın"),
                         tr("Sonraki test aynı pencerede sürer. Tarayıcı aç adımı olmayan test, açık sayfadan devam eder. Pencere, Tarayıcıyı kapat adımıyla veya sen kapatınca kapanır. Tarayıcı gösterilmeden çalışan testlerde açık kalmaz."))
        self.local_note(column, clean, keep)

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
        zoom = self.choice(column, "web_zoom", tr("Sayfa yakınlaştırması"))
        zoom.setToolTip(tr("Açılan her sayfa bu oranda gösterilir. Bir testte farklı oran için Sayfayı yakınlaştır adımını kullan."))
        self.local_note(column, self.screen_choice, self.size_choice, zoom)

        self.part(column, tr("Siteye bildirilenler"))
        locale = self.choice(column, "web_locale", tr("Tercih edilen dil"))
        scheme = self.choice(column, "web_color_scheme", tr("Açık veya koyu görünüm"))
        certificates = self.flag(column, "web_ignore_https", tr("Geçersiz güvenlik sertifikalarını kabul et"),
                                 tr("Yalnızca kendi test ortamın için aç. Açıkken sahte bir siteyi ayırt edemezsin."))
        self.local_note(column, locale, scheme, certificates)

    def run_page(self):
        column = self.section("run", tr("Çalıştırma"))
        self.flag(column, "run_background", tr("Testleri tarayıcıyı göstermeden çalıştır"),
                  tr("Test arka planda çalışır, ekranı ve fareyi meşgul etmez. Görsel adımları için ekran gerekir."))
        self.choice(column, "run_pace", tr("Çalışma hızı")).setToolTip(tr("Ne yapıldığını gözle izlemek için yavaşlat."))
        self.choice(column, "run_failure", tr("Bir adım hata verince")).setToolTip(
            tr("Devam edilirse hatalı adımın ekran görüntüsü alınır, sonraki adıma geçilir ve test yine başarısız sayılır. Adımın kendi ayarı varsa o geçerlidir."))
        self.part(column, tr("Vurgulama"))
        self.choice(column, "highlight_color", tr("Çerçeve rengi")).setToolTip(
            tr("Nesne, görsel veya bölge gösterilirken kullanılır. Birden çok görsel bulunursa en çok benzeyen en koyu görünür."))
        self.choice(column, "highlight_seconds", tr("Ne kadar görünsün"))
        for index, key in enumerate(HIGHLIGHT):
            self.choices["highlight_color"].setItemIcon(index, swatch_icon(QColor(HIGHLIGHT[key])))
        self.part(column, tr("Koşum kayıtları"))
        self.choice(column, "run_shots", tr("Ekran görüntüsü al"))
        self.choice(column, "run_shot_area", tr("Görüntüye ne girsin"))
        self.choice(column, "run_video", tr("Ekran videosu al")).setToolTip(
            tr("Testin çalıştığı ekranın tamamı sessiz olarak çekilir, o ekrandaki başka pencereler de görünür. Tarayıcı gizliyse yalnız sayfa çekilir. Dakikası yaklaşık 1 MB yer tutar."))
        self.choice(column, "run_keep", tr("Saklanacak sonuçlar")).setToolTip(tr("Sınırı aşan en eski sonuçlar, görüntü ve videolarıyla birlikte silinir."))

    def scan_page(self):
        column = self.section("scan", tr("Tarama"))
        self.choice(column, "web_scan_area", tr("Taranacak bölüm"))
        self.flag(column, "web_scan_dialogs", tr("Site içi pencereleri tara"))
        self.flag(column, "web_scan_frames", tr("Gömülü sayfaları (iframe) tara"))
        self.flag(column, "web_scan_hidden", tr("Gizli nesneleri de listele"))
        self.flag(column, "web_scan_details", tr("Metinleri ve görselleri de listele"))

    def prompt_page(self):
        column = self.section("warning", tr("Uyarılar ve izinler"))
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

    def password_page(self):
        column = self.section("lock", tr("Parolalar"))
        note = muted(SAFE)
        note.setWordWrap(True)
        column.addWidget(note)
        self.passwords = PasswordList()
        self.passwords.changed.connect(self.studio.inspector.resources_changed)
        add = button(tr("Yeni parola"), self.passwords.add, glyph="add")
        column.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(self.passwords)

    def connection_part(self, column):
        self.connection = self.choice(column, "web_connect", tr("Testler ve kayıt nerede çalışsın"))
        self.own_help = muted(tr("Kayıt, taslak, nesneler ve testler aynı pencerede sürer. Pencere sen kapatana kadar açık kalır."))
        self.running_help = muted("")
        for note in (self.own_help, self.running_help):
            note.setWordWrap(True)
            column.addWidget(note)
        self.running_row = QWidget()
        row = QHBoxLayout(self.running_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.running_state = muted("")
        self.running_state.setWordWrap(True)
        self.link_btn = button(tr("Bağlan"), self.link, glyph="refresh")
        self.copy_btn = button(tr("Adresi kopyala"), self.copy_address, glyph="copy")
        row.addWidget(self.copy_btn)
        row.addWidget(self.link_btn)
        row.addWidget(self.running_state, 1)
        column.addWidget(self.running_row)
        self.address_row = QWidget()
        box = QVBoxLayout(self.address_row)
        box.setContentsMargins(0, 0, 0, 0)
        self.endpoint = self.row(box, tr("Yerel tarayıcı oturumu (CDP)"), QLineEdit(self.settings.value("web_endpoint", "")))
        self.endpoint.setPlaceholderText("http://127.0.0.1:9222")
        column.addWidget(self.address_row)
        self.linking = None
        self.browser.currentIndexChanged.connect(self.name_browser)
        self.name_browser()

    def channel(self):
        return self.browser.currentData() or "chrome"

    def name_browser(self, *_):
        self.running_state.setText("")
        old = browser_host.too_old(self.channel())
        for control in (self.copy_btn, self.link_btn):
            control.setVisible(not old)
        self.running_help.setText(old or tr("Açık olan {} kullanılır, girişlerin ve eklentilerin yerinde kalır, pencere hiç kapatılmaz. Hedef sayfa açıksa o sekmede, değilse yeni bir sekmede çalışılır.\n\n1. {} içinde {} adresini aç ve uzaktan hata ayıklamaya izin ver. Bunu her tarayıcıda bir kez yaparsın.\n2. Bağlan’a bas ve tarayıcının sorduğu izni onayla. Tarayıcı ve Xtudio açık kaldıkça yeniden sorulmaz.",
                                     self.browser.currentText(), self.browser.currentText(), browser_host.allow_page(self.channel())))

    def copy_address(self):
        page = browser_host.allow_page(self.channel())
        QGuiApplication.clipboard().setText(page)
        self.running_state.setText(tr("Kopyalandı: {}", page))

    def link(self):
        channel, name, folder, answer = self.channel(), self.browser.currentText(), browser_session_options(self.studio, "test")["open_folder"], []

        def work():
            try:
                answer.append((browser_host.user_endpoint(channel, folder), ""))
            except Exception as exc:
                answer.append(("", str(exc)))

        def look():
            if answer:
                self.linking.stop()
                self.link_btn.setEnabled(True)
                self.running_state.setText(answer[0][1] or tr("{} bağlandı. Ayarları kaydedince burada çalışılır.", name))

        self.link_btn.setEnabled(False)
        self.running_state.setText(tr("Bağlanıyor. Tarayıcı izin sorarsa onayla…"))
        threading.Thread(target=work, daemon=True).start()
        self.linking = QTimer(self, interval=150)
        self.linking.timeout.connect(look)
        self.linking.start()

    def asking_changed(self):
        self.asking.setVisible(any(self.choices[key].currentData() == "ask" for key in ("web_dialogs", "web_permissions", "web_downloads")))

    def session_changed(self):
        connect = self.connection.currentData()
        attached = connect != "own"
        self.address_row.setVisible(connect == "address")
        self.own_help.setVisible(connect == "own")
        for field in (self.running_help, self.running_row):
            field.setVisible(connect == "running")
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

    def values(self):
        return {"web_startup": self.startup.text().strip(), "web_endpoint": self.endpoint.text().strip(), "web_screen": self.screen_choice.currentData(),
                "web_size": self.size_choice.currentData(), "autosave": self.autosave.isChecked(),
                "language": self.language.currentData(), "ui_font": self.font_choice.currentData(), "ui_size": self.size_of_text.currentData(),
                **({"web_browser": self.browser.currentData()} if self.browser.currentData() else {}),
                **{key: field.isChecked() for key, field in self.flags.items()},
                **{key: field.currentData() for key, field in self.choices.items()}}

    def save(self, *_):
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
        if (endpoint or self.connection.currentData() == "address") and (address.scheme() not in {"http", "https", "ws", "wss"} or address.host() not in LOCAL_HOSTS):
            self.refuse(tr("Tarayıcı"), self.endpoint, tr("Yalnızca bu bilgisayardaki bir oturuma bağlanılabilir. http://127.0.0.1:9222 gibi bir adres yaz."))
            return
        values = {**self.values(), "web_startup": url.toString()}
        restyled = self.kept["ui_font"] != values["ui_font"]
        for key, value in values.items():
            self.settings.setValue(key, value)
        browser_session.apply_highlight(self.settings)
        self.studio.offer_code(values["show_code"])
        if restyled:
            self.studio.apply_theme()
        relaunch = (values["language"] != language() or values["ui_size"] != font_size()) and self.ask_relaunch()
        inspector = self.studio.inspector
        inspector.apply_browser_preferences(update_url=True)
        self.studio.message(tr("Ayarlar kaydedildi. Tarayıcı ayarları bir sonraki açılışta uygulanır.") if inspector.connected
                            else tr("Ayarlar kaydedildi."))
        self.startup.setText(values["web_startup"])
        self.kept = self.values()
        self.leave()
        if relaunch:
            self.studio.relaunch()

    def ask_relaunch(self):
        return ask(self, tr("Xtudio’yu yeniden aç"), tr("Dil ve yazı boyutu, Xtudio yeniden açılınca değişir."),
                   tr("Şimdi yeniden aç"), tr("Sonra"))
