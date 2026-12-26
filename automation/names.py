import json

from app.projects.project import read_json
from .inspection import ascii_key

FORMER_IMAGES = "gorseller"
SPECIAL = {"Durum", "nesne", "not_ekle", "bos_adim", "gizli_deger", "action", "self"}
PRIVATE_WORDS = ("password", "secret", "token", "parola", "şifre")


class NamedObject:
    __slots__ = ("name", "target", "engine", "entry", "label", "source", "details", "private")

    def __init__(self, name, target, engine, entry, label, *, source=None, details=None, private=False):
        self.name, self.target, self.engine, self.entry, self.label = name, target, engine, entry, label
        self.source, self.details, self.private = source, details or {}, private


def relocated(item, new, *more):
    others = [*more, item["locator"], *item.get("alternatives", [])]
    return {**item, "locator": new, "alternatives": [other for index, other in enumerate(others) if other != new and other not in others[:index]][:6]}


def reserved_names():
    from . import __all__ as api
    from .operations import free_operations
    return {*api, *SPECIAL, *(operation.name for operation in free_operations())}


def is_private(item):
    entry = item.get("metadata") or {}
    name = str(entry.get("name") or item.get("name") or item.get("key") or "").lower()
    return bool(entry.get("sensitive")) or any(word in name for word in PRIVATE_WORDS)


def code_name(key, reserved, fallback="nesne"):
    parts = [part if part.isascii() and part.isidentifier() and part == ascii_key(part, "x") else ascii_key(part, fallback)
             for part in str(key).split(".") if part]
    if not parts:
        return fallback
    if parts[0] in reserved:
        parts[0] = "sayfa_" + parts[0]
    return ".".join(parts)


def image_folder(project_name):
    return ascii_key(str(project_name).replace(".", "_"), "proje")


class CodeNames:
    def __init__(self, project):
        self.reserved = reserved_names()
        self.objects, self.by_target, self.by_catalog, self.pages, self.page_by_url = {}, {}, {}, {}, {}
        self.former = {}
        aliases = []
        for _, item in project.catalog("objects"):
            entry = item.get("metadata") or {}
            label = entry.get("name") or item.get("name") or item["key"]
            name = self.add(item["key"], item["id"], item["engine"], entry, label, private=is_private(item))
            self.by_target.update({item["id"]: name, f'{item["engine"]}.{item["key"]}': name})
            aliases += [(alias, name, item["engine"]) for alias in item.get("aliases", [])]
            if entry.get("page_url") and "." in name:
                self.add_page(name.split(".")[0], entry["page_url"])
        folder = image_folder(project.name)
        for _, item in project.catalog("images"):
            key = f'images.{item["key"]}'
            name = self.by_target[key] = self.add(f'{folder}.{item["key"]}', key, "vision", {}, item.get("name") or item["key"])
            self.former[f'{FORMER_IMAGES}.{code_name(item["key"], ())}'] = self.objects[name]
        for alias, name, engine in aliases:
            self.by_target.setdefault(f"{engine}.{alias}", name)
            self.objects.setdefault(code_name(alias, self.reserved), self.objects[name])

    def find(self, name):
        return self.objects.get(name) or self.former.get(name)

    def add(self, key, target, engine, entry, label, **details):
        base = name = code_name(key, self.reserved)
        index = 2
        while name in self.objects:
            name, index = f"{base}_{index}", index + 1
        self.objects[name] = NamedObject(name, target, engine, entry, label, **details)
        return name

    def add_page(self, name, url):
        self.pages.setdefault(name, url)
        self.page_by_url.setdefault(url, name)

    def add_catalog(self, catalog, page_url=lambda url: url):
        for group in catalog.groups.values():
            if group.get("kind") == "page" and group.get("url") and group.get("variable"):
                name, url = code_name(group["variable"], self.reserved), page_url(group["url"])
                if "." in name:
                    if self.pages.get(name.split(".")[0]) == url:
                        del self.pages[name.split(".")[0]]
                    self.pages[name], self.page_by_url[url] = url, name
                self.add_page(name, url)
        for entry in catalog.items:
            saved = self.by_target.get(entry.get("project_id"))
            if not saved and entry.get("locators"):
                saved = self.add(entry.get("variable") or entry.get("name"), None, "web", entry,
                                 entry.get("custom_name") or entry.get("name") or entry["variable"], source=entry,
                                 private=bool(entry.get("sensitive")))
            if saved:
                self.by_catalog[entry["id"]] = saved

    def add_steps(self, steps):
        for step in steps:
            target = step.get("target")
            if not isinstance(target, dict) or not target:
                continue
            name = self.name_of(step)
            details = {key: step[key] for key in ("catalog_id", "object_name") if step.get(key)}
            if name is None:
                label = step.get("object_name") or "Gömülü seçici"
                name = self.add(label.replace(".", "_"), target, target.get("engine", "web"), {}, label, details=details,
                                private=is_private({"name": label}))
                self.by_target[json.dumps(target, sort_keys=True)] = name
                if step.get("catalog_id"):
                    self.by_catalog[step["catalog_id"]] = name
            elif self.objects[name].target is None:
                self.objects[name].target, self.objects[name].details = target, details

    def name_of(self, step):
        target = step.get("target")
        if isinstance(target, dict):
            return self.by_catalog.get(step.get("catalog_id")) or self.by_target.get(json.dumps(target, sort_keys=True))
        return self.by_target.get(target)

    def is_group(self, prefix):
        return prefix in self.pages or any(name.startswith(prefix + ".") for name in self.objects)

    def children(self, prefix=""):
        start, result = prefix + "." if prefix else "", {}
        for name in (*self.pages, *self.objects):
            if name.startswith(start) and name != prefix:
                part = name[len(start):].split(".")[0]
                result.setdefault(part, start + part)
        return result


def record_name(item):
    return (item.get("metadata") or {}).get("name") or item.get("name") or item.get("key") or ""


def catalog_names(project):
    try:
        document = read_json(project.path("configuration/web_catalog.json"))
        return {entry["id"]: entry["custom_name"] for entry in document["entries"] if entry.get("custom_name")}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
