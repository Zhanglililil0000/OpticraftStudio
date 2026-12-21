"""Discover the independent feature test suite in the project regression run."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extensions"))
from BeamPropagation.test_gaussian_beam import GaussianTests
