"""Project files should survive editing and reject ambiguous input."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from project import Project


class ProjectFileTests(unittest.TestCase):
    def test_repeated_placement_key(self):
        raw = '{"version":3,"components":[],"beams":[],"layout":{"placements":{"a":{},"a":{}}}}'
        with patch.object(Path, "read_text", return_value=raw):
            with self.assertRaisesRegex(ValueError, "Duplicate project field"):
                Project.load("duplicate.opticraft")

    def test_version_requires_integer(self):
        for version in (True, 1.0, "1", None):
            with self.subTest(version=version), self.assertRaises(ValueError):
                Project.from_data({"version": version, "components": []})

    def test_example(self):
        project = Project.load(ROOT / "Test" / "TestSetup.opticraft")
        self.assertTrue(project.components)
        self.assertTrue(project.beams)
