from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from app.language import tr
from app.projects.project import browser_url
from app.projects.sites import filled, typed_address, values_of
from app.ui.components.sheet import Sheet, ask, text_label
from app.ui.components.widgets import button, combo, glyph_button, muted, set_flag
from automation import passwords
from automation.windows import Windows, running_programs
from automation.messages import explain

SAFE = tr("Parola bu bilgisayarda, Windows hesabınla şifrelenir. Xtudio onu bir daha göstermez, yalnız kayıtlı olduğu site veya programdaki parola alanına yazar.")


def home_of(project, engine, details):
    details = details or {}
    if engine == "windows":
        process = next((entry["process"] for entry in Windows.open_windows() if entry["title"] == details.get("window")), None)
        return Windows.program_of(process) if process else ""
    url = str(details.get("page_url") or "") if engine == "web" else ""
    return browser_url(project, filled(url, values_of(project))) if project and url else url


def spoken_place(place):
    return place.partition("://")[2] if place.startswith("https://") else place


def saved_on(record):
    try:
        return datetime.fromisoformat(record.get("saved", "")).strftime("%d.%m.%Y")
    except ValueError:
        return ""


class PasswordSheet(Sheet):
    careful = True

    def __init__(self, parent, name="", place="", password="", locked=False):
        super().__init__(parent, tr("Parolayı değiştir") if locked else tr("Yeni parola"), 460)
        place = passwords.place_of(place) or place
        self.sign("lock", "focus")
        self.name = QLineEdit(name)
        self.name.setPlaceholderText(tr("Örnek: Test kullanıcısı"))
        self.password = QLineEdit(password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.place = combo(editable=True)
        self.place.addItems(dict.fromkeys(filter(None, (place, *(record["place"] for record in passwords.records().values()), *(() if place.startswith("http") else running_programs())))))
        self.place.setCurrentIndex(-1)
        self.place.setEditText(place)
        self.place.lineEdit().setPlaceholderText("https://")
        for label, field in ((tr("Adı"), self.name), (tr("Parola"), self.password), (tr("Hangi site veya programa yazılacak?"), self.place)):
            caption = muted(label)
            caption.setBuddy(field)
            field.setAccessibleName(label)
            box = QVBoxLayout()
            box.setSpacing(5)
            box.addWidget(caption)
            box.addWidget(field)
            self.body.addLayout(box)
        for field in (self.name, self.place):
            field.setEnabled(not locked)
        note = text_label(SAFE)
        note.setProperty("muted", True)
        self.body.addWidget(note)
        self.error = QLabel()
        self.error.setProperty("error", True)
        self.error.setWordWrap(True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.save_btn = button(tr("Parolayı kaydet"), self.save, primary=True, glyph="check")
        self.save_btn.setDefault(True)
        leave = button(tr("Vazgeç"), self.reject)
        leave.setAutoDefault(False)
        self.buttons(leave, self.save_btn)
        self.saved, self.locked = "", locked
        (self.password if locked or name else self.name).setFocus()

    def save(self):
        name, place = passwords.cleaned(self.name.text()), self.place.currentText().strip()
        try:
            if not self.locked and name in passwords.records() and not ask(self, tr("Bu ad kullanılıyor"), tr("“{}” adında kayıtlı bir parola var. Onun yerine yenisi kaydedilsin mi?", name), tr("Yerine kaydet"), tr("Vazgeç")):
                return
            self.saved = passwords.keep(name, place if place.casefold().endswith(".exe") else typed_address(place), self.password.text())
        except (OSError, ValueError) as exc:
            self.error.setText(explain(exc))
            self.error.show()
            self.fit()
            return
        self.password.clear()
        self.accept()


def new_password(parent, name="", place="", password="", locked=False):
    sheet = PasswordSheet(parent, name, place, password, locked)
    sheet.exec()
    sheet.password.clear()
    sheet.setParent(None)
    sheet.deleteLater()
    return sheet.saved


class PasswordList(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.rows = QVBoxLayout(self)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(8)
        self.refresh()

    def refresh(self):
        while self.rows.count():
            if widget := self.rows.takeAt(0).widget():
                widget.hide()
                widget.deleteLater()
        found = passwords.records()
        for name, record in found.items():
            self.rows.addWidget(self.row(name, record))
        if not found:
            self.rows.addWidget(muted(tr("Henüz kayıtlı parola yok.")))

    def row(self, name, record):
        frame = QFrame()
        frame.setProperty("card", True)
        line = QHBoxLayout(frame)
        line.setContentsMargins(14, 9, 10, 9)
        line.setSpacing(8)
        words = QVBoxLayout()
        words.setSpacing(2)
        title = text_label(name)
        set_flag(title, "strong", True)
        words.addWidget(title)
        words.addWidget(muted(" · ".join(filter(None, (spoken_place(record["place"]), saved_on(record))))))
        line.addLayout(words, 1)
        change = button(tr("Değiştir"), lambda: self.change(name, record["place"]))
        change.setAccessibleName(tr("“{}” parolasını değiştir", name))
        line.addWidget(change)
        line.addWidget(glyph_button("trash", tr("“{}” parolasını sil", name), lambda: self.remove(name)))
        return frame

    def add(self):
        self.told(new_password(self))

    def change(self, name, place):
        self.told(new_password(self, name, place, locked=True))

    def remove(self, name):
        if ask(self, tr("Parolayı sil"), tr("“{}” parolası bu bilgisayardan silinsin mi? Geri alınamaz. Onu kullanan adımlar, yenisini seçene kadar hata verir.", name), tr("Sil"), tr("Vazgeç"), danger=True):
            passwords.forget(name)
            self.told(name)

    def told(self, name):
        if name:
            self.refresh()
            self.changed.emit()
