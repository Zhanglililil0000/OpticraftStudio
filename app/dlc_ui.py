"""DLC management and project dependency dialogs."""

from ui_language import ui_message, ui_text
import sqlite3
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHeaderView, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
)

from asset_library import identity
from beam_preferences import BeamPreferences, FEATURE
from catalog_ui import USER_DATA, add_row, table
from component_pack import load_pack
from dlc_support import BUILTIN_PACK_ID, BUILTIN_PACK_NAME, dlc_name


INSTALL_ERRORS = (OSError, ValueError, TypeError, KeyError, OverflowError, ImportError, RuntimeError,
                  BadZipFile, ParseError, sqlite3.Error)


def choose_dlc(catalog, parent, *, builtin_only=False):
    title = "Install or Replace Built-in DLC" if builtin_only else "Install Component DLC"
    filename, _ = QFileDialog.getOpenFileName(
        parent, ui_message(title), "", ui_message("Opticraft DLC (*.opticraft-dlc)"),
        options=QFileDialog.Option.DontUseNativeDialog,
    )
    if not filename:
        return None
    try:
        pack = load_pack(Path(filename))
        if builtin_only and identity(pack.manifest["pack_id"]) != BUILTIN_PACK_ID:
            raise ValueError(f"Choose a built-in package with ID {BUILTIN_PACK_ID}.")
        return pack.manifest, catalog.install_pack(pack)
    except INSTALL_ERRORS as error:
        QMessageBox.warning(parent, ui_text("Could Not Install DLC"), ui_message(str(error)))
        return None


FEATURE_ROW = ("feature", FEATURE)


class DlcManager(QDialog):
    changed = Signal()

    def __init__(self, catalog, parent, preferences=None):
        super().__init__(parent)
        self.catalog = catalog
        self.packages = {}
        self.setWindowTitle(ui_text("Manage DLCs"))
        self.resize(780, 415)
        layout = QVBoxLayout(self)
        install_actions = QHBoxLayout()
        self.install = QPushButton(ui_text("Install Model DLC…"))
        self.install.clicked.connect(self.install_package)
        install_actions.addWidget(self.install)
        feature = QPushButton(ui_text("Install / Update Feature…"))
        feature.clicked.connect(self.install_feature)
        install_actions.addWidget(feature)
        self.replace_builtin = QPushButton(ui_text("Install / Replace Built-in…"))
        self.replace_builtin.clicked.connect(lambda: self.install_package(builtin_only=True))
        install_actions.addWidget(self.replace_builtin)
        install_actions.addStretch()
        layout.addLayout(install_actions)

        self.listing = table(("DLC", "Package ID", "Type", "Status"))
        header = self.listing.horizontalHeader()
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.listing.itemSelectionChanged.connect(self.update_actions)
        layout.addWidget(self.listing, 1)

        actions = QHBoxLayout()
        self.toggle = QPushButton(ui_text("Disable"))
        self.toggle.clicked.connect(self.toggle_package)
        actions.addWidget(self.toggle)
        self.remove = QPushButton(ui_text("Remove DLC…"))
        self.remove.clicked.connect(self.remove_package)
        actions.addWidget(self.remove)
        actions.addStretch()
        layout.addLayout(actions)
        self.prefs = preferences or BeamPreferences(catalog.path.parent)

        footer = QHBoxLayout()
        self.status = QLabel()
        self.status.setProperty("role", "secondary")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        footer.addWidget(self.status, 1)
        close = QPushButton(ui_text("Close"))
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        layout.addLayout(footer)
        self.reload_packages()

    def selected_pack(self):
        item = self.listing.item(self.listing.currentRow(), 0)
        return item.data(USER_DATA) if item is not None else None

    def reload_packages(self, selected=None):
        selected = selected or self.selected_pack() or BUILTIN_PACK_ID
        self.packages = {BUILTIN_PACK_ID: None}
        self.packages.update((row["pack_id"], row) for row in self.catalog.installed_packs())
        with QSignalBlocker(self.listing):
            self.listing.setRowCount(0)
            for pack_id, package in self.packages.items():
                name = dlc_name(pack_id, package["name"], package["publisher"]) if package else BUILTIN_PACK_NAME
                status = ("Enabled" if package["enabled"] else "Disabled") if package else "Not installed"
                add_row(self.listing, (name, pack_id, "Model", status), pack_id, translated=(2, 3))
                if pack_id == selected:
                    self.listing.selectRow(self.listing.rowCount() - 1)
            if self.prefs.installed.is_file():
                add_row(self.listing, ("Beam Propagation", FEATURE, "Feature", self.prefs.state), FEATURE_ROW, translated=(0, 2, 3))
                if selected == FEATURE_ROW:
                    self.listing.selectRow(self.listing.rowCount() - 1)
        if self.listing.currentRow() < 0:
            self.listing.selectRow(0)
        self.update_actions()

    def update_actions(self):
        pack_id = self.selected_pack()
        package = self.packages.get(pack_id)
        if pack_id == FEATURE_ROW:
            state = self.prefs.state
            self.toggle.setText(ui_message("Disable" if state == "Enabled" else "Enable"))
            self.toggle.setEnabled(bool(self.prefs.local_version))
            self.remove.setEnabled(True)
            self.status.setText(ui_message(f"Beam Propagation v{self.prefs.local_version}" if self.prefs.local_version
                                else "Incompatible or damaged package. Install a compatible release or remove it."))
            return
        self.status.clear()
        self.toggle.setEnabled(package is not None)
        self.toggle.setText(ui_message("Disable" if package and package["enabled"] else "Enable"))
        self.remove.setEnabled(package is not None and pack_id != BUILTIN_PACK_ID)

    def notify_change(self, pack_id, message):
        self.reload_packages(pack_id)
        self.status.setText(ui_message(message))
        self.changed.emit()

    def install_package(self, *, builtin_only=False):
        result = choose_dlc(self.catalog, self, builtin_only=builtin_only)
        if result is None:
            return
        info, count = result
        pack_id = identity(info["pack_id"])
        name = dlc_name(pack_id, info.get("name"), info["publisher"])
        message = f"Installed {name} · {count} models." if count else f"{name} is installed."
        self.notify_change(pack_id, message)

    def install_feature(self):
        path, _ = QFileDialog.getOpenFileName(self, ui_text("Install Feature"), "",
                                              ui_message("Opticraft DLC (*.opticraft-dlc)"))
        if path:
            self.change_feature(source=Path(path))

    def change_feature(self, remove=False, source=None):
        try:
            ok = self.prefs.install(self, source) if source else self.prefs.change(self, remove)
        except INSTALL_ERRORS as error:
            QMessageBox.warning(self, ui_text("Feature DLC"), ui_message(str(error)))
            return
        if ok:
            self.notify_change(FEATURE_ROW, f"Beam Propagation · {self.prefs.state}")

    def toggle_package(self):
        if self.selected_pack() == FEATURE_ROW:
            self.change_feature()
            return
        pack_id = self.selected_pack()
        package = self.packages.get(pack_id)
        if package is None:
            return
        enabled = not package["enabled"]
        try:
            self.catalog.set_pack_enabled(pack_id, enabled)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, ui_text("Could Not Change DLC Status"), ui_message(str(error)))
            return
        name = dlc_name(pack_id, package["name"], package["publisher"])
        self.notify_change(pack_id, f"{'Enabled' if enabled else 'Disabled'} {name}.")

    def remove_package(self):
        if self.selected_pack() == FEATURE_ROW:
            if QMessageBox.question(self, ui_text("Remove Feature DLC"),
                                    ui_text("Remove the installed copy of Beam Propagation? Project data will be kept.")
                                    ) == QMessageBox.StandardButton.Yes:
                self.change_feature(remove=True)
            return
        pack_id = self.selected_pack()
        package = self.packages.get(pack_id)
        if pack_id == BUILTIN_PACK_ID or package is None:
            return
        name = dlc_name(pack_id, package["name"], package["publisher"])
        choice = QMessageBox.question(
            self, ui_text("Remove DLC"),
            ui_message(f"Remove {name} from Component Library?\n"
            "Project references and local CAD changes will be kept."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return
        try:
            self.catalog.remove_pack(pack_id)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, ui_text("Could Not Remove DLC"), ui_message(str(error)))
            return
        self.notify_change(BUILTIN_PACK_ID, f"Removed {name} from Component Library.")


class DlcRequirementsDialog(QDialog):
    def __init__(self, missing, parent):
        super().__init__(parent)
        self.setWindowTitle(ui_text("Project DLC Requirements"))
        self.resize(900, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(ui_text("Install or enable the following DLCs to restore the required models.")))
        self.listing = table(("DLC", "Status", "Required Models"))
        self.listing.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        for name, status, parts in missing:
            models = "\n".join(parts)
            add_row(self.listing, (name, status, models), translated=(1,))
            self.listing.item(self.listing.rowCount() - 1, 2).setToolTip(models)
        self.listing.resizeRowsToContents()
        layout.addWidget(self.listing, 1)
        actions = QHBoxLayout()
        actions.addStretch()
        manage = QPushButton(ui_text("Manage DLCs…"))
        manage.clicked.connect(self.accept)
        actions.addWidget(manage)
        close = QPushButton(ui_text("Continue"))
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
