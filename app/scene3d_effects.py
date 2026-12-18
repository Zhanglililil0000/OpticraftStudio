"""Render the tabletop finish and laser beams from the existing layout geometry."""

from math import ceil

import numpy as np
import pyvista as pv
from vtkmodules.vtkRenderingCore import vtkGlyph3DMapper, vtkPointGaussianMapper

from beam_ui import beam_style


def tabletop_meshes(width, depth):
    bevel = min(2.0, width / 6, depth / 6)

    def corners(inset, z):
        return [(inset, inset, z), (width - inset, inset, z),
                (width - inset, depth - inset, z), (inset, depth - inset, z)]

    def band(lower, upper, *, bottom=False):
        faces = []
        for corner in range(4):
            next_corner = (corner + 1) % 4
            faces.extend((4, corner, next_corner, next_corner + 4, corner + 4))
        if bottom:
            faces.extend((4, 3, 2, 1, 0))
        return pv.PolyData(np.asarray(lower + upper), faces)

    top_vertices = corners(bevel, 0.0)
    upper = corners(0.0, -bevel)
    lower = corners(0.0, -10.0)
    top = pv.PolyData(np.asarray(top_vertices), [4, 0, 1, 2, 3]).triangulate()
    top.active_texture_coordinates = np.asarray(top_vertices)[:, :2] / (145.0, 34.0)
    top = top.compute_normals(cell_normals=False)
    top.GetPointData().SetTangents(pv.convert_array(np.tile((1.0, 0.0, 0.0), (4, 1)), name="Tangents"))
    return top, band(upper, top_vertices), band(lower, upper, bottom=True)


def brushed_aluminum_textures():
    rng = np.random.default_rng(23)
    fine_rows = rng.normal(0, 1, (160, 1))
    streaks = rng.normal(0, 1, (160, 320))
    # Average along the drawing direction so microtexture follows the grain.
    elongated = sum(np.roll(streaks, shift, axis=1) for shift in range(-15, 16)) / np.sqrt(31)
    grain = 230 + 4.0 * fine_rows + 4.5 * elongated
    base = np.repeat(np.clip(grain, 0, 255).astype(np.uint8)[..., None], 3, axis=2)
    across_grain = 0.018 * (np.roll(grain, -1, axis=0) - np.roll(grain, 1, axis=0))
    along_grain = 0.018 * (np.roll(grain, -1, axis=1) - np.roll(grain, 1, axis=1))
    normals = np.stack((along_grain, across_grain, np.ones_like(grain)), axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    normal_map = np.rint((normals + 1) * 127.5).astype(np.uint8)
    textures = pv.numpy_to_texture(base), pv.numpy_to_texture(normal_map)
    for texture in textures:
        texture.repeat = True
        texture.interpolate = True
        texture.mipmap = True
    return textures


def hole_marker(plotter, name, *, rim):
    disc = pv.Disc(inner=2.1 if rim else 0, outer=3.0 if rim else 2.1, r_res=1, c_res=20)
    if rim:
        points = disc.points.copy()
        points[:, 2] = np.where(np.linalg.norm(points[:, :2], axis=1) > 2.5, 0.18, 0.0)
        disc.points = points
        disc.compute_normals(cell_normals=False, inplace=True)
    mapper = vtkGlyph3DMapper()
    mapper.SetSourceData(disc)
    mapper.SetInputData(pv.PolyData())
    mapper.ScalingOff()
    mapper.OrientOff()
    mapper.ScalarVisibilityOff()
    actor = pv.Actor(mapper=mapper)
    actor.prop.color = "#a4b1be" if rim else "#465563"
    actor.prop.lighting = rim
    plotter.add_actor(actor, name=name, reset_camera=False, pickable=False, render=False)
    return actor


def spectrum_rgb(band, fractions):
    stops = np.asarray([pv.Color(c).float_rgb for c in band.colors])
    x = np.linspace(0,1,len(stops))
    return np.round(255*np.column_stack([np.interp(fractions,x,c) for c in stops.T])).astype(np.uint8)


class LaserBeam:
    def __init__(self, plotter, beam, *, internal=False, band=None):
        prefix = 'return-' if internal else ''
        self.beam = beam
        self.band = band
        self.line = pv.Line((0, 0, 0), (1, 0, 0),resolution=24 if band else 1)
        options = {}
        if band:
            self.line["spectrum"] = spectrum_rgb(band,np.linspace(0,1,self.line.n_points))
            options = dict(scalars="spectrum",rgb=True)
        color = np.asarray(pv.Color(beam_style(beam.wavelength_nm)[0]).float_rgb)
        self.color = color / color.max()
        self.core = plotter.add_mesh(self.line, name=f"{prefix}beam:{beam.id}", color=None if band else self.color, **options,
                                     line_width=2, render_lines_as_tubes=True, lighting=False,
                                     pickable=False, reset_camera=False, render=False)

        self.halo_mapper = vtkPointGaussianMapper()
        self.halo_mapper.SetInputData(pv.PolyData())
        self.halo_mapper.SetEmissive(False)
        self.halo_mapper.ScalarVisibilityOff()
        self.halo = pv.Actor(mapper=self.halo_mapper)
        self.halo.prop.color = self.color
        self.halo.prop.lighting = False
        self.halo.SetUseBounds(False)
        plotter.add_actor(self.halo, name=f"{prefix}halo:{beam.id}", reset_camera=False, pickable=False, render=False)

    def set_endpoints(self, points):
        self.line.points = np.linspace(*points,self.line.n_points) if self.band else points
        length = float(np.linalg.norm(points[1] - points[0]))
        visible = length > 1e-6
        self.core.visibility = visible
        self.halo.visibility = visible
        if visible:
            samples = min(2048, max(2, ceil(length / 1.65) + 1))
            self.halo_mapper.SetInputData(pv.PolyData(np.linspace(points[0], points[1], samples)))

    def set_presentation(self, presentation):
        white = 0.57 if presentation else 0.30
        self.core.prop.color = self.color * (1 - white) + white
        self.core.prop.line_width = 3.5 if self.band else (2.5 if presentation else 2.0)
        self.halo_mapper.SetScaleFactor(2.65 if presentation else 1.68)
        self.halo.prop.opacity = 0.20 if presentation else 0.15
