import datetime as dt
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from app.bootstrap import ROOT, application_python
from app.language import tr
from app.projects.schedules import EVERY, moment_of

FOLDER, PATIENCE = "Xtudio", 20
NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def task_name(plan):
    return f"{FOLDER}\\" + re.sub(r'[\\/:*?"<>|]+', " ", plan["name"]).strip()[:80] + f" ({plan['id'][:8]})"


def program():
    python = Path(application_python())
    quiet = python.with_name("pythonw.exe")
    return quiet if quiet.is_file() else python


def document(project, plan):
    clock = moment_of(plan)
    day = dt.date.fromisoformat(plan["date"]) if plan.get("date") else dt.date.today()
    start = f"<StartBoundary>{dt.datetime.combine(day, clock).isoformat()}</StartBoundary><Enabled>true</Enabled>"
    if plan.get("date"):
        trigger = f"<TimeTrigger>{start}</TimeTrigger>"
    else:
        days = "".join(f"<{NAMES[index]} />" for index in plan.get("days", EVERY))
        trigger = (f"<CalendarTrigger>{start}<ScheduleByWeek><DaysOfWeek>{days}</DaysOfWeek>"
                   "<WeeksInterval>1</WeeksInterval></ScheduleByWeek></CalendarTrigger>")
    arguments = subprocess.list2cmdline(["-m", "app.scheduled", str(project.root), plan["id"]])
    return ('<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            f"<RegistrationInfo><Description>{escape(tr('Xtudio zamanlanmış koşu: {}', plan['name']))}</Description></RegistrationInfo>"
            f"<Triggers>{trigger}</Triggers>"
            '<Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>'
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>"
            f"<Enabled>true</Enabled><WakeToRun>{str(bool(plan.get('wake'))).lower()}</WakeToRun>"
            "<ExecutionTimeLimit>PT12H</ExecutionTimeLimit></Settings>"
            f'<Actions Context="Author"><Exec><Command>{escape(str(program()))}</Command><Arguments>{escape(arguments)}</Arguments>'
            f"<WorkingDirectory>{escape(str(ROOT))}</WorkingDirectory></Exec></Actions></Task>")


@lru_cache(maxsize=1)
def can_wake():
    try:
        code, said = command("/q", "SCHEME_CURRENT", "SUB_SLEEP", "RTCWAKE", tool="powercfg")
    except (OSError, ValueError, subprocess.SubprocessError):
        return True
    current = re.findall(r"0x([0-9a-fA-F]{8})", said)[-2:]
    return bool(code or len(current) < 2 or int(current[0], 16))


def command(*arguments, tool="schtasks"):
    if sys.platform != "win32":
        raise ValueError(tr("Bu seçenek yalnızca Windows’ta çalışır."))
    try:
        done = subprocess.run([tool, *arguments], capture_output=True, encoding="oem", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW, timeout=PATIENCE)
    except subprocess.TimeoutExpired:
        raise ValueError(tr("Windows zamanlayıcısı {} saniyede yanıt vermedi. Biraz sonra yeniden dene.", PATIENCE)) from None
    return done.returncode, (done.stderr or done.stdout).strip()


def register(project, plan):
    with tempfile.TemporaryDirectory(prefix="xtudio-task-") as folder:
        path = Path(folder) / "task.xml"
        path.write_text(document(project, plan), encoding="utf-16")
        code, said = command("/Create", "/TN", task_name(plan), "/XML", str(path), "/F")
    if code:
        raise ValueError(tr("Windows bu zamanlamayı kabul etmedi: {}", said))


def unregister(plan):
    if command("/Query", "/TN", task_name(plan))[0] == 0:
        code, said = command("/Delete", "/TN", task_name(plan), "/F")
        if code:
            raise ValueError(tr("Windows’taki zamanlama silinemedi: {}", said))
