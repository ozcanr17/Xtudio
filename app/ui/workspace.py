"""Project and test list in the Studio's Testler workspace."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from app.project import ProjectError, read_json
from .widgets import button, heading, muted


class Workspace(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setObjectName("testWorkspace")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(7)
        files = QFrame()
        files.setProperty("panel", True)
        pane = QVBoxLayout(files)
        pane.setContentsMargins(13, 11, 13, 12)
        top = QHBoxLayout()
        self.project_name = heading("")
        top.addWidget(self.project_name, 1)
        self.new_project = button("Yeni proje", studio.new_project)
        self.open_project = button("Proje aç", studio.choose_project)
        self.demo_project = button("Örnek projeyi aç", studio.demo_project)
        self.new_case = button("Yeni test", studio.new_case, primary=True)
        for control in (self.new_project, self.open_project, self.demo_project, self.new_case):
            top.addWidget(control)
        pane.addLayout(top)
        self.case_hint = muted("")
        self.case_hint.setWordWrap(True)
        pane.addWidget(self.case_hint)
        self.cases = QListWidget()
        self.cases.setAccessibleName("Projede kayıtlı testler")
        self.cases.itemActivated.connect(self.open_case)
        self.cases.itemSelectionChanged.connect(self.update_open)
        pane.addWidget(self.cases, 1)
        row = QHBoxLayout()
        self.recent = button("", self.open_recent)
        row.addWidget(self.recent)
        row.addStretch()
        self.open_case_btn = button("Seçili testi aç", self.open_case)
        row.addWidget(self.open_case_btn)
        pane.addLayout(row)
        layout.addWidget(files, 1)
        self.update_workspace()

    def update_workspace(self):
        project = self.studio.project
        previous = self.cases.currentItem()
        selected = previous.data(Qt.ItemDataRole.UserRole) if previous else None
        self.cases.clear()
        self.demo_project.setVisible(not project)
        self.new_case.setVisible(project is not None)
        self.project_name.setText(project.name if project else "Testler")
        self.project_name.setToolTip(str(project.root) if project else "")
        self.last_project = next((path for path in self.studio.settings.value("recent", [], type=list)
                                  if (Path(path) / "project.json").is_file()), None)
        self.recent.setVisible(not project and bool(self.last_project))
        if not project:
            self.cases.hide()
            self.open_case_btn.hide()
            self.case_hint.setText("Kayıtlı testleri görmek için bir proje açın. Örnek proje çalıştırılabilir bir web testi içerir.")
            if self.last_project:
                self.recent.setText(f"Son proje · {Path(self.last_project).name}")
                self.recent.setToolTip(self.last_project)
            return
        for folder, kind in (("test_cases", "Test"), ("test_suites", "Test paketi")):
            for path in sorted(project.path(folder).rglob("*.json")):
                if not path.resolve().is_relative_to(project.root):
                    continue
                try:
                    data = read_json(path)
                except ProjectError:
                    data = {}
                if not isinstance(data, dict):
                    continue
                name = data.get("name") or path.stem
                relative = project.relative(path)
                item = QListWidgetItem(f"{name}   ·   {kind}")
                item.setData(Qt.ItemDataRole.UserRole, relative)
                item.setToolTip(relative)
                self.cases.addItem(item)
                if relative == selected:
                    self.cases.setCurrentItem(item)
        count = self.cases.count()
        self.cases.setVisible(count > 0)
        self.open_case_btn.setVisible(count > 0)
        self.case_hint.setText("Bir testi açın veya yeni bir test oluşturun." if count else
                               "Bu projede henüz test yok. Yeni test’e tıklayın veya Nesneler’den bir işlem ekleyin.")
        self.update_open()

    def update_open(self):
        self.open_case_btn.setEnabled(bool(self.cases.selectedItems()))

    def open_case(self, item=None):
        if not isinstance(item, QListWidgetItem):
            item = self.cases.currentItem()
        if item:
            self.studio.open_editor(item.data(Qt.ItemDataRole.UserRole))

    def open_recent(self):
        if self.last_project:
            self.studio.open_project(self.last_project)
