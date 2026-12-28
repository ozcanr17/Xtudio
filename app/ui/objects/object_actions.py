from PySide6.QtWidgets import QApplication

from app.browser.object_info import BOOLEAN
from app.browser.site_notes import newest, site_report, site_rows
from app.projects.project import new_step, read_json
from app.browser.web_catalog import display_name, plain_spec
from app.projects.references import affected_tests
from automation.inspection import suggest_key
from automation.operations import registry, type_label
from automation.passwords import UNSET
from automation.steps import reach_of
from automation.errors import difference
from app.language import tr
from app.ui.components.widgets import text_value
from automation.messages import explain

TRANSIENT = {"also", "candidates", "locators", "token", "page_id", "value", "type", "pressed", "selected", "checked",
             "parent", "order", "custom_name", "variable", "own", "draft", "project_id", "seen_visible"}


def result_text(operation, value):
    if isinstance(value, dict) and "passed" in value:
        return tr("Kontrol geçti.") if value["passed"] else difference(value["expected"], value["actual"]) + "."
    if value is None or operation.topic == tr("Kullan") and operation.name != "gorseli_kaydet":
        return tr("İşlem tamamlandı.")
    if value == "":
        return tr("Boş")
    if isinstance(value, bool):
        return BOOLEAN[value]
    if isinstance(value, list) and value and isinstance(value[0], dict) and "label" in value[0]:
        return ", ".join(option["label"] for option in value)
    return text_value(value)


class Replacement:
    __slots__ = ("inspector", "identifier")

    def __init__(self, inspector, identifier):
        self.inspector, self.identifier = inspector, identifier

    def place(self):
        return None

    def receive_pick(self, entry):
        self.inspector.replace_object(self.identifier, entry)


class ObjectActions:
    def selection(self):
        entry, row = self.entry(), self.panel.locators.currentRow()
        if not entry or not 0 <= row < len(entry.get("candidates", [])):
            return None
        return {key: value for key, value in entry["candidates"][row].items() if key != "health"}

    def target_payload(self):
        entry, locator = self.entry(), self.selection()
        if not entry or not locator:
            return None
        return {"engine": self.engine, "locator": locator, "id": entry["id"],
                "alternatives": [item for item in entry.get("locators", []) if item != locator], **reach_of(entry),
                "scope": {key: entry.get(key) for key in ("page_id", "page_url")}}

    def highlight(self):
        self.act("highlight")

    def validate_locator(self):
        entry = self.entry()
        self.proving = (entry["id"], self.selection()) if entry else None
        self.act("validate")

    def add_locator(self, kind, value):
        entry, value = self.entry(), value.strip()
        if entry is None or not value:
            return
        if not self.connected:
            self.panel.show_match(tr("Denemek için önce sayfayı aç."))
            return
        frames = next((item["frames"] for item in entry.get("candidates") or () if item.get("frames")), None)
        spec = {"kind": kind, "value": value, **({"frames": frames} if frames else {})}
        places = [plain_spec(item) for item in entry.get("candidates") or ()]
        if spec not in places:
            entry["candidates"] = [{**spec, "health": {}}, *(entry.get("candidates") or ())]
            places.insert(0, spec)
            entry["draft"] = spec
        self.panel.show_technical(entry, True)
        self.panel.locators.setCurrentRow(places.index(spec))
        self.validate_locator()

    def proved(self, value):
        identifier, spec = self.proving or (None, None)
        self.proving = None
        entry = self.catalog.node(identifier) if identifier else None
        candidate = next((item for item in (entry or {}).get("candidates") or () if plain_spec(item) == spec), None)
        if candidate is None:
            return
        candidate["health"] = {key: value[key] for key in ("count", "unique") if key in value}
        own = entry.pop("draft", None) == spec
        if value.get("unique") and (own or spec not in entry.get("locators", ())):
            entry["locators"] = [spec, *(entry.get("locators") or ())] if own else [*(entry.get("locators") or ()), spec]
            if own:
                entry["own"] = [spec, *(item for item in entry.get("own") or () if item != spec)]
                self.renew_stored([entry])
            self.catalog_updated()
        if entry is self.entry():
            row = self.panel.locators.currentRow()
            self.panel.show_technical(entry, True)
            self.panel.locators.setCurrentRow(row)

    def pick_again(self):
        if entry := self.entry():
            self.pick_for(Replacement(self, entry["id"]))
            self.status.setText(tr("“{}” için sayfada yeni nesneye tıkla. Adı, değişkeni ve testlerdeki adımları değişmez.", display_name(entry)))

    def replace_object(self, identifier, found):
        entry = self.catalog.node(identifier)
        if entry is None or entry is found:
            self.status.setText(tr("Aynı nesneyi seçtin. Bilgileri tazelendi."))
            if entry:
                self.renew_stored([entry])
            return
        if not found.get("locators"):
            self.status.setText(tr("Bu öğe için benzersiz bir seçici bulunamadı. Yakınındaki başka bir öğeyi dene."), True)
            return
        used = self.project and affected_tests(self.project, [found])
        fresh = self.catalog.replace(entry, found, not used)
        self.renew_stored([fresh])
        self.catalog_edited(identifier)
        self.status.setText(tr("{} yeni nesneye bağlandı · Ctrl+Z ile geri al", display_name(fresh)))

    def renew_stored(self, entries):
        for entry in entries:
            link = self.project and self.project_links.get((self.project.root, entry["id"]))
            if link and entry.get("locators"):
                try:
                    relative, stored = self.project.lookup("objects", link)
                    self.project.save(relative, {**stored, "locator": entry["locators"][0], "alternatives": entry["locators"][1:], "metadata": self.details(entry)})
                except (KeyError, OSError, ValueError) as exc:
                    self.status.setText(explain(exc), True)
                else:
                    self.resources_changed.emit()

    def details(self, entry):
        metadata = {key: value for key, value in entry.items() if key not in TRANSIENT}
        if metadata.get("page_url"):
            metadata["page_url"] = self.replay_url(metadata["page_url"])
        return {**metadata, "name": display_name(entry)}

    def act(self, operation, params=None):
        if payload := self.target_payload():
            try:
                payload["timeout"] = self.timeout_seconds()
            except ValueError as exc:
                self.panel.show_result(explain(exc), True)
                return
            self.send("act", {**payload, "operation": operation, "params": params or {}})
            self.update_buttons()

    def request_info(self):
        self.info_wanted = True
        self.flush_info()

    def flush_info(self):
        ready = self.connected if self.engine == "web" else bool(self.window_choice.currentText().strip())
        if not self.info_wanted or not ready or self.pending or self.deferred_request or self.mode in {"record", "pick", "collect"}:
            return
        self.info_wanted = False
        if payload := self.target_payload():
            self.send("info", payload)

    def timeout_seconds(self):
        try:
            timeout = float(self.panel.timeout.text().replace(",", "."))
        except ValueError:
            raise ValueError(tr("En çok beklemeyi saniye olarak yaz.")) from None
        if not 0 < timeout <= 300:
            raise ValueError(tr("En çok bekleme 0 ile 300 saniye arasında olmalı."))
        return timeout

    def run_operation(self):
        node, operation = self.node(), self.panel.operation
        if self.entry() is None:
            self.run_group_operation(node, operation)
            return
        try:
            action, params = self.panel.form.build()
            timeout = self.timeout_seconds()
        except ValueError as exc:
            self.panel.show_result(explain(exc), True)
            return
        self.run_action(action, params, timeout)

    def run_action(self, action, params, timeout, purpose=""):
        self.run_purpose = purpose
        self.panel.show_result(tr("Çalışıyor…"))
        self.send("run", {**self.target_payload(), "action": action, "params": params, "timeout": timeout,
                          "project": str(self.project.root) if self.project else ""})
        self.update_buttons()

    def finished_operation(self, value):
        purpose, self.run_purpose = self.run_purpose, ""
        if purpose.startswith("reference:"):
            path = purpose.partition(":")[2]
            editor = self.panel.form.fields.get("referans")
            if editor:
                editor.set(path)
                editor.edited()
            self.panel.show_result(tr("Referans kaydedildi: {}", path))
            self.resources_changed.emit()
            return
        self.panel.show_result(result_text(self.panel.operation, value))
        self.request_info()

    def capture_reference(self):
        entry = self.entry()
        if not entry or not self.studio.ensure_project_for_objects():
            return
        path = f"images/{entry['variable'].replace('.', '_')}.png"
        self.run_action("object.screenshot", {"value": path}, 7, "reference:" + path)

    def group_operations(self, node):
        if node.get("kind") not in {"site", "page"} or self.engine != "web":
            return []
        return [registry()["sayfaya_git"], registry()["yeni_sekme_ac"]] + ([registry()["sayfa_basligini_oku"]] if node["kind"] == "page" else [])

    def group_rows(self, node):
        whole = self.catalog.carrier(node)
        objects = self.catalog.objects_under(whole)
        kinds = {}
        for item in objects:
            kinds[type_label(item)] = kinds.get(type_label(item), 0) + 1
        pages = sum(group.get("kind") == "page" for group in self.catalog.descendants(whole))
        address = next((key[5:] for key in reversed(node.get("source") or ()) if key.startswith("page:")), node.get("url", ""))
        return [(label, value) for label, value in (
            (tr("Adres"), self.replay_url(address)), (tr("Sayfa"), tr("{} sayfa tarandı", pages) if whole.get("kind") == "site" else ""),
            (tr("İçerik"), tr("{} nesne", len(objects))), (tr("Türler"), ", ".join(f"{count} {name.lower()}" for name, count in kinds.items())),
            *site_rows((newest(self.described(node)) or {}).get("facts"))) if value]

    def described(self, node):
        whole = self.catalog.carrier(node) if node else None
        nodes = [node, *(self.catalog.descendants(whole) if whole.get("kind") == "site" else ())] if whole else []
        return [item for index, item in enumerate(nodes) if item.get("facts") and item not in nodes[:index]]

    def copy_facts(self):
        QApplication.clipboard().setText(site_report(self.described(self.panel.node)))
        self.status.setText(tr("Site bilgileri kopyalandı. Bir mesaja yapıştırıp gönderebilirsin."))

    def group_address(self, node):
        return next((value for label, value in self.group_rows(node) if label == tr("Adres")), "")

    def run_group_operation(self, node, operation):
        if operation.name in {"sayfaya_git", "yeni_sekme_ac"}:
            try:
                address = self.panel.form.values().get("sayfa_adresi") or "about:blank"
            except ValueError:
                return
            self.url.setText(address)
            if operation.name == "yeni_sekme_ac" and self.connected:
                self.open_tab()
            else:
                self.open_browser()
        else:
            self.panel.show_result(node["name"])

    def _save(self, entry, locator=None, *, engine=None):
        engine = engine or self.engine
        choices = entry.get("locators", [])
        locator = locator or (choices[0] if choices else None)
        if locator not in choices:
            raise ValueError(tr("Tek nesneyle eşleşen bir seçici seç."))
        metadata = self.details(entry)
        existing = {item["key"].casefold(): (item["locator"], item.get("metadata", {}).get("page_url"))
                    for _, item in self.project.catalog(f"objects/{engine}")}
        key = base = entry.get("variable") or suggest_key(entry)
        identity, counter = (locator, metadata.get("page_url")), 2
        while key.casefold() in existing and existing[key.casefold()] != identity:
            key, counter = f"{base}_{counter}", counter + 1
        relative = self.project.capture_object(engine, key, locator, metadata, [other for other in choices if other != locator])
        stored = read_json(self.project.path(relative))
        self.project_links[self.project.root, entry["id"]] = stored["id"]
        if engine == "web" and entry.get("project_id") != stored["id"]:
            entry["project_id"] = stored["id"]
            self.catalog_timer.start()
            self.catalog_changed.emit()
        return stored

    def add_catalog_target(self, entry, engine="web"):
        stored = self._save(entry, engine=engine)
        self.resources_changed.emit()
        return stored

    def save_selected(self):
        if self.entry() and self.studio.ensure_project_for_objects():
            try:
                self._save(self.entry(), self.selection())
            except (OSError, ValueError) as exc:
                self.panel.show_result(explain(exc), True)
                return
            self.status.setText(tr("Nesne projeye kaydedildi."))
            self.resources_changed.emit()

    def built_step(self, target, **details):
        entry = self.entry() or {}
        action, params = self.panel.form.build()
        if entry.get("sensitive") and action in {"object.write", "object.append"} and not str(params.get("value", "")).startswith("${"):
            params["value"] = UNSET
        return new_step(action, target, params, timeout=self.timeout_seconds(), **details)

    def add_to_test(self):
        entry = self.entry()
        if self.node() is None or not self.studio.ensure_project_for_objects():
            return
        try:
            step = self.built_step("")
            if entry:
                step["target"] = self._save(entry, self.selection())["id"]
                self.resources_changed.emit()
            source = None
            if entry and self.engine == "web" and self.connected_url and self.start_page_wanted():
                source = {"browser": self.browser_channel, "url": self.replay_url(entry.get("page_url") or self.connected_url)}
            if self.studio.add_steps([step], source):
                self.panel.show_result(tr("Adım eklendi: {}", self.test_name))
        except (OSError, ValueError) as exc:
            self.panel.show_result(explain(exc), True)

    def add_to_draft(self):
        entry, payload = self.entry(), self.target_payload()
        if not payload or self.engine != "web":
            return
        try:
            page = {"metadata": {"page_url": self.replay_url(entry.get("page_url") or self.connected_url)}}
            step = self.built_step({**{key: payload[key] for key in ("engine", "locator", "alternatives", "reach", "look") if key in payload}, **page},
                                   catalog_id=entry["id"], object_name=display_name(entry))
            self.studio.recording_page.append_step(step)
            self.panel.show_result(tr("Taslağa eklendi. Kayıt ekranında görebilirsin."))
        except (KeyError, ValueError) as exc:
            self.panel.show_result(explain(exc), True)

    def pick_for(self, panel):
        active = self.picking_for == panel
        self.picking_for = None if active else panel
        self.picking_page = self.studio.pages.currentWidget()
        if active == (self.mode == "pick"):
            self.request_capture("pick", None if active else panel.place())
        self.picking_changed.emit()
        self.check_picking()

    def picking_finished(self, entry=None):
        panel, self.picking_for = self.picking_for, None
        if panel is None:
            return
        self.picking_changed.emit()
        if entry:
            self.studio.pages.setCurrentWidget(self.picking_page)
            self.studio.raise_()
            self.studio.activateWindow()
            panel.receive_pick(entry)

    def check_picking(self):
        if self.picking_for and not self.pending and self.mode != "pick" and not self.capture_after_open:
            self.picking_finished()
