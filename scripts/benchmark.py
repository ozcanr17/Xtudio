"""Measure local Studio, DOM and visual workloads without comparing different hardware."""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.bootstrap import prepare
prepare()

from app.projects.demo import create_demo
from app.projects.project import Project, new_step, read_json
from automation.inspection import WebInspector
from automation.runner import Runner
from automation.vision import Pattern, Vision, locate_all
from automation.web import Web


def sample(callback, count=5):
    values = []
    for _ in range(count):
        before = perf_counter()
        callback()
        values.append((perf_counter() - before) * 1000)
    return {"median_ms": round(statistics.median(values), 1), "samples": len(values)}


def calculate(with_display=False):
    import cv2
    import numpy as np
    import psutil
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest

    process = psutil.Process()
    start = perf_counter()
    from app.ui.shell.studio import Studio
    app = QApplication(["rpa-benchmark"])
    app.setApplicationName("Xtudio Benchmark")
    app.setOrganizationName("Xtudio Tests")
    studio = Studio()
    studio.show()
    app.processEvents()
    startup = (perf_counter() - start) * 1000
    def private_rss(p):
        return p.memory_info().rss / (1024 * 1024)

    process.cpu_percent()
    QTest.qWait(500)
    results = {"qt_first_paint_ms": round(startup, 1), "studio_rss_mib": round(private_rss(process), 1),
               "studio_idle_cpu_percent": process.cpu_percent()}
    scene = np.random.default_rng(800).integers(0, 255, (720, 1280, 3), np.uint8)
    template = scene[33:93, 55:125].copy()
    results["match_720p_1_scale"] = sample(lambda: locate_all(scene, template, pattern=Pattern("bench", .94)))
    results["match_720p_3_scales"] = sample(lambda: locate_all(
        scene, template, pattern=Pattern("bench", .9, (.85, 1, 1.25))))
    if with_display:
        vision = Vision(None)
        try:
            region = vision.monitors()[1]
            results["capture_monitor"] = sample(lambda: vision.screenshot(region=region))
        finally:
            vision.close()
    with TemporaryDirectory() as root:
        project = create_demo(root)
        results["project_load"] = sample(lambda: Project(root), 25)
        case = project.create_case("Benchmark")
        data = read_json(project.path(case))
        data["steps"] = [new_step("assert.equal", params={"expected": value, "actual": value})
                         for value in range(100)]
        project.save(case, data)
        results["cli_core_100_steps_with_reports"] = sample(
            lambda: Runner(project, headless=True).run(cases=[case]))
        web = Web(headless=True)
        web.open(offline=True)
        try:
            web.navigate(project.path("resources/demo/index.html").as_uri() + "#dashboard")
            inspector = WebInspector(web)
            scan = inspector.scan()
            results["scan_plus_locator_validation"] = {
                **sample(inspector.scan), "components": len(scan)}
            results["validate_single_target"] = sample(
                lambda: web.validate({"kind":"testid","value":"mode"}), 25)
            results["active_browser_process_tree_rss_mib"] = round(
                private_rss(process) + sum(private_rss(child) for child in process.children(recursive=True)
                                           if child.is_running()), 1)
        finally:
            web.close()
    studio.close()
    return results


if __name__ == "__main__":
    print(json.dumps(calculate(with_display="--display" in sys.argv), indent=2))
