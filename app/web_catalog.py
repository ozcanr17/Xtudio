"""Editable browser inventory with stable IDs and generated Python aliases."""
from __future__ import annotations

import copy
import json
from urllib.parse import urlsplit

from app.project import ProjectError, new_id
from automation.inspection import ascii_key, suggest_key


def fingerprint(entry):
    primary = next(iter(entry.get("locators") or ()), None)
    scope = tuple((item.get("key"), item.get("name")) for item in entry.get("scopes", ()))
    return (entry.get("page_url", ""), json.dumps(primary, ensure_ascii=False, sort_keys=True),
            json.dumps(entry.get("frames", []), ensure_ascii=False), scope,
            "" if primary else (entry.get("token") or entry.get("name") or entry.get("tag")))


def token_key(entry):
    return entry.get("page_id"), entry.get("page_url"), entry.get("token")


def map_routes(entry, convert):
    for field in ("page_url", "site_url"):
        if entry.get(field):
            entry[field] = convert(entry[field])
    if entry.get("placement"):
        entry["placement"] = [("page:" + convert(key[5:]) if key.startswith("page:") else key, label)
                              for key, label in entry["placement"]]
    return entry


def group_path(entry):
    if entry.get("placement"):
        return [tuple(part) for part in entry["placement"]]
    url = entry.get("page_url")
    if not url:
        return [("desktop", entry.get("window") or "Hedef")]
    title = entry.get("page_title") or url
    site = entry.get("site_key")
    root = entry.get("site_url")
    result = [("page:" + url, title)]
    if site and root:
        result = [("site:" + site, "Yerel sayfalar" if site == "local" else site),
                  ("page:" + root, entry.get("site_title") or "Ana sayfa")]
        if url != root:
            parts = urlsplit(url).path.strip("/").split("/")
            for index, part in enumerate(parts[:-1], start=1):
                result.append(("path:" + "/".join(parts[:index]), part))
            result.append(("page:" + url, title))
    for frame in entry.get("frames", ()):
        result.append(("frame:" + frame, "Çerçeve · " + frame))
    result.extend(("scope:" + item["key"], item["name"]) for item in entry.get("scopes", ()))
    return result


class WebCatalog:
    def __init__(self, name="Web Kataloğu"):
        self.name = name
        self.items = []
        self.deleted = set()
        self._known = {}
        self._tokens = {}

    def ingest(self, raw, *, explicit=False):
        entry = copy.deepcopy(raw)
        token = token_key(entry)
        tracked = self._tokens.get(token) if token[2] else None
        if entry.get("present") is False:
            if tracked:
                tracked.update(seen_visible=bool(tracked.get("visible") or tracked.get("seen_visible")),
                               visible=False, present=False)
            return None
        key = fingerprint(entry)
        if key in self.deleted and not explicit:
            return None
        self.deleted.discard(key)
        previous = tracked or self._known.get(key)
        if previous:
            old_key = fingerprint(previous)
            old_token = token_key(previous)
            if old_key != key:
                self._known.pop(old_key, None)
            if old_token != token:
                self._tokens.pop(old_token, None)
            frozen = {field: previous[field] for field in ("id", "stem", "placement", "project_id") if field in previous}
            entry["seen_visible"] = bool(entry.get("visible") or previous.get("visible") or previous.get("seen_visible"))
            previous.update(entry)
            previous.update(frozen)
            entry = previous
        else:
            entry.update(id=new_id(), stem=suggest_key(entry))
            self.items.append(entry)
        self._known[key] = entry
        if token[2]:
            self._tokens[token] = entry
        return entry

    def find_live(self, entry):
        return self._tokens.get(token_key(entry))

    def rename(self, name):
        name = name.strip()
        if not name:
            raise ProjectError("Katalog adı boş olamaz.")
        self.name = name

    def alias_prefix(self, entry):
        original = {key: value for key, value in entry.items() if key not in {"placement", "site_key"}}
        scope = group_path(original)
        url = entry.get("page_url") or ""
        route = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1] if url else ""
        page = ascii_key(route.rsplit(".", 1)[0] or (scope[0][1] if scope else ""), "sayfa")
        groups = [ascii_key(label)[:24] for _, label in scope[1:]]
        role = ascii_key(entry.get("role") or entry.get("tag"), "nesne")
        return "_".join([ascii_key(self.name, "katalog"), page, *groups, role]) + "_"

    def aliases(self):
        names, used = {}, set()
        for item in sorted(self.items, key=lambda entry: entry["id"]):
            base = self.alias_prefix(item) + item["stem"]
            alias, index = base, 2
            while alias in used:
                alias = f"{base}_{index}"
                index += 1
            names[item["id"]] = alias
            used.add(alias)
        return names

    def rename_item(self, item, name):
        prefix = self.alias_prefix(item)
        item["stem"] = ascii_key(name.removeprefix(prefix), "nesne")

    def remove(self, item):
        self.deleted.add(fingerprint(item))
        self._known.pop(fingerprint(item), None)
        self._tokens.pop(token_key(item), None)
        self.items.remove(item)

    def move(self, source, destination, *, after):
        if source is destination:
            return
        source["placement"] = group_path(destination)
        self.items.remove(source)
        index = self.items.index(destination) + int(after)
        self.items.insert(index, source)

    def document(self, convert_url=lambda url: url):
        return {"version": 1, "name": self.name, "entries": [
            map_routes({key: value for key, value in entry.items() if key not in {
                "token", "page_id", "time", "index", "type", "pressed", "selectedValues",
                "value",
            }}, convert_url) for entry in self.items]}

    @classmethod
    def from_document(cls, data, convert_url=lambda url: url):
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("entries"), list):
            raise ProjectError("Geçerli bir Web Kataloğu dosyası seçin.")
        catalog = cls()
        catalog.rename(str(data.get("name", "")))
        ids = set()
        for entry in data["entries"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or entry["id"] in ids:
                raise ProjectError("Katalogda geçersiz veya yinelenen nesne kimliği var.")
            if not isinstance(entry.get("locators"), list):
                raise ProjectError("Katalog nesnesinin seçici listesi geçersiz.")
            clean = map_routes(copy.deepcopy(entry), convert_url)
            clean["stem"] = ascii_key(clean.get("stem") or suggest_key(clean))
            ids.add(clean["id"])
            catalog.items.append(clean)
            catalog._known[fingerprint(clean)] = clean
        return catalog
