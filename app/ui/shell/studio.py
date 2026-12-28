import json
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

from shiboken6 import isValid
from PySide6.QtCore import QEvent, QFileSystemWatcher, QProcess, QProcessEnvironment, QSettings, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout,
    QLineEdit, QListWidget, QMainWindow, QPlainTextEdit, QPushButton,
    QScrollArea, QStackedWidget, QTableWidget, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app import journal
from app.bootstrap import ROOT, application_python, work_folder
from app.browser.browser_session import CHOICES, apply_highlight, choice, flag
from app.projects.image_links import bring, image_key, lack, resolve
from app.projects.libraries import create_library, generate_components
from app.projects.project import ProjectError, FOLDERS, Project, new_step, placed, read_json, slug
from app.projects.run_history import delete_run, films_folder, films_weight, forget_case, runs_of, runs_of_set, size_text, weight
from app.projects.uses import used_steps, without_steps

from automation.errors import AutomationError
from automation.steps import SHARED
from automation.messages import explain, is_bug
from automation.reporting import recover_all
from app.language import alphabetic, folded, tr
from app.browser.web_catalog import display_name
from app.ui.pages.browser_preferences import StudioPreferences
from app.ui.pages.captures import Captures
from app.ui.editors.case_editor import CaseEditor
from app.ui.components.buttons import ToolButton
from app.ui.components.delegates import RowTree
from app.ui.components.focus import drop_stray_focus
from app.ui.editors.editors import DocumentEditor
from app.ui.editors.schedule_editor import SCHEDULES, ScheduleEditor
from app.ui.editors.suite_editor import SuiteEditor
from app.ui.editors.code_editor import NEXT
from app.ui.shell.claim import Claim, bring_forward
from app.ui.shell.footer import FooterBar
from app.ui.shell.frame import WindowCaption, make_resizable, native_frame
from app.ui.components.live_strip import LiveStrip
from app.ui.components.run_card import RunCard
from app.ui.components.sheet import Sheet, ask, choose, notify, prompt_text, unsaved
from app.ui.shell.history import change_text, step_state
from app.ui.steps.step_table import StepTable
from app.ui.shell.guidance import WorkState, guide
from app.ui.pages.help import HelpPage
from app.ui.pages.images_page import ImagesPage
from app.ui.objects.inspector import Inspector
from app.ui.shell.project_files import ProjectFiles
from app.ui.pages.recording import RecordingPage
from app.ui.pages.results_page import ResultsPage
from app.ui.shell.run_control import RunControl
from app.ui.components.theme import COLORS, DEFAULT_WINDOW, FONT_SIZE, apply_palette, choose_font_size, icon, load_typography, stylesheet
from app.ui.components.widgets import GlideRow, CodeEdit, Menu, Splitter, button, combo, fit_table_rows, heading, muted, paint_glyph, set_flag, set_glyph
from app.ui.shell.scheduler import Scheduler
from app.ui.shell.workspace import TestList, TestSplit, Workspace

ROLE = Qt.ItemDataRole.UserRole
PAGES = ("objects", "images", "recording", "tests", "results", "help", "settings")
SIDE_PAGES = {"help", "settings"}
KEPT_EDITORS, SAVE_AGAIN = 6, 5000
INVALID_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, AutomationError)


def startup_screen():
    primary = QApplication.primaryScreen()
    if os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") != "1":
        return primary
    edge = primary.geometry().right()
    right = [screen for screen in QApplication.screens() if screen.geometry().left() > edge]
    return min(right, key=lambda screen: screen.geometry().left(), default=primary)


class Studio(ProjectFiles, Captures, RunControl, QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings()
        choose_font_size(self.settings.value("ui_size", FONT_SIZE))
        self.project = self.claim = self.run_target = None
        self.process_id, self.turn = os.getpid(), 0
        self.demo_desktop = None
        self.last_report = None
        self.active_case = None
        self.run_state = "Idle"
        self.run_results, self.run_outcomes = {}, {}
        self.run_case, self.run_cases = "", {}
        self.run_place = {"order": 1, "total": 1, "size": 0, "step": 0, "name": ""}
        self.buffer, self.troubles = b"", {}
        self.run_card = RunCard(self.settings)
        self.closing = False
        self.task_started = 0.0
        self.actions = []
        self.project_actions = []
        self.run_actions = []
        self.setObjectName("studio")
        self.setWindowTitle("Xtudio")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setMinimumSize(780, 480)
        screen = startup_screen().availableGeometry()
        self.resize(min(DEFAULT_WINDOW[0], screen.width()), min(DEFAULT_WINDOW[1], screen.height()))
        self.setDockOptions(QMainWindow.DockOption.AllowNestedDocks | QMainWindow.DockOption.AllowTabbedDocks)
        self.tabs = QTabWidget()
        self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.setObjectName("editors")
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self.pin_workspace)
        self.tabs.currentChanged.connect(self.editor_changed)
        self.tabs.tabCloseRequested.connect(self.close_editor)
        self.blank = Workspace(self)
        self.test_list = TestList(self)
        self.tabs.addTab(self.blank, tr("Testler"))
        self.tabs.tabBar().setTabButton(0, self.tabs.tabBar().ButtonPosition.RightSide, None)
        self.tabs.tabBar().hide()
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
        self.scheduler = Scheduler(self)
        self.told_broken = set()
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
        apply_highlight(self.settings)
        self.stop_timer = QTimer(self, interval=6500, singleShot=True)
        self.stop_timer.timeout.connect(self.force_stop)
        self.apply_theme()
        StepTable.remember(self.settings.value("columns", ""))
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
        self.filter.setPlaceholderText(tr("Proje dosyalarında ara"))
        self.filter.textChanged.connect(self.refresh_project)
        layout.addWidget(self.filter)
        self.tree = RowTree()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(15)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.file_menu)
        self.tree.itemDoubleClicked.connect(lambda item, _: self.open_item(item))
        self.tree.setAcceptDrops(True)
        self.tree.viewport().installEventFilter(self)
        layout.addWidget(self.tree, 1)
        self.explorer_dock = self.dock(tr("Proje dosyaları"), "project_explorer", left, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.properties = QScrollArea()
        self.properties.setWidgetResizable(True)
        self.properties_dock = self.dock(tr("Dosya işlemleri"), "properties", self.properties, Qt.DockWidgetArea.RightDockWidgetArea)
        self.output = QTabWidget()
        self.execution_log = QPlainTextEdit(readOnly=True)
        self.execution_log.setMaximumBlockCount(5000)
        self.console = QPlainTextEdit(readOnly=True)
        self.console.setMaximumBlockCount(3500)
        self.problems = QListWidget()
        self.problems.itemDoubleClicked.connect(lambda item: self.open_problem(item.text()))
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(lambda _: self.open_report())
        self.output.addTab(self.execution_log, tr("İşlem geçmişi"))
        self.output.addTab(self.console, tr("Konsol"))
        self.output.addTab(self.problems, tr("Sorunlar"))
        self.output.addTab(self.results, tr("Koşum"))

    def setup_shell(self):
        shell = QWidget()
        shell.setObjectName("studioShell")
        content = QVBoxLayout(shell)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        content.addWidget(self.caption)
        self.pages = QStackedWidget()
        self.recording_page = RecordingPage(self)
        self.tests_page = Splitter(Qt.Orientation.Vertical)
        self.tests_split = TestSplit()
        self.tests_split.setContentsMargins(16, 9, 16, 4)
        self.tests_split.addWidget(self.test_list)
        self.tests_split.addWidget(self.tabs)
        self.tests_split.setStretchFactor(1, 1)
        self.tests_page.addWidget(self.tests_split)
        self.tests_page.addWidget(self.setup_run_panel())
        self.tests_page.setStretchFactor(0, 1)
        self.images_page = ImagesPage(self)
        self.results_page = ResultsPage(self)
        self.origin, self.settings_page = 0, None
        self.help_page = HelpPage()
        self.help_page.opened.connect(self.go_to)
        self.inspector.resources_changed.connect(lambda: self.images_page.refresh())
        for page in (self.inspector, self.images_page, self.recording_page, self.tests_page, self.results_page, self.help_page):
            self.pages.addWidget(page)
        self.live_strip = LiveStrip()
        content.addWidget(self.live_strip)
        content.addWidget(self.pages, 1)
        self.footer = FooterBar(self)
        self.footer.triggered.connect(self.follow_guide)
        self.footer.locate, self.footer.remedies = self.place, self.problem_remedies
        for grid in (self.recording_page.grid, self.results_page.steps):
            grid.filled.connect(self.update_problems)
        content.addWidget(self.footer)
        self.setCentralWidget(shell)
        self.caption.navigated.connect(self.pages.setCurrentIndex)
        self.pages.currentChanged.connect(self.page_changed)
        self.caption.project_clicked.connect(self.project_name_clicked)
        self.caption.select(0)
        self.caption.set_project("")
        self.typing = None
        QApplication.instance().focusChanged.connect(self.focus_moved)

    def focus_moved(self, _, now):
        if self.typing is not None and isValid(self.typing):
            self.typing.textChanged.disconnect(self.update_history)
        self.typing = now if isinstance(now, (QLineEdit, QPlainTextEdit)) and now.window() is self else None
        if self.typing is not None:
            self.typing.textChanged.connect(self.update_history)
        self.update_history()

    def setup_run_panel(self):
        self.history = QWidget()
        history = QVBoxLayout(self.history)
        history.setContentsMargins(16, 4, 16, 8)
        history.setSpacing(4)
        bar = GlideRow()
        self.history_toggle = button(tr("Çalıştırma ayrıntıları"), lambda: self.show_history(visible=self.output.isHidden()),
                                     quiet=True, glyph="right")
        bar.addWidget(self.history_toggle)
        self.state_label = muted(tr("Hazır"))
        bar.addWidget(self.state_label)
        self.browser_label = muted("")
        bar.addWidget(self.browser_label)
        bar.addStretch()
        self.environment_label = muted(tr("Ortam"))
        bar.addWidget(self.environment_label)
        self.environment = combo(["local"])
        self.environment.setToolTip(tr("Değişkenlerin hangi değerlerle okunacağını seçer. Ortamlar Proje menüsünden eklenir."))
        self.environment.setAccessibleName(tr("Test ortamı"))
        self.environment.setMaximumWidth(170)
        bar.addWidget(self.environment)
        self.failure_label = muted(tr("Hata olunca"))
        bar.addWidget(self.failure_label)
        self.failure_choice = combo()
        for key, label in CHOICES["run_failure"][0]:
            self.failure_choice.addItem(label, key)
        self.failure_choice.setAccessibleName(tr("Bir adım hata verince"))
        self.failure_choice.setToolTip(tr("Hatada dur: test ilk hatada biter. Hatada devam et: ekran görüntüsü alınır ve sonraki adıma geçilir."))
        self.failure_choice.activated.connect(lambda *_: self.settings.setValue("run_failure", self.failure_choice.currentData()))
        bar.addWidget(self.failure_choice)
        for action in (self.pause_action, self.step_action, self.finish_action, self.stop_action, self.report_action):
            control = ToolButton()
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
        closed = self.history.sizeHint().height()
        self.history.setMaximumHeight(16777215 if opened else closed)
        if not opened and self.tests_page.count() > 1 and self.tests_page.sizes()[1] > closed:
            self.tests_page.setSizes([self.tests_page.height() - closed, closed])
        if opened and self.output.height() < 120:
            total = max(400, self.tests_page.height())
            self.tests_page.setSizes([round(total * .62), round(total * .38)])

    def page_changed(self, *_):
        index = self.pages.currentIndex()
        for steps in self.step_lists():
            steps.settle()
        self.caption.select(index)
        self.images_page.offer_return()
        if self.pages.currentWidget() is not self.tests_page:
            self.explorer_dock.hide()
            self.properties_dock.hide()
        self.update_actions()
        QTimer.singleShot(0, self, lambda: drop_stray_focus(self))

    def show_image(self, target):
        back, steps = self.place(), self.shown_steps()
        row = steps.grid.currentRow() if steps else -1
        self.images_page.show_image(target)
        self.pages.setCurrentWidget(self.images_page)
        self.images_page.offer_return(back, row + 1)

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
        page = PAGES[self.pages.currentIndex()]
        entry = inspector.node() if page == "objects" else None
        steps = editor.steps.steps if editor and editor.steps else []
        shown = {"recording": draft, "tests": editor.steps if editor and editor.steps else None}.get(page)
        coding = page == "tests" and isinstance(editor, CaseEditor) and editor.code_view
        source = (editor.script or editor.code.editor) if coding else None
        choosing = coding and source.popup.isVisible()
        runnable = isinstance(editor, SuiteEditor) and bool(editor.cases) or isinstance(editor, CaseEditor) and (editor.steps is None or bool(steps))
        return WorkState(
            page=page, engine=inspector.engine, connected=inspector.connected, objects=len(inspector.entries),
            mode=inspector.mode, selected=bool(entry), images=self.images_page.list.count(), image=self.images_page.record is not None,
            results=len(self.results_page.records), result=self.results_page.record is not None, empty=len(shown.empty_steps()) if shown else 0, failed=bool(draft.notes),
            outcome=(getattr(editor, "outcome", None) or {}).get("status", "") if page == "tests" else "",
            unchecked=bool((getattr(editor, "outcome", None) or {}).get("unchecked")) if page == "tests" else page == "results" and self.results_page.unchecked(),
            shelf=self.images_page.folder, draft=len(draft.steps), moved=draft.afresh, replaying=draft.running, paused=self.is_running() and self.run_state == "PAUSED",
            test=self.display_title(editor) if isinstance(editor, (CaseEditor, SuiteEditor)) else "",
            steps=len(steps), runnable=runnable, running=self.is_running(), finished=bool(getattr(editor, "outcome", None) or getattr(editor, "outcomes", None)),
            planning=isinstance(editor, ScheduleEditor), planned=isinstance(editor, ScheduleEditor) and editor.plan() is not None,
            progress=self.progress_text(), code=isinstance(editor, CaseEditor) and editor.code_view, suite=isinstance(editor, SuiteEditor),
            broken=editor.code.issues[0].line if isinstance(editor, CaseEditor) and editor.broken and editor.code.issues else 0,
            accept=NEXT[source.found.stage] if choosing else "", done=source.found.done if choosing else "")

    def update_guide(self, *_):
        if not hasattr(self, "footer") or not hasattr(self, "worker"):
            return
        current = guide(self.work_state())
        self.footer.show_guide(current)
        self.update_problems()
        self.update_history()
        for control, owner in ((self.inspector.open_btn, "open"), (self.inspector.scan_btn, "scan")):
            set_flag(control, "primary", current.owner == owner and control.isEnabled())

    def shown_grid(self):
        page, editor = self.pages.currentWidget(), self.current_editor()
        if page is self.recording_page:
            return page.grid
        if page is self.results_page:
            return page.steps if page.report else None
        return editor.steps.grid if page is self.tests_page and isinstance(editor, CaseEditor) and editor.steps else None

    def update_problems(self):
        if hasattr(self, "footer") and hasattr(self, "worker"):
            grid = self.shown_grid()
            self.footer.show_problems([problem for problem in grid.problems() if problem.warning] if grid else [])

    def other_projects(self):
        current = str(self.project.root) if self.project else ""
        return [root for root in self.settings.value("recent", [], type=list) if root != current]

    def shown_steps(self):
        editor = self.current_editor()
        return self.recording_page if self.pages.currentWidget() is self.recording_page else editor.steps if isinstance(editor, CaseEditor) else None

    def found_images(self, steps):
        rows = [(row, resolve(self.project, steps.steps[row], self.other_projects())) for row, _ in steps.lacking()]
        return [(row, found) for row, found in rows if found]

    def problem_remedies(self):
        steps = self.shown_steps() if self.pages.currentWidget() in (self.recording_page, self.tests_page) else None
        found = self.found_images(steps) if steps and steps.editable else []
        if not found:
            return ((tr("Görseli ekrandan yeniden al"), lambda: self.restore_image(steps)),) if self.lost_step(steps) else ()
        if self.project is None:
            return tuple((tr("“{}” projesini aç", name), lambda root=root: self.open_project(root, True))
                         for root, name in {str(origin.root): origin.name for _, (origin, *_) in found}.items())
        return ((tr("Eksik görselleri projeye getir"), lambda: self.fetch_images(steps)),)

    def lost_step(self, steps):
        return next((step for row, _ in steps.lacking() if image_key(step := steps.steps[row])), None) if steps and self.project and steps.editable else None

    def restore_image(self, steps):
        if step := self.lost_step(steps):
            self.take_pattern(step.get("object_name") or image_key(step).replace("_", " "), image_key(step))

    def fetch_images(self, steps):
        found = self.found_images(steps)
        if not found or not steps.settle():
            return False
        lines = dict.fromkeys(tr("“{}” görseli, “{}” projesinden", record.get("name") or record["key"], origin.name) for _, (origin, _, record) in found)
        if not ask(self, tr("Eksik görselleri getir"), tr("Bu görseller açık projeye kopyalansın mı? Eski proje değişmez."), tr("Getir"), tr("Vazgeç"),
                   detail="\n".join(lines)):
            return False
        rows = {row for row, _ in found}
        brought = self.call(lambda: [bring(self.project, step, self.other_projects()) if row in rows else step for row, step in enumerate(steps.steps)])
        if brought is None:
            return False
        steps.replace_steps(brought)
        self.inspector.resources_changed.emit()
        self.refresh_project()
        self.footer.message(tr("{} adımın görseli projeye getirildi.", len(rows)))
        return True

    def images_ready(self, steps):
        lacking = steps.lacking()
        if not lacking:
            return True
        steps.grid.selectRow(lacking[0][0])
        found = self.found_images(steps) if self.project else []
        options = [*([("fetch", tr("Görselleri getir"))] if found else []), ("run", tr("Yine de çalıştır")), (None, tr("Vazgeç"))]
        lines = [tr("{}. adım: {}", row + 1, text) for row, text in lacking]
        answer = choose(self, tr("Testte eksik var"), tr("{} adım bu hâliyle hata verir.", len(lacking)), options, detail="\n".join(lines[:8]), glyph="warning", role="next")
        return answer == "run" or answer == "fetch" and self.fetch_images(steps) and not steps.lacking()

    def warn_lost_images(self):
        lost = [(relative, data["name"], step, text) for relative, data in (*self.project.catalog("test_cases"), *self.project.catalog("shared_steps"))
                for step in data.get("steps") or [] if (text := lack(self.project, step))]
        if lost:
            relative, name, step, text = lost[0]
            shown = f"{name}: {text}" if len(lost) == 1 else tr("{} adımda eksik var. İlki {}: {}", len(lost), name, text)
            self.footer.message(shown, 12000, True, self.step_place(relative, step["id"]))

    def follow_guide(self, action):
        {"transfer": self.recording_page.transfer, "end_collection": self.inspector.halt, "show_tests": self.show_tests, "show_recording": lambda: self.pages.setCurrentWidget(self.recording_page),
         "run": lambda: self.run(), "stop": self.stop, "pause": self.pause, "accept": self.accept_suggestion}[action]()

    def accept_suggestion(self):
        editor = self.current_editor()
        (editor.script or editor.code.editor).popup.accept()

    def show_side(self, page):
        if PAGES[self.pages.currentIndex()] not in SIDE_PAGES:
            self.origin = self.pages.currentIndex()
        self.pages.setCurrentWidget(page)
        page.setFocus()

    def show_help(self):
        self.show_side(self.help_page)

    def open_settings(self):
        if self.settings_page is None or not self.settings_page.dirty:
            self.drop_settings()
            self.settings_page = StudioPreferences(self)
            self.settings_page.opened.connect(self.close_settings)
            self.pages.addWidget(self.settings_page)
        self.show_side(self.settings_page)

    def close_settings(self, *_):
        page = self.settings_page
        if page and page.dirty:
            answer = unsaved(self, tr("Ayarlarda değiştirdiklerin kaydedilmedi."))
            if answer == "save":
                page.save()
            if answer != "drop":
                return
        self.go_to("")
        self.drop_settings()

    def drop_settings(self):
        former, self.settings_page = self.settings_page, None
        if former:
            self.pages.removeWidget(former)
            former.deleteLater()

    def go_to(self, page):
        self.pages.setCurrentIndex(PAGES.index(page) if page else self.origin)

    def place(self):
        page = PAGES[self.pages.currentIndex()]
        if page == "objects":
            node = self.inspector.node()
            return (lambda: self.show_object(node["id"])) if node else None
        if page == "images" and self.images_page.relative:
            relative = self.images_page.relative
            return lambda: self.show_resource(relative) if self.project and self.project.path(relative).is_file() else False
        if page == "recording":
            return self.step_place("", self.recording_page.current_id())
        editor = self.current_editor()
        if page == "tests" and isinstance(editor, ScheduleEditor):
            current = editor.current
            return lambda: self.open_schedules(plan=current) is not None
        if page == "tests" and editor:
            return self.step_place(editor.relative, editor.steps.current_id() if editor.steps else "")
        if page == "results" and self.results_page.record:
            identifier = self.results_page.record["id"]
            return lambda: (self.results_page.show_run(identifier), self.go_to("results"))
        return None

    def step_place(self, relative, step):
        def show():
            if not relative:
                self.go_to("recording")
                return self.recording_page.reveal(step)
            if not self.project or not self.project.path(relative).is_file():
                return False
            editor = self.open_editor(relative)
            if editor and editor.steps and step:
                editor.show_view(0)
                return editor.steps.reveal(step)
            return editor is not None
        return show

    def show_object(self, identifier):
        self.go_to("objects")
        return self.inspector.reveal(identifier)

    def trouble(self, kind, value, trace):
        self.console.appendPlainText("".join(traceback.format_exception(kind, value, trace)))
        where = traceback.extract_tb(trace)[-1:] if trace else []
        detail = f"{kind.__name__}: {value}" + "".join(f"\n{Path(frame.filename).name}:{frame.lineno}, {frame.name}" for frame in where)
        if detail not in self.troubles:
            self.troubles[detail] = journal.report(work_folder("logs"), kind, value, trace, PAGES[self.pages.currentIndex()])
        if path := self.troubles[detail]:
            detail += "\n\n" + tr("Hata raporu kaydedildi: {}. Klasörü Yardım menüsünden açabilirsin.", path.name)
        return detail

    def unexpected(self, kind, value, trace):
        self.footer.message(tr("Uygulamada beklenmeyen bir sorun çıktı, son işlem tamamlanmadı. Ayrıntıyı görmek için tıkla."),
                            0, True, place=lambda: False, detail=self.trouble(kind, value, trace))

    def nativeEvent(self, event_type, message):
        answer = native_frame(self, event_type, message)
        if answer is not None:
            return True, answer
        return super().nativeEvent(event_type, message)

    def showEvent(self, event):
        super().showEvent(event)
        make_resizable(self)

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
        file = Menu(tr("Menü"), self)
        project, test, tools, edit, view = (Menu(title, self) for title in (tr("Proje"), tr("Test"), tr("Araçlar"), tr("Düzenle"), tr("Görünüm")))
        help = Menu(tr("Yardım"), self)
        new = self.action(tr("Yeni proje"), self.new_project, "Ctrl+Shift+N", "project")
        open_file = self.action(tr("Proje aç"), self.choose_project, "Ctrl+O", "open")
        save = self.action(tr("Kaydet"), self.save_current, "Ctrl+S", "save")
        new_case = self.action(tr("Yeni test"), self.new_case, "Ctrl+N", "add", self.project_actions)
        inspect = self.action(tr("Nesneler"), self.show_inspector, "Ctrl+I", "objects")
        self.action(tr("Tıklayarak seç"), lambda: self.capture_objects("pick"), "Ctrl+1", "pick")
        self.action(tr("Çoklu seç"), lambda: self.capture_objects("collect"), "Ctrl+2", "collect")
        self.action(tr("Canlı tarama"), lambda: self.capture_objects("live"), "Ctrl+3", "live")
        capture = self.action(tr("Görüntü yakala"), self.capture_image, "Ctrl+Shift+C", "capture", self.project_actions)
        record = self.action(tr("İşlemleri kaydet"), self.record, "Ctrl+Shift+R", "record")
        run = self.action(tr("Testi çalıştır"), self.run, None, "run", self.run_actions)
        debug = self.action(tr("Adım adım çalıştır"), self.debug, None, "debug", self.run_actions)
        self.pause_action = self.action(tr("Duraklat"), self.pause, "F8", "pause")
        self.stop_action = self.action(tr("Durdur"), self.stop, None, "stop")
        self.place_keys = {
            "tests": ((run, "F5"),),
            "objects": ((self.action(tr("Nesneleri tara"), lambda: self.press("objects", self.inspector.scan_btn), glyph="scan"), "F5"),),
            "images": ((self.action(tr("Ekranda göster veya dinle"), lambda: self.press("images", *self.images_page.trials()), glyph="target"), "F5"),),
            "recording": ((self.action(tr("Taslağı oynat"), lambda: self.press("recording", self.recording_page.play_btn), glyph="run"), "F5"),
                          (self.action(tr("Kaydı veya taslağı durdur"), self.stop_draft, glyph="stop"), "F6")),
            "results": ((self.action(tr("Yeniden çalıştır"), lambda: self.press("results", self.results_page.again_btn), glyph="run"), "F5"),)}
        self.step_action = self.action(tr("Sonraki adım"), self.step_over, "F10", "arrow")
        self.finish_action = self.action(tr("Testi burada bitir"), self.finish_here, None, "flag")
        self.report_action = self.action(tr("Sonucu aç"), self.open_report, None, "results")
        file.addActions([new, open_file])
        self.recents = file.addMenu(tr("Son projeler"))
        self.recents.aboutToShow.connect(self.recent_menu)
        file.addAction(self.action(tr("Örnek projeyi aç"), self.demo_project))
        file.addSeparator()
        file.addActions([save, self.action(tr("Tümünü kaydet"), self.save_everything, "Ctrl+Shift+S", group=self.project_actions)])
        file.addSeparator()
        file.addAction(self.action(tr("ZIP içe aktar"), self.import_zip))
        self.export_project_action = self.action(tr("ZIP olarak dışa aktar"), self.export_zip, group=self.project_actions)
        self.backup_action = self.action(tr("Raporlarla yedekle"), lambda: self.export_zip(True), group=self.project_actions)
        file.addActions([self.export_project_action, self.backup_action])
        file.addSeparator()
        self.films_action = self.action(tr("Ekran videoları klasörü"), self.open_films, group=self.project_actions)
        file.addAction(self.films_action)
        file.aboutToShow.connect(self.weigh_films)
        file.addSeparator()
        for menu in (project, test, tools, edit, view, help):
            file.addMenu(menu)
        file.addSeparator()
        file.addAction(self.action(tr("Projeyi kapat"), lambda: self.close_project(), group=self.project_actions))
        file.addAction(self.action(tr("Çıkış"), self.close, "Alt+F4"))
        self.action(tr("Geri al"), self.undo, "Ctrl+Z")
        self.action(tr("Yinele"), self.redo, "Ctrl+Y")
        edit.addAction(self.action(tr("Projede ara"), self.find, "Ctrl+Shift+F", group=self.project_actions))
        edit.addAction(self.action(tr("Komut ara"), self.palette, "Ctrl+P"))
        project.addAction(self.action(tr("Proje ayarları"), lambda: self.open_editor("project.json"), group=self.project_actions))
        project.addAction(self.action(tr("Projeyi yeniden adlandır"), self.rename_project, group=self.project_actions))
        project.addAction(self.action(tr("Projeyi çoğalt"), self.duplicate_project, group=self.project_actions))
        project.addAction(self.action(tr("Projeyi doğrula"), self.validate_project, "Ctrl+Shift+V", group=self.project_actions))
        project.addAction(self.action(tr("Dosyaları yenile"), self.refresh_project, "Ctrl+R", group=self.project_actions))
        project.addSeparator()
        project.addAction(self.action(tr("Yeni ortam"), self.new_environment, group=self.project_actions))
        test.addActions([new_case])
        test.addAction(self.action(tr("Yeni Python testi"), lambda: self.new_case(mode="python"), group=self.project_actions))
        test.addAction(self.action(tr("Yeni test seti"), self.new_suite, glyph="set", group=self.project_actions))
        test.addSeparator()
        test.addActions([run, debug, self.pause_action, self.step_action, self.finish_action, self.stop_action])
        partial = []
        for label, callback in ((tr("Arka planda çalıştır"), lambda: self.run(headless=True)),
                                (tr("Seçili adımları çalıştır"), lambda: self.run(partial="selection")),
                                (tr("Seçili adımdan başlat"), lambda: self.run(partial="from")),
                                (tr("Seçili testleri çalıştır"), lambda: self.run(partial="cases")),
                                (tr("Kararlılık denemesi…"), self.repeat_run), (tr("Başarısız testleri yinele"), self.rerun)):
            partial.append(self.action(label, callback, group=self.run_actions))
        test.addActions(partial)
        test.addSeparator()
        test.addAction(self.action(tr("Zamanlı testler"), lambda: self.open_schedules(), glyph="calendar", group=self.project_actions))
        self.case_commands = [run, debug, partial[0], None, partial[1], partial[2], partial[4], None, inspect, self.report_action]
        tools.addActions([inspect, record])
        tools.addSeparator()
        self.component_library_action = self.action(
            tr("Nesne kütüphanesi oluştur"), self.generate_library, group=self.project_actions)
        project.addAction(self.action(tr("Yeni kütüphane"), self.new_library, group=self.project_actions))
        project.addAction(self.component_library_action)
        tools.addAction(capture)
        for label, callback in ((tr("Ekran bölgesi seç"), lambda: self.capture_image(True)),
                                (tr("Yeni dinamik bölge"), self.new_region), (tr("Görsel içe aktar"), self.import_image), (tr("Bilgisayarın sesini kaydet"), self.new_sound)):
            tools.addAction(self.action(label, callback, group=self.project_actions))
        tools.addSeparator()
        tools.addAction(self.action(tr("Kayıtlı öğeleri doğrula"), self.validate_objects, group=self.project_actions))
        tools.addSeparator()
        tools.addAction(self.action(tr("Web örneğini aç"), self.open_demo_web))
        tools.addAction(self.action(tr("Windows örneğini aç"), self.open_demo_windows))
        for dock in (self.explorer_dock, self.properties_dock):
            view.addAction(dock.toggleViewAction())
        self.code_action = self.action(tr("Kod görünümü"), self.offer_code)
        self.code_action.setCheckable(True)
        self.code_action.setChecked(flag(self.settings, "show_code"))
        view.addAction(self.code_action)
        help.addAction(self.action(tr("Xtudio nasıl kullanılır?"), self.show_help, "F1", "help"))
        help.addAction(self.action(tr("Tanılama"), self.diagnostics))
        help.addAction(self.action(tr("Günlük ve hata raporları klasörü"), lambda: self.open_external(work_folder("logs"))))
        self.caption = WindowCaption(self, file, self.open_settings, (
            (tr("Nesneler"), "objects"), (tr("Depo"), "image"), (tr("Kayıt"), "recording"), (tr("Testler"), "tests"), (tr("Koşum"), "results")))

    def apply_theme(self, font=None):
        application = QApplication.instance()
        font = font or self.settings.value("ui_font", "")
        load_typography(application, font)
        apply_palette(application)
        application.setStyleSheet(stylesheet(font))
        for table in self.findChildren(QTableWidget):
            table.fit() if isinstance(table, StepTable) else fit_table_rows(table)
        for editor in self.findChildren(CodeEdit):
            editor.apply_scale()
        self.caption.apply_colors()
        self.footer.apply_colors()
        self.inspector.panel.apply_colors()
        for index in range(1, self.tabs.count()):
            if hasattr(self.tabs.widget(index), "apply_colors"):
                self.tabs.widget(index).apply_colors()
        for control in self.findChildren(QPushButton):
            paint_glyph(control)
        self.fit_run_panel()
        QTimer.singleShot(0, self, self.fit_run_panel)
        roles = {"record": "error", "run": "success", "stop": "error"}
        for action, glyph, _ in self.actions:
            if glyph:
                action.setIcon(icon(glyph, COLORS[roles.get(glyph, "muted")]))

    def project_name_clicked(self):
        if self.project is None:
            self.new_project()

    def weigh_films(self):
        size = films_weight(self.project) if self.project else 0
        self.films_action.setText(tr("Ekran videoları klasörü ({})", size_text(size)) if size else tr("Ekran videoları klasörü"))

    def open_films(self):
        place = films_folder(self.project)
        if place:
            self.open_external(place)
        else:
            notify(self, tr("Ekran videoları klasörü"), tr("Bu projede henüz ekran videosu yok. Bir test hata verince videosu kaydedilir."),
                   detail=tr("Hangi testlerin videosunun saklanacağını Ayarlar, Çalıştırma sayfasından seçebilirsin."))

    def open_external(self, path):
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))

    def message(self, content, error=False):
        if error:
            cause = content if isinstance(content, Exception) and is_bug(content) else None
            self.console.appendPlainText(str(content))
            raw, content = str(content), explain(content) if isinstance(content, Exception) else content
            detail = self.trouble(type(cause), cause, cause.__traceback__) if cause else raw if raw != str(content) else ""
            journal.LOG.warning("%s%s", content, f"  [{detail}]" if detail else "")
            self.footer.message(str(content).splitlines()[0], 8000, True, detail=detail)
            notify(self, tr("Bir sorun var"), str(content), error=True, detail=detail)
        else:
            self.footer.message(str(content))

    def call(self, callback):
        try:
            return callback()
        except INVALID_ERRORS as exc:
            self.message(exc, True)
            return None

    def prompt(self, title, label, value=""):
        text, accepted = prompt_text(self, title, label, value)
        return text.strip() if accepted else ""

    def choose_project(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Açılacak proje klasörünü seç"))
        if folder:
            self.open_project(folder)

    def new_project(self):
        alone = self.project is None
        dialog = Sheet(self, tr("Yeni proje"), 540)
        layout = dialog.body
        form = QFormLayout()
        name = QLineEdit()
        name.setObjectName("projectName")
        name.setPlaceholderText(tr("Örnek: Sipariş kontrolleri"))
        form.addRow(tr("Proje adı"), name)
        directory = QLineEdit(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
        directory.setObjectName("projectFolder")
        destination = QHBoxLayout()
        destination.addWidget(directory, 1)

        def browse():
            folder = QFileDialog.getExistingDirectory(dialog, tr("Projeyi kaydedeceğin klasörü seç"), directory.text())
            if folder:
                directory.setText(folder)

        destination.addWidget(button(tr("Gözat"), browse))
        form.addRow(tr("Üst klasör"), destination)
        layout.addLayout(form)
        feedback = muted("")
        feedback.setWordWrap(True)
        layout.addWidget(feedback)
        layout.addStretch()
        bar = GlideRow()
        bar.addStretch()
        bar.addWidget(button(tr("Vazgeç"), dialog.reject))

        def create():
            try:
                if not directory.text().strip():
                    raise ValueError(tr("Projeyi kaydedeceğin klasörü seç."))
                title = name.text().strip()
                project = Project.create(Path(directory.text().strip()) / slug(title), title)
            except INVALID_ERRORS as exc:
                feedback.setText(explain(exc))
                return
            dialog.accept()
            self.open_project(project.root, alone)
            if self.project and self.project.root == project.root:
                self.footer.message(tr("Proje oluşturuldu: {}", self.project.name), level="success")

        create_btn = button(tr("Projeyi oluştur"), create, primary=True)
        create_btn.setDefault(True)
        create_btn.setEnabled(False)
        name.textChanged.connect(lambda value: create_btn.setEnabled(bool(value.strip())))
        bar.addWidget(create_btn)
        layout.addLayout(bar)
        name.setFocus()
        dialog.exec()

    def draft_idle(self):
        page = self.recording_page
        if page.editable and not page.queued:
            return True
        self.message(tr("Kayıt veya taslak sürüyor. Proje değiştirmeden önce durdur."), True)
        return False

    def claimed(self, project):
        claim = Claim(project.root)
        window = claim.take(self.winId())
        if window is None:
            return claim
        answer = choose(self, tr("Proje zaten açık"), tr("“{}” başka bir Xtudio penceresinde açık.", project.name),
                        (("go", tr("O pencereye geç")), ("stay", tr("Yine de burada aç")), ("", tr("Vazgeç"))),
                        detail=tr("İki pencerede birden çalışırsan kayıtlar birbirinin üstüne yazılabilir. Zamanlı testler yalnız ilk pencerede başlar."), glyph="warning", role="logo")
        if answer == "go":
            bring_forward(window)
        return claim if answer == "stay" else None

    def offer_code(self, shown):
        self.settings.setValue("show_code", bool(shown))
        self.code_action.setChecked(bool(shown))
        for editor in self.findChildren(CaseEditor):
            editor.offer_code()

    def open_last(self):
        root = next(iter(self.settings.value("recent", [], type=list)), "")
        if choice(self.settings, "start_with") != "last" or not root or not (Path(root) / "project.json").is_file():
            return
        claim = Claim(root)
        if claim.take(self.winId()) is None:
            claim.release()
            self.open_project(root)

    def open_project(self, root, adopt=False):
        candidate = self.call(lambda: Project(root))
        if candidate is None or not self.draft_idle():
            return
        claim = self.claim if self.project is not None and self.project.root == candidate.root else self.claimed(candidate)
        if claim is None:
            return
        if self.project is not None and not self.close_project():
            claim is self.claim or claim.release()
            return
        if not claim.held:
            claim.take(self.winId())
        self.claim = claim
        self.project = candidate
        self.call(lambda: recover_all(candidate.path("reports")))
        recent = self.settings.value("recent", [], type=list)
        self.settings.setValue("recent", [str(candidate.root), *(path for path in recent if path != str(candidate.root))][:12])
        self.caption.set_project(candidate.name)
        self.setWindowTitle(f"{candidate.name}  ·  Xtudio")
        self.inspector.set_project(candidate, self.demo_url())
        self.told_broken = set()
        self.message(tr("Proje açıldı · {}", candidate.name))
        self.refresh_project()
        self.images_page.start_over()
        self.update_actions()
        self.recording_page.switch(adopt)
        self.call(self.warn_lost_images)
        if flag(self.settings, "web_open_on_project") and self.settings.value("web_startup", "") and not self.inspector.connected:
            self.inspector.start_at(self.settings.value("web_startup", ""))
            self.inspector.open_browser()

    def project_root(self):
        return self.project.root if self.project else None

    def is_running(self):
        return hasattr(self, "worker") and self.worker.state() != QProcess.ProcessState.NotRunning

    def unsaved_places(self, editors):
        manual, places = not self.settings.value("autosave", True, type=bool), []
        for editor in editors:
            form = editor.steps.step_form() if getattr(editor, "steps", None) else None
            if manual and editor.dirty or form and form.dirty:
                places.append(editor)
        return places

    def allow_leaving(self, editors, whole=False):
        places = self.unsaved_places(editors)
        draft = self.recording_page if whole and (form := self.recording_page.step_form()) and form.dirty else None
        page = self.settings_page if whole and self.settings_page and self.settings_page.dirty else None
        names = [self.display_title(editor) for editor in places] + ([tr("Kayıt")] if draft else []) + ([tr("Ayarlar")] if page else [])
        if not names:
            return True
        answer = unsaved(self, tr("{} içinde değiştirdiklerin kaydedilmedi.", ", ".join(names)))
        if answer == "save":
            return all([steps.settle() for steps in (*(editor.steps for editor in places if getattr(editor, "steps", None)), *([draft] if draft else []))]
                       + [editor.commit() and self.save_editor(editor) for editor in places]) and (page is None or page.save() or self.settings_page is not page)
        if answer == "drop":
            for steps in (*(editor.steps for editor in places if getattr(editor, "steps", None)), *([draft] if draft else [])):
                if (form := steps.step_form()) and form.dirty:
                    form.discard()
            if not self.settings.value("autosave", True, type=bool):
                for editor in places:
                    self.shed(editor)
            return True
        return False

    def at_rest(self, editor):
        form = editor.steps.step_form() if editor.steps else None
        return not editor.dirty and not editor.running and not (form and form.dirty)

    def shed_spare(self):
        editors = self.editors()
        if any(isinstance(editor, DocumentEditor) for editor in editors):
            return
        spare = [editor for editor in editors if isinstance(editor, (CaseEditor, SuiteEditor)) and editor not in (self.current_editor(), self.run_target) and self.at_rest(editor)]
        for editor in sorted(spare, key=lambda editor: editor.used)[:max(0, len(editors) - KEPT_EDITORS)]:
            self.shed(editor)

    def follow_files(self):
        for editor in self.editors():
            if self.at_rest(editor) and editor.altered():
                self.reopen(editor)

    def reopen(self, editor):
        relative, current, page = editor.relative, self.current_editor(), self.pages.currentWidget()
        if relative.endswith(".json") and self.call(lambda: read_json(self.project.path(relative))) is None:
            return False
        self.shed(editor)
        if editor is current:
            self.open_editor(relative)
            self.pages.setCurrentWidget(page)
        return True

    def settle_conflict(self, editor, quiet):
        name = self.display_title(editor)
        self.caption.show_saving("failed")
        if quiet:
            self.footer.message(tr("“{}” bu pencerenin dışında değiştirilmiş, kaydedilmedi. Hangisinin kalacağını seçmek için tıkla.", name), 0, True,
                                place=lambda: isValid(editor) and self.save_editor(editor))
            return False
        answer = choose(self, tr("Dosya dışarıda değişmiş"), tr("“{}” sen düzenlerken başka bir yerde de değiştirilmiş. Hangisi kalsın?", name),
                        (("mine", tr("Buradaki hâli")), ("theirs", tr("Dosyadaki hâli")), ("", tr("Vazgeç"))), glyph="warning", role="logo")
        if answer == "mine":
            editor.witness()
            return self.save_editor(editor)
        return answer == "theirs" and self.reopen(editor)

    def shed(self, editor):
        if editor == self.active_case:
            self.active_case = None
        self.tabs.removeTab(self.tabs.indexOf(editor))
        editor.deleteLater()

    def close_project(self, leaving=False):
        if not self.project:
            return True
        if not leaving and not self.draft_idle():
            return False
        if self.is_running():
            self.message(tr("Test çalışıyor. Projeyi kapatmadan önce testi durdur."), True)
            return False
        if not leaving and not self.allow_leaving(self.editors(), True):
            return False
        if not self.settle():
            return False
        if not all([self.save_all(), self.recording_page.save()]):
            if not ask(self, tr("Kaydedilemeyen değişiklikler"), tr("Bazı dosyalar kaydedilemedi. Değişiklikler silinsin mi?"),
                       tr("Değişiklikleri sil"), tr("Vazgeç"), danger=True):
                return False
        while self.tabs.count() > 1:
            editor = self.tabs.widget(1)
            self.tabs.removeTab(1)
            editor.deleteLater()
        self.project = None
        if self.claim:
            self.claim.release()
        self.claim = None
        self.active_case = self.last_report = None
        self.run_results.clear()
        self.run_outcomes.clear()
        self.caption.set_project("")
        self.browser_label.clear()
        self.properties_dock.hide()
        self.inspector.set_project(None)
        self.inspector.set_test_context("", False)
        self.setWindowTitle("Xtudio")
        self.recording_page.switch()
        self.refresh_project()
        self.images_page.start_over()
        self.update_actions()
        return True

    def recent_menu(self):
        self.recents.clear()
        recent = [path for path in self.settings.value("recent", [], type=list)
                  if (Path(path) / "project.json").is_file()]
        for directory in recent:
            self.recents.addAction(directory, lambda path=directory: self.open_project(path))
        if not recent:
            self.recents.addAction(tr("Son proje bulunamadı")).setEnabled(False)

    def refresh_project(self):
        self.blank.update_workspace()
        self.test_list.refresh()
        if self.results_page.root != self.project_root():
            self.results_page.refresh()
        expanded = {self.tree.topLevelItem(index).text(0) for index in range(self.tree.topLevelItemCount())
                    if self.tree.topLevelItem(index).isExpanded()}
        selected = self.tree.currentItem().data(0, ROLE) if self.tree.currentItem() else None
        self.tree.clear()
        if not self.project:
            if self.watcher.directories():
                self.watcher.removePaths(self.watcher.directories())
            return
        self.follow_files()
        query = folded(self.filter.text())
        watch = {str(self.project.root)}
        for category, prefix in FOLDERS.items():
            base = self.project.path(prefix)
            item = QTreeWidgetItem(self.tree, [category])
            item.setData(0, ROLE, prefix)
            directories = {base: item}
            if base.is_dir():
                watch.add(str(base))
            for path in sorted(base.rglob("*"), key=lambda value: (not value.is_dir(), alphabetic(value))):
                if any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(base).parts):
                    continue
                real = path.resolve()
                if not real.is_relative_to(self.project.root):
                    continue
                relative = real.relative_to(self.project.root).as_posix()
                if path.is_dir():
                    watch.add(str(path))
                    if not query:
                        sub = QTreeWidgetItem(directories.get(path.parent, item), [path.name])
                        sub.setData(0, ROLE, relative)
                        directories[path] = sub
                elif path.is_file():
                    if query and query not in folded(path.relative_to(base).as_posix()):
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
        self.show_environment()
        self.warn_broken()

    def warn_broken(self):
        broken, told = set(self.project.broken), self.told_broken
        self.told_broken = broken
        if broken - told:
            names = ", ".join(sorted(Path(relative).name for relative in broken))
            self.footer.message(tr("{} dosya okunamadı, kalanlar açık: {}. Ayrıntısı için tıkla.", len(broken), names), 0, place=self.validate_project, level="warning")

    def show_environment(self):
        for control in (self.environment, self.environment_label):
            control.setVisible(self.project is not None and self.environment.count() > 1)

    def open_item(self, item):
        relative = item.data(0, ROLE)
        if relative and self.project.path(relative).is_file():
            if relative.startswith(("images/", "regions/", "sounds/")) and relative.endswith(".json"):
                self.show_resource(relative)
            else:
                self.open_editor(relative)

    def open_editor(self, relative):
        if not self.project:
            return None
        planned = relative.split("/")[0] == SCHEDULES
        for index in range(1, self.tabs.count()):
            existing = self.tabs.widget(index)
            if existing.relative == relative or planned and isinstance(existing, ScheduleEditor):
                self.tabs.setCurrentIndex(index)
                self.show_tests()
                if planned:
                    existing.choose(relative.partition("/")[2] or existing.current)
                return existing

        def open_path():
            path = self.project.path(relative)
            if planned:
                editor = ScheduleEditor(self)
                editor.choose(relative.partition("/")[2] or editor.current)
            elif relative.startswith(("test_cases/", "shared_steps/")) and path.suffix == ".json":
                editor = CaseEditor(self.project, relative, inspector=self.inspector, commands=self.case_commands)
                editor.restore(self.run_results.get(editor.data["id"], {}), self.run_outcomes.get(editor.data["id"]))
            elif relative.startswith("test_suites/") and path.suffix == ".json":
                editor = SuiteEditor(self.project, relative, self.inspector)
                editor.open_requested.connect(self.open_editor)
                editor.schedule_requested.connect(lambda: self.open_schedules(relative))
            elif path.suffix in {".zip", ".xml"}:
                self.open_external(path)
                return None
            else:
                editor = DocumentEditor(self.project, relative)
            editor.changed.connect(lambda: self.document_changed(editor))
            if editor.steps:
                editor.steps.edited.connect(self.update_actions)
                editor.steps.grid.filled.connect(self.update_problems)
                editor.steps.noticed.connect(lambda text, step: self.footer.message(text, place=self.step_place(relative, step) if step else None))
                editor.steps.shared_opened.connect(lambda key: self.open_editor(self.project.lookup("shared_steps", key)[0]))
                editor.steps.shared_made.connect(lambda _: self.refresh_project())
                editor.steps.run_requested.connect(lambda partial: self.run(partial=partial))
                editor.image_requested.connect(self.show_image)
                editor.converted.connect(self.open_converted)
                editor.steps.selection_changed.connect(self.update_guide)
            editor.witness()
            index = self.tabs.addTab(editor, self.display_title(editor))
            self.tabs.setTabToolTip(index, relative)
            self.tabs.setCurrentIndex(index)
            self.show_tests()
            self.shed_spare()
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
            self.forget_results(editor)
            self.autosave.start()
            if not self.settings.value("autosave", True, type=bool):
                self.caption.show_saving("waiting")
        self.update_guide()

    def current_editor(self):
        page = self.tabs.currentWidget()
        return page if hasattr(page, "relative") else None

    def editor_changed(self, *_):
        if not hasattr(self, "properties"):
            return
        editor = self.current_editor()
        if editor:
            self.turn += 1
            editor.used = self.turn
        self.test_list.select(editor.relative if editor else "")
        self.tabs.tabBar().setVisible(any(isinstance(self.tabs.widget(index), DocumentEditor) for index in range(self.tabs.count())))
        blank = QWidget()
        form = QVBoxLayout(blank)
        form.setContentsMargins(10, 10, 10, 10)
        if isinstance(editor, CaseEditor):
            self.active_case = editor
            if editor.steps:
                editor.steps.refresh_shared()
            form.addWidget(muted(tr("Adımları Testler ekranındaki sağ panelden düzenle.")))
        elif editor:
            form.addWidget(heading(Path(editor.relative).stem))
            form.addWidget(muted(editor.relative))
            if editor.relative.startswith("objects/"):
                form.addWidget(button(tr("Nesneler ekranını aç"), self.show_inspector))

        else:
            form.addWidget(muted(tr("Özelliklerini görmek için bir proje dosyası aç.")))
        form.addStretch()
        self.properties.setWidget(blank)

        if hasattr(self, "worker"):
            self.update_actions()

    def saved(self, name=""):
        waiting = any(editor.dirty for editor in self.editors())
        self.caption.show_saving("waiting" if waiting else "saved")
        if name:
            self.footer.message(tr("Kaydedildi: ") + name, level="success")

    def save_editor(self, editor, quiet=False):
        if editor is None or not editor.dirty:
            return True
        if editor.altered():
            return self.settle_conflict(editor, quiet)
        try:
            editor.save()
            if editor.relative.startswith("shared_steps/") and self.active_case and self.active_case.steps:
                self.active_case.steps.refresh_shared()
            if editor.relative == "project.json":
                self.project.metadata = Project(self.project.root).metadata
                self.caption.set_project(self.project.name)
                self.setWindowTitle(f"{self.project.name}  ·  Xtudio")
            self.saved("" if quiet else self.display_title(editor))
            return True
        except INVALID_ERRORS as exc:
            self.caption.show_saving("failed")
            self.footer.message(f"{editor.relative}: {explain(exc)}", 5000, True, self.step_place(editor.relative, ""))
            if quiet and isinstance(exc, OSError):
                QTimer.singleShot(SAVE_AGAIN, self, self.autosave_editors)
            if not quiet:
                self.message(exc, True)
            return False

    def autosave_editors(self):
        if self.settings.value("autosave", True, type=bool):
            for index in range(1, self.tabs.count()):
                self.save_editor(self.tabs.widget(index), quiet=True)

    def step_lists(self):
        editors = [self.tabs.widget(index) for index in range(1, self.tabs.count())]
        return [self.recording_page, *(editor.steps for editor in editors if isinstance(editor, CaseEditor) and editor.steps)]

    def save_step(self):
        page = self.pages.currentWidget()
        editor = self.current_editor()
        steps = page if page is self.recording_page else editor.steps if page is self.tests_page and isinstance(editor, CaseEditor) else None
        form = steps.step_form() if steps else None
        return form is None or form.save()

    def settle(self):
        self.images_page.apply()
        return all(steps.settle(True) for steps in self.step_lists())

    def save_current(self):
        if self.settings_page and self.pages.currentWidget() is self.settings_page:
            return self.settings_page.save()
        if not self.save_step():
            return False
        editor, page = self.current_editor(), self.pages.currentWidget()
        if editor:
            if not editor.commit():
                return False
            if editor.dirty:
                return self.save_editor(editor)
        if page is self.recording_page and not page.save():
            self.caption.show_saving("failed")
            return False
        if self.project:
            self.saved(tr("Kayıt taslağı") if page is self.recording_page else self.display_title(editor) if editor and page is self.tests_page else self.project.name)
        return True

    def save_everything(self):
        if self.save_all() and self.recording_page.save():
            self.saved(self.project.name)

    def save_all(self):
        if not all(steps.settle(True) for steps in self.step_lists()[1:]):
            return False
        return all([editor.commit() and self.save_editor(editor) for editor in self.editors()])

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
        if not self.allow_leaving([page]) or self.tabs.indexOf(page) < 0:
            return
        if isinstance(page, CaseEditor) and not page.settle(True):
            return
        if page.commit() and self.save_editor(page):
            self.shed(page)

    def _resource(self, title, label, creator):
        if not self.project:
            return
        name = self.prompt(title, label)
        if name:
            relative = self.call(lambda: creator(name))
            if relative:
                self.refresh_project()
                self.open_editor(relative)

    def new_case(self, mode="steps", folder="test_cases"):
        if isinstance(mode, bool):
            mode = "steps"
        title, label = (tr("Yeni adım seti"), tr("Adım setinin adı")) if folder == "shared_steps" else (tr("Yeni test"), tr("Test adı"))
        self._resource(title, label, lambda value: self.project.create_case(value, mode, folder))

    def new_suite(self, cases=()):
        cases = () if isinstance(cases, bool) else cases

        def create(name):
            relative = self.project.create_suite(name)
            if cases:
                self.project.save(relative, {**read_json(self.project.path(relative)), "cases": [read_json(self.project.path(case))["id"] for case in cases]})
            return relative

        self._resource(tr("Yeni set"), tr("Set adı"), create)

    def prepend_shared(self, cases, key):
        if not self.save_all():
            return
        documents = {relative: read_json(self.project.path(relative)) for relative in cases}
        ready = {relative: data for relative, data in documents.items() if data.get("mode", "steps") == "steps" and not data.get("code_draft")
                 and not any(step.get("action") == SHARED and (step.get("params") or {}).get("shared") == key for step in data.get("steps", []))}

        if self.rewrite({relative: {**data, "steps": [new_step(SHARED, params={"shared": key}), *data.get("steps", [])]} for relative, data in ready.items()}):
            skipped = len(cases) - len(ready)
            self.footer.message(tr("{} testin başına eklendi.", len(ready)) + (tr(" {} test atlandı, zaten kullanıyor veya Python testi.", skipped) if skipped else ""), 8000)

    def rewrite(self, documents):
        def update():
            for relative, data in documents.items():
                self.project.save(relative, data)
            return True

        if not self.call(update):
            return False
        current = self.current_editor().relative if self.current_editor() else ""
        for index in range(self.tabs.count() - 1, 0, -1):
            if self.tabs.widget(index).relative in documents:
                self.close_editor(index)
        self.refresh_project()
        if current in documents:
            page = self.pages.currentWidget()
            self.open_editor(current)
            self.pages.setCurrentWidget(page)
        return True

    def change_suite(self, relative, change):
        if not self.save_all():
            return
        path = self.project.path(relative)

        def update():
            data = read_json(path)
            self.project.save(relative, {**data, "cases": change(data.get("cases", []))})
            return True

        if self.call(update):
            for index in range(self.tabs.count() - 1, 0, -1):
                if self.tabs.widget(index).relative == relative:
                    self.close_editor(index)
            self.refresh_project()
            self.open_editor(relative)

    def add_to_suite(self, relative, cases):
        wanted = [read_json(self.project.path(case))["id"] for case in cases]
        self.change_suite(relative, lambda former: [*former, *(key for key in wanted if key not in former)])

    def drop_from_suite(self, relative, *identifiers):
        self.change_suite(relative, lambda former: [key for key in former if key not in identifiers])

    def place_in_suite(self, relative, identifiers, before="", origin=""):
        if origin and origin != relative:
            self.drop_from_suite(origin, *identifiers)
        self.change_suite(relative, lambda former: placed(former, identifiers, before))

    def open_schedules(self, target="", plan="", new=False):
        if not self.project or not self.save_all():
            return None
        editor = self.open_editor(f"{SCHEDULES}/{plan}" if plan else SCHEDULES)
        if editor and (new or target):
            editor.start_new(target)
        return editor

    def run_suite(self, relative):
        if self.open_editor(relative):
            self.run()

    def new_library(self):
        self._resource(tr("Kütüphane adı"), lambda name: create_library(self.project, name))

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
        self._resource(tr("Ortam adı"), create)

    def text_history(self, field):
        if isinstance(field, QLineEdit):
            return not field.isReadOnly() and field.isUndoAvailable(), not field.isReadOnly() and field.isRedoAvailable()
        document = field.document()
        return not field.isReadOnly() and document.isUndoAvailable(), not field.isReadOnly() and document.isRedoAvailable()

    def histories(self):
        focus, page = QApplication.focusWidget(), self.pages.currentWidget()
        if isinstance(focus, (QLineEdit, QPlainTextEdit)) and focus.window() is self:
            yield focus, *self.text_history(focus)
        if page is self.inspector:
            catalog = self.inspector.catalog
            yield SimpleNamespace(undo=self.inspector.undo_catalog, redo=self.inspector.redo_catalog), catalog.can_undo, catalog.can_redo
        elif page is self.recording_page:
            free = self.recording_page.editable
            yield self.recording_page, free and bool(self.recording_page.draft.past), free and bool(self.recording_page.draft.future)
        elif page is self.tests_page and isinstance(self.current_editor(), CaseEditor):
            editor = self.current_editor()
            if editor.code_view:
                yield editor, *self.text_history(editor.script or editor.code.editor)
            elif editor.steps:
                free = editor.steps.editable
                yield editor, free and bool(editor.steps.model.past), free and bool(editor.steps.model.future)

    def update_history(self, *_):
        if hasattr(self, "footer") and hasattr(self, "worker"):
            states = [(undo, redo) for _, undo, redo in self.histories()]
            self.caption.show_history(any(undo for undo, _ in states), any(redo for _, redo in states))

    def undo(self):
        self.travel("undo", 1)

    def redo(self):
        self.travel("redo", 2)

    def travel(self, name, column):
        source = next((entry[0] for entry in self.histories() if entry[column]), None)
        if source is not None:
            state = self.history_state(source)
            before = state()
            getattr(source, name)()
            newer, older = (before, state()) if name == "undo" else (state(), before)
            if what := change_text(older, newer):
                self.footer.message(tr("Geri alındı: {}", what) if name == "undo" else tr("Yinelendi: {}", what))
        self.update_history()

    def history_state(self, source):
        if isinstance(source, (QLineEdit, QPlainTextEdit)) or isinstance(source, CaseEditor) and source.code_view:
            view = source if not isinstance(source, CaseEditor) else source.script or source.code.editor
            return lambda: view.text() if isinstance(view, QLineEdit) else view.toPlainText()
        if isinstance(source, SimpleNamespace):
            return lambda: {node["id"]: (display_name(node), json.dumps(node, sort_keys=True, default=str)) 
                            for node in (*self.inspector.catalog.groups.values(), *self.inspector.catalog.items)}
        steps = source.steps if isinstance(source, CaseEditor) else source
        steps.settle()
        return lambda: step_state(steps)

    def file_menu(self, position):
        item = self.tree.itemAt(position)
        if not item or not self.project:
            return
        relative = item.data(0, ROLE)
        path = self.project.path(relative)
        menu = Menu(parent=self)
        if path.is_dir():
            if relative.startswith("test_cases"):
                menu.addAction(tr("Yeni test"), lambda: self.new_case(folder=relative))
            if relative == "images":
                menu.addAction(tr("Görsel içe aktar"), self.import_image)
            if relative == "libraries":
                menu.addAction(tr("Yeni kütüphane"), self.new_library)
            if relative == "test_suites":
                menu.addAction(tr("Yeni test seti"), self.new_suite)
            menu.addAction(tr("Klasörü aç"), lambda: self.open_external(path))
        elif path.is_file():
            menu.addAction(tr("Aç"), lambda: self.open_editor(relative))
            menu.addAction(tr("Kullanıldığı yerleri bul"), lambda: self.search(relative, True))
            menu.addAction(tr("Çoğalt"), lambda: self.mutate_resource("duplicate", relative))
            menu.addAction(tr("Yeniden adlandır veya taşı"), lambda: self.mutate_resource("move", relative))
            menu.addAction(tr("Sil"), lambda: self.mutate_resource("delete", relative))
        menu.exec(self.tree.viewport().mapToGlobal(position))

    def title_of(self, relative):
        try:
            data = read_json(self.project.path(relative))
        except ProjectError:
            return Path(relative).name
        return data.get("name") or Path(relative).name if isinstance(data, dict) else Path(relative).name

    def mutate_resource(self, operation, relative):
        if not self.save_all():
            return
        project, users = self.project, []
        if operation == "rename":
            data = read_json(project.path(relative))
            name = self.prompt(tr("Yeniden adlandır"), tr("Yeni ad"), data.get("name", ""))
            if not name or name == data.get("name"):
                return
            callback = lambda: (project.save(relative, {**data, "name": name}), relative)[1]
        elif operation == "move":
            destination = self.prompt(tr("Dosyayı taşı"), tr("Proje içindeki yeni yol"), relative)
            if not destination or destination == relative:
                return
            callback = lambda: (project.move(relative, destination), destination)[1]
        elif operation == "delete":
            name = self.title_of(relative)
            users = sorted({path for path, _, _ in project.search(relative, references=True)})
            if relative.startswith("shared_steps/") and users:
                self.delete_shared(relative, name)
                return
            if any(not path.startswith("test_suites/") for path in users):
                notify(self, tr("Silinemedi"), tr("“{}” başka yerlerde kullanılıyor. Önce oralardan kaldır.", name), detail="\n".join(map(self.title_of, users)))
                return
            text = tr("“{}” şu setlerden de çıkarılıp silinsin mi? {}", name, ", ".join(map(self.title_of, users))) if users else tr("“{}” silinsin mi?", name)
            kept, extra = self.kept_results(relative)
            if not ask(self, tr("Sil"), text, tr("Sil"), tr("Vazgeç"), detail=" ".join((tr("Bu işlem geri alınamaz."), *([tr("Kutuyu işaretlemezsen sonuçları Koşum ekranında kalır.")] if kept else []))),
                       danger=True, extra=extra):
                return

            def callback():
                identifier = read_json(project.path(relative)).get("id") if users or kept else ""
                if extra and extra.isChecked():
                    if relative.startswith("test_cases/"):
                        forget_case(project, identifier)
                    else:
                        for record in kept:
                            delete_run(project, record)
                for path in users:
                    data = read_json(project.path(path))
                    project.save(path, {**data, "cases": [key for key in data.get("cases", []) if key not in {relative, identifier}]})
                project.delete(relative)
                self.results_page.refresh()
                return ""

        else:
            callback = lambda: project.duplicate(relative)
        target = self.call(callback)
        if target is not None:
            for index in range(self.tabs.count() - 1, 0, -1):
                if self.tabs.widget(index).relative in {relative, *users} and operation != "duplicate":
                    self.close_editor(index)
            self.refresh_project()
            if target:
                self.open_editor(target)

    def kept_results(self, relative):
        if not relative.endswith(".json") or not relative.startswith(("test_cases/", "test_suites/")):
            return [], None
        data = read_json(self.project.path(relative))
        kept = runs_of(self.project, data.get("id")) if relative.startswith("test_cases/") else runs_of_set(self.project, data.get("name"))
        if not kept:
            return [], None
        return kept, QCheckBox(tr("Sonuçlarını ve videolarını da sil ({} sonuç, {})", len(kept), size_text(weight(self.project, kept))))

    def delete_shared(self, relative, name):
        used = used_steps(self.project, relative)
        if not ask(self, tr("Sil"), tr("“{}” {} testte kullanılıyor. Silersen o testlerden de çıkar.", name, len(used)), tr("Yine de sil"), tr("Vazgeç"),
                   detail="\n".join((*map(self.title_of, used), "", tr("Bu işlem geri alınamaz."))), danger=True):
            return
        for index in range(self.tabs.count() - 1, 0, -1):
            if self.tabs.widget(index).relative == relative:
                self.close_editor(index)
        if self.rewrite(without_steps(self.project, used)):
            self.call(lambda: self.project.delete(relative))
            self.refresh_project()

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

    def press(self, page, *controls):
        self.go_to(page)
        if control := next((control for control in controls if control.isVisible() and control.isEnabled()), None):
            control.click()

    def stop_draft(self):
        if self.inspector.mode == "record":
            self.press("recording", self.inspector.record_btn)
        else:
            self.recording_page.stop()

    def place_shortcuts(self):
        page = PAGES[self.pages.currentIndex()]
        here = dict(self.place_keys.get(page, ()))
        if self.is_running() or page != "recording":
            here = {action: keys for action, keys in here.items() if keys != "F6"} | {self.stop_action: "F6"}
        for action in {self.stop_action, *(action for pairs in self.place_keys.values() for action, _ in pairs)}:
            wanted = QKeySequence(here.get(action, ""))
            if action.shortcut() != wanted:
                action.setShortcut(wanted)
            if action not in super().actions():
                self.addAction(action)

    def update_actions(self):
        self.place_shortcuts()
        running = self.is_running()
        enabled = self.project is not None
        for action in self.project_actions:
            action.setEnabled(enabled)
        for action in self.run_actions:
            action.setEnabled(enabled and not running)
        self.pause_action.setEnabled(running and self.run_state != "Stopping")
        self.pause_action.setText(tr("Devam et") if self.run_state == "PAUSED" else tr("Duraklat"))
        self.stop_action.setEnabled(running and self.run_state != "Stopping")
        self.step_action.setEnabled(running and self.run_state == "PAUSED")
        self.pause_action.setVisible(running)
        self.stop_action.setVisible(running)
        self.step_action.setVisible(running and self.run_state == "PAUSED")
        self.finish_action.setVisible(running and self.run_state == "PAUSED")
        self.report_action.setVisible(self.last_report is not None)
        self.results_page.set_running(running)
        self.test_list.allow_every()
        self.live_strip.setVisible(self.pages.currentWidget() in (self.tests_page, self.results_page))
        self.live_strip.run(running and self.run_state != "PAUSED")
        self.show_environment()
        self.failure_label.setVisible(enabled)
        self.failure_choice.setVisible(enabled)
        self.failure_choice.setEnabled(not running)
        self.failure_choice.setCurrentIndex(self.failure_choice.findData(choice(self.settings, "run_failure")))
        QTimer.singleShot(0, self, self.fit_run_panel)
        for index in range(1, self.tabs.count()):
            editor = self.tabs.widget(index)
            if isinstance(editor, (CaseEditor, SuiteEditor)):
                editor.set_locked(running)
        self.update_guide()

    def demo_project(self):
        from app.projects.demo import create_demo
        location = work_folder("projects") / "Studio Demo"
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
        answer = choose(self, tr("Önce bir proje gerekli"), tr("Nesneleri veya test adımlarını kaydetmek için bir proje seç."),
                        (("create", tr("Yeni proje")), ("open", tr("Proje aç")), ("", tr("Vazgeç"))), glyph="project")
        if answer == "create":
            self.new_project()
        elif answer == "open":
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
            if not self.editable(editor):
                return False
            if source and not editor.steps.steps:
                steps = [
                    new_step("web.open", params={"browser": source["browser"]}),
                    new_step("web.navigate", params={"url": source["url"]}), *steps,
                ]
            editor.steps.append_steps(steps)
            self.save_editor(editor, quiet=True)
            self.tabs.setCurrentWidget(editor)
            self.inspector.set_test_context(editor.data["name"], False)
            self.message(tr("{} adım teste eklendi", len(steps)))
            return True
        return False

    def editable(self, editor):
        if not editor.ready():
            self.message(tr("{}: kod görünümünde düzeltilmesi gereken bir satır var. Önce onu düzelt.", editor.data['name']), True)
            return False
        if editor.steps.locked:
            self.message(tr("{} çalışıyor. Bitince yeniden dene.", editor.data['name']), True)
            return False
        return editor.settle()

    def open_converted(self, relative):
        self.refresh_project()
        editor = self.open_editor(relative)
        self.message(tr("Python testi oluşturuldu: {}. Adım testi olduğu gibi duruyor.", editor.data['name']))

    def transfer_steps(self, steps, relative, name):
        if relative is None:
            relative = self.call(lambda: self.project.create_case(name))
            if not relative:
                return False
            self.refresh_project()
        editor = self.open_editor(relative)
        if not editor or editor.steps is None:
            return False
        if not self.editable(editor):
            return False
        steps = self.call(lambda: [bring(self.project, step, self.other_projects()) for step in steps])
        if steps is None:
            return False
        editor.steps.append_steps(steps)
        saved = self.save_editor(editor, quiet=True)
        self.pages.setCurrentWidget(self.tests_page)
        self.message(tr("{} adım aktarıldı: {}", len(steps), editor.data['name']))
        return saved is not False

    def validate_objects(self):
        if not self.save_all():
            return
        self.show_inspector()
        inspector = self.inspector
        if not inspector:
            return
        inspector.validate_repository()

    def diagnostics(self):
        from app.doctor import diagnose
        _, info = diagnose(self.project.root if self.project else None)
        self.console.setPlainText(json.dumps(info, ensure_ascii=False, indent=2))
        self.show_history(self.console)

    def relaunch(self):
        root = self.project.root if self.project else None
        self.settings.sync()
        if self.close():
            QProcess.startDetached(sys.executable, [str(ROOT / "main.py"), *([str(root)] if root else [])], str(ROOT))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.project:
            QTimer.singleShot(0, self, self.follow_files)

    def closeEvent(self, event):
        if self.is_running():
            self.closing = True
            self.stop()
            event.ignore()
            return
        if not self.allow_leaving(self.editors(), True) or not self.settle() or not self.close_project(True):
            self.closing = False
            event.ignore()
            return
        if not self.inspector.shutdown():
            self.message(tr("Nesne taraması henüz kapanmadı. Birkaç saniye sonra tekrar kapat."), True)
            event.ignore()
            return
        if self.demo_desktop and self.demo_desktop.state() != QProcess.ProcessState.NotRunning:
            self.demo_desktop.terminate()
            if not self.demo_desktop.waitForFinished(1200):
                self.demo_desktop.kill()
                self.demo_desktop.waitForFinished(1200)
        self.scheduler.shut()
        self.run_card.dismiss()
        self.recording_page.save()
        self.settings.setValue("object_dock_state", self.saveState())
        self.settings.setValue("window_geometry", self.saveGeometry())
        self.settings.setValue("columns", json.dumps(StepTable.chosen))
        self.settings.sync()
        event.accept()
