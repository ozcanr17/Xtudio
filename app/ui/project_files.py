import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QListWidget, QVBoxLayout

from app.project import Project, new_id, slug
from automation.messages import explain
from app.language import tr


class ProjectFiles:
    def rename_project(self):
        name = self.prompt(tr("Projeyi yeniden adlandır"), tr("Proje adı"), self.project.name)
        if name:
            def rename():
                self.project.rename(name)
                self.caption.set_project(self.project.name)
                self.setWindowTitle(f"{self.project.name}  ·  Xtudio")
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
                    self.project.export(path)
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
            self.call(lambda: (self.project.export(path, include_outputs), self.message(tr("Dışa aktarıldı: {}", path))))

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
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Komut ara"))
        dialog.resize(450, 350)
        layout = QVBoxLayout(dialog)
        field = QLineEdit()
        field.setPlaceholderText(tr("Komut ara"))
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
