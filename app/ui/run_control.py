import datetime as dt
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import QFileDialog, QInputDialog

from app.bootstrap import application_python
from .case_editor import CaseEditor
from .editors import SuiteEditor
from .labels import STATUS_NAMES


class RunControl:
    def run(self, *, debug=False, headless=False, partial=None, repeat=1, report=None):
        if not self.project or self.is_running() or not self.save_all():
            return
        editor = self.current_editor() or self.active_case
        if isinstance(editor, CaseEditor) and not partial == "cases" and not report and not editor.ready():
            self.message("Kod görünümünde düzeltilmesi gereken bir satır var. Önce onu düzelt.", True)
            return
        arguments = ["-m", "automation", "run", "--events", "--project", str(self.project.root)]
        if report:
            arguments.extend(["--rerun", str(report)])
        elif partial == "cases":
            files = [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()]
            files = [file for file in files if file.startswith("test_cases/") and file.endswith(".json")]
            if not files:
                self.message("Önce Proje dosyaları panelinden bir veya daha çok test seç.")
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
                    self.message("Önce listeden en az bir adım seç.")
                    return
                if partial == "from":
                    arguments.extend(["--from-step", str(chosen[0] + 1)])
                else:
                    for row in chosen:
                        arguments.extend(["--step", str(row + 1)])
        else:
            self.message("Çalıştırmak için Testler bölümünden bir test veya test paketi açın.")
            return
        if self.environment.currentText() != "local" or not isinstance(editor, SuiteEditor):
            arguments.extend(["--environment", self.environment.currentText()])
        if debug:
            arguments.append("--debug")
        if headless or os.environ.get("RPA_STUDIO_TEST_HEADLESS") == "1":
            arguments.append("--headless")
        if repeat > 1:
            arguments.extend(["--repeat", str(repeat)])
        self.buffer = b""
        self.execution_log.clear()
        self.console.clear()
        self.results.clear()
        self.last_report = None
        self.run_cases, self.run_failures, self.run_case = {}, {}, ""
        self.run_target = None if report or partial == "cases" else editor
        if self.run_target:
            self.run_target.begin()
        self.output.setCurrentWidget(self.execution_log)
        self.pages.setCurrentWidget(self.tests_page)
        self.run_state = "Starting"
        self.state_label.setText("Başlatılıyor")
        self.task_started = time.monotonic()
        environment = self.worker.processEnvironment()
        if self.settings.value("web_right_monitor", False, type=bool) or os.environ.get("RPA_STUDIO_TEST_RIGHT_MONITOR") == "1":
            environment.insert("RPA_STUDIO_TEST_RIGHT_MONITOR", "1")
        else:
            environment.remove("RPA_STUDIO_TEST_RIGHT_MONITOR")
        for key, enabled in self.inspector.browser_prompt_options().items():
            environment.insert("RPA_STUDIO_WEB_" + key.upper(), "1" if enabled else "0")
        self.worker.setProcessEnvironment(environment)
        self.worker.start(application_python(), arguments)
        self.update_actions()

    def debug(self):
        self.run(debug=True)

    def rerun(self):
        if self.last_report:
            self.run(report=self.last_report)
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Çalıştırma raporu seç", str(self.project.path("reports")), "*.json")
            if path:
                self.run(report=Path(path))

    def repeat_run(self):
        count, accepted = QInputDialog.getInt(self, "Testi yinele", "Kaç kez çalışsın?", 2, 1, 1000)
        if accepted:
            self.run(repeat=count)

    def command(self, command):
        if self.is_running():
            self.worker.write((command + "\n").encode("ascii"))

    def pause(self):
        self.command("continue" if self.run_state == "PAUSED" else "pause")

    def step_over(self):
        self.command("step")

    def stop(self):
        if self.is_running():
            self.command("stop")
            self.run_state = "Stopping"
            self.state_label.setText("Durduruluyor")
            self.stop_timer.start()
            self.update_actions()

    def force_stop(self):
        if self.is_running():
            self.worker.kill()
            self.execution_log.appendPlainText("Test zamanında durmadı, çalıştırma süreci kapatıldı.")

    def read_events(self):
        self.buffer += bytes(self.worker.readAllStandardOutput())
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            try:
                event = json.loads(raw)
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
            self.state_label.setText(STATUS_NAMES.get(self.run_state, self.run_state))
            if event.get("run_id") and self.project:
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
        if kind == "step_start":
            self.execution_log.appendPlainText(f"{stamp}   [RUN]   {event['description']}")
        elif kind == "step_end":
            status = event["status"]
            note = "  " + event["message"] if event.get("message") else ""
            self.execution_log.appendPlainText(f"{stamp}   [{status}]   {event['description']}{note}")
            if event.get("action") == "web.open" and status == "PASS":
                self.browser_label.setText("Tarayıcı bağlı")
        elif kind == "case_end":
            status = STATUS_NAMES.get(event["status"], event["status"])
            self.results.addItem(f"{status}   {event['name']}   ·   {event['duration']} sn")
        elif kind == "finished":
            self.last_report = Path(event["report"])
            status = STATUS_NAMES.get(event["status"], event["status"])
            self.results.addItem(f"{status}   {event['cases']} test   ·   {event['duration']} sn")
            self.state_label.setText(status)
            self.output.setCurrentWidget(self.results)
            self.update_actions()
            self.refresh_project()
        elif kind == "log":
            self.execution_log.appendPlainText(f"{stamp}   [{event['level']}]   {event['message']}")

    def editors(self):
        return [self.tabs.widget(index) for index in range(1, self.tabs.count())]

    def show_result(self, kind, event):
        if kind == "case_start":
            self.run_case = event["id"]
            if event["id"] not in self.run_cases:
                self.run_cases[event["id"]] = False
                self.run_results[event["id"]] = {}
                self.run_outcomes.pop(event["id"], None)
        elif kind == "case_end":
            previous = self.run_outcomes.get(event["id"])
            if not previous or previous["status"] == "PASS":
                self.run_outcomes[event["id"]] = {key: event.get(key) for key in ("status", "message")}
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
            if isinstance(editor, SuiteEditor) and kind in {"case_start", "case_end"} and event["id"] in self.suite_cases(editor):
                editor.set_outcome(event["id"], self.run_outcomes[event["id"]]["status"] if kind == "case_end" else "RUNNING")
            elif isinstance(editor, CaseEditor) and editor.data["id"] == self.run_case:
                if kind == "case_start":
                    if not editor.running:
                        editor.begin()
                elif kind == "case_end":
                    editor.finish(self.run_outcomes[event["id"]])
                else:
                    editor.running = True
                    editor.mark(event)

    @staticmethod
    def suite_cases(editor):
        return [editor.list.item(row).data(Qt.ItemDataRole.UserRole) for row in range(editor.list.count())]

    def finish_results(self, code):
        failed = self.last_report is None and self.run_state != "Stopping"
        lines = self.console.toPlainText().strip().splitlines()
        outcome = {"status": "ERROR", "message": lines[-1] if lines else f"Test başlatılamadı. Çıkış kodu {code}."} if failed else {
            "status": "CANCELLED", "message": ""}
        if isinstance(self.run_target, SuiteEditor) and failed and self.tabs.indexOf(self.run_target) >= 0:
            self.run_target.show_problem(outcome["message"])
        for editor in self.editors():
            if isinstance(editor, CaseEditor) and editor.running:
                editor.finish(self.run_outcomes.get(editor.data["id"]) if self.run_cases.get(editor.data["id"]) else outcome)

    def forget_results(self, editor):
        if isinstance(editor, CaseEditor) and not editor.running and editor.outcome is None:
            self.run_results.pop(editor.data["id"], None)
            self.run_outcomes.pop(editor.data["id"], None)

    def open_screenshot(self, relative):
        path = self.project.path(relative)
        if path.is_file():
            self.open_external(path)
        else:
            self.message("Ekran görüntüsü dosyası bulunamadı.", True)

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.console.appendPlainText(self.worker.errorString())
            self.state_label.setText("Başlatma hatası")
            self.finish_results(-1)
            self.update_actions()

    def process_finished(self, code, status):
        self.read_events()
        self.read_console()
        self.stop_timer.stop()
        if self.last_report is None:
            self.state_label.setText("Durduruldu" if self.run_state == "Stopping" else f"Çıkış kodu {code}")
        self.finish_results(code)
        self.run_state = "Idle"
        self.browser_label.clear()
        self.update_actions()
        if hasattr(self, "run_log_path"):
            del self.run_log_path
        if self.closing:
            self.close()

    def open_report(self):
        if self.last_report:
            self.open_external(self.last_report.with_suffix(".html"))
