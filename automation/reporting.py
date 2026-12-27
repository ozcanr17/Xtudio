"""Run reports in machine-readable and offline formats."""
import base64
import csv
import html
import io
import os
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from app.language import language, tr
from automation.errors import difference
from app.projects.project import write_json, write_text
from .diagnosis import flattened, heading
from .labels import status_label

FAILURES = {"FAIL", "ERROR", "BLOCKED"}
STEP_ORDER = ("PASS", "FAIL", "ERROR", "BLOCKED", "CANCELLED", "SKIP", "NOT_RUN")
FORMATS = (".html", ".csv", ".xml")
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
th{color:var(--muted);font-weight:500;font-size:13px}td:first-child{color:var(--muted);width:56px}.note{color:var(--bad);margin:4px 0 0}img{max-width:220px;max-height:130px;border-radius:6px;border:1px solid var(--line)}
"""


def save_report(directory, report):
    directory = Path(directory)
    prefix = directory / report["id"]
    write_json(prefix.with_suffix(".json"), report)
    csv_output = io.StringIO(newline="")
    writer = csv.writer(csv_output)
    writer.writerow(["case_id", "case", "status", "seconds", "environment", "message"])
    xml = ET.Element("testsuite", name=report.get("suite") or report["project"])
    counts = {"failures": 0, "errors": 0, "skipped": 0}
    for case in report["cases"]:
        status = case["status"]
        writer.writerow([case["case_id"], case["name"], status, case["duration"], report["environment"],
                         case.get("message", "")])
        node = ET.SubElement(xml, "testcase", name=case["name"], classname=case["case_id"],
                             time=str(case["duration"]))
        if status == "FAIL":
            counts["failures"] += 1
            ET.SubElement(node, "failure", message=case.get("message", "Assertion failed"))
        elif status in {"ERROR", "BLOCKED"}:
            counts["errors"] += 1
            ET.SubElement(node, "error", message=case.get("message", status))
        elif status in {"SKIP", "CANCELLED"}:
            counts["skipped"] += 1
            ET.SubElement(node, "skipped", message=status)
        if case.get("steps"):
            ET.SubElement(node, "system-out").text = "\n".join(
                f"{step['status']} {step['description']}" for step in all_steps(case))
    xml.set("tests", str(len(report["cases"])))
    xml.set("time", str(report["duration"]))
    for key, count in counts.items():
        xml.set(key, str(count))
    write_text(prefix.with_suffix(".xml"), ET.tostring(xml, encoding="unicode", xml_declaration=True))
    write_text(prefix.with_suffix(".csv"), csv_output.getvalue())
    write_text(prefix.with_suffix(".html"), page(report, directory))
    return prefix.with_suffix(".json")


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


def picture(report, directory, relative, embed):
    image = Path(report["root"]) / relative
    if embed:
        try:
            source = "data:image/png;base64," + base64.b64encode(image.read_bytes()).decode("ascii")
        except OSError:
            return ""
        return f'<img alt="" src="{source}">'
    try:
        source = quote(Path(os.path.relpath(image, directory)).as_posix())
    except ValueError:
        source = image.as_uri()
    return f'<a href="{escape(source)}"><img alt="{escape(tr("Ekran görüntüsü"))}" loading="lazy" src="{escape(source)}"></a>'


def badge(status):
    return f'<span class="badge {escape(status)}">{escape(status_label(status))}</span>'


def step_row(report, directory, step, embed):
    note = escape(step.get("message"))
    if not note and step["status"] == "FAIL":
        note = escape(difference(step.get("expected"), step.get("actual")))
    shot = picture(report, directory, step["screenshot"], embed) if step.get("screenshot") else ""
    verdict = step.get("diagnosis")
    note = f'<p class="note">{note}</p>' if note else ""
    said, fine = (step.get("opinion") or {}).get("text"), (step.get("opinion") or {}).get("fine")
    note += f'<p class="muted">{escape(tr("Soru: {}", step["ask"]))}</p>' if step.get("ask") else ""
    note += f'<p class="{"note" if fine is False else "muted"}"><b>{escape(tr("Yorum") if fine is None else tr("Uygun") if fine else tr("Sorunlu"))}</b> {escape(said)}</p>' if said or fine is not None else ""
    note += f'<p class="muted"><b>{escape(heading(verdict))}</b>. {escape(verdict["text"])}</p>' if verdict else ""
    return (f'<tr><td>{escape(step.get("index"))}</td><td>{escape(step["description"])}{note}</td><td>{badge(step["status"])}</td>'
            f'<td>{escape(step.get("duration"))}</td><td>{shot}</td></tr>')


def page(report, directory, embed=False):
    cases = []
    for case in report["cases"]:
        rows = "".join(step_row(report, directory, step, embed) for step in all_steps(case))
        message = f'<p class="facts note">{escape(case["message"])}</p>' if case.get("message") and not rows else ""
        cases.append(f'<section class="card"><div class="head"><div><h2>{escape(case["name"])}</h2><p class="muted">{escape(tally(all_steps(case)))}</p></div>{badge(case["status"])}</div>{message}<table><thead><tr>'
                     + "".join(f"<th>{escape(name)}</th>" for name in (tr("Sıra"), tr("Adım"), tr("Sonuç"), tr("Süre (sn)"), tr("Görüntü")))
                     + f"</tr></thead><tbody>{rows}</tbody></table></section>")
    failed = sum(case["status"] in FAILURES for case in report["cases"])
    facts = ((tr("Test"), len(report["cases"])), (tr("Başarısız"), failed), (tr("Süre (sn)"), report["duration"]), (tr("Ortam"), report["environment"]))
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
