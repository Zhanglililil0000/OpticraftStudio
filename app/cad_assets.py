"""Local CAD import and millimeter-based component alignment."""

import json
from dataclasses import asdict, dataclass
from html import escape
from io import BytesIO
from pathlib import Path

import numpy as np
import pyvista as pv
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader, vtkXMLPolyDataWriter


AXES = {
    f"{sign}{axis}": np.eye(3)[index] * factor
    for index, axis in enumerate("XYZ") for sign, factor in (("+", 1), ("-", -1))
}


def place_points(points, yaw, position):
    angle = np.radians(yaw)
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    return np.asarray(points) @ rotation.T + position


def aligned_top_view_svg(name, mesh, alignment):
    def point_text(xy):
        return f"{xy[0]:.3f} {xy[1]:.3f}"

    points = alignment.transform(mesh.points)
    aligned = pv.PolyData(points, mesh.faces).clean(tolerance=1e-5, absolute=True)
    edges = aligned.extract_feature_edges(feature_angle=25, boundary_edges=True,
                                          non_manifold_edges=False, manifold_edges=False)
    vertices = np.round(np.column_stack((edges.points[:, 0], -edges.points[:, 1])), 3)
    outline = [(x, -y) for x, y in plan_footprint(mesh, alignment)]
    if len(outline) < 3:
        raise ValueError("The projected CAD has no area in the board plane.")

    segments = set()
    connectivity = edges.lines
    cursor = 0
    while cursor < len(connectivity):
        count = connectivity[cursor]
        line = vertices[connectivity[cursor + 1:cursor + 1 + count]]
        cursor += count + 1
        for start, end in zip(line, line[1:]):
            if np.dot(start - end, start - end) >= 0.04 ** 2:
                segments.add(tuple(sorted((tuple(start), tuple(end)))))

    polygon = " ".join(point_text(point) for point in outline)
    strokes = " ".join(f"M {point_text(start)} L {point_text(end)}" for start, end in sorted(segments))
    xy_min = np.min(outline, axis=0) - 1
    xy_max = np.max(outline, axis=0) + 1
    width, height = xy_max - xy_min
    pixel_scale = 320 / max(width, height)
    thickness = max(width, height) * 0.006
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{round(width * pixel_scale)}" '
            f'height="{round(height * pixel_scale)}" viewBox="{point_text(xy_min)} {width:.3f} {height:.3f}">\n'
            f'  <title>{escape(name)} · Top View</title>\n'
            f'  <polygon points="{polygon}" fill="none" stroke="#516f8c" stroke-width="{thickness:.3f}"/>\n'
            f'  <path d="{strokes}" fill="none" stroke="#607f9c" '
            f'stroke-width="{thickness * 0.65:.3f}" stroke-linecap="round"/>\n'
            '</svg>\n')


@dataclass(frozen=True)
class Alignment:
    anchor: tuple
    optical_point: tuple
    forward: str = "+X"
    up: str = "+Z"

    def rotation(self):
        try:
            forward, up = AXES[self.forward], AXES[self.up]
        except (KeyError, TypeError) as error:
            raise ValueError("Choose valid Forward and Up axes.") from error
        if abs(forward @ up) > 0:
            raise ValueError("Forward and Up must use perpendicular axes.")
        return np.stack((forward, np.cross(up, forward), up))

    def transform(self, xyz, yaw=0, position=(0, 0, 0)):
        local = (np.asarray(xyz) - self.anchor) @ self.rotation().T
        return place_points(local, yaw, position)

    def optical_position(self, placement):
        return self.transform(self.optical_point, placement.yaw_deg, (placement.x_mm, placement.y_mm, 0))

    def to_json(self):
        return json.dumps(asdict(self), allow_nan=False)

    @classmethod
    def from_json(cls, value):
        alignment = cls(**json.loads(value))
        coordinates = []
        for point in (alignment.anchor, alignment.optical_point):
            coords = np.asarray(point, dtype=float)
            if coords.shape != (3,) or not np.isfinite(coords).all():
                raise ValueError("Model alignment points must have three finite coordinates.")
            coordinates.append(tuple(coords.tolist()))
        alignment.rotation()
        return cls(*coordinates, alignment.forward, alignment.up)

    @classmethod
    def from_bounds(cls, bounds, forward="+X", up="+Z"):
        extents = np.asarray(bounds).reshape(3, 2)
        center = extents.mean(axis=1)
        anchor = center.copy()
        height_axis = AXES[up]
        index = int(np.abs(height_axis).argmax())
        anchor[index] = extents[index, 0 if height_axis[index] > 0 else 1]
        return cls(tuple(anchor), tuple(center), forward, up)


def read_step(original):
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    reader = STEPControl_Reader()
    if reader.ReadStream("component.step", BytesIO(original)) != IFSelect_RetDone:
        raise ValueError("The STEP file could not be read.")
    reader.SetSystemLengthUnit(1.0)
    if not reader.TransferRoots():
        raise ValueError("The STEP file contains no transferable shapes.")
    shape = reader.OneShape()
    mesher = BRepMesh_IncrementalMesh(shape, 0.12, False, 0.24, True)
    if not mesher.IsDone():
        raise ValueError("Could not tessellate the STEP geometry.")
    points, triangles = [], []
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    as_face = getattr(TopoDS, "Face_s", None) or TopoDS.Face
    while faces.More():
        face = as_face(faces.Current())
        location = TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, location)
        if mesh is not None:
            offset = len(points) - 1
            transform = location.Transformation()
            for i in range(1, mesh.NbNodes() + 1):
                point = mesh.Node(i).Transformed(transform)
                points.append((point.X(), point.Y(), point.Z()))
            reverse = face.Orientation() == TopAbs_REVERSED
            for i in range(1, mesh.NbTriangles() + 1):
                a, b, c = mesh.Triangle(i).Get()
                if reverse:
                    b, c = c, b
                triangles.extend((3, offset + a, offset + b, offset + c))
        faces.Next()
    if not triangles:
        raise ValueError("The STEP file has no triangulated faces.")
    return pv.PolyData(np.asarray(points), np.asarray(triangles))


def encode_mesh(mesh):
    writer = vtkXMLPolyDataWriter()
    writer.SetInputData(mesh)
    writer.SetDataModeToBinary()
    writer.WriteToOutputStringOn()
    if not writer.Write():
        raise ValueError("The preview mesh could not be generated.")
    return writer.GetOutputString().encode("utf-8")


def decode_mesh(data):
    reader = vtkXMLPolyDataReader()
    reader.ReadFromInputStringOn()
    reader.SetInputString(data)
    reader.Update()
    mesh = pv.wrap(reader.GetOutput())
    if not mesh.n_faces or not np.isfinite(mesh.points).all():
        raise ValueError("The stored preview mesh does not contain a valid triangle surface.")
    return mesh


def plan_footprint(mesh, alignment):
    """Return the convex top-view outline in millimeters relative to the mount."""
    projected = alignment.transform(mesh.points)[:, :2]
    projected = projected[np.isfinite(projected).all(axis=1)]
    points = sorted(set(map(tuple, projected)))

    def hull_edge(ordered):
        edge = []
        for x, y in ordered:
            while len(edge) >= 2:
                ax, ay = edge[-2]
                bx, by = edge[-1]
                if (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0:
                    break
                edge.pop()
            edge.append((x, y))
        return edge

    return hull_edge(points)[:-1] + hull_edge(reversed(points))[:-1]


def import_cad(path):
    path = Path(path)
    original = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix in (".step", ".stp"):
        mesh = read_step(original)
    elif suffix in (".stl", ".ply"):
        mesh = pv.read(path)
    else:
        raise ValueError("Choose a STEP, STL or PLY file.")
    mesh = mesh.triangulate(pass_verts=False, pass_lines=False)
    if not mesh.n_faces or not np.isfinite(mesh.points).all():
        raise ValueError("The file does not contain a valid triangle surface.")
    return original, mesh

