"""Build the deterministic release archive and its host trust record."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo

root = Path(__file__).resolve().parent
output = root.parents[1] / "dlc" / "BeamPropagation.opticraft-dlc"
# The loader initializes modules in archive order, dependencies first.
files = (
    "manifest.json", "beam_spectrum.py", "dispersion.py", "dispersion_ui.py",
    "wavelength_ui.py", "preferences_ui.py", "component_ui.py", "gaussian_beam.py",
    "media.py", "network.py", "beam_overlay.py", "balance_ui.py", "beam_surface.py",
    "beam_profile.py", "beam_simulation_ui.py",
)
output.parent.mkdir(exist_ok=True)
with ZipFile(output, "w") as archive:
    for name in files:
        source = (root / name).read_text(encoding="utf8")
        if name.endswith(".py"):
            compile(source, name, "exec")
        entry = ZipInfo(name)
        entry.create_system = 0
        archive.writestr(entry, source.encode("utf8"))
digest = sha256(output.read_bytes()).hexdigest()
(root.parents[1] / "app" / "trusted_features.py").write_text(
    f'# Generated from reviewed feature sources by build.py\nTRUSTED = {{"beam-propagation": "{digest}"}}\n',
    encoding="utf8", newline="\n")
print(output, digest)
