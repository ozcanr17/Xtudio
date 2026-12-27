import json
import sys
import tempfile
import time
from pathlib import Path

from app.bootstrap import prepare
prepare()

from app.projects.project import Project, new_step, read_json, write_text
from automation.reporting import all_steps
from automation.runner import Runner

HEROKU, PLAY = "https://the-internet.herokuapp.com/", "http://uitestingplayground.com/"
REST = 2


def at(kind, value, **more):
    return {"engine": "web", "locator": {"kind": kind, "value": value, **more}}


def css(value, **more):
    return at("css", value, **more)


def role(value, name):
    return at("role", value, name=name)


def do(action, target="", timeout=10, **params):
    return {**new_step(action, target, params), "timeout": timeout}


FLOWS = {
    "Onay kutuları": (HEROKU + "checkboxes", do("object.check", css("#checkboxes input:nth-of-type(1)")), do("assert.checked", css("#checkboxes input:nth-of-type(1)")), do("object.uncheck", css("#checkboxes input:nth-of-type(2)")), do("object.checked", css("#checkboxes input:nth-of-type(2)"))),
    "Açılır liste": (HEROKU + "dropdown", do("object.select", css("#dropdown"), value="Option 2"), do("assert.value", css("#dropdown"), expected="2")),
    "Sürükle ve bırak": (HEROKU + "drag_and_drop", do("object.drag", css("#column-a"), destination=css("#column-b")), do("assert.text", css("#column-a"), expected="B")),
    "Uyarı, onay ve soru kutusu": (HEROKU + "javascript_alerts", do("web.dialog", policy="accept", text="Deneme"), do("object.click", role("button", "Click for JS Alert")), do("assert.dialog", expected="I am a JS Alert"), do("object.click", role("button", "Click for JS Prompt")), do("assert.text", css("#result"), expected="You entered: Deneme"),
                                  do("web.dialog", policy="dismiss"), do("object.click", role("button", "Click for JS Confirm")), do("assert.text", css("#result"), expected="You clicked: Cancel")),
    "Tablodan okuma ve satırda tıklama": (HEROKU + "tables", do("object.row_count", css("#table1")), do("assert.table_cell", css("#table1"), row="Bach", column="Email", expected="fbach@yahoo.com"), do("assert.table_cell", css("#table1"), row="Doe", column="Due", expected="$100.00")),
    "Geç yüklenen içerik": (HEROKU + "dynamic_loading/2", do("object.click", role("button", "Start")), do("assert.text", css("#finish"), 15, expected="Hello World!")),
    "Etkinleşen ve kaybolan alan": (HEROKU + "dynamic_controls", do("object.click", role("button", "Remove")), do("object.wait_detached", css("#checkbox"), 15), do("object.click", role("button", "Enable")), do("object.write", css("#input-example input"), 15, value="İğdır"), do("assert.value", css("#input-example input"), expected="İğdır")),
    "Yeni sekme": (HEROKU + "windows", do("object.click", role("link", "Click Here")), do("web.tab", operation="switch", match="New Window"), do("assert.page_text", expected="New Window")),
    "İç içe çerçeveler": (HEROKU + "nested_frames", do("assert.text", css("#content", frames=["frame[name='frame-top']", "frame[name='frame-middle']"]), expected="MIDDLE")),
    "Üzerine gelince çıkan yazı": (HEROKU + "hovers", do("object.hover", css(".figure >> nth=0")), do("assert.visible", css(".figcaption h5 >> nth=0")), do("assert.text", css(".figcaption h5 >> nth=0"), expected="name: user1")),
    "Dosya seçme (göndermeden)": (HEROKU + "upload", do("object.upload", css("#file-upload"), value="resources/deneme.txt"), do("object.read_value", css("#file-upload"))),
    "Klavye tuşu": (HEROKU + "key_presses", do("object.press", css("#target"), value="Tab"), do("assert.text", css("#result"), expected="You entered: TAB")),
    "Gölge DOM": (HEROKU + "shadowdom", do("assert.exists", css("my-paragraph >> nth=0"))),
    "Bulunamayan sayfa": (HEROKU + "status_codes/404", do("assert.response", url=HEROKU + "status_codes/404", expected=404)),
    "Yönlendirme": (HEROKU + "redirector", do("object.click", css("#redirect")), do("assert.url_contains", expected="status_codes")),
    "Kaydırıcı": (HEROKU + "horizontal_slider", do("object.write", css("input[type=range]"), value="3.5"), do("assert.text", css("#range"), expected="3.5")),
    "Değişen kimlikli düğme": (PLAY + "dynamicid", do("object.click", role("button", "Button with Dynamic ID"))),
    "15 saniye sonra gelen yanıt": (PLAY + "ajax", do("object.click", css("#ajaxButton")), do("assert.visible", css(".bg-success"), 25)),
    "Kaydırılarak ulaşılan düğme": (PLAY + "scrollbars", do("object.click", css("#hidingButton"))),
    "Üstü örtülen alan": (PLAY + "overlapped", do("object.write", css("#name"), value="Şule"), do("assert.value", css("#name"), expected="Şule")),
    "Hareket ederken etkinleşen düğme": (PLAY + "animation", do("object.click", css("#animationButton")), do("object.click", css("#movingTarget"), 15), do("assert.text_contains", css("#opstatus"), expected="btn btn-primary")),
    "Sonradan yazılabilen alan": (PLAY + "disabledinput", do("object.click", css("#enableButton")), do("object.write", css("#inputField"), 15, value="deneme"), do("assert.value", css("#inputField"), expected="deneme")),
    "Yeri değişen tablo": (PLAY + "dynamictable", do("object.exists", css("[role=table]")), do("object.read_text", css(".bg-warning"))),
}


def main(names):
    report = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        project = Project.create(Path(folder) / "p", "Acik siteler")
        write_text(project.path("resources/deneme.txt"), "deneme")
        for index, (name, (address, *steps)) in enumerate(FLOWS.items()):
            if names and not any(part.casefold() in name.casefold() for part in names):
                continue
            case = project.create_case(f"Akis {index}")
            opening = [do("web.open", browser="chromium"), do("web.navigate", 30, url=address)]
            project.save(case, {**read_json(project.path(case)), "steps": [*opening, *steps]})
            began, result = time.monotonic(), Runner(project, headless=True).run(cases=[case])[0]["cases"][0]
            failed = next((step for step in all_steps(result) if step["status"] not in {"PASS", "SKIPPED"}), None)
            report[name] = result["status"]
            print(json.dumps([name, result["status"], round(time.monotonic() - began, 1), failed and [failed["action"], str(failed.get("message"))[:260]], str(result["steps"][-1].get("actual"))[:90]], ensure_ascii=False), flush=True)
            time.sleep(REST)
    print(json.dumps({status: list(report.values()).count(status) for status in sorted(set(report.values()))}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
