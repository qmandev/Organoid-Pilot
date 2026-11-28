"""Reading OME-Zarr (NGFF 0.4 and 0.5) with its calibration checked.

OrganoidProject.md §12.4 Phase 2 and §13's S2/S3: SlicerOMEZarr's
`selectLevel` returned a level over the memory budget instead of refusing,
and its `unitScaleToMm` gave an unknown unit a factor of 1.0. This reader
refuses both, and also refuses a missing unit, a time axis without a chosen
time point, and a label store that is not on the image's grid.

Arrays come back as (z, y, x) for one time point and one channel.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .calibration import Calibration, Refusal, unit_to_um

# NGFF's unit names for space (UDUNITS-2), to micrometres. Others are refused.
NGFF_SPACE_UNITS = {
    "nanometer": 1e-3, "micrometer": 1.0, "millimeter": 1e3, "centimeter": 1e4, "meter": 1e6,
}


@dataclass(frozen=True)
class Selected:
    array: np.ndarray
    calibration: Calibration
    level: int
    level_path: str
    time: dict | None          # {"index", "value", "unit"} when the store has a time axis
    channel: int | None


def _multiscales(group) -> tuple[list, str]:
    attrs = dict(group.attrs)
    if "ome" in attrs:                                   # NGFF 0.5
        ome = attrs["ome"]
        return ome.get("multiscales") or [], str(ome.get("version", "0.5"))
    if "multiscales" in attrs:                           # NGFF 0.4
        ms = attrs["multiscales"]
        return ms, str(ms[0].get("version", "0.4")) if ms else "0.4"
    return [], ""


def _transform(ts: list | None, n: int):
    scale, trans = np.ones(n), np.zeros(n)
    for t in ts or []:
        if t.get("type") == "scale":
            scale = np.asarray(t["scale"], float)
        elif t.get("type") == "translation":
            trans = np.asarray(t["translation"], float)
        elif t.get("type") != "identity":
            raise Refusal(f"unsupported coordinate transformation {t.get('type')!r}")
    return scale, trans


def _space_factor(axis: dict) -> float:
    unit = axis.get("unit")
    if unit is None:
        raise Refusal(f"space axis {axis.get('name')!r} has no unit; it is never defaulted")
    if unit in NGFF_SPACE_UNITS:
        return NGFF_SPACE_UNITS[unit]
    return unit_to_um(unit)                              # refuses an unknown unit


def open_multiscale(path: str | Path, *, time_index: int | None = None, channel: int | None = None,
                    level: int | None = None, budget_bytes: int | None = None) -> Selected:
    """One (z, y, x) array from an OME-Zarr multiscale image or label store.

    Level choice: `level` if given; otherwise the highest-resolution level
    whose selected (z, y, x) block fits `budget_bytes`. If none fits, or the
    given level does not fit, the read is refused, not shrunk.
    """
    import zarr

    path = Path(path)
    group = zarr.open_group(str(path), mode="r")
    ms, version = _multiscales(group)
    if not ms:
        raise Refusal(f"{path.name}: no OME-NGFF multiscales metadata")
    m = ms[0]
    axes = m.get("axes") or []
    names = [a["name"] if isinstance(a, dict) else a for a in axes]
    if not all(isinstance(a, dict) for a in axes):
        raise Refusal(f"{path.name}: NGFF {version} axes without types and units")
    space = [i for i, a in enumerate(axes) if a.get("type") == "space"]
    if [names[i] for i in space] != ["z", "y", "x"]:
        raise Refusal(f"{path.name}: space axes {[names[i] for i in space]}, expected z, y, x")
    tix = next((i for i, a in enumerate(axes) if a.get("type") == "time"), None)
    cix = next((i for i, a in enumerate(axes) if a.get("type") == "channel"), None)
    if tix is not None and time_index is None:
        raise Refusal(f"{path.name} has a time axis; a time point must be chosen (a first-frame read does not qualify a series)")
    factors = np.array([_space_factor(axes[i]) for i in space])

    datasets = m["datasets"]
    gscale, gtrans = _transform(m.get("coordinateTransformations"), len(axes))
    arrays = [zarr.open_array(str(path / d["path"]), mode="r") for d in datasets]

    def block_bytes(a):
        return int(np.prod([a.shape[i] for i in space])) * a.dtype.itemsize

    if level is None:
        if budget_bytes is None:
            level = 0
        else:
            fits = [k for k, a in enumerate(arrays) if block_bytes(a) <= budget_bytes]
            if not fits:
                raise Refusal(f"{path.name}: no level fits the {budget_bytes}-byte budget "
                              f"(smallest needs {min(block_bytes(a) for a in arrays)} bytes)")
            level = fits[0]
    elif budget_bytes is not None and block_bytes(arrays[level]) > budget_bytes:
        raise Refusal(f"{path.name}: level {level} needs {block_bytes(arrays[level])} bytes, over the {budget_bytes}-byte budget")

    a = arrays[level]
    lscale, ltrans = _transform(datasets[level].get("coordinateTransformations"), len(axes))
    scale = gscale * lscale
    trans = gscale * ltrans + gtrans
    index = [slice(None)] * len(axes)
    tinfo = None
    if tix is not None:
        if not 0 <= time_index < a.shape[tix]:
            raise Refusal(f"{path.name}: time index {time_index} outside 0..{a.shape[tix] - 1}")
        index[tix] = time_index
        tinfo = {"index": time_index, "value": float(trans[tix] + scale[tix] * time_index),
                 "unit": axes[tix].get("unit")}
    if cix is not None:
        if channel is None:
            channel = 0
        index[cix] = channel
    arr = np.asarray(a[tuple(index)])
    sp = tuple(float(v) for v in scale[space] * factors)
    org = tuple(float(v) for v in trans[space] * factors)
    if not all(s > 0 for s in sp):
        raise Refusal(f"{path.name}: non-positive scale {sp}")
    cal = Calibration(sp, org, source=f"{path.name}: NGFF {version} level {level} ({datasets[level]['path']}), "
                                      f"units {[axes[i].get('unit') for i in space]}")
    sel = Selected(arr, cal, level, datasets[level]["path"], tinfo, channel)
    object.__setattr__(sel, "method", str(m.get("type") or (m.get("metadata") or {}).get("method") or ""))
    return sel


def check_label_level(labels: Selected) -> None:
    """Refuse a downsampled label level made by an intensity filter: IDs would blend."""
    method = getattr(labels, "method", "")
    if labels.level > 0 and any(w in method.lower() for w in ("gaussian", "linear", "mean", "cubic")):
        raise Refusal(f"label level {labels.level} was downsampled with {method!r}, which blends IDs; use level 0")


def check_aligned(image: Selected, labels: Selected, rel: float = 1e-6) -> None:
    """Refuse labels not on the image's grid, or from another time point."""
    if image.array.shape != labels.array.shape:
        raise Refusal(f"label shape {labels.array.shape} differs from the image's {image.array.shape} "
                      f"(image level {image.level}, labels level {labels.level})")
    for i, ax in enumerate("zyx"):
        si, sl = image.calibration.spacing_zyx_um[i], labels.calibration.spacing_zyx_um[i]
        if abs(si - sl) > rel * max(si, sl):
            raise Refusal(f"{ax} spacing differs: image {si} µm, labels {sl} µm")
        oi, ol = image.calibration.origin_zyx_um[i], labels.calibration.origin_zyx_um[i]
        if abs(oi - ol) > rel * max(si, sl):
            raise Refusal(f"{ax} origin differs: image {oi} µm, labels {ol} µm")
    if (image.time is None) != (labels.time is None):
        raise Refusal("one store has a time axis and the other does not")
    if image.time and abs(image.time["value"] - labels.time["value"]) > 1e-9:
        raise Refusal(f"label time {labels.time['value']} differs from image time {image.time['value']}")
