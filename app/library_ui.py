"""Read-only details, artwork and geometry for installed DLC models."""

from ui_language import ui_message, ui_text
import json
import sqlite3
from html import escape

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QSplitter,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from asset_library import aligned_top_view
from catalog_ui import CatalogBrowser
from library_types import PART_TYPES, UNCLASSIFIED
from mirror_assembly import geometry_parameters


def rows_html(values):
    rows = []
    for key, value in values.items():
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        label = key if key.startswith("DLC") else key.replace("_", " ").capitalize()
        rows.append(f"<tr><th align='left'>{escape(ui_text(label))}</th><td>{escape(str(value))}</td></tr>")
    return "<table cellspacing='8'>" + "".join(rows) + "</table>"


class LibraryDetails(QWidget):
    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        self.model = None
        self.plotter = None
        self.preview_key = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 0, 0, 0)
        self.tabs = QTabWidget()
        self.details = QTextBrowser()
        self.interfaces = QTextBrowser()
        self.tabs.addTab(self.details, ui_text("Details"))

        top_page = QWidget()
        top_layout = QVBoxLayout(top_page)
        self.top_status = QLabel(ui_text("Select a model with a top view."))
        top_layout.addWidget(self.top_status)
        self.top_view = QSvgWidget()
        self.top_view.setAccessibleName(ui_text("Aligned model top view"))
        top_layout.addWidget(self.top_view, 1)
        self.tabs.addTab(top_page, "2D")

        self.mesh_page = QWidget()
        self.mesh_layout = QVBoxLayout(self.mesh_page)
        self.mesh_status = QLabel()
        self.mesh_status.setWordWrap(True)
        self.mesh_layout.addWidget(self.mesh_status)
        self.tabs.addTab(self.mesh_page, "3D")
        self.tabs.addTab(self.interfaces, ui_text("Interfaces"))
        self.artwork = QLabel()
        self.artwork.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.artwork.setAccessibleName(ui_text("DLC model artwork"))
        self.artwork_index = self.tabs.addTab(self.artwork, ui_text("Artwork"))
        self.tabs.currentChanged.connect(self.refresh_mesh)
        layout.addWidget(self.tabs, 1)
        self.set_model(None)
        from PySide6.QtWidgets import QApplication
        languages = getattr(QApplication.instance(), "languages", None)
        if languages:
            languages.changed.connect(self.refresh_language)

    def refresh_language(self):
        self.set_model(self.model, self.entry)

    def set_model(self, model, entry=None):
        self.model = model
        self.entry = entry
        self.preview_symbol = entry.symbol if entry else None
        drawing = None
        if model is None:
            self.details.setPlainText(ui_text("Select a model to view its details."))
            self.interfaces.setPlainText(ui_text("Select a model to view its interfaces."))
        else:
            metadata = model["metadata"]
            declared = metadata["type_id"]
            type_id = model["type_id"]
            type_label = (entry.component_kind.name if entry.component_kind else
                          PART_TYPES[declared].name if declared in PART_TYPES else declared)
            info = dict(category=" / ".join(map(ui_text, entry.category_path)), component_type=ui_text(type_label))
            info["DLC"] = entry.pack_name
            if type_id == UNCLASSIFIED:
                info["schematic"] = ui_text("Preview only. Assign a supported component type in DLC Editor for placement.")
            if metadata.get("category_hint"):
                info["supplier_category"] = metadata["category_hint"]
            if model["source_name"]:
                info["geometry"] = model["source_name"]
            details = [f"<h2>{escape(entry.display_name)}</h2>", rows_html(info)]
            for title, data in (("Geometry and Fit", geometry_parameters(metadata)), ("Source", metadata.get("provenance"))):
                if data:
                    details.extend((f"<h3>{ui_text(title)}</h3>", rows_html(data)))
            self.details.setHtml("".join(details))
            interfaces = metadata.get("interfaces")
            if interfaces:
                self.interfaces.setHtml(rows_html(interfaces))
            else:
                self.interfaces.setPlainText(ui_text("This model has no published mounting interfaces."))
            drawing = aligned_top_view(model)
        valid = False
        if drawing is not None:
            self.top_view.load(QByteArray(drawing) if isinstance(drawing, bytes) else str(drawing))
            renderer = self.top_view.renderer()
            valid = renderer.isValid()
            renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.top_view.setVisible(valid)
        self.top_status.setText(ui_message("Aligned top view in millimeters." if valid else "Select a model with an aligned top view."))
        thumbnail = QPixmap()
        if model is not None and model["thumbnail"]:
            thumbnail.loadFromData(model["thumbnail"])
        if not thumbnail.isNull():
            self.artwork.setPixmap(thumbnail.scaled(420, 360, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation))
        else:
            self.artwork.clear()
        self.tabs.setTabVisible(self.artwork_index, not thumbnail.isNull())
        self.refresh_mesh()

    def refresh_mesh(self):
        if self.tabs.currentWidget() is not self.mesh_page:
            return
        model = self.model
        if model is None or not model["source_name"]:
            self.mesh_status.setText(ui_text("Select a model with CAD geometry."))
            if self.plotter is not None:
                self.plotter.interactor.hide()
            return
        key = model["model_id"], model["revision"], model["digest"], model["alignment"], model["mesh_digest"]
        if key != self.preview_key:
            try:
                from cad_assets import Alignment, decode_mesh
                from project import Placement
                from scene3d import add_cad_mesh, make_plotter, model_material, world_mesh

                asset = self.catalog.cad_asset(model["model_id"], model["revision"])
                alignment = Alignment.from_json(asset["alignment"])
                mesh = world_mesh(decode_mesh(asset["mesh"]), alignment, Placement(0, 0, 0))
                mesh = mesh.compute_normals(cell_normals=False, split_vertices=True, feature_angle=40)
                if self.plotter is None:
                    self.plotter = make_plotter(self.mesh_page)
                    self.mesh_layout.addWidget(self.plotter.interactor, 1)
                self.plotter.clear()
                self.plotter.set_background("#ffffff")
                material = model_material(self.preview_symbol, mesh)
                actor = add_cad_mesh(self.plotter, mesh, color=material.color, opacity=material.opacity)
                material.apply(actor, False)
                self.plotter.add_axes()
                self.plotter.view_isometric()
                self.plotter.reset_camera()
            except (ImportError, OSError, ValueError, TypeError, RuntimeError, sqlite3.Error) as error:
                self.preview_key = None
                self.mesh_status.setText(str(error))
                if self.plotter is not None:
                    self.plotter.interactor.hide()
                return
            self.preview_key = key
        self.mesh_status.setText(model["source_name"])
        self.plotter.interactor.show()
        self.plotter.render()

    def close_preview(self):
        if self.plotter is not None:
            self.plotter.close()
            self.plotter = None
        self.preview_key = None


class CatalogSettings(QDialog):
    def __init__(self, catalog, parent):
        super().__init__(parent)
        self.catalog = catalog
        self.setWindowTitle(ui_text("OpticraftStudio · Component Library"))
        self.resize(1080, 685)
        self.setMinimumSize(820, 500)
        layout = QVBoxLayout(self)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        self.browser = CatalogBrowser(catalog)
        self.details = LibraryDetails(catalog)
        split.addWidget(self.browser)
        split.addWidget(self.details)
        split.setSizes([455, 595])
        layout.addWidget(split, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        done = QPushButton(ui_text("Close"))
        done.clicked.connect(self.accept)
        footer.addWidget(done)
        layout.addLayout(footer)
        self.browser.selectionChanged.connect(self.refresh_selection)
        self.refresh_selection()

    def refresh_selection(self):
        entry = self.browser.current_model()
        model = self.catalog.model_details(entry.model_id, entry.geometry_revision) if entry is not None else None
        self.details.set_model(model, entry)

    def done(self, result):
        self.details.close_preview()
        super().done(result)
