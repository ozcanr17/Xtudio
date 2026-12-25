"""Embedded object workspace for live Windows and web capture."""
from __future__ import annotations

import ctypes
import json
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from PySide6.QtCore import QProcess, QSignalBlocker, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QMenu, QMessageBox,
    QPlainTextEdit, QScrollArea, QSplitter, QStackedWidget, QTabWidget, QTreeWidgetItem, QTreeWidgetItemIterator,
    QVBoxLayout, QWidget,
)

from app.browser_targets import browsers
from app.project import browser_url, new_step, read_json, write_json
from app.bootstrap import ROOT
from app.web_catalog import WebCatalog, group_path
from app.web_recording import BrowserRecording
from automation.actions import ACTIONS
from automation.capabilities import operations
from automation.inspection import suggest_key
from .catalog_tree import CatalogTree
from .labels import action_label, field_label
from .step_dialog import REQUIRED, field_value
from .widgets import button, combo, format_json, glyph_button, heading, muted, set_glyph, table, table_cell, text_value

ELEMENT_NAMES = {
    "button": "Düğme", "link": "Bağlantı", "textbox": "Metin alanı", "edit": "Metin alanı",
    "input": "Girdi", "combobox": "Seçim listesi", "listbox": "Liste", "list": "Liste",
    "checkbox": "Onay kutusu", "radio": "Seçenek", "radiobutton": "Seçenek",
    "tab": "Sekme", "tabitem": "Sekme", "table": "Tablo", "img": "Görsel",
    "image": "Görsel", "audio": "Ses", "video": "Video", "dialog": "İletişim kutusu",
    "menu": "Menü", "menuitem": "Menü öğesi", "slider": "Kaydırıcı",
    "text": "Metin", "tree": "Ağaç", "treeitem": "Ağaç öğesi",
}


class Inspector(QWidget):
    resources_changed = Signal()
    catalog_changed = Signal()
    add_steps = Signal(object, object)
    return_to_tests = Signal()

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.project = None
        self.catalog = WebCatalog()
        self.web_catalog = self.catalog
        self.catalog_writable = True
        self.entries = []
        self.items_by_id = {}
        self.aliases = {}
        self.project_links = {}
        self.recording = None
        self.selected_token = None
        self.quick_request = ""
        self.browser_channel = ""
        self.mode = ""
        self.capture_after_open = ""
        self.live_after_pick = False
        self.restore_maximized = False
        self.restore_after_pick = False
        self.initial_split = True
        self.connected = False
        self.pending = False
        self.pending_command = ""
        self.deferred_request = None
        self.native_pick_deadline = 0
        self.shutting_down = False
        self.buffer = b""
        self.connected_url = ""
        self.test_empty = False
        self.test_name = ""
        self.demo_url = ""
        self.worker = QProcess(self)
        self.worker.setWorkingDirectory(str(ROOT))
        self.worker.readyReadStandardOutput.connect(self.read_responses)
        self.worker.readyReadStandardError.connect(self.read_errors)
        self.worker.finished.connect(self.worker_finished)
        self.worker.errorOccurred.connect(self.worker_error)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.catalog_timer = QTimer(self, singleShot=True, interval=350)
        self.catalog_timer.timeout.connect(self.persist_catalog)
        self.setup_workflow()
        self.apply_browser_preferences()
        self.update_buttons()

    def setup_workflow(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        controls = QHBoxLayout()
        controls.setSpacing(5)
        controls.addWidget(muted("Hedef"))
        self.engine_choice = combo(["Windows penceresi", "Web sayfası"])
        self.engine_choice.setAccessibleName("Hedef türü")
        controls.addWidget(self.engine_choice)
        self.sources = QStackedWidget()

        desktop = QWidget()
        row = QHBoxLayout(desktop)
        row.setContentsMargins(0, 0, 0, 0)
        self.window = combo(editable=True)
        self.window.lineEdit().setPlaceholderText("Pencere seçin veya başlığını yazın")
        self.window.setAccessibleName("Windows hedef penceresi")
        self.window.currentTextChanged.connect(self.change_window)
        self.window.activated.connect(self.scan)
        row.addWidget(self.window, 1)
        row.addWidget(button("Yenile", self.refresh_windows))
        self.sources.addWidget(desktop)

        browser = QWidget()
        row = QHBoxLayout(browser)
        row.setContentsMargins(0, 0, 0, 0)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Web sayfasının adresi")
        self.url.setAccessibleName("Web sayfasının adresi")
        self.url.setClearButtonEnabled(True)
        self.url.returnPressed.connect(self.open_browser)
        self.browser = combo()
        for channel, label in browsers():
            self.browser.addItem(label, channel)
        if not self.browser.count():
            self.browser.addItem("Chrome (kurulu değil)", "chrome")
        self.endpoint = QLineEdit()
        self.endpoint.setPlaceholderText("Yerel CDP adresi, isteğe bağlı")
        row.addWidget(self.url, 1)
        self.open_btn = button("Aç", self.open_browser, glyph="arrow")
        row.addWidget(self.open_btn)
        row.addWidget(button("Bağlantı", self.toggle_connection_options))
        self.sources.addWidget(browser)
        self.engine_choice.setCurrentIndex(1)
        self.sources.setCurrentIndex(1)
        controls.addWidget(self.sources, 1)
        self.scan_btn = button("Tara", self.scan, glyph="scan")
        self.live_btn = button("Canlı Tarama", lambda: self.studio.capture_objects("live"), glyph="live")
        self.pick_btn = button("Tıklayarak Seç", lambda: self.studio.capture_objects("pick"), glyph="pick")
        for control in (self.scan_btn, self.live_btn, self.pick_btn):
            controls.addWidget(control)
        layout.addLayout(controls)

        self.connection_options = QWidget()
        options = QHBoxLayout(self.connection_options)
        options.setContentsMargins(0, 0, 0, 0)
        options.addWidget(muted("Tarayıcı"))
        options.addWidget(self.browser)
        options.addWidget(self.endpoint, 1)
        self.tab_btn = button("Sekme değiştir", lambda: self.send("tabs"))
        options.addWidget(self.tab_btn)
        self.connection_options.hide()
        self.endpoint.textChanged.connect(lambda text: self.open_btn.setText("Bağlan" if text.strip() else "Aç"))
        layout.addWidget(self.connection_options)

        self.record_btn = button("Kaydı Başlat", lambda: self.studio.capture_objects("record"))
        self.record_btn.setToolTip("Web işlemlerini ve aralarındaki beklemeleri kaydet · Ctrl+Shift+R")
        self.live_btn.setToolTip("Hedefte değişen nesneleri canlı izler · Ctrl+2")
        self.pick_btn.setToolTip("Hedefte tıkladığınız nesneyi seçer · Ctrl+1")

        self.divider = QSplitter(Qt.Orientation.Horizontal)
        self.divider.setChildrenCollapsible(False)
        self.divider.setHandleWidth(5)
        listing_panel = QFrame()
        listing_panel.setProperty("panel", True)
        listing = QVBoxLayout(listing_panel)
        listing.setContentsMargins(11, 10, 11, 10)
        listing.setSpacing(7)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Etiket, ID, name, değer veya Python adı")
        self.filter.setAccessibleName("Nesneleri ara")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.filter_rows)
        listing.addWidget(self.filter)
        self.role_filter = combo(["Tüm türler"])
        self.role_filter.setAccessibleName("Nesne türüne göre filtrele")
        self.role_filter.currentIndexChanged.connect(lambda: self.filter_rows(self.filter.text()))
        type_row = QHBoxLayout()
        type_row.setSpacing(5)
        type_row.addWidget(self.role_filter, 1)
        collapse = glyph_button("minimize", "Dalları daralt", lambda: self.navigation.collapseAll())
        expand = glyph_button("add", "Dalları genişlet", lambda: self.navigation.expandAll())
        for control in (collapse, expand):
            type_row.addWidget(control)
        listing.addLayout(type_row)
        self.result_pages = QStackedWidget()
        empty = QFrame()
        empty.setObjectName("objectEmpty")
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(14, 12, 14, 12)
        empty_layout.addStretch()
        self.empty_title = QLabel("Nesne listesi boş")
        self.empty_title.setProperty("stage", True)
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_title)
        self.empty_list = muted("")
        self.empty_list.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_list.setWordWrap(True)
        empty_layout.addWidget(self.empty_list)
        empty_layout.addStretch()
        self.result_pages.addWidget(empty)
        self.navigation = CatalogTree()
        self.navigation.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.navigation.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.navigation.header().setStretchLastSection(False)
        self.navigation.itemDoubleClicked.connect(lambda *_: self.show_operation())
        self.navigation.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.navigation.customContextMenuRequested.connect(self.catalog_menu)
        self.navigation.moved.connect(self.move_object)
        self.navigation.setAccessibleName("Taranan nesneler")
        self.navigation.itemSelectionChanged.connect(self.select_from_list)
        self.result_pages.addWidget(self.navigation)
        self.results = table(["Nesne", "Tür", "Durum", "Kapsam"])
        self.results.setShowGrid(False)
        self.results.setAccessibleName("Taranan nesne tablosu")
        self.results.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.results.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.results.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.results.setColumnHidden(3, True)
        self.results.itemSelectionChanged.connect(self.selected)
        self.result_pages.addWidget(self.results)
        listing.addWidget(self.result_pages, 1)
        self.hidden_items = QCheckBox("Gizli nesneleri göster")
        self.hidden_items.toggled.connect(lambda: self.filter_rows(self.filter.text()))
        listing.addWidget(self.hidden_items)
        list_actions = QHBoxLayout()
        self.view_button = button("Tablo Görünümü", self.toggle_results_view)
        list_actions.addWidget(self.view_button)
        list_actions.addStretch()
        self.extra_controls = button("Katalog", self.open_catalog_menu)
        list_actions.addWidget(self.extra_controls)
        listing.addLayout(list_actions)
        self.table_view = False

        self.divider.addWidget(listing_panel)

        properties = QFrame()
        properties.setProperty("panel", True)
        right = QVBoxLayout(properties)
        right.setContentsMargins(15, 12, 15, 10)
        right.setSpacing(7)
        self.breadcrumb = muted("")
        right.addWidget(self.breadcrumb)
        title_row = QHBoxLayout()
        self.item_title = heading("Bir nesne seçin")
        self.item_title.setObjectName("objectTitle")
        self.item_title.setWordWrap(True)
        title_row.addWidget(self.item_title, 1)
        self.quick_read = button("Oku", lambda: self.use_quick("read"))
        self.quick_action = button("Uygula", lambda: self.use_quick("primary"))
        self.quick_check = button("Kontrol", lambda: self.use_quick("check"))
        for control in (self.quick_read, self.quick_action, self.quick_check):
            title_row.addWidget(control)
        right.addLayout(title_row)
        self.component_line = muted("")
        right.addWidget(self.component_line)
        identity = QHBoxLayout()
        self.key = QLineEdit()
        self.key.setPlaceholderText("Python adı")
        self.key.setAccessibleName("Python değişken adı")
        self.key.returnPressed.connect(self.rename_object)
        identity.addWidget(self.key, 1)
        self.copy_btn = button("Kopyala", self.copy_alias)
        self.save_btn = button("Adı uygula", self.rename_object)
        self.highlight_btn = button("Göster", lambda: self.perform("highlight"))
        identity.addWidget(self.copy_btn)
        identity.addWidget(self.save_btn)
        identity.addWidget(self.highlight_btn)
        right.addLayout(identity)
        self.quick_value_row = QWidget()
        value_row = QHBoxLayout(self.quick_value_row)
        value_row.setContentsMargins(0, 0, 0, 0)
        self.quick_label = muted("Yeni değer")
        self.quick_value = QLineEdit()
        self.quick_value.returnPressed.connect(self.apply_quick_value)
        self.quick_choices = combo()
        value_row.addWidget(self.quick_label)
        value_row.addWidget(self.quick_value, 1)
        value_row.addWidget(self.quick_choices, 1)
        self.quick_apply = button("Uygula", self.apply_quick_value)
        value_row.addWidget(self.quick_apply)
        right.addWidget(self.quick_value_row)
        self.quick_value_row.hide()
        self.details = QTabWidget()
        self.details.setObjectName("objectDetails")

        summary = QWidget()
        summary_layout = QVBoxLayout(summary)
        self.item_hint = muted("Taranan nesnelerin verileri burada görünür.")
        self.item_hint.setWordWrap(True)
        summary_layout.addWidget(self.item_hint)
        self.summary_form = QFormLayout()
        self.summary_values = {}
        for key, title in (("type", "Tür"), ("state", "Durum"), ("html_name", "HTML name"),
                           ("html_id", "HTML ID"), ("value", "Değer"),
                           ("scope", "Pencere / sayfa"), ("bounds", "Konum ve boyut")):
            label = QLabel("")
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            self.summary_form.addRow(title, label)
            self.summary_values[key] = label
            self.summary_form.setRowVisible(label, False)
        summary_layout.addLayout(self.summary_form)
        summary_layout.addStretch()
        self.details.addTab(summary, "Özet")

        self.metadata = QPlainTextEdit()
        self.metadata.setReadOnly(True)
        self.details.addTab(self.metadata, "Özellikler")

        advanced = QWidget()
        locator_layout = QVBoxLayout(advanced)
        self.locators = QListWidget()
        self.locators.setAccessibleName("Seçici adayları")
        self.locators.currentRowChanged.connect(self.update_buttons)
        locator_layout.addWidget(self.locators, 1)
        inline = QHBoxLayout()
        self.validate_btn = button("Seçiciyi doğrula", lambda: self.perform("validate"))
        inline.addWidget(self.validate_btn)
        inline.addStretch()
        locator_layout.addLayout(inline)
        self.details.addTab(advanced, "Seçici")
        self.options_tab = QWidget()
        choices = QVBoxLayout(self.options_tab)
        self.option_filter = QLineEdit()
        self.option_filter.setPlaceholderText("Seçeneklerde ara")
        self.option_filter.textChanged.connect(self.filter_options)
        choices.addWidget(self.option_filter)
        self.option_list = QListWidget()
        self.option_list.currentRowChanged.connect(self.sync_option_combo)
        choices.addWidget(self.option_list, 1)
        self.options_index = self.details.addTab(self.options_tab, "Seçenekler")
        self.details.setTabVisible(self.options_index, False)

        self.operation_panel = QWidget()
        work = QVBoxLayout(self.operation_panel)
        self.operation = combo()
        self.operation.setAccessibleName("Nesneye uygulanacak işlem")
        self.operation.currentIndexChanged.connect(self.operation_changed)
        form_scroll = QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QFrame.Shape.NoFrame)
        form_content = QWidget()
        form_top = QVBoxLayout(form_content)
        form_top.setContentsMargins(0, 0, 8, 0)
        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form.addRow("İşlem", self.operation)
        self.param_form = QFormLayout()
        self.param_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form_top.addLayout(self.form)
        form_top.addLayout(self.param_form)
        self.parameters = {}
        self.timeout = QLineEdit("5")
        self.timeout.setAccessibleName("Zaman aşımı (sn)")
        self.timeout.setMaximumWidth(70)
        self.form.addRow("Zaman aşımı (sn)", self.timeout)
        self.start_page = QCheckBox("Test başında bu sayfayı aç")
        self.start_page.setChecked(True)
        self.start_page.hide()
        form_top.addWidget(self.start_page)
        form_top.addStretch()
        form_scroll.setWidget(form_content)
        work.addWidget(form_scroll, 1)
        self.context_label = muted("")
        self.context_label.setWordWrap(True)
        work.addWidget(self.context_label)
        self.try_btn = button("Hedefte dene", self.try_operation)
        self.draft_btn = button("Taslağa ekle", self.add_to_draft)
        self.add_btn = button("Teste ekle", self.add_to_test)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.try_btn)
        actions.addWidget(self.draft_btn)
        actions.addWidget(self.add_btn)
        work.addLayout(actions)
        self.details.addTab(self.operation_panel, "İşlem")
        self.details.currentChanged.connect(lambda _: self.update_buttons())
        right.addWidget(self.details, 1)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumHeight(90)
        self.output.hide()
        right.addWidget(self.output)
        self.divider.addWidget(properties)
        share = self.studio.settings.value("object_list_share", 29, type=int)
        share = max(22, min(65, share))
        self.divider.setSizes([share * 10, (100 - share) * 10])
        self.divider.setStretchFactor(0, 0)
        self.divider.setStretchFactor(1, 1)
        self.divider.splitterMoved.connect(self.remember_split)
        layout.addWidget(self.divider, 1)

        footer = QHBoxLayout()
        self.count_label = muted("0 nesne")
        footer.addWidget(self.count_label)
        self.status = muted("Web sayfası seçilmedi")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.interact_btn = button("İşlem seç", self.show_operation)
        footer.addWidget(self.interact_btn)
        self.return_btn = button("Teste dön", self.return_to_tests.emit)
        footer.addWidget(self.return_btn)
        layout.addLayout(footer)
        self.engine_choice.currentIndexChanged.connect(self.change_engine)
        self.set_test_context("", False)
        self.rebuild_roles()
        self.filter_rows("")

    def remember_split(self, *_):
        left, right = self.divider.sizes()
        if left and right:
            self.studio.settings.setValue("object_list_share", round(100 * left / (left + right)))

    def showEvent(self, event):
        super().showEvent(event)
        if self.initial_split:
            self.initial_split = False
            QTimer.singleShot(0, self.apply_initial_split)

    def apply_initial_split(self):
        share = self.studio.settings.value("object_list_share", 29, type=int)
        width = self.divider.width()
        left = round(width * max(22, min(65, share)) / 100)
        self.divider.setSizes([left, width - left])

    def show_operation(self):
        if self.entry():
            self.details.setCurrentWidget(self.operation_panel)
            self.operation.setFocus()

    def toggle_results_view(self):
        self.table_view = not self.table_view
        self.view_button.setText("Liste Görünümü" if self.table_view else "Tablo Görünümü")
        self.filter_rows(self.filter.text())

    def set_project(self, project, demo_url=""):
        self.flush_catalog()
        if self.project is not None and (project is None or self.project.root != project.root):
            if self.capture_after_open == "record":
                self.capture_after_open = ""
            if self.mode == "record":
                self.timer.stop()
                self.mode = ""
                self.send("mode", {"engine": self.engine, "mode": "", "window": self.window.currentText()})
            self.web_catalog = WebCatalog()
        self.project = project
        self.catalog_writable = True
        self.project_links.clear()
        if project:
            path = project.path("configuration/web_catalog.json")
            if path.is_file():
                try:
                    self.web_catalog = WebCatalog.from_document(read_json(path), lambda url: browser_url(project, url))
                except ValueError as exc:
                    self.catalog_writable = False
                    self.status.setText(str(exc))
            for item in self.web_catalog.items:
                if item.get("project_id"):
                    self.project_links[project.root, item["id"]] = item["project_id"]
        if self.engine == "web":
            self.catalog = self.web_catalog
            self.rebuild_catalog()
        if project and self.web_catalog.items:
            self.catalog_updated()
        old_url = self.demo_url
        self.demo_url = demo_url
        if not self.connected and (not self.url.text() or self.url.text() == old_url):
            self.url.setText(demo_url)
        self.update_buttons()

    def refresh_windows(self):
        self.send("windows")

    def apply_browser_preferences(self, update_url=False):
        settings = self.studio.settings
        index = self.browser.findData(settings.value("web_browser", "chrome"))
        self.browser.setCurrentIndex(max(0, index))
        self.endpoint.setText(settings.value("web_endpoint", ""))
        startup = settings.value("web_startup", "")
        if startup or update_url and not self.connected:
            self.url.setText(startup or self.demo_url)

    def catalog_updated(self):
        if self.engine == "web" and self.project:
            self.catalog_timer.start()
        self.catalog_changed.emit()

    def persist_catalog(self):
        if self.project and self.catalog_writable:
            try:
                self.project.save("configuration/web_catalog.json", self.web_catalog.document(self.replay_url))
            except (OSError, ValueError) as exc:
                self.status.setText(f"Katalog kaydedilemedi · {exc}")

    def flush_catalog(self):
        if self.catalog_timer.isActive():
            self.catalog_timer.stop()
            self.persist_catalog()

    def catalog_menu(self, point):
        item = self.navigation.itemAt(point)
        if item and item.data(0, Qt.ItemDataRole.UserRole):
            self.navigation.setCurrentItem(item)
        self.build_catalog_menu().exec(self.navigation.viewport().mapToGlobal(point))

    def open_catalog_menu(self):
        self.build_catalog_menu().exec(self.extra_controls.mapToGlobal(self.extra_controls.rect().bottomLeft()))

    def build_catalog_menu(self):
        menu = QMenu(self)
        menu.addAction("Katalog adını değiştir…", self.rename_catalog)
        menu.addAction("Katalog aç…", self.load_catalog)
        menu.addAction("Kataloğu dışa aktar…", self.export_catalog)
        menu.addSeparator()
        menu.addAction("Nesneyi listeden sil", self.remove_object).setEnabled(self.entry() is not None)
        menu.addAction("Nesneyi projeye kaydet", self.save_selected).setEnabled(self.selection() is not None)
        return menu

    def rename_catalog(self):
        name, accepted = QInputDialog.getText(self, "Katalog adı", "Yeni ad", text=self.catalog.name)
        if accepted and name.strip():
            self.catalog.rename(name)
            self.rebuild_catalog()
            self.update_project_aliases()
            self.refresh_recording_aliases()
            self.catalog_updated()

    def rename_object(self):
        entry = self.entry()
        if entry:
            self.catalog.rename_item(entry, self.key.text())
            self.rebuild_catalog()
            self.update_project_aliases()
            self.refresh_recording_aliases()
            self.catalog_updated()

    def copy_alias(self):
        if self.entry():
            QApplication.clipboard().setText(self.aliases[self.entry()["id"]])

    def remove_object(self):
        if entry := self.entry():
            self.catalog.remove(entry)
            self.rebuild_catalog()
            self.refresh_recording_aliases()
            self.catalog_updated()

    def move_object(self, source, target, after):
        entries = {item["id"]: item for item in self.entries}
        if source in entries and target in entries:
            self.catalog.move(entries[source], entries[target], after=after)
            self.rebuild_catalog(source)
            self.catalog_updated()

    def refresh_recording_aliases(self):
        if page := getattr(self.studio, "recording_page", None):
            page.refresh()

    def update_project_aliases(self):
        if not self.project:
            return
        for item in self.entries:
            identifier = self.project_links.get((self.project.root, item["id"]))
            if identifier:
                self.studio.call(lambda: self.project.rename_object_key(identifier, self.aliases[item["id"]]))
        self.resources_changed.emit()

    def export_catalog(self):
        path, _ = QFileDialog.getSaveFileName(self, "Kataloğu dışa aktar", self.catalog.name + ".json", "JSON (*.json)")
        if path:
            self.studio.call(lambda: write_json(Path(path), self.catalog.document()))

    def load_catalog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Katalog aç", "", "JSON (*.json)")
        if path:
            catalog = self.studio.call(lambda: WebCatalog.from_document(read_json(Path(path))))
            if catalog:
                self.catalog = catalog
                if self.engine == "web":
                    self.web_catalog = catalog
                self.rebuild_catalog()
                self.refresh_recording_aliases()
                self.catalog_updated()

    def toggle_connection_options(self):
        self.connection_options.setVisible(self.connection_options.isHidden())

    def set_test_context(self, name, empty):
        self.test_name, self.test_empty = name, empty
        self.context_label.setText(f"Test · {name}" if name else "Etkin test yok")
        self.context_label.setToolTip(name)
        self.add_btn.setText("Teste ekle" if name else "Yeni teste ekle")
        self.start_page.setVisible(self.engine == "web" and self.connected and (empty or not name))
        self.return_btn.setVisible(bool(name))

    @property
    def engine(self):
        return "windows" if self.engine_choice.currentIndex() == 0 else "web"

    def request_capture(self, mode):
        if self.mode == "record" and mode != "record":
            self.status.setText("Önce Kayıt ekranındaki Kaydı Durdur düğmesini kullanın.")
            return
        if self.mode == mode or (mode == "live" and self.live_after_pick):
            self.live_after_pick = False
            self.set_mode("")
            return
        if mode == "record" and self.engine != "web":
            self.engine_choice.setCurrentIndex(1)
            if self.pending:
                self.status.setText("Web hedefini açıp Kayıt’a tıklayın.")
                return
        if self.engine == "web" and not self.connected:
            self.capture_after_open = mode
            if self.url.text().strip() or self.endpoint.text().strip():
                self.open_browser()
            else:
                self.status.setText("Web adresini yazıp Aç’a tıklayın.")
                self.url.setFocus()
            return
        if self.engine == "windows" and mode == "live" and not self.window.currentText().strip():
            self.live_after_pick = True
            self.set_mode("pick")
            return
        if self.engine == "windows" and mode == "record" and not self.window.currentText().strip():
            self.status.setText("Kayıt için önce hedef pencereyi seçin.")
            self.window.setFocus()
            self.refresh_windows()
            return
        self.live_after_pick = False
        self.set_mode(mode)

    def send(self, command, payload=None):
        if self.pending:
            if self.pending_command == "poll" and command != "poll":
                self.deferred_request = (command, payload)
            return
        self.pending = True
        self.pending_command = command
        self.write_request(command, payload)

    def start_worker(self):
        from .studio import application_python
        self.buffer = b""
        self.worker.start(application_python(), ["-m", "app.inspector_backend"])

    def write_request(self, command, payload):
        if self.worker.state() == QProcess.ProcessState.NotRunning:
            self.start_worker()
        self.worker.write(json.dumps([command, payload], ensure_ascii=True).encode("ascii") + b"\n")

    def read_responses(self):
        self.buffer += bytes(self.worker.readAllStandardOutput())
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            try:
                command, payload = json.loads(raw)
            except (ValueError, TypeError):
                self.output.appendPlainText(raw.decode("utf-8", errors="replace"))
            else:
                if not self.shutting_down:
                    self.received(command, payload)
                    if not self.pending and self.deferred_request:
                        request, self.deferred_request = self.deferred_request, None
                        self.send(*request)

    def read_errors(self):
        diagnostic = bytes(self.worker.readAllStandardError()).decode("utf-8", errors="replace").strip()
        if diagnostic and not self.shutting_down:
            self.output.appendPlainText(diagnostic)
            self.output.show()

    def worker_finished(self, *_):
        if not self.shutting_down:
            self.connected = False
            self.received("error", "Hedef bağlantısı kapandı. Yeniden bağlanmak için hedefi açın veya yenileyin.")

    def worker_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and not self.shutting_down:
            self.worker_finished()

    def change_engine(self):
        if self.pending:
            self.engine_choice.blockSignals(True)
            self.engine_choice.setCurrentIndex(self.sources.currentIndex())
            self.engine_choice.blockSignals(False)
            return
        was_web = self.sources.currentIndex() == 1
        self.mode = ""
        self.timer.stop()
        self.capture_after_open = ""
        self.live_after_pick = False
        if was_web:
            self.web_catalog = self.catalog
            self.clear()
        else:
            self.catalog = self.web_catalog
            self.rebuild_catalog()
        self.sources.setCurrentIndex(self.engine_choice.currentIndex())
        self.connection_options.hide()
        self.start_page.setVisible(self.engine == "web" and self.connected and (self.test_empty or not self.test_name))
        if was_web and self.connected and self.engine == "windows":
            self.send("mode", {"engine": "web", "mode": "", "window": ""})
        elif self.engine == "windows":
            self.send("windows")
        elif self.connected:
            self.send("mode", {"engine": "web", "mode": "", "window": ""})
        self.status.setText("Pencere seçilmedi" if self.engine == "windows" else "Web sayfası seçilmedi")
        self.update_buttons()

    def change_window(self):
        if self.engine == "windows":
            if not self.pending:
                if self.mode:
                    self.set_mode("")
                self.mode = ""
                self.timer.stop()
                self.clear()
            self.update_buttons()

    def open_browser(self, *_):
        if self.mode == "record":
            self.status.setText("Yeni tarayıcı açmadan önce kaydı durdurun.")
            return
        if self.pending:
            return
        url = self.url.text().strip()
        endpoint = self.endpoint.text().strip()
        if not url and not endpoint:
            self.capture_after_open = ""
            self.status.setText("Açılacak web sayfasının adresini girin.")
            self.url.setFocus()
            return
        if url and not endpoint:
            url = QUrl.fromUserInput(url).toString()
        self.timer.stop()
        self.mode = ""
        self.connected = False
        if self.engine != "web":
            self.clear()
        self.status.setText("Tarayıcı açılıyor…")
        self.send("web_open", {"url": url if not endpoint else "",
                               "browser": self.browser.currentData(), "endpoint": endpoint or None,
                               "right_monitor": self.studio.settings.value("web_right_monitor", False, type=bool),
                               "maximized": self.studio.settings.value("web_maximized", False, type=bool),
                               **self.browser_prompt_options()})
        self.update_buttons()

    def browser_prompt_options(self):
        return {key: self.studio.settings.value("web_" + key, True, type=bool)
                for key in ("quiet_prompts", "decline_cookie_notices")}

    def scan(self, *_):
        if self.engine == "windows" and not self.window.currentText().strip():
            self.status.setText("Tarama için listeden bir pencere seçin.")
            self.refresh_windows()
            return
        if self.engine == "web" and not self.connected:
            self.capture_after_open = "scan"
            self.open_browser()
            return
        if self.engine != "web":
            self.clear()
        self.send("scan", {"engine": self.engine, "window": self.window.currentText(), **self.scan_options()})
        self.status.setText("Öğeler aranıyor…")

    def set_mode(self, mode):
        if self.pending and self.pending_command != "poll":
            return
        if mode == "live" and self.engine != "web":
            self.clear()
        self.send("mode", {"engine": self.engine, "mode": mode, "window": self.window.currentText(),
                           **self.scan_options()})

    def scan_options(self):
        return {"details": self.studio.settings.value("web_scan_details", False, type=bool),
                "include_hidden": self.hidden_items.isChecked()}

    def poll(self):
        if not self.mode or self.pending:
            return
        if self.engine == "windows" and self.mode == "pick":
            pressed = bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8001)
            if not pressed and time.monotonic() < self.native_pick_deadline:
                return
            if not pressed:
                self.set_mode("")
                return
        cursor = QCursor.pos()
        if self.engine == "windows":
            from ctypes import wintypes
            native = wintypes.POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(native)):
                position = (native.x, native.y)
            else:
                position = (cursor.x(), cursor.y())
        else:
            position = (cursor.x(), cursor.y())
        self.send("poll", {"engine": self.engine, "mode": self.mode, "position": position, **self.scan_options()})

    def receive_entries(self, entries, select=False):
        chosen = self.entry()
        for raw in entries:
            item = self.catalog.ingest(raw, explicit=select)
            if select and item:
                chosen = item
        self.rebuild_catalog(chosen["id"] if chosen else None)
        if entries:
            self.catalog_updated()

    def rebuild_catalog(self, selected_id=None):
        previous = self.entry()
        selected_id = selected_id or (previous["id"] if previous else None)
        scrollbar = self.navigation.verticalScrollBar()
        scroll = scrollbar.value()
        expanded = set()
        iterator = QTreeWidgetItemIterator(self.navigation)
        while iterator.value():
            item = iterator.value()
            if item.isExpanded():
                expanded.add(item.data(0, Qt.ItemDataRole.UserRole + 1))
            iterator += 1
        previous_groups = self.group_paths if hasattr(self, "group_paths") else set()
        self.group_paths = set()
        self.entries = self.catalog.items[:]
        self.aliases = self.catalog.aliases()
        self.items_by_id.clear()
        with QSignalBlocker(self.navigation), QSignalBlocker(self.results):
            self.navigation.clear()
            self.results.clearContents()
            self.results.setRowCount(len(self.entries))
            root = QTreeWidgetItem(self.navigation, [self.catalog.name, "Katalog"])
            root.setData(0, Qt.ItemDataRole.UserRole + 1, ())
            root.setFlags(root.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
            root.setExpanded(() in expanded or () not in previous_groups)
            self.group_paths.add(())
            groups = {(): root}
            for row, entry in enumerate(self.entries):
                parent, chain = root, ()
                path = group_path(entry)
                for key, label in path:
                    chain = (*chain, key)
                    if chain not in groups:
                        category = {"site":"Site", "page":"Sayfa", "frame":"Çerçeve"}.get(key.partition(":")[0], "Grup")
                        branch = QTreeWidgetItem(parent, [label, category])
                        branch.setData(0, Qt.ItemDataRole.UserRole + 1, chain)
                        branch.setFlags(branch.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
                        branch.setExpanded(chain in expanded or chain not in previous_groups)
                        groups[chain] = branch
                        self.group_paths.add(chain)
                    parent = groups[chain]
                name = entry.get("name") or entry.get("label") or entry.get("tag") or "Nesne"
                role, state = self.item_type(entry), self.item_state(entry)
                item = QTreeWidgetItem(parent, [name, role])
                item.setData(0, Qt.ItemDataRole.UserRole, entry["id"])
                item.setData(0, Qt.ItemDataRole.UserRole + 2, row)
                item.setToolTip(0, self.aliases[entry["id"]])
                self.items_by_id[entry["id"]] = item
                for column, value in enumerate((name, role, state, " › ".join(label for _, label in path))):
                    self.results.setItem(row, column, table_cell(value))
                if entry["id"] == selected_id:
                    self.results.selectRow(row)
        self.rebuild_roles()
        self.filter_rows(self.filter.text())
        self.selected()
        scrollbar.setValue(scroll)

    @staticmethod
    def item_type(entry):
        role = entry.get("role") or entry.get("tag") or ""
        return ELEMENT_NAMES.get(role.lower(), role)

    @staticmethod
    def item_state(entry):
        if entry.get("present") is False:
            return "Sayfada yok"
        return ("Görünür" if entry.get("visible") else "Gizli") + (
            "" if entry.get("enabled") else " / Pasif")

    def rebuild_roles(self):
        current = self.role_filter.currentText()
        with QSignalBlocker(self.role_filter):
            self.role_filter.clear()
            self.role_filter.addItems(["Tüm türler", *sorted({self.item_type(entry) for entry in self.entries
                                                            if self.item_type(entry)})])
            self.role_filter.setCurrentIndex(max(0, self.role_filter.findText(current)))

    def select_from_list(self):
        item = self.navigation.currentItem()
        row = item.data(0, Qt.ItemDataRole.UserRole + 2) if item and item.isSelected() else None
        if row is not None:
            self.results.selectRow(row)
        elif self.results.selectedIndexes():
            self.results.clearSelection()

    def received(self, command, value):
        requested = self.pending_command
        self.pending = False
        self.pending_command = ""
        if command == "error":
            if requested.startswith("replay_"):
                self.studio.recording_page.error(value)
                self.update_buttons()
                return
            self.quick_request = ""
            if requested != "poll":
                self.capture_after_open = ""
            self.status.setText(str(value).splitlines()[0])
            self.output.setPlainText(str(value))
            self.output.show()
            if self.mode:
                self.timer.stop()
                self.mode = ""
            self.live_after_pick = False
            self.restore_window()
        elif command == "web_open":
            self.connected = True
            self.browser_channel = self.browser.currentData()
            self.connected_url = value
            self.set_test_context(self.test_name, self.test_empty)
            capture, self.capture_after_open = self.capture_after_open, ""
            if capture == "scan":
                self.scan()
            elif capture:
                self.set_mode(capture)
            else:
                self.status.setText("Tarayıcı hazır. Tara, Canlı Tarama, Tıklayarak Seç veya Kayıt ile başlayın.")
        elif command == "windows":
            previous = self.window.currentText()
            self.window.blockSignals(True)
            self.window.clear()
            self.window.addItem("")
            self.window.addItems(list(dict.fromkeys(entry["title"] for entry in value
                                                    if entry.get("process") != self.studio.process_id)))
            self.window.setCurrentText(previous if previous else "")
            self.window.blockSignals(False)
            self.status.setText(f"{len(value)} pencere bulundu. Hedef pencereyi seçin.")
        elif command == "scan":
            rows = value["entries"] if isinstance(value, dict) else value
            self.receive_entries(rows)
            found = [entry for entry in rows if entry.get("present") is not False]
            visible = sum(bool(entry.get("visible")) for entry in found)
            verified = sum(bool(entry.get("locators")) for entry in found if entry.get("visible"))
            self.status.setText(f"{visible} görünür nesne · {verified} benzersiz seçici" if found else
                                "Anlamlı nesne bulunamadı. Sayfa yüklenince Canlı Tarama’yı deneyin.")
        elif command == "mode":
            before = self.mode
            self.mode = value["mode"]
            if value.get("closed"):
                self.connected = False
            if self.mode:
                if self.mode == "record" and self.engine == "web":
                    self.recording = BrowserRecording(self.browser_channel, self.replay_url(value["url"]),
                                                      value.get("time", 0), value.get("index", 0))
                self.native_pick_deadline = time.monotonic() + 20
                interval = 50 if self.engine == "windows" and self.mode in {"record", "pick"} else (
                    1100 if self.engine == "windows" else 650 if self.mode == "live" else 225)
                self.timer.start(interval)
                self.status.setText({"pick": "Canlı tarama için hedef pencereye tıklayın." if self.live_after_pick else
                                             "Hedefte kullanmak istediğiniz nesneye tıklayın.",
                                     "live": "Canlı tarama açık. Hedefte gezindikçe yeni öğeler burada görünür.",
                                     "record": "Kayıt açık. Hedefte işlemleri yapın, bitince Durdur’a tıklayın."}[self.mode])
                if self.engine == "windows" and self.mode == "pick":
                    ctypes.windll.user32.GetAsyncKeyState(0x01)
                    self.restore_maximized = self.studio.isMaximized()
                    self.restore_after_pick = True
                    self.studio.showMinimized()
            else:
                self.timer.stop()
                if before == "record" and self.recording is not None:
                    self.finish_recording(value.get("events", []), closed=value.get("closed", False))
                else:
                    self.status.setText("Tarayıcı kapandı. Web hedefini yeniden açın." if value.get("closed") else
                                        "Tarama durduruldu.")
                if self.studio.isMinimized():
                    self.restore_window()
                if self.engine == "windows" and not self.window.count():
                    self.send("windows")
        elif command == "poll":
            live_entries = []
            recorded_events = []
            closed = False
            for entry in value:
                kind = entry["type"]
                if kind == "pick":
                    self.mode = ""
                    self.timer.stop()
                    self.restore_window()
                    if self.engine == "windows" and entry.get("window"):
                        if entry.get("process") == self.studio.process_id:
                            self.status.setText("Studio dışında bir hedef pencere seçin.")
                            self.live_after_pick = False
                            continue
                        if self.window.currentText() != entry["window"]:
                            self.clear()
                        with QSignalBlocker(self.window):
                            self.window.setCurrentText(entry["window"])
                    if self.live_after_pick:
                        self.live_after_pick = False
                        self.set_mode("live")
                    else:
                        self.receive_entries([entry], select=True)
                        self.status.setText("Nesne seçildi. Ayrıntılarını inceleyebilir veya bir işlem seçebilirsiniz.")
                elif kind == "live":
                    live_entries.append(entry)
                elif kind == "connection_closed":
                    closed = True
                else:
                    recorded_events.append(entry)
            if live_entries:
                self.receive_entries(live_entries)
                self.status.setText("Canlı tarama açık.")
            if closed:
                self.timer.stop()
                self.mode = ""
                self.connected = False
                if self.recording:
                    self.finish_recording(recorded_events, closed=True)
                else:
                    self.status.setText("Tarayıcı kapandı. Web hedefini yeniden açın.")
            elif self.mode == "record" and self.recording:
                self.collect_recording(recorded_events)
                self.status.setText(f"Kayıt açık · {len(self.recording.events)} olay")
        elif command == "tabs":
            from PySide6.QtWidgets import QInputDialog
            labels = [f"{index + 1} · {url}" for index, url in enumerate(value)]
            if labels:
                tab, ok = QInputDialog.getItem(self, "Tarayıcı sekmesi", "Sekme", labels, editable=False)
                if ok:
                    self.send("switch_tab", labels.index(tab))
        elif command == "switch_tab":
            self.connected_url = value
            self.status.setText("Sekme seçildi.")
        elif command == "act":
            request, self.quick_request = self.quick_request, ""
            if request == "options" and isinstance(value, list):
                self.show_options(value)
            self.output.setPlainText(format_json(value) if isinstance(value, (dict, list)) else
                                     "Tamamlandı" if value is None else str(value))
            self.output.setVisible(request != "options")
            self.status.setText("İşlem hedefte tamamlandı.")
        elif command in {"replay_begin", "replay_step"}:
            self.studio.recording_page.received(command)
        elif command == "bulk_validate":
            self.output.setPlainText(format_json(value))
            self.output.show()
            self.status.setText(f"{len(value)} kayıtlı öğe doğrulandı.")
        self.update_buttons()

    def restore_window(self):
        restore, self.restore_after_pick = self.restore_after_pick, False
        if not restore or not self.studio.isMinimized():
            return
        if self.restore_maximized:
            self.studio.showMaximized()
        else:
            self.studio.showNormal()
        self.studio.raise_()
        self.studio.activateWindow()

    def clear(self):
        self.catalog = WebCatalog(self.catalog.name)
        self.entries = []
        self.selected_token = None
        self.output.clear()
        self.output.hide()
        self.rebuild_catalog()

    def filter_rows(self, text):
        query = text.casefold().strip()
        chosen_type = self.role_filter.currentText() if self.role_filter.currentIndex() > 0 else ""
        shown = 0
        for row in range(self.results.rowCount()):
            entry = self.entries[row]
            lookup = [self.results.item(row, col).text() for col in range(4)]
            lookup.append(self.aliases.get(entry["id"], ""))
            attributes = entry.get("attributes", {})
            lookup.extend(str(attributes.get(key, "")) for key in ("id", "name", "data-testid",
                                                                   "data-test-id", "data-automation-id"))
            if not entry.get("sensitive"):
                lookup.append(str(entry.get("value") or ""))
            match = any(query in value.casefold() for value in lookup)
            match = (match and (not chosen_type or self.item_type(entry) == chosen_type)
                     and (self.hidden_items.isChecked() or bool(entry.get("visible") or entry.get("seen_visible"))))
            self.results.setRowHidden(row, not match)
            self.items_by_id[entry["id"]].setHidden(not match)
            shown += int(match)
        def hide_empty(item):
            if item.childCount():
                visible = [hide_empty(item.child(index)) for index in range(item.childCount())]
                item.setHidden(not any(visible))
            return not item.isHidden()
        for index in range(self.navigation.topLevelItemCount()):
            hide_empty(self.navigation.topLevelItem(index))
        self.count_label.setText(f"{shown} / {len(self.entries)} nesne" if shown != len(self.entries) else f"{shown} nesne")
        self.result_pages.setCurrentIndex((2 if self.table_view else 1) if shown else 0)
        self.empty_title.setText("Eşleşen nesne yok" if self.entries else "Nesne listesi boş")
        self.empty_list.setText("Aramayı veya tür filtresini değiştirin." if self.entries else
                                "Canlı Tarama ya da Tıklayarak Seç ile başlayın.")
        if self.results.currentRow() >= 0 and self.results.isRowHidden(self.results.currentRow()):
            self.results.clearSelection()

    def entry(self):
        row = self.results.currentRow()
        return self.entries[row] if (0 <= row < len(self.entries) and self.results.selectedIndexes()
                                     and not self.results.isRowHidden(row)) else None

    def refresh_summary(self, entry):
        self.breadcrumb.setText(" › ".join(label for _, label in group_path(entry)) if entry else "")
        self.breadcrumb.setVisible(entry is not None)
        self.component_line.setText(f"{self.item_type(entry)} · {self.item_state(entry)}" if entry else "")
        self.component_line.setVisible(entry is not None)
        self.item_title.setText((entry.get("name") or entry.get("label") or entry.get("tag") or "Nesne")
                                if entry else "Bir nesne seçin")
        values = {}
        if entry:
            values = {"type": self.item_type(entry), "state": self.item_state(entry),
                      "html_name": entry.get("attributes", {}).get("name", ""),
                      "html_id": entry.get("attributes", {}).get("id", ""),
                      "scope": entry.get("window") or self.replay_url(entry.get("page_url") or self.connected_url),
                      "bounds": ", ".join(f"{value:g}" for value in entry.get("bounds") or [])}
            if entry.get("value") is not None and not entry.get("sensitive"):
                values["value"] = text_value(entry["value"])
        for key, field in self.summary_values.items():
            value = values.get(key, "")
            field.setText(value)
            self.summary_form.setRowVisible(field, bool(value))
        metadata = {key: value for key, value in (entry or {}).items()
                    if key not in {"candidates", "locators", "_identity"}}
        self.metadata.setPlainText(format_json(metadata) if metadata else "")

    def selected(self):
        entry = self.entry()
        self.refresh_summary(entry)
        with QSignalBlocker(self.navigation):
            self.navigation.clearSelection()
            if entry:
                self.navigation.setCurrentItem(self.items_by_id[entry["id"]])
        if not entry:
            self.selected_token = None
            self.quick_value_row.hide()
            self.details.setTabVisible(self.options_index, False)
            self.item_hint.setText("Taranan nesnelerin verileri burada görünür.")
            self.key.clear()
            self.locators.clear()
            self.metadata.clear()
            self.operation.clear()
            self.details.setCurrentIndex(0)
            self.update_buttons()
            return
        self.item_hint.setText("Bu nesneyi gösterin, kaydedin veya İşlem sekmesinden test adımı ekleyin."
                               if entry.get("locators") else "Benzersiz seçici bulunamadı. Seçici sekmesinde adayları inceleyin.")
        selection_changed = entry["id"] != self.selected_token
        self.selected_token = entry["id"]
        self.key.setText(self.aliases[entry["id"]])
        if not selection_changed:
            self.update_buttons()
            return
        self.quick_value_row.hide()
        self.details.setTabVisible(self.options_index, False)
        self.locators.clear()
        for candidate in entry.get("candidates", []):
            health = candidate.get("health", {})
            designator = f'{candidate.get("kind", candidate.get("control_type", ""))} · '
            value = candidate.get("value") or candidate.get("name") or candidate.get("auto_id", "")
            count = health.get("count", "—")
            self.locators.addItem(f"{designator}{value}  [{count if count is not None else '—'} eşleşme]")
        for index, candidate in enumerate(entry.get("candidates", [])):
            if candidate.get("health", {}).get("unique"):
                self.locators.setCurrentRow(index)
                break
        self.operation.clear()
        for operation in operations(self.engine, entry):
            self.operation.addItem(action_label(f"object.{operation}"), operation)
        if str(entry.get("role", "")).lower() in {"button", "link", "menuitem", "tab"}:
            self.operation.setCurrentIndex(self.operation.findData("click"))
        self.update_buttons()

    def selection(self):
        entry = self.entry()
        row = self.locators.currentRow()
        if not entry or not 0 <= row < len(entry.get("candidates", [])):
            return None
        candidate = entry["candidates"][row]
        return {key: value for key, value in candidate.items() if key != "health"}

    def primary_operation(self, entry):
        options = operations(self.engine, entry)
        for action, label in (("select", "Seç"), ("write", "Değer Ata"),
                              ("check", "İşaretle"), ("upload", "Dosya Seç"),
                              ("media_play", "Oynat"), ("click", "Tıkla")):
            if action in options:
                return action, label
        return "", ""

    def use_quick(self, kind):
        entry = self.entry()
        if entry is None:
            return
        options = operations(self.engine, entry)
        if kind == "read":
            self.perform("read_value" if "read_value" in options else "read_text")
            return
        if kind == "check":
            self.perform("checked" if "checked" in options else "visible")
            return
        action, _ = self.primary_operation(entry)
        if action == "select":
            self.quick_request = "options"
            self.perform("options")
        elif action == "write":
            self.quick_value.setText("" if entry.get("sensitive") else str(entry.get("value") or ""))
            self.quick_value.setEchoMode(QLineEdit.EchoMode.Password if entry.get("sensitive") else QLineEdit.EchoMode.Normal)
            self.quick_value.show()
            self.quick_choices.hide()
            self.quick_label.setText("Yeni değer")
            self.quick_apply.setText("Değeri Uygula")
            self.quick_apply.setEnabled(True)
            self.quick_value_row.show()
            self.quick_value.setFocus()
        elif action == "upload":
            path, _ = QFileDialog.getOpenFileName(self, "Yüklenecek dosyayı seçin")
            if path:
                self.perform("upload", {"value":path})
        elif action:
            self.perform("uncheck" if action == "check" and entry.get("checked") else action)

    def show_options(self, options):
        self.options = [option for option in options if isinstance(option, dict)]
        self.quick_choices.clear()
        for option in self.options:
            self.quick_choices.addItem(option["label"], option)
            if option.get("selected"):
                self.quick_choices.setCurrentIndex(self.quick_choices.count() - 1)
        self.quick_value.hide()
        self.quick_choices.show()
        self.quick_label.setText("Seçenek seç")
        self.quick_apply.setText("Seçimi Uygula")
        self.quick_apply.setEnabled(bool(self.options))
        self.quick_value_row.show()
        self.details.setTabVisible(self.options_index, True)
        self.details.setCurrentWidget(self.options_tab)
        self.option_filter.clear()
        self.filter_options("")

    def filter_options(self, query):
        self.option_list.clear()
        for index, option in enumerate(getattr(self, "options", [])):
            if query.casefold() in option["label"].casefold():
                self.option_list.addItem(option["label"])
                self.option_list.item(self.option_list.count() - 1).setData(Qt.ItemDataRole.UserRole, index)

    def sync_option_combo(self, row):
        if row >= 0:
            self.quick_choices.setCurrentIndex(self.option_list.item(row).data(Qt.ItemDataRole.UserRole))

    def apply_quick_value(self):
        if self.quick_choices.isVisible():
            option = self.quick_choices.currentData()
            if option and not option.get("disabled"):
                self.perform("select", {"value":option["label"], "by":"label"})
        else:
            self.perform("write", {"value":self.quick_value.text()})

    def operation_changed(self, *_):
        while self.param_form.rowCount():
            self.param_form.removeRow(0)
        self.parameters.clear()
        operation = self.operation.currentData()
        if not operation:
            return
        for key in ACTIONS[f"object.{operation}"].params:
            field = combo(["label", "value", "index"]) if key == "by" else QLineEdit()
            if isinstance(field, QLineEdit):
                if key == "destination":
                    field.setPlaceholderText("Kayıtlı web öğesi adı")
                elif operation in {"upload", "download", "screenshot"}:
                    field.setPlaceholderText("Projeye göre dosya yolu")
                elif operation in {"write", "append"} and (self.entry() or {}).get("sensitive"):
                    field.setEchoMode(QLineEdit.EchoMode.Password)
            self.param_form.addRow(field_label(key, f"object.{operation}"), field)
            self.parameters[key] = field

    def values(self):
        values = {}
        action = f"object.{self.operation.currentData()}"
        for key, field in self.parameters.items():
            text = field.text() if isinstance(field, QLineEdit) else field.currentText()
            if text or action in {"object.write", "object.append"} and key == "value":
                values[key] = field_value(action, key, text)
            elif key in REQUIRED.get(action, ()):
                field.setFocus()
                raise ValueError(f"{field_label(key, action)} alanını doldurun.")
        return values

    def perform(self, operation, params=None):
        locator = self.selection()
        if locator:
            try:
                timeout = self.timeout_seconds()
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.send("act", {"engine": self.engine, "operation": operation,
                              "locator": locator, "params": params or {}, "timeout": timeout,
                              "alternatives":[item for item in self.entry().get("locators", []) if item != locator],
                              "scope":{key:self.entry().get(key) for key in ("page_id", "page_url")}})

    def timeout_seconds(self):
        try:
            timeout = float(self.timeout.text().replace(",", "."))
        except ValueError:
            raise ValueError("Zaman aşımını saniye olarak girin.") from None
        if not 0 < timeout <= 300:
            raise ValueError("Zaman aşımı 0 ile 300 saniye arasında olmalıdır.")
        return timeout

    def validate_repository(self):
        if self.project is None:
            self.status.setText("Kayıtlı nesneleri doğrulamak için bir proje açın.")
            return
        if self.engine == "web" and not self.connected:
            self.status.setText("Kayıtlı web öğelerini doğrulamak için önce sayfayı açın.")
            return
        records = [(item["key"], item["locator"]) for _, item in self.project.catalog(f"objects/{self.engine}")]
        self.send("bulk_validate", {"engine": self.engine, "objects": records})

    def try_operation(self):
        operation = self.operation.currentData()
        if not operation:
            return
        try:
            params = self.values()
            if operation in {"upload", "download", "screenshot", "drag"} and self.project is None:
                raise ValueError("Bu işlem projedeki bir dosya veya hedefi kullanır. Önce bir proje açın.")
            if operation in {"upload", "download", "screenshot"}:
                path = self.project.path(params["value"])
                if operation != "upload":
                    path.parent.mkdir(parents=True, exist_ok=True)
                params["value"] = str(path)
            if operation == "drag":
                _, target = self.project.lookup("objects", params["destination"])
                if target["engine"] != "web":
                    raise ValueError("Choose a web object as the drop destination.")
                params["destination"] = [target["locator"], *target.get("alternatives", [])]
            self.perform(operation, params)
        except Exception as exc:
            self.status.setText(str(exc))

    def _save(self, entry, locator=None, name=None, *, engine=None):
        engine = engine or self.engine
        choices = entry.get("locators", [])
        locator = locator or (choices[0] if choices else None)
        if locator not in choices:
            raise ValueError("Tam bir öğeye karşılık gelen bir seçici seçin.")
        metadata = {key: value for key, value in entry.items()
                    if key not in {"candidates", "locators", "token", "page_id", "value", "type", "pressed", "selected", "checked"}}
        if metadata.get("page_url"):
            metadata["page_url"] = self.replay_url(metadata["page_url"])
        key = name or self.aliases.get(entry["id"], suggest_key(entry))
        if name is None:
            existing = {item["key"].casefold(): (item["locator"], item.get("metadata", {}).get("page_url"))
                        for _, item in self.project.catalog(f"objects/{engine}")}
            identity = locator, metadata.get("page_url")
            base = key
            counter = 2
            while key.casefold() in existing and existing[key.casefold()] != identity:
                key = f"{base}_{counter}"
                counter += 1
        relative = self.project.capture_object(engine, key, locator, metadata,
                                               [other for other in choices if other != locator])
        stored = read_json(self.project.path(relative))
        self.project_links[self.project.root, entry["id"]] = stored["id"]
        if engine == "web":
            entry["project_id"] = stored["id"]
            self.catalog_timer.start()
            self.catalog_changed.emit()
        return relative

    def add_catalog_target(self, entry):
        relative = self._save(entry, name=self.web_catalog.aliases()[entry["id"]], engine="web")
        self.resources_changed.emit()
        return read_json(self.project.path(relative))

    def save_selected(self):
        if not self.entry() or not self.studio.ensure_project_for_objects():
            return
        selection = [self.results.currentRow()]
        saved = []
        for row in selection:
            entry = self.entries[row]
            try:
                relative = (self._save(entry, self.selection(), self.key.text().strip() or None)
                            if len(selection) == 1 else self._save(entry))
                saved.append(relative)
            except Exception as exc:
                self.status.setText(str(exc))
                if not saved:
                    return
        if saved:
            self.status.setText(f"{len(saved)} öğe projeye kaydedildi.")
            self.resources_changed.emit()

    def add_to_test(self):
        operation, entry = self.operation.currentData(), self.entry()
        if not operation or not entry or not self.studio.ensure_project_for_objects():
            return
        try:
            params = self.values()
            timeout = self.timeout_seconds()
            if entry.get("sensitive") and operation in {"write", "append"} and not str(params.get("value", "")).startswith("${env:"):
                params["value"] = "${env:RPA_TEST_PASSWORD}"
            relative = self._save(entry, self.selection(), self.key.text().strip() or None)
            item = read_json(self.project.path(relative))
            self.resources_changed.emit()
            source = None
            if self.engine == "web" and self.connected_url and self.start_page.isVisible() and self.start_page.isChecked():
                source = {"browser": self.browser_channel, "url": self.replay_url(entry.get("page_url") or self.connected_url)}
            self.add_steps.emit([new_step(f"object.{operation}", item["id"], params, timeout=timeout)], source)
            if self.test_name:
                self.status.setText(f"Adım eklendi · {self.test_name}. Yeni bir öğe seçebilir veya teste dönebilirsiniz.")
        except Exception as exc:
            self.status.setText(str(exc))

    def add_to_draft(self):
        entry = self.entry()
        locator = self.selection()
        operation = self.operation.currentData()
        if not entry or not locator or not operation or self.engine != "web":
            return
        try:
            params = self.values()
            timeout = self.timeout_seconds()
            if entry.get("sensitive") and operation in {"write", "append"} and not str(
                    params.get("value", "")).startswith("${env:"):
                params["value"] = "${env:RPA_TEST_PASSWORD}"
            definition = {"engine":"web", "locator":locator,
                          "alternatives":[item for item in entry["locators"] if item != locator]}
            drafts = self.studio.recording_page
            url = self.replay_url(entry.get("page_url") or self.connected_url)
            if not drafts.steps:
                drafts.steps.extend([new_step("web.open", params={"browser":self.browser_channel}),
                                     new_step("web.navigate", params={"url":url})])
            drafts.steps.append(new_step(f"object.{operation}", definition, params,
                                         timeout=timeout, catalog_id=entry["id"],
                                         object_name=entry.get("name") or "Nesne"))
            drafts.set_steps(drafts.steps)
            self.status.setText("İşlem Kayıt sekmesindeki taslağa eklendi.")
        except (KeyError, ValueError) as exc:
            self.status.setText(str(exc))

    def collect_recording(self, events):
        if self.recording is None:
            return
        for event in events:
            if event.get("locators"):
                item = self.catalog.find_live(event)
                if item is None:
                    item = self.catalog.ingest(event)
                if item:
                    event["catalog_id"] = item["id"]
            for key in ("url", "page_url"):
                if event.get(key):
                    event[key] = self.replay_url(event[key])
        self.recording.append(events)

    def finish_recording(self, events, *, closed=False):
        self.collect_recording(events)
        steps = self.recording.steps() if self.recording.events else []
        self.recording = None
        self.rebuild_catalog()
        self.catalog_updated()
        page = self.studio.recording_page
        if steps:
            page.set_steps(steps)
        message = f"{len(steps)} taslak adımı hazır." if steps else "Yeni işlem kaydedilmedi."
        if closed:
            message = "Tarayıcı kapandı. " + message
        page.feedback.setText(message)
        self.status.setText(message)
        self.studio.pages.setCurrentWidget(page)

    def replay_url(self, url):
        if self.project is None or not url.startswith("file:"):
            return url
        parts = urlsplit(url)
        if parts.netloc:
            return url
        try:
            relative = self.project.relative(Path(url2pathname(parts.path)))
        except (OSError, ValueError):
            return url
        return f"project:{relative}" + ("?" + parts.query if parts.query else "") + (
            "#" + parts.fragment if parts.fragment else "")

    def update_buttons(self, *_):
        busy = self.pending and self.pending_command != "poll"
        draft = getattr(self.studio, "recording_page", None)
        busy = busy or bool(draft and draft.running)
        self.scan_btn.setEnabled(not busy)
        self.live_btn.setEnabled(not busy)
        self.pick_btn.setEnabled(not busy)
        self.record_btn.setEnabled(not busy)
        self.live_btn.setText("Taramayı Durdur" if self.mode == "live" or self.live_after_pick else "Canlı Tarama")
        self.pick_btn.setText("Seçimi İptal Et" if self.mode == "pick" and not self.live_after_pick else "Tıklayarak Seç")
        self.record_btn.setText("Kaydı Durdur" if self.mode == "record" else "Kaydı Başlat")
        set_glyph(self.record_btn, "stop" if self.mode == "record" else "record")
        self.studio.update_guide()
        self.scan_btn.setVisible(not self.mode)
        self.tab_btn.setEnabled(self.connected and not busy)
        self.open_btn.setEnabled(not busy and self.mode != "record")
        locator = self.selection()
        unique = bool(locator and locator in self.entry().get("locators", []))
        entry = self.entry()
        primary, label = self.primary_operation(entry) if entry else ("", "")
        if label:
            self.quick_action.setText(label)
        for control in (self.quick_read, self.quick_action, self.quick_check):
            control.setVisible(entry is not None)
            control.setEnabled(unique and not busy)
        self.quick_read.setEnabled(unique and not busy and not bool(entry and entry.get("sensitive")))
        self.quick_action.setEnabled(unique and not busy and bool(primary))
        self.copy_btn.setEnabled(entry is not None)
        self.validate_btn.setEnabled(bool(locator))
        for control in (self.highlight_btn, self.try_btn, self.add_btn):
            control.setEnabled(unique and not busy)
        self.draft_btn.setVisible(self.engine == "web")
        self.draft_btn.setEnabled(unique and not busy)
        self.interact_btn.setEnabled(self.entry() is not None)
        self.key.setEnabled(self.entry() is not None)
        self.save_btn.setEnabled(unique and not busy)

    def shutdown(self):
        self.timer.stop()
        self.flush_catalog()
        self.shutting_down = True
        if self.worker.state() != QProcess.ProcessState.NotRunning:
            self.write_request("shutdown", None)
            self.worker.closeWriteChannel()
            if not self.worker.waitForFinished(5500):
                self.worker.kill()
                return self.worker.waitForFinished(2000)
        return True
