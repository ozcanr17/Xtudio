"""Build a relocatable Windows x64 runtime from an embedded archive and pinned wheels."""
from __future__ import annotations

import argparse
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.identity import NAME, VERSION

PYTHON_VERSION = "3.13.14"
EMBED_NAME = f"python-{PYTHON_VERSION}-embed-amd64.zip"
EMBED_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{EMBED_NAME}"


def copy_sources(staged):
    for folder in ("app", "automation", "examples", "docs"):
        shutil.copytree(ROOT / folder, staged / folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (staged / "scripts").mkdir()
    for name in ("start.bat", "main.py", "README.md", "CHANGELOG.md", "requirements.txt", "scripts/doctor.bat",
                 "scripts/start_debug.bat", "scripts/desktop_shortcut.py"):
        shutil.copyfile(ROOT / name, staged / name)
    (staged / "projects").mkdir()
    (staged / "logs").mkdir()


def build(output: Path, *, wheelhouse=None, embed=None, archive=False):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or struct.calcsize("P") != 8:
        raise SystemExit("Build the portable folder using Windows x64 Python 3.13.")
    output = output.resolve()
    if output.exists():
        raise SystemExit(f"Output already exists. Choose a new path: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rpa-package-", dir=output.parent) as temporary:
        scratch = Path(temporary)
        staged = scratch / "portable"
        runtime = staged / "runtime/python"
        runtime.mkdir(parents=True)
        if embed is None:
            embed = scratch / EMBED_NAME
            urlretrieve(EMBED_URL, embed)
        with zipfile.ZipFile(embed) as bundle:
            for member in bundle.namelist():
                if Path(member).name != member:
                    raise SystemExit(f"Unexpected embedded archive entry: {member}")
            bundle.extractall(runtime)
        (runtime / "python313._pth").write_text("python313.zip\n.\n..\\..\nimport site\n", encoding="ascii")
        deps = staged / "dependencies"
        pip = [sys.executable, "-m", "pip", "--disable-pip-version-check"]
        if wheelhouse is None:
            wheelhouse = scratch / "wheelhouse"
            subprocess.run([*pip, "download", "--only-binary=:all:", "-r", str(ROOT / "requirements.txt"),
                            "--dest", str(wheelhouse)], check=True)
        subprocess.run([*pip, "install", "--no-index", "--find-links", str(wheelhouse),
                        "--only-binary=:all:", "--ignore-installed", "--no-compile", "--target", str(deps),
                        "-r", str(ROOT / "requirements.txt")], check=True)
        copy_sources(staged)
        subprocess.run([str(runtime / "python.exe"), "-m", "automation", "doctor"], cwd=staged, check=True)
        staged.rename(output)
    print(output)
    if archive:
        print(shutil.make_archive(str(output), "zip", output.parent, output.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / f"dist/{NAME} {VERSION}")
    parser.add_argument("--wheelhouse", type=Path)
    parser.add_argument("--embed", type=Path)
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    build(args.output, wheelhouse=args.wheelhouse, embed=args.embed, archive=args.zip)
