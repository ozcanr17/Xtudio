"""Create a portable local demonstration project."""
from pathlib import Path
import shutil

from app.bootstrap import ROOT
from app.projects.project import Project, new_step, read_json, write_text


def create_demo(root):
    project = Project.create(root, "Studio Demo")
    shutil.copytree(ROOT / "examples/demo_web_app", project.path("resources/demo"), dirs_exist_ok=True)
    records = {}
    for key, testid in (("username", "username"), ("password", "password"), ("sign_in", "sign-in"),
                        ("dashboard", "dashboard"), ("mode", "mode"), ("apply", "apply"), ("status", "status"),
                        ("camera", "camera"), ("media", "demo-audio")):
        relative = project.capture_object("web", key, {"kind": "testid", "value": testid})
        records[key] = read_json(project.path(relative))["id"]
    project.save("variables/global.json", {"operator": "operator", "fixture_pin": "demo"})
    write_text(project.path("libraries/operations.py"), """from automation import click, write

def sign_in(operator, password):
    write("web.username", operator)
    write("web.password", password)
    click("web.sign_in")
""")
    case = project.create_case("TC_001_Login")
    document = read_json(project.path(case))
    document.update(name="Oturum aç ve ayarı uygula",
                    description="Yerel web örneğinde oturum açın ve uygulama ayarını doğrulayın.",
                    tags=["web", "smoke"])
    document["steps"] = [
        new_step("web.open", params={"browser": "chrome", "offline": True}),
        new_step("web.navigate", params={"url": "project:resources/demo/index.html"}),
        new_step("library.call", "operations.sign_in", {"args": ["${operator}", "${fixture_pin}"]}),
        new_step("object.wait_visible", records["dashboard"]),
        new_step("object.select", records["mode"], {"value": "Automatic"}),
        new_step("object.click", records["apply"]),
        new_step("object.wait_visible", {"engine": "web", "locator": {"kind": "text", "value": "Active"}}),
        new_step("assert.text", records["status"], {"expected": "Active"}),
    ]
    project.save(case, document)
    suite = project.create_suite("smoke")
    suite_data = read_json(project.path(suite))
    suite_data["cases"] = [document["id"]]
    project.save(suite, suite_data)
    return project
