import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from app.browser.browser_targets import executable, user_folder
from app.language import tr
from .errors import AutomationError

PORT_FILE, STATE_FILE = "DevToolsActivePort", "state.json"
START_LIMIT = 25
ARGUMENTS = ("--no-first-run", "--no-default-browser-check", "--disable-popup-blocking", "--disable-background-timer-throttling",
             "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-features=CalculateNativeWinOcclusion")


def address(profile):
    try:
        port, route = (Path(profile) / PORT_FILE).read_text(encoding="ascii").split()[:2]
        with socket.create_connection(("127.0.0.1", int(port)), timeout=.6):
            return f"ws://127.0.0.1:{int(port)}{route}"
    except (OSError, ValueError):
        return ""


def open_address(channel):
    folder = user_folder(channel)
    return address(folder) if folder else ""


def read_state(folder):
    try:
        state = json.loads((Path(folder) / STATE_FILE).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) and state.get("profile") else {}
    except (OSError, ValueError):
        return {}


def write_state(folder, state):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / STATE_FILE).write_text(json.dumps(state), encoding="utf-8")


def forget(folder):
    (Path(folder) / STATE_FILE).unlink(missing_ok=True)
    clear_profiles(folder)


def clear_profiles(folder, keep=""):
    for profile in Path(folder).glob("p-*"):
        if str(profile) != str(keep) and not address(profile):
            shutil.rmtree(profile, ignore_errors=True)


def running(folder):
    state = read_state(folder)
    endpoint = address(state["profile"]) if state else ""
    return {**state, "endpoint": endpoint} if endpoint else {}


def open_pages(folder):
    state = running(folder)
    if not state:
        return []
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{urlsplit(state['endpoint']).port}/json/list", timeout=1.5) as reply:
            return [page["url"] for page in json.load(reply) if page.get("type") == "page"]
    except (OSError, ValueError, KeyError):
        return []


def fresh_profile(folder):
    return Path(folder) / f"p-{uuid.uuid4().hex[:12]}"


def launch(channel, profile, arguments=()):
    program = executable(channel)
    if program is None:
        raise AutomationError("Chromium distribution is not found at the usual place.")
    profile = Path(profile)
    profile.mkdir(parents=True, exist_ok=True)
    if endpoint := address(profile):
        return endpoint
    (profile / PORT_FILE).unlink(missing_ok=True)
    command = [str(program), f"--user-data-dir={profile}", "--remote-debugging-port=0", *ARGUMENTS, *arguments, "about:blank"]
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if sys.platform == "win32":
        detached = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(command, creationflags=detached | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
        except OSError:
            subprocess.Popen(command, creationflags=detached, **options)
    else:
        subprocess.Popen(command, start_new_session=True, **options)
    deadline = time.monotonic() + START_LIMIT
    while time.monotonic() < deadline:
        if endpoint := address(profile):
            return endpoint
        time.sleep(.05)
    raise AutomationError(tr("Tarayıcı açıldı ama ona bağlanılamadı. Açık tarayıcı pencerelerini kapatıp yeniden dene."))
