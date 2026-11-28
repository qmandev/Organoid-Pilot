"""Reading a TIFF's physical calibration, and refusing when it is not known.

OrganoidProject.md §14.1: voxel size comes from the image's own calibration
(x and y from XResolution/YResolution, z from ImageJ `spacing`, or OME
PhysicalSize*), in micrometres. A missing z spacing or an unknown unit stops
the measurement; it is never defaulted. §13 found two tools that default
silently: 3DCellScope's TIFF reader (z = 1, OME sizes ignored) and
SlicerOMEZarr's unit conversion (unknown unit = 1.0).

Arrays are (z, y, x). Every function here is pure Python and runs outside
Slicer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# Length units, to micrometres. Anything else is refused.
UNIT_TO_UM = {
    "micron": 1.0, "microns": 1.0, "um": 1.0, "µm": 1.0, "μm": 1.0,
    "micrometer": 1.0, "micrometre": 1.0,
    "nm": 1e-3, "nanometer": 1e-3, "nanometre": 1e-3,
    "mm": 1e3, "millimeter": 1e3, "millimetre": 1e3,
    "cm": 1e4, "centimeter": 1e4, "centimetre": 1e4,
    "m": 1e6, "meter": 1e6, "metre": 1e6,
}

# TIFF ResolutionUnit: 2 = inch, 3 = centimetre. 1 (none) has no length.
_RESUNIT_TO_UM = {2: 25400.0, 3: 1e4}


class Refusal(Exception):
    """An explicit stop that names the problem (the protocol's "refused")."""


@dataclass(frozen=True)
class Calibration:
    spacing_zyx_um: tuple[float, float, float]
    origin_zyx_um: tuple[float, float, float] = (0.0, 0.0, 0.0)
    source: str = ""                       # where each number came from
    notes: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict:
        return {"spacing_zyx_um": list(self.spacing_zyx_um),
                "origin_zyx_um": list(self.origin_zyx_um),
                "source": self.source, "notes": list(self.notes)}


def unit_to_um(unit: str | None) -> float:
    """The factor from `unit` to micrometres, or a refusal."""
    if unit is None or str(unit).strip() == "":
        raise Refusal("no length unit is recorded")
    key = str(unit).strip()
    if key in UNIT_TO_UM:
        return UNIT_TO_UM[key]
    if key.lower() in UNIT_TO_UM:
        return UNIT_TO_UM[key.lower()]
    raise Refusal(f"unknown length unit {unit!r}")


def _positive(name: str, v: float) -> float:
    v = float(v)
    if not (v > 0 and v < float("inf")):
        raise Refusal(f"{name} is not a positive finite size: {v!r}")
    return v


def read_tiff_calibration(path: str | Path) -> Calibration:
    """The voxel size of a 3D TIFF, from OME metadata or ImageJ metadata.

    OME-TIFF: PhysicalSizeX/Y/Z with their units (default unit µm, as the
    OME schema states). ImageJ TIFF: XResolution/YResolution in pixels per
    `unit`, and `spacing` for z in the same unit. A TIFF with neither is
    refused, even if it has a TIFF ResolutionUnit, because z is then unknown.
    """
    import tifffile

    path = Path(path)
    with tifffile.TiffFile(path) as t:
        if t.is_ome and t.ome_metadata:
            return _from_ome(t.ome_metadata, path.name)
        ij = t.imagej_metadata
        if ij:
            return _from_imagej(t.pages[0].tags, ij, path.name)
        tags = t.pages[0].tags
        if "ResolutionUnit" in tags and int(tags["ResolutionUnit"].value) in _RESUNIT_TO_UM:
            raise Refusal(f"{path.name}: x and y are calibrated (TIFF ResolutionUnit) but z spacing "
                          "is not recorded; it is never defaulted")
        raise Refusal(f"{path.name}: no OME or ImageJ calibration; voxel size unknown")


# Pixels per inch that screen and print software writes by default. A file "calibrated" in inches at one of these
# carries a DPI, not a voxel size (Zenodo 4419984's hyperstacks: 96 and 300 px/inch, z 1/96 or 1/300 inch).
DPI_DEFAULTS = {72.0, 96.0, 150.0, 300.0, 600.0}


def _from_imagej(tags, ij: dict, name: str) -> Calibration:
    unit = str(ij.get("unit") or "").strip().lower()
    if unit in ("inch", "inches", "in") and "XResolution" in tags:
        xr = tags["XResolution"].value
        ppi = xr[0] / xr[1] if xr[1] else 0
        if round(ppi, 6) in DPI_DEFAULTS:
            raise Refusal(f"{name}: calibrated at {ppi:g} pixels per inch, a screen/print DPI default, not a voxel size; "
                          "the physical calibration is missing")
    factor = unit_to_um(ij.get("unit"))
    if "XResolution" not in tags or "YResolution" not in tags:
        raise Refusal(f"{name}: ImageJ TIFF without XResolution/YResolution")
    xr, yr = tags["XResolution"].value, tags["YResolution"].value
    dx = _positive("x size", xr[1] / xr[0]) * factor
    dy = _positive("y size", yr[1] / yr[0]) * factor
    if "spacing" not in ij:
        raise Refusal(f"{name}: ImageJ TIFF without z `spacing`; it is never defaulted")
    dz = _positive("z spacing", ij["spacing"]) * factor
    return Calibration((dz, dy, dx), source=f"{name}: ImageJ XResolution/YResolution, spacing, unit={ij.get('unit')!r}")


def _from_ome(xml: str, name: str) -> Calibration:
    import xml.etree.ElementTree as ET

    root = ET.fromstring(xml)
    pixels = next((el for el in root.iter() if el.tag.endswith("Pixels")), None)
    if pixels is None:
        raise Refusal(f"{name}: OME metadata without a Pixels element")
    out = []
    for ax in ("Z", "Y", "X"):
        v = pixels.get(f"PhysicalSize{ax}")
        if v is None:
            raise Refusal(f"{name}: OME PhysicalSize{ax} is not recorded; it is never defaulted")
        unit = pixels.get(f"PhysicalSize{ax}Unit", "µm")     # the OME schema's default
        out.append(_positive(f"PhysicalSize{ax}", v) * unit_to_um(unit))
    return Calibration(tuple(out), source=f"{name}: OME PhysicalSizeX/Y/Z")


def check_same_grid(a: Calibration, b: Calibration, shape_a, shape_b, rel: float = 1e-6) -> None:
    """Refuse a label map that is not on its image's grid."""
    if tuple(shape_a) != tuple(shape_b):
        raise Refusal(f"label map shape {tuple(shape_b)} differs from the image's {tuple(shape_a)}")
    for i, ax in enumerate("zyx"):
        sa, sb = a.spacing_zyx_um[i], b.spacing_zyx_um[i]
        if abs(sa - sb) > rel * max(sa, sb):
            raise Refusal(f"{ax} spacing differs: image {sa} µm, labels {sb} µm")
