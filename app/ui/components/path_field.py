import os
import shutil
from pathlib import Path

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtWidgets import QCompleter, QFileDialog
from app.language import tr

FILTERS = {"reference": tr("Görseller (*.png *.jpg *.jpeg *.bmp *.webp)"), "program": tr("Programlar (*.exe *.bat *.cmd);;Tüm dosyalar (*)"),
           "pdf": tr("PDF dosyaları (*.pdf)"), "table": tr("Veri dosyaları (*.xlsx *.xlsm *.csv *.json *.txt)")}
LIMIT = 200


def suggestions(text, root=None):
    text = os.path.expandvars(text.replace("\\", "/"))
    folder, _, start = text.rpartition("/")
    if Path(text).is_absolute() or text.startswith("/"):
        base = Path(folder + "/")
    elif root is not None:
        base = Path(root) / folder
    else:
        return []
    try:
        entries = [(entry.is_dir(), entry.name) for entry in os.scandir(base)
                   if entry.name.casefold().startswith(start.casefold()) and not entry.name.startswith(".")]
    except OSError:
        return []
    prefix = f"{folder}/" if folder or text.startswith("/") else ""
    found = [prefix + name + "/" * is_folder for is_folder, name in sorted(entries, key=lambda item: (not item[0], item[1].casefold()))[:LIMIT]]
    return [] if found == [text] else found


class PathCompleter(QCompleter):
    def __init__(self, field, root=None):
        super().__init__(field)
        self.root = root
        self.setModel(QStringListModel(self))
        self.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        field.setCompleter(self)
        field.textEdited.connect(self.suggest)

    def suggest(self, text):
        self.model().setStringList(suggestions(text, self.root) if text else [])


def into_project(project, path, folder):
    path = Path(path)
    try:
        return project.relative(path), False
    except ValueError:
        pass
    target = project.path(folder)
    target.mkdir(parents=True, exist_ok=True)
    candidate, number = target / path.name, 2
    while candidate.exists():
        candidate, number = target / f"{path.stem}_{number}{path.suffix}", number + 1
    shutil.copy2(path, candidate)
    return project.relative(candidate), True


def browse(parent, title, kind, project, current=""):
    start = str(project.root) if project else str(Path.home())
    if current:
        candidate = Path(current) if Path(current).is_absolute() else Path(start) / current
        start = str(candidate if candidate.parent.is_dir() else start)
    if kind == "save":
        return QFileDialog.getSaveFileName(parent, title, start)[0]
    if kind == "folder":
        return QFileDialog.getExistingDirectory(parent, title, start)
    return QFileDialog.getOpenFileName(parent, title, start, FILTERS.get(kind, ""))[0]
