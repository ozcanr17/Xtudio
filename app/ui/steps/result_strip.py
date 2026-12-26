from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.language import tr
from app.ui.components.sheet import text_label
from app.ui.components.theme import colors, icon_pixmap, scaled
from app.ui.components.widgets import button, glyph_button, muted


class ResultStrip(QWidget):
    def __init__(self, grid, title=None):
        super().__init__()
        self.grid, self.title = grid, title or (lambda problem: problem.title)
        self.problem, self.failures = None, []
        layout, card = QVBoxLayout(self), QFrame()
        layout.setContentsMargins(8, 4, 8, 8)
        layout.addWidget(card)
        card.setProperty("strip", True)
        row = QHBoxLayout(card)
        row.setContentsMargins(12, 4, 6, 4)
        row.setSpacing(8)
        self.sign = QLabel()
        self.sign.setPixmap(icon_pixmap("warning", colors()["error"], scaled(16)))
        self.text = text_label("")
        self.text.setAccessibleName(tr("Hatanın nedeni"))
        self.go_btn = button(tr("Adıma git"), lambda: self.problem.reveal(), glyph="follow")
        self.go_btn.setToolTip(tr("Hatalı adımı listede gösterir. Nedenini görmek için adımın Hata yazısına tıkla."))
        self.count = muted("")
        self.next_btn = glyph_button("down", tr("Sonraki hataya geç"), self.follow)
        self.next_btn.setProperty("tool", True)
        row.addWidget(self.sign)
        row.addWidget(self.text, 1)
        row.addStretch()
        row.addWidget(self.count)
        row.addWidget(self.next_btn)
        row.addWidget(self.go_btn)
        self.hide()
        grid.filled.connect(self.refresh)
        grid.itemSelectionChanged.connect(self.refresh)

    def refresh(self):
        self.failures = self.found()
        current = self.grid.currentRow()
        self.problem = next((problem for problem in self.failures if problem.row == current), self.failures[0] if self.failures else None)
        self.setVisible(self.problem is not None)
        if self.problem:
            text = self.title(self.problem)
            if self.text.text() != text:
                self.text.setText(text)
                self.text.ensurePolished()
                self.text.setMaximumWidth(self.text.fontMetrics().horizontalAdvance(text) + scaled(8))
            many = len(self.failures) > 1
            self.count.setText(f"{self.failures.index(self.problem) + 1} / {len(self.failures)}")
            self.count.setVisible(many)
            self.next_btn.setVisible(many)

    def found(self):
        return [problem for problem in self.grid.problems() if problem.style == "error"]

    def follow(self):
        self.failures[(self.failures.index(self.problem) + 1) % len(self.failures)].reveal()
