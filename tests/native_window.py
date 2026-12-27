import sys

from app.bootstrap import prepare
prepare()

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout, QWidget


def named(control, name, automation=""):
    control.setAccessibleName(name)
    control.setObjectName(automation or name)
    return control


def main():
    title, x, y, *more = sys.argv[1:]
    app = QApplication([])
    window = QWidget()
    window.setWindowTitle(title)
    if "etkin" not in more:
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        window.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
    layout = QVBoxLayout(window)
    name, state = named(QLineEdit("ilk"), "Ad"), named(QLineEdit("hazır"), "Durum")
    state.setReadOnly(True)
    save, blocked, late = named(QPushButton("Kaydet"), "Kaydet"), named(QPushButton("Kapalı"), "Kapalı"), named(QPushButton("Gecikmeli"), "Gecikmeli")
    save.clicked.connect(lambda: state.setText(f"kaydedildi {name.text()}"))
    blocked.setEnabled(False)
    late.hide()
    start = named(QPushButton("Başlat"), "Başlat")
    start.clicked.connect(lambda: QTimer.singleShot(500, lambda: late.setVisible(not late.isVisible())))
    choice = named(QComboBox(), "Renk")
    choice.addItems(["Kırmızı", "Mavi", "Yeşil"])
    tick, shelf = named(QCheckBox("Onay"), "Onay"), named(QListWidget(), "Liste")
    shelf.addItems(["Bir", "İki"])
    hidden = named(QLineEdit(), "Şifre")
    hidden.setEchoMode(QLineEdit.EchoMode.Password)
    hidden.textChanged.connect(lambda text: state.setText(f"{len(text)} harf"))
    for control in (name, hidden, state, save, blocked, start, late, choice, tick, shelf, named(QPushButton("İkiz"), "İkiz"), named(QPushButton("İkiz"), "İkiz"), named(QLabel("Toplam 1.249,50 TL"), "Toplam 1.249,50 TL")):
        layout.addWidget(control)
    window.move(int(x), int(y))
    window.resize(420, 460)
    window.show()
    print("hazir", flush=True)
    QTimer.singleShot(120_000, app.quit)
    app.exec()


if __name__ == "__main__":
    main()
