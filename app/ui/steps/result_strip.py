from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.language import tr
from app.ui.components.sheet import text_label
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import button, glyph_button, muted, set_glyph
from app.ui.objects.object_panel import line


class ResultStrip(QWidget):
    def __init__(self, grid, title=None):
        super().__init__()
        self.grid, self.title = grid, title or (lambda problem: problem.title)
        self.problem, self.failures = None, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(line())
        row = QHBoxLayout()
        row.setContentsMargins(16, 8, 10, 8)
        row.setSpacing(4)
        self.sign = QLabel()
        self.sign.setPixmap(icon_pixmap("warning", colors()["error"], scaled(16)))
        self.text = text_label("")
        self.text.setAccessibleName(tr("Hatanın nedeni"))
        self.count = muted("")
        self.next_btn = glyph_button("down", tr("Sonraki hataya geç"), self.follow)
        self.copy_btn = glyph_button("copy", tr("Hata metnini kopyala"), self.copy)
        self.picture_btn = glyph_button("image", tr("Ekran görüntüsünü aç"), lambda: self.problem.show_picture())
        self.more_btn = button(tr("Ayrıntı"), lambda: self.grid.inspected.emit(self.problem.row), quiet=True)
        self.more_btn.setToolTip(tr("Neden olduğunu, ne yapabileceğini ve ekran görüntüsünü gösterir."))
        row.addWidget(self.sign)
        row.addSpacing(4)
        row.addWidget(self.text, 1)
        for control in (self.count, self.next_btn, self.copy_btn, self.picture_btn, self.more_btn):
            row.addWidget(control)
        for control in (self.next_btn, self.copy_btn, self.picture_btn):
            control.setProperty("tool", True)
        layout.addLayout(row)
        self.hide()
        grid.filled.connect(self.refresh)
        grid.itemSelectionChanged.connect(self.refresh)

    def refresh(self):
        self.failures = [problem for problem in self.grid.problems() if not problem.warning]
        current = self.grid.currentRow()
        self.problem = next((problem for problem in self.failures if problem.row == current), self.failures[0] if self.failures else None)
        self.setVisible(self.problem is not None)
        if self.problem:
            text = self.title(self.problem)
            if self.text.text() != text:
                self.text.setText(text)
            many = len(self.failures) > 1
            self.count.setText(f"{self.failures.index(self.problem) + 1} / {len(self.failures)}")
            self.count.setVisible(many)
            self.next_btn.setVisible(many)
            self.picture_btn.setVisible(self.problem.pictured)

    def follow(self):
        self.failures[(self.failures.index(self.problem) + 1) % len(self.failures)].reveal()

    def copy(self):
        QGuiApplication.clipboard().setText(self.text.text())
        set_glyph(self.copy_btn, "check")
        QTimer.singleShot(1500, self.copy_btn, lambda: set_glyph(self.copy_btn, "copy"))
