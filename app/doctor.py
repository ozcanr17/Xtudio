"""Validate the prepared runtime and local automation capabilities."""
import ctypes
import importlib
import platform
import struct
import sys
import tempfile

from app.bootstrap import work_folder
from app.browser.browser_targets import browsers
from app.identity import VERSION
from app.projects.project import Project


def read_sample():
    from automation.screen_text import ScreenText
    reader = ScreenText()
    try:
        import cv2
        import numpy
        picture = numpy.full((90, 420, 3), 255, numpy.uint8)
        cv2.putText(picture, "Order 42", (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 3, cv2.LINE_AA)
        return " ".join(word[0] for line in reader.lines(picture) for word in line)
    except Exception as exc:
        return str(exc)
    finally:
        reader.close()


def diagnose(project=None, interactive=False):
    info = {"version": VERSION, "python": platform.python_version(), "architecture": platform.machine(),
            "platform": platform.platform(), "runtime": sys.executable,
            "dependencies": {}, "browser": {}, "display": {}, "audio": {}, "checks": {}}
    errors = []
    if sys.version_info < (3, 11) or struct.calcsize("P") != 8 or sys.platform != "win32":
        errors.append("Target requires Windows x64 and Python 3.11 or newer.")
    for name in ("PySide6.QtWidgets", "playwright.sync_api", "cv2", "numpy", "mss",
                 "pywinauto", "pycaw.pycaw"):
        try:
            module = importlib.import_module(name)
            info["dependencies"][name] = getattr(module, "__version__", "available")
        except (ImportError, OSError) as exc:
            info["dependencies"][name] = str(exc)
            errors.append(f"Cannot load {name}.")
    info["browser"]["installed"] = [key for key, _ in browsers()]
    if not browsers():
        errors.append("No Chrome, Edge or Chromium browser was found.")
    info["browser"]["compatibility"] = "Run scripts\\doctor.bat --interactive to test a local browser launch."
    info["checks"]["ocr"] = read_sample()
    if "42" not in info["checks"]["ocr"]:
        errors.append("Screen text self-test failed.")
    if sys.platform == "win32":
        user = ctypes.windll.user32
        info["display"] = {"width": user.GetSystemMetrics(78), "height": user.GetSystemMetrics(79),
                           "monitors": user.GetSystemMetrics(80), "dpi": user.GetDpiForSystem()}
        try:
            from automation.windows import Windows
            info["checks"]["uia"] = bool(Windows._desktop())
        except Exception as exc:
            info["checks"]["uia"] = str(exc)
        try:
            from automation.audio import measure
            result = measure(seconds=0.05)
            info["audio"] = {"endpoint": result["endpoint"], "sample_peak": result["peak"]}
        except Exception as exc:
            info["audio"] = {"unavailable": str(exc)}
        if interactive:
            from automation.web import Web
            web = Web(headless=True)
            try:
                channel = info["browser"]["installed"][0]
                info["browser"]["compatibility"] = f"{web.open(channel)}: {web.navigate('about:blank')}"
            except Exception as exc:
                info["browser"]["compatibility"] = str(exc)
                errors.append("Local browser self-test failed.")
            finally:
                web.close()
            try:
                from automation.vision import Vision
                vision = Vision(None)
                try:
                    frame = vision.screenshot(region=[0, 0, 32, 32])
                    info["checks"]["screen_capture"] = list(frame.shape)
                finally:
                    vision.close()
            except Exception as exc:
                info["checks"]["screen_capture"] = str(exc)
                errors.append("Screen capture self-test failed.")
    try:
        root = Project(project).root if project else work_folder("projects")
        with tempfile.NamedTemporaryFile(dir=root, prefix=".rpa-doctor-"):
            info["checks"]["project_write"] = str(root)
    except (OSError, ValueError) as exc:
        info["checks"]["project_write"] = str(exc)
        errors.append("Project folder is not writable.")
    info["errors"] = errors
    return errors, info
