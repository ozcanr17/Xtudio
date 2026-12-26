"""Portable project storage shared by the Studio and CLI."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from app.language import tr

VERSION = 1
FOLDERS = {
    "Test Cases": "test_cases", "Test Suites": "test_suites", "Shared Steps": "shared_steps",
    "Web Objects": "objects/web", "Windows Objects": "objects/windows",
    "Vision Objects": "objects/vision", "Images": "images", "Regions": "regions",
    "Project Libraries": "libraries", "Test Data": "resources/test_data",
    "Variables": "variables", "Configuration": "configuration",
    "Reports": "reports", "Screenshots": "screenshots", "Logs": "logs",
}
AUTHORING_FOLDERS = ("test_cases", "shared_steps", "test_suites", "objects", "images", "regions",
                     "libraries", "variables", "configuration", "resources")
INTERNAL_FOLDERS = {".studio", "downloads", "logs", "reports", "screenshots", "__pycache__", ".git", ".svn"}
DEFAULTS = {
    "variables/global.json": {}, "configuration/browser.json": {"browser": "chrome"},
    "configuration/execution.json": {"timeout": 10, "screenshot_on_failure": True},
    "configuration/vision.json": {"similarity": 0.95},
    "configuration/windows.json": {}, "variables/environments/local.json": {},
}
REFERENCE_KEYS = {"target", "targets", "fallback", "region", "cases", "setup", "teardown",
                  "data", "file", "script", "mask", "alternatives", "path", "library", "destination", "parent", "shared"}
TOKEN = re.compile(r"\${[\w.:-]+}")


class ProjectError(ValueError):
    """Invalid project, resource or reference."""


def new_id() -> str:
    return uuid.uuid4().hex


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ProjectError(f"{path.name}: {exc}") from exc


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        Path(temporary).replace(path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_json(path: Path, data) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def slug(name: str) -> str:
    value = re.sub(r"[^\w.-]+", "_", name.strip(), flags=re.UNICODE).strip("._-")
    if not value or value.split(".")[0].upper() in {
        "CON", "PRN", "AUX", "NUL", *(f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(10)),
    }:
        raise ProjectError(f"Invalid filename: {name!r}")
    return value


def new_step(action="web.open", target="", params=None, **details):
    return {"id": new_id(), "action": action, "target": target, "params": params or {},
            "enabled": True, **details}


def browser_url(project, url):
    if not url.startswith("project:"):
        return url
    relative = urlsplit(url)
    return project.path(relative.path).as_uri() + ("?" + relative.query if relative.query else "") + (
        "#" + relative.fragment if relative.fragment else "")


def placed(row, moved, before):
    rest = [key for key in row if key not in moved]
    place = rest.index(before) if before in rest else next((rest.index(key) for key in row[row.index(before):] if key in rest), len(rest)) if before in row else len(rest)
    return [*rest[:place], *moved, *rest[place:]]


class Project:
    def __init__(self, root):
        root = Path(root).expanduser().resolve()
        self.root = root.parent if root.is_file() and root.name == "project.json" else root
        self.metadata = read_json(self.root / "project.json")
        if not isinstance(self.metadata, dict) or not isinstance(self.metadata.get("name"), str):
            raise ProjectError("Invalid project.json")
        version = self.metadata.get("version", VERSION)
        if type(version) is not int or not 1 <= version <= VERSION:
            raise ProjectError(f"Unsupported project format: {version}")

    @property
    def name(self):
        return self.metadata["name"]

    @classmethod
    def create(cls, root, name):
        root = Path(root).expanduser().resolve()
        if not name.strip():
            raise ProjectError("The project needs a name.")
        if (root / "project.json").exists():
            raise ProjectError(f"A project already exists in {root}")
        for folder in {*FOLDERS.values(), "resources/documents", "resources/templates", ".studio",
                       "variables/environments"}:
            root.joinpath(folder).mkdir(parents=True, exist_ok=True)
        for relative, data in DEFAULTS.items():
            if not root.joinpath(relative).exists():
                write_json(root / relative, data)
        for relative, content in (("README.md", f"# {name.strip()}\n"),
                                  (".gitignore", "reports/\nlogs/\nscreenshots/\n.studio/\n__pycache__/\n")):
            if not root.joinpath(relative).exists():
                write_text(root / relative, content)
        write_json(root / "project.json", {"version": VERSION, "id": new_id(), "name": name.strip()})
        return cls(root)

    def path(self, relative) -> Path:
        path = Path(relative)
        if path.is_absolute() or path.anchor or any(":" in part for part in path.parts):
            raise ProjectError(f"Expected a project-relative path: {relative}")
        candidate = (self.root / path).resolve()
        if not candidate.is_relative_to(self.root):
            raise ProjectError(f"Path escapes project: {relative}")
        return candidate

    def relative(self, path) -> str:
        return Path(path).resolve().relative_to(self.root).as_posix()

    def save(self, relative, data):
        write_json(self.path(relative), data)

    def rename(self, name):
        if not name.strip():
            raise ProjectError("The project needs a name.")
        updated = {**self.metadata, "name": name.strip()}
        self.save("project.json", updated)
        self.metadata = updated

    def arrange(self, order):
        updated = {**self.metadata, "order": order}
        self.save("project.json", updated)
        self.metadata = updated
        return True

    def documents(self, folder):
        base = self.path(folder)
        for path in sorted(base.rglob("*.json")):
            if path.is_file() and path.resolve().is_relative_to(self.root):
                yield self.relative(path), read_json(path)

    def catalog(self, folder):
        result = []
        for relative, data in self.documents(folder):
            if isinstance(data, dict) and "id" in data:
                result.append((relative, data))
        return result

    def lookup(self, folder, key):
        entries = self.catalog(folder)
        exact = [(path, item) for path, item in entries if key in (path, item["id"])]
        matches = exact or [(path, item) for path, item in entries if key in (
            item.get("key"), item.get("case_id"), item.get("name"), Path(path).stem,
        )]
        if folder == "objects" and "." in key and not matches:
            engine, _, name = key.partition(".")
            matches = [(path, item) for path, item in entries
                       if item.get("engine") == engine and (item.get("key") == name or name in item.get("aliases", []))]
        if folder == "objects" and not matches:
            matches = [(path, item) for path, item in entries if key in item.get("aliases", [])]
        if len(matches) != 1:
            reason = "Ambiguous" if matches else "Unknown"
            choices = f" ({', '.join(path for path, _ in matches)})" if matches else ""
            raise ProjectError(f"{reason} {folder} reference: {key}{choices}")
        return matches[0]

    def allocate(self, folder, name, suffix=".json"):
        stem = slug(name)
        for index in range(1, 10000):
            tag = "" if index == 1 else f"_{index}"
            relative = f"{folder}/{stem}{tag}{suffix}"
            if not self.path(relative).exists():
                return relative
        raise ProjectError(f"Too many files named {stem}")

    def create_case(self, name, mode="steps", folder="test_cases"):
        if mode not in {"steps", "python"}:
            raise ProjectError(f"Invalid case mode: {mode}")
        relative = self.allocate(folder, name)
        data = {"id": new_id(), "case_id": Path(relative).stem, "name": name, "mode": mode, "steps": []}
        if mode == "python":
            data["script"] = str(Path(relative).with_suffix(".py").as_posix())
            write_text(self.path(data["script"]), "from automation import *\n")
        self.save(relative, data)
        return relative

    def create_suite(self, name):
        relative = self.allocate("test_suites", name)
        self.save(relative, {"id": new_id(), "name": name, "cases": [],
                             "repeat": 1, "stop_on_failure": False})
        return relative

    def capture_object(self, engine, key, locator, metadata=None, alternatives=()):
        if engine not in {"web", "windows", "vision"} or not key.strip():
            raise ProjectError("Choose an engine and a logical object name.")
        key = key.strip()
        alternatives = list(alternatives)
        page = (metadata or {}).get("page_url")
        for relative, item in self.catalog(f"objects/{engine}"):
            existing = [item.get("locator"), *item.get("alternatives", [])]
            existing_page = item.get("metadata", {}).get("page_url")
            if (engine != "web" or page == existing_page) and any(
                    candidate in existing for candidate in [locator, *alternatives]):
                return relative
            if item.get("key", "").casefold() == key.casefold():
                raise ProjectError(f"{engine} object already exists: {key}")
        relative = self.allocate(f"objects/{engine}", key)
        self.save(relative, {"id": new_id(), "key": key, "name": key, "engine": engine,
                             "locator": locator, "alternatives": alternatives,
                             "metadata": metadata or {}})
        return relative

    def rename_object_key(self, identifier, key):
        relative, item = self.lookup("objects", identifier)
        before = item.get("key")
        if before == key:
            return
        engine = item["engine"]
        entries = self.catalog(f"objects/{engine}")
        if any(other["id"] != identifier and (key == other.get("key") or key in other.get("aliases", []))
               for _, other in entries):
            raise ProjectError(tr("Bu nesne adı zaten kullanılıyor: {}", key))
        aliases = [alias for alias in dict.fromkeys([*item.get("aliases", []), before]) if alias and alias != key]
        self.save(relative, {**item, "key": key, "name": key, "aliases": aliases})

    def import_image(self, source, name=None, key=""):
        from automation.geometry import SCALES
        source = Path(source)
        if source.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
            raise ProjectError(f"Unsupported image type: {source.suffix}")
        name = name or source.stem
        relative = self.allocate("images", name, source.suffix.lower())
        shutil.copyfile(source, self.path(relative))
        try:
            pattern = self.allocate("images", key or name)
            self.save(pattern, {"id": new_id(), "key": Path(pattern).stem, "name": name,
                                "file": relative, "similarity": 0.95, "scales": list(SCALES)})
        except Exception:
            self.path(relative).unlink(missing_ok=True)
            raise
        return pattern

    def keys_for(self, relative):
        keys = {relative}
        path = self.path(relative)
        if path.suffix == ".json" and path.is_file():
            item = read_json(path)
            if isinstance(item, dict) and item.get("id"):
                keys.update(filter(None, (item.get("id"), item.get("key"), item.get("case_id"),
                                          item.get("name"), path.stem)))
                if item.get("engine") and item.get("key"):
                    keys.add(f'{item["engine"]}.{item["key"]}')
                elif relative.startswith("images/") and item.get("key"):
                    keys.add(f'images.{item["key"]}')
        return keys

    def search(self, needle, references=False):
        needles = {needle} if not references else self.keys_for(needle)
        for folder in AUTHORING_FOLDERS:
            for path in sorted(self.path(folder).rglob("*")):
                if path.suffix.lower() not in {".json", ".py", ".txt", ".csv", ".md"} or not path.is_file():
                    continue
                relative = self.relative(path)
                if references and relative == needle:
                    continue
                try:
                    content = path.read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    continue
                if references and path.suffix == ".json":
                    try:
                        if _has_reference(json.loads(content), needles):
                            yield relative, 1, "Structured reference"
                            continue
                    except ValueError:
                        pass
                for index, line in enumerate(content.splitlines(), 1):
                    if references:
                        found = any(repr(key) in line or json.dumps(key, ensure_ascii=False) in line
                                    for key in needles) if path.suffix == ".py" else False
                    else:
                        found = needle.casefold() in line.casefold()
                    if found:
                        yield relative, index, line.strip()

    def move(self, relative, destination):
        old, new = self.path(relative), self.path(destination)
        if not old.is_file() or new.exists() or old.suffix != new.suffix:
            raise ProjectError("Move requires an existing file and a new path with the same extension.")
        if old == self.root / "project.json":
            raise ProjectError("project.json must stay at the project root.")
        updates = []
        for folder in AUTHORING_FOLDERS:
            for path, document in self.documents(folder):
                updated = _replace_reference(document, relative, destination)
                if document != updated:
                    updates.append((path, document, updated))
        python_refs = [path for path, _, _ in self.search(relative, references=True)
                       if path.endswith(".py") and (repr(relative) in self.path(path).read_text(encoding="utf-8")
                       or json.dumps(relative, ensure_ascii=False) in self.path(path).read_text(encoding="utf-8"))]
        if python_refs:
            raise ProjectError(f"Update Python path references before moving: {', '.join(python_refs)}")
        new.parent.mkdir(parents=True, exist_ok=True)
        old.rename(new)
        applied = []
        try:
            for path, before, after in updates:
                target = destination if path == relative else path
                self.save(target, after)
                applied.append((target, before))
        except Exception:
            for target, before in reversed(applied):
                self.save(target, before)
            new.rename(old)
            raise

    def delete(self, relative, used=False):
        if relative == "project.json":
            raise ProjectError("Cannot delete the project manifest.")
        usages = () if used else sorted({path for path, _, _ in self.search(relative, references=True)})
        if usages:
            raise ProjectError(f"Resource still in use: {', '.join(usages)}")
        self.path(relative).unlink()

    def duplicate(self, relative):
        path = self.path(relative)
        target = self.allocate(Path(relative).parent.as_posix(), path.stem, path.suffix)
        if path.suffix != ".json":
            shutil.copyfile(path, self.path(target))
            return target
        data = read_json(path)
        if isinstance(data, dict) and "id" in data:
            data["id"] = new_id()
            for key in ("key", "case_id"):
                if key in data:
                    data[key] = Path(target).stem
            if "name" in data:
                data["name"] += tr(" (kopya)")
            for step in data.get("steps", []):
                step["id"] = new_id()
            if data.get("mode") == "python" and data.get("script"):
                script = self.allocate(Path(target).parent.as_posix(), Path(target).stem, ".py")
                shutil.copyfile(self.path(data["script"]), self.path(script))
                data["script"] = script
        self.save(target, data)
        return target

    def validate(self):
        from automation.actions import ACTIONS
        from automation.steps import orphans
        issues = []
        seen = {}
        for folder in AUTHORING_FOLDERS:
            for file in self.path(folder).rglob("*.json"):
                relative = self.relative(file)
                try:
                    data = read_json(file)
                    if not isinstance(data, dict):
                        if folder != "resources":
                            issues.append(f"{relative}: expected a JSON object")
                        continue
                    if "id" in data and data["id"] in seen:
                        issues.append(f"{relative}: duplicate ID also in {seen[data['id']]}")
                    if "id" in data:
                        seen[data["id"]] = relative
                    for field in ("script", "data", "file", "mask"):
                        if data.get(field) and not TOKEN.search(str(data[field])) and not self.path(data[field]).is_file():
                            issues.append(f"{relative}: missing {field} {data[field]}")
                    if folder == "test_suites":
                        for case in data.get("cases", []):
                            self.lookup("test_cases", case)
                    if folder in {"test_cases", "shared_steps"}:
                        issues += [tr("{}: {}. adımdaki “Eğer değilse” bir koşulun hemen altında olmalı", relative, index + 1) for index in sorted(orphans(data.get("steps", [])))]
                        for step in data.get("steps", []):
                            action = ACTIONS.get(step.get("action"))
                            if step.get("action") == "flow.shared" and not TOKEN.search(name := str((step.get("params") or {}).get("shared", ""))):
                                self.lookup("shared_steps", name)
                            if step.get("action") == "comment":
                                continue
                            if not step.get("action"):
                                issues.append(tr("{}: boş bir adım var", relative))
                            elif not action:
                                issues.append(f"{relative}: unknown action {step.get('action')}")
                            elif action.target and not step.get("target"):
                                issues.append(f"{relative}: {step['action']} requires a target")
                            elif action.target in {"object", "pattern"} and isinstance(step.get("target"), str) and not TOKEN.search(step["target"]):
                                target = step["target"]
                                repository = "images" if target.startswith("images.") or action.target == "pattern" else "objects"
                                self.lookup(repository, target.removeprefix("images.") if repository == "images" else target)
                except (ValueError, OSError, TypeError, AttributeError) as exc:
                    issues.append(f"{relative}: {exc}")
        return issues

    def export(self, target, include_outputs=False):
        target = Path(target).expanduser().resolve()
        if target.is_relative_to(self.root):
            raise ProjectError("Save the archive outside the project folder.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".zip", delete=False) as temporary:
            staging = Path(temporary.name)
        try:
            with zipfile.ZipFile(staging, "w", zipfile.ZIP_DEFLATED) as archive:
                excluded = {".git", ".svn", ".studio", "__pycache__"} if include_outputs else INTERNAL_FOLDERS
                for path in sorted(self.root.rglob("*")):
                    parts = path.relative_to(self.root).parts
                    if path.is_file() and not excluded.intersection(parts) and path.resolve().is_relative_to(self.root):
                        archive.write(path, Path(*parts).as_posix())
            staging.replace(target)
        finally:
            staging.unlink(missing_ok=True)

    @classmethod
    def import_zip(cls, source, destination):
        root = Path(destination).expanduser().resolve()
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise ProjectError("Select a new or empty destination folder.")
        root.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root.parent) as work:
            staged = Path(work) / "project"
            staged.mkdir()
            with zipfile.ZipFile(source) as archive:
                names = set()
                for member in archive.infolist():
                    raw = member.filename.replace("\\", "/")
                    segments = raw.rstrip("/").split("/")
                    if (any(part in {"", ".", ".."} or ":" in part or part.endswith((".", " "))
                            or "|" in part for part in segments) or raw.casefold() in names
                            or (member.external_attr >> 16) & 0o170000 == 0o120000):
                        raise ProjectError(f"Invalid archive entry: {member.filename}")
                    names.add(raw.casefold())
                    target = staged.joinpath(*segments)
                    if member.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(member) as src, target.open("xb") as out:
                            shutil.copyfileobj(src, out)
            result = cls(staged)
            for folder in FOLDERS.values():
                result.path(folder).mkdir(parents=True, exist_ok=True)
            if root.exists():
                root.rmdir()
            staged.rename(root)
        return cls(root)


def _has_reference(data, needles, active=False):
    if isinstance(data, str):
        return active and data in needles
    if isinstance(data, list):
        return any(_has_reference(value, needles, active) for value in data)
    if isinstance(data, dict):
        return any(_has_reference(value, needles, key in REFERENCE_KEYS) for key, value in data.items())
    return False


def _replace_reference(data, old, new, active=False):
    if isinstance(data, str):
        return new if active and data == old else data
    if isinstance(data, list):
        return [_replace_reference(value, old, new, active) for value in data]
    if isinstance(data, dict):
        return {key: _replace_reference(value, old, new, key in REFERENCE_KEYS)
                for key, value in data.items()}
    return data
