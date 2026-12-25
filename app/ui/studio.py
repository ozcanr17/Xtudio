"""Single-window test automation workspace."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QFileSystemWatcher, QProcess, QProcessEnvironment, QSettings, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog,
    QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSplitter, QStackedWidget, QTableWidget, QTabWidget, QTextBrowser, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.bootstrap import ROOT
from app.libraries import create_library, generate_components
from app.project import FOLDERS, Project, new_id, new_step, read_json, slug
from app.web_catalog import display_name
from .browser_preferences import StudioPreferences
from .editors import CaseEditor, DocumentEditor, SuiteEditor
from .footer import FooterBar
from .frame import WindowCaption, native_resize_edge
from .step_table import StepTable
from .step_view import kind as step_kind
from .guidance import WorkState, guide
from .inspector import Inspector
from .recording import RecordingPage
from .labels import STATUS_NAMES
from .theme import DEFAULT_FONT_SIZE, DEFAULT_WINDOW, PALETTES, SCALES, apply_palette, icon, load_typography, stylesheet
from .widgets import CodeEdit, button, choose_screenshot, combo, fit_table_rows, heading, muted, paint_glyph, set_flag, set_glyph
from .workspace import Workspace

ROLE = Qt.ItemDataRole.UserRole
INVALID_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError)


def application_python():
    python = Path(sys.executable)
    console = python.with_name("python.exe")
    return str(console if python.name == "pythonw.exe" and console.is_file() else python)


def startup_screen():
    primary = QApplication.primaryScreen()
    if os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") != "1":
        return primary
    edge = primary.geometry().right()
    right = [screen for screen in QApplication.screens() if screen.geometry().left() > edge]
    return min(right, key=lambda screen: screen.geometry().left(), default=primary)


class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings()
        self.project = None
        self.process_id = os.getpid()
        self.demo_desktop = None
        self.last_report = None
        self.active_case = None
        self.run_state = "Idle"
        self.run_results = {}
        self.buffer = b""
        self.closing = False
        self.task_started = 0.0
        self.actions = []
        self.project_actions = []
        self.run_actions = []
        self.setObjectName("studio")
        self.setWindowTitle("RPA Studio X")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setMinimumSize(820, 520)
        screen = startup_screen().availableGeometry()
        self.resize(min(DEFAULT_WINDOW[0], screen.width()), min(DEFAULT_WINDOW[1], screen.height()))
        self.setDockOptions(QMainWindow.DockOption.AllowNestedDocks | QMainWindow.DockOption.AllowTabbedDocks)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("editors")
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self.pin_workspace)
        self.tabs.currentChanged.connect(self.editor_changed)
        self.tabs.tabCloseRequested.connect(self.close_editor)
        self.blank = Workspace(self)
        self.tabs.addTab(self.blank, "Test listesi")
        self.tabs.tabBar().setTabButton(0, self.tabs.tabBar().ButtonPosition.RightSide, None)
        self.setup_docks()
        self.inspector = Inspector(self)
        self.inspector.resources_changed.connect(self.refresh_project)
        self.setup_menu()
        self.setup_shell()

        self.watcher = QFileSystemWatcher(self)
        self.refresh_timer = QTimer(self, interval=320, singleShot=True)
        self.refresh_timer.timeout.connect(self.refresh_project)
        self.watcher.directoryChanged.connect(lambda _: self.refresh_timer.start())
        self.autosave = QTimer(self, interval=1300, singleShot=True)
        self.autosave.timeout.connect(self.autosave_editors)
        self.worker = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONUNBUFFERED", "1")
        environment.insert("PYTHONIOENCODING", "utf-8")
        environment.insert("RPA_STUDIO_HIGHLIGHT", "1")
        self.worker.setProcessEnvironment(environment)
        self.worker.setWorkingDirectory(str(ROOT))
        self.worker.readyReadStandardOutput.connect(self.read_events)
        self.worker.readyReadStandardError.connect(self.read_console)
        self.worker.errorOccurred.connect(self.process_error)
        self.worker.finished.connect(self.process_finished)
        self.stop_timer = QTimer(self, interval=6500, singleShot=True)
        self.stop_timer.timeout.connect(self.force_stop)
        self.apply_theme(self.settings.value("theme", "Dark"))
        geometry = self.settings.value("window_geometry")
        if geometry:
            self.restoreGeometry(geometry)
        target = startup_screen()
        if target is not QApplication.primaryScreen() and not target.geometry().contains(self.geometry().center()):
            self.move(target.availableGeometry().topLeft())
        state = self.settings.value("object_dock_state")
        if state:
            self.restoreState(state)
        else:
            self.resizeDocks([self.explorer_dock, self.properties_dock], [235, 270], Qt.Orientation.Horizontal)
            for dock in (self.explorer_dock, self.properties_dock):
                dock.hide()
        self.editor_changed()
        self.update_actions()
        self.inspector.url.setFocus()

    def setup_docks(self):
        left = QWidget()
        layout = QVBoxLayout(left)
        layout.setContentsMargins(5, 5, 5, 5)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Proje dosyalarında ara")
        self.filter.textChanged.connect(self.refresh_project)
        layout.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(15)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.file_menu)
        self.tree.itemDoubleClicked.connect(lambda item, _: self.open_item(item))
        self.tree.setAcceptDrops(True)
        self.tree.viewport().installEventFilter(self)
        layout.addWidget(self.tree, 1)
        self.explorer_dock = self.dock("Proje dosyaları", "project_explorer", left, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.properties = QScrollArea()
        self.properties.setWidgetResizable(True)
        self.properties_dock = self.dock("Dosya işlemleri", "properties", self.properties, Qt.DockWidgetArea.RightDockWidgetArea)
        self.output = QTabWidget()
        self.execution_log = QPlainTextEdit(readOnly=True)
        self.execution_log.setMaximumBlockCount(5000)
        self.console = QPlainTextEdit(readOnly=True)
        self.console.setMaximumBlockCount(3500)
        self.problems = QListWidget()
        self.problems.itemDoubleClicked.connect(lambda item: self.open_problem(item.text()))
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(lambda _: self.open_report())
        self.output.addTab(self.execution_log, "İşlem geçmişi")
        self.output.addTab(self.console, "Konsol")
        self.output.addTab(self.problems, "Sorunlar")
        self.output.addTab(self.results, "Sonuçlar")

    def setup_shell(self):
        shell = QWidget()
        shell.setObjectName("studioShell")
        content = QVBoxLayout(shell)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        content.addWidget(self.caption)
        self.pages = QStackedWidget()
        self.recording_page = RecordingPage(self)
        self.tests_page = QSplitter(Qt.Orientation.Vertical)
        self.tests_page.setChildrenCollapsible(False)
        self.tests_page.addWidget(self.tabs)
        self.tests_page.addWidget(self.setup_run_panel())
        self.tests_page.setStretchFactor(0, 1)
        for page in (self.inspector, self.recording_page, self.tests_page):
            self.pages.addWidget(page)
        content.addWidget(self.pages, 1)
        self.footer = FooterBar(self)
        self.footer.triggered.connect(self.follow_guide)
        content.addWidget(self.footer)
        self.setCentralWidget(shell)
        self.caption.navigated.connect(self.pages.setCurrentIndex)
        self.pages.currentChanged.connect(self.page_changed)
        self.caption.select(0)
        self.caption.set_project("")

    def setup_run_panel(self):
        self.history = QWidget()
        history = QVBoxLayout(self.history)
        history.setContentsMargins(16, 4, 16, 8)
        history.setSpacing(4)
        bar = QHBoxLayout()
        self.history_toggle = button("Çalıştırma ayrıntıları", lambda: self.show_history(visible=self.output.isHidden()),
                                     quiet=True, glyph="right")
        bar.addWidget(self.history_toggle)
        self.state_label = muted("Hazır")
        bar.addWidget(self.state_label)
        self.browser_label = muted("")
        bar.addWidget(self.browser_label)
        bar.addStretch()
        self.environment = combo(["local"])
        self.environment.setToolTip("Test ortamı")
        self.environment.setAccessibleName("Test ortamı")
        self.environment.setMaximumWidth(170)
        bar.addWidget(self.environment)
        for action in (self.pause_action, self.stop_action, self.report_action):
            control = QToolButton()
            control.setDefaultAction(action)
            control.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            action.changed.connect(lambda control=control, action=action: control.setVisible(action.isVisible()))
            bar.addWidget(control)
        history.addLayout(bar)
        history.addWidget(self.output, 1)
        self.output.hide()
        self.fit_run_panel()
        return self.history

    def fit_run_panel(self):
        opened = not self.output.isHidden()
        self.history.ensurePolished()
        self.history.layout().invalidate()
        self.history.setMaximumHeight(16777215 if opened else self.history.sizeHint().height())
        if opened and self.output.height() < 120:
            total = max(400, self.tests_page.height())
            self.tests_page.setSizes([round(total * .62), round(total * .38)])

    def page_changed(self, *_):
        index = self.pages.currentIndex()
        self.caption.select(index)
        if self.pages.currentWidget() is not self.tests_page:
            self.explorer_dock.hide()
            self.properties_dock.hide()
        self.update_actions()

    def show_tests(self):
        self.pages.setCurrentWidget(self.tests_page)

    def show_history(self, page=None, visible=True):
        if page is not None:
            self.output.setCurrentWidget(page)
        self.output.setVisible(visible)
        set_glyph(self.history_toggle, "expand" if visible else "right")
        self.fit_run_panel()
        self.show_tests()

    def work_state(self):
        inspector, draft, editor = self.inspector, self.recording_page, self.current_editor()
        page = ("objects", "recording", "tests")[self.pages.currentIndex()]
        entry = inspector.node() if page == "objects" else None
        steps = editor.steps.steps if editor and editor.steps else []
        selected = ""
        if entry:
            selected = display_name(entry)
        elif page == "recording" and 0 <= draft.grid.currentRow() < len(draft.steps):
            row = draft.grid.currentRow()
            selected = f"Adım {row + 1}, {step_kind(draft.steps[row])[0].lower()}"
        elif page == "tests" and steps and editor.steps.current() is not None:
            selected = f"Adım {editor.steps.current() + 1}"
        runnable = isinstance(editor, SuiteEditor) or isinstance(editor, CaseEditor) and (editor.steps is None or bool(steps))
        return WorkState(
            page=page, engine=inspector.engine, connected=inspector.connected, objects=len(inspector.entries),
            mode=inspector.mode, page_name=(entry or {}).get("page_title", ""), selected=selected,
            draft=len(draft.steps), replaying=draft.running,
            test=self.display_title(editor) if isinstance(editor, (CaseEditor, SuiteEditor)) else "",
            steps=len(steps), runnable=runnable, running=self.is_running(), finished=bool(self.run_results),
            code=bool(editor and getattr(editor, "script", None)))

    def update_guide(self, *_):
        if not hasattr(self, "footer") or not hasattr(self, "worker"):
            return
        current = guide(self.work_state())
        self.footer.show_guide(current)
        for control, owner in ((self.inspector.open_btn, "open"), (self.inspector.scan_btn, "scan")):
            set_flag(control, "primary", current.owner == owner and control.isEnabled())

    def follow_guide(self, action):
        {"show_recording": lambda: self.pages.setCurrentWidget(self.recording_page),
         "transfer": self.recording_page.transfer, "run": lambda: self.run(), "stop": self.stop}[action]()

    def show_help(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Kısa yardım")
        dialog.resize(620, 420)
        layout = QVBoxLayout(dialog)
        content = QTextBrowser()
        content.setOpenExternalLinks(True)
        content.setMarkdown(
            "# RPA Studio X\n\n"
            "1. **Nesneler** ekranında web adresini yaz ve **Aç** düğmesine bas.\n"
            "2. **Tara** ile sayfadaki nesneleri listele. **Canlı Tarama** sen gezindikçe listeyi günceller, "
            "**Tıklayarak Seç** tarayıcıda tıkladığın nesneyi seçer.\n"
            "3. **Kayıt** ekranında senaryonu kaydet, adımları düzenle ve taslağı oynat.\n"
            "4. Taslağı teste aktar, **Testler** ekranında çalıştır ve sonucu incele.\n\n"
            "Windows uygulamaları için hedef türünü **Windows penceresi** yap.\n\n"
            f"[Ayrıntılı kullanım kılavuzu]({(ROOT / 'README.md').as_uri()})")
        layout.addWidget(content)
        layout.addWidget(button("Kapat", dialog.accept), alignment=Qt.AlignmentFlag.AlignRight)
        dialog.exec()

    def nativeEvent(self, event_type, message):
        edge = native_resize_edge(self, event_type, message)
        if edge is not None:
            return True, edge
        return super().nativeEvent(event_type, message)

    def dock(self, title, name, widget, area):
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def pin_workspace(self, *_):
        index = self.tabs.indexOf(self.blank) if hasattr(self, "blank") else -1
        if index > 0:
            self.tabs.tabBar().moveTab(index, 0)

    def action(self, label, callback, shortcut=None, glyph=None, group=None):
        action = QAction(label, self)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            self.addAction(action)
        self.actions.append((action, glyph, callback))
        if group is not None:
            group.append(action)
        return action

    def setup_menu(self):
        file = QMenu("Proje işlemleri", self)
        settings_menu = QMenu("Komutlar", self)
        view = settings_menu.addMenu("Görünüm")
        project = settings_menu.addMenu("Proje")
        test = settings_menu.addMenu("Test")
        tools = settings_menu.addMenu("Araçlar")
        edit = settings_menu.addMenu("Düzenle")
        help = QMenu("Yardım", self)
        new = self.action("Yeni proje", self.new_project, "Ctrl+Shift+N", "project")
        open_file = self.action("Proje aç", self.choose_project, "Ctrl+O", "open")
        save = self.action("Kaydet", self.save_current, "Ctrl+S", "save", self.project_actions)
        new_case = self.action("Yeni test", self.new_case, "Ctrl+N", "add", self.project_actions)
        inspect = self.action("Nesneler", self.show_inspector, "Ctrl+I", "inspect")
        self.action("Canlı Tarama", lambda: self.capture_objects("live"), "Ctrl+2")
        self.action("Tıklayarak Seç", lambda: self.capture_objects("pick"), "Ctrl+1")
        capture = self.action("Görüntü yakala", self.capture_image, "Ctrl+Shift+C", "capture", self.project_actions)
        record = self.action("İşlemleri kaydet", self.record, "Ctrl+Shift+R", "record")
        run = self.action("Testi çalıştır", self.run, "F5", "run", self.run_actions)
        debug = self.action("Hata ayıkla", self.debug, "F6", "debug", self.run_actions)
        self.pause_action = self.action("Duraklat", self.pause, "F8", "pause")
        self.stop_action = self.action("Durdur", self.stop, "Shift+F5", "stop")
        self.step_action = self.action("Sonraki adım", self.step_over, "F10")
        self.report_action = self.action("Son raporu aç", self.open_report)
        file.addActions([new, open_file])
        self.recents = file.addMenu("Son projeler")
        self.recents.aboutToShow.connect(self.recent_menu)
        file.addAction(self.action("Örnek projeyi aç", self.demo_project))
        file.addSeparator()
        file.addActions([save, self.action("Tümünü kaydet", self.save_all, "Ctrl+Shift+S", group=self.project_actions)])
        file.addSeparator()
        file.addAction(self.action("ZIP içe aktar", self.import_zip))
        self.export_project_action = self.action("ZIP olarak dışa aktar", self.export_zip, group=self.project_actions)
        self.backup_action = self.action("Raporlarla yedekle", lambda: self.export_zip(True), group=self.project_actions)
        file.addActions([self.export_project_action, self.backup_action])
        file.addSeparator()
        libraries = file.addMenu("Kütüphaneler")
        environments = file.addMenu("Ortamlar")
        images = file.addMenu("Görüntü kaynakları")
        file.addAction(self.action("Projeyi doğrula", self.validate_project, "Ctrl+Shift+V", group=self.project_actions))
        file.addMenu(settings_menu)
        file.addMenu(help)
        file.addSeparator()
        file.addAction(self.action("Projeyi kapat", self.close_project, group=self.project_actions))
        file.addAction(self.action("Çıkış", self.close, "Alt+F4"))
        edit.addAction(self.action("Geri al", self.undo, "Ctrl+Z", group=self.project_actions))
        edit.addAction(self.action("Yinele", self.redo, "Ctrl+Y", group=self.project_actions))
        edit.addAction(self.action("Projede ara", self.find, "Ctrl+Shift+F", group=self.project_actions))
        edit.addAction(self.action("Komut ara", self.palette, "Ctrl+P"))
        project.addAction(self.action("Proje ayarları", lambda: self.open_editor("project.json"), group=self.project_actions))
        project.addAction(self.action("Projeyi yeniden adlandır", self.rename_project, group=self.project_actions))
        project.addAction(self.action("Projeyi çoğalt", self.duplicate_project, group=self.project_actions))
        environments.addAction(self.action("Yeni ortam", self.new_environment, group=self.project_actions))
        project.addAction(self.action("Dosyaları yenile", self.refresh_project, "Ctrl+R", group=self.project_actions))
        test.addActions([new_case])
        test.addAction(self.action("Yeni Python testi", lambda: self.new_case(mode="python"), group=self.project_actions))
        test.addAction(self.action("Yeni test paketi", self.new_suite, group=self.project_actions))
        test.addSeparator()
        test.addActions([run, debug, self.pause_action, self.step_action, self.stop_action])
        for label, callback in (("Arka planda çalıştır", lambda: self.run(headless=True)),
                                ("Seçili adımları çalıştır", lambda: self.run(partial="selection")),
                                ("Seçili adımdan başlat", lambda: self.run(partial="from")),
                                ("Seçili testleri çalıştır", lambda: self.run(partial="cases")),
                                ("Testi yinele", self.repeat_run), ("Başarısız testleri yinele", self.rerun)):
            test.addAction(self.action(label, callback, group=self.run_actions))
        tools.addActions([inspect, record])
        self.component_library_action = self.action(
            "Nesne kütüphanesi oluştur", self.generate_library, group=self.project_actions)
        libraries.addAction(self.action("Yeni kütüphane", self.new_library, group=self.project_actions))
        libraries.addAction(self.component_library_action)
        images.addAction(capture)
        for label, callback in (("Ekran bölgesi seç", lambda: self.capture_image(True)),
                                ("Yeni dinamik bölge", self.new_region), ("Görsel içe aktar", self.import_image)):
            images.addAction(self.action(label, callback, group=self.project_actions))
        tools.addAction(self.action("Kayıtlı öğeleri doğrula", self.validate_objects, group=self.project_actions))
        tools.addSeparator()
        tools.addAction(self.action("Web örneğini aç", self.open_demo_web))
        tools.addAction(self.action("Windows örneğini aç", self.open_demo_windows))
        for dock in (self.explorer_dock, self.properties_dock):
            view.addAction(dock.toggleViewAction())
        view.addSeparator()
        view.addAction(self.action("Yazı tipi ve ölçek…", self.appearance))
        view.addAction(self.action("Koyu tema", lambda: self.apply_theme("Dark")))
        view.addAction(self.action("Açık tema", lambda: self.apply_theme("Light")))
        help.addAction(self.action("Kısa yardım", self.show_help))
        help.addAction(self.action("Kullanım kılavuzu", lambda: self.open_external(ROOT / "README.md"), "F1"))
        help.addAction(self.action("Tanılama", self.diagnostics))
        self.caption = WindowCaption(self, file, self.open_settings, ("Nesneler", "Kayıt", "Testler"))

    def apply_theme(self, name):
        if name not in PALETTES:
            name = "Dark"
        application = QApplication.instance()
        scale = self.settings.value("ui_scale", 100, type=int)
        scale = scale if scale in SCALES else 100
        size = max(10, min(19, self.settings.value("ui_font_size", DEFAULT_FONT_SIZE, type=int)))
        medium = self.settings.value("ui_font_medium", False, type=bool)
        application.setProperty("studio_scale", scale)
        load_typography(application, size, scale, medium)
        apply_palette(application, name)
        application.setStyleSheet(stylesheet(name, scale, size))
        for table in self.findChildren(QTableWidget):
            table.fit() if isinstance(table, StepTable) else fit_table_rows(table)
        for editor in self.findChildren(CodeEdit):
            editor.apply_scale()
        self.settings.setValue("theme", name)
        palette = PALETTES[name]
        self.caption.apply_colors()
        self.footer.apply_colors()
        self.inspector.panel.apply_colors()
        for control in self.findChildren(QPushButton):
            paint_glyph(control)
        self.fit_run_panel()
        roles = {"record": "error", "run": "success", "stop": "error"}
        for action, glyph, _ in self.actions:
            if glyph:
                action.setIcon(icon(glyph, palette[roles.get(glyph, "muted")]))

    def open_settings(self):
        StudioPreferences(self).exec()

    def appearance(self):
        StudioPreferences(self, section=2).exec()

    def open_external(self, path):
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))

    def message(self, content, error=False):
        if error:
            self.console.appendPlainText(str(content))
            self.footer.message(str(content).splitlines()[0], 8000, True)
            QMessageBox.warning(self, "RPA Studio X", str(content))
        else:
            self.footer.message(str(content))

    def call(self, callback):
        try:
            return callback()
        except INVALID_ERRORS as exc:
            self.message(exc, True)
            return None

    def prompt(self, title, label, value=""):
        text, accepted = QInputDialog.getText(self, title, label, text=value)
        return text.strip() if accepted else ""

    def choose_project(self):
        folder = QFileDialog.getExistingDirectory(self, "Açılacak proje klasörünü seçin")
        if folder:
            self.open_project(folder)

    def new_project(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Yeni proje")
        dialog.resize(560, 235)
        layout = QVBoxLayout(dialog)
        layout.addWidget(heading("Yeni proje"))
        form = QFormLayout()
        name = QLineEdit()
        name.setObjectName("projectName")
        name.setPlaceholderText("Örnek: Sipariş kontrolleri")
        form.addRow("Proje adı", name)
        directory = QLineEdit(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
        directory.setObjectName("projectFolder")
        destination = QHBoxLayout()
        destination.addWidget(directory, 1)

        def browse():
            folder = QFileDialog.getExistingDirectory(dialog, "Projeyi kaydedeceğiniz klasörü seçin", directory.text())
            if folder:
                directory.setText(folder)

        destination.addWidget(button("Gözat", browse))
        form.addRow("Üst klasör", destination)
        layout.addLayout(form)
        feedback = muted("")
        feedback.setWordWrap(True)
        layout.addWidget(feedback)
        layout.addStretch()
        bar = QHBoxLayout()
        bar.addStretch()
        bar.addWidget(button("Vazgeç", dialog.reject))

        def create():
            try:
                if not directory.text().strip():
                    raise ValueError("Projeyi kaydedeceğiniz klasörü seçin.")
                title = name.text().strip()
                project = Project.create(Path(directory.text().strip()) / slug(title), title)
            except INVALID_ERRORS as exc:
                feedback.setText(str(exc))
                return
            dialog.accept()
            self.open_project(project.root)

        create_btn = button("Projeyi oluştur", create, primary=True)
        create_btn.setDefault(True)
        create_btn.setEnabled(False)
        name.textChanged.connect(lambda value: create_btn.setEnabled(bool(value.strip())))
        bar.addWidget(create_btn)
        layout.addLayout(bar)
        name.setFocus()
        dialog.exec()

    def open_project(self, root):
        candidate = self.call(lambda: Project(root))
        if candidate is None:
            return
        if self.project is not None and not self.close_project():
            return
        self.project = candidate
        recent = self.settings.value("recent", [], type=list)
        self.settings.setValue("recent", [str(candidate.root), *(path for path in recent if path != str(candidate.root))][:12])
        self.caption.set_project(candidate.name)
        self.setWindowTitle(f"{candidate.name}  ·  RPA Studio X")
        self.inspector.set_project(candidate, self.demo_url())
        self.refresh_project()
        self.update_actions()
        self.message(f"Proje açıldı · {candidate.name}")

    def is_running(self):
        return hasattr(self, "worker") and self.worker.state() != QProcess.ProcessState.NotRunning

    def close_project(self):
        if not self.project:
            return True
        if self.is_running():
            self.message("Stop the active run before closing the project.", True)
            return False
        if not self.save_all():
            answer = QMessageBox.question(self, "Discard unsaved edits", "Some files could not be saved. Discard unsaved edits?")
            if answer != QMessageBox.StandardButton.Yes:
                return False
        while self.tabs.count() > 1:
            editor = self.tabs.widget(1)
            self.tabs.removeTab(1)
            editor.deleteLater()
        self.project = None
        self.active_case = self.last_report = None
        self.run_results.clear()
        self.caption.set_project("")
        self.browser_label.clear()
        self.properties_dock.hide()
        self.inspector.set_project(None)
        self.inspector.set_test_context("", False)
        self.setWindowTitle("RPA Studio X")
        self.refresh_project()
        self.update_actions()
        return True

    def recent_menu(self):
        self.recents.clear()
        recent = [path for path in self.settings.value("recent", [], type=list)
                  if (Path(path) / "project.json").is_file()]
        for directory in recent:
            self.recents.addAction(directory, lambda path=directory: self.open_project(path))
        if not recent:
            self.recents.addAction("Son proje bulunamadı").setEnabled(False)

    def refresh_project(self):
        self.blank.update_workspace()
        expanded = {self.tree.topLevelItem(index).text(0) for index in range(self.tree.topLevelItemCount())
                    if self.tree.topLevelItem(index).isExpanded()}
        selected = self.tree.currentItem().data(0, ROLE) if self.tree.currentItem() else None
        self.tree.clear()
        if not self.project:
            if self.watcher.directories():
                self.watcher.removePaths(self.watcher.directories())
            return
        query = self.filter.text().strip().casefold()
        watch = {str(self.project.root)}
        for category, prefix in FOLDERS.items():
            base = self.project.path(prefix)
            item = QTreeWidgetItem(self.tree, [category])
            item.setData(0, ROLE, prefix)
            directories = {base: item}
            if base.is_dir():
                watch.add(str(base))
            for path in sorted(base.rglob("*"), key=lambda value: (not value.is_dir(), str(value).casefold())):
                if any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(base).parts):
                    continue
                if not path.resolve().is_relative_to(self.project.root):
                    continue
                if path.is_dir():
                    watch.add(str(path))
                    if not query:
                        sub = QTreeWidgetItem(directories.get(path.parent, item), [path.name])
                        sub.setData(0, ROLE, self.project.relative(path))
                        directories[path] = sub
                elif path.is_file():
                    if query and query not in path.relative_to(base).as_posix().casefold():
                        continue
                    shown = path.name
                    if path.suffix == ".json" and category in {"Test Cases", "Test Suites", "Web Objects",
                                                                "Windows Objects", "Vision Objects", "Images", "Regions"}:
                        try:
                            metadata = read_json(path)
                            shown = metadata.get("name") or metadata.get("key") or shown
                        except INVALID_ERRORS:
                            pass
                    child = QTreeWidgetItem(directories.get(path.parent, item), [shown])
                    relative = self.project.relative(path)
                    child.setData(0, ROLE, relative)
                    child.setToolTip(0, relative)
                    if relative == selected:
                        self.tree.setCurrentItem(child)
            item.setExpanded(bool(query) or category in expanded or (not expanded and category == "Test Cases"))
            if query and not item.childCount():
                item.setHidden(True)
        current = set(self.watcher.directories())
        if current - watch:
            self.watcher.removePaths(list(current - watch))
        if watch - current:
            self.watcher.addPaths(list(watch - current))
        environments = ["local", *(path.stem for path in self.project.path("variables/environments").glob("*.json")
                                   if path.stem != "local")]
        previous = self.environment.currentText()
        self.environment.clear()
        self.environment.addItems(environments)
        self.environment.setCurrentText(previous if previous in environments else "local")

    def open_item(self, item):
        relative = item.data(0, ROLE)
        if relative and self.project.path(relative).is_file():
            self.open_editor(relative)

    def open_editor(self, relative):
        if not self.project:
            return None
        for index in range(1, self.tabs.count()):
            existing = self.tabs.widget(index)
            if existing.relative == relative:
                self.tabs.setCurrentIndex(index)
                self.show_tests()
                return existing

        def open_path():
            path = self.project.path(relative)
            if relative.startswith("test_cases/") and path.suffix == ".json":
                editor = CaseEditor(self.project, relative, inspect=self.show_inspector, run=self.run, inspector=self.inspector)
            elif relative.startswith("test_suites/") and path.suffix == ".json":
                editor = SuiteEditor(self.project, relative, run=self.run)
            elif path.suffix in {".zip", ".xml"}:
                self.open_external(path)
                return None
            else:
                editor = DocumentEditor(self.project, relative)
            editor.changed.connect(lambda: self.document_changed(editor))
            if editor.steps:
                editor.steps.edited.connect(self.update_actions)
                editor.steps.selection_changed.connect(self.update_guide)
            index = self.tabs.addTab(editor, self.display_title(editor))
            self.tabs.setTabToolTip(index, relative)
            self.tabs.setCurrentIndex(index)
            self.show_tests()
            return editor

        return self.call(open_path)

    @staticmethod
    def display_title(editor):
        return getattr(editor, "data", {}).get("name") or Path(editor.relative).name

    def document_changed(self, editor):
        index = self.tabs.indexOf(editor)
        if index >= 0:
            self.tabs.setTabText(index, self.display_title(editor) + (" •" if editor.dirty else ""))
        if editor.dirty:
            self.autosave.start()

    def current_editor(self):
        page = self.tabs.currentWidget()
        return page if hasattr(page, "relative") else None

    def editor_changed(self, *_):
        if not hasattr(self, "properties"):
            return
        editor = self.current_editor()
        blank = QWidget()
        form = QVBoxLayout(blank)
        form.setContentsMargins(10, 10, 10, 10)
        if isinstance(editor, CaseEditor):
            self.active_case = editor
            form.addWidget(muted("Bir adımı düzenlemek için test listesindeki satıra çift tıklayın."))
        elif editor:
            form.addWidget(heading(Path(editor.relative).stem))
            form.addWidget(muted(editor.relative))
            if editor.relative.startswith("objects/"):
                form.addWidget(button("Inspect live target", self.show_inspector))
            if editor.relative.startswith("images/") and editor.relative.endswith(".json"):
                form.addWidget(button("Görseli eşleştir", lambda: self.test_image(editor.relative), primary=True))
                form.addWidget(button("Görseli aç", lambda: self.open_pattern_image(editor.relative)))
            if editor.relative.startswith("regions/") and editor.relative.endswith(".json"):
                form.addWidget(button("Bölgeyi göster", lambda: self.highlight_region(editor.relative)))
        else:
            form.addWidget(muted("Open a project resource to see its properties."))
        form.addStretch()
        self.properties.setWidget(blank)
        if editor and editor.relative.startswith(("images/", "regions/")):
            self.properties_dock.show()
        if hasattr(self, "worker"):
            self.update_actions()

    def save_editor(self, editor, quiet=False):
        if editor is None or not editor.dirty:
            return True
        try:
            editor.save()
            if editor.relative == "project.json":
                self.project.metadata = Project(self.project.root).metadata
                self.caption.set_project(self.project.name)
                self.setWindowTitle(f"{self.project.name}  ·  RPA Studio X")
            if not quiet:
                self.message("Saved " + editor.relative)
            return True
        except INVALID_ERRORS as exc:
            self.footer.message(f"{editor.relative}: {exc}", 5000, True)
            if not quiet:
                self.message(exc, True)
            return False

    def autosave_editors(self):
        if self.settings.value("autosave", True, type=bool):
            for index in range(1, self.tabs.count()):
                self.save_editor(self.tabs.widget(index), quiet=True)

    def save_current(self):
        return self.save_editor(self.current_editor())

    def save_all(self):
        return all([self.save_editor(self.tabs.widget(index)) for index in range(1, self.tabs.count())])

    def reload_editors(self, files):
        for index in range(1, self.tabs.count()):
            editor = self.tabs.widget(index)
            script = getattr(editor, "script", None)
            source = getattr(editor, "data", {}).get("script") if script is not None else editor.relative
            view = script if script is not None else getattr(editor, "text", None)
            if source in files and view is not None:
                view.setPlainText(self.project.path(source).read_text(encoding="utf-8-sig"))
                editor.saved()

    def close_editor(self, index):
        if index <= 0:
            return
        page = self.tabs.widget(index)
        if self.save_editor(page):
            if page == self.active_case:
                self.active_case = None
            self.tabs.removeTab(index)
            page.deleteLater()

    def _resource(self, label, creator):
        if not self.project:
            return
        name = self.prompt("Yeni kayıt", label)
        if name:
            relative = self.call(lambda: creator(name))
            if relative:
                self.refresh_project()
                self.open_editor(relative)

    def new_case(self, mode="steps", folder="test_cases"):
        if isinstance(mode, bool):
            mode = "steps"
        self._resource("Test adı", lambda value: self.project.create_case(value, mode, folder))

    def new_suite(self):
        self._resource("Suite name", self.project.create_suite)

    def new_library(self):
        self._resource("Library name", lambda name: create_library(self.project, name))

    def generate_library(self):
        relative = self.call(lambda: generate_components(self.project))
        if relative:
            self.refresh_project()
            self.open_editor(relative)

    def new_environment(self):
        def create(name):
            relative = self.project.allocate("variables/environments", name)
            self.project.save(relative, {})
            return relative
        self._resource("Environment name", create)

    def rename_project(self):
        name = self.prompt("Projeyi yeniden adlandır", "Project name", self.project.name)
        if name:
            def rename():
                self.project.rename(name)
                self.caption.set_project(self.project.name)
                self.setWindowTitle(f"{self.project.name}  ·  RPA Studio X")
            self.call(rename)

    def duplicate_project(self):
        folder = QFileDialog.getExistingDirectory(self, "Select parent for duplicated project")
        if not folder:
            return
        name = self.prompt("Projeyi çoğalt", "New name", f"{self.project.name} Copy")
        if name and self.save_all():
            from app.project import slug
            def duplicate():
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "project.zip"
                    self.project.export(path)
                    copy = Project.import_zip(path, Path(folder) / slug(name))
                    copy.save("project.json", {**copy.metadata, "id": new_id(), "name": name})
                    self.open_project(copy.root)
            self.call(duplicate)

    def import_zip(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import automation project", filter="Projects (*.zip)")
        if path:
            folder = QFileDialog.getExistingDirectory(self, "Select parent folder for extracted project")
            if folder:
                target = Path(folder) / Path(path).stem
                result = self.call(lambda: Project.import_zip(path, target))
                if result:
                    self.open_project(result.root)

    def export_zip(self, include_outputs=False):
        if not self.save_all():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export automation project",
                                            str(self.project.root.parent / (self.project.root.name + ".zip")),
                                            "Projects (*.zip)")
        if path:
            self.call(lambda: (self.project.export(path, include_outputs), self.message(f"Exported {path}")))

    def validate_project(self):
        if self.save_all():
            issues = self.call(self.project.validate)
            if issues is not None:
                self.show_problems(issues or ["No project validation issues found."])

    def show_problems(self, entries):
        self.problems.clear()
        self.problems.addItems(entries)
        self.show_history(self.problems)

    def open_problem(self, text):
        relative, _, _ = text.partition(":")
        if self.project and self.call(lambda: self.project.path(relative).is_file()):
            self.open_editor(relative)

    def find(self):
        needle = self.prompt("Projede ara", "Search text")
        if needle:
            self.search(needle)

    def search(self, needle, usages=False):
        results = self.call(lambda: [f"{path}:{line}: {text}" for path, line, text
                                     in self.project.search(needle, references=usages)])
        if results is not None:
            self.show_problems(results or ["No matching references found."])

    def palette(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Komut ara")
        dialog.resize(450, 350)
        layout = QVBoxLayout(dialog)
        field = QLineEdit()
        field.setPlaceholderText("Search commands")
        listing = QListWidget()
        layout.addWidget(field)
        layout.addWidget(listing)
        available = {action.text(): action for action, _, _ in self.actions if action.isEnabled()}

        def populate(text):
            listing.clear()
            listing.addItems([name for name in available if text.casefold() in name.casefold()])
            if listing.count():
                listing.setCurrentRow(0)

        def activate(*_):
            item = listing.currentItem()
            if item:
                dialog.accept()
                QTimer.singleShot(0, available[item.text()].trigger)

        field.textChanged.connect(populate)
        field.returnPressed.connect(activate)
        listing.itemActivated.connect(activate)
        populate("")
        dialog.exec()

    def undo(self):
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QPlainTextEdit)):
            focus.undo()
        elif self.pages.currentWidget() is self.inspector:
            self.inspector.undo_catalog()
        elif self.pages.currentWidget() is self.recording_page:
            self.recording_page.undo()
        elif isinstance(self.current_editor(), CaseEditor) and self.current_editor().steps:
            self.current_editor().steps.undo()

    def redo(self):
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QPlainTextEdit)):
            focus.redo()
        elif self.pages.currentWidget() is self.inspector:
            self.inspector.redo_catalog()
        elif self.pages.currentWidget() is self.recording_page:
            self.recording_page.redo()
        elif isinstance(self.current_editor(), CaseEditor) and self.current_editor().steps:
            self.current_editor().steps.redo()

    def file_menu(self, position):
        item = self.tree.itemAt(position)
        if not item or not self.project:
            return
        relative = item.data(0, ROLE)
        path = self.project.path(relative)
        menu = QMenu(self)
        if path.is_dir():
            if relative.startswith("test_cases"):
                menu.addAction("Yeni test", lambda: self.new_case(folder=relative))
            if relative == "images":
                menu.addAction("Görsel içe aktar", self.import_image)
            if relative == "libraries":
                menu.addAction("New library", self.new_library)
            if relative == "test_suites":
                menu.addAction("Yeni test paketi", self.new_suite)
            menu.addAction("Klasörü aç", lambda: self.open_external(path))
        elif path.is_file():
            menu.addAction("Open", lambda: self.open_editor(relative))
            menu.addAction("Kullanıldığı yerleri bul", lambda: self.search(relative, True))
            menu.addAction("Çoğalt", lambda: self.mutate_resource("duplicate", relative))
            menu.addAction("Yeniden adlandır veya taşı", lambda: self.mutate_resource("move", relative))
            menu.addAction("Sil", lambda: self.mutate_resource("delete", relative))
        menu.exec(self.tree.viewport().mapToGlobal(position))

    def mutate_resource(self, operation, relative):
        if not self.save_all():
            return
        project = self.project
        if operation == "move":
            destination = self.prompt("Move resource", "New project-relative path", relative)
            if not destination or destination == relative:
                return
            callback = lambda: (project.move(relative, destination), destination)[1]
        elif operation == "delete":
            if QMessageBox.question(self, "Delete resource", f"Delete {relative}?") != QMessageBox.StandardButton.Yes:
                return
            callback = lambda: (project.delete(relative), "")[1]
        else:
            callback = lambda: project.duplicate(relative)
        target = self.call(callback)
        if target is not None:
            for index in range(self.tabs.count() - 1, 0, -1):
                if self.tabs.widget(index).relative == relative and operation != "duplicate":
                    self.close_editor(index)
            self.refresh_project()
            if target:
                self.open_editor(target)

    def eventFilter(self, watched, event):
        if hasattr(self, "tree") and watched == self.tree.viewport() and self.project:
            if event.type() in {QEvent.Type.DragEnter, QEvent.Type.DragMove} and event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
            if event.type() == QEvent.Type.Drop and event.mimeData().hasUrls():
                for url in event.mimeData().urls():
                    if url.isLocalFile():
                        self.call(lambda: self.project.import_image(url.toLocalFile()))
                self.refresh_project()
                event.acceptProposedAction()
                return True
        return super().eventFilter(watched, event)

    def update_actions(self):
        running = self.is_running()
        enabled = self.project is not None
        for action in self.project_actions:
            action.setEnabled(enabled)
        for action in self.run_actions:
            action.setEnabled(enabled and not running)
        self.pause_action.setEnabled(running and self.run_state != "Stopping")
        self.pause_action.setText("Devam et" if self.run_state == "PAUSED" else "Duraklat")
        self.stop_action.setEnabled(running and self.run_state != "Stopping")
        self.step_action.setEnabled(running and self.run_state == "PAUSED")
        self.pause_action.setVisible(running)
        self.stop_action.setVisible(running)
        self.report_action.setVisible(self.last_report is not None)
        self.environment.setVisible(enabled)
        for index in range(1, self.tabs.count()):
            editor = self.tabs.widget(index)
            if isinstance(editor, CaseEditor):
                editor.run_btn.setEnabled(not running and (editor.steps is None or bool(editor.steps.steps)))
                editor.inspect_btn.setEnabled(not running)
            elif isinstance(editor, SuiteEditor):
                editor.run_btn.setEnabled(not running)
        self.update_guide()

    def run(self, *, debug=False, headless=False, partial=None, repeat=1, report=None):
        if not self.project or self.is_running() or not self.save_all():
            return
        editor = self.current_editor() or self.active_case
        arguments = ["-m", "automation", "run", "--events", "--project", str(self.project.root)]
        if report:
            arguments.extend(["--rerun", str(report)])
        elif partial == "cases":
            files = [item.data(0, ROLE) for item in self.tree.selectedItems()]
            files = [file for file in files if file.startswith("test_cases/") and file.endswith(".json")]
            if not files:
                self.message("Select one or more case files in Project Explorer.")
                return
            for file in files:
                arguments.extend(["--test-case", file])
        elif isinstance(editor, SuiteEditor):
            arguments.extend(["--suite", editor.relative])
        elif isinstance(editor, CaseEditor):
            arguments.extend(["--test-case", editor.relative])
            if partial:
                chosen = editor.steps.selected() if editor.steps else []
                if not chosen:
                    self.message("Select at least one structured test step.")
                    return
                if partial == "from":
                    arguments.extend(["--from-step", str(chosen[0] + 1)])
                else:
                    for row in chosen:
                        arguments.extend(["--step", str(row + 1)])
        else:
            self.message("Çalıştırmak için Testler bölümünden bir test veya test paketi açın.")
            return
        if self.environment.currentText() != "local" or not isinstance(editor, SuiteEditor):
            arguments.extend(["--environment", self.environment.currentText()])
        if debug:
            arguments.append("--debug")
        if headless:
            arguments.append("--headless")
        if repeat > 1:
            arguments.extend(["--repeat", str(repeat)])
        self.buffer = b""
        self.execution_log.clear()
        self.console.clear()
        self.results.clear()
        self.run_results.clear()
        self.last_report = None
        for index in range(1, self.tabs.count()):
            page = self.tabs.widget(index)
            if page.steps:
                page.steps.results.clear()
                page.steps.refresh()
        self.show_history(self.execution_log)
        self.run_state = "Starting"
        self.state_label.setText("Başlatılıyor")
        self.task_started = time.monotonic()
        environment = self.worker.processEnvironment()
        if self.settings.value("web_right_monitor", False, type=bool) or os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1":
            environment.insert("RPA_STUDIO_TEST_RIGHT_MONITOR", "1")
        else:
            environment.remove("RPA_STUDIO_TEST_RIGHT_MONITOR")
        for key, enabled in self.inspector.browser_prompt_options().items():
            environment.insert("RPA_STUDIO_WEB_" + key.upper(), "1" if enabled else "0")
        self.worker.setProcessEnvironment(environment)
        self.worker.start(application_python(), arguments)
        self.update_actions()

    def debug(self):
        self.run(debug=True)

    def rerun(self):
        if self.last_report:
            self.run(report=self.last_report)
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Select a run report", str(self.project.path("reports")), "*.json")
            if path:
                self.run(report=Path(path))

    def repeat_run(self):
        count, accepted = QInputDialog.getInt(self, "Testi yinele", "Repetitions", 2, 1, 1000)
        if accepted:
            self.run(repeat=count)

    def command(self, command):
        if self.is_running():
            self.worker.write((command + "\n").encode("ascii"))

    def pause(self):
        self.command("continue" if self.run_state == "PAUSED" else "pause")

    def step_over(self):
        self.command("step")

    def stop(self):
        if self.is_running():
            self.command("stop")
            self.run_state = "Stopping"
            self.state_label.setText("Durduruluyor")
            self.stop_timer.start()
            self.update_actions()

    def force_stop(self):
        if self.is_running():
            self.worker.kill()
            self.execution_log.appendPlainText("Worker stopped after its cancellation grace period.")

    def read_events(self):
        self.buffer += bytes(self.worker.readAllStandardOutput())
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            try:
                event = json.loads(raw)
                self.run_event(event)
            except (ValueError, KeyError, TypeError):
                self.console.appendPlainText(raw.decode("utf-8", errors="replace"))

    def read_console(self):
        raw = bytes(self.worker.readAllStandardError()).decode("utf-8", errors="replace").strip()
        if raw:
            self.console.appendPlainText(raw)

    def run_event(self, event):
        kind = event["type"]
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        if kind == "state":
            self.run_state = event["state"]
            self.state_label.setText(STATUS_NAMES.get(self.run_state, self.run_state))
            if event.get("run_id") and self.project:
                self.run_log_path = self.project.path(f'logs/{event["run_id"]}.jsonl')
            self.update_actions()
        if hasattr(self, "run_log_path"):
            try:
                with self.run_log_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            except OSError:
                pass
        if kind == "step_start":
            self.execution_log.appendPlainText(f"{stamp}   [RUN]   {event['description']}")
        elif kind == "step_end":
            status = event["status"]
            note = "  " + event["message"] if event.get("message") else ""
            self.execution_log.appendPlainText(f"{stamp}   [{status}]   {event['description']}{note}")
            if event.get("action") == "web.open" and status == "PASS":
                self.browser_label.setText("Tarayıcı bağlı")
            self.run_results[event.get("id")] = status
            for index in range(1, self.tabs.count()):
                editor = self.tabs.widget(index)
                if editor.steps:
                    editor.steps.results[event.get("id")] = status
                    editor.steps.refresh()
        elif kind == "case_end":
            status = STATUS_NAMES.get(event["status"], event["status"])
            self.results.addItem(f"{status}   {event['name']}   ·   {event['duration']} sn")
        elif kind == "finished":
            self.last_report = Path(event["report"])
            status = STATUS_NAMES.get(event["status"], event["status"])
            self.results.addItem(f"{status}   {event['cases']} test   ·   {event['duration']} sn")
            self.state_label.setText(status)
            self.show_history(self.results)
            self.update_actions()
            self.refresh_project()
        elif kind == "log":
            self.execution_log.appendPlainText(f"{stamp}   [{event['level']}]   {event['message']}")

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.console.appendPlainText(self.worker.errorString())
            self.state_label.setText("Başlatma hatası")
            self.update_actions()

    def process_finished(self, code, status):
        self.read_events()
        self.read_console()
        self.stop_timer.stop()
        if self.last_report is None:
            self.state_label.setText("Durduruldu" if self.run_state == "Stopping" else f"Çıkış kodu {code}")
        self.run_state = "Idle"
        self.browser_label.clear()
        self.update_actions()
        if hasattr(self, "run_log_path"):
            del self.run_log_path
        if self.closing:
            self.close()

    def open_report(self):
        if self.last_report:
            self.open_external(self.last_report.with_suffix(".html"))

    def demo_project(self):
        from app.demo import create_demo
        location = ROOT / "projects" / "Studio Demo"
        project = self.call(lambda: Project(location) if (location / "project.json").exists()
                            else create_demo(location))
        if project:
            self.open_project(project.root)
            if self.project and self.project.root == project.root:
                self.inspector.engine_choice.setCurrentIndex(1)
                self.open_editor("test_cases/TC_001_Login.json")

    def demo_url(self):
        fixture = self.project.path("resources/demo/index.html") if self.project else None
        return fixture.as_uri() if fixture and fixture.is_file() else ""

    def open_demo_web(self):
        self.open_external(ROOT / "examples/demo_web_app/index.html")

    def open_demo_windows(self):
        if self.demo_desktop and self.demo_desktop.state() != QProcess.ProcessState.NotRunning:
            return
        self.demo_desktop = QProcess(self)
        self.demo_desktop.setWorkingDirectory(str(ROOT))
        self.demo_desktop.start(application_python(), ["-m", "examples.demo_windows_app"])

    def show_inspector(self):
        editor = self.active_case
        test_name = editor.data["name"] if editor and editor.steps is not None else ""
        self.inspector.set_test_context(test_name, bool(editor and editor.steps and not editor.steps.steps))
        self.pages.setCurrentWidget(self.inspector)

    def capture_objects(self, mode):
        if mode == "record":
            self.pages.setCurrentWidget(self.recording_page)
        else:
            self.show_inspector()
        self.inspector.request_capture(mode)

    def record(self):
        self.capture_objects("record")

    def ensure_project_for_objects(self):
        if self.project:
            return True
        choice = QMessageBox(self)
        choice.setWindowTitle("Nesneyi projeye kaydet")
        choice.setText("Nesneleri veya test adımlarını kaydetmek için bir proje seçin.")
        create = choice.addButton("Yeni proje", QMessageBox.ButtonRole.AcceptRole)
        open_existing = choice.addButton("Proje aç", QMessageBox.ButtonRole.ActionRole)
        choice.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
        choice.exec()
        if choice.clickedButton() == create:
            self.new_project()
        elif choice.clickedButton() == open_existing:
            self.choose_project()
        return self.project is not None

    def add_steps(self, steps, source=None):
        if not self.project:
            return False
        editor = self.active_case
        if not editor or editor.steps is None:
            self.new_case()
            editor = self.active_case
        if editor and editor.steps:
            if source and not editor.steps.steps:
                steps = [
                    new_step("web.open", params={"browser": source["browser"]}),
                    new_step("web.navigate", params={"url": source["url"]}), *steps,
                ]
            editor.steps.append_steps(steps)
            self.save_editor(editor, quiet=True)
            self.tabs.setCurrentWidget(editor)
            self.inspector.set_test_context(editor.data["name"], False)
            self.message(f"{len(steps)} adım teste eklendi")
            return True
        return False

    def transfer_steps(self, steps, relative, name):
        if relative is None:
            relative = self.call(lambda: self.project.create_case(name))
            if not relative:
                return False
            self.refresh_project()
        editor = self.open_editor(relative)
        if not editor or editor.steps is None:
            return False
        editor.steps.append_steps(steps)
        saved = self.save_editor(editor, quiet=True)
        self.pages.setCurrentWidget(self.tests_page)
        self.message(f"{len(steps)} adım aktarıldı: {editor.data['name']}")
        return saved is not False

    def validate_objects(self):
        if not self.save_all():
            return
        self.show_inspector()
        inspector = self.inspector
        if not inspector:
            return
        inspector.validate_repository()

    def capture_image(self, for_region=False):
        if not self.project:
            return
        self.hide()
        QTimer.singleShot(260, lambda: self.finish_capture(for_region))

    def finish_capture(self, for_region):
        from automation.vision import Vision, write_image

        def capture():
            vision = Vision(self.project)
            try:
                bounds = vision.monitors()[0]
                pixels = vision.screenshot(region=bounds)
            finally:
                vision.close()
            return bounds, pixels

        try:
            result = self.call(capture)
        finally:
            self.show()
            self.activateWindow()
        if not result:
            return
        bounds, pixels = result
        chosen = choose_screenshot(self, pixels, bounds, for_region)
        if not chosen:
            return
        name = self.prompt("Save capture", "Region name" if for_region else "Image name")
        if not name:
            return
        x, y, width, height = chosen
        if for_region:
            def persist():
                relative = self.project.allocate("regions", name)
                self.project.save(relative, {"id": new_id(), "key": Path(relative).stem, "name": name,
                                             "type": "screen", "rect": chosen})
                return relative
        else:
            def persist():
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "capture.png"
                    left, top = x - bounds.x, y - bounds.y
                    write_image(path, pixels[top:top + height, left:left + width])
                    return self.project.import_image(path, name)
        relative = self.call(persist)
        if relative:
            self.refresh_project()
            self.open_editor(relative)

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import pattern image", filter="Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            relative = self.call(lambda: self.project.import_image(path))
            if relative:
                self.refresh_project()
                self.open_editor(relative)

    def open_pattern_image(self, relative):
        data = self.call(lambda: read_json(self.project.path(relative)))
        if data:
            self.open_editor(data["file"])

    def test_image(self, relative):
        if not self.save_all():
            return
        from automation.vision import Pattern, Vision
        from automation.windows import Windows
        self.hide()

        def check():
            def check_match():
                data = read_json(self.project.path(relative))
                vision = Vision(self.project, Windows)
                try:
                    return vision.find_all(Pattern.from_record(data))
                finally:
                    vision.close()
            result = self.call(check_match)
            self.show()
            self.activateWindow()
            if result is not None:
                details = [f"{match.confidence:.3f} · {match.region.width}×{match.region.height} · "
                           f"({match.region.x}, {match.region.y}) · {match.scale:g}×" for match in result]
                self.message(f"{len(result)} matches")
                self.show_problems(details or ["No matches above the pattern threshold."])
        QTimer.singleShot(240, check)

    def new_region(self):
        from automation.windows import Windows
        available = self.call(Windows.list_windows)
        if not available:
            return
        title, accepted = QInputDialog.getItem(self, "Dynamic region", "Target window",
                                               [entry["title"] for entry in available], editable=False)
        if not accepted:
            return
        kind, accepted = QInputDialog.getItem(self, "Dynamic region", "Bounds", ["client", "window"], editable=False)
        if not accepted:
            return

        def save(name):
            path = self.project.allocate("regions", name)
            self.project.save(path, {"id": new_id(), "key": Path(path).stem, "name": name,
                                     "type": kind, "window": title})
            return path

        self._resource("Region name", save)

    def highlight_region(self, relative):
        from automation.vision import Vision
        from automation.windows import Windows
        if self.save_all():
            def show():
                vision = Vision(self.project, Windows)
                try:
                    Windows.highlight(vision.region(relative))
                finally:
                    vision.close()
            self.call(show)

    def diagnostics(self):
        from app.doctor import diagnose
        _, info = diagnose(self.project.root if self.project else None)
        self.console.setPlainText(json.dumps(info, ensure_ascii=False, indent=2))
        self.show_history(self.console)

    def closeEvent(self, event):
        if self.is_running():
            self.closing = True
            self.stop()
            event.ignore()
            return
        if not self.close_project():
            self.closing = False
            event.ignore()
            return
        if not self.inspector.shutdown():
            self.message("Nesne taraması henüz kapanmadı. Birkaç saniye sonra tekrar kapatın.", True)
            event.ignore()
            return
        if self.demo_desktop and self.demo_desktop.state() != QProcess.ProcessState.NotRunning:
            self.demo_desktop.terminate()
            if not self.demo_desktop.waitForFinished(1200):
                self.demo_desktop.kill()
                self.demo_desktop.waitForFinished(1200)
        self.recording_page.save()
        self.settings.setValue("object_dock_state", self.saveState())
        self.settings.setValue("window_geometry", self.saveGeometry())
        event.accept()
