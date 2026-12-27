import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QLineEdit, QListWidget

from app.projects.project import Project, new_id, slug
from app.projects.references import rename_in_code
from automation.messages import explain
from automation.names import CodeNames
from app.language import folded, tr
from app.ui.components.sheet import Sheet, ask


def image_names(project):
    return {key: name for key, name in CodeNames(project).by_target.items() if key.startswith("images.")}


class ProjectFiles:
    def rename_project(self):
        name = self.prompt(tr("Projeyi yeniden adlandır"), tr("Proje adı"), self.project.name)
        if name and self.save_all():
            def rename():
                former = image_names(self.project)
                self.project.rename(name)
                current = image_names(self.project)
                self.reload_editors(rename_in_code(self.project, [(old, current[key]) for key, old in former.items() if current[key] != old]))
                self.inspector.resources_changed.emit()
                self.caption.set_project(self.project.name)
                self.setWindowTitle(f"{self.project.name}  ·  Xtudio")
                self.footer.message(tr("Projenin yeni adı: {}", self.project.name), level="success")
            self.call(rename)

    def duplicate_project(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Kopyanın konacağı klasörü seç"))
        if not folder:
            return
        name = self.prompt(tr("Projeyi çoğalt"), tr("Yeni ad"), tr("{} kopyası", self.project.name))
        if name and self.save_all():
            def duplicate():
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "project.zip"
                    self.project.export(path, include_local=True)
                    copy = Project.import_zip(path, Path(folder) / slug(name))
                    copy.save("project.json", {**copy.metadata, "id": new_id(), "name": name})
                    self.open_project(copy.root)
            self.call(duplicate)

    def import_zip(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Proje içe aktar"), filter="Projeler (*.zip)")
        if path:
            folder = QFileDialog.getExistingDirectory(self, tr("Projenin açılacağı klasörü seç"))
            if folder:
                target = Path(folder) / Path(path).stem
                result = self.call(lambda: Project.import_zip(path, target))
                if result:
                    self.open_project(result.root)

    def export_zip(self, include_outputs=False):
        if not self.save_all():
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Projeyi dışa aktar"),
                                            str(self.project.root.parent / (self.project.root.name + ".zip")),
                                            "Projeler (*.zip)")
        if path:
            private = self.project.private_values() and ask(self, tr("Projeyi dışa aktar"), tr("Bu bilgisayara özel değişkenler de pakete girsin mi?"), tr("Pakete ekle"), tr("Ekleme"),
                                                            detail=tr("Bu değişkenler arasında gizli bilgi olabilir. Paketi başkasına vereceksen ekleme."))
            self.call(lambda: (self.project.export(path, include_outputs, private), self.message(tr("Dışa aktarıldı: {}", path))))

    def validate_project(self):
        if self.save_all():
            issues = self.call(self.project.validate)
            if issues is not None:
                named = [(name, explain(text)) for name, _, text in (issue.partition(": ") for issue in issues)]
                self.show_problems([f"{name}: {text}" for name, text in named] or [tr("Projede sorun bulunmadı.")])

    def show_problems(self, entries):
        self.problems.clear()
        self.problems.addItems(entries)
        self.show_history(self.problems)

    def open_problem(self, text):
        relative, _, _ = text.partition(":")
        if self.project and self.call(lambda: self.project.path(relative).is_file()):
            self.open_editor(relative)

    def find(self):
        needle = self.prompt(tr("Projede ara"), tr("Aranacak metin"))
        if needle:
            self.search(needle)

    def search(self, needle, usages=False):
        results = self.call(lambda: [f"{path}:{line}: {text}" for path, line, text
                                     in self.project.search(needle, references=usages)])
        if results is not None:
            self.show_problems(results or [tr("Eşleşme bulunmadı.")])

    def palette(self):
        dialog = Sheet(self, tr("Komut ara"), 480, 400)
        layout = dialog.body
        field = QLineEdit()
        field.setPlaceholderText(tr("Komut ara"))
        listing = QListWidget()
        layout.addWidget(field)
        layout.addWidget(listing)
        available = {action.text(): action for action, _, _ in self.actions if action.isEnabled()}

        def populate(text):
            listing.clear()
            listing.addItems([name for name in available if folded(text) in folded(name)])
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
