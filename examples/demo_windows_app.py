"""Native Windows QA fixture with actionable UIA controls."""
from app.bootstrap import prepare

prepare()

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QRadioButton, QTableWidget, QTableWidgetItem,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)


class Canvas(QWidget):
    def __init__(self):
        super().__init__()
        self.position = 0
        self.setMinimumHeight(100)
        self.timer = QTimer(self, interval=70)
        self.timer.timeout.connect(self.advance)
        self.timer.start()

    def advance(self):
        self.position = (self.position + 2) % 180
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#182d46"))
        painter.fillRect(95 + self.position, 25, 50, 40, QColor("#2bc59e"))
        painter.setPen(QColor("#ffffff"))
        painter.drawText(107 + self.position, 50, "OK")
        painter.end()


def named(control, name):
    control.setObjectName(name.replace(" ", "_").lower())
    control.setAccessibleName(name)
    return control


def main():
    app = QApplication([])
    window = QMainWindow()
    window.setWindowTitle("RPA Studio X Windows Demo")
    window.resize(640, 540)
    body = QWidget()
    window.setCentralWidget(body)
    layout = QVBoxLayout(body)
    form = QFormLayout()
    operator = named(QLineEdit(), "Operator")
    form.addRow("Operator", operator)
    mode = named(QComboBox(), "Mode")
    mode.addItems(["Manual", "Automatic", "Maintenance"])
    form.addRow("Mode", mode)
    layout.addLayout(form)
    settings = QHBoxLayout()
    settings.addWidget(named(QCheckBox("Notifications"), "Notifications"))
    settings.addWidget(named(QRadioButton("Normal"), "Normal"))
    settings.addWidget(named(QRadioButton("Urgent"), "Urgent"))
    layout.addLayout(settings)
    status = named(QLineEdit("Ready"), "Operation status")
    status.setReadOnly(True)
    layout.addWidget(status)
    commands = QHBoxLayout()
    apply = named(QPushButton("Apply"), "Apply")
    apply.clicked.connect(lambda: status.setText(f"Active {operator.text()}".strip()))
    commands.addWidget(apply)
    disabled = named(QPushButton("Disabled operation"), "Disabled operation")
    disabled.setEnabled(False)
    commands.addWidget(disabled)
    modal = named(QPushButton("Show dialog"), "Show dialog")
    modal.clicked.connect(lambda: QMessageBox.information(window, "Operations", "Operation complete"))
    commands.addWidget(modal)
    layout.addLayout(commands)
    table = named(QTableWidget(2, 2), "Equipment")
    table.setHorizontalHeaderLabels(["Asset", "State"])
    for row, values in enumerate([("Camera 01", "Online"), ("Gate 03", "Idle")]):
        for col, value in enumerate(values):
            table.setItem(row, col, QTableWidgetItem(value))
    layout.addWidget(table)
    tree = named(QTreeWidget(), "Equipment tree")
    tree.setHeaderLabels(["Location"])
    node = QTreeWidgetItem(tree, ["Warehouse"])
    QTreeWidgetItem(node, ["Gate 03"])
    layout.addWidget(tree)
    layout.addWidget(Canvas())
    tools = window.menuBar().addMenu("Tools")
    tools.addAction("Reset status", lambda: status.setText("Ready"))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
