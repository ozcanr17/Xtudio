import datetime as dt
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtWidgets import QFileDialog

from app.bootstrap import application_python
from app.browser.browser_session import apply_highlight, choice, run_options
from app.language import tr
from app.projects.project import TESTS, read_json
from app.projects.run_history import outcome_of, prune
from app.ui.pages.browser_preferences import browser_session_options
from app.ui.editors.case_editor import CaseEditor
from app.ui.editors.schedule_editor import ScheduleEditor
from app.ui.editors.suite_editor import SuiteEditor
from app.ui.shell.guidance import guide
from automation.labels import status_label
from app.ui.components.sheet import prompt_number
from app.ui.steps.result_sheet import show_stability
from automation.messages import explain
from automation.reporting import recover, waits_look


class RunControl:
    def run(self, *, debug=False, headless=False, partial=None, repeat=1, report=None, cases=()):
        if not self.project or self.is_running() or not self.save_all():
            return
        if self.browser_taken():
            self.message(tr("Önce süren kaydı veya taslağı durdur."), True)
            return
        editor = self.current_editor() or self.active_case
        if isinstance(editor, ScheduleEditor) and not partial and not report and not cases:
            editor.run_now()
            return
        if isinstance(editor, CaseEditor) and not partial == "cases" and not report and not cases and not editor.ready():
            self.message(tr("Kod görünümünde düzeltilmesi gereken bir satır var. Önce onu düzelt."), True)
            return
        empty = editor.steps.empty_steps() if isinstance(editor, CaseEditor) and editor.steps and partial != "cases" and not report and not cases else []
        halted = bool(empty) and any(step.get("breakpoint") and step.get("enabled", True) for step in editor.steps.steps[:empty[0] + 1])
        if empty and not halted:
            self.show_tests()
            editor.show_view(0)
            editor.steps.refuse_empty()
            self.footer.message(tr("{}. adım boş. Ne yapacağını seç, sil veya oraya kadar çalıştırmak için üstüne durak koy.", empty[0] + 1), 10000, place=self.step_place(editor.relative, editor.steps.steps[empty[0]]["id"]), level="warning")
            return
        checked = isinstance(editor, CaseEditor) and editor.steps and partial != "cases" and not report and not cases
        if checked and not self.images_ready(editor.steps) or not self.save_all():
            return
        arguments = ["-m", "automation", "run", "--events", "--project", str(self.project.root)]
        if report:
            arguments.extend(["--rerun", str(report)])
        elif cases == (TESTS,):
            arguments.append("--all")
        elif cases:
            for case in cases:
                arguments.extend(["--test-case", case])
        elif partial == "cases":
            files = [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()]
            files = [file for file in files if file.startswith("test_cases/") and file.endswith(".json")]
            if not files:
                self.message(tr("Önce Proje dosyaları panelinden bir veya daha çok test seç."))
                return
            for file in files:
                arguments.extend(["--test-case", file])
        elif isinstance(editor, SuiteEditor):
            arguments.extend(["--suite", editor.relative])
        elif isinstance(editor, CaseEditor):
            arguments.extend(["--test-case", editor.relative])
            if partial:
                chosen = editor.steps.selected() if editor.steps else []
                if not chosen:
                    self.message(tr("Önce listeden en az bir adım seç."))
                    return
                if partial == "from":
                    arguments.extend(["--from-step", str(chosen[0] + 1)])
                else:
                    for row in chosen:
                        arguments.extend(["--step", str(row + 1)])
        else:
            self.message(tr("Çalıştırmak için Testler bölümünden bir test veya test seti aç."))
            return
        if self.environment.currentText() != "local" or not isinstance(editor, SuiteEditor):
            arguments.extend(["--environment", self.environment.currentText()])
        if debug:
            arguments.append("--debug")
        if halted:
            arguments.append("--until-empty")
        if headless or os.environ.get("RPA_STUDIO_TEST_HEADLESS") == "1":
            arguments.append("--headless")
        self.trial = repeat > 1
        if repeat > 1:
            arguments.extend(["--repeat", str(repeat)])
        target = None if report or cases or partial == "cases" else editor
        session = browser_session_options(self, "test")
        self.launch(arguments, target, {**session, **({"keep_open": session["open_folder"]} if halted else {})})

    def run_plan(self, plan, asked):
        self.trial = False
        hidden = ["--headless"] if os.environ.get("RPA_STUDIO_TEST_HEADLESS") == "1" else []
        self.launch(["-m", "app.scheduled", str(self.project.root), plan["id"], "--events", *(["--asked"] if asked else []), *hidden], None,
                    browser_session_options(self, "test"), settled=self.pages.currentWidget())

    def browser_taken(self):
        return self.inspector.mode == "record" or self.recording_page.running

    def launch(self, arguments, target, session, settled=None):
        self.buffer = b""
        self.execution_log.clear()
        self.console.clear()
        self.results.clear()
        self.last_report, self.run_problem, self.run_empty = None, "", ""
        self.run_ended, self.run_id = False, ""
        self.footer.release()
        self.run_cases, self.run_failures, self.run_case = {}, {}, ""
        self.run_place = {"order": 1, "total": 1, "size": 0, "step": 0, "name": ""}
        self.run_card.begin()
        self.inspector.leave_test()
        for other in self.editors():
            if isinstance(other, CaseEditor) and other.steps:
                other.steps.last = ""
        self.run_target = target
        if self.run_target:
            self.run_target.begin()
        self.output.setCurrentWidget(self.execution_log)
        self.pages.setCurrentWidget(settled or self.tests_page)
        self.run_state = "Starting"
        self.state_label.setText(tr("Başlatılıyor"))
        self.task_started = time.monotonic()
        environment = self.worker.processEnvironment()
        environment.insert("RPA_STUDIO_WEB_SESSION", json.dumps(session))
        for name, value in apply_highlight(self.settings).items():
            environment.insert(name, value)
        environment.insert("RPA_STUDIO_RUN_OPTIONS", json.dumps(run_options(self.settings)))
        self.worker.setProcessEnvironment(environment)
        self.worker.start(application_python(), arguments)
        self.update_actions()

    def progress_text(self):
        place = self.run_place
        if not self.is_running() or not place["name"]:
            return ""
        test = tr("Test {} / {}", place["order"], place["total"]) if place["total"] > 1 else ""
        step = (tr("Adım {} / {}", place["step"], place["size"]) if place["size"] else tr("Adım {}", place["step"])) if place["step"] else ""
        return "  ·  ".join(filter(None, (test, step, place["name"])))

    def show_place(self, kind, event):
        if kind == "case_start":
            self.run_place = {"order": event.get("order", 1), "total": event.get("total", 1), "size": event.get("size", 0), "step": 0, "name": event["name"]}
        elif isinstance(event.get("index"), int):
            self.run_place["step"] = event["index"]
        self.footer.show_guide(guide(self.work_state()))

    def show_failed_step(self):
        failed = [key for key in self.run_cases if (self.run_outcomes.get(key) or {}).get("status") in {"FAIL", "ERROR"}]
        if len(failed) != 1:
            return False
        return self.show_in_test(failed[0], self.run_results.get(failed[0], {}), self.run_outcomes[failed[0]])

    def show_in_test(self, identifier, results, outcome, step="", back=None, label=""):
        folder = next((folder for folder in ("test_cases", "shared_steps") if any(data["id"] == identifier for _, data in self.project.catalog(folder))), "")
        if not folder:
            self.footer.message(tr("Bu test artık projede yok."))
            return True
        self.run_results[identifier], self.run_outcomes[identifier] = dict(results), dict(outcome)
        editor = self.open_editor(self.project.lookup(folder, identifier)[0])
        if editor is None:
            return True
        editor.forget()
        editor.restore(self.run_results[identifier], self.run_outcomes[identifier])
        editor.header.show_back(back, label)
        if editor.steps:
            editor.show_view(0)
            step and editor.steps.reveal(step.partition("/")[0]) or editor.steps.show_failure()
        self.test_list.show_states()
        return True

    def debug(self):
        self.run(debug=True)

    def rerun(self):
        if self.last_report:
            self.run(report=self.last_report)
        else:
            path, _ = QFileDialog.getOpenFileName(self, tr("Çalıştırma raporu seç"), str(self.project.path("reports")), "*.json")
            if path:
                self.run(report=Path(path))

    def repeat_run(self):
        count, accepted = prompt_number(self, tr("Kararlılık denemesi"), tr("Test arka arkaya kaç kez çalışsın?"), 10, 2, 1000)
        if accepted:
            self.run(repeat=count)

    def command(self, command):
        if self.is_running():
            self.worker.write((command + "\n").encode("ascii"))

    def pause(self):
        self.command("continue" if self.run_state == "PAUSED" else "pause")

    def step_over(self):
        self.command("step")

    def finish_here(self):
        self.command("finish")

    def stop(self):
        if self.is_running():
            self.command("stop")
            self.run_state = "Stopping"
            self.state_label.setText(tr("Durduruluyor"))
            self.stop_timer.start()
            self.update_actions()

    def force_stop(self):
        if self.is_running():
            self.worker.kill()
            self.execution_log.appendPlainText(tr("Test zamanında durmadı, çalıştırma süreci kapatıldı."))

    def read_events(self):
        self.buffer += bytes(self.worker.readAllStandardOutput())
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            try:
                event = json.loads(raw)
                self.run_card.follow(event)
                self.run_event(event)
            except (ValueError, KeyError, TypeError):
                self.console.appendPlainText(raw.decode("utf-8", errors="replace"))

    def read_console(self):
        raw = bytes(self.worker.readAllStandardError()).decode("utf-8", errors="replace").strip()
        if raw:
            self.console.appendPlainText(raw)

    def run_event(self, event):
        kind = event["type"]
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        if kind == "state":
            self.run_state = event["state"]
            self.state_label.setText(tr("Durakta bekliyor") if event.get("step") else status_label(self.run_state))
            for editor in self.editors():
                if isinstance(editor, CaseEditor) and editor.steps and editor.data["id"] == self.run_case:
                    editor.steps.wait_at(event.get("step"))
                elif isinstance(editor, SuiteEditor) and editor is self.run_target:
                    editor.pause(self.run_state == "PAUSED")
            if event.get("run_id") and self.project:
                self.run_id = event["run_id"]
                self.run_log_path = self.project.path(f'logs/{event["run_id"]}.jsonl')
            self.update_actions()
        if hasattr(self, "run_log_path"):
            try:
                with self.run_log_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            except OSError:
                pass
        if kind in {"case_start", "case_end", "step_start", "step_end"}:
            self.show_result(kind, event)
        if kind in {"case_start", "step_start"}:
            self.show_place(kind, event)
        if kind in {"case_start", "case_end", "state"}:
            self.test_list.show_states()
        if kind == "step_start":
            self.execution_log.appendPlainText(f"{stamp}   [RUN]   {event['description']}")
        elif kind == "step_end":
            status = event["status"]
            note = "  " + event["message"] if event.get("message") else ""
            self.execution_log.appendPlainText(f"{stamp}   [{status}]   {event['description']}{note}")
            if event.get("action") == "web.open" and status == "PASS":
                self.browser_label.setText(tr("Tarayıcı bağlı"))
        elif kind == "case_end":
            status = status_label(event["status"])
            self.results.addItem(tr("{}   {}   ·   {} sn", status, event['name'], event['duration']))
        elif kind == "finished":
            self.run_ended = True
            self.last_report = Path(event["report"])
            self.run_problem, self.run_empty = event.get("message", ""), event.get("empty", "")
            status = status_label(event["status"])
            self.results.addItem(tr("{}   {} test   ·   {} sn", status, event['cases'], event['duration']))
            self.state_label.setText(status)
            self.output.setCurrentWidget(self.results)
            self.call(lambda: prune(self.project, int(choice(self.settings, "run_keep"))))
            self.results_page.refresh(self.last_report.stem)
            self.update_actions()
            self.refresh_project()
        elif kind == "log":
            self.execution_log.appendPlainText(f"{stamp}   [{event['level']}]   {event['message']}")

    def editors(self):
        return [self.tabs.widget(index) for index in range(1, self.tabs.count())]

    def show_result(self, kind, event):
        if kind == "case_start":
            self.run_case = event["id"]
            if event.get("attempt", 1) > 1:
                for key in self.run_results.pop(event["id"], {}):
                    self.run_failures.pop(key, None)
                self.run_results[event["id"]] = {}
            if event["id"] not in self.run_cases:
                self.run_cases[event["id"]] = False
                self.run_results[event["id"]] = {}
                self.run_outcomes.pop(event["id"], None)
        elif kind == "case_end":
            previous = self.run_outcomes.get(event["id"])
            if not previous or previous["status"] == "PASS":
                self.run_outcomes[event["id"]] = outcome_of(event)
            elif event["status"] in {"FAIL", "ERROR"}:
                self.run_outcomes[event["id"]].update({key: event.get(key) for key in ("size", "video", "band", "steps")})
            self.run_cases[event["id"]] = True
        else:
            results = self.run_results.setdefault(self.run_case, {})
            if kind == "step_end":
                previous = self.run_failures.get(event.get("id"))
                if event["status"] in {"FAIL", "ERROR"}:
                    self.run_failures[event.get("id")] = event
                elif previous:
                    event = previous
            else:
                event = {**event, "status": "RUNNING"}
            results[event.get("id")] = event
        for editor in self.editors():
            if editor is self.run_target and isinstance(editor, SuiteEditor):
                editor.mark(kind, event)
            elif isinstance(editor, CaseEditor) and editor.data["id"] == self.run_case:
                if kind == "case_start":
                    if not editor.running or event.get("attempt", 1) > 1:
                        editor.begin()
                elif kind == "case_end":
                    editor.finish(self.run_outcomes[event["id"]])
                    if editor.steps:
                        editor.steps.show_failure()
                else:
                    editor.running = True
                    editor.mark(event)

    def announce_failures(self):
        failed = [key for key in self.run_cases if (self.run_outcomes.get(key) or {}).get("status") in {"FAIL", "ERROR"}]
        editor, page = self.current_editor(), self.pages.currentWidget()
        shown = page is self.results_page or page is self.tests_page and (editor is self.run_target or isinstance(editor, CaseEditor) and failed == [editor.data["id"]])
        if failed and not shown:
            text = tr("Çalıştırma bitti, {} test başarısız. Hataya gitmek için tıkla.", 1) if len(failed) == 1 else tr("Çalıştırma bitti, {} test başarısız. Sonuçları açmak için tıkla.", len(failed))
            self.footer.message(text, 8000, place=lambda: self.show_failed_step() or self.open_report())
        elif not failed and page is not self.results_page and (waiting := sum(waits_look(event) for results in self.run_results.values() for event in results.values())):
            self.footer.message(tr("Çalıştırma bitti, {} görüntü bakmanı bekliyor. Açmak için tıkla.", waiting), 8000, place=self.open_report)

    def report_stability(self):
        report = read_json(self.last_report)
        if report.get("trial") and report["cases"] and not self.closing and show_stability(self, report):
            self.open_report()

    def finish_results(self, code):
        failed = bool(self.run_problem) or not self.run_ended and self.run_state != "Stopping"
        lines = [explain(self.run_problem)] if self.run_problem else self.console.toPlainText().strip().splitlines()
        outcome = {"status": "ERROR", "message": lines[-1] if lines else tr("Test başlatılamadı. Çıkış kodu {}.", code)} if failed else {
            "status": "CANCELLED", "message": ""}
        if failed:
            self.footer.message(outcome["message"], 0, True)
            outcome["message"] = ""
        elif self.run_ended and self.trial:
            QTimer.singleShot(0, lambda: self.call(self.report_stability))
        elif not self.run_ended:
            pass
        elif self.run_empty:
            QTimer.singleShot(0, self.fill_here)
        elif self.last_report:
            self.announce_failures()
        if isinstance(self.run_target, SuiteEditor) and self.tabs.indexOf(self.run_target) >= 0:
            self.run_target.finish()
        for editor in self.editors():
            if isinstance(editor, CaseEditor) and editor.running:
                editor.finish(self.run_outcomes.get(editor.data["id"]) if self.run_cases.get(editor.data["id"]) else outcome)

    def fill_here(self):
        editor = self.run_target
        if not isinstance(editor, CaseEditor) or self.tabs.indexOf(editor) < 0 or not editor.steps.reveal(self.run_empty):
            return
        self.footer.message(tr("{}. adıma kadar çalıştı, sayfa açık duruyor. Sağdaki panelden ne yapılacağını seç.", editor.steps.grid.currentRow() + 1), 0)

    def forget_results(self, editor):
        if isinstance(editor, CaseEditor) and not editor.running and editor.outcome is None:
            self.run_results.pop(editor.data["id"], None)
            self.run_outcomes.pop(editor.data["id"], None)

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.console.appendPlainText(self.worker.errorString())
            self.state_label.setText(tr("Başlatma hatası"))
            self.run_card.leave()
            self.finish_results(-1)
            self.update_actions()
            self.scheduler.ended(False)

    def recover_report(self):
        if self.last_report is None and self.run_id and self.project:
            self.last_report = self.call(lambda: recover(self.project.path("reports"), self.run_id))
            if self.last_report:
                self.trial = False
                self.results_page.refresh(self.last_report.stem)
                self.execution_log.appendPlainText(tr("Çalıştırma yarıda kesildi. Kesilene kadar biten adımlar sonuçlara kaydedildi."))
        self.run_id = ""

    def process_finished(self, code, status):
        self.read_events()
        self.read_console()
        self.stop_timer.stop()
        self.run_card.finish()
        ended = self.last_report is not None
        self.recover_report()
        if not ended:
            self.state_label.setText(tr("Durduruldu") if self.run_state == "Stopping" else tr("Çıkış kodu {}", code))
        self.finish_results(code)
        stopped, self.run_state = self.run_state == "Stopping", "Idle"
        self.browser_label.clear()
        self.update_actions()
        if hasattr(self, "run_log_path"):
            del self.run_log_path
        self.scheduler.ended(stopped)
        if self.closing:
            self.close()

    def open_report(self):
        if self.last_report:
            self.results_page.show_run(self.last_report.stem)
            self.pages.setCurrentWidget(self.results_page)
