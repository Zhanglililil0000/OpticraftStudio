"""Three-dimensional preview of the project's existing board layout."""

from ui_language import ui_message, ui_text
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QVBoxLayout, QMenu, QToolButton, QWidgetAction,
)

from cad_assignment_ui import component_cad_status
from cad_assets import Alignment, decode_mesh
from component_geometry import Piece, board_points, resolve_geometry
from mirror_assembly import assembly_models
from placement_geometry import (PLACEHOLDER_OPTICAL_POINT, POST_RADIUS_MM, beam_height_for, has_post,
                                minimum_beam_height, mounting_origin, table_point)
from project import PLACEHOLDER_XY_BOUNDS
from scene3d_effects import LaserBeam, brushed_aluminum_textures, hole_marker, tabletop_meshes
from appearance import theme_tokens
from schematic_symbols import component_symbol
from reflectors import RETROREFLECTORS
from stage_motion import stage_body


def make_plotter(parent):
    return QtInteractor(parent, auto_update=False, multi_samples=4,
                        off_screen=QApplication.platformName() == "offscreen",
                        lighting="light kit")


def face_colors(mesh):
    rgba = mesh.cell_data.get("RGBA")
    if rgba is not None and rgba.dtype == np.uint8 and rgba.shape == (mesh.n_cells, 4):
        return rgba
    return None


def world_mesh(mesh, alignment, placement):
    placed = pv.PolyData(board_points(alignment.transform(mesh.points), placement), mesh.faces)
    rgba = face_colors(mesh)
    if rgba is not None and placed.n_cells == mesh.n_cells:
        placed.cell_data["RGBA"] = rgba
    return placed


def add_cad_mesh(plotter, mesh, *, color, **options):
    if face_colors(mesh) is not None:
        return plotter.add_mesh(mesh, scalars="RGBA", rgb=True, preference="cell", smooth_shading=True, **options)
    return plotter.add_mesh(mesh, color=color, smooth_shading=True, **options)


@dataclass(frozen=True)
class Material:
    color: str
    metallic: float
    roughness: float
    opacity: float = 1.0
    anisotropy: float = 0.0

    def apply(self, actor, presentation):
        prop = actor.prop
        if presentation:
            prop.SetInterpolationToPBR()
        else:
            prop.SetInterpolationToPhong()
        prop.metallic = self.metallic
        prop.roughness = self.roughness
        prop.SetAnisotropy(self.anisotropy if presentation else 0.0)
        prop.ambient = 0.22
        prop.diffuse = 0.82
        prop.specular = 0.18 + 0.52 * (1 - self.roughness)
        prop.specular_power = 12 + 56 * (1 - self.roughness)


TABLE = Material("#b9c5d0", 0.82, 0.33, anisotropy=0.63)
TABLE_RIM = Material("#cbd4de", 0.80, 0.24)
TABLE_SIDE = Material("#8896a7", 0.74, 0.35)
HOLE_RIM = Material("#a4b1be", 0.54, 0.38)
HOUSING = Material("#3b4651", 0.12, 0.48)
METAL = Material("#95a6b5", 0.4, 0.38)
STAGE_BASE = Material("#4b5560", 0.52, 0.39)
MIRROR = Material("#c8d8df", 0.55, 0.15)
PRISM = Material("#86c9e7", 0.02, 0.10, 0.43)
WINDOW = Material("#b5e7f1", 0.0, 0.08, 0.31)
FILTER = Material("#128679", 0.04, 0.16, 0.69)
GRATING = Material("#c4cbd4", 0.38, 0.22, anisotropy=0.65)
GLASS = Material("#91c7d7", 0.0, 0.17, 0.58)
COLORED = Material("#e2eaf0", 0.05, 0.37)
PLACED_OPTICS = False


def isometric_view(plotter, *, bounds=None, render=True):
    plotter.view_vector((1, -1, 1), viewup=(0, 0, 1), bounds=bounds, render=render)


def enable_studio_reflections(renderer):
    if renderer.GetEnvironmentTexture() is None:
        azimuth, elevation = np.meshgrid(np.linspace(-np.pi, np.pi, 128), np.linspace(np.pi / 2, -np.pi / 2, 64))
        height = np.sin(elevation)
        directions = np.stack((np.cos(azimuth) * np.cos(elevation), np.sin(azimuth) * np.cos(elevation), height), axis=-1)
        intensity = 0.035 + 0.11 * (1 + height)
        for center, brightness, softness in (
            ((-0.45, -0.55, 0.704), 0.68, 10),
            ((0.62, 0.20, 0.759), 0.42, 14),
        ):
            intensity += brightness * np.exp(-softness * (1 - directions @ np.asarray(center)))
        # A broad studio strip gives polished faces a highlight that moves as the camera orbits.
        strip = np.array((-0.54, 0.54, 0.65))
        strip /= np.linalg.norm(strip)
        across = np.array((1, 1, 0)) / np.sqrt(2)
        vertical = np.cross(strip, across)
        falloff = ((directions @ across) / 0.52)**2 + ((directions @ vertical) / 0.21)**2
        intensity += 0.79 * np.exp(-0.5 * falloff) * np.maximum(directions @ strip, 0)
        gray = np.rint(np.clip(intensity, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
        texture = pv.numpy_to_texture(np.repeat(gray[..., None], 3, axis=-1))
        texture.mipmap = True
        texture.interpolate = True
        renderer.SetEnvironmentTexture(texture, True)
        renderer.SetEnvironmentUp(0, 0, 1)
        renderer.SetEnvironmentRight(1, 0, 0)
        renderer.GetEnvMapPrefiltered().SetPrefilterMaxSamples(96)
        lookup = renderer.GetEnvMapLookupTable()
        lookup.SetLUTSize(64)
        lookup.SetLUTSamples(96)
    renderer.UseImageBasedLightingOn()


def piece_material(part, piece, mesh):
    symbol = component_symbol(part) if piece.model is part else None
    return model_material(symbol, mesh, seated=piece.seated, stage_base=piece.stage_group == 0)


def model_material(symbol, mesh, *, seated=False, stage_base=False):
    """Keep library and assembled previews consistent, preserving supplied CAD colours."""
    if face_colors(mesh) is not None:
        return GRATING if symbol == "grating" else COLORED
    if stage_base:
        return STAGE_BASE
    if symbol in {"mirror", "convex_mirror", "concave_mirror", "parabolic_mirror", "roof_mirror"}:
        return MIRROR
    if symbol == "prism":
        return PRISM
    if symbol == "filter":
        return FILTER
    if symbol == "window":
        return WINDOW
    if seated or symbol in {"lens", "cylindrical_lens", "pbs", "splitter", "crystal", "nonlinear_crystal"}:
        return GLASS
    if symbol in {"translation_stage", "cvbg", "grating"}:
        return METAL
    return HOUSING


def actor_matrix(alignment, placement, optical_point=None, beam_height=None):
    if isinstance(alignment, Piece):
        alignment = alignment.at_stage_position(placement.stage_position_mm)
    basis = np.vstack((np.zeros(3), np.eye(3)))
    world = board_points(alignment.transform(basis), placement, optical_point, beam_height)
    matrix = np.eye(4)
    matrix[:3, :3] = (world[1:] - world[0]).T
    matrix[:3, 3] = world[0]
    return matrix


class TableScene:
    def __init__(self, plotter, project, catalog, mesh_cache, *, presentation=False,
                 show_breadboard=True, show_support_rods=True):
        self.plotter = plotter
        self.board_size = project.board_width_mm, project.board_height_mm
        self.hole_grid = project.hole_grid
        self.beam_height_mm = project.beam_height_mm
        self.placements = dict(project.placements)
        self.components = project.components
        self.stage_by_payload = project.stages_by_payload()
        self.parts = {}
        self.minimum_z = {}
        self.optical_points = {}
        self.optical_heights = {}
        self.posts = {}
        self.active_posts = set()
        self.post_mesh = None
        self.height_issues = {}
        self.project = project
        self.beams = {}
        self.internal_returns = {}
        self.envelope_actors = []
        self.incident = defaultdict(list)
        self.placeholders = {}
        self.assembly_notes = {}
        self.surfaces = []
        self.presentation = presentation
        self.show_breadboard = show_breadboard
        self.show_support_rods = show_support_rods
        self.add_table()

        parts = [project.components[key] for key in self.placements]
        assets = catalog.cad_assets_for_parts(assembly_models(parts))
        self.geometries = {part.id: resolve_geometry(part, assets) for part in parts}
        meshes = {}
        for part in parts:
            self.add_part(part, self.geometries[part.id], meshes, mesh_cache)
        mesh_cache.clear()
        mesh_cache.update(meshes)

        bands = project.spectral_edges()
        for beam in project.beams.values():
            if beam.source in self.parts and beam.target in self.parts:
                self.beams[beam.id] = LaserBeam(plotter, beam, band=bands.get(beam.id))
                self.incident[beam.source].append(beam.id)
                self.incident[beam.target].append(beam.id)
                self.update_beam(beam.id)
        # The project only stores external edges. Keep the two-bounce core
        # independent of the optional Gaussian envelope and project graph.
        arrivals = {visual.beam.target for visual in self.beams.values()}
        for visual in self.beams.values():
            edge = visual.beam
            if edge.source in arrivals and component_symbol(self.components[edge.source]) in RETROREFLECTORS:
                self.internal_returns[edge.id] = LaserBeam(plotter, edge, internal=True,band=bands.get(edge.id))
                self.update_beam(edge.id)
        self.spectrum_labels = tuple(dict.fromkeys(v.band.label for v in self.beams.values() if v.band))
        self.set_presentation(presentation)

    def add_table(self):
        top, rim, sides = tabletop_meshes(*self.board_size)
        self.table_texture, self.table_normals = brushed_aluminum_textures()
        self.table_top = self.plotter.add_mesh(top, name="table", color=TABLE.color, pickable=False,
                                              reset_camera=False, render=False)
        self.breadboard_actors = [self.table_top]
        self.surfaces.append((self.table_top, TABLE))
        for name, mesh, material in (("table-rim", rim, TABLE_RIM), ("table-sides", sides, TABLE_SIDE)):
            actor = self.plotter.add_mesh(mesh, name=name, color=material.color, pickable=False,
                                          reset_camera=False, render=False)
            self.breadboard_actors.append(actor)
            self.surfaces.append((actor, material))
        rim = hole_marker(self.plotter, "hole-chamfers", rim=True)
        center = hole_marker(self.plotter, "hole-centers", rim=False)
        self.hole_actors = (rim, center)
        self.surfaces.append((rim, HOLE_RIM))
        self.hole_dots = self.plotter.add_points(np.zeros((1, 3)), name="hole-dots", color="#657483",
                                                point_size=2, lighting=False, pickable=False,
                                                reset_camera=False, render=False)
        self.update_hole_grid()

    def update_hole_grid(self):
        grid_x, grid_y = self.hole_grid.hole_axes(*self.board_size)
        x, y = np.meshgrid(grid_x, grid_y)
        width, depth = self.board_size
        edge_distance = np.minimum.reduce((x, width - x, y, depth - y)).ravel()
        bevel = self.table_top.bounds[0]
        # Edge holes remain on the bevel. Dense arrays stay inexpensive to orbit.
        detailed = (x.size <= 12_000) & (edge_distance >= bevel + 3.0)
        z = 0.06 - np.maximum(0, bevel - edge_distance)
        points = np.column_stack((x.ravel(), y.ravel(), z))
        grid = pv.PolyData(points[detailed])
        for actor in self.hole_actors:
            actor.mapper.SetInputData(grid)
        dots = pv.PolyData(points[~detailed])
        self.hole_dots.mapper.SetInputData(dots)
        self.update_breadboard_visibility()

    def update_breadboard_visibility(self):
        for actor in self.breadboard_actors:
            actor.visibility = self.show_breadboard
        for actor in (*self.hole_actors, self.hole_dots):
            actor.visibility = self.show_breadboard and actor.mapper.GetInput().GetNumberOfPoints() > 0

    def set_support_visibility(self, *, show_breadboard, show_support_rods):
        self.show_breadboard = show_breadboard
        self.show_support_rods = show_support_rods
        self.update_breadboard_visibility()
        for key, post in self.posts.items():
            post.visibility = show_support_rods and key in self.active_posts
        self.plotter.reset_camera_clipping_range()

    def add_part(self, part, geometry, meshes, mesh_cache):
        key = part.id
        pose = self.placements[key]
        name = f"component:{key}"
        bodies = []
        minimum_z = 0.0
        note = geometry.status
        source_mesh = None
        for piece in geometry.pieces:
            asset = piece.asset
            try:
                digest = piece.mesh_key
                if digest not in meshes:
                    mesh = mesh_cache.get(digest)
                    if mesh is None:
                        if piece.stage_group is None:
                            mesh = decode_mesh(asset["mesh"])
                        else:
                            if source_mesh is None:
                                source_mesh = decode_mesh(asset["mesh"])
                            mesh = stage_body(source_mesh, piece.stage_group)
                        mesh = mesh.compute_normals(
                            cell_normals=False, split_vertices=True, feature_angle=40,
                        )
                    meshes[digest] = mesh
                mesh = meshes[digest]
                material = piece_material(part, piece, mesh)
                actor_name = f"optic:{key}" if bodies else name
                actor = add_cad_mesh(self.plotter, mesh, color=material.color, opacity=material.opacity,
                                     name=actor_name,
                                     reset_camera=False, render=False)
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                note = f"Stored CAD could not be displayed: {error}"
            else:
                minimum_z = min(minimum_z, float(piece.transform(mesh.points)[:, 2].min()))
                bodies.append((actor, piece))
                self.surfaces.append((actor, material))
        if not bodies:
            self.placeholders[key] = note
            frame = Alignment((0, 0, 0), (0, 0, 15))
            mesh = pv.Box(bounds=(*PLACEHOLDER_XY_BOUNDS, 0, 30))
            actor = self.plotter.add_mesh(mesh, name=name, color="#9d6e42", style="wireframe", opacity=0.78,
                                          lighting=False,
                                          reset_camera=False, render=False)
            bodies.append((actor, frame))
        elif note:
            self.assembly_notes[key] = note
        self.parts[key] = bodies
        self.minimum_z[key] = minimum_z
        self.update_optics(key, pose)

    def update_optics(self, key, pose):
        geometry = self.geometries[key]
        optical = geometry.optical_point or PLACEHOLDER_OPTICAL_POINT
        stage = self.geometries.get(self.stage_by_payload.get(key))
        deck = (stage.stage_deck_mm or 0.) if stage is not None else 0.
        minimum = deck + minimum_beam_height(optical, self.minimum_z[key])
        if deck:
            minimum += 0.001  # Leave clearance for rounding of the calibrated platform plane.
        nominal = beam_height_for(self.components[key], self.beam_height_mm)
        height = nominal
        if deck and (height is None or height < minimum):
            height = minimum
        post = nominal is not None and has_post(self.components[key])
        self.height_issues.pop(key, None)
        if nominal is not None:
            if post and geometry.optical_point is not None and nominal + 0.005 < minimum:
                surface = "the stage platform" if deck else "the table"
                self.height_issues[key] = f"Needs at least {minimum:.2f} mm beam height to clear {surface}."
                post = False
            elif not geometry.ports_share_height():
                self.height_issues[key] = "Calibrated ports have different heights."
        for actor, frame in self.parts[key]:
            actor.user_matrix = actor_matrix(frame, pose, geometry.optical_point, height)
        self.optical_heights[key] = height
        self.optical_points[key] = np.asarray(table_point(optical, pose, optical, height))
        origin = mounting_origin(pose, optical, height)
        self.update_post(key, origin, post and origin[2] - deck > 1e-6, deck)

    def update_post(self, key, origin, visible, bottom=0.0):
        post = self.posts.get(key)
        if not visible:
            self.active_posts.discard(key)
            if post is not None:
                post.visibility = False
            return
        self.active_posts.add(key)
        if post is None:
            if self.post_mesh is None:
                self.post_mesh = pv.Cylinder(center=(0, 0, 0.5), direction=(0, 0, 1),
                                             radius=POST_RADIUS_MM, height=1.0, resolution=32).triangulate()
            post = self.plotter.add_mesh(self.post_mesh, name=f"post:{key}", color=METAL.color,
                                         smooth_shading=True, split_sharp_edges=True, pickable=False,
                                         reset_camera=False, render=False)
            METAL.apply(post, self.presentation)
            self.surfaces.append((post, METAL))
            self.posts[key] = post
        x, y, top = origin
        matrix = np.eye(4)
        matrix[:3, 3] = x, y, bottom
        matrix[2, 2] = top - bottom
        post.user_matrix = matrix
        post.visibility = self.show_support_rods

    def beam_contact(self, key, port):
        geometry = self.geometries[key]
        contact = geometry.contact_point(port)
        if contact is None:
            return self.optical_points[key]
        return table_point(contact, self.placements[key], geometry.optical_point,
                           self.optical_heights[key])

    def update_envelopes(self, project, renderer):
        for actor in self.envelope_actors:
            self.plotter.remove_actor(actor,reset_camera=False,render=False)
        self.envelope_actors = []
        if renderer is None:
            return ""
        draw, factor = renderer
        self.envelope_actors, note = draw(self,project,factor)
        return note

    def update_beam(self, key):
        visual = self.beams[key]
        beam = visual.beam
        points = np.asarray((self.beam_contact(beam.source, beam.exit_port),
                             self.beam_contact(beam.target, self.project.beam_input_port(beam))))
        visual.set_endpoints(points)
        if key in self.internal_returns:
            entry = self.beam_contact(beam.source, "input")
            self.internal_returns[key].set_endpoints(np.asarray((entry, points[0])))

    def update_placements(self, project):
        poses = project.placements
        if self.board_size != (project.board_width_mm, project.board_height_mm) or self.placements.keys() != poses.keys():
            return False
        if self.hole_grid != project.hole_grid:
            self.hole_grid = project.hole_grid
            self.update_hole_grid()
        height_changed = self.beam_height_mm != project.beam_height_mm
        self.beam_height_mm = project.beam_height_mm
        before_stages = self.stage_by_payload
        self.stage_by_payload = project.stages_by_payload()
        beams = set()
        for key, pose in poses.items():
            if height_changed or self.placements[key] != pose or before_stages.get(key) != self.stage_by_payload.get(key):
                self.update_optics(key, pose)
                self.placements[key] = pose
                beams.update(self.incident[key])
        for key in beams:
            self.update_beam(key)
        self.plotter.reset_camera_clipping_range()
        return True

    def bounds(self, key):
        if key is PLACED_OPTICS:
            keys = self.parts
        else:
            keys = (key,) if key in self.parts else ()
        actors = [actor for part_id in keys for actor, _ in self.parts[part_id]]
        for part_id in keys:
            post = self.posts.get(part_id)
            if post is not None and post.visibility:
                actors.append(post)
        if not actors:
            return None
        bounds = np.array([actor.bounds for actor in actors]).reshape(-1, 3, 2)
        return tuple(np.column_stack((bounds[:, :, 0].min(axis=0), bounds[:, :, 1].max(axis=0))).ravel())

    def set_presentation(self, presentation):
        self.presentation = presentation
        plotter = self.plotter
        plotter.remove_all_lights()
        is_dark = theme_tokens()["is_dark"]
        if presentation:
            if is_dark:
                plotter.set_background("#0b1324", top="#182742")
            else:
                plotter.set_background("#e8edf2", top="#fafbfd")
            width, height = self.board_size
            center = np.array((width / 2, height / 2, 0))
            span = max(width, height)
            for direction, intensity, color, positional in (
                ((-0.9, -1.2, 1.9), 0.98, "#fff3e5", False),
                ((1.6, -0.6, 0.9), 0.47, "#e5efff", False),
                ((-0.63, 0.62, 1.0), 0.54, "#ffffff", True),
            ):
                plotter.add_light(pv.Light(position=center + span * np.asarray(direction), focal_point=center,
                                           light_type="scene light", color=color, intensity=intensity,
                                           positional=positional, cone_angle=75))
            plotter.add_light(pv.Light(light_type="headlight", intensity=0.25))
            enable_studio_reflections(plotter.renderer)
            plotter.enable_ssao(radius=4, bias=0.4, kernel_size=16)
        else:
            plotter.set_background("#0b1324" if is_dark else "#f7f9fb")
            plotter.enable_lightkit()
            plotter.renderer.UseImageBasedLightingOff()
            plotter.disable_ssao()
        for actor, material in self.surfaces:
            material.apply(actor, presentation)
        self.table_texture.SetUseSRGBColorSpace(presentation)
        if presentation:
            self.table_top.SetTexture(None)
            self.table_top.prop.SetBaseColorTexture(self.table_texture)
            self.table_top.prop.SetNormalTexture(self.table_normals)
        else:
            self.table_top.prop.RemoveAllTextures()
            self.table_top.SetTexture(self.table_texture)
        for beam in (*self.beams.values(), *self.internal_returns.values()):
            beam.set_presentation(presentation)


def render_layout_png(project, catalog, filename, size, camera=None, *, presentation=False,
                      show_breadboard=True, show_support_rods=True, renderer=None):
    plotter = pv.Plotter(off_screen=True, window_size=size, lighting="none")
    try:
        scene = TableScene(plotter, project, catalog, {}, presentation=presentation,
                   show_breadboard=show_breadboard, show_support_rods=show_support_rods)
        scene.update_envelopes(project,renderer)
        if camera is None:
            isometric_view(plotter)
        elif isinstance(camera, pv.Camera):
            plotter.camera = camera.copy()
        else:
            plotter.camera_position = camera
        plotter.show(auto_close=False)
        return plotter.screenshot(filename, scale=2)
    finally:
        plotter.close()


class LayoutPreview(QDialog):
    locateRequested = Signal(str)

    def __init__(self, project, catalog):
        # The first QOpenGLWidget in an already visible widget hierarchy can
        # recreate its native window. Keep VTK in the preview's own hierarchy.
        super().__init__()
        self.setWindowTitle(ui_text("3D Layout"))
        self.resize(1060, 730)
        self.project = project
        self.catalog = catalog
        self.scene_dirty = True
        self.rebuild_requested = True
        self.reset_view = True
        self.mesh_cache = {}
        self.scene = None
        self.envelope_renderer = None
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self.rebuild)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        isometric = QPushButton(ui_text("Isometric"))
        isometric.clicked.connect(self.show_iso)
        bar.addWidget(isometric)
        top = QPushButton(ui_text("Top"))
        top.clicked.connect(self.show_top)
        bar.addWidget(top)
        self.focus = QComboBox()
        self.focus.setAccessibleName(ui_text("Focus on component"))
        self.focus.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.focus.setMinimumContentsLength(15)
        self.focus.addItem(ui_message("Full Table"), None)
        self.focus.currentIndexChanged.connect(self.fit_selection)
        bar.addWidget(self.focus, 1)
        self.locate = QPushButton(ui_text("Locate in Layout"))
        self.locate.clicked.connect(self.locate_component)
        bar.addWidget(self.locate)
        self.profile = QComboBox()
        self.profile.setAccessibleName(ui_text("Rendering Style"))
        self.profile.addItem(ui_message("Working"), False)
        self.profile.addItem(ui_message("Presentation"), True)
        self.profile.currentIndexChanged.connect(self.change_profile)
        bar.addWidget(self.profile)
        self.details_button = QPushButton(ui_text("CAD Coverage…"))
        self.details_button.clicked.connect(self.show_coverage)
        bar.addWidget(self.details_button)
        export = QPushButton(ui_text("Export PNG…"))
        export.clicked.connect(self.export_image)
        bar.addWidget(export)
        self.breadboard = QCheckBox(ui_text("Breadboard"))
        self.support_rods = QCheckBox(ui_text("Support Rods"))
        for checkbox in (self.breadboard, self.support_rods):
            checkbox.setChecked(True)
            checkbox.toggled.connect(self.change_support_visibility)
        self.scene_controls = (isometric, top, self.focus, self.profile, export,
                               self.breadboard, self.support_rods)
        layout.addLayout(bar)
        self.plotter = make_plotter(self)
        layout.addWidget(self.plotter.interactor, 1)
        self.summary = QLabel(ui_text("Preparing 3D preview…"))
        self.summary.setProperty("role", "secondary")
        footer = QHBoxLayout()
        footer.addWidget(self.summary, 1)
        self.spectrum = QToolButton()
        self.spectrum.setText(ui_text("Spectrum"))
        self.spectrum.setToolTip(ui_text("Show wavelength ranges and reference wavelengths"))
        self.spectrum.setPopupMode(QToolButton.InstantPopup)
        self.spectrum_menu = QMenu(self.spectrum)
        self.spectrum.setMenu(self.spectrum_menu)
        self.spectrum.hide()
        self.spectrum_labels = ()
        footer.addWidget(self.spectrum)
        footer.addWidget(self.breadboard)
        footer.addWidget(self.support_rods)
        layout.addLayout(footer)
        self.set_controls_ready(False)
        self.plotter.add_axes()

    def present(self, owner):
        if self.windowHandle() is None:
            self.winId()
        self.windowHandle().setTransientParent(owner.windowHandle())
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        if self.scene_dirty and not self.refresh_timer.isActive():
            self.refresh_timer.start(0)

    def set_project(self, project, *, placements_only=False):
        changed_project = project is not self.project
        if changed_project:
            self.reset_view = True
            self.summary.setText(ui_text("Updating 3D preview…"))
        self.project = project
        self.rebuild_requested |= changed_project or not placements_only
        self.scene_dirty = True
        self.set_controls_ready(False)
        if self.isVisible():
            self.refresh_timer.start(100)

    def showEvent(self, event):
        super().showEvent(event)
        if self.scene_dirty:
            self.refresh_timer.start(0)

    def hideEvent(self, event):
        self.refresh_timer.stop()
        super().hideEvent(event)

    def set_spectrum(self, labels):
        if self.spectrum_labels == labels:
            return
        self.spectrum_labels = labels
        self.spectrum_menu.clear()
        for line in labels:
            label = QLabel(line)
            label.setTextFormat(Qt.PlainText)
            label.setContentsMargins(12,5,12,5)
            row = QWidgetAction(self.spectrum_menu)
            row.setDefaultWidget(label)
            self.spectrum_menu.addAction(row)
        self.spectrum.setVisible(bool(labels))

    def set_controls_ready(self, ready):
        self.spectrum.setEnabled(ready)
        for control in self.scene_controls:
            control.setEnabled(ready)
        self.locate.setEnabled(ready and isinstance(self.focus.currentData(), str))
        self.details_button.setEnabled(ready and bool(self.project.placements))

    def rebuild(self):
        if not self.isVisible():
            return
        try:
            self.plotter.suppress_rendering = True
            try:
                if self.rebuild_requested or not self.scene.update_placements(self.project):
                    self.rebuild_scene()
                envelope_note = self.scene.update_envelopes(self.project,self.envelope_renderer)
            finally:
                self.plotter.suppress_rendering = False
            self.plotter.render()
        except (OSError, RuntimeError, TypeError, ValueError, sqlite3.Error) as error:
            self.rebuild_requested = True
            self.summary.setText(ui_message(f"Could not build 3D preview. {error}"))
            self.set_controls_ready(False)
            return
        total = len(self.scene.parts)
        placeholder = len(self.scene.placeholders)
        beam_height = self.scene.beam_height_mm
        summary = f"Placed: {total}  ·  With CAD: {total - placeholder}  ·  Placeholders: {placeholder}"
        if beam_height is not None:
            summary += f"  ·  Beam height: {beam_height:g} mm"
        if envelope_note:
            summary += "  ·  " + envelope_note
        if self.scene.height_issues:
            summary += f"  ·  Height checks: {len(self.scene.height_issues)}"
        self.summary.setText(ui_message(summary))
        self.set_spectrum(self.scene.spectrum_labels)
        self.scene_dirty = False
        self.rebuild_requested = False
        self.reset_view = False
        self.set_controls_ready(True)

    def rebuild_scene(self):
        camera = None if self.reset_view else self.plotter.camera.copy()
        focused = None if self.reset_view else self.focus.currentData()
        self.plotter.clear_actors()
        self.scene = TableScene(self.plotter, self.project, self.catalog, self.mesh_cache,
                                presentation=self.profile.currentData(), show_breadboard=self.breadboard.isChecked(),
                                show_support_rods=self.support_rods.isChecked())
        with QSignalBlocker(self.focus):
            self.focus.clear()
            self.focus.addItem(ui_message("Full Table"), None)
            if self.scene.parts:
                self.focus.addItem(ui_message("Placed Optics"), PLACED_OPTICS)
            for part in self.project.components.values():
                if part.id in self.scene.parts:
                    self.focus.addItem(part.caption, part.id)
            self.focus.setCurrentIndex(max(0, self.focus.findData(focused)))
        if camera is None:
            self.plotter.disable_parallel_projection()
            isometric_view(self.plotter, render=False)
        elif focused is not None and self.focus.currentData() is None:
            self.plotter.reset_camera(render=False)
        else:
            self.plotter.camera = camera
        self.plotter.reset_camera_clipping_range()

    def show_iso(self):
        self.plotter.disable_parallel_projection()
        isometric_view(self.plotter, bounds=self.scene.bounds(self.focus.currentData()))

    def show_top(self):
        self.plotter.enable_parallel_projection()
        self.plotter.view_xy(bounds=self.scene.bounds(self.focus.currentData()))

    def fit_selection(self):
        if self.scene is not None and not self.scene_dirty:
            key = self.focus.currentData()
            self.locate.setEnabled(isinstance(key, str))
            self.plotter.reset_camera(bounds=self.scene.bounds(key))

    def locate_component(self):
        key = self.focus.currentData()
        if isinstance(key, str):
            self.locateRequested.emit(key)

    def change_profile(self):
        if self.scene is not None and not self.scene_dirty:
            self.scene.set_presentation(self.profile.currentData())
            self.plotter.render()

    def change_support_visibility(self):
        if self.scene is not None and not self.scene_dirty:
            self.scene.set_support_visibility(show_breadboard=self.breadboard.isChecked(),
                                              show_support_rods=self.support_rods.isChecked())
            self.plotter.render()

    def show_coverage(self):
        parts = [part for part in self.project.components.values() if part.id in self.project.placements]
        records = self.catalog.model_records_for_parts(assembly_models(parts))
        lines = []
        for part in parts:
            message = component_cad_status(part, records)
            if part.id in self.scene.placeholders:
                message += f"\nPlaceholder · {self.scene.placeholders[part.id] or 'No usable CAD.'}"
            elif part.id in self.scene.assembly_notes:
                message += f"\n{self.scene.assembly_notes[part.id]}"
            if part.id in self.scene.height_issues:
                message += f"\n{self.scene.height_issues[part.id]}"
            lines.append(f"{part.caption} · {part.model_description}\n{message}")
        dialog = QMessageBox(self)
        dialog.setWindowTitle(ui_text("CAD Coverage"))
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(ui_message(self.summary.text()))
        dialog.setInformativeText(ui_text("Use the CAD and Mount fields in Schematic Properties to assign geometry."))
        dialog.setDetailedText(ui_message("\n\n".join(lines)))
        dialog.setStandardButtons(QMessageBox.StandardButton.Close)
        dialog.exec()

    def export_image(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, ui_text("Export 3D View"), "OpticraftStudio.png", ui_message("PNG (*.png)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if filename:
            path = str(Path(filename).with_suffix(".png"))
            try:
                if QApplication.platformName() == "offscreen":
                    size = (max(self.plotter.width(), 640), max(self.plotter.height(), 480))
                    render_layout_png(self.project, self.catalog, path, size, self.plotter.camera,
                                      presentation=self.profile.currentData(),
                                      show_breadboard=self.breadboard.isChecked(),
                                      show_support_rods=self.support_rods.isChecked(), renderer=self.envelope_renderer)
                else:
                    self.plotter.screenshot(path, scale=2)
            except (OSError, RuntimeError, ValueError) as error:
                QMessageBox.warning(self, ui_text("Could Not Export Image"), ui_message(str(error)))

    def dispose(self):
        self.refresh_timer.stop()
        self.close()
        self.plotter.close()
        self.deleteLater()

