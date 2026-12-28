import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zlib
from pathlib import Path
from urllib.parse import urlsplit

from app.bootstrap import ROOT, application_python
from app.browser.browser_targets import browsers, executable, user_folder, version
from app.language import tr
from .errors import ComputerError

PORT_FILE, STATE_FILE = "DevToolsActivePort", "state.json"
START_LIMIT, WAKE_LIMIT, ALLOW_LIMIT = 25, 15, 90
OWNER, LINK_VERSION = "RPA_STUDIO_OWNER", 144
QUIET = ("--no-first-run", "--no-default-browser-check", "--hide-crash-restore-bubble", "--disable-search-engine-choice-screen", "--disable-sync",
         "--disable-default-apps", "--disable-component-update", "--propagate-iph-for-testing", "--noerrdialogs", "--disable-infobars", "--disable-prompt-on-repost",
         "--disable-save-password-bubble", "--disable-session-crashed-bubble")
UNWANTED = ("BackForwardCache", "CalculateNativeWinOcclusion", "Translate", "MediaRouter", "DialMediaRouteProvider", "OptimizationHints", "AutofillServerCommunication",
            "SigninInterceptBubbleV2", "DiceWebSigninInterceptBubble", "PrivacySandboxSettings4", "GlobalMediaControls", "DestroyProfileOnBrowserClose", "PasswordManagerOnboarding", "LensOverlay", "HttpsUpgrades", "HttpsFirstBalancedModeAutoEnable", "AimEnabled", "ChromeWhatsNewUI", "SideSearch",
            "PasswordLeakDetection", "ReadAnythingSidePanel", "msForceBrowserSignIn", "msImplicitSignin", "msEdgeWelcomePage", "msShoppingTrigger",
            "msEdgeShoppingUI", "msEdgeSidebarV2", "msHubApps", "msEdgeTranslate", "msEdgeMouseGestureDefaultEnabled", "msEdgeSplitScreenFRE")
ARGUMENTS = (*QUIET, "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
             f"--disable-features={','.join(UNWANTED)}")


VERSION = str(zlib.crc32(" ".join(ARGUMENTS).encode("ascii")))


def allow_page(channel):
    return f"{'edge' if channel.startswith('msedge') else 'chrome'}://inspect/#remote-debugging"


def too_old(channel):
    found = version(channel)
    return tr("{} sürümün {}. Açık tarayıcında çalışmak için en az {} gerekir. Tarayıcını güncelle veya Ayarlar, Tarayıcı bölümünden “{}” seçeneğini kullan.",
              dict(browsers()).get(channel, channel), found, LINK_VERSION, tr("Xtudio’nun açtığı pencerede")) if 0 < found < LINK_VERSION else ""


def not_allowed(channel):
    if old := too_old(channel):
        return old
    return tr("{} tarayıcına bağlanılamadı. O tarayıcıda {} sayfasını açıp uzaktan hata ayıklamaya izin ver, sonra yeniden dene.",
              dict(browsers()).get(channel, channel), allow_page(channel))


def hush(endpoint):
    if sys.platform != "win32":
        return None
    return subprocess.Popen([application_python(), "-m", "automation.hush", str(urlsplit(endpoint).port)], cwd=str(ROOT), stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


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


def alive(process):
    if sys.platform != "win32":
        try:
            os.kill(process, 0)
        except OSError:
            return False
        return True
    import ctypes

    kernel, code = ctypes.WinDLL("kernel32"), ctypes.c_ulong()
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, process))
    if not handle:
        return False
    kernel.GetExitCodeProcess(handle, ctypes.byref(code))
    kernel.CloseHandle(handle)
    return code.value == 259


def end(process):
    if sys.platform != "win32":
        try:
            os.kill(process, 9)
        except OSError:
            pass
        return
    import ctypes

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    if handle := kernel.OpenProcess(1, False, process):
        kernel.TerminateProcess(ctypes.c_void_p(handle), 1)
        kernel.CloseHandle(ctypes.c_void_p(handle))


def allowed(channel):
    folder = user_folder(channel)
    try:
        state = json.loads((folder / "Local State").read_text(encoding="utf-8"))
        return bool(state["devtools"]["remote_debugging"]["user-enabled"])
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        return False


def reachable(endpoint):
    try:
        with socket.create_connection(("127.0.0.1", urlsplit(endpoint).port), timeout=.6):
            return True
    except (OSError, ValueError):
        return False


def link_folder(open_folder, channel):
    return (Path(open_folder).parent if open_folder else Path(tempfile.gettempdir()) / "xtudio") / "link" / channel


def tab_file(open_folder, channel):
    return link_folder(open_folder, channel) / "tab.txt"


def linked(folder, address):
    state = read_file(folder)
    return state["endpoint"] if state.get("address") == address and state.get("endpoint") and reachable(state["endpoint"]) else ""


def user_endpoint(channel, open_folder, checkpoint=lambda: None):
    address = open_address(channel)
    if not address and allowed(channel):
        start([str(executable(channel))])
        address = wait_for(lambda: open_address(channel), WAKE_LIMIT, checkpoint)
    if not address:
        raise ComputerError(not_allowed(channel))
    folder = link_folder(open_folder, channel)
    if endpoint := linked(folder, address):
        return endpoint
    (folder / STATE_FILE).unlink(missing_ok=True)
    start([application_python(), "-m", "automation.relay", str(folder), address, os.environ.get(OWNER) or "0"], cwd=str(ROOT))
    if endpoint := wait_for(lambda: linked(folder, address) or read_file(folder).get("refused"), ALLOW_LIMIT, checkpoint):
        if endpoint.startswith("ws:"):
            return endpoint
    raise ComputerError(tr("Tarayıcın bağlantıya izin vermedi. Tarayıcıda çıkan soruda izin ver’e basıp yeniden dene."))


def wait_for(probe, limit, checkpoint=lambda: None):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        checkpoint()
        if found := probe():
            return found
        time.sleep(.05)
    return ""


def read_file(folder):
    try:
        state = json.loads((Path(folder) / STATE_FILE).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def read_state(folder):
    state = read_file(folder)
    return state if state.get("profile") else {}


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
        raise ComputerError("Chromium distribution is not found at the usual place.")
    profile = Path(profile)
    profile.mkdir(parents=True, exist_ok=True)
    if endpoint := address(profile):
        return endpoint
    (profile / PORT_FILE).unlink(missing_ok=True)
    command = [str(program), f"--user-data-dir={profile}", "--remote-debugging-port=0", *ARGUMENTS, *arguments, "about:blank"]
    start(command)
    if endpoint := wait_for(lambda: address(profile), START_LIMIT):
        return endpoint
    raise ComputerError(tr("Tarayıcı açıldı ama ona bağlanılamadı. Açık tarayıcı pencerelerini kapatıp yeniden dene."))


def start(command, **options):
    options.update(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if sys.platform == "win32":
        detached = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(command, creationflags=detached | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
        except OSError:
            subprocess.Popen(command, creationflags=detached, **options)
    else:
        subprocess.Popen(command, start_new_session=True, **options)
