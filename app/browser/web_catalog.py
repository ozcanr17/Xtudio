import copy
import json
import re
from collections import Counter
from functools import lru_cache
from urllib.parse import parse_qsl, unquote, urlsplit

from app.projects.project import ProjectError, new_id
from app.projects.sites import site_of
from automation.inspection import ascii_key, brief, spoken
from automation.names import reserved_names
from automation.wording import both, same_words
from app.language import folded, tr

VERSION = 2
NAME_LIMIT, KEY_LIMIT = 44, 24
FILLERS = {"ve", "ile", "icin", "bir", "bu", "the", "and", "of", "for", "to", "in", "on", "with", "a", "an"}
SEARCHED = {"q", "k", "query", "search", "s", "ara", "arama", "keyword", "field-keywords"}
HISTORY_LIMIT = 60
CONTAINERS = {"site": "site", "page": "page", "frame": "frame", "scope": "dialog", "desktop": "window"}
TRANSIENT = {"token", "page_id", "time", "index", "type", "pressed", "selectedValues", "value"}
LAYOUT = ("parent", "order", "custom_name")
SWITCHES, STANDING = {"button", "tab", "menuitem", "switch"}, ("token", "page_id", "visible", "present", "enabled")
FAMILY = "family"
OPTIONAL_VARIABLE = {"site", "group", "frame"}
LANGUAGES = "tr|en|de|fr|es|it|pt|nl|ru|ar|az|bg|cs|da|el|fa|fi|he|hu|id|ja|ko|no|pl|ro|sk|sv|uk|us|gb|zh"
LOCALE = re.compile(rf"(?:{LANGUAGES})(?:[-_][a-z]{{2}})?")
NEAR = re.compile(r'//h[1-6]\[normalize-space\(\)="([^"]+)"\]/following::')
SEPARATOR = re.compile(r"\s+[|·–—-]\s+|\s*[|:]\s+")


def engine_of(node):
    return "windows" if node and (node.get("kind") == "window" or node.get("window") and not node.get("page_url")) else "web"


def fingerprint(entry):
    own = entry.get("own") or ()
    primary = next((spec for spec in entry.get("locators") or () if spec not in own), None)
    scope = tuple((item.get("key"), item.get("name")) for item in entry.get("scopes", ()))
    return (entry.get("page_url", ""), json.dumps(primary, ensure_ascii=False, sort_keys=True),
            json.dumps(entry.get("frames", []), ensure_ascii=False), scope,
            "" if primary else (entry.get("token") or entry.get("name") or entry.get("tag")))


def token_key(entry):
    return entry.get("page_id"), entry.get("page_url"), entry.get("token")


def keep_own(entry):
    if apart := entry.get("apart"):
        entry["locators"] = [spec for spec in entry.get("locators") or () if spec not in apart] or entry.get("locators")
    for spec in reversed(entry.get("own") or ()):
        if not any(plain_spec(item) == spec for item in entry.get("candidates") or ()):
            entry["candidates"] = [{**spec, "health": {"count": 1, "unique": True}}, *(entry.get("candidates") or ())]
        entry["locators"] = [spec, *(item for item in entry.get("locators") or () if item != spec)]
    for look in entry.get("also") or ():
        entry["locators"] = [*(entry.get("locators") or ()), *(item for item in look["locators"] if item not in (entry.get("locators") or ()))]
    return entry


def faces(entry):
    return [fingerprint({**entry, "own": (), "locators": look["locators"]}) for look in entry.get("also") or ()]


def renamed(former, entry):
    old, new = former.get("name") or "", entry.get("name") or ""
    return entry.get("role") in SWITCHES and bool(old and new) and not same_words(old, new)


def switched(former, entry):
    kept = [spec for spec in former.get("locators") or () if spec.get("parts") or spec.get("kind") in {"id", "testid"}]
    return renamed(former, entry) and not any(spec in (entry.get("locators") or ()) for spec in kept)


def plain_spec(spec):
    return {key: value for key, value in spec.items() if key != "health"}


def map_key(key, convert):
    return "page:" + convert(key[5:]) if key.startswith("page:") else key


def map_routes(record, convert):
    for field in ("page_url", "site_url", "url"):
        if record.get(field):
            record[field] = convert(record[field])
    if record.get("source"):
        record["source"] = [map_key(key, convert) for key in record["source"]]
    return record


@lru_cache(maxsize=4096)
def short_text(name, limit=NAME_LIMIT):
    return brief(spoken(name), limit)


def display_name(record):
    return record.get("custom_name") or short_text(record.get("name") or record.get("label") or record.get("technical_name")
                                                   or record.get("tag") or tr("Nesne"))


def heading_above(entry):
    first = next(iter(entry.get("locators") or ()), {})
    found = NEAR.match(str(first.get("value", ""))) if first.get("kind") == "xpath" and str(first.get("value", "")).count("/following::") == 1 else None
    return [short_text(found[1], NAME_LIMIT)] if found else []


def site_word(url):
    host = urlsplit(url or "").hostname or ""
    parts = [part for part in host.split(".") if part != "www"]
    return ascii_key(parts[0], "").replace("_", "") if len(parts) > 1 and len(parts[0]) > 1 and not parts[0].isdigit() else ""


def is_home(url):
    parts = urlsplit(url or "")
    return parts.scheme in {"http", "https"} and (parts.path in {"", "/"} or parts.path.startswith("/ref="))


def is_front(url):
    parts = urlsplit(url or "")
    steps = [step for step in parts.path.casefold().split("/") if step]
    return is_home(url) or parts.scheme in {"http", "https"} and not parts.query and 0 < len(steps) < 3 and all(LOCALE.fullmatch(step) for step in steps)


def page_name(title, url):
    if is_home(url):
        return tr("Ana sayfa")
    word, parts = site_word(url), SEPARATOR.split(title)
    kept = [part for part in parts if part and not (word and ascii_key(part, "x").replace("_", "").startswith(word)
                                                    and len(part) <= len(urlsplit(url).hostname or "") + 4)]
    if len(kept) == len([part for part in parts if part]):
        return title
    if not kept or urlsplit(url).path in {"", "/"}:
        return tr("Ana sayfa") if urlsplit(url).path in {"", "/"} else route_name(url) or title
    return " · ".join(kept)


def route_name(url):
    parts = urlsplit(url)
    tail = unquote(parts.path.rstrip("/").rsplit("/", 1)[-1]).rsplit(".", 1)[0]
    query = unquote(parts.query.replace("+", " ")).split("&")[0]
    view = unquote(parts.fragment.split("?")[0].strip("!/")).rsplit("/", 1)[-1] if parts.fragment.startswith(("/", "!/")) else ""
    return " ".join(part for part in ((view,) if view else (tail, query)) if part)[:40]


def fine_route(url):
    parts = urlsplit(url)
    query = unquote(parts.query.replace("+", " ")).split("&", 1)[1:]
    return " ".join(part for part in (*query, parts.fragment and "#" + unquote(parts.fragment)) if part)[:40]


def step_page(title, url):
    return page_label(url) if is_home(url) else short_text(page_name(title, url))


def page_label(url):
    if is_home(url):
        return site_of(url)
    parts = urlsplit(url or "")
    if parts.scheme in {"file", "project", "about"}:
        return route_name(url) or url
    searched = next((value for key, value in parse_qsl(parts.query) if key in SEARCHED and value), "")
    if searched:
        return tr("“{}” araması", short_text(searched))
    words = [re.sub(r"\.\w{2,5}$", "", unquote(part)).replace("-", " ").replace("_", " ") for part in parts.path.split("/") if part and "=" not in part]
    named = [word for word in words if len(word) > 3 and sum(letter.isdigit() for letter in word) * 3 < len(word)]
    if not named:
        return parts.hostname or url
    chosen = max(named, key=len)
    return short_text(chosen[:1].upper() + chosen[1:])


def group_path(entry):
    url = entry.get("page_url")
    if not url:
        return [("desktop:" + (entry.get("window") or ""), entry.get("window") or tr("Hedef"))]
    site = entry.get("site_key")
    result = [("site:" + site, tr("Yerel sayfalar") if site == "local" else site)] if site else []
    result.append(("page:" + url, page_name(entry.get("page_title") or url, url)))
    result.extend(("frame:" + frame, tr("Çerçeve · ") + frame) for frame in entry.get("frames", ()))
    result.extend(("scope:" + item["key"], item["name"]) for item in entry.get("scopes", ()))
    return result


def legacy_path(entry):
    if entry.get("placement"):
        return [tuple(part) for part in entry["placement"]]
    natural = group_path(entry)
    url, root = entry.get("page_url"), entry.get("site_url")
    if not (entry.get("site_key") and root) or url == root:
        return natural
    parts = urlsplit(url).path.strip("/").split("/")
    middle = [("page:" + root, entry.get("site_title") or tr("Ana sayfa"))]
    middle += [("path:" + "/".join(parts[:index]), part) for index, part in enumerate(parts[:-1], start=1)]
    return [natural[0], *middle, *natural[1:]]


def sources(path):
    prefix = []
    for key, name in path:
        kind = key.partition(":")[0]
        if kind in {"site", "page", "desktop", "path"}:
            prefix = []
        prefix = [*prefix, key]
        yield CONTAINERS.get(kind, "group"), prefix, name


def legacy_aliases(name, entries):
    names, used = {}, set()
    for item in sorted(entries, key=lambda entry: entry["id"]):
        scope = legacy_path({key: value for key, value in item.items() if key not in {"placement", "site_key"}})
        url = item.get("page_url") or ""
        route = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1] if url else ""
        page = ascii_key(route.rsplit(".", 1)[0] or (scope[0][1] if scope else ""), "sayfa")
        groups = [ascii_key(label)[:24] for _, label in scope[1:]]
        role = ascii_key(item.get("role") or item.get("tag"), "nesne")
        base = "_".join([ascii_key(name, "katalog"), page, *groups, role, item["stem"]])
        alias, index = base, 2
        while alias in used:
            alias, index = f"{base}_{index}", index + 1
        names[item["id"]] = alias
        used.add(alias)
    return names


def short_key(value, fallback):
    key = ascii_key(value, fallback)
    if len(key) <= KEY_LIMIT:
        return key
    kept = "_".join(word for word in key.split("_") if word not in FILLERS) or key
    return kept if len(kept) <= KEY_LIMIT else kept[:KEY_LIMIT + 1].rpartition("_")[0] or kept[:KEY_LIMIT]


@lru_cache(maxsize=4096)
def plain_name(name):
    return ascii_key(name, "x")


def same_name(first, second):
    return plain_name(first) == plain_name(second)


class WebCatalog:
    def __init__(self, name=tr("Web Kataloğu")):
        self.name = name
        self.items = []
        self.groups = {}
        self.deleted = set()
        self._known = {}
        self._tokens = {}
        self._past = []
        self._future = []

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
        if tracked and key not in faces(tracked) and switched(tracked, entry):
            shared = [spec for spec in tracked.get("locators") or () if spec in (entry.get("locators") or ())]
            for look in (tracked, entry) if shared else ():
                look["apart"] = [*look.get("apart", ()), *(spec for spec in shared if spec not in look.get("apart", ()))]
                keep_own(look)
            tracked.update(seen_visible=True, visible=False, present=False)
            self._tokens.pop(token, None)
            tracked = None
        previous = tracked or self._known.get(key)
        if previous and key in faces(previous):
            previous.update({field: entry[field] for field in STANDING if field in entry})
            entry = previous
        elif previous:
            old_key, old_token = fingerprint(previous), token_key(previous)
            if old_key != key:
                self._known.pop(old_key, None)
            if old_token != token:
                self._tokens.pop(old_token, None)
            if renamed(previous, entry) and not previous.get("custom_name"):
                previous["custom_name"] = both([display_name(previous), entry["name"]])
            frozen = {field: previous[field] for field in ("id", "variable", "project_id", *LAYOUT) if field in previous}
            entry["seen_visible"] = bool(entry.get("visible") or previous.get("visible") or previous.get("seen_visible"))
            previous.update(entry)
            previous.update(frozen)
            entry = keep_own(previous)
        else:
            home = self.home_of(entry)
            parent = home["id"] if home else self._place(entry, group_path(entry))
            entry.update(id=new_id(), parent=parent, order=self._next_order(parent))
            entry["variable"] = self._variable(parent, entry)
            self.items.append(entry)
        self._known[key] = entry
        if token[2]:
            self._tokens[token] = entry
        if home := entry.get("kin") and self.home_of(entry):
            home["kin"] = {**home["kin"], "count": entry["kin"]["count"]}
        return entry

    def left_window(self, title, seen):
        alive = {id(self._known.get(fingerprint(entry))) for entry in seen}
        for item in self.items:
            if engine_of(item) == "windows" and item["window"] == title and id(item) not in alive:
                item.update(seen_visible=bool(item.get("visible") or item.get("seen_visible")), visible=False, present=False)

    @staticmethod
    def is_family(node):
        return node.get("role") == FAMILY

    def home_of(self, entry):
        kin = (entry.get("kin") or {}).get("css")
        return next((item for item in self.items if self.is_family(item) and item["kin"]["css"] == kin and item.get("page_url") == entry.get("page_url")
                     and item.get("frames", []) == entry.get("frames", [])), None) if kin else None

    def states(self, entry):
        place = (entry.get("look") or {}).get("path")
        if not place or (entry.get("kin") or {}).get("count", 0) > 1:
            return []
        known, found = {entry.get("name"), *(look["name"] for look in entry.get("also") or ())}, []
        for item in self.items:
            if item is not entry and (item.get("look") or {}).get("path") == place and item.get("role") == entry.get("role") and item.get("name") not in known \
                    and site_of(item.get("page_url") or "") == site_of(entry.get("page_url") or "") and item.get("frames", []) == entry.get("frames", []):
                known.add(item["name"])
                found.append(item)
        return found[:3]

    def alike(self, entry):
        kin = (entry.get("kin") or {}).get("css")
        return [item for item in self.items if not self.is_family(item) and (item.get("kin") or {}).get("css") == kin and item.get("page_url") == entry.get("page_url")
                and item.get("frames", []) == entry.get("frames", [])] if kin else []

    def gather_alike(self, entry, name):
        nodes = self.alike(entry)
        first = min(nodes, key=lambda node: (node.get("parent") != entry.get("parent"), node["order"]))
        parent, order = first.get("parent"), first["order"]
        self._remember()
        frames = {"frames": entry["frames"]} if entry.get("frames") else {}
        spec = {"kind": "css", "value": entry["kin"]["css"], "many": True, **frames}
        home = {**{key: copy.deepcopy(entry[key]) for key in ("page_url", "page_title", "site_key", "site_url", "site_title") if key in entry}, **frames, "id": new_id(), "role": FAMILY, "kind": FAMILY, "tag": "",
                "name": name, "attributes": {}, "kin": dict(entry["kin"]), "locators": [spec], "candidates": [{**spec, "health": {"count": entry["kin"]["count"], "unique": True}}],
                "visible": True, "present": True, "enabled": True, "seen_visible": True, "parent": parent, "order": order}
        home["variable"] = self._variable(parent, home)
        self.items.append(home)
        self._insert(home, parent, order)
        self._arrange([*nodes], home["id"])
        self._arrange(self.children(parent), parent)
        self._index()
        return home

    def _place(self, entry, path):
        parent = None
        regions = {"scope:" + item["key"] for item in entry.get("scopes", ()) if item.get("dialog") is False}
        for kind, source, name in sources(path):
            if source[-1] in regions:
                kind = "group"
            group = next((group for group in self.groups.values() if group.get("source") == source), None)
            if group is None and kind == "group" and parent and same_name(name, display_name(self.groups[parent])):
                continue
            if group is None:
                if kind == "page":
                    name = self._page_label(parent, name, entry.get("page_url"))
                group = {"id": new_id(), "kind": kind, "name": name, "parent": parent, "order": self._next_order(parent),
                         "source": source}
                if kind in {"page", "site"}:
                    group["url"] = entry.get("page_url" if kind == "page" else "site_url") or ""
                if kind in {"page", "dialog", "window"}:
                    group["variable"] = self._variable(parent, group)
                self.groups[group["id"]] = group
            parent = group["id"]
        return parent

    def describe(self, page, facts, create=True):
        source = list(sources(group_path(page)))[-1][1]
        group = next((group for group in self.groups.values() if group.get("source") == source), None)
        if group is None and create:
            group = self.groups[self._place(page, group_path(page))]
        if group:
            group["facts"] = facts
        return group

    def _page_label(self, parent, name, url):
        above = [display_name(self.groups[parent])] if parent in self.groups else []
        used = [display_name(group) for group in self.groups.values() if group.get("parent") == parent] + above
        route = route_name(url or "")
        return f"{name} · {route}" if route and any(same_name(name, other) for other in used) else name

    def front(self, site):
        pages = [group for group in self.groups.values() if group.get("parent") == site["id"] and group.get("kind") == "page" and is_front(group.get("url"))] if site.get("kind") == "site" and not site.get("variable") else ()
        return min(pages, key=lambda page: (not is_home(page.get("url")), page["order"]), default=None)

    def carrier(self, node):
        site = self.groups.get(node.get("parent")) if node and node.get("kind") == "page" else None
        return site if site and self.front(site) is node else node

    def shown_tree(self):
        branches = self.tree()
        for site in [group for group in self.groups.values() if group.get("kind") == "site"]:
            if page := self.front(site):
                branches[page["id"]] = [*branches.get(page["id"], ()), *(node for node in branches.pop(site["id"]) if node is not page)]
                beside = branches[site.get("parent")]
                beside[beside.index(site)] = page
        return branches

    def shown_path(self, node):
        path = self.path_of(node)
        fronts = [self.front(group) if group.get("kind") == "site" else None for group in path]
        shown = [page or group for group, page in zip(path, fronts)]
        return [group for index, group in enumerate(shown) if group is not node and group not in shown[:index]]

    def shown_name(self, node):
        if not node.get("custom_name") and (site := self.carrier(node)) is not node:
            return display_name(site)
        name = display_name(node)
        if node.get("custom_name") or not self.is_group(node):
            return name
        parent = self.groups.get(node.get("parent"))
        if node.get("kind") == "page":
            name = page_name(name, node.get("url"))
            twins = [group for group in self.groups.values() if group is not node and group.get("parent") == node.get("parent")
                     and group.get("kind") == "page" and same_name(display_name(group), display_name(node))]
            route = route_name(node.get("url") or "")
            if route and (twins or parent and same_name(name, display_name(parent))) and not name.endswith(route):
                name = f"{name} · {route}"
            detail = fine_route(node.get("url") or "")
            if detail and any(route_name(group.get("url") or "") == route for group in twins):
                name = f"{name} {detail}"
        elif parent and same_name(name, display_name(parent)):
            name += tr(" bölümü")
        return name

    def _next_order(self, parent):
        return max((node["order"] for node in self._nodes() if node.get("parent") == parent), default=-1) + 1

    def _nodes(self):
        yield from self.groups.values()
        yield from self.items

    def _variable(self, parent, record):
        prefix = self._prefix(parent)
        name = short_key(display_name(record), "sayfa" if record.get("kind") == "page" else "nesne")
        if not prefix and name in reserved_names():
            name = "sayfa_" + name
        used = {node.get("variable") for node in self._nodes()}
        base, index = prefix + name, 2
        candidate = base
        while candidate in used:
            candidate, index = f"{base}_{index}", index + 1
        return candidate

    def find_live(self, entry):
        return self._tokens.get(token_key(entry))

    def node(self, identifier):
        return self.groups.get(identifier) or next((item for item in self.items if item["id"] == identifier), None)

    def is_group(self, node):
        return node["id"] in self.groups

    def children(self, parent=None):
        return sorted((node for node in self._nodes() if node.get("parent") == parent), key=lambda node: node["order"])

    def tree(self):
        branches = {}
        for node in self._nodes():
            branches.setdefault(node.get("parent"), []).append(node)
        for nodes in branches.values():
            nodes.sort(key=lambda node: node["order"])
        return branches

    def ancestors(self, identifier):
        chain = []
        while group := self.groups.get(identifier) or identifier and next((item for item in self.items if item["id"] == identifier), None):
            chain.insert(0, group)
            identifier = group.get("parent")
        return chain

    def path_of(self, node):
        return self.ancestors(node.get("parent"))

    def told_apart(self, paged=False):
        same, names = {}, {}
        for item in self.items:
            same.setdefault((folded(display_name(item)), item.get("page_url") if paged else ""), []).append(item)
        for items in same.values():
            if len(items) < 2:
                continue
            routes = {item["id"]: self.path_of(item) for item in items}
            words = {}
            for item in items:
                near, far = ([display_name(group) for group in reversed(routes[item["id"]]) if (group.get("kind") in {"page", "site"}) is wide] for wide in (False, True))
                words[item["id"]] = dict.fromkeys(word for word in (*near, *heading_above(item), *far) if not same_name(word, display_name(item)))
            shared = Counter(word for found in words.values() for word in found)
            items.sort(key=lambda item: [node["order"] for node in (*routes[item["id"]], item)])
            for number, item in enumerate(items, 1):
                word = next((word for word in words[item["id"]] if shared[word] == 1), "")
                names[item["id"]] = f"{display_name(item)} · {word}" if word else f"{display_name(item)} {number}"
        return names

    def descendants(self, node):
        branches, stack, found = self.tree(), [node["id"]], []
        while stack:
            for child in branches.get(stack.pop(), ()):
                found.append(child)
                stack.append(child["id"])
        return found

    def objects_under(self, node):
        return [item for item in (node, *self.descendants(node)) if item["id"] not in self.groups]

    def rename(self, name):
        name = name.strip()
        if not name:
            raise ProjectError(tr("Katalog adı boş olamaz."))
        self.name = name

    def aliases(self):
        return {item["id"]: item["variable"] for item in self.items}

    def rename_item(self, node, name):
        name = name.strip()
        if not name:
            raise ProjectError(tr("Ad boş olamaz."))
        if name != display_name(node):
            self._remember()
            node["custom_name"] = name

    def create_group(self, name=tr("Yeni grup"), target=None):
        parent, order = None, None
        if target:
            inside = self.is_group(target)
            parent = target["id"] if inside else target.get("parent")
            order = None if inside else target["order"] + 1
        self._remember()
        group = {"id": new_id(), "kind": "group", "name": name.strip() or tr("Yeni grup"), "parent": parent,
                 "order": self._next_order(parent)}
        self.groups[group["id"]] = group
        if order is not None:
            self._insert(group, parent, order)
        return group

    def tops(self, nodes):
        chosen = {node["id"] for node in nodes}
        return [node for node in nodes if not any(group["id"] in chosen for group in self.path_of(node))]

    def gather(self, nodes, name=tr("Yeni grup")):
        first = nodes[0]
        parent, order = first.get("parent"), first["order"]
        self._remember()
        identifier = new_id()
        group = self.groups[identifier] = {"id": identifier, "kind": "group", "name": name, "parent": parent, "order": 0}
        self._insert(group, parent, order)
        self._arrange(nodes, identifier)
        return group

    def dissolve(self, group):
        siblings, parent = self.children(group.get("parent")), group.get("parent")
        index = siblings.index(group)
        self._remember()
        self._arrange([*siblings[:index], *self.children(group["id"]), *siblings[index + 1:]], parent)
        if self.groups.pop(group["id"], None) is None:
            self.items = [item for item in self.items if item is not group]
            self._index()

    def sort(self, parent=None):
        siblings = self.children(parent)
        ordered = sorted(siblings, key=lambda node: (not self.is_group(node), ascii_key(self.shown_name(node), "x"), self.shown_name(node)))
        if ordered == siblings:
            return False
        self._remember()
        self._arrange(ordered, parent)
        return True

    def replace(self, entry, found, drop=True):
        self._remember()
        fresh = {**copy.deepcopy(found), "custom_name": display_name(entry)}
        fresh.pop("own", None)
        fresh.pop("project_id", None)
        fresh.update({field: entry[field] for field in ("id", "variable", "project_id", "parent", "order") if field in entry})
        self.items = [fresh if item is entry else item for item in self.items if item is not found or not drop]
        self._index()
        return fresh

    def join(self, nodes, kept):
        self._remember()
        looks = [{"name": node.get("name") or "", "locators": [spec for spec in node.get("locators") or () if not spec.get("fragile")][:2] or list(node.get("locators") or ())[:1]}
                 for node in nodes]
        title = both([display_name(node) for node in nodes[:2]])
        fresh = {node["id"]: keep_own({**copy.deepcopy(node), "also": [look for place, look in enumerate(looks) if place != index]}) for index, node in enumerate(nodes)}
        fresh[nodes[0]["id"]]["custom_name"] = title
        gone = {node["id"] for node in nodes[1:]} - {node["id"] for node in kept}
        self.items = [fresh.get(item["id"], item) for item in self.items if item["id"] not in gone]
        self._index()
        return [item for identifier, item in fresh.items() if identifier not in gone]

    def _index(self):
        self._known = {key: item for item in self.items for key in (*faces(item), fingerprint(item))}
        self._tokens = {token_key(item): item for item in self.items if item.get("token")}

    def remove(self, *nodes):
        self._remember()
        doomed = [item for node in self.tops(nodes) for item in (node, *self.descendants(node))]
        for item in doomed:
            if self.groups.pop(item["id"], None) is None:
                self.deleted.add(fingerprint(item))
                self._known.pop(fingerprint(item), None)
                self._tokens.pop(token_key(item), None)
        gone = {item["id"] for item in doomed}
        self.items = [item for item in self.items if item["id"] not in gone]
        return doomed

    def can_move(self, node, target, where):
        if target is None:
            return where == "into"
        if node is target or where == "into" and not self.is_group(target) and not self.is_family(target):
            return False
        destination = target["id"] if where == "into" else target.get("parent")
        return all(group["id"] != node["id"] for group in self.ancestors(destination))

    def move(self, node, target, where="after"):
        return self.move_all([node], target, where)

    def move_all(self, nodes, target, where="after"):
        nodes = self.tops(nodes)
        if not nodes or not all(self.can_move(node, target, where) for node in nodes):
            return False
        parent = target and target["id"] if where == "into" else target.get("parent")
        siblings = [item for item in self.children(parent) if not any(item is node for node in nodes)]
        index = len(siblings) if where == "into" else siblings.index(target) + (where == "after")
        updated = [*siblings[:index], *nodes, *siblings[index:]]
        if updated == self.children(parent):
            return False
        self._remember()
        self._arrange(updated, parent)
        return True

    def shift(self, node, direction):
        siblings = self.children(node.get("parent"))
        index = siblings.index(node) + direction
        return 0 <= index < len(siblings) and self.move(node, siblings[index], "after" if direction > 0 else "before")

    def indent(self, node):
        siblings = self.children(node.get("parent"))
        previous = next((item for item in reversed(siblings[:siblings.index(node)]) if self.is_group(item)), None)
        return previous is not None and self.move(node, previous, "into")

    def outdent(self, node):
        parent = self.groups.get(node.get("parent"))
        return parent is not None and self.move(node, self.carrier(parent), "after")

    def _insert(self, node, parent, order):
        siblings = [item for item in self.children(parent) if item is not node]
        index = sum(item["order"] < order for item in siblings)
        self._arrange([*siblings[:index], node, *siblings[index:]], parent)

    @staticmethod
    def _arrange(nodes, parent):
        for order, node in enumerate(nodes):
            node.update(parent=parent, order=order)

    def _snapshot(self):
        return {"groups": {key: dict(group) for key, group in self.groups.items()}, "items": list(self.items),
                "layout": {item["id"]: {field: item[field] for field in LAYOUT if field in item} for item in self.items},
                "deleted": set(self.deleted)}

    def _remember(self):
        self._past = [*self._past[1 - HISTORY_LIMIT:], self._snapshot()]
        self._future.clear()

    def adopt(self, other):
        self._remember()
        self._past[-1]["whole"] = True
        self.name, self.items, self.groups, self.deleted = other.name, other.items, other.groups, set(other.deleted)
        self._index()

    def _restore(self, state):
        known = {item["id"] for item in state["items"]}
        scanned = [] if state.get("whole") else [item for item in self.items if item["id"] not in known and not self.is_family(item) and fingerprint(item) not in state["deleted"]]
        variables = {node["id"]: node.get("variable") or "" for node in self.groups.values()}
        current = self.groups
        self.groups = {key: dict(group) for key, group in state["groups"].items()}
        for key, group in self.groups.items():
            if key in variables:
                self.apply_variables([(group, "", variables[key])])
        for item in scanned:
            parent = item.get("parent")
            while parent and parent not in self.groups and parent in current:
                self.groups[parent] = current[parent]
                parent = current[parent].get("parent")
        living = {item["id"]: item for item in self.items}
        for item in state["items"]:
            if (live := living.get(item["id"])) is not None and live is not item:
                item.update({field: live[field] for field in ("variable", "project_id") if field in live})
            for field in LAYOUT:
                item.pop(field, None)
            item.update(state["layout"][item["id"]])
        self.items = [*state["items"], *scanned]
        self.deleted = set(state["deleted"])
        known = {*self.groups, *(item["id"] for item in self.items)}
        for item in self.items:
            if item.get("parent") and item["parent"] not in known:
                item["parent"] = self._place(item, group_path(item))
                item["order"] = self._next_order(item["parent"])
        self._index()

    def undo(self):
        return self._travel(self._past, self._future)

    def redo(self):
        return self._travel(self._future, self._past)

    def _travel(self, origin, other):
        if not origin:
            return False
        state = origin.pop()
        other.append({**self._snapshot(), "whole": state.get("whole", False)})
        self._restore(state)
        return True

    @property
    def can_undo(self):
        return bool(self._past)

    @property
    def can_redo(self):
        return bool(self._future)

    def variable_changes(self, node, name):
        if not name.strip() and node.get("kind") in OPTIONAL_VARIABLE:
            return self._without_variable(node)
        parts = name.strip().split(".")
        if any(not part or ascii_key(part, "x") != part for part in parts):
            raise ProjectError(tr("Değişken adında küçük harf, rakam ve alt çizgi kullan. Ad bir harfle başlamalı."))
        if len(parts) == 1 and name.strip() in reserved_names():
            raise ProjectError(tr("{} adı Xtudio işlevlerine ayrılmış. Başka bir ad yaz.", name.strip()))
        name, old = ".".join(parts), node.get("variable") or ""
        changes = [(node, old, name)]
        if self.is_group(node) and not old:
            base = self._prefix(node.get("parent"))
            changes += [(child, child["variable"], f'{name}.{child["variable"].removeprefix(base)}')
                        for child in self.descendants(node) if child.get("variable")]
        elif self.is_group(node):
            changes += [(child, child["variable"], name + child["variable"][len(old):]) for child in self._nodes()
                        if (child.get("variable") or "").startswith(old + ".")]
        moving = {change[0]["id"] for change in changes}
        used = {item.get("variable") for item in self._nodes() if item["id"] not in moving}
        if clash := next((new for _, _, new in changes if new in used), None):
            raise ProjectError(tr("Bu değişken adı zaten kullanılıyor: {}", clash))
        return [change for change in changes if change[1] != change[2]]

    def _prefix(self, parent):
        return next((group["variable"] + "." for group in reversed(self.ancestors(parent)) if group.get("variable") and self.is_group(group)), "")

    def _without_variable(self, node):
        old = node.get("variable")
        if not old:
            return []
        base = self._prefix(node.get("parent"))
        inner = [(child, child["variable"], base + child["variable"][len(old) + 1:]) for child in self._nodes()
                 if (child.get("variable") or "").startswith(old + ".")]
        moving, names = {child["id"] for child, _, _ in inner} | {node["id"]}, [name for _, _, name in inner]
        used = {item.get("variable") for item in self._nodes() if item["id"] not in moving}
        if clash := next((name for name in names if name in used or names.count(name) > 1), None):
            raise ProjectError(tr("Bu değişken adı zaten kullanılıyor: {}", clash))
        return [(node, old, ""), *inner]

    def follows_name(self, node):
        return self.is_family(node) or self.is_group(node) and (bool(node.get("variable")) or node.get("kind") == "site")

    def variable_from_name(self, node):
        base = self._prefix(node.get("parent"))
        name = short_key(display_name(node), "sayfa")
        if not base and name in reserved_names():
            name = "sayfa_" + name
        family = {node["id"], *(child["id"] for child in self.descendants(node))}
        used = {item.get("variable") for item in self._nodes() if item["id"] not in family}
        candidate, index = base + name, 2
        while candidate in used:
            candidate, index = f"{base}{name}_{index}", index + 1
        return candidate

    @staticmethod
    def apply_variables(changes):
        for node, _, name in changes:
            if name:
                node["variable"] = name
            else:
                node.pop("variable", None)

    def document(self, convert_url=lambda url: url):
        def clean(record):
            return map_routes({key: copy.copy(value) for key, value in record.items() if key not in TRANSIENT}, convert_url)
        return {"version": VERSION, "name": self.name, "groups": [clean(group) for group in self.groups.values()],
                "entries": [clean(entry) for entry in self.items],
                "deleted": sorted(([convert_url(key[0]), *key[1:]] for key in self.deleted), key=str)}

    @classmethod
    def from_document(cls, data, convert_url=lambda url: url):
        if not isinstance(data, dict) or data.get("version") not in {1, VERSION} or not isinstance(data.get("entries"), list):
            raise ProjectError(tr("Geçerli bir Web Kataloğu dosyası seç."))
        catalog = cls()
        catalog.rename(str(data.get("name", "")))
        ids = set()
        for entry in data["entries"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or entry["id"] in ids:
                raise ProjectError(tr("Katalogda geçersiz veya yinelenen nesne kimliği var."))
            if not isinstance(entry.get("locators"), list):
                raise ProjectError(tr("Katalog nesnesinin seçici listesi geçersiz."))
            ids.add(entry["id"])
        entries = copy.deepcopy(data["entries"])
        if data["version"] == 1:
            catalog._convert(entries, convert_url)
        else:
            catalog._load(entries, copy.deepcopy(data), convert_url, ids)
        catalog._index()
        return catalog

    def _convert(self, entries, convert_url):
        from automation.inspection import suggest_key
        for entry in entries:
            entry["stem"] = ascii_key(entry.get("stem") or suggest_key(entry))
            map_routes(entry, convert_url)
            if entry.get("placement"):
                entry["placement"] = [(map_key(key, convert_url), label) for key, label in entry["placement"]]
        variables = legacy_aliases(self.name, entries)
        for entry in entries:
            parent = self._place(entry, legacy_path(entry))
            for field in ("placement", "stem"):
                entry.pop(field, None)
            entry.update(parent=parent, order=self._next_order(parent), variable=variables[entry["id"]])
            self.items.append(entry)

    def _load(self, entries, data, convert_url, ids):
        groups = data.get("groups")
        if not isinstance(groups, list):
            raise ProjectError(tr("Katalogdaki grup listesi geçersiz."))
        for group in groups:
            if (not isinstance(group, dict) or not isinstance(group.get("id"), str) or group["id"] in ids
                    or not isinstance(group.get("name"), str)):
                raise ProjectError(tr("Katalogda geçersiz veya yinelenen grup kimliği var."))
            ids.add(group["id"])
            self.groups[group["id"]] = map_routes(group, convert_url)
        for group in self.groups.values():
            seen, parent = {group["id"]}, group.get("parent")
            while parent in self.groups and parent not in seen:
                seen.add(parent)
                parent = self.groups[parent].get("parent")
            if parent is not None:
                group["parent"] = None
        self.items = [map_routes(entry, convert_url) for entry in entries]
        homes = {*self.groups, *(item["id"] for item in self.items if self.is_family(item) and isinstance(item.get("kin"), dict))}
        for index, node in enumerate(self._nodes()):
            if node.get("parent") not in homes or node.get("parent") == node["id"]:
                node["parent"] = None
            if type(node.get("order")) is not int:
                node["order"] = index
        for item in self.items:
            if not item.get("variable"):
                item["variable"] = self._variable(item["parent"], item)
        self.deleted = {(convert_url(key[0]), key[1], key[2], tuple(tuple(part) for part in key[3]), key[4])
                        for key in data.get("deleted", ()) if isinstance(key, list) and len(key) == 5}
