"""Geometry regressions for Layout's calibrated optical alignment."""

from dataclasses import replace
from math import atan2, cos, degrees, isclose, radians, sin
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from component_geometry import ComponentGeometry
from layout_orientation import PortRay, align_placement, reflected_target, reflection_yaw
from placement_geometry import rotate_xy
from project import OPTICAL_REFERENCE, Beam, Component, Placement, Project


class ReflectionYawTests(unittest.TestCase):
    def test_yaw_rotates_the_offset_optical_point(self):
        anchor = np.array((120.0, 95.0))
        pivot = np.array((17.5, -4.0))
        yaw = radians(-132)
        rotation = np.array(((cos(yaw), -sin(yaw)), (sin(yaw), cos(yaw))))
        spot = anchor + rotation @ pivot
        endpoints = []
        for angle, distance in ((yaw - radians(38), 120), (yaw + radians(38), 75)):
            endpoints.append(spot + distance * np.array((cos(angle), sin(angle))))

        result = reflection_yaw(anchor, pivot, np.array((1.0, 0.0)), np.array(endpoints), 0)

        self.assertIsNotNone(result)
        self.assertAlmostEqual(degrees(result), -132, places=5)

    def test_suggestion_faces_the_two_rays(self):
        endpoints = np.array(((-40.0, -10.0), (-25.0, 25.0)))
        result = reflection_yaw(np.zeros(2), np.zeros(2), np.array((1.0, 0.0)), endpoints, 0)

        self.assertIsNotNone(result)
        target = (endpoints / np.linalg.norm(endpoints, axis=1)[:, None]).sum(axis=0)
        self.assertTrue(isclose(result, atan2(target[1], target[0]), abs_tol=1e-8))

    def test_undefined_reflection_has_no_suggestion(self):
        for endpoints in (((-40.0, 0), (40.0, 0)), ((0, 0), (20.0, 20.0))):
            with self.subTest(endpoints=endpoints):
                self.assertIsNone(reflection_yaw(np.zeros(2), np.zeros(2), np.array((1.0, 0.0)),
                                                np.array(endpoints), 0))

    def test_infers_the_fold_alongside_a_forward_continuation(self):
        targets = {"straight": (120, 4), "fold": (5, 110)}
        self.assertEqual(reflected_target((0, 0), (-100, 0), targets), "fold")

    def test_distinct_folded_branches_need_an_explicit_choice(self):
        targets = {"one": (5, 110), "two": (110, -120)}
        self.assertIsNone(reflected_target((0, 0), (-100, 0), targets))


class PortAlignmentTests(unittest.TestCase):
    def test_port_ray_rotates_about_an_offset_mount(self):
        port = np.array((12.0, -6.0))
        normal = np.array((0.0, 1.0))
        target = np.array(rotate_xy(*(port + 60.0 * normal), 63.0))
        ray = PortRay("reflected", port, normal, target)
        self.assertEqual(list(ray.candidate_yaws()), [63.0])
        self.assertAlmostEqual(ray.error_degrees(63.0), 0.0)

    def layout(self, symbol):
        project = Project()
        project.components = {
            key: Component(key, "Optics", key, "", "", 0, 0, symbol=kind)
            for key, kind in (("optic", symbol), ("in", "beam_entry"), ("out", "beam_dump"), ("branch", "beam_dump"))
        }
        project.place_many({
            key: Placement(x, y, -25, OPTICAL_REFERENCE)
            for key, x, y in (("optic", 100, 100), ("in", 100, 40), ("out", 100, 160), ("branch", 40, 100))
        })
        project.store_beam(Beam("inlet", "in", "optic"))
        geometry = ComponentGeometry(optical_point=(0, 0, 7.5))
        geometries = dict.fromkeys(project.components, geometry)
        geometries["optic"] = ComponentGeometry(
            optical_point=(0, 0, 7.5),
            ports={"input": (-7.5, 0, 7.5), "transmitted": (7.5, 0, 7.5), "reflected": (0, 7.5, 7.5)},
            port_normals={"input": (-1, 0, 0), "transmitted": (1, 0, 0), "reflected": (0, 1, 0)},
        )
        return project, geometries

    def test_splitter_respects_named_exits(self):
        project, geometries = self.layout("pbs")
        project.store_beam(Beam("straight", "optic", "out", exit_port="transmitted"))
        project.store_beam(Beam("fold", "optic", "branch", exit_port="reflected"))
        original = project.placements["optic"]
        aimed, warning = align_placement(project, geometries, "optic", original)
        self.assertEqual(aimed, replace(original, yaw_deg=90.0))
        self.assertFalse(warning)
        project.store_beam(replace(project.beams["fold"], exit_port="auto"))
        aimed, warning = align_placement(project, geometries, "optic", original)
        self.assertEqual(aimed.yaw_deg, 90.0)
        self.assertIn("Source Exit", warning)

    def test_splitter_returns_do_not_compete_with_the_inlet(self):
        project, geometries = self.layout("pbs")
        for key, port in (("out", "transmitted"), ("branch", "reflected")):
            project.store_beam(Beam(key, "optic", key, exit_port=port))
            project.store_beam(Beam(key + "back", key, "optic"))
        aimed, warning = align_placement(project, geometries, "optic", project.placements["optic"])
        self.assertEqual(aimed.yaw_deg, 90.0)
        self.assertFalse(warning)

    def test_inline_yaw_follows_inlet_and_warns_of_folded_exit(self):
        project, geometries = self.layout("lens")
        project.store_beam(Beam("fold", "optic", "branch", exit_port="transmitted"))
        aimed, warning = align_placement(project, geometries, "optic", project.placements["optic"])
        self.assertEqual(aimed.yaw_deg, 90.0)
        self.assertIn("Transmitted beam is", warning)
        self.assertIn("off the port axis", warning)


if __name__ == "__main__":
    unittest.main()
