"""Embedded object workspace for live Windows and web capture."""
from __future__ import annotations

import ctypes
import json
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from PySide6.QtCore import QProcess, QSignalBlocker, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QCursor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QStackedWidget, QVBoxLayout, QWidget,
)

from app.browser.browser_session import apply_highlight, choice, flag, scan_options, shared
from app.browser.browser_targets import browsers
from app.projects.project import browser_url, read_json
from app.projects.sites import first_address, offered_addresses, remember, typed_address
from app.bootstrap import ROOT
from app.browser.web_catalog import WebCatalog, page_label
from app.browser.web_recording import BrowserRecording
from automation.messages import explain
from automation.operations import type_label
from app.language import folded, tr
from app.ui.pages.browser_preferences import browser_session_options
from app.ui.objects.catalog_editing import CatalogEditing
from app.ui.objects.catalog_tree import NODE, CatalogTree
from app.ui.objects.object_actions import ObjectActions
from app.ui.objects.object_panel import ObjectPanel
from app.ui.components.theme import scaled
from app.ui.components.address_field import AddressField
from app.ui.components.live_strip import LiveStrip
from app.ui.components.widgets import GlideRow, Splitter, button, combo, glyph_button, muted, set_flag, set_glyph, table


QUIET, WATCH = {"poll", "info", "alive"}, 1200


class StatusText:
    def __init__(self, studio):
        self.studio, self.content = studio, ""

    def text(self):
        return self.content

    def setText(self, text, error=False):
        self.content = text
        if footer := getattr(self.studio, "footer", None):
            footer.message(text, 9000 if error else 6000, error)


class Inspector(CatalogEditing, ObjectActions, QWidget):
    resources_changed = Signal()
    catalog_changed = Signal()
    picking_changed = Signal()

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.project = None
        self.catalog = WebCatalog()
        self.web_catalog = self.catalog
        self.catalog_writable = True
        self.entries = []
        self.items_by_id = {}
        self.shown_catalog = None
        self.aliases = {}
        self.project_links = {}
        self.recording = None
        self.selected_token = None
        self.run_purpose = ""
        self.info_wanted = False
        self.compact = self.ending_collection = False
        self.status = StatusText(studio)
        self.browser_channel = ""
        self.mode = ""
        self.capture_after_open = self.wanted_mode = ""
        self.live_after_pick = False
        self.picking_for = self.picking_page = self.proving = None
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
        self.demo_url = self.startup = self.start_url = ""
        self.address_asked = self.guest = self.leading = self.strayed = False
        self.led = ""
        self.worker = QProcess(self)
        self.worker.setWorkingDirectory(str(ROOT))
        self.worker.readyReadStandardOutput.connect(self.read_responses)
        self.worker.readyReadStandardError.connect(self.read_errors)
        self.worker.finished.connect(self.worker_finished)
        self.worker.errorOccurred.connect(self.worker_error)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.watcher = QTimer(self, interval=WATCH)
        self.watcher.timeout.connect(self.watch)
        self.watcher.start()
        self.catalog_timer = QTimer(self, singleShot=True, interval=350)
        self.catalog_timer.timeout.connect(self.persist_catalog)
        self.setup_workflow()
        self.apply_browser_preferences()
        self.update_buttons()

    def setup_workflow(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        address = QWidget()
        address.setProperty("bar", True)
        address.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        controls = GlideRow(address)
        controls.setContentsMargins(16, 12, 16, 12)
        controls.setSpacing(8)
        self.engine_choice = combo([tr("Windows penceresi"), tr("Web sayfası")])
        self.engine_choice.setAccessibleName(tr("Hedef türü"))
        self.engine_choice.setSizeAdjustPolicy(self.engine_choice.SizeAdjustPolicy.AdjustToContents)
        controls.addWidget(self.engine_choice)
        self.sources = QStackedWidget()

        desktop = QWidget()
        row = QHBoxLayout(desktop)
        row.setContentsMargins(0, 0, 0, 0)
        self.window_choice = combo(editable=True)
        self.window_choice.lineEdit().setPlaceholderText(tr("Pencere seç veya başlığını yaz"))
        self.window_choice.setAccessibleName(tr("Windows hedef penceresi"))
        self.window_choice.currentTextChanged.connect(self.change_window)
        self.window_choice.activated.connect(self.scan)
        row.addWidget(self.window_choice, 1)
        row.addWidget(button(tr("Yenile"), self.refresh_windows))
        self.sources.addWidget(desktop)

        browser = QWidget()
        row = QHBoxLayout(browser)
        row.setContentsMargins(0, 0, 0, 0)
        self.url = AddressField(lambda: offered_addresses(self.project), tr("Web sayfasının adresi"))
        self.url.asked.connect(self.ask_address)
        self.url.returnPressed.connect(self.open_browser)
        self.browser = combo()
        for channel, label in browsers():
            self.browser.addItem(label, channel)
        if not self.browser.count():
            self.browser.addItem(tr("Chrome (kurulu değil)"), "chrome")
        self.endpoint = QLineEdit()
        self.endpoint.setPlaceholderText(tr("Yerel CDP adresi, isteğe bağlı"))
        row.addWidget(self.url, 1)
        self.open_btn = button(tr("Aç"), self.toggle_browser, glyph="arrow")
        row.addWidget(self.open_btn)
        self.sources.addWidget(browser)
        self.engine_choice.setCurrentIndex(1)
        self.sources.setCurrentIndex(1)
        controls.addWidget(self.sources, 1)
        divider = QFrame()
        divider.setProperty("divider", True)
        divider.setFixedSize(1, 28)
        controls.addWidget(divider)
        self.scan_btn = button(tr("Tara"), self.scan, glyph="scan")
        self.live_btn = button(tr("Canlı Tarama"), lambda: self.studio.capture_objects("live"), glyph="live")
        self.pick_btn = button(tr("Tıklayarak Seç"), lambda: self.studio.capture_objects("pick"), glyph="pick")
        self.collect_btn = button(tr("Çoklu Seç"), lambda: self.studio.capture_objects("collect"), glyph="collect")
        self.collected = set()
        for control in (self.scan_btn, self.live_btn, self.pick_btn, self.collect_btn):
            controls.addWidget(control)
        layout.addWidget(address)
        self.live_strip = LiveStrip()
        layout.addWidget(self.live_strip)
        for hidden in (self.browser, self.endpoint):
            hidden.setParent(self)
            hidden.hide()
        self.endpoint.textChanged.connect(self.update_buttons)
        self.url.textChanged.connect(self.update_buttons)

        self.record_btn = button(tr("Kaydı başlat"), lambda: self.studio.capture_objects("record"))
        self.record_btn.setToolTip(tr("Tarayıcıda yaptıklarını adım adım kaydet · Ctrl+Shift+R"))
        self.live_btn.setToolTip(tr("Hedefte değişen nesneleri canlı izler · Ctrl+2"))
        self.pick_btn.setToolTip(tr("Hedefte tıkladığın nesneyi seçer · Ctrl+1"))
        self.collect_btn.setToolTip(tr("Sen durdurana kadar sayfada tıkladığın her nesneyi listeye ekler. Düğmeye gerçekten basmak için Ctrl ile tıkla, bitirmek için Esc · Ctrl+3"))

        self.divider = Splitter()
        listing_panel = QFrame()
        listing_panel.setProperty("panel", True)
        listing = QVBoxLayout(listing_panel)
        listing.setContentsMargins(9, 12, 9, 0)
        listing.setSpacing(7)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("Ad veya değişken ara"))
        self.filter.setAccessibleName(tr("Nesneleri ara"))
        self.filter.textChanged.connect(self.filter_rows)
        self.role_filter = combo([tr("Tüm türler")])
        self.role_filter.setAccessibleName(tr("Nesne türüne göre filtrele"))
        self.role_filter.currentIndexChanged.connect(lambda: self.filter_rows(self.filter.text()))
        self.role_filter.setMinimumContentsLength(8)
        self.search_row = QWidget()
        search = QHBoxLayout(self.search_row)
        search.setContentsMargins(3, 0, 3, 0)
        search.addWidget(self.filter, 8)
        search.addWidget(self.role_filter, 5)
        self.fold_btn = glyph_button("close_all", tr("Hepsini kapat"), self.fold_all)
        self.fold_btn.setProperty("tool", True)
        search.addWidget(self.fold_btn)
        listing.addWidget(self.search_row)
        self.result_pages = QStackedWidget()
        empty = QFrame()
        empty.setObjectName("objectEmpty")
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(14, 12, 14, 12)
        self.empty_title = QLabel()
        self.empty_title.setProperty("strong", True)
        empty_layout.addWidget(self.empty_title)
        self.empty_list = muted("")
        self.empty_list.setWordWrap(True)
        empty_layout.addWidget(self.empty_list)
        empty_layout.addStretch()
        self.result_pages.addWidget(empty)
        self.navigation = CatalogTree()
        self.navigation.itemExpanded.connect(self.update_fold)
        self.navigation.itemCollapsed.connect(self.update_fold)
        self.navigation.header().hide()
        self.navigation.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.navigation.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.navigation.header().setStretchLastSection(False)
        self.navigation.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.navigation.customContextMenuRequested.connect(self.catalog_menu)
        self.bind_tree()
        self.navigation.setAccessibleName(tr("Taranan nesneler"))
        self.navigation.itemSelectionChanged.connect(self.select_from_list)
        self.result_pages.addWidget(self.navigation)
        self.results = table([tr("Nesne"), tr("Tür"), tr("Durum"), tr("Kapsam")])
        self.results.setShowGrid(False)
        self.results.setAccessibleName(tr("Taranan nesne tablosu"))
        self.results.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.results.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.results.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.results.setColumnHidden(3, True)
        self.results.itemSelectionChanged.connect(self.selected)
        self.result_pages.addWidget(self.results)
        listing.addWidget(self.result_pages, 1)
        self.hidden_items = QAction(tr("Gizli nesneleri göster"), self)
        self.hidden_items.setCheckable(True)
        self.hidden_items.setChecked(flag(self.studio.settings, "web_scan_hidden"))
        self.hidden_items.toggled.connect(self.show_hidden)
        self.table_view = False
        tools = self.tree_tools = QWidget()
        tools.setProperty("toolrow", True)
        tools.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        bar = GlideRow(tools)
        bar.setContentsMargins(4, 6, 4, 6)
        bar.setSpacing(2)
        shift = lambda direction: lambda: self.node() and self.shift_object(self.node()["id"], direction)
        self.up_btn = glyph_button("up", tr("Yukarı taşı (Alt+Yukarı)"), shift("up"))
        self.down_btn = glyph_button("down", tr("Aşağı taşı (Alt+Aşağı)"), shift("down"))
        self.rename_btn = button(tr("Yeniden adlandır"), self.navigation.rename_current, quiet=True)
        self.group_btn = button(tr("Yeni grup"), lambda: self.group_chosen() if len(self.navigation.chosen()) > 1 else self.create_group(), quiet=True)
        self.delete_btn = button(tr("Sil"), lambda: self.remove_object(), quiet=True)
        self.extra_controls = glyph_button("more", tr("Ağaç seçenekleri"), self.open_catalog_menu)
        for control in (self.up_btn, self.down_btn, self.rename_btn, self.group_btn):
            bar.addWidget(control)
        bar.addStretch()
        bar.addWidget(self.delete_btn)
        bar.addWidget(self.extra_controls)
        listing.addWidget(tools)

        self.divider.addWidget(listing_panel)

        self.panel = ObjectPanel(self)
        self.panel.run_requested.connect(self.run_operation)
        self.panel.refresh_requested.connect(self.request_info)
        self.panel.reference_requested.connect(self.capture_reference)
        self.panel.operation_changed.connect(self.update_buttons)
        self.divider.addWidget(self.panel)
        share = self.studio.settings.value("object_list_share", 29, type=int)
        share = max(22, min(65, share))
        self.divider.setSizes([share * 10, (100 - share) * 10])
        self.divider.setStretchFactor(0, 0)
        self.divider.setStretchFactor(1, 1)
        self.divider.splitterMoved.connect(self.remember_split)
        workspace = QWidget()
        frame = QVBoxLayout(workspace)
        frame.setContentsMargins(16, 12, 16, 12)
        frame.addWidget(self.divider)
        layout.addWidget(workspace, 1)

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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < scaled(1080)
        if compact != self.compact:
            self.compact = compact
            self.rename_btn.setText(tr("Adlandır") if compact else tr("Yeniden adlandır"))
            self.engine_choice.setItemText(0, tr("Windows") if compact else tr("Windows penceresi"))
            self.engine_choice.setItemText(1, tr("Web") if compact else tr("Web sayfası"))
            self.divider.setHandleWidth(8 if compact else 12)
            self.update_buttons()

    def fill_sample(self):
        self.url.setText(self.demo_url or (ROOT / "examples/demo_web_app/index.html").as_uri())
        self.url.setFocus()

    def toggle_results_view(self):
        self.table_view = not self.table_view
        self.filter_rows(self.filter.text())

    def set_project(self, project, demo_url=""):
        self.flush_catalog()
        if self.project is not None and (project is None or self.project.root != project.root):
            if self.capture_after_open == "record":
                self.capture_after_open = ""
            if self.mode == "record":
                self.timer.stop()
                self.mode = ""
                self.send("mode", {"engine": self.engine, "mode": "", "window": self.window_choice.currentText()})
                if self.pending_command != "mode" and not self.deferred_request:
                    self.end_recording()
            self.web_catalog = WebCatalog()
        self.project = project
        self.catalog_writable = True
        self.project_links.clear()
        if project:
            path = project.path("configuration/web_catalog.json")
            if path.is_file():
                try:
                    document = read_json(path)
                    self.web_catalog = WebCatalog.from_document(document, lambda url: browser_url(project, url))
                    if document["version"] == 1:
                        project.save(".studio/web_catalog_v1.json", document)
                except (OSError, ValueError) as exc:
                    self.catalog_writable, self.catalog_problem = False, f"{path.name}: {exc}"
                    QTimer.singleShot(0, self, self.warn_catalog)
            for item in self.web_catalog.items:
                if item.get("project_id"):
                    self.project_links[project.root, item["id"]] = item["project_id"]
        if self.engine == "web":
            self.catalog = self.web_catalog
            self.rebuild_catalog()
        if project and self.web_catalog.items:
            self.catalog_updated()
        self.demo_url = demo_url
        if project and not self.connected and not self.address_asked:
            self.start_at(self.usual_address())
        self.update_buttons()

    def usual_address(self):
        try:
            listed = first_address(self.project) if self.project else ""
        except (OSError, ValueError):
            listed = ""
        return browser_url(self.project, listed) if listed else self.startup or self.demo_url

    def start_at(self, url):
        self.start_url, self.address_asked = url, False
        self.url.show_address(url)

    def ask_address(self, url):
        self.address_asked = True
        self.url.show_address(url)
        self.update_buttons()

    def begin_afresh(self):
        if self.start_url:
            self.ask_address(self.start_url)

    def lead_to(self, place):
        if self.busy() or self.guest and self.connected and place.near:
            return False
        folder = browser_session_options(self.studio, "test")["open_folder"] if place.tested else ""
        if not place.url and not (place.near and folder):
            return False
        url = browser_url(self.project, place.url) if self.project else place.url
        self.led, self.leading, self.strayed, stay = url, True, place.tested, url == self.led or place.near
        self.timer.stop()
        self.mode, self.capture_after_open = "", "pick"
        was, self.connected = self.connected and not self.guest, False
        self.status.setText(tr("Adımın sayfasına gidiliyor: {}", page_label(url)) if url else tr("Testin açık bıraktığı sayfaya geçiliyor…"))
        self.send("web_open", {"url": url, "stay": was, "browser": self.browser.currentData(), "endpoint": self.endpoint.text().strip() or None,
                               "session": self.session(), "lead": {"folder": folder, "near": place.near, "stay": stay}})
        self.update_buttons()
        return True

    def session(self):
        busy = self.studio.is_running() or self.studio.scheduler.active
        return browser_session_options(self.studio, "ayri" if busy else "tarama")

    def leave_test(self):
        if self.guest or self.connected and shared(self.studio.settings):
            self.guest = self.connected = False
            self.timer.stop()
            self.mode = ""
            if self.busy():
                self.deferred_request = ("web_leave", None)
            else:
                self.send("web_leave")

    def watch(self):
        idle = self.engine == "web" and self.connected and not self.mode and not self.pending and not self.studio.recording_page.running
        if idle and self.worker.state() == QProcess.ProcessState.Running:
            self.send("alive")

    def closed_text(self):
        if self.studio.pages.currentWidget() is self.studio.recording_page:
            return tr("Tarayıcı kapandı. Kaydı veya taslağı başlatınca yeniden açılır.")
        return tr("Tarayıcı kapandı. Yeniden açmak için Aç’a bas.")

    def lost_browser(self):
        self.timer.stop()
        self.mode = ""
        self.connected = self.guest = self.strayed = False

    def toggle_browser(self):
        if not self.closable():
            self.open_browser()
        elif not self.busy():
            self.timer.stop()
            self.mode = ""
            self.live_after_pick = False
            self.send("web_close")
            self.update_buttons()

    def closable(self):
        return self.connected and not self.elsewhere()

    def elsewhere(self):
        return self.engine == "web" and self.connected and self.address_asked and bool(self.url.text().strip())

    def refresh_windows(self):
        self.send("windows")

    def show_hidden(self, shown):
        self.studio.settings.setValue("web_scan_hidden", shown)
        self.filter_rows(self.filter.text())

    def apply_browser_preferences(self, update_url=False):
        settings = self.studio.settings
        self.hidden_items.setChecked(flag(settings, "web_scan_hidden"))
        index = self.browser.findData(settings.value("web_browser", "chrome"))
        self.browser.setCurrentIndex(max(0, index))
        self.endpoint.setText(settings.value("web_endpoint", "") if choice(settings, "web_connect") == "address" else "")
        startup, former = settings.value("web_startup", ""), self.startup
        self.startup = startup
        if startup != former and not self.connected:
            self.start_at(startup or self.usual_address())

    def set_test_context(self, name, empty):
        self.test_name, self.test_empty = name, empty
        self.panel.add_btn.setText(tr("Teste ekle") if name else tr("Yeni teste ekle"))
        self.panel.add_btn.setToolTip(tr("Adımı şu teste ekler: {}", name) if name else tr("Yeni bir test oluşturup adımı ekler"))
        self.panel.start_page.setVisible(self.start_page_offered())

    def start_page_offered(self):
        return self.engine == "web" and self.connected and (self.test_empty or not self.test_name)

    def start_page_wanted(self):
        return self.start_page_offered() and self.panel.start_page.isChecked()

    @property
    def engine(self):
        return "windows" if self.engine_choice.currentIndex() == 0 else "web"

    def request_capture(self, mode, place=None):
        if mode == "collect" and self.engine != "web":
            self.status.setText(tr("Çoklu seçim web sayfalarında çalışır."))
            return
        if self.mode == "record" and mode != "record":
            self.status.setText(tr("Önce Kayıt ekranındaki Kaydı durdur düğmesine bas."))
            return
        if self.mode == mode or (mode == "live" and self.live_after_pick):
            self.halt()
            return
        if mode == "record" and self.engine != "web":
            self.engine_choice.setCurrentIndex(1)
            if self.pending:
                self.status.setText(tr("Web hedefini açıp Kayıt’a tıkla."))
                return
        if self.engine == "web" and place and self.lead_to(place):
            return
        away = mode == "record" and (self.guest or self.strayed)
        if self.engine == "web" and (not self.connected or self.elsewhere() or away):
            self.capture_after_open = mode
            if self.url.text().strip() or self.endpoint.text().strip():
                self.open_browser()
            elif mode == "record":
                self.capture_after_open = ""
                self.studio.recording_page.ask_for_address()
            else:
                self.studio.pages.setCurrentWidget(self)
                self.status.setText(tr("Önce sayfanın adresini yaz ve Aç düğmesine bas."))
                self.url.setFocus()
            return
        if self.engine == "windows" and mode == "live" and not self.window_choice.currentText().strip():
            self.live_after_pick = True
            self.set_mode("pick")
            return
        if self.engine == "windows" and mode == "record" and not self.window_choice.currentText().strip():
            self.status.setText(tr("Kayıt için önce hedef pencereyi seç."))
            self.window_choice.setFocus()
            self.refresh_windows()
            return
        self.live_after_pick = False
        self.set_mode(mode)

    def halt(self):
        self.live_after_pick = False
        if self.mode in {"live", "pick", "collect"}:
            if self.mode == "collect":
                self.ending_collection = True
            self.mode = ""
            self.timer.stop()
            if self.worker.state() != QProcess.ProcessState.NotRunning:
                self.write_request("cancel", None)
        self.set_mode("")
        if not self.mode:
            self.status.setText(tr("Tarama durduruldu."))
        self.update_buttons()

    def drop_request(self):
        if self.pending and self.worker.state() != QProcess.ProcessState.NotRunning:
            self.write_request("cancel", None)

    def busy(self):
        return self.pending and self.pending_command not in QUIET

    def send(self, command, payload=None):
        if self.pending:
            if self.pending_command in QUIET and command not in QUIET:
                self.deferred_request = (command, payload)
            return
        self.pending = True
        self.pending_command = command
        self.write_request(command, payload)

    def start_worker(self):
        from app.bootstrap import application_python
        self.buffer = b""
        self.worker.start(application_python(), ["-m", "app.browser.inspector_backend"])

    def write_request(self, command, payload):
        if self.worker.state() == QProcess.ProcessState.NotRunning:
            self.start_worker()
        self.worker.write(json.dumps([command, payload, apply_highlight(self.studio.settings)], ensure_ascii=True).encode("ascii") + b"\n")

    def read_responses(self):
        self.buffer += bytes(self.worker.readAllStandardOutput())
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            try:
                command, payload = json.loads(raw)
            except (ValueError, TypeError):
                self.status.setText(explain(raw.decode("utf-8", errors="replace")), True)
            else:
                if not self.shutting_down:
                    self.received(command, payload)
                    if not self.pending and self.deferred_request:
                        request, self.deferred_request = self.deferred_request, None
                        self.send(*request)
                    self.check_picking()
                    self.studio.recording_page.idle()
                    self.flush_info()

    def read_errors(self):
        diagnostic = bytes(self.worker.readAllStandardError()).decode("utf-8", errors="replace").strip()
        if diagnostic and not self.shutting_down:
            self.studio.console.appendPlainText(diagnostic)

    def worker_finished(self, *_):
        if not self.shutting_down:
            self.connected = False
            self.received("error", tr("Hedef bağlantısı kapandı. Yeniden bağlanmak için hedefi aç veya yenile."))
            self.check_picking()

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
        self.end_recording()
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
        self.panel.start_page.setVisible(self.start_page_offered())
        if was_web and self.connected and self.engine == "windows":
            self.send("mode", {"engine": "web", "mode": "", "window": ""})
        elif self.engine == "windows":
            self.send("windows")
        elif self.connected:
            self.send("mode", {"engine": "web", "mode": "", "window": ""})
        self.status.setText(tr("Pencere seçilmedi") if self.engine == "windows" else tr("Web sayfası seçilmedi"))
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
            self.status.setText(tr("Yeni tarayıcı açmadan önce kaydı durdur."))
            return
        if self.busy():
            return
        url = self.url.text().strip()
        endpoint = self.endpoint.text().strip()
        if not url and not endpoint:
            self.capture_after_open = ""
            self.status.setText(tr("Açılacak web sayfasının adresini gir."))
            self.url.setFocus()
            return
        if url:
            url = QUrl.fromUserInput(typed_address(url)).toString()
        self.timer.stop()
        self.mode = ""
        stay, self.connected = self.connected and not self.guest, False
        if self.engine != "web":
            self.clear()
        self.start_at(url)
        self.status.setText(tr("Tarayıcı açılıyor…"))
        self.send("web_open", {"url": url, "stay": stay,
                               "browser": self.browser.currentData(), "endpoint": endpoint or None,
                               "session": self.session()})
        self.update_buttons()

    def scan(self, *_):
        if self.engine == "windows" and not self.window_choice.currentText().strip():
            self.status.setText(tr("Tarama için listeden bir pencere seç."))
            self.refresh_windows()
            return
        if self.engine == "web" and (not self.connected or self.elsewhere()):
            self.capture_after_open = "scan"
            self.open_browser()
            return
        if self.engine != "web":
            self.clear()
        self.send("scan", {"engine": self.engine, "window": self.window_choice.currentText(), **self.scan_options()})
        self.status.setText(tr("Öğeler aranıyor…"))

    def set_mode(self, mode):
        if self.busy():
            return
        if mode == "live" and self.engine != "web":
            self.clear()
        self.wanted_mode = mode
        self.send("mode", {"engine": self.engine, "mode": mode, "window": self.window_choice.currentText(),
                           **self.scan_options()})

    def scan_options(self):
        return scan_options(self.studio.settings)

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

    def receive_sites(self, sites):
        found = [self.catalog.describe(site["page"], site["facts"], not site["facts"]["scan"]["live"] or not site["facts"]["scan"]["found"]) for site in sites]
        if any(found):
            self.catalog_updated()
        return [group for group in found if group]

    def receive_entries(self, entries, select=False):
        chosen, found = self.entry(), None
        for raw in entries:
            item = self.catalog.ingest(raw, explicit=select)
            if select and item:
                chosen = found = item
        self.rebuild_catalog(chosen["id"] if chosen else None)
        if entries:
            self.catalog_updated()
        return found

    item_type = staticmethod(type_label)

    @staticmethod
    def item_state(entry):
        if entry.get("present") is False:
            return tr("Sayfada yok")
        return (tr("Görünür") if entry.get("visible") else tr("Gizli")) + (
            "" if entry.get("enabled") else tr(" / Pasif"))

    def rebuild_roles(self):
        current = self.role_filter.currentText()
        with QSignalBlocker(self.role_filter):
            self.role_filter.clear()
            self.role_filter.addItems([tr("Tüm türler"), *sorted({self.item_type(entry) for entry in self.entries
                                                            if self.item_type(entry)})])
            self.role_filter.setCurrentIndex(max(0, self.role_filter.findText(current)))

    def select_from_list(self):
        chosen = self.navigation.chosen()
        if len(chosen) > 1:
            self.update_buttons()
            return
        item = chosen[0] if chosen else self.navigation.currentItem()
        row = item.data(0, NODE + 2) if item and item.isSelected() else None
        if row is not None:
            self.results.selectRow(row)
        elif self.results.selectedIndexes():
            self.results.clearSelection()
        else:
            self.selected()

    def received(self, command, value):
        requested = self.pending_command
        self.pending = False
        self.pending_command = ""
        if command == "error":
            if requested.startswith("replay_"):
                self.studio.recording_page.error(value)
                self.update_buttons()
                return
            purpose, self.run_purpose = self.run_purpose, ""
            if requested == "web_open":
                self.guest = self.leading = False
            if requested not in QUIET:
                self.capture_after_open = ""
            if requested in {"run", "act"} and self.panel.entry:
                self.panel.show_result(explain(value), True)
            self.status.setText(explain(value), True)
            if self.mode:
                self.timer.stop()
                self.mode = ""
            self.live_after_pick = False
            self.end_recording(explain(value))
            self.restore_window()
        elif command == "web_open":
            self.connected = True
            self.browser_channel = self.browser.currentData()
            address, self.guest = (value["url"], value["guest"]) if isinstance(value, dict) else (value, False)
            self.connected_url = address
            leading, self.leading = self.leading, False
            self.start_url = self.start_url or address
            self.strayed = leading and self.strayed
            if self.project and not leading:
                self.studio.call(lambda: remember(self.project, self.replay_url(self.start_url)))
            self.set_test_context(self.test_name, self.test_empty)
            capture, self.capture_after_open = self.capture_after_open, ""
            if capture == "scan":
                self.scan()
            elif capture:
                self.set_mode(capture)
            else:
                self.status.setText(tr("Sayfa açıldı. Tara, Canlı Tarama, Tıklayarak Seç veya Kayıt ile başla."))
        elif command == "windows":
            previous = self.window_choice.currentText()
            self.window_choice.blockSignals(True)
            self.window_choice.clear()
            self.window_choice.addItem("")
            self.window_choice.addItems(list(dict.fromkeys(entry["title"] for entry in value
                                                    if entry.get("process") != self.studio.process_id)))
            self.window_choice.setCurrentText(previous if previous else "")
            self.window_choice.blockSignals(False)
            self.status.setText(tr("{} pencere bulundu. Hedef pencereyi seç.", len(value)))
        elif command == "scan":
            rows = value["entries"] if isinstance(value, dict) else value
            sites = self.receive_sites(value.get("sites", ()) if isinstance(value, dict) else ())
            self.receive_entries(rows)
            found = [entry for entry in rows if entry.get("present") is not False]
            visible = sum(bool(entry.get("visible")) for entry in found)
            verified = sum(bool(entry.get("locators")) for entry in found if entry.get("visible"))
            self.status.setText(tr("{} görünür nesne · {} benzersiz seçici", visible, verified) if found else
                                tr("Nesne bulunamadı. Nedeni sağda, Bilgiler’de yazıyor.") if sites else
                                tr("Anlamlı nesne bulunamadı. Sayfa yüklenince Canlı Tarama’yı dene."))
            if isinstance(value, dict) and value.get("problem"):
                self.status.setText(explain(value["problem"]), True)
            if sites and not found and self.reveal(sites[-1]["id"]):
                self.panel.show_view(1)
        elif command == "mode":
            self.mode = value["mode"]
            if self.mode == "collect":
                self.collected.clear()
            wanted, self.wanted_mode = self.wanted_mode, ""
            if value.get("closed"):
                self.lost_browser()
                if wanted and self.recording is None:
                    self.request_capture(wanted)
                    return
            if self.mode:
                if self.mode == "record" and self.engine == "web":
                    self.recording = BrowserRecording(self.browser_channel, self.replay_url(value["url"]),
                                                      value.get("time", 0), value.get("index", 0),
                                                      **self.studio.recording_page.continuation())
                    self.studio.recording_page.begin_recording()
                self.native_pick_deadline = time.monotonic() + 20
                interval = 50 if self.engine == "windows" and self.mode in {"record", "pick"} else (
                    1100 if self.engine == "windows" else 650 if self.mode == "live" else 225)
                self.timer.start(interval)
                self.status.setText({"pick": tr("Canlı tarama için hedef pencereye tıkla.") if self.live_after_pick else
                                             tr("Hedefte kullanmak istediğin nesneye tıkla."),
                                     "collect": self.collection_text(),
                                     "live": tr("Canlı tarama açık. Hedefte gezindikçe yeni öğeler burada görünür."),
                                     "record": tr("Kayıt açık. Hedefte işlemleri yap, bitince Durdur’a tıkla.")}[self.mode])
                if self.engine == "windows" and self.mode == "pick":
                    ctypes.windll.user32.GetAsyncKeyState(0x01)
                    self.restore_maximized = self.studio.isMaximized()
                    self.restore_after_pick = True
                    self.studio.showMinimized()
            else:
                self.timer.stop()
                ending, self.ending_collection = self.ending_collection, False
                if self.recording is not None:
                    self.finish_recording(value.get("events", []), closed=value.get("closed", False))
                elif ending and not value.get("closed"):
                    self.collect(value.get("events", []))
                    self.status.setText(tr("Seçim bitti. {} nesne eklendi.", len(self.collected)))
                else:
                    self.status.setText(self.closed_text() if value.get("closed") else
                                        tr("Tarama durduruldu."))
                if self.studio.isMinimized():
                    self.restore_window()
                if self.engine == "windows" and not self.window_choice.count():
                    self.send("windows")
        elif command == "poll":
            live_entries, live_sites = [], []
            recorded_events = []
            closed = False
            if self.mode == "collect":
                self.collect(value)
            for entry in value:
                kind = entry["type"]
                if self.mode == "collect" and kind != "connection_closed":
                    continue
                if kind == "pick":
                    if not self.mode:
                        continue
                    self.mode = ""
                    self.timer.stop()
                    self.restore_window()
                    if self.engine == "windows" and entry.get("window"):
                        if entry.get("process") == self.studio.process_id:
                            self.status.setText(tr("Xtudio dışında bir hedef pencere seç."))
                            self.live_after_pick = False
                            continue
                        if self.window_choice.currentText() != entry["window"]:
                            self.clear()
                        with QSignalBlocker(self.window_choice):
                            self.window_choice.setCurrentText(entry["window"])
                    if self.live_after_pick:
                        self.live_after_pick = False
                        self.set_mode("live")
                    else:
                        found = self.receive_entries([entry], select=True)
                        self.picking_finished(found)
                        self.status.setText(tr("Nesne seçildi. Ayrıntılarını inceleyebilir veya bir işlem seçebilirsin."))
                elif kind == "live":
                    if self.mode == "live":
                        live_entries.append(entry)
                elif kind == "site":
                    live_sites.append(entry)
                elif kind == "connection_closed":
                    closed = True
                else:
                    recorded_events.append(entry)
            if live_entries or live_sites:
                self.receive_sites(live_sites)
                self.receive_entries(live_entries)
                self.status.setText(tr("Canlı tarama açık."))
            if closed:
                self.lost_browser()
                if self.recording:
                    self.finish_recording(recorded_events, closed=True)
                else:
                    self.status.setText(self.closed_text())
            elif self.mode == "record" and self.recording:
                self.collect_recording(recorded_events)
                self.status.setText(tr("Kayıt açık · {} olay", len(self.recording.events)))
            if self.mode == "collect" and any(entry["type"] == "collect_end" for entry in value):
                self.halt()
        elif command == "alive":
            if value:
                return
            self.lost_browser()
            self.status.setText(self.closed_text())
        elif command == "web_close":
            self.lost_browser()
            self.status.setText(tr("Tarayıcı kapatıldı."))
        elif command == "run":
            self.finished_operation(value)
            self.status.setText(tr("İşlem tamamlandı."))
        elif command == "info":
            if value and self.panel.entry and value["id"] == self.panel.entry["id"]:
                self.panel.update_info(value["info"])
        elif command == "act":
            if isinstance(value, dict) and "count" in value:
                self.proved(value)
                self.panel.show_result(tr("Seçici sayfada {} nesneyle eşleşiyor.", value['count']), value["count"] != 1)
        elif command in {"replay_begin", "replay_step", "replay_visible"}:
            self.studio.recording_page.received(command, value)
        elif command == "bulk_validate":
            broken = [row["key"] for row in value if not row.get("unique")]
            self.status.setText(tr("{} / {} kayıtlı nesne bulundu.", len(value) - len(broken), len(value))
                                + (tr(" Bulunamayan: {}", ', '.join(broken[:4])) if broken else ""), bool(broken))
        self.update_buttons()

    def collect(self, events):
        picked = [entry for entry in events if entry["type"] == "pick"]
        for entry in picked:
            found = self.receive_entries([entry], select=True)
            if found:
                self.collected.add(found["id"])
        if picked:
            self.status.setText(self.collection_text())

    def collection_text(self):
        if not self.collected:
            return tr("Sayfada eklemek istediğin nesnelere tek tek tıkla. Bitince Seçimi bitir’e veya Esc tuşuna bas.")
        return tr("{} nesne eklendi. Tıklamaya devam et veya seçimi bitir.", len(self.collected))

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
        self.rebuild_catalog()

    def filter_rows(self, text):
        query = folded(text)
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
            match = any(query in folded(value) for value in lookup)
            match = (match and (not chosen_type or self.item_type(entry) == chosen_type)
                     and (self.hidden_items.isChecked() or bool(entry.get("visible") or entry.get("seen_visible"))))
            self.results.setRowHidden(row, not match)
            self.items_by_id[entry["id"]].setHidden(not match)
            shown += int(match)
        def hide_empty(item):
            if item.childCount():
                visible = [hide_empty(item.child(index)) for index in range(item.childCount())]
                item.setHidden(not any(visible))
            elif item.data(1, NODE):
                item.setHidden(bool(query or chosen_type))
            return not item.isHidden()
        for index in range(self.navigation.topLevelItemCount()):
            hide_empty(self.navigation.topLevelItem(index))
        filled = bool(self.entries or self.catalog.groups)
        self.search_row.setVisible(filled)
        self.tree_tools.setVisible(filled)
        self.result_pages.setCurrentIndex((2 if self.table_view else 1) if shown or self.catalog.groups and not query else 0)
        self.empty_title.setText(tr("Eşleşen nesne yok") if filled else tr("Henüz nesne yok"))
        self.empty_list.setText(tr("Aramayı veya tür filtresini değiştir.") if filled else
                                tr("Taradığın sayfalar burada site, sayfa ve site içi pencere altında gruplanır."))
        if self.results.currentRow() >= 0 and self.results.isRowHidden(self.results.currentRow()):
            self.results.clearSelection()

    def entry(self):
        row = self.results.currentRow()
        return self.entries[row] if (0 <= row < len(self.entries) and self.results.selectedIndexes()
                                     and not self.results.isRowHidden(row)) else None

    def selected(self):
        entry = self.entry()
        with QSignalBlocker(self.navigation):
            if entry:
                self.navigation.clearSelection()
                self.navigation.setCurrentItem(self.items_by_id[entry["id"]])
        node = self.node()
        changed = (node or {}).get("id") != self.panel.shown_id
        self.panel.show_node(node, entry)
        if entry and changed:
            self.request_info()
        self.update_buttons()

    def validate_repository(self):
        if self.project is None:
            self.status.setText(tr("Kayıtlı nesneleri doğrulamak için bir proje aç."))
            return
        if self.engine == "web" and not self.connected:
            self.status.setText(tr("Kayıtlı web öğelerini doğrulamak için önce sayfayı aç."))
            return
        records = [(item["key"], item["locator"]) for _, item in self.project.catalog(f"objects/{self.engine}")]
        self.send("bulk_validate", {"engine": self.engine, "objects": records})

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
        if events:
            self.studio.recording_page.live(self.recording.steps() if self.recording.events else [])

    def finish_recording(self, events, *, closed=False, broken=False):
        self.collect_recording(events)
        if closed and not broken:
            self.recording.without_closing()
        steps = self.recording.steps() if self.recording.events else []
        recording, self.recording = self.recording, None
        self.rebuild_catalog()
        self.catalog_updated()
        page = self.studio.recording_page
        page.finish_recording(steps, recording.final_tabs, recording.final_tab, closed)
        self.status.setText(tr("Taslakta {} adım var.", len(page.steps)) if page.steps else tr("Yeni işlem kaydedilmedi."))
        self.studio.pages.setCurrentWidget(page)

    def end_recording(self, reason=""):
        if self.recording is None:
            return
        self.finish_recording([], closed=not self.connected, broken=bool(reason))
        if reason:
            self.status.setText(reason, True)
            self.studio.recording_page.show_notice(tr("Kayıt durdu: {}", reason))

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
        busy = self.busy()
        draft = getattr(self.studio, "recording_page", None)
        busy = busy or bool(draft and draft.running)
        self.record_btn.setEnabled(not busy)
        ready = self.connected if self.engine == "web" else bool(self.window_choice.currentText().strip())
        for control in (self.scan_btn, self.live_btn):
            control.setEnabled(ready and not busy)
        self.pick_btn.setEnabled((ready or self.engine == "windows") and not busy)
        live = self.mode == "live" or self.live_after_pick
        name = tr("Canlı") if self.compact else tr("Canlı Tarama")
        self.live_btn.setText(name + tr(": açık") if live else name)
        set_flag(self.live_btn, "live", live)
        self.live_strip.run(live)
        picking = self.mode == "pick" and not self.live_after_pick
        self.pick_btn.setText(tr("İptal") if picking and self.compact else tr("Seçimi iptal et") if picking else
                              tr("Seç") if self.compact else tr("Tıklayarak Seç"))
        set_flag(self.pick_btn, "active", picking)
        collecting = self.mode == "collect"
        self.collect_btn.setVisible(self.engine == "web")
        self.collect_btn.setEnabled(ready and not busy)
        self.collect_btn.setText((tr("Bitir ({})", len(self.collected)) if self.compact else tr("Seçimi bitir ({})", len(self.collected))) if collecting else
                                 tr("Çoklu") if self.compact else tr("Çoklu Seç"))
        set_glyph(self.collect_btn, "stop" if collecting else "collect")
        set_flag(self.collect_btn, "active", collecting)
        self.record_btn.setText(tr("Kaydı durdur") if self.mode == "record" else tr("Yeni kayıt başlat") if draft and draft.afresh else
                                tr("Kayda devam et") if draft and draft.steps else tr("Kaydı başlat"))
        set_glyph(self.record_btn, "stop" if self.mode == "record" else "record")
        self.open_btn.setEnabled(not busy and self.mode != "record")
        shut, linked = self.closable(), choice(self.studio.settings, "web_connect") != "own" or bool(self.endpoint.text().strip())
        self.open_btn.setText((tr("Ayrıl") if linked else tr("Kapat")) if shut else tr("Bağlan") if self.endpoint.text().strip() else tr("Aç"))
        self.open_btn.setToolTip((tr("Tarayıcına dokunmadan bağlantıyı bırakır") if linked else tr("Xtudio’nun açtığı tarayıcı penceresini kapatır")) if shut else
                                 tr("Yazdığın adrese aynı pencerede gider") if self.connected else tr("Adresi tarayıcıda açar"))
        set_glyph(self.open_btn, "close" if shut else "arrow")
        locator = self.selection()
        unique = bool(locator and locator in self.entry().get("locators", []))
        node = self.node()
        panel = self.panel
        for control in (panel.highlight_btn, panel.run_btn, panel.refresh_btn):
            control.setEnabled((unique or node is not None and self.entry() is None) and not busy)
        panel.refresh_btn.setVisible(self.entry() is not None)
        panel.add_btn.setEnabled((unique or node is not None and self.entry() is None) and not busy)
        panel.draft_btn.setVisible(self.engine == "web" and self.entry() is not None)
        panel.draft_btn.setEnabled(unique and not busy)
        panel.validate_btn.setEnabled(bool(locator) and not busy)
        panel.start_page.setVisible(self.start_page_offered() and self.entry() is not None)
        count = len(self.navigation.chosen())
        several = count > 1
        self.group_btn.setText(tr("Grupla ({})", count) if several else tr("Yeni grup"))
        self.delete_btn.setText(tr("Sil ({})", count) if several else tr("Sil"))
        for control in (self.up_btn, self.down_btn, self.rename_btn):
            control.setEnabled(node is not None and not several)
        self.delete_btn.setEnabled(node is not None)
        self.studio.update_guide()
        panel.show_stage((2 if self.entries else 1) if ready else 0, self.engine == "windows")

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
