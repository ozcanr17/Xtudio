from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QFrame, QBoxLayout, QHBoxLayout, QHeaderView, QLineEdit, QTreeWidgetItem, QVBoxLayout, QWidget

from app.projects import schedules
from app.projects.project import ProjectError, placed, read_json
from app.language import folded, tr
from app.ui.components.delegates import DropTree, TreeDelegate
from app.ui.editors.schedule_editor import SCHEDULES, remove_plan, switch_plan, targets
from app.ui.steps.operation_form import FlowLayout
from app.ui.components.theme import colors, icon, scaled
from app.ui.components.widgets import Menu, Splitter, blank_page, button, glyph_button, muted, show_fold

ROLE = Qt.ItemDataRole.UserRole
IDENTITY = ROLE + 1
SUITES, TESTS, SHARED_STEPS = FOLDERS = ("test_suites", "test_cases", "shared_steps")
GROUPS = {SUITES: (tr("Test setleri"), "set", tr("Sırayla birlikte çalışan testler. Testleri buraya sürükleyerek ekle ve sırala.")),
          TESTS: (tr("Testler"), "page", tr("Tek başına çalışan testler. Bir sete eklemek için setin üstüne sürükle.")),
          SHARED_STEPS: (tr("Adım setleri"), "group", tr("Birçok testte yinelenen adımlar. Açık testin adımları arasına sürükle. Listedeki bir testin üstüne bırakırsan başına eklenir."))}
COUNTS = {TESTS: tr("{} test"), SHARED_STEPS: tr("{} set"), SUITES: tr("{} set")}
STATES = {"PASS": ("check", "success"), "FAIL": ("close", "error"), "ERROR": ("close", "error"), "BLOCKED": ("close", "error"),
          "CANCELLED": ("stop", "muted"), "RUNNING": ("run", "focus"), "PAUSED": ("pause", "next")}


RUN_ALL = tr("Tüm testleri çalıştır")


def folder_of(item):
    return (item.data(0, ROLE) or "").split("/")[0]


def owner_of(item):
    return item.parent().data(0, ROLE) if item.parent() and item.parent().parent() else ""


class SideTree(DropTree):
    pressed_key = Signal(int)

    def __init__(self):
        super().__init__()
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.header().setStretchLastSection(False)
        self.header().setMinimumSectionSize(0)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.setProperty("inset", True)
        self.setItemDelegate(TreeDelegate(self))
        self.setIndentation(scaled(15))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setIconSize(QSize(scaled(17), scaled(17)))
        self.setExpandsOnDoubleClick(False)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def keyPressEvent(self, event):
        if self.selectedItems() and event.key() in {Qt.Key.Key_Delete, Qt.Key.Key_F2}:
            self.pressed_key.emit(event.key())
            event.accept()
        else:
            super().keyPressEvent(event)

    def add_item(self, parent, name, relative="", identifier=""):
        item = QTreeWidgetItem(parent, [name])
        item.setToolTip(0, name)
        item.setData(0, ROLE, relative)
        item.setData(0, IDENTITY, identifier)
        return item

    def pick(self, relative, items):
        if relative and any(item.data(0, ROLE) == relative for item in self.selectedItems()):
            return
        with QSignalBlocker(self):
            self.clearSelection()
            if item := next((item for item in items if relative and item.data(0, ROLE) == relative), None):
                self.setCurrentItem(item)
        self.viewport().update()


class PlanTree(SideTree):
    def __init__(self):
        super().__init__()
        self.setIndentation(scaled(30))
        self.setAcceptDrops(False)
        self.setAccessibleName(tr("Zamanlı testler"))

    def items(self):
        return [self.topLevelItem(row) for row in range(self.topLevelItemCount())]


class PlanArea(QFrame):
    asked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)

    @staticmethod
    def carried(event):
        sources = getattr(event.source(), "sources", ())
        return sources[0].data(0, ROLE) if len(sources) == 1 and folder_of(sources[0]) in {TESTS, SUITES} else ""

    def dragEnterEvent(self, event):
        event.setAccepted(bool(self.carried(event)))

    def dragMoveEvent(self, event):
        event.setAccepted(bool(self.carried(event)))

    def dropEvent(self, event):
        if relative := self.carried(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.asked.emit(relative)


class TestTree(SideTree):
    __test__ = False
    dropped = Signal(str, str, list, str, str)
    dragging = Signal()
    released, dragged = Signal(), Signal()

    def __init__(self):
        super().__init__()
        self.sources, self.pressing, self.keys = [], False, {}
        self.setSelectionMode(self.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(self.DragDropMode.DragDrop)
        self.setAccessibleName(tr("Test setleri, testler ve adım setleri"))

    def shared_keys(self):
        return [self.keys[key] for item in self.sources if (key := item.data(0, IDENTITY)) in self.keys] if self.sources and folder_of(self.sources[0]) == SHARED_STEPS else []

    def mousePressEvent(self, event):
        self.pressing = event.button() == Qt.MouseButton.LeftButton
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.pressing:
            self.pressing = False
            self.released.emit()

    def startDrag(self, supported_actions):
        self.sources, self.pressing = self.selectedItems(), False
        if self.sources and len({(folder_of(item), owner_of(item)) for item in self.sources}) == 1:
            self.dragging.emit()
            drag = QDrag(self)
            drag.setMimeData(self.mimeData(self.sources))
            drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, Qt.DropAction.MoveAction)
        self.sources = []
        self.dragging.emit()
        self.dragged.emit()
        self.clear_line()

    def target_at(self, point):
        item = self.itemAt(point)
        if not self.sources or not item or item in self.sources:
            return None
        rect, kind, origin = self.visualItemRect(item), folder_of(self.sources[0]), owner_of(self.sources[0])
        upper = point.y() < rect.center().y()
        if kind == TESTS and folder_of(item) == SUITES and item.parent():
            return "suite", item.data(0, ROLE), "", rect.bottom(), rect.left() + self.indentation()
        if kind == SHARED_STEPS and folder_of(item) == TESTS and item.parent() and not owner_of(item):
            return "start", item.data(0, ROLE), "", rect.bottom(), rect.left() + self.indentation()
        if kind != folder_of(item) or not item.parent() or origin and not owner_of(item):
            return None
        below = None if upper else item.parent().child(item.parent().indexOfChild(item) + 1)
        before = item.data(0, IDENTITY) if upper else below.data(0, IDENTITY) if below else ""
        place = "suite" if owner_of(item) else "order"
        last = item
        while not upper and last.isExpanded() and last.childCount():
            last = last.child(last.childCount() - 1)
        return place, owner_of(item) or kind, before, rect.top() if upper else self.visualItemRect(last).bottom(), rect.left()

    def dragEnterEvent(self, event):
        event.setAccepted(event.source() is self and bool(self.sources))

    def dragMoveEvent(self, event):
        super().dragMoveEvent(event)
        target = self.target_at(event.position().toPoint())
        self.drop_line = target[3:] if target else None
        event.setAccepted(bool(target))
        self.viewport().update()

    def dropEvent(self, event):
        target = self.target_at(event.position().toPoint())
        self.clear_line()
        event.setAccepted(bool(target))
        if target:
            event.setDropAction(Qt.DropAction.CopyAction)
            place, goal, before = target[:3]
            copying = event.modifiers() & Qt.KeyboardModifier.ControlModifier
            self.dropped.emit(place, goal, [item.data(0, IDENTITY) for item in self.sources], before, "" if copying else owner_of(self.sources[0]))


class TestList(QWidget):
    __test__ = False
    refreshed = Signal()

    def content_width(self):
        metrics, widest = self.fontMetrics(), 0
        for item in [*self.groups.values(), *self.items(), *self.plans.items()]:
            depth, owner = 2 * int(item.treeWidget() is self.plans), item.parent()
            while owner:
                depth, owner = depth + 1, owner.parent()
            aside = metrics.horizontalAdvance(item.text(1)) + scaled(14) if item.text(1) else 0
            widest = max(widest, metrics.horizontalAdvance(item.text(0)) + aside + (depth + 1) * self.tree.indentation() + (scaled(34) if depth else 0))
        return widest + scaled(38)

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setMinimumWidth(150)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.split = Splitter(Qt.Orientation.Vertical)
        self.split.setHandleWidth(10)
        self.wanted = studio.settings.value("plans_height", 0, type=int)
        self.tests_area, self.plans_area = QFrame(), PlanArea()
        for panel in (self.tests_area, self.plans_area):
            panel.setProperty("panel", True)
            self.split.addWidget(panel)
        self.split.setStretchFactor(0, 1)
        self.split.splitterMoved.connect(self.plans_resized)
        outer.addWidget(self.split)
        layout = QVBoxLayout(self.tests_area)
        layout.setContentsMargins(1, 1, 1, 6)
        layout.setSpacing(4)
        self.top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.top.setContentsMargins(10, 9, 8, 3)
        self.top.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("Test ara"))
        self.filter.setAccessibleName(tr("Test ara"))
        self.filter.setClearButtonEnabled(True)
        self.filter.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.filter.textChanged.connect(self.sift)
        self.add_btn = glyph_button("add", tr("Yeni test, adım seti veya test seti"), self.open_add)
        self.add_btn.setProperty("tool", True)
        self.every_btn = glyph_button("run", RUN_ALL, lambda: self.studio.run(cases=(TESTS,)))
        self.every_btn.setProperty("tool", True)
        self.every_btn.setToolTip(tr("Testler listesindeki her testi bir kez çalıştırır. Setler ve zamanlamalar ayrıca çalışmaz."))
        self.fold_btn = glyph_button("close_all", tr("Hepsini kapat"), self.fold_all)
        self.fold_btn.setProperty("tool", True)
        row.addWidget(self.every_btn)
        row.addWidget(self.fold_btn)
        row.addStretch()
        row.addWidget(self.add_btn)
        self.top.addWidget(self.filter, 1)
        self.top.addLayout(row)
        layout.addLayout(self.top)
        self.tree, self.plans, self.groups = TestTree(), PlanTree(), {}
        layout.addWidget(self.tree, 1)
        self.current, self.closed = "", set()
        self.tree.itemSelectionChanged.connect(self.chosen_changed)
        self.tree.released.connect(self.chosen_changed)
        self.tree.dragged.connect(lambda: self.select(self.current))
        self.tree.customContextMenuRequested.connect(self.menu)
        self.tree.itemCollapsed.connect(lambda item: self.folded(item, True))
        self.tree.itemExpanded.connect(lambda item: self.folded(item, False))
        self.tree.itemClicked.connect(lambda item, _: item.parent() or item.setExpanded(not item.isExpanded()))
        self.tree.pressed_key.connect(self.key_pressed)
        self.tree.dragging.connect(self.sift)
        self.tree.dropped.connect(lambda *drop: QTimer.singleShot(0, self, lambda: self.settle(*drop)))
        self.build_plans()

    def build_plans(self):
        layout = QVBoxLayout(self.plans_area)
        layout.setContentsMargins(1, 9, 1, 10)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setContentsMargins(6, 0, 8, 0)
        row.setSpacing(6)
        self.plans_btn = button(tr("Zamanlı testler"), lambda: self.studio.open_schedules(), quiet=True)
        self.plans_btn.setProperty("group", True)
        self.plans_btn.setToolTip(tr("Belirlediğin saatte kendiliğinden çalışır. Zamanlamak için bir testi veya seti buraya sürükle."))
        self.plan_btn = glyph_button("add", tr("Yeni zamanlama"), lambda: self.studio.open_schedules(new=True))
        self.plan_btn.setProperty("tool", True)
        row.addWidget(self.plans_btn)
        row.addStretch()
        row.addWidget(self.plan_btn)
        layout.addLayout(row)
        self.no_plans = muted(tr("Bir testi buraya sürükle veya + ile zamanla."))
        self.no_plans.setWordWrap(True)
        self.no_plans.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.no_plans.setContentsMargins(17, 0, 12, 0)
        layout.addWidget(self.no_plans, 1)
        layout.addWidget(self.plans, 1)
        self.plans.itemSelectionChanged.connect(self.plan_changed)
        self.plans.itemClicked.connect(lambda *_: self.plan_changed())
        self.plans.customContextMenuRequested.connect(self.plan_menu)
        self.plans.pressed_key.connect(self.plan_key)
        self.plans_area.asked.connect(lambda relative: QTimer.singleShot(0, self, lambda: self.studio.open_schedules(relative)))

    def fit_plans(self):
        shown = [item for item in self.plans.items() if not item.isHidden()]
        self.no_plans.setVisible(not self.plans.items())
        self.plans.setVisible(bool(shown))
        row = self.plans.visualItemRect(shown[0]).height() if shown else 0
        around = self.plans_area.layout().contentsMargins()
        head = around.top() + around.bottom() + self.plan_btn.sizeHint().height() + self.plans_area.layout().spacing()
        inner = max(2, len(shown)) * row + 12 if shown else self.no_plans.heightForWidth(max(120, self.width() - 4)) + 6
        self.plans_area.setMinimumHeight(head + min(inner, 2 * row + 12 if shown else inner))
        height = max(self.plans_area.minimumHeight(), self.wanted or min(head + inner, self.height() * 2 // 5))
        self.split.setSizes([max(0, self.height() - height - self.split.handleWidth()), height])

    def plans_resized(self, *_):
        self.wanted = self.split.sizes()[1]
        self.studio.settings.setValue("plans_height", self.wanted)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.top.setDirection(QBoxLayout.Direction.TopToBottom if self.width() < scaled(230) else QBoxLayout.Direction.LeftToRight)
        self.fit_plans()

    def folded(self, item, closed):
        if not self.filter.text().strip():
            (self.closed.add if closed else self.closed.discard)(item.data(0, ROLE))
            self.show_fold()

    def branches(self):
        return [item for item in (*self.groups.values(), *self.items()) if item.childCount()]

    def fold_all(self):
        opened = any(item.isExpanded() for item in self.branches())
        self.closed = {item.data(0, ROLE) for item in self.branches()} if opened else set()
        self.sift()

    def show_fold(self):
        branches = self.branches()
        opened = any(item.isExpanded() for item in branches)
        show_fold(self.fold_btn, opened, bool(branches) and not self.filter.text().strip())

    def items(self):
        found = []
        for group in self.groups.values():
            for item in map(group.child, range(group.childCount())):
                found += [item, *map(item.child, range(item.childCount()))]
        return found

    def add_item(self, *place):
        item = self.tree.add_item(*place)
        item.setFirstColumnSpanned(True)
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
                relative = project.relative(path)
                rows.append((data.get("name") or path.stem, relative, data, data.get("id") or relative))
        return project.placed(rows, lambda row: row[3], lambda row: row[0])

    def refresh(self):
        project, scrolled = self.studio.project, self.tree.verticalScrollBar().value()
        self.setVisible(project is not None)
        with QSignalBlocker(self.tree), QSignalBlocker(self.plans):
            self.tree.clear()
            self.plans.clear()
            self.groups = {}
            if not project:
                return
            rows = {folder: self.read(folder) for folder in FOLDERS}
            self.tree.keys = {key: data.get("case_id") for _, _, data, key in rows[SHARED_STEPS]}
            known = {data.get("id"): (name, relative) for name, relative, data, _ in rows[TESTS]}
            for folder, (title, _, hint) in GROUPS.items():
                size = len(rows[folder])
                group = self.groups[folder] = QTreeWidgetItem(self.tree, [title, COUNTS[folder].format(size) if size else ""])
                group.setFlags(Qt.ItemFlag.ItemIsEnabled)
                group.setToolTip(0, hint)
                group.setData(0, ROLE, folder)
                group.setData(1, ROLE, True)
                for name, relative, data, key in rows[folder]:
                    item = self.add_item(group, name, relative, key)
                    if folder == SUITES:
                        for identifier in data.get("cases", []):
                            if identifier in known:
                                self.add_item(item, *known[identifier], identifier)
            self.fill_plans(project)
            self.allow_every()
        self.sift()
        self.show_states()
        self.select(self.current)
        self.refreshed.emit()
        self.tree.verticalScrollBar().setValue(scrolled)

    def allow_every(self):
        self.every_btn.setEnabled(bool(self.groups and self.groups[TESTS].childCount()) and not self.studio.is_running())

    def fill_plans(self, project):
        last, active, known = schedules.outcomes(project), self.studio.scheduler.current(project), targets(project)
        for plan in schedules.load(project):
            item = self.plans.add_item(self.plans, plan["name"], f"{SCHEDULES}/{plan['id']}", plan["id"])
            item.setText(1, plan["time"] if plan["enabled"] else tr("Durdu"))
            item.setToolTip(0, "  ·  ".join((plan["name"], schedules.spoken(plan))))
            status = "RUNNING" if plan["id"] == active else last.get(plan["id"], {}).get("status")
            glyph, color = STATES.get(status, ("calendar", "muted")) if plan["enabled"] or plan["id"] == active else ("pause", "muted")
            item.setIcon(0, icon(glyph, colors()[color], size=scaled(17)))
        self.plan_btn.setEnabled(bool(known))

    def sift(self, *_):
        words = folded(self.filter.text()).split()

        def show(item):
            own = all(word in folded(item.text(0)) for word in words)
            inside = [show(child) for child in map(item.child, range(item.childCount()))]
            seen = bool(own and item.parent() or any(inside) or not words)
            item.setHidden(not seen)
            item.setExpanded(any(inside) if words else item.data(0, ROLE) not in self.closed)
            return seen

        with QSignalBlocker(self.tree):
            for folder, group in self.groups.items():
                show(group)
                if not group.childCount():
                    group.setHidden(bool(words) or folder != TESTS and not self.tree.sources)
        self.show_fold()
        for item in self.plans.items():
            item.setHidden(not all(word in folded(item.text(0)) for word in words))
        self.fit_plans()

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
            problem = studio.project.broken.get(relative) if studio.project else ""
            glyph, color = ("warning", "next") if problem else STATES.get(status) or (GROUPS[folder_of(item)][1], "muted")
            item.setIcon(0, icon(glyph, palette[color], size=scaled(17)))
            if problem:
                item.setToolTip(0, tr("Bu dosya okunamadı: {}", problem))

    def picked(self):
        return self.tree.selectedItems()

    def select(self, relative):
        self.current = relative
        self.tree.pick(relative, self.items())
        self.plans.pick(relative, self.plans.items())

    def chosen(self):
        return list(dict.fromkeys(relative for item in self.picked() if (relative := item.data(0, ROLE))))

    def chosen_changed(self):
        chosen = self.chosen()
        if len(chosen) == 1 and len(self.picked()) == 1 and not self.tree.sources and not self.tree.pressing:
            self.studio.open_editor(chosen[0])

    def plan_changed(self):
        if picked := self.plans.selectedItems():
            self.studio.open_editor(picked[0].data(0, ROLE))

    def settle(self, place, goal, keys, before, origin):
        studio = self.studio
        if studio.is_running():
            return
        if place == "suite":
            studio.place_in_suite(goal, keys, before, origin)
        elif place == "start":
            for key in reversed(keys):
                studio.prepend_shared([goal], self.tree.keys[key])
        elif studio.save_all():
            rows = {folder: [row[3] for row in self.read(folder)] for folder in FOLDERS}
            rows[goal] = placed(rows[goal], keys, before)
            studio.call(lambda: studio.project.arrange([key for folder in FOLDERS for key in rows[folder]]))
            self.refresh()

    def on_plan(self, identifier, act):
        if self.studio.project and self.studio.save_all():
            if plan := next((plan for plan in schedules.load(self.studio.project) if plan["id"] == identifier), None):
                act(self.studio, plan)

    def plan_key(self, key):
        item = self.plans.selectedItems()[0]
        if key == Qt.Key.Key_F2:
            self.studio.open_editor(item.data(0, ROLE)).form.name.setFocus()
        else:
            self.on_plan(item.data(0, IDENTITY), remove_plan)

    def plan_menu(self, position):
        item, menu = self.plans.itemAt(position), Menu(parent=self)
        if item:
            identifier = item.data(0, IDENTITY)
            for label, act in ((tr("Sürdür") if item.text(1) == tr("Durdu") else tr("Durdur"), switch_plan),
                               (tr("Şimdi çalıştır"), lambda studio, plan: studio.scheduler.current(studio.project) == identifier or studio.scheduler.start(plan)), (tr("Sil"), remove_plan)):
                menu.addAction(label, lambda act=act: self.on_plan(identifier, act))
            menu.addSeparator()
        self.add_plan(menu)
        menu.exec(self.plans.viewport().mapToGlobal(position))

    def add_plan(self, menu):
        menu.addAction(icon("calendar", colors()["muted"], size=scaled(17)), tr("Yeni zamanlama"),
                       lambda: self.studio.open_schedules(new=True)).setEnabled(bool(targets(self.studio.project)))

    def key_pressed(self, key):
        picked = self.picked()
        if len(picked) != 1 or self.studio.is_running():
            return
        relative, owner = picked[0].data(0, ROLE), owner_of(picked[0])
        if key == Qt.Key.Key_F2:
            self.studio.mutate_resource("rename", relative)
        elif owner:
            self.studio.drop_from_suite(owner, picked[0].data(0, IDENTITY))
        else:
            self.studio.mutate_resource("delete", relative)

    def fill_add(self, menu):
        studio = self.studio
        for label, glyph, act in ((tr("Yeni test"), "page", lambda: studio.new_case()), (tr("Yeni Python testi"), "text", lambda: studio.new_case(mode="python")),
                                  (tr("Yeni adım seti"), "group", lambda: studio.new_case(folder=SHARED_STEPS)), (tr("Yeni test seti"), "set", lambda: studio.new_suite())):
            menu.addAction(icon(glyph, colors()["muted"], size=scaled(17)), label, act).setEnabled(not studio.is_running())
        self.add_plan(menu)

    def open_add(self):
        menu = Menu(parent=self)
        self.fill_add(menu)
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def menu(self, position):
        item = self.tree.itemAt(position)
        studio, menu, free = self.studio, Menu(parent=self), not self.studio.is_running()
        if not item or not item.parent():
            if not item or folder_of(item) == TESTS:
                menu.addAction(icon("run", colors()["muted"], size=scaled(17)), RUN_ALL, lambda: studio.run(cases=(TESTS,))).setEnabled(self.every_btn.isEnabled())
                menu.addSeparator()
            self.fill_add(menu)
            menu.exec(self.tree.viewport().mapToGlobal(position))
            return
        relative = item.data(0, ROLE)
        chosen = self.chosen() if relative in self.chosen() else [relative]
        cases = [path for path in chosen if path.startswith(TESTS)]
        suites = [(path, name) for name, path, *_ in self.read(SUITES)]
        many, owner = len(chosen) > 1, owner_of(item)
        common = relative.startswith(SHARED_STEPS)
        if common and not many:
            menu.addAction(tr("Çalıştır"), lambda: studio.run(cases=(relative,))).setEnabled(free)
        elif cases and len(cases) == len(chosen) or not many:
            menu.addAction(tr("Seçilen {} testi çalıştır", len(cases)) if many else tr("Çalıştır"),
                           lambda: studio.run(cases=tuple(cases)) if cases else studio.run_suite(relative)).setEnabled(free)
        if not many and not common:
            menu.addAction(tr("Zamanla…"), lambda: studio.open_schedules(relative))
        menu.addSeparator()
        self.fill_add(menu.addMenu(tr("Yeni ekle")))
        if cases:
            menu.addSeparator()
            menu.addAction(tr("Seçilenlerden set oluştur") if many else tr("Bu testle yeni set oluştur"), lambda: studio.new_suite(cases)).setEnabled(free)
            into = menu.addMenu(tr("Sete ekle"))
            into.setEnabled(free and bool(suites))
            for path, name in suites:
                into.addAction(name, lambda path=path: studio.add_to_suite(path, cases))
            if shared := self.read(SHARED_STEPS):
                start = menu.addMenu(tr("Başına adım seti ekle"))
                start.setEnabled(free)
                for name, _, data, _ in shared:
                    start.addAction(name, lambda key=data.get("case_id"): studio.prepend_shared(cases, key))
        if owner:
            menu.addAction(tr("Setten çıkar"), lambda: studio.drop_from_suite(owner, item.data(0, IDENTITY))).setEnabled(free)
        if not many:
            menu.addSeparator()
            for label, operation in ((tr("Yeniden adlandır"), "rename"), (tr("Çoğalt"), "duplicate"), (tr("Dosyayı taşı"), "move"), (tr("Sil"), "delete")):
                menu.addAction(label, lambda operation=operation: studio.mutate_resource(operation, relative)).setEnabled(free)
        menu.exec(self.tree.viewport().mapToGlobal(position))


class TestSplit(Splitter):
    __test__ = False

    def __init__(self):
        super().__init__()
        self.asked = None
        self.splitterMoved.connect(lambda *_: setattr(self, "asked", self.sizes()[0]))

    def addWidget(self, widget):
        super().addWidget(widget)
        if isinstance(widget, TestList):
            widget.refreshed.connect(self.fit)

    def fit(self):
        listed, total = self.widget(0), self.width()
        if self.count() > 1 and isinstance(listed, TestList):
            least, most = scaled(230 if total < scaled(1000) else 300), max(scaled(230), round(total * (.24 if total < scaled(1000) else .3)))
            size = min(self.asked, total // 2) if self.asked else min(max(least, listed.content_width()), most)
            self.setSizes([size, max(1, total - size)])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Workspace(QFrame):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setObjectName("testWorkspace")
        self.setProperty("panel", True)
        _, layout, self.project_name, self.case_hint = blank_page(page=self)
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
