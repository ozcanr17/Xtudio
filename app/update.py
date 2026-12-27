import argparse
import contextlib
import ctypes
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.identity import LAUNCHER, NAME, PLACES, VERSION
from app.language import VARIABLE, tr
from app.projects.project import archive, read_json, write_json

MANIFEST, JOURNAL, STAGE, OLD, FORMER, RESCUED = "paket.json", "guncelleme.json", ".yeni", ".eski", "onceki-surum", "kurtarilan-dosyalar"
RECORD = "surum.json"
PARTS = ("runtime/python", "runtime/tesseract", "runtime/chromium", "dependencies")
MADE, CODE = {"__pycache__"}, ("app", "automation", "scripts")
KEY, SETTINGS = rf"Software\{NAME}\{NAME}", rf"HKCU\Software\{NAME}"
SEEN = r"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"
STARTS = "from app.bootstrap import prepare; prepare(); import app.ui.shell.studio, automation.runner, automation.web"
TRIES, MARGIN = 40, 200 << 20


class Refused(Exception):
    pass


def wide(path):
    text = str(path)
    return Path(text if text.startswith("\\\\") else "\\\\?\\" + text)


def plain(path):
    return str(path).removeprefix("\\\\?\\")


def files_of(folder, made=frozenset(MADE)):
    for place, folders, names in os.walk(folder):
        folders[:] = sorted(name for name in folders if name not in made)
        for name in sorted(names):
            path = Path(place, name)
            yield path.relative_to(folder).as_posix(), path


def digest(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()


def inside(root, name):
    item = root / name
    return ((f"{name}/{relative}", path) for relative, path in files_of(item)) if item.is_dir() else ((name, item),) if item.is_file() else ()


def parts_of(root, part):
    return ((relative, path) for relative, path in files_of(root / part, MADE | {"gen"}))


def describe(root):
    names = sorted(item.name for item in root.iterdir() if item.name not in {"runtime", "dependencies", "projects", "logs", MANIFEST})
    needs = {part: {relative: path.stat().st_size for relative, path in parts_of(root, part)} for part in PARTS}
    return {"name": NAME, "version": VERSION, "program": {key: digest(path) for name in names for key, path in inside(root, name)}, "needs": needs, "parts": list(PARTS)}


def manifest_of(root):
    try:
        found = read_json(root / MANIFEST)
        return found if isinstance(found.get("program"), dict) and isinstance(found.get("needs"), dict) else {}
    except (ValueError, AttributeError):
        return {}


def version_of(root):
    try:
        found = re.search(r'^VERSION\s*=\s*"([^"]+)"', (root / "app/identity.py").read_text(encoding="utf-8"), re.M)
    except OSError:
        found = None
    return found[1] if found else tr("eski")


def order_of(version):
    return tuple(map(int, re.findall(r"\d+", version)))


def installed(root):
    return not (root / ".git").exists() and ((root / JOURNAL).is_file() or (root / "main.py").is_file() and (root / "app").is_dir() and (root / "automation").is_dir())


def same_size(folder, listed):
    def right(relative, size):
        try:
            return (folder / relative).stat().st_size == size
        except OSError:
            return False
    return all(right(relative, size) for relative, size in listed.items())


def whole(root, manifest, parts):
    return all((root / relative).is_file() and digest(root / relative) == value for relative, value in manifest["program"].items()) and all(
        same_size(root / part, manifest["needs"][part]) for part in parts)


def tops(manifest):
    return sorted({relative.partition("/")[0] for relative in manifest.get("program", ())} | {MANIFEST})


def recorded(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            found = winreg.QueryValueEx(key, name)[0]
    except OSError:
        return []
    return [found] if isinstance(found, str) else list(found) if isinstance(found, (list, tuple)) else []


def executed():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SEEN) as key:
            names = [winreg.EnumValue(key, index)[0] for index in range(winreg.QueryInfoKey(key)[1])]
    except OSError:
        return []
    return [found[1] for name in names if (found := re.match(rf"(.+)\\{re.escape(LAUNCHER)}\.", name, re.I))]


def linked():
    home, roaming = Path.home(), Path(os.environ.get("APPDATA") or Path.home())
    places = [home / "Desktop", *home.glob("OneDrive*/Desktop"), *home.glob("OneDrive*/Masa*"), Path(os.environ.get("PUBLIC") or home) / "Desktop",
              roaming / "Microsoft/Windows/Start Menu/Programs", roaming / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"]
    for place in places:
        for link in place.glob(f"*{NAME}*.lnk"):
            try:
                data = link.read_bytes()
            except OSError:
                continue
            for text in (data.decode("utf-16-le", "ignore"), data[1:].decode("utf-16-le", "ignore"), data.decode("mbcs", "ignore")):
                yield from (found[1] for found in re.finditer(rf"([A-Za-z]:\\[^\0\"<>|?*]*?)\\(?:{re.escape(LAUNCHER)}|main\.py|start\.bat)", text))


def programs():
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = wintypes.HANDLE
    numbers, used = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    ctypes.windll.psapi.EnumProcesses(numbers, ctypes.sizeof(numbers), ctypes.byref(used))
    for number in numbers[:used.value // ctypes.sizeof(wintypes.DWORD)]:
        if handle := kernel.OpenProcess(0x1000, False, number):
            text, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
            if kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, text, ctypes.byref(size)):
                yield number, Path(text.value)
            kernel.CloseHandle(wintypes.HANDLE(handle))


def busy(root):
    home = str(Path(plain(root)).resolve()).casefold() + "\\"
    return sorted({path.name for number, path in programs() if number != os.getpid() and str(path).casefold().startswith(home)})


def running():
    return [str(path.parents[2 if path.name.casefold().startswith("python") else 0]) for _, path in programs()
            if path.name.casefold() == LAUNCHER.casefold() or path.name.casefold() == "pythonw.exe" and len(path.parents) > 2]


def candidates(besides):
    found = []
    for text in (*recorded(PLACES), *running(), *linked(), *executed()):
        try:
            root = Path(text).resolve()
            if root != besides and root.name != FORMER and root not in found and installed(root) and ((root / LAUNCHER).is_file() or (root / JOURNAL).is_file()):
                found.append(root)
        except OSError:
            continue
    return found


def say(text=""):
    print(text, flush=True)


def answered(text):
    try:
        return input(text + " ").strip().strip('"').strip()
    except EOFError as exc:
        raise Refused(tr("Yanıt alınamadı, hiçbir şey değiştirilmedi.")) from exc


def agreed(text):
    return answered(text).casefold() in {"e", "evet", "y", "yes"}


def patient(act):
    for attempt in range(TRIES):
        try:
            return act()
        except PermissionError:
            if attempt == TRIES - 1:
                raise
            time.sleep(.25)


def shift(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    patient(lambda: os.rename(source, target))


def unlocked(act, path, problem):
    os.chmod(path, 0o700)
    act(path)


def erase(path):
    if path.is_dir():
        patient(lambda: shutil.rmtree(path, onexc=unlocked))


def restore(root, items):
    for item in reversed(items):
        if (root / OLD / item).exists():
            if (root / item).exists():
                shift(root / item, root / STAGE / item)
            shift(root / OLD / item, root / item)


def settle(root):
    journal = root / JOURNAL
    if not journal.is_file():
        if (root / STAGE / RECORD).is_file() and not (root / FORMER).exists():
            shift(root / STAGE, root / FORMER)
        return False
    state = read_json(journal)
    if state["done"]:
        keep_former(root, state)
        return False
    restore(root, state["items"])
    for item in state["fresh"]:
        if (root / item).exists():
            shift(root / item, root / STAGE / item)
    if state["back"] and (root / STAGE).is_dir():
        shift(root / STAGE, root / FORMER)
    for name in (OLD, STAGE):
        erase(root / name)
    journal.unlink()
    return True


def keep_former(root, state):
    if (root / OLD).is_dir():
        write_json(root / OLD / RECORD, {"version": state["from"], "items": state["items"]})
        erase(root / FORMER)
        shift(root / OLD, root / FORMER)
    erase(root / STAGE)
    (root / JOURNAL).unlink()


def works(root):
    done = subprocess.run([plain(root / "runtime/python/python.exe"), "-c", STARTS], cwd=plain(root), capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=300)
    return "" if done.returncode == 0 else done.stderr.strip()[-600:] or str(done.returncode)


def exchange(root, items, former, back=False):
    state = {"from": former, "items": items, "fresh": [item for item in items if not (root / item).exists()], "back": back, "done": False}
    write_json(root / JOURNAL, state)
    try:
        for item in items:
            if (root / item).exists():
                shift(root / item, root / OLD / item)
            if (root / STAGE / item).exists():
                shift(root / STAGE / item, root / item)
        if problem := works(root):
            raise Refused(tr("Yeni sürüm bu bilgisayarda açılamadı: {}", problem))
    except (Exception, KeyboardInterrupt) as exc:
        settle(root)
        raise Refused(tr("Değişiklik geri alındı, eski sürüm olduğu gibi duruyor. Neden: {}", exc)) from exc
    write_json(root / JOURNAL, {**state, "done": True})
    with contextlib.suppress(OSError):
        keep_former(root, state)


def strangers(root, names, parts):
    former = manifest_of(root)
    for name in names:
        for key, path in inside(root, name) if name != MANIFEST else ():
            if not former or digest(path) != former["program"].get(key):
                yield key, path, bool(former) and key in former["program"]
    for part in parts if former else ():
        for relative, path in parts_of(root, part):
            if relative not in former["needs"].get(part, {}):
                yield f"{part}/{relative}", path, True


def belongs(root, key):
    folders = [root.joinpath(*key.split("/")[:depth]) for depth in range(1, key.count("/") + 1)]
    return "/" in key and key.partition("/")[0] not in CODE or any((folder / "project.json").is_file() for folder in folders)


def keep(root, manifest, names, parts, stamp):
    known, rescued = manifest_of(root), 0
    for key, path, changed in strangers(root, names, parts):
        if not known and key in manifest["program"]:
            continue
        stays = not changed and key not in manifest["program"] and belongs(root, key)
        target = (root / STAGE if stays else root / RESCUED / stamp) / key
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            os.chmod(target, 0o700)
        shutil.copyfile(path, target)
        rescued += not stays
    if rescued:
        say(tr("Program klasöründe pakete ait olmayan veya değiştirilmiş {} dosya bulundu. Kopyaları: {}", rescued, plain(root / RESCUED / stamp)))


def safe(root, version, stamp):
    shelf = wide(Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / NAME / "yedek")
    place = next(place for index in range(1, 1000) if not (place := shelf / f"{stamp}-{version}{f'-{index}' * (index > 1)}").exists())
    place.mkdir(parents=True)
    subprocess.run(["reg", "export", SETTINGS, plain(place / "ayarlar.reg"), "/y"], capture_output=True, stdin=subprocess.DEVNULL)
    for source in (Path(os.environ.get("APPDATA") or "") / NAME / NAME / "draft.json", place.parents[1] / "passwords.json"):
        if source.is_file():
            shutil.copyfile(source, place / source.name)
    roots, missed, used = [*map(Path, recorded("recent")), *(root / "projects").glob("*"), *(place.parents[1] / "projects").glob("*")], [], set()
    for project in dict.fromkeys(Path(plain(path)) for path in roots):
        name, index = project.name, 2
        try:
            if not (project / "project.json").is_file():
                continue
            while name.casefold() in used:
                name, index = f"{project.name}-{index}", index + 1
            used.add(name.casefold())
            archive(wide(project), place / f"{name}.zip")
            say(f"   {project}")
        except (OSError, ValueError) as exc:
            missed.append(f"{project}: {exc}")
    return place, missed


def carry(source, root, manifest, parts):
    for item in (*tops(manifest), *parts):
        target = root / STAGE / item
        target.parent.mkdir(parents=True, exist_ok=True)
        if (source / item).is_dir():
            shutil.copytree(source / item, target, copy_function=shutil.copyfile)
        else:
            shutil.copyfile(source / item, target)
    write_json(root / STAGE / MANIFEST, {**manifest, "installed": True})
    if not whole(root / STAGE, manifest, parts):
        raise Refused(tr("Dosyalar eksik kopyalandı. Diskte yer olduğundan emin olup yeniden dene."))


def writable(root):
    try:
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=root):
            return True
    except OSError:
        return False


def until_closed(root):
    while found := busy(root):
        answered(tr("Xtudio veya açtığı bir tarayıcı hâlâ çalışıyor ({}). İşini kaydedip kapat, sonra Enter'a bas.", ", ".join(found)))


def weight(source, manifest, parts):
    return sum((source / relative).stat().st_size for relative in manifest["program"]) + sum(sum(manifest["needs"][part].values()) for part in parts)


def ready(root):
    if not writable(root):
        raise Refused(tr("Bu klasöre yazılamıyor: {}. Kur.bat dosyasına sağ tıklayıp “Yönetici olarak çalıştır” seçeneğiyle aç.", plain(root)))
    until_closed(root)
    if settle(root):
        say(tr("Yarıda kalan eski bir güncelleme geri alındı."))


def update(source, root, manifest, fresh=False):
    ready(root)
    version, stamp = "" if fresh else version_of(root), time.strftime("%Y%m%d-%H%M%S")
    parts = [part for part, listed in manifest["needs"].items() if not same_size(root / part, listed)]
    if lacking := [part for part in parts if part not in manifest["parts"]]:
        raise Refused(tr("Bu küçük güncelleme paketi yetmiyor, şu parçalar da değişmiş: {}. Tam paketi kullan.", ", ".join(lacking)))
    size = weight(source, manifest, parts)
    if shutil.disk_usage(root).free < size + MARGIN:
        raise Refused(tr("Diskte yer yok. {} MB boşalt, sonra yeniden dene.", (size + MARGIN) >> 20))
    missed = []
    if not fresh:
        say(tr("1. Projelerin, ayarların ve parolaların yedekleniyor..."))
        place, missed = safe(root, version, stamp)
    names = sorted({*tops(manifest), *tops(manifest_of(root))})
    say(tr("2. Yeni sürüm kopyalanıyor ({} MB)...", max(1, size >> 20)))
    erase(root / STAGE)
    try:
        carry(source, root, manifest, parts)
        keep(root, manifest, names, parts, stamp)
    except (Refused, OSError):
        erase(root / STAGE)
        raise
    say(tr("3. Eski sürümle değiştiriliyor ve deneniyor..."))
    exchange(root, [*names, *parts], version)
    say()
    say(tr("Bitti. Xtudio {} hazır: {}", manifest["version"], plain(root / LAUNCHER)))
    if not fresh:
        say(tr("Yedek: {}", plain(place)))
        say(tr("Eski sürüm saklandı. Geri dönmek istersen kurulu klasördeki Kur.bat dosyasını aç."))
    for problem in missed:
        say(tr("Yedeklenemeyen proje, dosyalarına dokunulmadı: {}", problem))
    for project in (source / "projects").glob("*/project.json"):
        say(tr("Dikkat: bu paketin içinde de bir projen var. Paketi silmeden önce projeyi başka bir klasöre taşı: {}", plain(project.parent)))


def go_back(root):
    former = read_json(root / FORMER / RECORD)
    say(tr("Kurulu sürüm: {}", version_of(root)))
    say(tr("Yeri: {}", plain(root)))
    say()
    say(tr("Güncellemek için yeni paketin içindeki Kur.bat dosyasını aç, bu klasördekini değil."))
    if not agreed(tr("Bir önceki sürüme ({}) dönmek istiyor musun? Projelerin ve ayarların değişmez. [e/H]", former["version"])):
        return
    ready(root)
    say(tr("Eski sürüme dönülüyor ve deneniyor..."))
    names = [item for item in former["items"] if item not in PARTS]
    shift(root / FORMER, root / STAGE)
    try:
        keep(root, manifest_of(root / STAGE) or {"program": {}}, names, (), time.strftime("%Y%m%d-%H%M%S"))
    except OSError:
        settle(root)
        raise
    exchange(root, former["items"], version_of(root), back=True)
    say()
    say(tr("Bitti. Xtudio {} hazır: {}", version_of(root), plain(root / LAUNCHER)))


def chosen(source):
    found = candidates(source)
    if len(found) == 1:
        return found[0]
    if found:
        say(tr("Bu bilgisayarda birden çok Xtudio var:"))
        for index, root in enumerate(found, 1):
            say(f"  {index}. {root}  ({version_of(root)})")
    else:
        say(tr("Kurulu Xtudio kendiliğinden bulunamadı."))
    while True:
        text = answered(tr("Numarasını yaz veya kurulu klasörü bu pencereye sürükleyip Enter'a bas. İlk kez kuruyorsan yalnız Enter'a bas:"))
        if not text:
            return None
        root = found[int(text) - 1] if text.isdigit() and 0 < int(text) <= len(found) else Path(text)
        root = root.parent if root.is_file() else root
        if installed(root) and root.resolve() != source:
            return root.resolve()
        say(tr("Bu klasörde Xtudio yok: {}", text))


def first(source, manifest):
    usual = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Programs" / NAME
    text = answered(tr("Nereye kurulsun? Olduğu gibi bırakmak için Enter'a bas [{}]:", usual))
    root = Path(text).resolve() if text else usual
    if root.is_dir() and any(root.iterdir()):
        root = root / NAME
    if installed(root):
        return root
    if set(manifest["needs"]) - set(manifest["parts"]):
        raise Refused(tr("Bu küçük paket yalnız günceller. İlk kurulum için tam paketi kullan."))
    update(source, wide(root), manifest, fresh=True)
    subprocess.run([str(root / "runtime/python/python.exe"), str(root / "scripts/desktop_shortcut.py")], cwd=root, capture_output=True, stdin=subprocess.DEVNULL)
    say(tr("Masaüstüne kısayolu kondu."))
    return None


def start(arguments):
    if VARIABLE not in os.environ:
        os.environ[VARIABLE] = next(iter(recorded("language")), "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else "en")
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?")
    parser.add_argument("--back", action="store_true")
    parser.add_argument("--yes", action="store_true")
    options = parser.parse_args(arguments)
    say(f"{NAME} {VERSION}")
    say()
    if options.back:
        go_back(wide(Path(options.folder).resolve()))
        return 0
    manifest = manifest_of(ROOT)
    if not manifest:
        raise Refused(tr("Bu klasör bir Xtudio paketi değil."))
    if manifest.get("installed"):
        say(tr("Bu klasördeki Xtudio zaten kurulu. Güncellemek için yeni paketin içindeki Kur.bat dosyasını aç."))
        return 0
    root = Path(options.folder).resolve() if options.folder else None
    source = wide(ROOT)
    if not whole(source, manifest, manifest["parts"]):
        raise Refused(tr("Paket eksik çıkarılmış. ZIP dosyasının tamamını yeni bir klasöre çıkarıp yeniden dene."))
    root = root or chosen(ROOT) or first(source, manifest)
    if root is None:
        return 0
    if root == ROOT or not installed(root):
        raise Refused(tr("Bu klasörde Xtudio yok: {}", root))
    if (root / JOURNAL).is_file():
        ready(wide(root))
    version = version_of(root)
    say(tr("Kurulu sürüm: {}", version))
    say(tr("Yeri: {}", root))
    say(tr("Yeni sürüm: {}", manifest["version"]))
    say()
    say(tr("Projelerin, testlerin, ayarların ve kayıtlı parolaların yerinde kalır."))
    if order_of(version) > order_of(manifest["version"]) and not options.yes:
        if not agreed(tr("Kurulu sürüm bu paketten yeni. Yine de eskisini kurmak istiyor musun? [e/H]")):
            return 0
    elif not options.yes:
        answered(tr("Başlamak için Enter'a bas, vazgeçmek için pencereyi kapat."))
    update(source, wide(root), manifest)
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return start(sys.argv[1:])
    except (Refused, OSError, ValueError) as exc:
        say()
        print(exc, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
