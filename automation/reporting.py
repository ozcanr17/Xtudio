"""Run reports in machine-readable and offline formats."""
import csv
import html
import io
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

from app.project import write_json, write_text

FAILURES = {"FAIL", "ERROR", "BLOCKED"}


def save_report(directory, report):
    directory = Path(directory)
    prefix = directory / report["id"]
    write_json(prefix.with_suffix(".json"), report)
    csv_output = io.StringIO(newline="")
    writer = csv.writer(csv_output)
    writer.writerow(["case_id", "case", "status", "seconds", "environment", "message"])
    xml = ET.Element("testsuite", name=report.get("suite") or report["project"])
    counts = {"failures": 0, "errors": 0, "skipped": 0}
    rows = []
    escape = lambda value: html.escape(str(value if value is not None else ""))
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
                f"{step['status']} {step['description']}" for step in case["steps"])
        detail = []
        for event in case.get("steps", []):
            values = [event.get(key) for key in ("description", "status", "duration", "expected", "actual", "message")]
            screenshot = event.get("screenshot")
            link = ""
            if screenshot:
                image = Path(report["root"]) / screenshot
                try:
                    href = quote(Path(os.path.relpath(image, directory)).as_posix())
                except ValueError:
                    href = image.as_uri()
                link = f'<a href="{escape(href)}">Screenshot</a>'
            detail.append("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in values) + f"<td>{link}</td></tr>")
        rows.append(f'<h2>{escape(case["name"])} <span>{escape(status)}</span></h2>'
                    f'<p>{escape(case.get("message", ""))}</p><table><thead><tr><th>Step</th><th>Status</th>'
                    '<th>Seconds</th><th>Expected</th><th>Actual</th><th>Details</th><th>Evidence</th>'
                    '</tr></thead><tbody>' + "".join(detail) + "</tbody></table>")
    xml.set("tests", str(len(report["cases"])))
    xml.set("time", str(report["duration"]))
    for key, count in counts.items():
        xml.set(key, str(count))
    write_text(prefix.with_suffix(".xml"), ET.tostring(xml, encoding="unicode", xml_declaration=True))
    write_text(prefix.with_suffix(".csv"), csv_output.getvalue())
    page = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{escape(report["project"])} · Test report</title>
<style>
body{{font:15px system-ui;margin:2rem auto;max-width:1080px;padding:0 1rem;color:#192535;background:#f4f7fb}}
h1{{font-size:24px}}h2{{font-size:18px;margin-top:2.2rem}}
span{{color:#245c8c;font-size:13px;padding-left:0.5rem}}
table{{border-collapse:collapse;width:100%;background:white}}td,th{{text-align:left;border-bottom:1px solid #dce4ee;padding:8px;overflow-wrap:anywhere}}
th{{background:#dfe9f4}}
</style>
<h1>{escape(report["project"])} · {escape(report["status"])}</h1>
<p>{escape(report.get("suite") or "Test run")} · {escape(report["environment"])} · {report["duration"]} s · {escape(report["started"])}</p>
{"".join(rows)}
</html>
"""
    write_text(prefix.with_suffix(".html"), page)
    return prefix.with_suffix(".json")
