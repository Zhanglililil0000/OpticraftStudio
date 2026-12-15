"""Resolve each assembly's bodies and optical contacts in its mounting frame."""

from dataclasses import dataclass, field, replace
from sqlite3 import Row

import numpy as np

from cad_assets import Alignment, place_points
from library_types import MOUNTABLE_MIRRORS, model_key
from mirror_assembly import (OPTICAL_PORT_FRAMES, MountModel, assembly_fit, geometry_parameters,
                             metadata_for, positive_number, source_frame)
from placement_geometry import mounting_origin
from project import Component
from schematic_symbols import component_symbol
from stage_motion import StageTravel


@dataclass(frozen=True)
class Piece:
    model: Component | MountModel
    asset: Row
    anchor: tuple
    basis: np.ndarray
    offset: tuple = (0, 0, 0)
    seated: bool = False
    stage_group: int | None = None

    def transform(self, points):
        return (np.asarray(points) - self.anchor) @ self.basis.T + self.offset

    @property
    def mesh_key(self):
        return self.asset["digest"], self.asset["mesh_digest"], self.stage_group

    def at_stage_position(self, position_mm):
        if self.stage_group == 1 and position_mm:
            x, y, z = self.offset
            return replace(self, offset=(x + position_mm, y, z))
        return self

    @property
    def footprint_key(self):
        return self.mesh_key, self.anchor, tuple(self.basis.flat), self.offset


@dataclass(frozen=True)
class ComponentGeometry:
    pieces: tuple[Piece, ...] = ()
    optical_point: tuple | None = None
    status: str = ""
    ports: dict[str, tuple] = field(default_factory=dict)
    port_normals: dict[str, tuple] = field(default_factory=dict)
    stage_travel: StageTravel | None = None
    stage_deck_mm: float | None = None

    def contact_point(self, port):
        if port == "auto":
            port = "output"
        point = self.ports.get(port)
        if point is None and port == "transmitted":
            point = self.ports.get("output")
        return self.optical_point if point is None else point

    def ports_share_height(self):
        return (self.optical_point is None
                or all(abs(point[2] - self.optical_point[2]) <= 0.005 for point in self.ports.values()))


def aligned_piece(model, asset):
    if asset is not None:
        try:
            alignment = Alignment.from_json(asset["alignment"])
        except (KeyError, TypeError, ValueError):
            return None, None
        piece = Piece(model, asset, alignment.anchor, alignment.rotation())
        return piece, tuple(piece.transform(alignment.optical_point))
    return None, None


def frame_basis(normal, up):
    forward = np.asarray(normal) / np.linalg.norm(normal)
    side = np.cross(up, forward)
    side /= np.linalg.norm(side)
    return np.column_stack((forward, side, np.cross(forward, side)))


def geometry_with_optic(pieces, optic, optical_point, status=""):
    ports, normals = {}, {}
    if optic is not None:
        for role, name in OPTICAL_PORT_FRAMES.items():
            frame = source_frame(optic.asset, name)
            if frame is not None:
                ports[role] = tuple(optic.transform(frame[0]))
                normals[role] = tuple(optic.basis @ frame[1])
    return ComponentGeometry(pieces, optical_point, status, ports, normals)


def resolve_geometry(part, assets):
    optic, optical_point = aligned_piece(part, assets.get(model_key(part)))
    optic_only = (optic,) if optic is not None else ()
    symbol = component_symbol(part)
    if optic is not None and symbol == "translation_stage":
        metadata = metadata_for(optic.asset)
        travel = StageTravel.from_metadata(metadata)
        if travel is not None:
            files = metadata["assets"]
            if (optic.asset["digest"] == files["source"]["sha256"]
                    and optic.asset["mesh_digest"] in (None, files["mesh"]["sha256"])):
                bodies = tuple(replace(optic, stage_group=group) for group in (0, 1))
                height = geometry_parameters(metadata).get("height_mm")
                return ComponentGeometry(bodies, (0., 0., 0.), stage_travel=travel,
                                         stage_deck_mm=height if positive_number(height) else None)
            return ComponentGeometry(optic_only, optical_point, "Stage travel requires the calibrated DLC mesh.")
    surface = source_frame(optic.asset, "reflecting_surface") if optic is not None and symbol in MOUNTABLE_MIRRORS else None
    if surface is not None:
        optical_point = tuple(optic.transform(surface[0]))
    if part.mount is None:
        return geometry_with_optic(optic_only, optic, optical_point)

    mount, _ = aligned_piece(part.mount, assets.get(model_key(part.mount)))
    if mount is None:
        return geometry_with_optic(optic_only, optic, optical_point, "Mount CAD is unavailable.")
    if optic is None:
        return ComponentGeometry((mount,), None, "Optic CAD is unavailable.")

    compatible, note = assembly_fit(symbol, optic.asset, mount.asset)
    if compatible is False:
        return ComponentGeometry((mount,), None, note)
    seat = source_frame(mount.asset, "optic_seat")
    back_face = source_frame(optic.asset, "back_face")
    if seat is None or back_face is None or (symbol in MOUNTABLE_MIRRORS and surface is None):
        return ComponentGeometry((mount,), None, "The selected CAD files need calibrated assembly faces.")

    seat_point, seat_normal, seat_up = seat
    back_point, back_normal, back_up = back_face
    source = frame_basis(-np.asarray(back_normal), back_up)
    target = mount.basis @ frame_basis(seat_normal, seat_up)
    fitted = Piece(part, optic.asset, back_point, target @ source.T,
                   tuple(mount.transform(seat_point)), seated=True)
    optical_anchor = surface[0] if surface is not None else Alignment.from_json(optic.asset["alignment"]).optical_point
    return geometry_with_optic((mount, fitted), fitted, tuple(fitted.transform(optical_anchor)),
                               note if compatible is None else "")


def board_points(points, placement, optical_point=None, beam_height=None):
    return place_points(points, placement.yaw_deg, mounting_origin(placement, optical_point, beam_height))
