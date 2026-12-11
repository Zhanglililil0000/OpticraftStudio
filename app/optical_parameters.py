"""Migration of the numeric fields saved by older schematic projects."""

import math


LABELS = {
    "focal_length_mm": "Focal Length (mm)",
    "wavelength_nm": "Wavelength (nm)",
    "transmission_percent": "Transmission (%)",
    "fast_axis_deg": "Fast Axis (°)",
    "thickness_mm": "Thickness (mm)",
    "frequency_hz": "Frequency (Hz)",
}

LEGACY_APERTURE_FIELD = "clear_aperture_mm"


def legacy_parameter_text(values):
    return "\n".join(f"{LABELS[key]} {value:g}" for key, value in values.items())


def validate_optical_parameters(values):
    if not isinstance(values, dict) or values.keys() - LABELS.keys():
        raise ValueError("The project contains unrecognized optical parameters.")
    for key, value in values.items():
        label = LABELS[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"Enter a finite value for {label}.")
        if key == "focal_length_mm":
            if value == 0:
                raise ValueError("Focal length must be nonzero.")
        elif key == "transmission_percent":
            if not 0 <= value <= 100:
                raise ValueError("Transmission must be between 0 and 100%.")
        elif key == "fast_axis_deg":
            if not -360 <= value <= 360:
                raise ValueError("Fast axis must be between -360° and 360°.")
        elif value <= 0:
            raise ValueError(f"Enter a positive value for {label}.")
