import copy
import time
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, QTimer, Qt
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QStackedWidget,
                               QVBoxLayout, QWidget)

from app.browser.browser_session import FAILURES, choice, run_options
from app.projects.draft import Draft
from app.projects.image_links import bring, stamp
from app.projects.project import set_aside, write_text
from app.browser.web_recording import python_script
from automation.hearing import listening
from automation.messages import explain
from automation.survival import IDLE, needs_browser, pointless, worth_going_on
from automation.steps import NOT_NOW, Walk, finding, following_target, idle, is_condition, merged_status, orphans, running, settled
from app.language import tr
from app.ui.pages.browser_preferences import browser_session_options
from app.ui.objects.object_panel import line
from app.ui.components.sheet import Sheet
from app.ui.steps.result_strip import ResultStrip
from app.ui.components.address_field import AddressField
from app.ui.components.live_strip import LiveStrip
from app.ui.steps.step_list import StepCommands, step_cells
from app.ui.steps.step_panel import StepPanel
from app.ui.steps.step_view import StepNames, default_timeout, read_value
from app.ui.components.widgets import GlideRow, Menu, Splitter, blank_page, button, combo, glyph_button, muted, set_flag

SHOTS = "draft_shots"
STATUS = {"running": "RUNNING", "passed": "PASS", "met": "MET", "unmet": "UNMET", "error": "ERROR", "skipped": "SKIP"}


def draft_path(settings, project=None):
    if project:
        return project.path(".studio/draft.json")
    if settings.format() == QSettings.Format.IniFormat:
        return Path(settings.fileName()).parent / "draft.json"
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)) / "draft.json"


class TransferDialog(Sheet):
    def __init__(self, parent, cases):
        super().__init__(parent, tr("Taslağı hangi teste aktaralım?"))
        layout = self.body
        layout.addWidget(muted(tr("Hedef test")))
        self.target = combo()
        self.target.setAccessibleName(tr("Hedef test"))
        self.target.addItem(tr("Yeni test"), None)
        for relative, name in cases:
            self.target.addItem(name, relative)
        layout.addWidget(self.target)
        self.name_label = muted(tr("Test adı"))
        layout.addWidget(self.name_label)
        self.name = QLineEdit(tr("Yeni senaryo"))
        self.name.setAccessibleName(tr("Test adı"))
        self.name.selectAll()
        layout.addWidget(self.name)
        self.note = muted("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr("Vazgeç"), self.reject))
        self.accept_btn = button(tr("Aktar"), self.accept, primary=True)
        self.accept_btn.setDefault(True)
        row.addWidget(self.accept_btn)
        layout.addLayout(row)
        self.target.currentIndexChanged.connect(self.refresh)
        self.name.textChanged.connect(self.refresh)
        self.refresh()
        self.name.setFocus()

    def refresh(self, *_):
        new = self.target.currentData() is None
        self.name.setVisible(new)
        self.name_label.setVisible(new)
        self.note.setText("" if new else tr("Adımlar seçtiğin testin sonuna eklenir."))
        self.accept_btn.setEnabled(not new or bool(self.name.text().strip()))


class RecordingPage(StepCommands, QWidget):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.draft, self.drafts, self.adopting, self.sets = Draft(), {}, False, {}
        self.part = None, ()
        self.path = draft_path(studio.settings, studio.project)
        self.results, self.reads, self.notes, self.raw, self.times, self.shots = {}, {}, {}, {}, {}, {}
        self.running = self.queued = self.paused = False
        self.snapshot = []
        self.index = 0
        self.wait_end = None
        self.step_started = 0
        self.wait_target = None
        self.notice = ""
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.tick)
        self.save_timer = QTimer(self, singleShot=True, interval=400)
        self.save_timer.timeout.connect(self.save)
        self.go_on = self.gone = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.build_strip(layout)
        workspace = QWidget()
        frame = QVBoxLayout(workspace)
        frame.setContentsMargins(16, 9, 16, 12)
        self.divider = Splitter()
        frame.addWidget(self.divider)
        layout.addWidget(workspace, 1)
        self.build_list()
        self.editor = StepPanel(studio.project, studio.inspector, embed=True)
        self.editor.applied.connect(self.edited)
        self.editor.edited.connect(studio.update_guide)
        self.editor.add_requested.connect(self.add_step)
        self.editor.settings_requested.connect(studio.show_image)
        self.bind_panel(self.editor)
        self.divider.addWidget(self.editor)
        self.record_at, self.extending = None, False
        self.divider.setStretchFactor(0, 5)
        self.divider.setStretchFactor(1, 2)
        self.divider.setSizes([1000, 400])
        self.restore()

    @property
    def steps(self):
        return self.draft.steps

    @property
    def recording(self):
        return self.draft.base is not None

    @property
    def afresh(self):
        return bool(self.draft.transferred and self.steps) and self.record_at is None and not self.extending

    @property
    def editable(self):
        return not self.running and not self.recording

    def step_names(self):
        names = StepNames(self.studio.inspector, self.studio.project)
        names.default_timeout = default_timeout(self.studio.project)
        return names

    def step_form(self):
        return self.editor

    def step_project(self):
        return self.studio.project

    def paste_project(self):
        return None

    def shared_sets(self):
        return self.sets

    def open_shared(self, key):
        self.studio.open_editor(self.studio.project.lookup("shared_steps", key)[0])

    def shared_saved(self, relative):
        self.studio.refresh_project()

    def stored(self, steps):
        return [bring(self.studio.project, step, self.studio.other_projects()) for step in steps]

    def make_shared(self):
        if self.studio.ensure_project_for_objects():
            super().make_shared()

    def run_part(self, partial):
        rows = self.grid.rows()
        if rows:
            self.play(*((rows[0],) if partial == "from" else ()), rows=rows if partial == "selection" else ())

    def notify(self, text, step=""):
        self.studio.footer.message(text, place=self.studio.step_place("", step) if step else None)

    def build_strip(self, layout):
        self.strip = QWidget()
        self.strip.setProperty("bar", True)
        self.strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = GlideRow(self.strip)
        row.setContentsMargins(16, 13, 16, 13)
        row.setSpacing(8)
        self.record_btn = self.studio.inspector.record_btn
        self.record_btn.setProperty("record", True)
        self.record_btn.setMinimumWidth(150)
        row.addWidget(self.record_btn)
        inspector = self.studio.inspector
        self.address = AddressField(inspector.url.offered.offers, tr("Kaydın başlayacağı site"))
        self.address.setToolTip(tr("Kayıt bu adreste başlar. Kayıt sırasında başka sitelere de geçebilirsin."))
        self.address.setText(inspector.url.text())
        self.address.asked.connect(inspector.ask_address)
        self.address.returnPressed.connect(self.studio.record)
        inspector.url.textChanged.connect(self.address.show_address)
        row.addSpacing(6)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.title = QLabel()
        self.title.setProperty("heading", True)
        self.feedback = muted("")
        self.feedback.setWordWrap(True)
        texts.addWidget(self.title)
        texts.addWidget(self.feedback)
        row.addLayout(texts, 3)
        row.addWidget(self.address, 2)
        row.addSpacing(6)
        self.play_btn = button(tr("Taslağı oynat"), lambda: self.play(), glyph="run")
        self.play_btn.setToolTip(tr("Kaydettiğin adımları oynatır · F5"))
        self.stop_btn = button(tr("Durdur"), self.stop, glyph="stop")
        self.stop_btn.setToolTip("F6")
        self.menu_btn = glyph_button("more", tr("Taslak seçenekleri"), self.open_menu)
        self.menu_btn.setProperty("tool", True)
        for control in (self.play_btn, self.stop_btn, self.menu_btn):
            row.addWidget(control)
        layout.addWidget(self.strip)
        self.live_strip = LiveStrip()
        layout.addWidget(self.live_strip)

    def build_list(self):
        panel = QFrame()
        panel.setProperty("panel", True)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(1, 0, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.build_bar(tr("Kaydedilen adımlar")))
        layout.addWidget(line())
        self.pages = QStackedWidget()
        empty, box, _, _ = blank_page(tr("Henüz adım yok"), tr("Kaydı başlat, sonra tarayıcıda senaryonu yap. Tıklamalar, yazılanlar ve sayfa geçişleri buraya düşer."))
        self.loose_btn = button("", self.adopt, outline=True, glyph="open")
        self.loose_btn.setToolTip(tr("Proje açık değilken kaydedilen taslak. Taşıyınca bu projenin taslağı olur."))
        box.addSpacing(8)
        box.addWidget(self.loose_btn, 0, Qt.AlignmentFlag.AlignLeft)
        box.addStretch(2)
        self.pages.addWidget(empty)
        self.pages.addWidget(self.build_grid(tr("Taslak adımları")))
        self.grid.itemSelectionChanged.connect(self.selected)
        layout.addWidget(self.pages, 1)
        self.failure = ResultStrip(self.grid)
        layout.addWidget(self.failure)
        self.divider.addWidget(panel)

    def restore(self):
        self.draft = self.load(self.path)
        self.forget_results()
        self.refresh(0 if self.steps else -1)

    def load(self, path):
        try:
            return Draft.load(path) if path.is_file() else Draft()
        except (OSError, ValueError, TypeError):
            self.notice = tr("Önceki taslak okunamadı.")
            try:
                self.notice = tr("Önceki taslak okunamadı, yedeği saklandı: {}", set_aside(path))
            except OSError:
                pass
            return Draft()

    def save(self):
        self.save_timer.stop()
        try:
            self.draft.save(self.path)
        except OSError as exc:
            self.show_notice(tr("Taslak saklanamadı: {}", exc))
            return False
        return True

    def switch(self, adopt=False):
        path = draft_path(self.studio.settings, self.studio.project)
        if path == self.path:
            self.refresh()
            return
        self.save()
        general = draft_path(self.studio.settings)
        adopt = (adopt or self.adopting) and self.path == general
        self.draft.base = self.draft.end = None
        self.drafts[self.path] = self.draft
        self.editor.discard()
        self.forget_results()
        self.notice, self.index, self.record_at, self.queued = "", 0, None, False
        self.path = path
        self.draft = self.drafts.get(path) or self.load(path)
        self.refresh(0 if self.steps else -1)
        if adopt and not self.steps:
            self.adopt()

    def loose(self):
        general = draft_path(self.studio.settings)
        if general not in self.drafts:
            self.drafts[general] = self.load(general)
        return self.drafts[general]

    def offer_loose(self):
        count = len(self.loose().steps) if self.studio.project and not self.steps and self.editable else 0
        self.loose_btn.setText(tr("Projesiz taslağı bu projeye taşı ({} adım)", count))
        self.loose_btn.setVisible(bool(count))

    def adopt(self):
        draft = self.loose()
        if not draft.steps or self.steps or not self.editable or not self.studio.project:
            return
        former, self.draft = self.draft, draft
        stamp(self.studio.project, self.steps)
        if not self.save():
            self.draft = former
            return
        general = draft_path(self.studio.settings)
        self.drafts[general] = Draft()
        self.studio.call(lambda: self.drafts[general].save(general))
        self.refresh(0)
        self.show_notice(tr("Projesiz taslak bu projeye taşındı."))

    def show_notice(self, text=""):
        self.notice = text
        self.update_strip()

    def update_strip(self):
        step = self.index if self.running else 0
        if self.recording:
            title, note = tr("Kaydediliyor"), tr("Tarayıcıdaki tıklama, yazma ve sayfa geçişleri listeye eklenir.")
        elif self.paused:
            title, note = tr("Durakta bekliyor"), tr("{}. adımdan önce durdu. Tarayıcı açık. Devam et veya durdur.", self.index + 1)
        elif self.running:
            title, note = tr("Taslak oynatılıyor"), tr("{} / {}. adım çalışıyor.", step, len(self.snapshot)) if step else tr("Tarayıcı hazırlanıyor…")
        elif not self.steps:
            title, note = tr("Senaryonu kaydet"), tr("Kaydı başlatınca tarayıcıda yaptıkların adıma dönüşür.")
        elif "error" in self.results.values():
            title, note = tr("Taslak {}. adımda hata verdi", self.failed_row() + 1), tr("Nedeni listenin altında yazar. Adımı düzeltip taslağı yeniden oynat.")
        elif self.draft.transferred:
            title, note = tr("Taslak teste aktarıldı"), tr("Yeni kayıt boş bir taslakla başlar. Bu taslağı sürdürmek için sağdaki menüyü aç.")
        else:
            title, note = tr("Kaydedildi"), tr("Adımların taslakta. Oynatabilir, kayda devam edebilir veya teste aktarabilirsin.")
        self.title.setText(title)
        self.feedback.setText(self.notice or note)
        set_flag(self.strip, "recording", self.recording)

    def update_buttons(self):
        idle, filled = not self.running and not self.recording, bool(self.steps)
        self.play_btn.setEnabled(filled and (not self.running or self.paused) and not self.queued)
        self.menu_btn.setEnabled(filled)
        self.offer_loose()
        self.play_btn.setText(tr("Devam et") if self.paused else tr("Taslağı oynat"))
        self.update_bar()
        self.editor.body.setEnabled(idle)
        self.editor.new_btn.setEnabled(idle)
        self.address.setEnabled(idle)
        self.play_btn.setVisible(not self.running or self.paused)
        self.stop_btn.setVisible(self.running)
        self.live_strip.run(self.recording or self.running and not self.paused)
        self.grid.locked = not idle
        self.update_strip()
        self.studio.inspector.update_buttons()

    def forget_results(self):
        for store in (self.results, self.reads, self.notes, self.raw, self.times, self.shots):
            store.clear()
        for image in (self.path.parent / SHOTS).glob("*.png"):
            try:
                image.unlink()
            except OSError:
                pass

    def outcome(self, step):
        status = STATUS.get(self.results.get(step["id"])) if step.get("enabled", True) else "SKIP" if self.results else "DISABLED"
        if not status and self.paused and 0 <= self.index < len(self.snapshot) and self.snapshot[self.index]["id"] == step["id"]:
            status = "PAUSED"
        return {"status": status, "message": self.raw.get(step["id"], ""), "duration": self.times.get(step["id"]), **({"actual": self.reads[step["id"]]} if step["id"] in self.reads else {})}

    def shot(self, step):
        return self.shots.get(step["id"], "")

    def collect_shot(self, step):
        path = self.path.parent / SHOTS / f"{step['id']}.png"
        if path.is_file():
            self.shots[step["id"]] = str(path)

    def row(self, step, index, names):
        note = self.notes.get(step["id"])
        return step_cells(step, index, names, self.studio.project, self.outcome(step)["status"], self.shot(step), index in self.unused, read_value(step, self.outcome(step))), ((note, "error"),) if note else self.lack_note(step)

    def refresh(self, current=None, *, editor=True):
        if current is None:
            current = self.grid.currentRow()
        current = min(current, len(self.steps) - 1)
        names, self.unused = self.step_names(), idle(self.steps)
        self.sets = names.shared
        self.find_strangers()
        self.show_results_column()
        self.unfold(current)
        self.grid.set_rows([*self.folded(self.row(step, index, names) for index, step in enumerate(self.steps))], current)
        self.hide_folded()
        self.grid.set_stops(self.steps, self.index if self.paused else None)
        self.pages.setCurrentIndex(1 if self.steps else 0)
        if editor:
            self.show_editor()
        self.update_buttons()

    def show_editor(self):
        self.editor.set_project(self.studio.project)
        row = self.grid.currentRow()
        if not 0 <= row < len(self.steps):
            self.editor.show_step(None)
            return
        self.editor.offer(self.steps, row)
        if not self.editor.shows(self.steps[row], row + 1):
            step = self.steps[row]
            self.editor.show_step(step, row + 1, bool((step.get("params") or {}).get("until_next")) and not following_target(self.steps, row))

    def selected(self):
        if self.guarded():
            return
        self.show_editor()
        self.update_bar()
        self.studio.update_guide()

    def mutate(self, current, *, editor=True):
        stamp(self.studio.project, self.steps)
        self.forget_results()
        self.notice = ""
        self.refresh(current, editor=editor)
        self.save_timer.start()

    def replace_steps(self, steps):
        self.draft.remember()
        self.draft.steps = steps
        self.mutate(self.grid.currentRow())

    def set_steps(self, steps):
        self.draft.remember()
        self.draft.steps = steps
        self.mutate(0)

    def append_step(self, step):
        if not self.settle():
            return
        self.draft.append(step)
        self.mutate(len(self.steps) - 1)

    def edited(self, step):
        index = next((row for row, item in enumerate(self.steps) if item["id"] == step["id"]), None)
        if index is not None and self.editable:
            self.draft.update(index, step)
            self.mutate(self.grid.currentRow(), editor=False)

    def replace_step(self, row, step):
        self.draft.update(row, step)
        self.mutate(self.grid.currentRow())

    def insert_steps(self, steps, index=None, level=None):
        if not steps or not self.editable or not self.settle():
            return
        index = self.insertion_row() if index is None else index
        self.draft.insert_all(index, steps, level)
        self.mutate(index)
        self.grid.select_rows(index, index + len(steps) - 1)
        self.show_editor()
        self.update_bar()

    def delete(self, rows=None):
        rows = rows or self.rows_to_delete()
        if self.editable and rows and self.drop_edits(rows):
            self.draft.remove(*rows)
            self.mutate(min(rows[0], len(self.steps) - 1))
            self.show_notice(tr("{} adım silindi. Yukarıdaki Geri al düğmesiyle geri getirebilirsin.", len(rows)) if len(rows) > 1 else
                             tr("Adım silindi. Yukarıdaki Geri al düğmesiyle geri getirebilirsin."))

    def record_here(self):
        self.record_at = self.insertion_row()
        self.studio.record()

    def record_on(self):
        self.extending = True
        self.studio.record()

    def ask_for_address(self):
        self.studio.pages.setCurrentWidget(self)
        self.show_notice(tr("Önce kaydedeceğin sitenin adresini yaz."))
        self.address.setFocus()

    def extra_commands(self):
        return (*super().extra_commands(), (tr("Buradan sonrasına kaydet"), self.record_here, self.editable and self.grid.rows()),)

    def drag(self, source, target):
        if self.editable and self.settle() and 0 <= source < len(self.steps):
            identifier = self.steps[source]["id"]
            if self.draft.move(source, target):
                self.mutate(self.place_of(identifier))

    def clear(self):
        if self.steps and self.editable:
            self.editor.discard()
            self.draft.clear()
            self.mutate(-1)
            self.show_notice(tr("Taslak silindi. Yukarıdaki Geri al düğmesiyle geri getirebilirsin."))

    def undo(self):
        if self.editable and self.settle() and self.draft.undo():
            self.show_notice()
            self.mutate(max(0, self.grid.currentRow()))

    def redo(self):
        if self.editable and self.settle() and self.draft.redo():
            self.show_notice()
            self.mutate(max(0, self.grid.currentRow()))

    def continuation(self):
        if self.afresh:
            return {}
        return self.draft.continuation(self.record_at)

    def begin_recording(self):
        if not self.editor.save():
            self.editor.discard()
        self.forget_results()
        self.notice = ""
        self.draft.begin(self.record_at, self.afresh)
        self.record_at, self.extending = None, False
        self.refresh()

    def live(self, steps):
        if self.recording:
            self.draft.record(steps)
            self.refresh(self.draft.end - 1)

    def finish_recording(self, steps, tabs, tab, closed):
        if self.recording:
            self.draft.record(steps)
            last = self.draft.end - 1
            changed = self.draft.finish(None if closed else tabs, tab)
            self.refresh(last)
            self.save()
            message = "" if changed else tr("Yeni işlem kaydedilmedi.")
            self.show_notice((tr("Tarayıcı kapandı. ") + (message or tr("Son adıma “Tarayıcıyı kapat” eklendi."))) if closed else message)

    def play(self, start=None, rows=()):
        inspector = self.studio.inspector
        if self.paused:
            self.paused = False
            self.advance(resumed=True)
            return
        if not self.steps or self.running or not self.settle():
            return
        if self.recording or inspector.mode or inspector.busy():
            self.queued, self.part = True, (start, rows)
            self.show_notice(tr("Taslak, süren işlem durunca kendiliğinden oynatılacak."))
            if inspector.mode and not inspector.busy():
                inspector.set_mode("") if self.recording else inspector.halt()
            return
        active = running(self.steps, rows, start)
        if empty := self.refuse_empty(active):
            self.queued = False
            self.selected()
            self.show_notice(tr("{}. adım boş. Ne yapacağını seç veya adımı sil, sonra oynat.", empty[0] + 1))
            return
        if lost := sorted(index for index in orphans(self.steps) & active if self.steps[index].get("enabled", True)):
            self.queued = False
            self.grid.selectRow(lost[0])
            self.show_notice(tr("{}. adımdaki “Değilse (Else)” bir koşulun hemen altında olmalı.", lost[0] + 1))
            return
        self.queued = False
        if not self.studio.images_ready(self):
            return
        self.go_on = choice(self.studio.settings, "draft_failure") == "continue"
        self.snapshot = settled(copy.deepcopy(self.steps))
        self.walk, self.partial = Walk(self.snapshot, active), bool(rows) or start is not None
        self.visits, self.reply, self.upcoming, self.bound = self.walk.visits(), None, None, {}
        self.broken = self.ended = self.gone = False
        self.running = True
        self.index = 0
        self.wait_end = None
        self.forget_results()
        self.notice = ""
        self.refresh()
        chosen = [self.snapshot[row] for row in sorted(active)]
        browser = next((step.get("params", {}).get("browser") for step in self.snapshot
                        if step["action"] == "web.open"), None)
        audible, places = listening(self.studio.project, {"steps": self.snapshot}) if self.studio.project else (False, ())
        begun = next((address for step in reversed(self.snapshot[:min(active, default=0) + 1]) if step["action"] in {"web.open", "web.navigate", "web.new_tab"}
                      and (address := str((step.get("params") or {}).get("url") or ""))), "")
        inspector.send("replay_begin", {"partial": self.partial, "start": begun, "browserless": not any(needs_browser(self.studio.project, step, chosen) for step in chosen
                                                                                                       if step.get("enabled", True) and step["action"] not in IDLE), "audible": audible, "places": list(places), "project": str(self.studio.project.root) if self.studio.project else "",
                                       "browser": browser or inspector.browser.currentData(),
                                       "session": browser_session_options(self.studio, "taslak")})
        inspector.update_buttons()

    def idle(self):
        inspector = self.studio.inspector
        if self.queued and not inspector.pending and not inspector.deferred_request and not inspector.capture_after_open:
            self.queued = False
            self.play(*self.part)

    def advance(self, resumed=False):
        if not self.running or self.paused:
            return
        if not resumed:
            self.upcoming = None if self.ended else self.next_visit()
        if self.upcoming is None:
            failed, early = list(self.results.values()).count("error"), self.ended and self.index < len(self.snapshot)
            self.completed("" if self.broken else tr("Taslak sonuna kadar çalıştı, {} adım hata verdi.", failed) if failed else
                           tr("Taslak {}. adımda bitti, sonraki adımlar çalışmadı.", self.index) if early else
                           tr("Seçtiğin adımlar başarıyla çalıştı.") if self.partial else tr("Taslak başarıyla çalıştı."))
            return
        row, live = self.upcoming
        step, self.broken = self.walk.step(row), False
        self.option = bool(step.get("option"))
        if live and step.get("breakpoint") and not resumed:
            self.index, self.paused = row, True
            self.refresh(row)
            return
        self.index = row + 1
        action = step["action"]
        lost = live and self.gone and pointless(self.studio.project, step, self.snapshot)
        if not live or lost or action in {"web.open", "comment"} or not step.get("enabled", True):
            self.settle_result(step, "passed" if live and not lost and action == "web.open" else "skipped")
            if lost:
                self.raw[step["id"]] = tr("Tarayıcı kapandığı için atlandı.")
            self.reply = (is_condition(step), "") if live else None
            self.ended = live and bool(step.get("finish"))
            self.timer.start(0)
            return
        self.settle_result(step, "running")
        self.step_started = time.monotonic()
        self.refresh(self.index - 1)
        if action == "runtime.wait":
            self.wait_end = time.monotonic() + float(step["params"]["seconds"])
            self.wait_target = step["params"].get("until")
            self.tick()
            return
        options = run_options(self.studio.settings)
        bound = {name: value for name, value in self.walk.bound.items()}
        unbound, self.bound = [name for name in self.bound if name not in bound], bound
        self.studio.inspector.send("replay_step", {**step, "bound": bound, "unbound": unbound, "shots": options["screenshots"], "shot_area": options["shot_area"],
                                                   "shot": str(self.path.parent / SHOTS / f"{step['id']}.png")})

    def next_visit(self):
        try:
            return self.visits.send(self.reply)
        except StopIteration:
            return None
        finally:
            self.reply = None

    def settle_result(self, step, state):
        former = STATUS.get(self.results.get(step["id"]))
        if merged_status(former, STATUS[state], self.walk.repeated) == STATUS[state]:
            self.results[step["id"]] = state

    def tick(self):
        if self.wait_end is None:
            self.advance()
            return
        remaining = self.wait_end - time.monotonic()
        if remaining <= 0:
            self.finish_step()
        elif self.wait_target:
            self.studio.inspector.send("replay_visible", {"target": self.wait_target})
        else:
            self.timer.start(max(1, round(remaining * 1000)))

    def finish_step(self, output=None):
        if not self.running:
            return
        self.wait_end = self.wait_target = None
        step = self.snapshot[self.index - 1]
        if is_condition(step) or self.option:
            output = output["met"] if isinstance(output, dict) and "met" in output else output is not False
        self.settle_result(step, ("passed" if output else "skipped") if self.option else ("met" if output else "unmet") if is_condition(step) else "passed")
        if self.option and not output:
            self.raw[step["id"]] = NOT_NOW
        if step.get("store") and not is_condition(step) and not self.option:
            self.reads[step["id"]] = finding(output)
        self.times[step["id"]] = time.monotonic() - self.step_started
        self.reply, self.ended = (output, ""), bool(step.get("finish")) and (bool(output) or not self.option)
        self.collect_shot(step)
        self.refresh(self.index - 1)
        self.timer.start(0)

    def received(self, command, value=None):
        if not self.running:
            return
        if command == "replay_begin":
            self.advance()
        elif command == "replay_visible" and not value:
            self.timer.start(max(1, min(80, round((self.wait_end - time.monotonic()) * 1000))))
        else:
            self.finish_step(value)

    def error(self, message):
        if not self.running:
            return
        reason = explain(message)
        gone = str(message).startswith("BrowserGone")
        if gone:
            self.studio.inspector.lost_browser()
        if self.index and not self.paused:
            step = self.snapshot[self.index - 1]
            self.results[step["id"]], self.notes[step["id"]] = "error", reason
            self.raw[step["id"]], self.times[step["id"]] = str(message), time.monotonic() - self.step_started
            self.collect_shot(step)
            self.gone = self.gone or gone
            lasting = not self.gone or worth_going_on(self.studio.project, self.snapshot, self.snapshot[self.index:], False)
            if lasting and step.get("on_failure", "continue" if self.go_on else "stop") == "continue":
                self.reply, self.ended = (None, "continue"), bool(step.get("finish"))
            else:
                self.reply, self.broken = (None, "stop"), True
            self.wait_end = self.wait_target = None
            self.refresh(self.index - 1)
            self.advance() if self.broken else self.timer.start(0)
        else:
            self.completed(reason)

    def stop(self):
        if self.running:
            self.studio.inspector.drop_request()
            if self.index and not self.paused:
                self.results.pop(self.snapshot[self.index - 1]["id"], None)
            self.completed(tr("Taslak durduruldu."))

    def completed(self, message):
        self.timer.stop()
        self.wait_end = self.wait_target = None
        self.running = self.paused = False
        self.notice = message
        failed = self.failed_row()
        self.refresh(failed if failed >= 0 else self.index - 1 if self.index else None)

    def failed_row(self):
        return next((row for row, step in enumerate(self.steps) if self.results.get(step["id"]) == "error"), -1)

    def open_menu(self):
        menu = Menu(parent=self)
        for label, callback, glyph in ((tr("Python dosyası olarak kaydet…"), self.export, "save"), (tr("Python kodunu kopyala"), self.copy_code, "copy")):
            menu.addAction(self.action_icon(glyph), label, callback)
        menu.addSeparator()
        for key, label in FAILURES:
            action = menu.addAction(label, lambda key=key: self.studio.settings.setValue("draft_failure", key))
            action.setCheckable(True)
            action.setChecked(choice(self.studio.settings, "draft_failure") == key)
        menu.addSeparator()
        if self.afresh:
            menu.addAction(self.action_icon("record"), tr("Bu taslağa kaydetmeyi sürdür"), self.record_on).setEnabled(self.editable)
        menu.addAction(self.action_icon("trash"), tr("Taslağı sil"), self.clear).setEnabled(self.editable)
        menu.exec(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))

    def transfer(self):
        if not self.steps or not self.editable or not self.settle():
            return
        draft, path = self.draft, self.path
        self.adopting = True
        try:
            if not self.studio.ensure_project_for_objects():
                return
        finally:
            self.adopting = False
        if self.draft is draft:
            path = self.path
        cases = [(relative, data["name"]) for relative, data in self.studio.project.catalog("test_cases")
                 if data.get("mode", "steps") == "steps"]
        dialog = TransferDialog(self, cases)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if self.studio.transfer_steps(draft.copies(), dialog.target.currentData(), dialog.name.text().strip()):
            draft.transferred, self.extending = True, False
            self.studio.inspector.begin_afresh()
            self.forget_results()
            self.notice = ""
            self.studio.call(lambda: draft.save(path))
            self.refresh()

    def script(self):
        return python_script(self.steps, self.studio.inspector.catalog)

    def copy_code(self):
        QApplication.clipboard().setText(self.script())
        self.show_notice(tr("Python kodu panoya kopyalandı."))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Python dosyası oluştur"), "web_kaydi.py", "Python (*.py)")
        if path:
            self.studio.call(lambda: write_text(Path(path), self.script()))
            self.show_notice(tr("Python dosyası kaydedildi: {}", Path(path).name))
