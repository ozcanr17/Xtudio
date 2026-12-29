from pathlib import Path

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog

from app.projects.project import ProjectError, read_json, set_aside, write_json
from app.projects.sites import site_of
from app.projects.references import affected_tests, rename_in_code
from app.browser.web_catalog import WebCatalog, display_name, engine_of
from automation.operations import TYPES, element_type
from app.language import tr
from app.ui.objects.catalog_tree import NODE
from app.ui.components.sheet import ask, choose, prompt_text
from app.ui.components.widgets import Menu, show_fold, table_cell
from automation.messages import explain

KINDS = {"site": tr("Site"), "page": tr("Sayfa"), "frame": tr("Çerçeve"), "dialog": tr("Site içi pencere"), "window": tr("Pencere"), "group": tr("Grup")}
GLYPHS = {"site": "site", "page": "page", "frame": "frame", "dialog": "dialog", "window": "dialog"}
SHIFTS = {"up": ("shift", -1), "down": ("shift", 1), "indent": ("indent",), "outdent": ("outdent",)}
PRESSABLE = {"button", "link", "tab", "menuitem", "switch", "generic"}


class CatalogEditing:
    def bind_tree(self):
        self.navigation.can_drop = lambda source, target, where: self.catalog.can_move(self.catalog.carrier(self.catalog.node(source)), self.drop_place(target, where), where)
        self.navigation.moved.connect(self.move_object)
        self.navigation.renamed.connect(self.rename_node)
        self.navigation.removal.connect(self.remove_object)
        self.navigation.shifted.connect(self.shift_object)

    def drop_place(self, target, where):
        found = self.catalog.node(target)
        return found if where == "into" else self.catalog.carrier(found)

    def node(self):
        item = self.navigation.currentItem()
        return self.catalog.node(item.data(0, NODE)) if item and item.isSelected() else self.entry()

    def nodes(self):
        found = [self.catalog.node(item.data(0, NODE)) for item in self.navigation.chosen()]
        return [node for node in found if node] or [node for node in (self.node(),) if node]

    def select_nodes(self, identifiers):
        items = [self.navigation.nodes[identifier] for identifier in identifiers if identifier in self.navigation.nodes]
        if len(items) > 1:
            with QSignalBlocker(self.navigation):
                for item in items:
                    item.setSelected(True)
            self.update_buttons()

    def reveal(self, identifier):
        node = self.catalog.node(identifier)
        item = self.navigation.nodes.get(identifier) or node and self.navigation.nodes.get((self.catalog.front(node) or node)["id"])
        if item is None:
            return False
        self.filter.clear()
        self.navigation.clearSelection()
        self.navigation.setCurrentItem(item)
        self.navigation.scrollToItem(item)
        return True

    def catalog_updated(self):
        if self.project:
            self.catalog_timer.start()
        self.catalog_changed.emit()

    def persist_catalog(self):
        if self.project and self.catalog_writable:
            try:
                self.project.save("configuration/web_catalog.json", self.catalog.document(self.replay_url))
            except (OSError, ValueError) as exc:
                self.status.setText(tr("Katalog kaydedilemedi · {}", exc))
        elif self.project:
            self.warn_catalog()

    def warn_catalog(self):
        text = tr("Nesne kataloğu okunamadı, yeni nesneler kaydedilmiyor. Düzeltmek için tıkla.")
        self.studio.footer.message(text, 0, True, place=self.repair_catalog)

    def repair_catalog(self):
        if self.project is None or self.catalog_writable:
            return
        answer = choose(self, tr("Nesne kataloğu okunamadı"), tr("Yeniden başlatırsan bozuk dosya yedeklenir ve boş bir katalog açılır. Testlerin ve adımlardaki nesnelerin değişmez."),
                        (("new", tr("Yedekle ve yeniden başlat")), ("", tr("Şimdilik bırak"))), detail=self.catalog_problem, glyph="warning", role="logo")
        path = self.project.path("configuration/web_catalog.json")
        if answer == "new" and self.studio.call(lambda: not path.is_file() or set_aside(path)):
            self.catalog_writable = True
            self.persist_catalog()
            self.status.setText("")
            self.studio.footer.message(tr("Katalog yeniden başlatıldı, bozuk dosya aynı klasörde yedeklendi."), 8000)

    def flush_catalog(self):
        if self.catalog_timer.isActive():
            self.catalog_timer.stop()
            self.persist_catalog()

    def catalog_edited(self, selected_id=None):
        self.rebuild_catalog(selected_id)
        self.refresh_recording_aliases()
        self.catalog_updated()

    def catalog_menu(self, point):
        item = self.navigation.itemAt(point)
        if item and not item.isSelected():
            self.navigation.setCurrentItem(item)
        self.build_catalog_menu().exec(self.navigation.viewport().mapToGlobal(point))

    def open_catalog_menu(self):
        self.build_catalog_menu().exec(self.extra_controls.mapToGlobal(self.extra_controls.rect().bottomLeft()))

    def build_catalog_menu(self):
        menu, node, nodes = Menu(parent=self), self.node(), self.nodes()
        single = node if len(nodes) < 2 else None
        entry = self.entry() if single else None

        def add(label, callback, enabled=True, shortcut=None, place=menu):
            action = place.addAction(label, callback)
            action.setEnabled(bool(enabled))
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))

        add(tr("Yeni grup"), self.create_group)
        if len(nodes) > 1:
            add(tr("Seçilenleri grupla"), self.group_chosen)
            add(tr("Tek nesne olarak birleştir"), lambda: self.join_chosen(), self.joinable(nodes))
        add(tr("Yeniden adlandır"), self.navigation.rename_current, single, "F2")
        moving = menu.addMenu(tr("Taşı"))
        moving.setEnabled(bool(nodes))
        for label, direction, shortcut in ((tr("Yukarı"), "up", "Alt+Up"), (tr("Aşağı"), "down", "Alt+Down"),
                                           (tr("Üstündeki gruba"), "indent", "Alt+Right"), (tr("Grubun dışına"), "outdent", "Alt+Left")):
            add(label, lambda way=direction: self.shift_object(node["id"], way), single, shortcut, moving)
        moving.addSeparator()
        moving.aboutToShow.connect(lambda: self.fill_groups(moving, nodes))
        parent = node["id"] if node and self.catalog.is_group(node) else node.get("parent") if node else None
        add(tr("Ada göre sırala"), lambda: self.sort_nodes(parent), len(nodes) < 2 and self.catalog.children(parent))
        if entry and self.groupable(entry):
            add(tr("Benzerleriyle grupla ({})", entry["kin"]["count"]), self.group_alike)
        if single and (self.catalog.is_group(node) or self.catalog.is_family(node)):
            add(tr("Grubu dağıt, içindekiler kalsın"), lambda: self.dissolve_group(node))
        add(tr("{} nesneyi sil", len(nodes)) if len(nodes) > 1 else tr("Sil"), self.remove_object, nodes, "Delete")
        menu.addSeparator()
        if entry and not self.catalog.is_family(entry):
            add(tr("Sayfada yeniden seç") if self.shown_engine() == "web" else tr("Pencerede yeniden seç"), self.pick_again, not self.busy())
        if single and self.project:
            used = menu.addMenu(tr("Kullanan testler"))
            used.aboutToShow.connect(lambda: self.fill_tests(used, node))
        add(tr("Nesneyi projeye kaydet"), self.save_selected, entry and self.selection() is not None)
        menu.addSeparator()
        add(tr("Geri al"), self.undo_catalog, self.catalog.can_undo, "Ctrl+Z")
        add(tr("Yinele"), self.redo_catalog, self.catalog.can_redo, "Ctrl+Y")
        menu.addSeparator()

        menu.addAction(self.hidden_items)
        table = menu.addAction(tr("Tablo görünümü"), self.toggle_results_view)
        table.setCheckable(True)
        table.setChecked(self.table_view)
        add(tr("Dalları genişlet"), lambda: self.spread(True))
        add(tr("Dalları daralt"), lambda: self.spread(False))
        menu.addSeparator()
        whole = menu.addMenu(tr("Katalog"))
        add(tr("Adını değiştir…"), self.rename_catalog, place=whole)
        add(tr("Dosyadan aç…"), self.load_catalog, place=whole)
        add(tr("Dışa aktar…"), self.export_catalog, place=whole)
        return menu

    def fill_groups(self, menu, nodes):
        if menu.property("filled"):
            return
        menu.setProperty("filled", True)

        def offer(label, target):
            if any(node.get("parent") != (target and target["id"]) for node in nodes) and all(self.catalog.can_move(node, target, "into") for node in nodes):
                menu.addAction(label, lambda: self.move_object([node["id"] for node in nodes], target["id"] if target else "", "into"))

        nodes, branches = [self.catalog.carrier(node) for node in nodes], self.catalog.shown_tree()

        def walk(parent, depth):
            for group in branches.get(parent, ()):
                if self.catalog.is_group(group):
                    offer("    " * depth + self.catalog.shown_name(group).replace("&", "&&"), group)
                    walk(group["id"], depth + 1)
        offer(tr("Hiçbir gruba"), None)
        walk(None, 0)

    def fill_tests(self, menu, node):
        menu.clear()
        self.studio.save_all()
        tests = affected_tests(self.project, [node, *self.catalog.descendants(node)])
        for relative, name in tests:
            menu.addAction(name.replace("&", "&&"), lambda path=relative: self.studio.open_editor(path))
        if not tests:
            menu.addAction(tr("Hiçbir testte kullanılmıyor")).setEnabled(False)

    def group_chosen(self):
        nodes = self.catalog.tops(self.nodes())
        group = self.catalog.gather([self.catalog.carrier(node) for node in nodes])
        self.catalog_edited(group["id"])
        self.navigation.rename_current()

    def joinable(self, nodes):
        return all(engine_of(node) == "web" for node in nodes) and 1 < len(nodes) < 7 and not any(self.catalog.is_group(node) or self.catalog.is_family(node) or not node.get("locators") for node in nodes) and \
            len({(site_of(node.get("page_url") or ""), "" if node.get("role") in PRESSABLE else node.get("role")) for node in nodes}) == 1

    def groupable(self, entry):
        return engine_of(entry) == "web" and (entry.get("kin") or {}).get("count", 0) > 1 and not self.catalog.is_family(entry) and self.catalog.home_of(entry) is None

    def group_alike(self):
        entry = self.entry()
        if not entry or not self.groupable(entry):
            return
        home = self.catalog.gather_alike(entry, tr("Benzerler"))
        if self.project:
            self.add_catalog_target(home)
        self.catalog_edited(home["id"])
        self.status.setText(tr("Benzerleri tek satırda toplandı. İçindekiler yerinde, satırı açınca görürsün · Ctrl+Z ile geri al"))
        self.navigation.rename_current()

    def join_states(self):
        if entry := self.entry():
            self.join_chosen([entry, *self.catalog.states(entry)])

    def join_chosen(self, nodes=None):
        nodes = nodes or self.nodes()
        if not self.joinable(nodes):
            return
        if self.project:
            self.studio.save_all()
        used = [node for node in nodes[1:] if self.project and affected_tests(self.project, [node])]
        fresh = self.catalog.join(nodes, used)
        self.renew_stored(fresh)
        self.catalog_edited(fresh[0]["id"])
        self.status.setText(tr("Birleşti. “{}” {} hâliyle de tanınıyor. Kısa bir ad yazabilirsin · Ctrl+Z ile geri al", display_name(fresh[0]), len(nodes)))
        self.navigation.rename_current()

    def dissolve_group(self, group):
        self.catalog.dissolve(group)
        self.catalog_edited()
        self.status.setText(tr("{} dağıtıldı, içindekiler yerinde · Ctrl+Z ile geri al", display_name(group)))

    def sort_nodes(self, parent):
        if self.catalog.sort(parent):
            self.catalog_edited()

    def travel_catalog(self, move):
        before = {id(entry) for entry in self.catalog.items}
        if move():
            self.renew_stored([entry for entry in self.catalog.items if id(entry) not in before])
            self.catalog_edited()

    def undo_catalog(self):
        self.travel_catalog(self.catalog.undo)

    def redo_catalog(self):
        self.travel_catalog(self.catalog.redo)

    def rename_catalog(self):
        name, accepted = prompt_text(self, tr("Katalog adı"), tr("Yeni ad"), self.catalog.name)
        if accepted and name.strip():
            self.catalog.rename(name)
            self.catalog_edited()

    def create_group(self):
        group = self.catalog.create_group(target=self.node())
        self.catalog_edited(group["id"])
        self.navigation.rename_current()

    def rename_node(self, identifier, name):
        node = self.catalog.node(identifier)
        if name == self.catalog.shown_name(node):
            return
        try:
            self.catalog.rename_item(node, name)
        except ProjectError as exc:
            self.status.setText(explain(exc))
        else:
            if self.catalog.follows_name(node):
                self.change_variable(node, self.catalog.variable_from_name(node))
                return
        self.catalog_edited(identifier)

    def rename_object(self):
        if node := self.node():
            self.change_variable(node, self.panel.key.text())

    def rename_shown(self):
        if node := self.node():
            self.rename_node(node["id"], self.panel.label.text())

    def change_variable(self, node, wanted):
        try:
            changes = self.catalog.variable_changes(node, wanted)
            if changes and self.project and not self.studio.save_all():
                return
            for record, _, name in changes:
                if self.catalog.is_group(record):
                    continue
                link = self.project and self.project_links.get((self.project.root, record["id"]))
                if link:
                    self.project.rename_object_key(link, name)
            files = rename_in_code(self.project, [change[1:] for change in changes if change[1] and change[2]]) if changes and self.project else []
        except (OSError, ValueError) as exc:
            self.panel.show_result(explain(exc), True)
            self.status.setText(explain(exc), True)
            return
        self.catalog.apply_variables(changes)
        self.catalog_edited(node["id"])
        self.studio.reload_editors(files)
        self.resources_changed.emit()
        if changes:
            text = tr("{} değişken adı güncellendi", len(changes)) if len(changes) > 1 else tr("Değişken adı güncellendi")
            self.status.setText(tr("{} · {} kod dosyası", text, len(files)) if files else text)

    def copy_alias(self):
        node = self.node()
        if node and node.get("variable"):
            QApplication.clipboard().setText(node["variable"])

    def remove_object(self, *nodes):
        nodes = nodes or self.nodes()
        carried = [self.catalog.carrier(node) for node in nodes]
        if not nodes or not self.confirm_removal(*carried):
            return
        self.catalog.remove(*carried)
        self.catalog_edited()
        self.status.setText(tr("{} silindi · Ctrl+Z ile geri al", self.called(nodes)))

    @staticmethod
    def called(nodes):
        return display_name(nodes[0]) if len(nodes) == 1 else tr("{} nesne", len(nodes))

    def confirm_removal(self, *nodes):
        records = [record for node in nodes for record in (node, *self.catalog.descendants(node))]
        if self.project:
            self.studio.save_all()
        tests = affected_tests(self.project, records) if self.project else []
        if not tests:
            return True
        return ask(self, tr("Nesneyi sil"), tr("{} {} testte kullanılıyor.", self.called(nodes), len(tests)), tr("Yine de sil"), tr("Vazgeç"), danger=True,
                   detail="\n".join(name for _, name in tests[:8]) + ("\n…" if len(tests) > 8 else "") + tr("\n\nTestlerin kayıtlı adımları değişmez."))

    def move_object(self, sources, target, where):
        nodes = [self.catalog.carrier(node) for node in map(self.catalog.node, sources) if node]
        if self.catalog.move_all(nodes, self.drop_place(target, where), where):
            self.catalog_edited(sources[0])
            self.select_nodes(sources)

    def shift_object(self, identifier, direction):
        method, *arguments = SHIFTS[direction]
        if getattr(self.catalog, method)(self.catalog.carrier(self.catalog.node(identifier)), *arguments):
            self.catalog_edited(identifier)

    def refresh_recording_aliases(self):
        if page := getattr(self.studio, "recording_page", None):
            page.refresh(editor=False)

    def export_catalog(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Kataloğu dışa aktar"), self.catalog.name + ".json", "JSON (*.json)")
        if path:
            self.studio.call(lambda: write_json(Path(path), self.catalog.document()))

    def load_catalog(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Katalog aç"), "", "JSON (*.json)")
        if path:
            catalog = self.studio.call(lambda: WebCatalog.from_document(read_json(Path(path))))
            if catalog and (not self.catalog.items or ask(self, tr("Kataloğu değiştir"), tr("Katalogdaki {} nesnenin yerine dosyadaki {} nesne gelsin mi?", len(self.catalog.items), len(catalog.items)),
                                                          tr("Değiştir"), tr("Vazgeç"), detail=tr("Ctrl+Z ile geri alabilirsin."))):
                self.catalog.adopt(catalog)
                self.navigation.forget()
                self.catalog_edited()
                self.studio.footer.message(tr("Katalog dosyadan açıldı. Ctrl+Z ile geri alabilirsin."), 8000)

    def describe(self, node):
        if self.catalog.is_group(node):
            kind = self.catalog.carrier(node)["kind"]
            return self.catalog.shown_name(node), KINDS.get(kind, tr("Grup")), node.get("variable") or "", GLYPHS.get(kind, "group"), True
        return display_name(node), self.item_type(node) + (f' ({node["kin"]["count"]})' if self.catalog.is_family(node) else ""), node["variable"], TYPES[element_type(node)][1], False

    def branches(self):
        return [item for item in self.navigation.nodes.values() if item.childCount()]

    def fold_all(self):
        self.spread(not any(item.isExpanded() for item in self.branches()))

    def spread(self, opened):
        for item in self.branches():
            item.setExpanded(opened)
        self.update_fold()

    def update_fold(self, *_):
        branches = self.branches()
        show_fold(self.fold_btn, any(item.isExpanded() for item in branches), bool(branches))

    def rebuild_catalog(self, selected_id=None):
        previous = self.node() if self.entries else None
        selected_id = selected_id or (previous["id"] if previous else None)
        scrollbar = self.navigation.verticalScrollBar()
        scroll = scrollbar.value()
        if self.shown_catalog is not self.catalog:
            self.navigation.forget()
            self.shown_catalog = self.catalog
        self.entries = self.catalog.items[:]
        self.aliases = self.catalog.aliases()
        chosen = None
        with QSignalBlocker(self.navigation), QSignalBlocker(self.results):
            self.navigation.sync(self.catalog.shown_tree(), self.describe)
            self.items_by_id = {entry["id"]: self.navigation.nodes[entry["id"]] for entry in self.entries}
            self.results.clearSelection()
            self.results.setCurrentCell(-1, -1)
            self.results.setRowCount(len(self.entries))
            names = {key: self.catalog.shown_name(group) for key, group in self.catalog.groups.items()}
            for row, entry in enumerate(self.entries):
                self.items_by_id[entry["id"]].setData(0, NODE + 2, row)
                path = " › ".join(names.get(group["id"]) or display_name(group) for group in self.catalog.shown_path(entry))
                for column, value in enumerate((display_name(entry), self.item_type(entry), self.item_state(entry), path)):
                    cell = self.results.item(row, column)
                    if cell is None:
                        self.results.setItem(row, column, table_cell(value))
                    elif cell.text() != value:
                        cell.setText(value)
                        cell.setToolTip(value)
                if entry["id"] == selected_id:
                    chosen = row
            self.navigation.clearSelection()
            if chosen is not None:
                self.results.selectRow(chosen)
            elif selected_id in self.navigation.nodes:
                self.navigation.setCurrentItem(self.navigation.nodes[selected_id])
        self.rebuild_roles()
        self.filter_rows(self.filter.text())
        self.selected()
        self.update_fold()
        scrollbar.setValue(scroll)
