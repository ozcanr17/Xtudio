from pathlib import Path

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog

from app.projects.project import ProjectError, read_json, write_json
from app.projects.references import affected_tests, rename_in_code
from app.browser.web_catalog import WebCatalog, display_name
from automation.operations import TYPES, element_type
from app.language import tr
from app.ui.objects.catalog_tree import NODE
from app.ui.components.sheet import ask, prompt_text
from app.ui.components.widgets import Menu, show_fold, table_cell

KINDS = {"site": tr("Site"), "page": tr("Sayfa"), "frame": tr("Çerçeve"), "dialog": tr("Site içi pencere"), "window": tr("Pencere"), "group": tr("Grup")}
GLYPHS = {"site": "site", "page": "page", "frame": "frame", "dialog": "dialog", "window": "dialog"}
SHIFTS = {"up": ("shift", -1), "down": ("shift", 1), "indent": ("indent",), "outdent": ("outdent",)}


class CatalogEditing:
    def bind_tree(self):
        self.navigation.can_drop = lambda source, target, where: self.catalog.can_move(
            self.catalog.node(source), self.catalog.node(target), where)
        self.navigation.moved.connect(self.move_object)
        self.navigation.renamed.connect(self.rename_node)
        self.navigation.removal.connect(lambda identifier: self.remove_object(self.catalog.node(identifier)))
        self.navigation.shifted.connect(self.shift_object)

    def node(self):
        item = self.navigation.currentItem()
        return self.catalog.node(item.data(0, NODE)) if item and item.isSelected() else self.entry()

    def reveal(self, identifier):
        item = self.navigation.nodes.get(identifier)
        if item is None:
            return False
        self.filter.clear()
        self.navigation.clearSelection()
        self.navigation.setCurrentItem(item)
        self.navigation.scrollToItem(item)
        return True

    def catalog_updated(self):
        if self.engine == "web" and self.project:
            self.catalog_timer.start()
        self.catalog_changed.emit()

    def persist_catalog(self):
        if self.project and self.catalog_writable:
            try:
                self.project.save("configuration/web_catalog.json", self.web_catalog.document(self.replay_url))
            except (OSError, ValueError) as exc:
                self.status.setText(tr("Katalog kaydedilemedi · {}", exc))

    def flush_catalog(self):
        if self.catalog_timer.isActive():
            self.catalog_timer.stop()
            self.persist_catalog()

    def catalog_edited(self, selected_id=None):
        self.rebuild_catalog(selected_id)
        self.refresh_recording_aliases()
        self.catalog_updated()

    def catalog_menu(self, point):
        if item := self.navigation.itemAt(point):
            self.navigation.setCurrentItem(item)
        self.build_catalog_menu().exec(self.navigation.viewport().mapToGlobal(point))

    def open_catalog_menu(self):
        self.build_catalog_menu().exec(self.extra_controls.mapToGlobal(self.extra_controls.rect().bottomLeft()))

    def build_catalog_menu(self):
        menu, node = Menu(parent=self), self.node()

        def add(label, callback, enabled=True, shortcut=None):
            action = menu.addAction(label, callback)
            action.setEnabled(bool(enabled))
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))

        add(tr("Yeni grup"), self.create_group)
        add(tr("Yeniden adlandır"), self.navigation.rename_current, node, "F2")
        add(tr("Yukarı taşı"), lambda: self.shift_object(node["id"], "up"), node, "Alt+Up")
        add(tr("Aşağı taşı"), lambda: self.shift_object(node["id"], "down"), node, "Alt+Down")
        add(tr("Üstündeki gruba al"), lambda: self.shift_object(node["id"], "indent"), node, "Alt+Right")
        add(tr("Gruptan çıkar"), lambda: self.shift_object(node["id"], "outdent"), node, "Alt+Left")
        add(tr("Sil"), lambda: self.remove_object(node), node, "Delete")
        menu.addSeparator()

        menu.addAction(self.hidden_items)
        table = menu.addAction(tr("Tablo görünümü"), self.toggle_results_view)
        table.setCheckable(True)
        table.setChecked(self.table_view)
        add(tr("Dalları genişlet"), lambda: self.spread(True))
        add(tr("Dalları daralt"), lambda: self.spread(False))
        menu.addSeparator()
        add(tr("Nesneyi projeye kaydet"), self.save_selected, self.selection() is not None)
        add(tr("Katalog adını değiştir…"), self.rename_catalog)
        add(tr("Katalog aç…"), self.load_catalog)
        add(tr("Kataloğu dışa aktar…"), self.export_catalog)
        return menu

    def undo_catalog(self):
        if self.catalog.undo():
            self.catalog_edited()

    def redo_catalog(self):
        if self.catalog.redo():
            self.catalog_edited()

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
            self.status.setText(str(exc))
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
            self.panel.show_result(str(exc), True)
            self.status.setText(str(exc), True)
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

    def remove_object(self, node=None):
        node = node or self.node()
        if not node or not self.confirm_removal(node):
            return
        self.catalog.remove(node)
        self.catalog_edited()
        self.status.setText(tr("{} silindi · Ctrl+Z ile geri al", display_name(node)))

    def confirm_removal(self, node):
        records = [node, *self.catalog.descendants(node)]
        if self.project:
            self.studio.save_all()
        tests = affected_tests(self.project, records) if self.project else []
        if not tests:
            return True
        return ask(self, tr("Nesneyi sil"), tr("{} {} testte kullanılıyor.", display_name(node), len(tests)), tr("Yine de sil"), tr("Vazgeç"), danger=True,
                   detail="\n".join(name for _, name in tests[:8]) + ("\n…" if len(tests) > 8 else "") + tr("\n\nTestlerin kayıtlı adımları değişmez."))

    def move_object(self, source, target, where):
        if self.catalog.move(self.catalog.node(source), self.catalog.node(target), where):
            self.catalog_edited(source)

    def shift_object(self, identifier, direction):
        method, *arguments = SHIFTS[direction]
        if getattr(self.catalog, method)(self.catalog.node(identifier), *arguments):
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
            if catalog:
                self.catalog = catalog
                if self.engine == "web":
                    self.web_catalog = catalog
                self.navigation.forget()
                self.catalog_edited()

    def describe(self, node):
        if self.catalog.is_group(node):
            kind = node["kind"]
            return self.catalog.shown_name(node), KINDS.get(kind, tr("Grup")), node.get("variable") or "", GLYPHS.get(kind, "group"), True
        return display_name(node), self.item_type(node), node["variable"], TYPES[element_type(node)][1], False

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
            self.navigation.sync(self.catalog.tree(), self.describe)
            self.items_by_id = {entry["id"]: self.navigation.nodes[entry["id"]] for entry in self.entries}
            self.results.clearSelection()
            self.results.setCurrentCell(-1, -1)
            self.results.setRowCount(len(self.entries))
            names = {key: self.catalog.shown_name(group) for key, group in self.catalog.groups.items()}
            for row, entry in enumerate(self.entries):
                self.items_by_id[entry["id"]].setData(0, NODE + 2, row)
                path = " › ".join(names[group["id"]] for group in self.catalog.path_of(entry))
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
