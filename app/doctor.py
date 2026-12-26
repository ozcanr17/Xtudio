"""Validate the prepared runtime and local automation capabilities."""
import ctypes
import importlib
import os
import platform
import struct
import sys
import tempfile
from pathlib import Path

from app.bootstrap import ROOT
from app.identity import VERSION
from app.projects.project import Project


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
    candidates = [
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ]
    info["browser"]["installed"] = [str(path) for path in candidates if path.is_file()]
    info["browser"]["compatibility"] = "Run scripts\\doctor.bat --interactive to test a local browser launch."
    info["checks"]["ocr"] = os.name == "nt" or bool(os.environ.get("RPA_TESSERACT"))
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
                channel = "chrome" if any("chrome.exe" in p for p in info["browser"]["installed"]) else "msedge"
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
        root = Project(project).root if project else ROOT
        with tempfile.NamedTemporaryFile(dir=root, prefix=".rpa-doctor-"):
            info["checks"]["project_write"] = str(root)
    except (OSError, ValueError) as exc:
        info["checks"]["project_write"] = str(exc)
        errors.append("Project folder is not writable.")
    info["errors"] = errors
    return errors, info
