from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSplitter, QVBoxLayout, QWidget

from app.projects.project import ProjectError, read_json
from app.language import tr
from app.ui.components.delegates import SelectionDelegate
from app.ui.objects.object_panel import line
from app.ui.steps.operation_form import FlowLayout
from app.ui.components.theme import scaled
from app.ui.components.widgets import Menu, button, glyph_button, heading, muted

ROLE = Qt.ItemDataRole.UserRole


class TestList(QFrame):
    __test__ = False

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setProperty("panel", True)
        self.setMinimumWidth(150)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(15, 9, 8, 9)
        top.addWidget(heading(tr("Testler")), 1)
        self.add_btn = glyph_button("add", tr("Yeni test veya paket"), self.open_add)
        top.addWidget(self.add_btn)
        layout.addLayout(top)
        layout.addWidget(line())
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Test listesi"))
        self.list.setProperty("inset", True)
        self.list.setItemDelegate(SelectionDelegate(self.list))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self.open_item)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.menu)
        layout.addWidget(self.list, 1)
        self.current = ""

    def refresh(self):
        project = self.studio.project
        self.setVisible(project is not None)
        with QSignalBlocker(self.list):
            self.list.clear()
            if not project:
                return
            for folder in ("test_cases", "test_suites"):
                rows = []
                for path in sorted(project.path(folder).rglob("*.json")):
                    if not path.resolve().is_relative_to(project.root):
                        continue
                    try:
                        data = read_json(path)
                    except ProjectError:
                        data = {}
                    if isinstance(data, dict):
                        rows.append((data.get("name") or path.stem, project.relative(path)))
                if rows and folder == "test_suites":
                    title = QListWidgetItem(tr("Test paketleri"))
                    title.setFlags(Qt.ItemFlag.NoItemFlags)
                    self.list.addItem(title)
                for name, relative in sorted(rows, key=lambda row: row[0].casefold()):
                    item = QListWidgetItem(name)
                    item.setData(ROLE, relative)
                    item.setToolTip(name)
                    self.list.addItem(item)
        self.select(self.current)

    def select(self, relative):
        self.current = relative
        with QSignalBlocker(self.list):
            item = next((self.list.item(row) for row in range(self.list.count()) if self.list.item(row).data(ROLE) == relative and relative), None)
            self.list.setCurrentItem(item)
            if item is None:
                self.list.clearSelection()

    def open_item(self, item, _=None):
        if item and item.data(ROLE):
            self.studio.open_editor(item.data(ROLE))

    def open_add(self):
        menu = Menu(parent=self)
        menu.addAction(tr("Yeni test"), self.studio.new_case)
        menu.addAction(tr("Yeni Python testi"), lambda: self.studio.new_case(mode="python"))
        menu.addAction(tr("Yeni test paketi"), self.studio.new_suite)
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def menu(self, position):
        item = self.list.itemAt(position)
        relative = item.data(ROLE) if item else ""
        if not relative:
            return
        menu, running = Menu(parent=self), self.studio.is_running()
        for label, operation in ((tr("Yeniden adlandır"), "rename"), (tr("Çoğalt"), "duplicate"), (tr("Dosyayı taşı"), "move"), (tr("Sil"), "delete")):
            menu.addAction(label, lambda operation=operation: self.studio.mutate_resource(operation, relative)).setEnabled(not running)
        menu.exec(self.list.viewport().mapToGlobal(position))


class TestSplit(QSplitter):
    __test__ = False

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(12)
        self.narrow = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < scaled(1000)
        if narrow != self.narrow:
            self.narrow = narrow
            size = scaled(150 if narrow else 210)
            self.setSizes([size, max(1, self.width() - size)])


class Workspace(QFrame):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setObjectName("testWorkspace")
        self.setProperty("panel", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(10)
        layout.addStretch()
        self.project_name = QLabel()
        self.project_name.setProperty("title", True)
        self.project_name.setTextFormat(Qt.TextFormat.PlainText)
        self.project_name.setWordWrap(True)
        layout.addWidget(self.project_name)
        self.case_hint = muted("")
        self.case_hint.setWordWrap(True)
        layout.addWidget(self.case_hint)
        holder, flow = QWidget(), FlowLayout()
        holder.setLayout(flow)
        self.new_case = button(tr("Yeni test"), studio.new_case, glyph="add")
        self.open_project = button(tr("Proje aç"), studio.choose_project)
        self.new_project = button(tr("Yeni proje"), studio.new_project)
        self.demo_project = button(tr("Örnek projeyi aç"), studio.demo_project)
        self.recent = button("", self.open_recent, quiet=True)
        for control in (self.new_case, self.open_project, self.new_project, self.demo_project, self.recent):
            flow.addWidget(control)
        layout.addWidget(holder)
        layout.addStretch(2)
        self.update_workspace()

    def update_workspace(self):
        project = self.studio.project
        self.last_project = next((path for path in self.studio.settings.value("recent", [], type=list)
                                  if (Path(path) / "project.json").is_file()), None)
        self.new_case.setVisible(project is not None)
        for control in (self.open_project, self.new_project, self.demo_project):
            control.setVisible(project is None)
        self.recent.setVisible(not project and bool(self.last_project))
        if self.last_project:
            self.recent.setText(tr("Son proje: {}", Path(self.last_project).name))
            self.recent.setToolTip(self.last_project)
        if not project:
            self.project_name.setText(tr("Testler bir projede durur"))
            self.case_hint.setText(tr("Bir proje aç veya oluştur. Örnek projede çalıştırabileceğin hazır bir web testi var."))
            return
        has_tests = any(next(project.path(folder).rglob("*.json"), None) for folder in ("test_cases", "test_suites"))
        self.project_name.setText(tr("Soldan bir test seç") if has_tests else tr("Bu projede henüz test yok"))
        self.case_hint.setText(tr("Adımları, ayarları ve son çalıştırmanın sonucu burada açılır.") if has_tests else
                               tr("Yeni bir test oluştur veya Kayıt ekranındaki taslağı teste aktar."))

    def open_recent(self):
        if self.last_project:
            self.studio.open_project(self.last_project)
