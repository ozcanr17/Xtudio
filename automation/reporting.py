import base64
import csv
import html
import io
import json
import math
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from app.language import language, tr
from automation.errors import difference
from app.projects.project import write_json, write_text
from .diagnosis import flattened, heading, origin
from .labels import status_label
from .messages import describe

FAILURES = {"FAIL", "ERROR", "BLOCKED"}
STEP_ORDER = ("PASS", "FAIL", "ERROR", "BLOCKED", "CANCELLED", "SKIP", "NOT_RUN")
SHORT = 140
FORMATS = (".html", ".csv", ".xml")
DRAFT, MOST_STEPS, LAST_STEPS, ABANDONED = ".unfinished", 5000, 1000, 86400
FORBIDDEN = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
STYLE = """
:root{color-scheme:light dark;--bg:#f5f6fa;--card:#fff;--line:#e2e5ee;--text:#232734;--muted:#646c80;--good:#1f7a55;--good-bg:#dcf3e8;--bad:#b13f28;--bad-bg:#fbe4de;--rest-bg:#e9ecf3}
@media(prefers-color-scheme:dark){:root{--bg:#20232d;--card:#282c38;--line:#373c4b;--text:#e8ebf2;--muted:#b4bccc;--good:#96d9b6;--good-bg:#28443b;--bad:#f4a592;--bad-bg:#4a3136;--rest-bg:#333846}}
*{box-sizing:border-box}body{font:15px/1.5 Roboto,"Segoe UI",system-ui,sans-serif;margin:0;background:var(--bg);color:var(--text)}
main{max-width:1080px;margin:auto;padding:32px 20px 60px}h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:0}
.muted{color:var(--muted);margin:0}.card{background:var(--card);border:1px solid var(--line);border-radius:12px;margin-top:18px;overflow:hidden}
.head{display:flex;gap:12px;align-items:center;justify-content:space-between;padding:14px 18px}.facts{display:flex;gap:26px;flex-wrap:wrap;padding:14px 18px}
.facts b{display:block;font-size:20px}.badge{border-radius:20px;padding:3px 12px;font-size:13px;white-space:nowrap;background:var(--rest-bg)}
.PASS{color:var(--good);background:var(--good-bg)}.FAIL,.ERROR,.BLOCKED{color:var(--bad);background:var(--bad-bg)}
table{border-collapse:collapse;width:100%}td,th{text-align:left;vertical-align:top;border-top:1px solid var(--line);padding:9px 18px;overflow-wrap:anywhere}
th{color:var(--muted);font-weight:500;font-size:13px}td:first-child{color:var(--muted);width:56px}.note{color:var(--bad);margin:4px 0 0}video{max-width:100%;max-height:420px;border-radius:6px;border:1px solid var(--line)}img{max-width:220px;max-height:130px;border-radius:6px;border:1px solid var(--line)}
"""


def clean(value):
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, dict):
        return {clean(str(key)): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value) or value is not None and not isinstance(value, (bool, int, float)):
        return str(value)
    return value


def printable(text):
    return FORBIDDEN.sub("\ufffd", str(text))


def thinned(steps):
    if len(steps) <= MOST_STEPS:
        return list(steps)
    head, tail = MOST_STEPS - LAST_STEPS, len(steps) - LAST_STEPS
    kept = [step for index, step in enumerate(steps) if index < head or index >= tail or step["status"] not in {"PASS", "SKIP"}]
    gone = len(steps) - len(kept)
    place = next((index for index, step in enumerate(kept) if index >= head), len(kept))
    return [*kept[:place], {"id": None, "index": None, "description": tr("Başarılı {} adım kısaltıldı.", gone), "action": "comment", "status": "SKIP", "duration": 0, "retries": []}, *kept[place:]]


def draft_path(directory, identifier):
    return Path(directory) / f"{identifier}{DRAFT}"


def save_draft(directory, report):
    write_text(draft_path(directory, report["id"]), json.dumps({"process": os.getpid(), "report": clean(report)}, ensure_ascii=False))


def recover(directory, identifier):
    place = draft_path(directory, identifier)
    try:
        report = json.loads(place.read_text(encoding="utf-8"))["report"]
        return save_report(directory, {**report, "id": identifier, "cut": True})
    except OSError:
        return None
    except (ValueError, KeyError, TypeError):
        place.unlink(missing_ok=True)
        return None


def left_over(directory):
    from .browser_host import alive

    for place in Path(directory).glob(f"*{DRAFT}"):
        try:
            process = json.loads(place.read_text(encoding="utf-8")).get("process")
        except (OSError, ValueError, AttributeError):
            process = None
        if not isinstance(process, int) or time.time() - place.stat().st_mtime > ABANDONED or not alive(process):
            yield place.stem


def recover_all(directory):
    return [location for identifier in list(left_over(directory)) if (location := recover(directory, identifier))]


def save_report(directory, report):
    directory, report = Path(directory), clean(report)
    prefix = directory / report["id"]
    write_json(prefix.with_suffix(".json"), report)
    for suffix, write in ((".csv", as_csv), (".xml", as_xml), (".html", lambda content: page(content, directory))):
        try:
            write_text(prefix.with_suffix(suffix), write(report))
        except Exception as exc:
            print(f"{prefix.name}{suffix}: {exc}", file=sys.stderr)
    draft_path(directory, report["id"]).unlink(missing_ok=True)
    return prefix.with_suffix(".json")


def as_csv(report):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["case_id", "case", "status", "seconds", "environment", "message"])
    writer.writerows([case["case_id"], case["name"], case["status"], case["duration"], report["environment"], case.get("message", "")] for case in report["cases"])
    return "\ufeff" + output.getvalue()


def as_xml(report):
    xml = ET.Element("testsuite", name=printable(report.get("suite") or report["project"]))
    counts = {"failures": 0, "errors": 0, "skipped": 0}
    for case in report["cases"]:
        status = case["status"]
        node = ET.SubElement(xml, "testcase", name=printable(case["name"]), classname=printable(case["case_id"]),
                             time=str(case["duration"]))
        if status == "FAIL":
            counts["failures"] += 1
            ET.SubElement(node, "failure", message=printable(case.get("message", "Assertion failed")))
        elif status in {"ERROR", "BLOCKED"}:
            counts["errors"] += 1
            ET.SubElement(node, "error", message=printable(case.get("message", status)))
        elif status in {"SKIP", "CANCELLED"}:
            counts["skipped"] += 1
            ET.SubElement(node, "skipped", message=status)
        if case.get("steps"):
            ET.SubElement(node, "system-out").text = "\n".join(
                printable(f"{step['status']} {step['description']}") for step in all_steps(case))
    xml.set("tests", str(len(report["cases"])))
    xml.set("time", str(report["duration"]))
    for key, count in counts.items():
        xml.set(key, str(count))
    return ET.tostring(xml, encoding="unicode", xml_declaration=True)


def all_steps(case):
    return [*flattened(case.get("steps", [])), *case.get("remaining", [])]


def waits_look(step):
    return step.get("status") == "PASS" and bool(step.get("ask")) and (step.get("opinion") or {}).get("fine") is None


def looks(report):
    steps = [step for case in report["cases"] for step in all_steps(case)]
    return sum(map(waits_look, steps)), sum((step.get("opinion") or {}).get("fine") is False for step in steps)


def tally(steps):
    counts = Counter(step["status"] for step in steps if not step.get("inner"))
    return ", ".join(f"{counts[status]} {status_label(status).lower()}" for status in STEP_ORDER if counts[status])


def stability(report):
    cases, troubles = report["cases"], {}
    for case in cases:
        if broken := next((step for step in flattened(case.get("steps") or []) if step["status"] in FAILURES and "inside" not in step), None):
            key = broken.get("id") or broken.get("index")
            troubles.setdefault(key, {"index": broken.get("index"), "description": broken["description"], "count": 0, "step": broken})["count"] += 1
    passed = sum(case["status"] == "PASS" for case in cases)
    helped = sum(case["status"] == "PASS" and bool(case.get("tried") or any(step.get("retries") for step in case.get("steps") or [])) for case in cases)
    return {"total": len(cases), "passed": passed, "helped": helped, "troubles": sorted(troubles.values(), key=lambda item: -item["count"])}


def stability_text(found):
    return tr("{} denemeden {} tanesi geçti.", found["total"], found["passed"])


def escape(value):
    return html.escape(str(value if value is not None else ""))


def picture(report, directory, relative, embed, alt=""):
    image = Path(report["root"]) / relative
    if embed:
        try:
            source = "data:image/png;base64," + base64.b64encode(image.read_bytes()).decode("ascii")
        except OSError:
            return ""
        return f'<img alt="{escape(alt)}" src="{source}">'
    try:
        source = quote(Path(os.path.relpath(image, directory)).as_posix())
    except ValueError:
        source = image.as_uri()
    return f'<a href="{escape(source)}"><img alt="{escape(alt or tr("Ekran görüntüsü"))}" loading="lazy" src="{escape(source)}"></a>'


def step_title(index, count):
    return tr("Adım {} / {}", index, count) if count else tr("Adım {}", index)


def lasted(seconds):
    text = f"{round(float(seconds or 0), 1):g}"
    return text.replace(".", ",") if language() == "tr" else text


def troubles(case):
    shown = [step for step in all_steps(case) if step.get("at") is not None and step["status"] != "SKIP"]
    return [(step["at"], min((later["at"] for later in shown if later["at"] > step["at"]), default=math.inf), told_short(step)) for step in shown if step["status"] in FAILURES]


def told_short(step):
    text = difference(step.get("expected"), step.get("actual")) if step["status"] == "FAIL" and "actual" in step and not step.get("message") else describe(step.get("message") or "").cause
    text, names = " ".join(str(text or "").split()).removesuffix("."), [item["name"] for item in step.get("wanted") or ()]
    text = text if len(text) <= SHORT else text[:SHORT - 1].rstrip() + "…"
    return text if any(name in text for name in names) else " · ".join(filter(None, (*(f"“{name}”" for name in names), text)))


def chapters(case):
    steps = [step for step in all_steps(case) if step.get("index")]
    count = case.get("size") or max((int(str(step["index"]).split(".")[0]) for step in steps), default=0)
    return [(step["at"], step_title(step["index"], count) + f"  ·  {step['description']}  ·  " + tr("{} sn", lasted(step.get("duration"))),
             step["status"] in FAILURES, step.get("until", step["at"] + (step.get("duration") or 0))) for step in steps if step.get("at") is not None and step["status"] != "SKIP"]


def film(report, directory, case, films=""):
    place = Path(report["root"]) / case["video"]
    if not place.is_file():
        return ""
    try:
        source = films and films + "/" + quote(place.name) or quote(Path(os.path.relpath(place, directory)).as_posix())
    except ValueError:
        source = place.as_uri()
    return f'<p class="facts"><video controls preload="metadata" src="{escape(source)}" title="{escape(tr("Ekran videosu"))}"></video></p>'


def badge(status):
    return f'<span class="badge {escape(status)}">{escape(status_label(status))}</span>'


def step_row(report, directory, step, embed):
    note = escape(step.get("message"))
    if not note and step["status"] == "FAIL":
        note = escape(difference(step.get("expected"), step.get("actual")))
    shot = picture(report, directory, step["screenshot"], embed) if step.get("screenshot") else ""
    for item in step.get("wanted") or ():
        seen = picture(report, directory, item["picture"], embed, item["name"]) if item.get("picture") else ""
        shot += f'<p class="muted">{escape(tr("Aranan"))}: {escape(item["name"])}</p>{seen}'
    verdict = step.get("diagnosis")
    note = f'<p class="note">{note}</p>' if note else ""
    said, fine = (step.get("opinion") or {}).get("text"), (step.get("opinion") or {}).get("fine")
    note += f'<p class="muted">{escape(tr("Soru: {}", step["ask"]))}</p>' if step.get("ask") else ""
    note += f'<p class="{"note" if fine is False else "muted"}"><b>{escape(tr("Yorum") if fine is None else tr("Uygun") if fine else tr("Sorunlu"))}</b> {escape(said)}</p>' if said or fine is not None else ""
    if verdict:
        note += f'<p class="muted"><b>{escape(heading(verdict))}</b>. {escape(verdict["text"])}<br>{escape(tr("Kaynağı: {}", origin(verdict)))}</p>'
        note += f'<p class="muted"><b>{escape(tr("Nasıl düzeltirim?"))}</b> {escape(" ".join(verdict["advice"]))}</p>' if verdict.get("advice") else ""
    return (f'<tr><td>{escape(step.get("index"))}</td><td>{escape(step["description"])}{note}</td><td>{badge(step["status"])}</td>'
            f'<td>{lasted(step.get("duration"))}</td><td>{shot}</td></tr>')


NOTHING_CHECKED = tr("Geçti ama hiçbir şey kontrol edilmedi. Teste bir kontrol adımı ekle.")


def page(report, directory, embed=False, films=""):
    cases = []
    for case in report["cases"]:
        rows = "".join(step_row(report, directory, step, embed) for step in all_steps(case))
        message = f'<p class="facts note">{escape(case["message"])}</p>' if case.get("message") and not rows else ""
        message += f'<p class="facts note">{escape(NOTHING_CHECKED)}</p>' if case.get("unchecked") else ""
        message += film(report, directory, case, films) if case.get("video") and (films or not embed) else ""
        cases.append(f'<section class="card"><div class="head"><div><h2>{escape(case["name"])}</h2><p class="muted">{escape(tally(all_steps(case)))}</p></div>{badge(case["status"])}</div>{message}<table><thead><tr>'
                     + "".join(f"<th>{escape(name)}</th>" for name in (tr("Sıra"), tr("Adım"), tr("Sonuç"), tr("Süre (sn)"), tr("Görüntü")))
                     + f"</tr></thead><tbody>{rows}</tbody></table></section>")
    failed = sum(case["status"] in FAILURES for case in report["cases"])
    facts = ((tr("Test"), len(report["cases"])), (tr("Başarısız"), failed), (tr("Süre (sn)"), lasted(report["duration"])), (tr("Ortam"), report["environment"]))
    return f"""<!doctype html>
<html lang="{language()}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{escape(report["project"])} · {escape(tr("Test raporu"))}</title>
<style>{STYLE}</style>
<main><div class="head" style="padding:0"><div><h1>{escape(report.get("suite") or report["project"])}</h1>
<p class="muted">{escape(report["project"])} · {escape(moment(report["started"]))}</p></div>{badge(report["status"])}</div>
<div class="card facts">{"".join(f"<div><b>{escape(value)}</b><span class=muted>{escape(name)}</span></div>" for name, value in facts)}</div>
{"".join(cases)}</main>
</html>
"""


def moment(text):
    return datetime.fromisoformat(text).astimezone().strftime("%d.%m.%Y %H:%M")
