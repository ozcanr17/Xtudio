from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTreeWidgetItem, QVBoxLayout, QWidget

from app.projects.project import ProjectError, read_json
from app.language import tr
from app.ui.components.delegates import RowTree, SelectionDelegate
from app.ui.objects.object_panel import line
from app.ui.steps.operation_form import FlowLayout
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import Menu, Splitter, button, glyph_button, heading, muted

ROLE = Qt.ItemDataRole.UserRole
IDENTITY = ROLE + 1
STATES = {"PASS": ("check", "success"), "FAIL": ("close", "error"), "ERROR": ("close", "error"), "BLOCKED": ("close", "error"),
          "CANCELLED": ("stop", "muted"), "RUNNING": ("run", "focus"), "PAUSED": ("pause", "next")}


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
        self.add_btn = glyph_button("add", tr("Yeni test veya set"), self.open_add)
        top.addWidget(self.add_btn)
        layout.addLayout(top)
        layout.addWidget(line())
        self.list = RowTree()
        self.list.setHeaderHidden(True)
        self.list.setIndentation(scaled(18))
        self.list.setAccessibleName(tr("Test listesi"))
        self.list.setProperty("inset", True)
        self.list.setSelectionMode(self.list.SelectionMode.ExtendedSelection)
        self.list.setItemDelegate(SelectionDelegate(self.list))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setIconSize(QSize(scaled(15), scaled(15)))
        self.list.itemSelectionChanged.connect(self.chosen_changed)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.menu)
        layout.addWidget(self.list, 1)
        self.current, self.closed = "", set()
        self.list.itemCollapsed.connect(lambda item: self.closed.add(item.data(0, ROLE)))
        self.list.itemExpanded.connect(lambda item: self.closed.discard(item.data(0, ROLE)))

    def items(self):
        found = []
        for index in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(index)
            found += [item, *(item.child(row) for row in range(item.childCount()))]
        return found

    def add_item(self, parent, name, relative="", identifier=""):
        item = QTreeWidgetItem(parent, [name])
        item.setToolTip(0, name)
        item.setData(0, ROLE, relative)
        item.setData(0, IDENTITY, identifier)
        return item

    def read(self, folder):
        project, rows = self.studio.project, []
        for path in sorted(project.path(folder).rglob("*.json")):
            if not path.resolve().is_relative_to(project.root):
                continue
            try:
                data = read_json(path)
            except ProjectError:
                data = {}
            if isinstance(data, dict):
                rows.append((data.get("name") or path.stem, project.relative(path), data))
        return sorted(rows, key=lambda row: row[0].casefold())

    def refresh(self):
        project = self.studio.project
        self.setVisible(project is not None)
        with QSignalBlocker(self.list):
            self.list.clear()
            if not project:
                return
            cases, suites = self.read("test_cases"), self.read("test_suites")
            known = {data.get("id"): (name, relative) for name, relative, data in cases}
            for name, relative, data in cases:
                self.add_item(self.list, name, relative, data.get("id", ""))
            if suites:
                caption = self.add_item(self.list, tr("Test setleri"))
                caption.setFlags(Qt.ItemFlag.NoItemFlags)
                caption.setForeground(0, QColor(colors()["muted"]))
            for name, relative, data in suites:
                owner = self.add_item(self.list, name, relative, data.get("id", ""))
                for identifier in data.get("cases", []):
                    if identifier in known:
                        self.add_item(owner, *known[identifier], identifier)
                owner.setExpanded(relative not in self.closed)
        self.show_states()
        self.select(self.current)

    def show_states(self):
        studio, palette = self.studio, colors()
        live = studio.run_case if studio.is_running() else ""
        for item in self.items():
            relative, identifier = item.data(0, ROLE) or "", item.data(0, IDENTITY)
            status = (studio.run_outcomes.get(identifier) or {}).get("status", "")
            if live and identifier == live and not studio.run_cases.get(live):
                status = "PAUSED" if studio.run_state == "PAUSED" else "RUNNING"
            if not relative:
                continue
            glyph, color = STATES.get(status) or (("set" if relative.startswith("test_suites") else "page"), "faint")
            item.setIcon(0, QIcon(icon_pixmap(glyph, palette[color], scaled(15))))

    def select(self, relative):
        self.current = relative
        chosen = self.list.selectedItems()
        if relative and any(item.data(0, ROLE) == relative for item in chosen):
            return
        with QSignalBlocker(self.list):
            self.list.clearSelection()
            if item := next((item for item in self.items() if relative and item.data(0, ROLE) == relative), None):
                self.list.setCurrentItem(item)
        self.list.viewport().update()

    def chosen(self):
        return list(dict.fromkeys(relative for item in self.list.selectedItems() if (relative := item.data(0, ROLE))))

    def chosen_changed(self):
        chosen = self.chosen()
        if len(chosen) == 1 and len(self.list.selectedItems()) == 1:
            self.studio.open_editor(chosen[0])

    def open_add(self):
        menu = Menu(parent=self)
        menu.addAction(tr("Yeni test"), self.studio.new_case)
        menu.addAction(tr("Yeni Python testi"), lambda: self.studio.new_case(mode="python"))
        menu.addAction(tr("Yeni test seti"), lambda: self.studio.new_suite())
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def menu(self, position):
        item = self.list.itemAt(position)
        relative = item.data(0, ROLE) if item else ""
        if not relative:
            return
        studio, menu, free = self.studio, Menu(parent=self), not self.studio.is_running()
        chosen = self.chosen() if relative in self.chosen() else [relative]
        cases = [path for path in chosen if path.startswith("test_cases/")]
        suites = [(path, name) for name, path, _ in self.read("test_suites")]
        many, owner = len(chosen) > 1, item.parent().data(0, ROLE) if item.parent() else ""
        if cases and len(cases) == len(chosen) or not many:
            menu.addAction(tr("Seçilen {} testi çalıştır", len(cases)) if many else tr("Çalıştır"),
                           lambda: studio.run(cases=tuple(cases)) if cases else studio.run_suite(relative)).setEnabled(free)
        if not many:
            menu.addAction(tr("Zamanla…"), lambda: studio.open_schedules(relative))
        if cases:
            menu.addSeparator()
            menu.addAction(tr("Seçilenlerden set oluştur") if many else tr("Bu testle yeni set oluştur"), lambda: studio.new_suite(cases)).setEnabled(free)
            into = menu.addMenu(tr("Sete ekle"))
            into.setEnabled(free and bool(suites))
            for path, name in suites:
                into.addAction(name, lambda path=path: studio.add_to_suite(path, cases))
        if owner:
            menu.addAction(tr("Setten çıkar"), lambda: studio.drop_from_suite(owner, item.data(0, IDENTITY))).setEnabled(free)
        if not many:
            menu.addSeparator()
            for label, operation in ((tr("Yeniden adlandır"), "rename"), (tr("Çoğalt"), "duplicate"), (tr("Dosyayı taşı"), "move"), (tr("Sil"), "delete")):
                menu.addAction(label, lambda operation=operation: studio.mutate_resource(operation, relative)).setEnabled(free)
        menu.exec(self.list.viewport().mapToGlobal(position))


class TestSplit(Splitter):
    __test__ = False

    def __init__(self):
        super().__init__()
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
