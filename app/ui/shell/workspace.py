from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTreeWidgetItem, QVBoxLayout, QWidget

from app.projects.project import ProjectError, read_json
from app.language import tr
from app.ui.components.delegates import RowTree, SelectionDelegate
from app.ui.objects.object_panel import line
from app.ui.steps.operation_form import FlowLayout
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import Menu, Splitter, button, glyph_button, heading, muted

ROLE = Qt.ItemDataRole.UserRole
IDENTITY = ROLE + 1
STATES = {"PASS": ("check", "success"), "FAIL": ("close", "error"), "ERROR": ("close", "error"), "BLOCKED": ("close", "error"),
          "CANCELLED": ("stop", "muted"), "RUNNING": ("run", "focus"), "PAUSED": ("pause", "next")}


class SetTree(RowTree):
    dropped = Signal(str, list)

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.setAcceptDrops(True)

    def target(self, event):
        item = self.itemAt(event.position().toPoint()) if event.source() is self.source else None
        return (item.parent() or item).data(0, ROLE) if item else ""

    def dragEnterEvent(self, event):
        event.setAccepted(event.source() is self.source)

    def dragMoveEvent(self, event):
        event.setAccepted(bool(self.target(event)))

    def dropEvent(self, event):
        if relative := self.target(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.dropped.emit(relative, [item.data(0, ROLE) for item in self.source.selectedItems()])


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
        self.list = RowTree()
        self.sets = SetTree(self.list)
        self.shared, self.shared_top = RowTree(), None
        self.count, self.set_count, self.shared_count = muted(""), muted(""), muted("")
        self.add_btn = glyph_button("add", tr("Yeni test"), self.open_add)
        self.add_set_btn = glyph_button("add", tr("Yeni test seti"), lambda: studio.new_suite())
        self.add_shared_btn = glyph_button("add", tr("Yeni ortak adımlar"), lambda: studio.new_case(folder="shared_steps"))
        self.set_hint = muted(tr("Birlikte çalışacak testleri seçip sağ tıkla veya buradan yeni set oluştur."))
        self.set_hint.setWordWrap(True)
        self.set_hint.setContentsMargins(15, 8, 12, 12)
        for tree, title, count, add in ((self.list, tr("Testler"), self.count, self.add_btn), (self.shared, tr("Ortak adımlar"), self.shared_count, self.add_shared_btn), (self.sets, tr("Test setleri"), self.set_count, self.add_set_btn)):
            top, row = QWidget(), QHBoxLayout()
            top.setLayout(row)
            top.setProperty("section", True)
            row.setContentsMargins(15, 7, 8, 7)
            row.setSpacing(8)
            row.addWidget(heading(title))
            row.addWidget(count, 1)
            row.addWidget(add)
            if tree is not self.list:
                layout.addWidget(line())
            if tree is self.shared:
                self.shared_top = top
            layout.addWidget(top)
            layout.addWidget(line())
            tree.setHeaderHidden(True)
            tree.setAccessibleName(title)
            tree.setProperty("inset", True)
            tree.setSelectionMode(tree.SelectionMode.ExtendedSelection)
            tree.setItemDelegate(SelectionDelegate(tree))
            tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            tree.setIconSize(QSize(scaled(17), scaled(17)))
            tree.itemSelectionChanged.connect(lambda tree=tree: self.chosen_changed(tree))
            tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tree.customContextMenuRequested.connect(lambda position, tree=tree: self.menu(tree, position))
            layout.addWidget(tree, tree is self.list)
        layout.addWidget(self.set_hint)
        self.list.setRootIsDecorated(False)
        self.shared.setRootIsDecorated(False)
        self.shared.setDragDropMode(self.shared.DragDropMode.NoDragDrop)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(self.list.DragDropMode.DragOnly)
        self.sets.setIndentation(scaled(18))
        self.sets.dropped.connect(lambda relative, cases: QTimer.singleShot(0, lambda: studio.add_to_suite(relative, cases)))
        self.current, self.closed = "", set()
        self.sets.itemCollapsed.connect(lambda item: self.folded(item, True))
        self.sets.itemExpanded.connect(lambda item: self.folded(item, False))

    def folded(self, item, closed):
        (self.closed.add if closed else self.closed.discard)(item.data(0, ROLE))
        self.fit_sets()

    def fit_sets(self):
        shown = self.shared.topLevelItemCount()
        for control in (self.shared, self.shared_top):
            control.setVisible(bool(shown))
        if shown:
            tall = self.shared.visualItemRect(self.shared.topLevelItem(0)).height() or scaled(32)
            self.shared.setFixedHeight(max(tall, min(shown * tall + 8, self.height() // 4)))
        rows = sum(1 + (item.childCount() if item.isExpanded() else 0) for item in map(self.sets.topLevelItem, range(self.sets.topLevelItemCount())))
        self.sets.setVisible(bool(rows))
        self.set_hint.setVisible(not rows)
        if rows:
            tall = self.sets.visualItemRect(self.sets.topLevelItem(0)).height() or scaled(32)
            self.sets.setFixedHeight(max(tall, min(rows * tall + 8, self.height() // 2)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_sets()

    def items(self):
        found = []
        for tree in (self.list, self.shared, self.sets):
            for index in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(index)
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
        with QSignalBlocker(self.list), QSignalBlocker(self.shared), QSignalBlocker(self.sets):
            for tree in (self.list, self.shared, self.sets):
                tree.clear()
            if not project:
                return
            cases, suites = self.read("test_cases"), self.read("test_suites")
            known = {data.get("id"): (name, relative) for name, relative, data in cases}
            for name, relative, data in cases:
                self.add_item(self.list, name, relative, data.get("id", ""))
            shared = self.read("shared_steps")
            for name, relative, data in shared:
                self.add_item(self.shared, name, relative, data.get("id", ""))
            for name, relative, data in suites:
                owner = self.add_item(self.sets, name, relative, data.get("id", ""))
                for identifier in data.get("cases", []):
                    if identifier in known:
                        self.add_item(owner, *known[identifier], identifier)
                owner.setExpanded(relative not in self.closed)
        self.count.setText(str(len(cases) or ""))
        self.shared_count.setText(str(len(shared) or ""))
        self.set_count.setText(str(len(suites) or ""))
        self.fit_sets()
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
            glyph, color = STATES.get(status) or ("set" if relative.startswith("test_suites") else "group" if relative.startswith("shared_steps") else "page", "muted")
            item.setIcon(0, icon(glyph, palette[color], size=scaled(17)))

    def picked(self):
        return [*self.list.selectedItems(), *self.shared.selectedItems(), *self.sets.selectedItems()]

    def select(self, relative):
        self.current = relative
        if relative and any(item.data(0, ROLE) == relative for item in self.picked()):
            return
        with QSignalBlocker(self.list), QSignalBlocker(self.shared), QSignalBlocker(self.sets):
            for tree in (self.list, self.shared, self.sets):
                tree.clearSelection()
            if item := next((item for item in self.items() if relative and item.data(0, ROLE) == relative), None):
                item.treeWidget().setCurrentItem(item)
        for tree in (self.list, self.shared, self.sets):
            tree.viewport().update()

    def chosen(self):
        return list(dict.fromkeys(relative for item in self.picked() if (relative := item.data(0, ROLE))))

    def chosen_changed(self, tree):
        for other in (self.list, self.shared, self.sets):
            if other is not tree and tree.selectedItems() and other.selectedItems():
                with QSignalBlocker(other):
                    other.clearSelection()
                other.viewport().update()
        chosen = self.chosen()
        if len(chosen) == 1 and len(self.picked()) == 1:
            self.studio.open_editor(chosen[0])

    def open_add(self):
        menu = Menu(parent=self)
        menu.addAction(tr("Yeni test"), self.studio.new_case)
        menu.addAction(tr("Yeni Python testi"), lambda: self.studio.new_case(mode="python"))
        menu.addSeparator()
        menu.addAction(tr("Yeni ortak adımlar"), lambda: self.studio.new_case(folder="shared_steps"))
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def menu(self, tree, position):
        item = tree.itemAt(position)
        relative = item.data(0, ROLE) if item else ""
        if not relative:
            return
        studio, menu, free = self.studio, Menu(parent=self), not self.studio.is_running()
        chosen = self.chosen() if relative in self.chosen() else [relative]
        cases = [path for path in chosen if path.startswith("test_cases/")]
        suites = [(path, name) for name, path, _ in self.read("test_suites")]
        many, owner = len(chosen) > 1, item.parent().data(0, ROLE) if item.parent() else ""
        common = relative.startswith("shared_steps/")
        if common and not many:
            menu.addAction(tr("Çalıştır"), lambda: studio.run(cases=(relative,))).setEnabled(free)
        elif cases and len(cases) == len(chosen) or not many:
            menu.addAction(tr("Seçilen {} testi çalıştır", len(cases)) if many else tr("Çalıştır"),
                           lambda: studio.run(cases=tuple(cases)) if cases else studio.run_suite(relative)).setEnabled(free)
        if not many and not common:
            menu.addAction(tr("Zamanla…"), lambda: studio.open_schedules(relative))
        if cases:
            menu.addSeparator()
            menu.addAction(tr("Seçilenlerden set oluştur") if many else tr("Bu testle yeni set oluştur"), lambda: studio.new_suite(cases)).setEnabled(free)
            into = menu.addMenu(tr("Sete ekle"))
            into.setEnabled(free and bool(suites))
            for path, name in suites:
                into.addAction(name, lambda path=path: studio.add_to_suite(path, cases))
            if shared := self.read("shared_steps"):
                start = menu.addMenu(tr("Başına ortak adım ekle"))
                start.setEnabled(free)
                for name, _, data in shared:
                    start.addAction(name, lambda key=data.get("case_id"): studio.prepend_shared(cases, key))
        if owner:
            menu.addAction(tr("Setten çıkar"), lambda: studio.drop_from_suite(owner, item.data(0, IDENTITY))).setEnabled(free)
        if not many:
            menu.addSeparator()
            for label, operation in ((tr("Yeniden adlandır"), "rename"), (tr("Çoğalt"), "duplicate"), (tr("Dosyayı taşı"), "move"), (tr("Sil"), "delete")):
                menu.addAction(label, lambda operation=operation: studio.mutate_resource(operation, relative)).setEnabled(free)
        menu.exec(tree.viewport().mapToGlobal(position))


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
