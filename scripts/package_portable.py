import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.identity import ICON, LAUNCHER, NAME, VERSION
from app.projects.project import read_json, write_json
from app.update import MANIFEST, describe, tops

PARTS, PACKAGES = ROOT / "runtime", ROOT / ".dev"
PYTHON_VERSION = "3.13.14"
EMBED = PARTS / "python-embed.zip"
EMBED_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip"
READER, READER_SOURCE = PARTS / "tesseract", Path("C:/Program Files/Tesseract-OCR")
TURKISH = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/tur.traineddata"
CHROMIUM = PARTS / "chromium"
SYSTEM = Path("C:/Windows/System32")
COMPILER = Path("C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe")
UNUSED = {"PySide6": ("qml", "metatypes", "typesystems", "include", "doc", "glue", "lib", "scripts", "support", "*.exe", "*.pyi"), "": ("bin", "include", "*.chm"), "comtypes": ("gen",)}


def imported(path):
    data = path.read_bytes()
    header = struct.unpack_from("<I", data, 60)[0]
    count, size = struct.unpack_from("<H", data, header + 6)[0], struct.unpack_from("<H", data, header + 20)[0]
    wide = struct.unpack_from("<H", data, header + 24)[0] == 0x20B
    table = struct.unpack_from("<I", data, header + (144 if wide else 128))[0]
    sections = [struct.unpack_from("<IIII", data, header + 24 + size + 40 * index + 8) for index in range(count)]

    def place(address):
        return next(address - start + raw for length, start, stored, raw in sections if start <= address < start + max(length, stored))

    position, names = place(table) if table else None, []
    while position and (name := struct.unpack_from("<I", data, position + 12)[0]):
        begin = place(name)
        names.append(data[begin:data.index(b"\0", begin)].decode("ascii"))
        position += 20
    return names


def gather_reader():
    if (READER / "tesseract.exe").is_file():
        return
    waiting, found = ["tesseract.exe"], set()
    while waiting:
        name = waiting.pop()
        if name.casefold() not in found and (READER_SOURCE / name).is_file():
            found.add(name.casefold())
            waiting.extend(imported(READER_SOURCE / name))
    (READER / "tessdata/configs").mkdir(parents=True, exist_ok=True)
    for name in ("tessdata/eng.traineddata", "tessdata/configs/tsv"):
        shutil.copyfile(READER_SOURCE / name, READER / name)
    shutil.copyfile(READER_SOURCE / "doc/LICENSE", READER / "LICENSE")
    if not (READER / "tessdata/tur.traineddata").is_file():
        urlretrieve(TURKISH, READER / "tessdata/tur.traineddata")
    for name in sorted(found, key="tesseract.exe".__eq__):
        shutil.copyfile(READER_SOURCE / name, READER / name)


def gather():
    PARTS.mkdir(exist_ok=True)
    if not EMBED.is_file():
        urlretrieve(EMBED_URL, EMBED)
    gather_reader()
    if not any(CHROMIUM.glob("chromium-*/chrome-win*/chrome.exe")):
        driver = PACKAGES / "playwright/driver"
        subprocess.run([str(driver / "node.exe"), str(driver / "package/cli.js"), "install", "chromium", "--no-shell"], check=True,
                       env={**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(CHROMIUM)})


def pinned():
    return [line.split("==") for line in (ROOT / "requirements.txt").read_text(encoding="ascii").split()]


def check_packages():
    present = {re.sub(r"[-_.]+", "-", name).casefold(): version for item in PACKAGES.glob("*.dist-info") for name, version in [item.stem.rsplit("-", 1)]}
    wrong = [f"{name}=={version}" for name, version in pinned() if present.get(re.sub(r"[-_.]+", "-", name).casefold()) != version]
    if wrong:
        raise SystemExit(f"Run scripts\\setup_dev.bat first. Missing: {', '.join(wrong)}")


def copy_packages(target):
    def skipped(folder, names):
        inside = Path(folder).relative_to(PACKAGES).as_posix().replace(".", "")
        return shutil.ignore_patterns("__pycache__", "*.pyc", *UNUSED.get(inside, ()))(folder, names)

    shutil.copytree(PACKAGES, target, ignore=skipped)


def copy_runtime(target):
    target.mkdir(parents=True)
    with zipfile.ZipFile(EMBED) as bundle:
        for member in bundle.namelist():
            if Path(member).name != member:
                raise SystemExit(f"Unexpected embedded archive entry: {member}")
        bundle.extractall(target)
    (target / "python313._pth").write_text("python313.zip\n.\n..\\..\nimport site\n", encoding="ascii")
    for library in (PACKAGES / "shiboken6").glob("*140*.dll"):
        if not (target / library.name).exists():
            shutil.copyfile(library, target / library.name)
    shutil.copyfile(SYSTEM / "mfc140u.dll", target / "mfc140u.dll")


def copy_sources(staged):
    for folder in ("app", "automation", "examples", "docs"):
        shutil.copytree(ROOT / folder, staged / folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tasarim"))
    (staged / "scripts").mkdir()
    for name in ("Kur.bat", "start.bat", "main.py", "README.md", "CHANGELOG.md", "requirements.txt", "scripts/doctor.bat",
                 "scripts/start_debug.bat", "scripts/desktop_shortcut.py"):
        shutil.copyfile(ROOT / name, staged / name)


def build_launcher(target):
    subprocess.run([str(COMPILER), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", f"/win32icon:{ICON}", "/r:System.Windows.Forms.dll",
                    f"/out:{target}", str(ROOT / "scripts/launcher.cs")], check=True)


def pack(folder, archive, only=None):
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as bundle:
        for path in sorted(folder.rglob("*")):
            relative = path.relative_to(folder)
            if path.is_file() and (only is None or any(relative.is_relative_to(item) for item in only)):
                bundle.write(path, Path(archive.stem) / relative)


def pack_update(folder, archive):
    manifest = {**read_json(folder / MANIFEST), "parts": ["runtime/python"]}
    pack(folder, archive, {*tops(manifest), *manifest["parts"]} - {MANIFEST})
    with zipfile.ZipFile(archive, "a", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr(f"{archive.stem}/{MANIFEST}", json.dumps(manifest, ensure_ascii=False))


def build(output, archive=False):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or struct.calcsize("P") != 8:
        raise SystemExit("Build the portable folder using Windows x64 Python 3.13.")
    output = output.resolve()
    if output.exists():
        raise SystemExit(f"Output already exists. Choose a new path: {output}")
    check_packages()
    gather()
    staged = output.with_name(output.name + ".part")
    shutil.rmtree(staged, ignore_errors=True)
    copy_runtime(staged / "runtime/python")
    shutil.copytree(READER, staged / "runtime/tesseract")
    shutil.copytree(CHROMIUM, staged / "runtime/chromium", ignore=shutil.ignore_patterns(".links"))
    copy_packages(staged / "dependencies")
    copy_sources(staged)
    build_launcher(staged / LAUNCHER)
    python = str(staged / "runtime/python/python.exe")
    subprocess.run([python, "-m", "compileall", "-q", "-j", "4", "--invalidation-mode", "unchecked-hash", "app", "automation", "examples", "dependencies"],
                   cwd=staged, stdout=subprocess.DEVNULL)
    subprocess.run([python, "-m", "automation", "doctor"], cwd=staged, check=True)
    write_json(staged / MANIFEST, describe(staged))
    staged.rename(output)
    print(output)
    if archive:
        pack(output, output.with_name(output.name + ".zip"))
        pack_update(output, output.with_name(output.name + " guncelleme.zip"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / f"dist/{NAME} {VERSION}")
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    build(args.output, args.zip)
