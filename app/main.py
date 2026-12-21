"""OpticraftStudio desktop application and project actions."""

from ui_language import ui_message, ui_text, configure_language, add_language_menu
import argparse
import json
import re
import sqlite3
import sys
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QLocale, QSignalBlocker, QSize, Qt, QStandardPaths, QTimer
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut, QSurfaceFormat, QUndoStack
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStyle, QTabWidget, QToolBar, QToolButton, QWidget)

from startup import StartupScreen
from reflectors import RETROREFLECTORS
from schematic_marks import MarkItem
from appearance import (SYMBOL_PACKS, ThemeSwitcher, apply_appearance, current_symbol_pack, cycle_appearance,
                        install_hover_tooltips, is_dynamic_enabled, set_dynamic_enabled, set_symbol_pack,
                        set_toolbar_labels, show_toolbar_labels, theme_notifier, ui_icon)
from beam_path_ui import BeamPathsDialog
from beam_ui import BeamItem, beam_style
from catalog import Catalog
from dlc_support import install_builtin_file, missing_dlc, preferred_builtin_mount
from dlc_ui import INSTALL_ERRORS, DlcManager, DlcRequirementsDialog
from hole_grid import SNAP_STEPS_MM
from library_types import MOUNT_TYPES_BY_SYMBOL, has_model, model_key, optic_type_matches_symbol
from library_ui import CatalogSettings
from beam_preferences import BeamPreferences, FEATURE
from feature_loader import EmptyOverlay
from layout_export import export_layout
from layout_history import LayoutEdit
from layout_ui import LayoutWorkspace
from maintenance_ui import MaintenanceWorkspace
from mirror_assembly import assembly_models
from parts_list import PartsListDialog
from project import (MOUNT_REFERENCE, OPTICAL_REFERENCE, SCHEMATIC_CARD_SIZE, Beam, Project, identity,
                     schematic_payload, validate_beam)
from purchase_part import PurchasePart
from schematic_export import export_schematic
from schematic_history import SchematicEdit
from schematic_orientation import orient_schematic_edit, orient_schematic_project
from schematic_symbols import SYMBOLS, component_symbol
from schematic_ui import ComponentItem, SchematicWorkspace


SCHEMATIC_CLIPBOARD_HEADER = "OpticraftStudio Schematic"
SCHEMATIC_HINT = "Drag symbols onto the drawing. Drag a + handle to connect a beam, or press B to chain beams."


class MainWindow(QMainWindow):
    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        self.preferences = BeamPreferences(catalog.path.parent)
        self.samples = {}
        self.project = Project()
        self.path = None
        self.mark_items = {}
        self.items = {}
        self.beam_items = {}
        self.beam_source = None
        self.beam_wavelength = None
        self.pending_component = None
        self.non_schematic_modified = False
        # A headless session keeps its copied schematic data local to the window.
        self.offscreen_clipboard = "" if QApplication.platformName() == "offscreen" else None
        self.project_history = QUndoStack(self)
        self.project_history.setUndoLimit(100)
        self.parts_list = None
        self.beam_paths_dialog = None
        self.layout_preview = None
        self.dlc_check_key = None
        self.dlc_issues = ()
        self.resize(1400, 780)
        self.setMinimumSize(850, 540)

        project_menu = self.menuBar().addMenu(ui_text("&Project"))
        new_action = project_menu.addAction(ui_text("&New"), QKeySequence.StandardKey.New, self.new_project)
        open_action = project_menu.addAction(ui_text("&Open…"), QKeySequence.StandardKey.Open, self.open_project)
        save_action = project_menu.addAction(ui_text("&Save"), QKeySequence.StandardKey.Save, self.save_project)
        project_menu.addAction(ui_text("Save &As…"), QKeySequence.StandardKey.SaveAs, self.save_as)
        if self.catalog.legacy_parts():
            project_menu.addSeparator()
            project_menu.addAction(ui_text("Recover Legacy Parts List as a New Schematic"), self.import_legacy)
        project_menu.addSeparator()
        self.export_png = project_menu.addAction(ui_text("Export Schematic PNG…"), QKeySequence("Ctrl+Shift+E"),
                                                 lambda: self.export_drawing("PNG"))
        self.export_svg = project_menu.addAction(ui_text("Export Schematic SVG…"), QKeySequence("Ctrl+E"),
                                                 lambda: self.export_drawing("SVG"))

        edit_menu = self.menuBar().addMenu(ui_text("&Edit"))
        self.undo_action = edit_menu.addAction(ui_text("Undo"), QKeySequence.StandardKey.Undo, lambda: self.step_history())
        self.redo_action = edit_menu.addAction(ui_text("Redo"), QKeySequence.StandardKey.Redo,
                                               lambda: self.step_history(redo=True))
        edit_menu.addSeparator()
        self.cut_action = edit_menu.addAction(ui_text("Cut"), QKeySequence.StandardKey.Cut, self.cut_selection)
        self.copy_action = edit_menu.addAction(ui_text("Copy"), QKeySequence.StandardKey.Copy, self.copy_selection)
        self.paste_action = edit_menu.addAction(ui_text("Paste"), QKeySequence.StandardKey.Paste, self.paste_selection)
        self.duplicate_action = edit_menu.addAction(ui_text("Duplicate"), QKeySequence("Ctrl+D"), self.duplicate_selection)
        self.select_all_action = edit_menu.addAction(ui_text("Select All"), QKeySequence.StandardKey.SelectAll, self.select_all)
        self.delete_action = edit_menu.addAction(ui_text("Delete Selection"), QKeySequence.StandardKey.Delete,
                                                 self.delete_components)
        edit_menu.addSeparator()
        self.select_action = edit_menu.addAction(ui_text("Select"), self.cancel_drawing)
        self.select_action.setCheckable(True)
        self.connect_action = edit_menu.addAction(ui_text("Connect Beam"))
        self.connect_action.setShortcut(QKeySequence("B"))
        self.connect_action.setCheckable(True)
        self.connect_action.toggled.connect(self.set_connect_mode)
        self.component_properties_action = edit_menu.addAction(ui_text("Component Properties"), self.edit_selected_component)
        self.beam_properties_action = edit_menu.addAction(ui_text("Beam Properties"), self.edit_selected_beam)
        self.rotate_action = edit_menu.addAction(ui_text("Rotate Symbol 45°"), QKeySequence("R"), self.rotate_selection)
        self.reverse_action = edit_menu.addAction(ui_text("Reverse Beam"), self.reverse_beam)

        self.text_action = edit_menu.addAction(ui_text("Text Box"), lambda: self.begin_mark("text"))
        self.box_action = edit_menu.addAction(ui_text("Dashed Box"), lambda: self.begin_mark("box"))

        view_menu = self.menuBar().addMenu(ui_text("&View"))
        parts_action = view_menu.addAction(ui_text("Parts List…"), self.show_parts_list)
        view_menu.addSeparator()
        self.fit_action = view_menu.addAction(ui_text("Fit Drawing"), QKeySequence("F"), self.fit_drawing)
        self.zoom_in = view_menu.addAction(ui_text("Zoom In"), QKeySequence.StandardKey.ZoomIn,
                                           lambda: self.schematic.canvas.zoom(1.2))
        self.zoom_out = view_menu.addAction(ui_text("Zoom Out"), QKeySequence.StandardKey.ZoomOut,
                                            lambda: self.schematic.canvas.zoom(1 / 1.2))
        browser_action = view_menu.addAction(ui_text("Symbol Palette"))
        browser_action.setCheckable(True)
        browser_action.setChecked(True)
        browser_action.setShortcut(QKeySequence("Ctrl+B"))
        grid_action = view_menu.addAction(ui_text("Schematic Grid"))
        grid_action.setCheckable(True)
        grid_action.setChecked(True)
        overview_action = view_menu.addAction(ui_text("Schematic Overview"))
        overview_action.setCheckable(True)
        overview_action.setChecked(True)
        self.label_menu = view_menu.addMenu(ui_text("Schematic Labels"))
        self.show_part_number = self.label_menu.addAction(ui_text("Part Number"))
        self.show_parameters = self.label_menu.addAction(ui_text("Parameters"))
        for action in (self.show_part_number, self.show_parameters):
            action.setCheckable(True)
            action.setChecked(action is self.show_part_number)
            action.toggled.connect(self.refresh_label_display)

        layout_menu = self.menuBar().addMenu(ui_text("&Layout"))
        self.arrange_action = layout_menu.addAction(ui_text("Arrange from Schematic"), self.arrange_layout)
        self.arrange_action.setToolTip(ui_text("Place schematic components from the tray and aim calibrated mirrors"))
        self.locate_layout_action = layout_menu.addAction(ui_text("Locate Selected Component"), self.locate_layout_selection)
        self.table_action = layout_menu.addAction(ui_text("Optical Table Settings…"), self.show_table_settings)
        self.table_action.setToolTip(ui_text("Set table size, beam height and hole pattern"))
        check_action = layout_menu.addAction(ui_text("Table Check…"), self.show_table_check)
        paths_action = layout_menu.addAction(ui_text("Beam Paths…"), self.show_beam_paths)
        self.sim_action = layout_menu.addAction(ui_text("Beam Simulation"))
        self.sim_action.setCheckable(True)
        self.sim_action.toggled.connect(self.show_simulation)
        self.profile_action = layout_menu.addAction(ui_text("Beam Profile…"), self.show_profile)
        self.guides_action = layout_menu.addAction(ui_text("Guides…"), self.show_layout_guides)
        self.guides_action.setToolTip(ui_text("Guides · Align components at an angle or along a line through two components"))
        dimensions_action = layout_menu.addAction(ui_text("Dimensions…"), self.show_layout_dimensions)
        preview_action = layout_menu.addAction(ui_text("3D Preview…"), self.show_layout_preview)
        display = layout_menu.addMenu(ui_text("Display"))
        display.addAction(ui_text("Fit Table"), lambda: self.layout_workspace.view.fit_board())
        display.addAction(ui_text("Fit Optics"), lambda: self.layout_workspace.view.fit_parts())
        display.addSeparator()
        lengths_action = display.addAction(ui_text("Beam Lengths"))
        lengths_action.setCheckable(True)
        show_dimensions = display.addAction(ui_text("Show Dimensions"))
        show_dimensions.setCheckable(True)
        show_dimensions.setChecked(True)
        display.addAction(dimensions_action)
        show_guides = display.addAction(ui_text("Show Guides"))
        show_guides.setCheckable(True)
        show_guides.setChecked(True)
        self.layout_snap_menu = layout_menu.addMenu(ui_text("Snap"))

        settings_menu = self.menuBar().addMenu(ui_text("&Settings"))
        self.preferences_action = settings_menu.addAction(ui_text("Preferences…"), self.open_preferences)
        self.preferences_separator = settings_menu.addSeparator()
        settings_menu.addAction(ui_text("Component Library…"), self.open_catalog_settings)
        settings_menu.addAction(ui_text("Manage DLCs…"), self.open_dlc_manager)
        from mcp_bridge import DesktopBridge
        self.mcp_bridge = DesktopBridge(self, settings_menu.addAction(ui_text("Allow local MCP access")),
                                        settings_menu.addAction(ui_text("Share diagrams and annotations via MCP")))
        settings_menu.addSeparator()
        symbol_pack_menu = settings_menu.addMenu(ui_text("Symbol Icons"))
        self.symbol_pack_group = QActionGroup(self)
        self.symbol_pack_actions = {}
        active_pack = current_symbol_pack()
        for pack_key, pack_label in SYMBOL_PACKS:
            act = symbol_pack_menu.addAction(ui_text(pack_label))
            act.setCheckable(True)
            act.setChecked(pack_key == active_pack)
            act.triggered.connect(lambda checked, key=pack_key: checked and set_symbol_pack(key, persist=True))
            self.symbol_pack_group.addAction(act)
            self.symbol_pack_actions[pack_key] = act
        self.dynamic_action = settings_menu.addAction(ui_text("Dynamic"))
        self.dynamic_action.setCheckable(True)
        self.dynamic_action.setChecked(is_dynamic_enabled())
        self.dynamic_action.toggled.connect(lambda checked: set_dynamic_enabled(checked, persist=True))
        self.toolbar_labels_action = settings_menu.addAction(ui_text("Show Toolbar Labels"))
        self.toolbar_labels_action.setCheckable(True)
        self.toolbar_labels_action.setChecked(show_toolbar_labels())
        self.toolbar_labels_action.toggled.connect(lambda checked: set_toolbar_labels(checked, persist=True))

        self.schematic = SchematicWorkspace(catalog)
        canvas = self.schematic.canvas
        canvas.markChanged.connect(self.change_mark)
        for action in (self.cut_action, self.copy_action, self.paste_action,
                       self.duplicate_action, self.select_all_action, self.delete_action, self.connect_action,
                       self.rotate_action, self.fit_action, self.zoom_in, self.zoom_out):
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            canvas.addAction(action)
        self.layout_workspace = LayoutWorkspace(catalog, history=self.project_history)
        self.maintenance_workspace = MaintenanceWorkspace(catalog)
        self.maintenance_workspace.probe.clicked.connect(lambda: self.show_probe())
        self.maintenance_workspace.view.probePicked.connect(self.show_probe)
        self.layout_workspace.view.envelopeScaleChanged.connect(lambda: self.refresh_layout_preview(placements_only=True))
        self.preferences.changed.connect(self.sync_simulation)
        self.sync_simulation()
        self.create_layout_snap_menu()
        lengths_action.toggled.connect(self.layout_workspace.view.set_show_lengths)
        show_guides.toggled.connect(self.layout_workspace.view.set_show_guides)
        self.layout_workspace.view.guidesVisibilityChanged.connect(show_guides.setChecked)
        show_dimensions.toggled.connect(self.layout_workspace.view.set_show_dimensions)
        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(15, 15))
        self.tabs.addTab(self.schematic, ui_icon("beam", 15), ui_text("Schematic"))
        self.tabs.addTab(self.layout_workspace, ui_icon("components", 15), ui_text("Layout"))
        self.tabs.addTab(self.maintenance_workspace, ui_icon("wrench", 15), ui_text("Maintenance"))
        self.setCentralWidget(self.tabs)
        self._tab_shortcuts = []
        for tab_idx in range(3):
            sc = QShortcut(QKeySequence(f"Ctrl+{tab_idx + 1}"), self)
            sc.activated.connect(lambda idx=tab_idx: self.tabs.setCurrentIndex(idx))
            self._tab_shortcuts.append(sc)
        self._theme_shortcut = QShortcut(QKeySequence("Ctrl+T"), self)
        self._theme_shortcut.activated.connect(lambda: cycle_appearance(persist=True))
        snap_action = self.layout_snap_menu.menuAction()
        layout_tools = ((self.arrange_action, "Sync from Schematic"), (self.table_action, "Table Settings"),
                        (preview_action, "3D Preview"), (snap_action, "Snap"), (self.guides_action, "Guides"),
                        (check_action, "Table Check"),
                        (display.menuAction(), "Display"), (paths_action, "Beam Paths"), (self.sim_action, "Beam Simulation"))
        self.create_toolbar((new_action, open_action, save_action), parts_action, layout_tools,
                            (display.menuAction(), snap_action))
        self.drawing_hint = QLabel(ui_text(SCHEMATIC_HINT))
        self.drawing_hint.setProperty("role", "secondary")
        self.statusBar().addWidget(self.drawing_hint, 1)
        self.beam_details = QToolButton()
        self.beam_details.clicked.connect(self.show_beam_details)
        self.statusBar().addPermanentWidget(self.beam_details)
        self.beam_details.hide()
        self.dlc_notice = QPushButton(ui_text("DLC Requirements…"))
        self.dlc_notice.clicked.connect(self.show_dlc_requirements)
        self.statusBar().addPermanentWidget(self.dlc_notice)
        self.dlc_notice.hide()
        self.symbol_position = QLabel()
        self.symbol_position.setProperty("role", "secondary")
        self.statusBar().addPermanentWidget(self.symbol_position)
        self.schematic.browser.componentChosen.connect(self.begin_placement)
        self.schematic.browser.manageDlcsRequested.connect(self.open_dlc_manager)
        inspector = self.schematic.inspector
        inspector.component.applied.connect(self.apply_component_properties)
        inspector.beam.applied.connect(self.apply_beam_properties)
        self.schematic.scene.selectionChanged.connect(self.update_selection)
        canvas.componentPicked.connect(self.pick_beam_endpoint)
        canvas.componentActivated.connect(self.edit_component)
        canvas.beamActivated.connect(self.edit_beam)
        canvas.drawingCanceled.connect(self.cancel_drawing)
        canvas.placementRequested.connect(self.place_on_schematic)
        canvas.componentDropped.connect(self.drop_on_schematic)
        canvas.insertExistingRequested.connect(self.insert_existing_component)
        canvas.beamDrawn.connect(self.draw_direct_beam)
        canvas.moveRequested.connect(self.move_selection)
        canvas.gestureChanged.connect(self.update_selection)
        self.project_history.indexChanged.connect(self.update_selection)
        self.project_history.cleanChanged.connect(self.update_modified)
        self.layout_workspace.changed.connect(self.refresh_beam_paths)
        self.layout_workspace.changed.connect(lambda: self.refresh_layout_preview(placements_only=True))
        self.layout_workspace.changed.connect(self.update_selection)
        self.layout_workspace.schematicRequested.connect(lambda key: self.locate_components((key,)))
        self.layout_workspace.statusMessage.connect(lambda message: self.statusBar().showMessage(ui_message(message), 7000))
        for workspace in (self.layout_workspace, self.maintenance_workspace):
            workspace.view.statusChanged.connect(lambda message, page=workspace: self.update_workspace_hint(page, message))
        self.maintenance_workspace.changed.connect(self.mark_non_schematic_edit)
        self.tabs.currentChanged.connect(
            lambda: self.change_workspace(browser_action, grid_action, overview_action)
        )
        browser_action.toggled.connect(self.schematic.browser.setVisible)
        grid_action.toggled.connect(self.schematic.scene.set_grid_visible)
        overview_action.toggled.connect(canvas.set_overview_enabled)
        corner = QWidget(self.menuBar())
        corner.setFixedSize(84, 26)
        corner_layout = QHBoxLayout(corner)
        corner_layout.setContentsMargins(0, 2, 8, 2)
        corner_layout.setSpacing(0)
        self.theme_switcher = ThemeSwitcher(corner)
        corner_layout.addWidget(self.theme_switcher)
        self.menuBar().setCornerWidget(corner, Qt.Corner.TopRightCorner)
        self._dynamic_timer = QTimer(self)
        self._dynamic_timer.setInterval(33)
        self._dynamic_timer.timeout.connect(self._tick_dynamic_effects)
        theme_notifier().changed.connect(self.refresh_theme_visuals)
        self._sync_dynamic_timer()
        self.set_project(Project())

    def create_layout_snap_menu(self):
        menu = self.layout_snap_menu
        self.layout_snap_enabled = menu.addAction(ui_text("Enable Snap"))
        self.layout_snap_enabled.setCheckable(True)
        self.layout_snap_enabled.setChecked(True)
        steps = [("Match Hole Pitch", None), *((f"{step:g} mm", step) for step in SNAP_STEPS_MM)]
        self.layout_snap_step = self.add_snap_choices("Step", steps)
        self.layout_snap_target = self.add_snap_choices(
            "Reference", (("Optical Point", OPTICAL_REFERENCE), ("Mount Anchor", MOUNT_REFERENCE)),
        )
        self.layout_snap_enabled.toggled.connect(self.apply_layout_snap)
        menu.menuAction().setToolTip(ui_text("Select the snap step and reference point · Hold Alt for free movement"))

    def add_snap_choices(self, title, choices):
        menu = self.layout_snap_menu
        menu.addSection(ui_text(title))
        group = QActionGroup(menu)
        for label, value in choices:
            option = menu.addAction(ui_text(label))
            option.setCheckable(True)
            option.setData(value)
            group.addAction(option)
        group.actions()[0].setChecked(True)
        group.triggered.connect(self.apply_layout_snap)
        return group

    def apply_layout_snap(self):
        self.layout_workspace.configure_snap(self.layout_snap_enabled.isChecked(),
                                             self.layout_snap_step.checkedAction().data(),
                                             self.layout_snap_target.checkedAction().data())
        self.update_layout_snap_label()

    def update_layout_snap_label(self):
        view = self.layout_workspace.view
        step = view.snap_spacing(self.project.hole_grid)
        self.layout_snap_menu.menuAction().setIconText(ui_text("Snap") + f" {step:g} mm" if view.snap_to_grid else ui_text("Snap Off"))
        self.sync_toolbar_tooltips()

    def create_toolbar(self, file_actions, parts_action, layout_tools, popup_actions):
        toolbar = QToolBar(ui_text("Workspace"), self)
        self.workspace_toolbar = toolbar
        toolbar.setObjectName("workspaceToolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon if show_toolbar_labels()
            else Qt.ToolButtonStyle.ToolButtonIconOnly
        )
        self.addToolBar(toolbar)
        self._themed_icons = []

        def bind_icon(action, icon_name):
            self._themed_icons.append((action, icon_name))
            action.setIcon(ui_icon(icon_name, 16))

        for action, label, icon_name in zip(file_actions, ("New", "Open", "Save"),
                                            ("file_new", "folder_open", "save")):
            bind_icon(action, icon_name)
            action.setIconText(ui_text(label))
            toolbar.addAction(action)
        self.history_tools = self.add_toolbar_group(toolbar, ((self.undo_action, "Undo"), (self.redo_action, "Redo")))
        for action, icon_name in ((self.undo_action, "undo"), (self.redo_action, "redo")):
            bind_icon(action, icon_name)
            toolbar.widgetForAction(action).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        schematic = self.add_toolbar_group(toolbar, (
            (self.select_action, "Select"), (self.connect_action, "Beam"),
            (self.text_action, "Text"), (self.box_action, "Dashed Box")))
        for action, icon_name in (
            (self.select_action, "select"), (self.connect_action, "beam"),
            (self.text_action, "text"), (self.box_action, "dashed_box"),
        ):
            bind_icon(action, icon_name)
        wavelength_label = QLabel(ui_text("New Beam"))
        wavelength_label.setBuddy(self.schematic.wavelength)
        self.schematic.wavelength.setAccessibleName(ui_text("New Beam Wavelength"))
        snap_label = QLabel(ui_text("Snap"))
        snap_label.setBuddy(self.schematic.snap)
        for widget in (wavelength_label, self.schematic.wavelength, snap_label, self.schematic.snap):
            schematic.append(toolbar.addWidget(widget))
        schematic.extend(self.add_toolbar_group(toolbar, ((self.fit_action, "Fit"), (self.zoom_in, "+"),
                                                           (self.zoom_out, "−"), (parts_action, "Parts List"))))
        for action, icon_name in (
            (self.fit_action, "fit"), (self.zoom_in, "zoom_in"),
            (self.zoom_out, "zoom_out"), (parts_action, "parts_list"),
        ):
            bind_icon(action, icon_name)

        layout = self.add_toolbar_group(toolbar, layout_tools)
        layout_icon_map = {
            "Sync from Schematic": "sync",
            "Table Settings": "table",
            "3D Preview": "cube3d",
            "Snap": "snap",
            "Guides": "guides",
            "Table Check": "check",
            "Display": "display",
            "Beam Paths": "paths",
            "Beam Simulation": "simulate",
        }
        for action, label in layout_tools:
            if label in layout_icon_map:
                bind_icon(action, layout_icon_map[label])
        for action in popup_actions:
            toolbar.widgetForAction(action).setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        maintenance = self.maintenance_workspace
        fit_table_action = toolbar.addAction(ui_text("Fit Table"), maintenance.view.fit_board)
        bind_icon(fit_table_action, "fit")
        maintenance_tools = [toolbar.addSeparator(), fit_table_action]
        for action, label, icon_name in (
            (maintenance.record_action, "Record Measurement", "measure"),
            (maintenance.note_action, "Add Note", "note"),
            (maintenance.history_action, "History", "history"),
            (maintenance.components_action, "Components", "components"),
            (maintenance.details_action, "Details", "details"),
        ):
            bind_icon(action, icon_name)
            action.setIconText(ui_text(label))
            toolbar.addAction(action)
            maintenance_tools.append(action)
        self.workspace_actions = {self.schematic: schematic, self.layout_workspace: layout,
                                  self.maintenance_workspace: maintenance_tools}
        self.sync_toolbar_tooltips()
        self.show_workspace_actions()
        self.update_toolbar_width()

    def sync_toolbar_tooltips(self):
        toolbar = getattr(self, "workspace_toolbar", None)
        if toolbar is None:
            return
        toolbar.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        for action in toolbar.actions():
            if action.isSeparator():
                continue
            widget = toolbar.widgetForAction(action)
            if not isinstance(widget, QToolButton):
                continue
            widget.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
            full_text = re.sub(r"\(&[A-Za-z]\)", "", action.text() or "").replace("&", "").rstrip("….").strip()
            icon_text = re.sub(r"\(&[A-Za-z]\)", "", action.iconText() or "").replace("&", "").rstrip("….").strip()
            title = full_text if (full_text and len(icon_text) <= 2) else (icon_text or full_text)
            existing = (action.toolTip() or "").replace("&", "").strip()
            if existing and "·" in existing:
                base = existing
            elif title:
                base = title
            else:
                base = existing
            shortcut = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            tip = f"{base} ({shortcut})" if (shortcut and shortcut not in base) else base
            if tip:
                action.setToolTip(tip)
                widget.setToolTip(tip)
        if hasattr(self, "schematic"):
            self.schematic.wavelength.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
            self.schematic.snap.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
            self.schematic.wavelength.setToolTip(ui_text("New Beam Wavelength"))
            self.schematic.snap.setToolTip(ui_text("Snap"))
        install_hover_tooltips(toolbar)

    def refresh_theme_visuals(self, *_args):
        active_pack = current_symbol_pack()
        for key, act in getattr(self, "symbol_pack_actions", {}).items():
            act.setChecked(key == active_pack)
        if hasattr(self, "dynamic_action"):
            with QSignalBlocker(self.dynamic_action):
                self.dynamic_action.setChecked(is_dynamic_enabled())
        if hasattr(self, "toolbar_labels_action"):
            with QSignalBlocker(self.toolbar_labels_action):
                self.toolbar_labels_action.setChecked(show_toolbar_labels())
        if hasattr(self, "workspace_toolbar"):
            self.workspace_toolbar.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextBesideIcon if show_toolbar_labels()
                else Qt.ToolButtonStyle.ToolButtonIconOnly
            )
            for act in (self.undo_action, self.redo_action):
                w = self.workspace_toolbar.widgetForAction(act)
                if w is not None:
                    w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            self.sync_toolbar_tooltips()
        self._sync_dynamic_timer()
        for action, icon_name in getattr(self, "_themed_icons", ()):
            action.setIcon(ui_icon(icon_name, 16))
        if hasattr(self, "tabs"):
            for idx, icon_name in enumerate(("beam", "components", "wrench")):
                self.tabs.setTabIcon(idx, ui_icon(icon_name, 15))
        if hasattr(self, "schematic"):
            self.schematic.refresh_theme()
        for workspace in (getattr(self, "layout_workspace", None), getattr(self, "maintenance_workspace", None)):
            if workspace is not None:
                if hasattr(workspace.view, "refresh_theme"):
                    workspace.view.refresh_theme()
                elif hasattr(workspace.view.scene(), "refresh_theme"):
                    workspace.view.scene().refresh_theme()
                    workspace.view.viewport().update()
        if hasattr(self, "maintenance_workspace") and hasattr(self.maintenance_workspace, "trend"):
            self.maintenance_workspace.trend.refresh_theme()

    def _sync_dynamic_timer(self):
        timer = getattr(self, "_dynamic_timer", None)
        if timer is None:
            return
        if is_dynamic_enabled():
            if not timer.isActive():
                timer.start()
        else:
            if timer.isActive():
                timer.stop()
            self._tick_dynamic_effects()

    def _tick_dynamic_effects(self):
        page = self.tabs.currentWidget() if hasattr(self, "tabs") else None
        if page is getattr(self, "schematic", None):
            self.schematic.canvas.viewport().update()
        elif page is getattr(self, "layout_workspace", None):
            self.layout_workspace.view.viewport().update()
        elif page is getattr(self, "maintenance_workspace", None):
            self.maintenance_workspace.view.viewport().update()

    def retranslate_ui(self, *_args):
        if hasattr(self, "theme_switcher"):
            self.theme_switcher.refresh()
        self.sync_toolbar_tooltips()
        if hasattr(self, "schematic"):
            self.schematic.browser.tree.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "workspace_actions"):
            self.update_toolbar_width()

    def update_toolbar_width(self):
        compact = self.width() < 1000
        self.arrange_action.setIconText(ui_text("Sync" if compact else "Sync from Schematic"))
        self.table_action.setIconText(ui_text("Table" if compact else "Table Settings"))

    @staticmethod
    def add_toolbar_group(toolbar, tools):
        actions = [toolbar.addSeparator()]
        for action, label in tools:
            action.setIconText(ui_text(label))
            toolbar.addAction(action)
            actions.append(action)
        return actions

    def update_beam_details(self):
        if not hasattr(self,"beam_details"):
            return
        page = self.tabs.currentWidget()
        active = self.preferences.simulating and page in (self.layout_workspace,self.maintenance_workspace)
        overlay = page.view.envelope if active else None
        self.beam_details.setVisible(bool(getattr(overlay,"details","")))
        count = len(getattr(overlay,"issues",()))
        self.beam_details.setText(ui_message(ui_text("Beam details") + (ui_text(" · {count} issue(s)").format(count=count) if count else "")))

    def show_beam_details(self):
        if not self.preferences.simulating or not self.preferences.module:
            return
        overlay = self.tabs.currentWidget().view.envelope
        dialog = QMessageBox(self)
        dialog.setWindowTitle(ui_text("Beam details"))
        dialog.setTextFormat(Qt.PlainText)
        dialog.setText(ui_message(overlay.details))
        dialog.setStandardButtons(QMessageBox.Close)
        profile = dialog.addButton(ui_text("Beam Profile…"),QMessageBox.ActionRole)
        dialog.exec()
        if dialog.clickedButton() is profile:
            self.show_profile()

    def show_workspace_actions(self):
        self.update_beam_details()
        current = self.tabs.currentWidget()
        for action in self.history_tools:
            action.setVisible(current is not self.maintenance_workspace)
        for workspace, actions in self.workspace_actions.items():
            for action in actions:
                action.setVisible(workspace is current and (action is not self.sim_action or self.preferences.module is not None))

    def update_workspace_hint(self, workspace, message):
        if self.tabs.currentWidget() is workspace:
            self.drawing_hint.setText(ui_message(message))

    def arrange_layout(self):
        self.tabs.setCurrentWidget(self.layout_workspace)
        self.layout_workspace.arrange_from_schematic()

    def show_table_check(self):
        self.tabs.setCurrentWidget(self.layout_workspace)
        self.layout_workspace.show_table_check()

    def show_table_settings(self):
        self.tabs.setCurrentWidget(self.layout_workspace)
        self.layout_workspace.show_table_settings()

    def show_layout_guides(self):
        self.tabs.setCurrentWidget(self.layout_workspace)
        self.layout_workspace.show_guides()

    def show_layout_dimensions(self):
        self.tabs.setCurrentWidget(self.layout_workspace)
        self.layout_workspace.show_dimensions()

    def show_parts_list(self):
        if self.parts_list is None:
            self.parts_list = PartsListDialog(self)
            self.parts_list.componentsLocated.connect(self.locate_components)
            self.refresh_parts_list()
        self.parts_list.show()
        self.parts_list.raise_()
        self.parts_list.activateWindow()

    def show_layout_preview(self):
        try:
            if self.layout_preview is None:
                status = self.statusBar()
                status.showMessage(ui_text("Opening 3D preview…"))
                status.repaint()
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    from scene3d import LayoutPreview

                    self.layout_preview = LayoutPreview(self.project, self.catalog)
                    self.layout_preview.locateRequested.connect(self.locate_layout_component)
                finally:
                    QApplication.restoreOverrideCursor()
                    status.clearMessage()
            self.layout_preview.envelope_renderer = self.envelope_renderer()
            self.layout_preview.present(self)
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            QMessageBox.warning(self, ui_text("Could Not Open 3D Preview"), ui_message(str(error)))

    def envelope_renderer(self):
        if self.preferences.simulating and self.preferences.module:
            from functools import partial
            draw = partial(self.preferences.module.beam_surface.draw,samples=self.samples.copy())
            return draw, self.layout_workspace.view.envelope.factor
        return None

    def refresh_layout_preview(self, *, placements_only=False):
        if self.layout_preview is not None:
            self.layout_preview.envelope_renderer = self.envelope_renderer()
            self.layout_preview.set_project(self.project, placements_only=placements_only)

    def locate_layout_selection(self):
        components, _ = self.selected_ids()
        if len(components) == 1:
            self.locate_layout_component(components[0])

    def locate_layout_component(self, key):
        self.tabs.setCurrentWidget(self.layout_workspace)
        self.layout_workspace.pick_marker(key)
        view = self.layout_workspace.view
        item = view.part_items.get(key)
        if item is not None:
            view.centerOn(item)

    def sync_simulation(self):
        plugin = self.preferences.module
        running = self.preferences.simulating and plugin is not None
        with QSignalBlocker(self.sim_action):
            self.sim_action.setChecked(running)
        self.sim_action.setEnabled(plugin is not None)
        if hasattr(self, "workspace_actions"):
            self.show_workspace_actions()
        focus = self.layout_workspace.focus_position
        provider = plugin.beam_spectrum.spectral_edges if plugin else None
        changed = self.project.spectrum_provider is not provider
        self.project.spectrum_provider = provider
        self.schematic.inspector.component.set_feature(plugin)
        focus.set_feature(plugin)
        focus.samples = self.samples
        focus.refresh(self.layout_workspace.current_id())
        self.sim_action.setToolTip(ui_text("Toggle automatic propagation"))
        self.preferences_action.setVisible(plugin is not None)
        self.preferences_action.setEnabled(plugin is not None)
        self.preferences_separator.setVisible(plugin is not None)
        self.profile_action.setVisible(plugin is not None)
        self.maintenance_workspace.probe.setVisible(plugin is not None)
        if not plugin:
            self.samples.clear()
        self.profile_action.setEnabled(running)
        self.maintenance_workspace.probe.setEnabled(running)
        config = True if running else None
        for page in (self.layout_workspace, self.maintenance_workspace):
            overlay = page.view.envelope
            factory = plugin.beam_overlay.BeamOverlay if plugin else EmptyOverlay
            if not isinstance(overlay, factory):
                if not isinstance(overlay, EmptyOverlay):
                    overlay.clear()
                page.view.envelope = overlay = factory(page.view)
            if plugin:
                overlay.details_changed = self.update_beam_details
            overlay.samples = self.samples
            overlay.choose = self.choose_wavelength
            overlay.scale = self.preferences.scale
            if overlay.config == config and overlay.spans:
                overlay.draw()
            else:
                overlay.config = config
                overlay.refresh()

            if changed and page.view.project is self.project:
                page.view.sync_beams()
        if changed and self.items:
            self.refresh_beams()
        self.refresh_layout_preview(placements_only=not changed)

    def choose_wavelength(self, origin, nm):
        if origin is None:
            self.samples.clear()
        else:
            self.samples[origin] = nm
        for page in (self.layout_workspace,self.maintenance_workspace):
            page.view.envelope.refresh()
        self.layout_workspace.focus_position.refresh(self.layout_workspace.current_id())
        self.refresh_layout_preview(placements_only=True)

    def show_simulation(self, enabled):
        self.preferences.simulating = bool(enabled and self.preferences.module)
        if self.preferences.simulating:
            self.tabs.setCurrentWidget(self.layout_workspace)
        self.sync_simulation()

    def show_profile(self):
        if not self.preferences.simulating or not self.preferences.module:
            return
        self.tabs.setCurrentWidget(self.layout_workspace)
        dialog = self.preferences.module.beam_simulation_ui.ProfileDialog(self.layout_workspace.view, self)
        dialog.exec()
        dialog.deleteLater()

    def save_probes(self, values):
        original = self.project.feature_extensions.get(FEATURE, {})
        if not isinstance(original, dict):
            QMessageBox.warning(self, ui_text("Beam Probe"), ui_text("Incompatible project data."))
            return
        if original.get("probes") != values:
            self.project.feature_extensions[FEATURE] = dict(original, probes=values)
            self.mark_non_schematic_edit()
            for page in (self.layout_workspace, self.maintenance_workspace):
                page.view.envelope.refresh()

            self.refresh_layout_preview(placements_only=True)

    def show_probe(self, picked=None):
        if not self.preferences.simulating or not self.preferences.module:
            return
        view = self.maintenance_workspace.view
        if not view.envelope.spans:
            self.show_profile()
            return
        dialog = self.preferences.module.beam_simulation_ui.ProbeDialog(view, self, picked)
        if dialog.exec():
            self.save_probes(dialog.result_probes)
        dialog.deleteLater()

    def show_beam_paths(self):
        if self.beam_paths_dialog is None:
            self.beam_paths_dialog = BeamPathsDialog(self.catalog, self)
            self.beam_paths_dialog.changed.connect(self.mark_non_schematic_edit)
            self.layout_workspace.view.markerPicked.connect(self.beam_paths_dialog.record_pick)
        self.beam_paths_dialog.refresh(self.project)
        self.beam_paths_dialog.show()
        self.beam_paths_dialog.raise_()
        self.beam_paths_dialog.activateWindow()

    def refresh_beam_paths(self):
        if self.beam_paths_dialog is not None and self.beam_paths_dialog.isVisible():
            self.beam_paths_dialog.refresh(self.project)

    def open_catalog_settings(self):
        CatalogSettings(self.catalog, self).exec()

    def open_preferences(self):
        if not self.preferences.module:
            return
        dialog = self.preferences.module.preferences_ui.PreferencesDialog(self.preferences, self)
        dialog.exec()
        dialog.deleteLater()

    def open_dlc_manager(self):
        dialog = DlcManager(self.catalog, self, self.preferences)
        dialog.exec()
        dialog.deleteLater()
        self.refresh_catalog_views()

    def refresh_dlc_requirements(self, *, force=False):
        models = tuple(assembly_models(self.project.components.values()))
        key = id(self.project), frozenset(model_key(model) for model in models if has_model(model))
        if force or key != self.dlc_check_key:
            self.dlc_check_key = key
            self.dlc_issues = missing_dlc(self.catalog, models, self.project.dlc_requirements) if key[1] else ()
            self.dlc_notice.setVisible(bool(self.dlc_issues))

    def show_dlc_requirements(self):
        self.refresh_dlc_requirements(force=True)
        if self.dlc_issues and DlcRequirementsDialog(self.dlc_issues, self).exec():
            self.open_dlc_manager()

    def refresh_catalog_views(self):
        self.schematic.browser.refresh_icons()
        fields = self.schematic.inspector.component
        fields.refresh_symbol_icons()
        fields.refresh_models()
        aimed = self.layout_workspace.aim_project(self.project)
        if aimed:
            self.project.placements.update(aimed)
            self.mark_non_schematic_edit()
        self.refresh_active_workspace()
        self.refresh_beam_paths()
        self.refresh_layout_preview()
        self.refresh_dlc_requirements(force=True)

    def retranslate_ui(self, language):
        self.update_title()
        self.update_layout_snap_label()
        if self.maintenance_workspace.project is not None:
            self.maintenance_workspace.refresh_details()
        for workspace in (self.layout_workspace, self.maintenance_workspace):
            workspace.view.staging_title.setText(ui_text("Unplaced components"))
        self.update_toolbar_width()

    def update_title(self):
        label = self.path.name if self.path else ui_text("Untitled Project")
        self.setWindowTitle(f"{label}[*] — OpticraftStudio")

    def mark_non_schematic_edit(self):
        self.non_schematic_modified = True
        self.update_modified()

    def update_modified(self):
        self.setWindowModified(self.non_schematic_modified or not self.project_history.isClean())

    def set_project(self, project, path=None):
        self.mcp_bridge.stop()
        self.cancel_drawing()
        self.schematic.canvas.cancel_drag()
        with QSignalBlocker(self.schematic.scene):
            self.schematic.scene.clear()
        self.mark_items.clear()
        self.items.clear()
        self.beam_items.clear()
        self.project = project
        self.schematic.inspector.component.project = project
        self.samples.clear()
        self.preferences.simulating = False
        self.sync_simulation()
        oriented = orient_schematic_project(project)
        orientation_changed = oriented != project.components
        project.components.update(oriented)
        project.placements.update(self.layout_workspace.aim_project(project))
        self.path = path
        # Corrections to the saved angles are real project changes, not just a preview.
        self.non_schematic_modified = path is not None and orientation_changed
        self.project_history.clear()
        self.refresh_schematic(((), ()))
        self.fit_drawing()
        self.update_title()
        self.update_modified()

    def draw_component(self, part):
        item = ComponentItem(part, self.update_incident_beams)
        self.schematic.scene.addItem(item)
        self.items[part.id] = item
        return item

    def refresh_schematic(self, selection, skipped_placements=()):
        scene = self.schematic.scene
        with QSignalBlocker(scene):
            for key in self.mark_items.keys() - self.project.marks.keys():
                scene.removeItem(self.mark_items.pop(key))
            for key, mark in self.project.marks.items():
                if key not in self.mark_items:
                    self.mark_items[key] = MarkItem(mark)
                    scene.addItem(self.mark_items[key])
                elif self.mark_items[key].mark != mark:
                    self.mark_items[key].set_mark(mark)
            for key in self.items.keys() - self.project.components.keys():
                scene.removeItem(self.items.pop(key))
            for key, part in self.project.components.items():
                item = self.items.get(key)
                if item is None:
                    self.draw_component(part)
                elif (item.part is not part or item.pos().toTuple() != (part.x, part.y)
                      or item.angle != part.schematic_angle_deg):
                    item.set_component(part)
            self.refresh_beams()
            scene.clearSelection()
            component_ids, beam_ids = selection
            for ids, items in ((component_ids, self.items), (beam_ids, self.beam_items)):
                for key in ids:
                    if key in items:
                        items[key].setSelected(True)
        self.schematic.canvas.update_extent()
        self.refresh_parts_list()
        self.refresh_active_workspace()
        self.refresh_beam_paths()
        self.refresh_layout_preview()
        self.refresh_dlc_requirements()
        self.update_selection()
        if skipped_placements:
            self.statusBar().showMessage(ui_text("Restored components whose original positions are outside the current table were left unplaced."), 7000)

    def begin_mark(self, mode):
        self.cancel_drawing()
        canvas = self.schematic.canvas
        canvas.scene().clearSelection()
        canvas.mark_tool.mode = mode
        canvas.reset_pointer()
        canvas.setFocus()
        self.statusBar().showMessage(ui_message("Click to place text. Esc to cancel." if mode == "text" else
                                     "Drag to draw a dashed box. Esc to cancel."))
        self.update_selection()

    def change_mark(self, mark):
        self.commit_schematic("Edit Annotation", marks={**self.project.marks, mark.id: mark},
                              selection=((), ()))
        self.mark_items[mark.id].setSelected(True)
        self.schematic.canvas.setFocus()

    def selected_marks(self):
        return {item.mark.id for item in self.schematic.scene.selectedItems() if isinstance(item, MarkItem)}

    def selected_ids(self):
        selected = self.schematic.scene.selectedItems()
        return (tuple(item.part.id for item in selected if isinstance(item, ComponentItem)),
                tuple(item.beam.id for item in selected if isinstance(item, BeamItem)))

    def commit_schematic(self, description, *, components=None, beams=None, selection=None, orient=False, marks=None):
        if components is None:
            components = self.project.components
        if beams is None:
            beams = self.project.beams
        if orient:
            components = orient_schematic_edit(self.project, components, beams)
        optics_changed = components != self.project.components or beams != self.project.beams
        if not optics_changed and (marks is None or marks == self.project.marks):
            return
        before = self.selected_ids()
        self.project_history.push(SchematicEdit(
            self.project, description, components, beams,
            (before, before if selection is None else selection), self.refresh_schematic,
            aim=self.layout_workspace.aim_project if optics_changed else None, marks=marks,
        ))

    def step_history(self, *, redo=False):
        history = self.project_history
        index = history.index() if redo else history.index() - 1
        if not 0 <= index < history.count():
            return
        self.cancel_drawing()
        self.schematic.canvas.cancel_drag()
        self.layout_workspace.view.cancel_drag()
        self.layout_workspace.view.cancel_band()
        self.layout_workspace.dimensions_panel.cancel_capture()
        command = history.command(index)
        layout = isinstance(command, LayoutEdit) or getattr(command, "layout_only", False)
        workspace = self.layout_workspace if layout else self.schematic
        self.tabs.setCurrentWidget(workspace)
        if redo:
            history.redo()
        else:
            history.undo()

    def begin_placement(self, snapshot):
        self.cancel_drawing()
        if not self.can_place_component(snapshot):
            return
        self.pending_component = snapshot
        self.schematic.canvas.set_placing(snapshot)
        self.statusBar().showMessage(ui_text("Click the drawing to place the component, or click a beam to insert it. Esc cancels."))
        self.update_selection()

    def place_on_schematic(self, point, beam_id):
        snapshot = self.pending_component
        if snapshot is not None:
            self.cancel_drawing()
            self.add_component(snapshot, point.toTuple(), beam_id)

    def drop_on_schematic(self, snapshot, point, beam_id):
        self.add_component(snapshot, point.toTuple(), beam_id)

    def next_component_label(self, part, used):
        prefix = SYMBOLS[component_symbol(part)][1]
        number = 1
        while identity(f"{prefix}{number}") in used:
            number += 1
        label = f"{prefix}{number}"
        used.add(identity(label))
        return label

    def add_component(self, snapshot, position=None, beam_id=None):
        if not self.can_place_component(snapshot):
            return None
        part = self.project.make_component(snapshot, position)
        if part.mount is None:
            part = replace(part, mount=preferred_builtin_mount(self.catalog, part))
        used = {identity(existing.display_label) for existing in self.project.components.values()}
        if not part.label:
            part = replace(part, label=self.next_component_label(part, used))
        components = {**self.project.components, part.id: part}
        beams = self.project.beams
        description = "Place Component"
        if beam_id in beams:
            beams = self.split_beam(beam_id, part.id, components)
            description = "Insert Component on Beam"
        self.commit_schematic(description, components=components, beams=beams, selection=((part.id,), ()),
                              orient=beam_id in self.project.beams)
        self.schematic.canvas.ensureVisible(self.items[part.id])
        return self.project.components[part.id]

    def can_place_component(self, snapshot):
        symbol = snapshot.get("symbol")
        if symbol in SYMBOLS and symbol != "auto" and any(
               model.model_revision == snapshot.get("model_revision")
               and optic_type_matches_symbol(model.type_id, symbol)
               for model in self.catalog.drawing_models()):
            return True
        self.statusBar().showMessage(ui_text("This component needs an enabled DLC with a compatible CAD model."), 6000)
        return False

    def split_beam(self, beam_id, part_id, components):
        beams = self.project.beams.copy()
        original = beams[beam_id]
        upstream = replace(original, target=part_id)
        downstream = replace(original, id=uuid4().hex, source=part_id, exit_port="auto")
        target = components[original.target]
        if target.opa_ports and beam_id in target.opa_ports.values():
            components[target.id] = replace(target,opa_ports={
                role:downstream.id if edge==beam_id else edge for role,edge in target.opa_ports.items()})
        for beam in (upstream, downstream):
            validate_beam(beam, components, beams)
            beams[beam.id] = beam
        return beams

    def insert_existing_component(self, part_id, point, beam_id):
        original = self.project.components[part_id]
        updated = replace(original, x=point.x(), y=point.y())
        components = {**self.project.components, part_id: updated}
        try:
            beams = self.split_beam(beam_id, part_id, components)
        except ValueError as error:
            self.items[part_id].setPos(original.x, original.y)
            self.statusBar().showMessage(ui_message(str(error)), 5000)
            return
        self.commit_schematic("Insert Component on Beam", components=components, beams=beams, orient=True)

    def update_selection(self):
        components, beams = self.selected_ids()
        schematic_active = self.tabs.currentWidget() is self.schematic
        drawing = self.schematic.canvas.is_drawing()
        editing = schematic_active and not drawing
        one_component = editing and len(components) == 1 and not beams
        one_beam = editing and len(beams) == 1 and not components
        self.text_action.setEnabled(schematic_active)
        self.box_action.setEnabled(schematic_active)
        self.select_action.setEnabled(schematic_active)
        self.select_action.setChecked(editing)
        self.connect_action.setEnabled(schematic_active and len(self.items) >= 2)
        self.fit_action.setEnabled(schematic_active)
        self.zoom_in.setEnabled(schematic_active)
        self.zoom_out.setEnabled(schematic_active)
        self.arrange_action.setEnabled(bool(self.project.components.keys() - self.project.placements.keys()))
        self.update_layout_snap_label()
        self.locate_layout_action.setEnabled(one_component)
        self.schematic.wavelength.setEnabled(schematic_active and not self.connect_action.isChecked())
        self.schematic.snap.setEnabled(schematic_active)
        for action in (self.cut_action, self.copy_action, self.duplicate_action, self.rotate_action):
            action.setEnabled(editing and bool(components))
        self.delete_action.setEnabled(editing and bool(components or beams or self.selected_marks()))
        self.component_properties_action.setEnabled(one_component)
        self.beam_properties_action.setEnabled(one_beam)
        self.reverse_action.setEnabled(one_beam)
        self.select_all_action.setEnabled(editing and bool(self.items or self.mark_items))
        editing_project = self.tabs.currentWidget() is not self.maintenance_workspace
        self.undo_action.setEnabled(editing_project and self.project_history.canUndo())
        self.redo_action.setEnabled(editing_project and self.project_history.canRedo())
        self.undo_action.setText(ui_message(f"Undo {self.project_history.undoText()}".rstrip()))
        self.redo_action.setText(ui_message(f"Redo {self.project_history.redoText()}".rstrip()))
        layout_active = self.tabs.currentWidget() is self.layout_workspace
        export_target = "Layout" if layout_active else "Schematic"
        for action, extension in ((self.export_png, "PNG"), (self.export_svg, "SVG")):
            action.setText(ui_message(f"Export {export_target} {extension}…"))
            action.setEnabled(layout_active or (editing and bool(self.items or self.mark_items)))
        self.paste_action.setEnabled(editing)
        self.schematic.inspector.show_selection(
            self.project.components[components[0]] if one_component else None,
            self.project.beams[beams[0]] if one_beam else None,
            self.project.components.values(), len(components) + len(beams) if editing else 0,
        )
        if one_component:
            x, y = self.items[components[0]].symbol_center().toTuple()
            self.symbol_position.setText(f"X {x:.2f} mm   Y {y:.2f} mm")
        self.symbol_position.setVisible(one_component)

    def change_workspace(self, browser_action, grid_action, overview_action):
        self.cancel_drawing()
        self.show_workspace_actions()
        schematic_active = self.tabs.currentWidget() is self.schematic
        browser_action.setEnabled(schematic_active)
        grid_action.setEnabled(schematic_active)
        overview_action.setEnabled(schematic_active)
        self.label_menu.setEnabled(schematic_active)
        self.drawing_hint.setText(ui_message(ui_text(SCHEMATIC_HINT) if schematic_active else ""))
        self.refresh_active_workspace()
        self.update_selection()

    def refresh_active_workspace(self):
        workspace = self.tabs.currentWidget()
        if workspace in (self.layout_workspace, self.maintenance_workspace):
            workspace.set_project(self.project)

    def fit_drawing(self):
        self.schematic.canvas.fit_drawing()

    def export_drawing(self, image_format):
        extension = image_format.casefold()
        layout_active = self.tabs.currentWidget() is self.layout_workspace
        kind = "Layout" if layout_active else "Schematic"
        name = self.path.stem if self.path else kind.casefold()
        if layout_active and self.path:
            name += "-layout"
        filename, _ = QFileDialog.getSaveFileName(
            self, ui_message(f"Export {kind}"), f"{name}.{extension}", ui_message(f"{image_format} (*.{extension})"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if filename:
            try:
                destination = Path(filename).with_suffix(f".{extension}")
                if layout_active:
                    export_layout(self.layout_workspace.view, destination)
                else:
                    export_schematic(self.schematic.scene, destination)
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, ui_message(f"Could Not Export {kind}"), ui_message(str(error)))

    def select_all(self):
        with QSignalBlocker(self.schematic.scene):
            for item in (*self.items.values(), *self.beam_items.values(), *self.mark_items.values()):
                item.setSelected(True)
        self.update_selection()

    def selection_fragment(self):
        selected, _ = self.selected_ids()
        chosen = set(selected)
        components = [part for part in self.project.components.values() if part.id in chosen]
        beams = [beam for beam in self.project.beams.values() if beam.source in chosen and beam.target in chosen]
        return components, beams

    def copy_selection(self):
        components, beams = self.selection_fragment()
        if not components:
            return False
        data = {"version": 2, **schematic_payload(components, beams)}
        payload = json.dumps(data, ensure_ascii=False)
        text = f"{SCHEMATIC_CLIPBOARD_HEADER}\n{payload}"
        if self.offscreen_clipboard is None:
            QApplication.clipboard().setText(text)
        else:
            self.offscreen_clipboard = text
        return True

    def cut_selection(self):
        if self.copy_selection():
            for key in self.selected_marks():
                self.mark_items[key].setSelected(False)
            self.delete_components()

    def paste_selection(self):
        text = QApplication.clipboard().text() if self.offscreen_clipboard is None else self.offscreen_clipboard
        header, separator, payload = text.partition("\n")
        if not separator or header.rstrip("\r") != SCHEMATIC_CLIPBOARD_HEADER:
            self.statusBar().showMessage(ui_text("The clipboard has no OpticraftStudio components."), 4000)
            return
        try:
            fragment = Project.from_data(json.loads(payload))
            self.insert_fragment(list(fragment.components.values()), fragment.beams.values(), "Paste Selection")
        except (TypeError, ValueError, OverflowError) as error:
            QMessageBox.warning(self, ui_text("Could Not Paste Schematic"), ui_message(str(error)))

    def duplicate_selection(self):
        components, beams = self.selection_fragment()
        self.insert_fragment(components, beams, "Duplicate Selection")

    def insert_fragment(self, parts, fragment_beams, description):
        if not parts:
            return
        project = self.project
        width, height = SCHEMATIC_CARD_SIZE
        for step in range(1, 33):
            dx, dy = 40 * step, 80 * step
            if not any(abs(part.x + dx - existing.x) < width and abs(part.y + dy - existing.y) < height
                       for part in parts for existing in project.components.values()):
                break
        components = project.components.copy()
        beams = project.beams.copy()
        used = {identity(part.display_label) for part in components.values()}
        keys = {}
        for part in parts:
            duplicate = replace(part, id=uuid4().hex, label=self.next_component_label(part, used),
                                x=part.x + dx, y=part.y + dy)
            components[duplicate.id] = duplicate
            keys[part.id] = duplicate.id
        beam_ids = {beam.id:uuid4().hex for beam in fragment_beams}
        for key in keys.values():
            part = components[key]
            if part.opa_ports:
                part.opa_ports = {role:beam_ids[edge] for role,edge in part.opa_ports.items() if edge in beam_ids} or None
        for beam in fragment_beams:
            duplicate = replace(beam, id=beam_ids[beam.id], source=keys[beam.source], target=keys[beam.target])
            beams[duplicate.id] = duplicate
        self.commit_schematic(description, components=components, beams=beams, selection=(tuple(keys.values()), ()))
        self.schematic.canvas.ensureVisible(self.items[next(iter(keys.values()))])

    def delete_components(self):
        components, beams = map(set, self.selected_ids())
        kept_components = {key: part for key, part in self.project.components.items() if key not in components}
        kept_beams = {key: beam for key, beam in self.project.beams.items()
                      if key not in beams and beam.source not in components and beam.target not in components}
        removed = self.selected_marks()
        marks = {key: mark for key, mark in self.project.marks.items() if key not in removed}
        self.commit_schematic("Delete Selection", components=kept_components, beams=kept_beams,
                              selection=((), ()), orient=bool(components or beams), marks=marks)

    def move_selection(self, positions):
        components = self.project.components.copy()
        for key, (x, y) in positions.items():
            if key in components:
                components[key] = replace(components[key], x=x, y=y)
        self.commit_schematic("Move Components", components=components, orient=True)

    def rotate_selection(self):
        selected, _ = self.selected_ids()
        components = self.project.components.copy()
        for key in selected:
            part = components[key]
            components[key] = replace(part, schematic_angle_deg=(part.schematic_angle_deg + 45) % 360,
                                      auto_orient=False)
        self.commit_schematic("Rotate Symbols", components=components)

    def cancel_drawing(self):
        self.pending_component = None
        self.schematic.canvas.cancel_gestures()
        self.connect_action.setChecked(False)
        self.statusBar().clearMessage()
        self.update_selection()

    def set_connect_mode(self, active):
        self.beam_source = None
        if active:
            try:
                self.beam_wavelength = self.schematic.new_beam_wavelength()
            except ValueError as error:
                self.connect_action.setChecked(False)
                QMessageBox.warning(self, ui_text("Invalid New Beam Wavelength"), ui_message(str(error)))
                self.schematic.wavelength.setFocus()
                return
            self.pending_component = None
            self.schematic.canvas.cancel_gestures()
            self.schematic.canvas.cancel_drag()
            self.schematic.scene.clearSelection()
            self.statusBar().showMessage(ui_text("Select the source component. Press Esc to cancel."))
        else:
            self.statusBar().clearMessage()
        self.schematic.canvas.set_connecting(active)
        self.update_selection()

    def add_beam(self, source, target, wavelength):
        beam = Beam(uuid4().hex, source, target, wavelength_nm=wavelength)
        validate_beam(beam, self.project.components, self.project.beams)
        self.commit_schematic("Connect Beam", beams={**self.project.beams, beam.id: beam},
                              selection=((target,), ()), orient=True)

    def draw_direct_beam(self, source, target):
        try:
            wavelength = self.schematic.new_beam_wavelength()
            self.add_beam(source, target, wavelength)
        except ValueError as error:
            self.statusBar().showMessage(ui_message(str(error)), 5000)

    def pick_beam_endpoint(self, part_id):
        if part_id == self.beam_source:
            return
        if self.beam_source is not None:
            try:
                self.add_beam(self.beam_source, part_id, self.beam_wavelength)
            except ValueError as error:
                self.statusBar().showMessage(ui_message(str(error)), 5000)
                return
        else:
            self.items[part_id].setSelected(True)
        self.beam_source = part_id
        self.schematic.canvas.set_beam_source(self.items[part_id], beam_style(self.beam_wavelength)[0])
        self.statusBar().showMessage(ui_text("Click the next component to continue the beam. Press Esc to finish."))

    def refresh_beams(self):
        bands = self.project.spectral_edges()
        groups = defaultdict(list)
        for beam_id in self.beam_items.keys() - self.project.beams.keys():
            self.schematic.scene.removeItem(self.beam_items.pop(beam_id))
        for beam in self.project.beams.values():
            if beam.id not in self.beam_items:
                item = BeamItem(beam, self.items[beam.source], self.items[beam.target])
                self.schematic.scene.addItem(item)
                self.beam_items[beam.id] = item
            item = self.beam_items[beam.id]
            if item.beam is not beam or item.band != bands.get(beam.id):
                item.band = bands.get(beam.id)
                item.beam = beam
                item.source_item, item.target_item = self.items[beam.source], self.items[beam.target]
                item.refresh_beam()
            groups[tuple(sorted((beam.source, beam.target)))].append(item)
        for pair, items in groups.items():
            forward = [item for item in items if item.beam.source == pair[0]]
            reverse = [item for item in items if item.beam.source == pair[1]]
            separate_ports = any(self.items[key].key in RETROREFLECTORS for key in pair)
            if separate_ports:
                # Never average the two ports, even on a reciprocal connection.
                for direction in (forward, reverse):
                    for index, item in enumerate(direction):
                        item.shared_path = False
                        item.offset = (index - (len(direction) - 1) / 2) * 36
                        item.arrow_fraction = 0.55
                        item.update_geometry()
            elif forward and reverse:
                for direction in (forward, reverse):
                    for index, item in enumerate(direction):
                        item.shared_path = True
                        item.offset = 0
                        item.arrow_fraction = 0.36 if len(direction) == 1 else 0.27 + 0.16 * index / (len(direction) - 1)
                        item.update_geometry()
            else:
                for index, item in enumerate(items):
                    item.shared_path = False
                    item.arrow_fraction = 0.55
                    sign = 1 if item.beam.source == pair[0] else -1
                    item.offset = sign * (index - (len(items) - 1) / 2) * 36
                    item.update_geometry()
        self.position_component_labels()
        self.refresh_beam_paths()

    def update_incident_beams(self, part_id):
        # The scene is rebuilt under a signal blocker after model edits and undo/redo.
        # Do not orient against a partially rebuilt graph during those operations.
        if self.schematic.scene.signalsBlocked() or part_id not in self.items:
            return
        # Use the same committed model and solver as move_selection, but preview all
        # current item positions. Never mutate project components or undo history.
        live = self.project.components.copy()
        for key, item in self.items.items():
            part = live[key]
            position = item.pos().toTuple()
            if position != (part.x, part.y):
                live[key] = replace(part, x=position[0], y=position[1])
        oriented = orient_schematic_edit(self.project, live, self.project.beams)
        changed = {part_id}
        # The solver can also affect optics beyond the directly incident edges (e.g.
        # a roof mirror's exit port and the optics downstream of it).
        for key, item in self.items.items():
            updated = oriented[key]
            if item.angle != updated.schematic_angle_deg:
                item.set_glyph(component_symbol(updated), updated.schematic_angle_deg)
                changed.add(key)
        for item in self.beam_items.values():
            if item.beam.source in changed or item.beam.target in changed:
                item.update_geometry()
        # Moving one symbol can displace labels on unrelated branches.
        self.position_component_labels()

    def refresh_label_display(self):
        self.position_component_labels()
        self.schematic.canvas.update_extent()

    def position_component_labels(self):
        strokes = {key: [] for key in self.items}
        for item in self.beam_items.values():
            endpoints = strokes.keys() & (item.beam.source, item.beam.target)
            if endpoints and not item.trace.isEmpty():
                shape = item.shape()
                for key in endpoints:
                    strokes[key].append(shape)
        occupied = [item.mapRectToScene(item.body.boundingRect()) for item in self.items.values()]
        number = self.show_part_number.isChecked()
        parameters = self.show_parameters.isChecked()
        for key, item in self.items.items():
            item.set_label_details(number, parameters)
            occupied.append(item.position_labels(strokes[key], occupied))

    def edit_selected_component(self):
        selected, _ = self.selected_ids()
        if len(selected) == 1:
            self.edit_component(selected[0])

    def edit_component(self, component_id):
        if self.selected_ids() != ((component_id,), ()):
            self.schematic.scene.clearSelection()
            self.items[component_id].setSelected(True)
        label = self.schematic.inspector.component.label
        label.setFocus()
        label.selectAll()

    def apply_component_properties(self, updated):
        part = self.project.components[updated.id]
        inspector = self.schematic.inspector
        if (updated.label and identity(updated.label) != identity(part.label)
                and any(other.id != part.id and identity(other.display_label) == identity(updated.label)
                        for other in self.project.components.values())):
            inspector.set_error("Another component already uses this label.")
            return
        inspector.set_error("")
        if updated.mount is None:
            old_mount_type = MOUNT_TYPES_BY_SYMBOL.get(component_symbol(part))
            new_mount_type = MOUNT_TYPES_BY_SYMBOL.get(component_symbol(updated))
            if new_mount_type is not None and (new_mount_type != old_mount_type or not has_model(part)):
                updated = replace(updated, mount=preferred_builtin_mount(self.catalog, updated))
        self.commit_schematic("Edit Component", components={**self.project.components, part.id: updated}, orient=True)

    def edit_selected_beam(self):
        _, selected = self.selected_ids()
        if len(selected) == 1:
            self.edit_beam(selected[0])

    def edit_beam(self, beam_id):
        if self.selected_ids() != ((), (beam_id,)):
            self.schematic.scene.clearSelection()
            self.beam_items[beam_id].setSelected(True)
        name = self.schematic.inspector.beam.name
        name.setFocus()
        name.selectAll()

    def apply_beam_properties(self, updated):
        inspector = self.schematic.inspector
        try:
            validate_beam(updated, self.project.components, self.project.beams)
        except ValueError as error:
            inspector.set_error(str(error))
            return
        inspector.set_error("")
        self.commit_schematic("Edit Beam", beams={**self.project.beams, updated.id: updated}, orient=True)

    def reverse_beam(self):
        _, selected = self.selected_ids()
        if len(selected) != 1:
            return
        beam = self.project.beams[selected[0]]
        reversed_beam = replace(beam, source=beam.target, target=beam.source, exit_port="auto")
        try:
            validate_beam(reversed_beam, self.project.components, self.project.beams)
        except ValueError as error:
            QMessageBox.warning(self, ui_text("Could Not Reverse Beam"), ui_message(str(error)))
            return
        self.commit_schematic("Reverse Beam", beams={**self.project.beams, beam.id: reversed_beam}, orient=True)

    def refresh_parts_list(self):
        if self.parts_list is not None:
            self.parts_list.refresh(self.project)

    def locate_components(self, part_ids):
        self.tabs.setCurrentWidget(self.schematic)
        self.schematic.scene.clearSelection()
        group = [self.items[part_id] for part_id in part_ids]
        for node in group:
            node.setSelected(True)
        bounds = group[0].sceneBoundingRect()
        for node in group[1:]:
            bounds = bounds.united(node.sceneBoundingRect())
        self.schematic.canvas.ensureVisible(bounds)

    def confirm_leave(self):
        self.schematic.inspector.component.finish_focused_edit()
        self.layout_workspace.finish_focused_edit()
        if not self.isWindowModified():
            return True
        save = QMessageBox.StandardButton.Save
        discard = QMessageBox.StandardButton.Discard
        result = QMessageBox.question(
            self, ui_text("Unsaved Project"), ui_text("Save changes to the current project?"),
            save | discard | QMessageBox.StandardButton.Cancel, save,
        )
        return result == discard or (result == save and self.save_project())

    def closeEvent(self, event):
        if self.confirm_leave():
            self.mcp_bridge.stop()
            if self.layout_preview is not None:
                self.layout_preview.dispose()
                self.layout_preview = None
            event.accept()
        else:
            event.ignore()

    def new_project(self):
        if self.confirm_leave():
            self.set_project(Project())

    def open_project(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, ui_text("Open Project"), "", ui_message("OpticraftStudio Project (*.opticraft);;All Files (*)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if filename and self.confirm_leave():
            try:
                project = Project.load(filename)
            except (OSError, ValueError, OverflowError) as error:
                QMessageBox.warning(self, ui_text("Could Not Open Project"), ui_message(str(error)))
                return
            self.set_project(project, Path(filename))
            if self.dlc_issues:
                self.show_dlc_requirements()

    def save_project(self):
        return self.write_project(self.path) if self.path else self.save_as()

    def save_as(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, ui_text("Save Project"), str(self.path or "untitled.opticraft"),
            ui_message("OpticraftStudio Project (*.opticraft)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not filename:
            return False
        path = Path(filename)
        if path.suffix.casefold() != ".opticraft":
            path = path.with_name(f"{path.name}.opticraft")
        return self.write_project(path)

    def write_project(self, path):
        self.schematic.inspector.component.finish_focused_edit()
        self.layout_workspace.finish_focused_edit()
        try:
            models = assembly_models(self.project.components.values())
            requirements = self.catalog.dlc_requirements(models, self.project.dlc_requirements)
            self.project.save(path, dlc_requirements=requirements)
        except (OSError, ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, ui_text("Could Not Save Project"), ui_message(str(error)))
            return False
        self.path = path
        self.update_title()
        self.non_schematic_modified = False
        self.project_history.setClean()
        self.update_modified()
        return True

    def import_legacy(self):
        if self.confirm_leave():
            project = Project()
            for row in self.catalog.legacy_parts():
                project.add(dict(row, optic_purchase=PurchasePart(row["maker"], row["number"])))
            self.set_project(project)
            if project.components:
                self.mark_non_schematic_edit()



def main():
    parser = argparse.ArgumentParser(description="OpticraftStudio desktop application")
    parser.add_argument("project", nargs="?", type=Path, help="Optional .opticraft project file to open")
    parser.add_argument("--db", type=Path, help="Use a separate catalog database")
    parser.add_argument("--empty", action="store_true", help="Skip installing the default DLC at startup")
    options = parser.parse_args()
    # Match the VTK widget's Qt surface format before creating any windows.
    surface = QSurfaceFormat()
    surface.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    surface.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    surface.setVersion(3, 2)
    surface.setSwapBehavior(QSurfaceFormat.SwapBehavior.DoubleBuffer)
    surface.setRedBufferSize(8)
    surface.setGreenBufferSize(8)
    surface.setBlueBufferSize(8)
    surface.setAlphaBufferSize(8)
    surface.setDepthBufferSize(8)
    surface.setStencilBufferSize(0)
    surface.setSamples(0)
    QSurfaceFormat.setDefaultFormat(surface)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("OpticraftStudio")
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
    configure_language(app)
    apply_appearance(app)
    startup = StartupScreen()
    startup.advance(0, "Opening the component library…")
    data_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    catalog = Catalog(options.db or Path(data_dir) / "catalog.sqlite3")
    startup.advance(1, "Checking the built-in DLC…")
    asset_error = ""
    if not options.empty:
        try:
            install_builtin_file(catalog)
        except INSTALL_ERRORS as error:
            asset_error = str(error)
    startup.advance(2, "Loading board drawings…")
    try:
        from board_plan import preload_plan_drawings
    except ImportError:
        pass
    else:
        preload_plan_drawings()
    startup.advance(3, "Preparing the workspace…")
    window = MainWindow(catalog)
    add_language_menu(window, app)
    window.show()
    startup.advance(4, "Ready")
    startup.finish(window)
    if options.project is not None and options.project.is_file():
        try:
            loaded = Project.load(options.project)
        except (OSError, ValueError, OverflowError) as error:
            QMessageBox.warning(window, ui_text("Could Not Open Project"), ui_message(str(error)))
        else:
            window.set_project(loaded, options.project)
    if asset_error:
        QMessageBox.warning(window, ui_text("Could Not Load the Built-in DLC"), ui_message(asset_error))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
