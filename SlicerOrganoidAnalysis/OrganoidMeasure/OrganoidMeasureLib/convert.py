"""A calibrated 3D TIFF, and label maps on its grid, to one OME-Zarr store (NGFF 0.5).

Command line (run with `OrganoidMeasure/` on `sys.path`):

    python -m OrganoidMeasureLib.convert IMAGE.tif OUT.ome.zarr \
        --labels dna=DNA_LABELS.tif --labels membrane=MEMBRANE_LABELS.tif --decoding packed-rgb

What it writes:
- the image at full resolution, one level, axes (c, z, y, x) or (z, y, x), in micrometres, origin 0;
- each label map under `labels/<name>` as an NGFF image-label (uint32 IDs, one level, the image's grid),
  so readers that follow the NGFF labels layout find them; `open_multiscale(OUT/labels/<name>)` also reads one;
- `OUT.conversion.json` beside the store: input hashes, calibration and its source, decodings, versions, and
  the read-back checks.

What it refuses, never guesses:
- a missing or unknown voxel size (the module's calibration rules: no defaulted z spacing, no DPI as a size);
- more than one time point unless `--time-index` names one (a first frame is never assumed);
- a label map off the image's grid, narrowed to a signed type, or RGB without `--decoding packed-rgb`;
- an output that already exists (nothing is overwritten).

The store is written beside the target under a temporary name and renamed only after every read-back check
passes, so a refusal or a failed check leaves no store behind. Only one resolution level is written: lower
levels made by intensity smoothing would blend label IDs.

Writes with zarr 3 directly, the package the module already pins inside Slicer; no other converter is needed.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import numpy as np

from .calibration import Calibration, Refusal, check_same_grid, read_tiff_calibration
from .labels import DECODINGS, decode

NGFF_VERSION = "0.5"
CHUNK_ZYX = (64, 128, 128)


def _sha256(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_tiff_czyx(path: str | Path, time_index: int | None = None) -> tuple[np.ndarray, str]:
    """All channels of one time point as (c, z, y, x), by the file's own axis labels, never by shape.

    Returns the array and the axes it came from. A file without a channel axis gets c = 1.
    """
    import tifffile

    path = Path(path)
    with tifffile.TiffFile(path) as t:
        s = t.series[0]
        axes, a = s.axes, s.asarray()
    if axes in ("QYX",):
        axes = "ZYX"
    idx, kept = [], ""
    for k, ax in enumerate(axes):
        n = a.shape[k]
        if ax == "T":
            if n > 1 and time_index is None:
                raise Refusal(f"{path.name} has {n} time points (axes {axes}); choose one with --time-index, "
                              "a first frame is never assumed")
            i = 0 if n == 1 else time_index
            if not 0 <= i < n:
                raise Refusal(f"{path.name}: time index {i} outside 0..{n - 1}")
            idx.append(i)
        elif ax in "CZYX":
            idx.append(slice(None))
            kept += ax
        elif ax == "S":
            raise Refusal(f"{path.name} holds RGB samples; an intensity image must have channels, not samples")
        else:
            raise Refusal(f"{path.name}: axis {ax!r} in {axes} is not understood")
    out = np.asarray(a[tuple(idx)])
    if kept == "ZYX":
        out, kept = out[np.newaxis], "CZYX"
    elif kept == "ZCYX":
        out, kept = np.moveaxis(out, 1, 0), "CZYX"
    if kept != "CZYX":
        raise Refusal(f"{path.name}: axes {axes} leave {kept}, expected Z, Y, X with an optional C")
    return np.ascontiguousarray(out), axes


def _read_labels(path: Path, decoding: str, time_index: int | None) -> np.ndarray:
    from . import read_tiff_zyx

    try:
        raw = read_tiff_zyx(path, time_index=time_index, keep_samples=(decoding == "packed-rgb"))
    except Refusal as e:
        if "RGB samples" in str(e):
            raise Refusal(f"{path.name} holds RGB label colours; use --decoding packed-rgb if they pack IDs") from e
        raise
    return decode(raw, decoding)


def _axes(with_channel: bool) -> list[dict]:
    space = [{"name": a, "type": "space", "unit": "micrometer"} for a in "zyx"]
    return ([{"name": "c", "type": "channel"}] if with_channel else []) + space


def _multiscale(name: str, cal: Calibration, with_channel: bool) -> dict:
    scale = ([1.0] if with_channel else []) + [float(v) for v in cal.spacing_zyx_um]
    trans = ([0.0] if with_channel else []) + [float(v) for v in cal.origin_zyx_um]
    return {"name": name, "axes": _axes(with_channel),
            "datasets": [{"path": "0", "coordinateTransformations": [
                {"type": "scale", "scale": scale}, {"type": "translation", "translation": trans}]}],
            "type": "none", "metadata": {"method": "none: one full-resolution level, no downsampling"}}


def _write_array(group, data: np.ndarray, dims: list[str]):
    chunks = tuple(min(n, c) for n, c in zip(data.shape, ((1,) if len(dims) == 4 else ()) + CHUNK_ZYX))
    arr = group.create_array("0", shape=data.shape, dtype=data.dtype, chunks=chunks, fill_value=0,
                             dimension_names=dims)
    arr[...] = data
    return arr


def convert(image: str | Path, out: str | Path, labels: dict[str, str | Path] | None = None,
            decoding: str = "integer", time_index: int | None = None,
            channel_names: list[str] | None = None) -> dict:
    """Convert; return the conversion record (also written as OUT.conversion.json). Raises Refusal."""
    import zarr

    from .omezarr import open_multiscale

    t0 = time.time()
    image, out = Path(image), Path(out)
    labels = {k: Path(v) for k, v in (labels or {}).items()}
    record_path = out.with_name(out.name + ".conversion.json")
    if out.exists() or record_path.exists():
        raise Refusal(f"{out.name} or its record already exists; nothing is overwritten")
    for name in labels:
        if not name or "/" in name or name.startswith("."):
            raise Refusal(f"label name {name!r} is not a plain folder name")
    if decoding not in DECODINGS:
        raise Refusal(f"unknown label decoding {decoding!r}; known: {sorted(DECODINGS)}")

    cal = read_tiff_calibration(image)
    if any(v != 0.0 for v in cal.origin_zyx_um):
        raise Refusal("a non-zero origin is not supported by this converter")
    img, axes = read_tiff_czyx(image, time_index)
    if channel_names is not None and len(channel_names) != img.shape[0]:
        raise Refusal(f"{len(channel_names)} channel names for {img.shape[0]} channels")
    zyx = img.shape[1:]
    lab_arrays: dict[str, np.ndarray] = {}
    for name, path in labels.items():
        lab = _read_labels(path, decoding, time_index)
        try:
            lab_cal = read_tiff_calibration(path)
        except Refusal:
            lab_cal = None                        # labels without calibration take the image's grid
        check_same_grid(cal, lab_cal or cal, zyx, lab.shape)
        if lab.dtype != np.uint32:
            raise Refusal(f"labels {name!r} need IDs above uint32; not supported")
        lab_arrays[name] = lab

    tmp = out.with_name(f".{out.name}.partial-{int(t0)}")
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        root = zarr.open_group(str(tmp), mode="w", zarr_format=3)
        ome = {"version": NGFF_VERSION, "multiscales": [_multiscale(image.name, cal, True)]}
        if channel_names:
            ome["omero"] = {"channels": [{"label": n} for n in channel_names]}
        root.attrs["ome"] = ome
        _write_array(root, img, ["c", "z", "y", "x"])
        if lab_arrays:
            lg = root.create_group("labels")
            lg.attrs["ome"] = {"version": NGFF_VERSION, "labels": list(lab_arrays)}
            for name, lab in lab_arrays.items():
                g = lg.create_group(name)
                g.attrs["ome"] = {"version": NGFF_VERSION, "image-label": {"source": {"image": "../../"}},
                                  "multiscales": [_multiscale(name, cal, False)]}
                _write_array(g, lab, ["z", "y", "x"])

        # Read back through the module's own reader, which applies its refusals.
        checks = {}
        for c in range(img.shape[0]):
            sel = open_multiscale(tmp, channel=c)
            checks[f"image channel {c}"] = _compare(sel, img[c], cal)
        for name, lab in lab_arrays.items():
            sel = open_multiscale(tmp / "labels" / name)
            checks[f"labels {name}"] = _compare(sel, lab, cal, ids=True)
        failed = [k for k, v in checks.items() if not v["pass"]]
        if failed:
            raise Refusal(f"read-back check failed for {failed}: {[checks[k] for k in failed]}")
        tmp.rename(out)
    except BaseException:
        if tmp.exists():
            shutil.rmtree(tmp)
        raise

    import importlib.metadata as md
    import tifffile

    record = {
        "tool": "OrganoidMeasureLib.convert",
        "inputs": {"image": {"path": str(image), "sha256": _sha256(image), "axes": axes},
                   "labels": {n: {"path": str(p), "sha256": _sha256(p)} for n, p in labels.items()}},
        "output": str(out),
        "ngff_version": NGFF_VERSION,
        "time_index": time_index,
        "calibration": cal.as_dict(),
        "decoding": f"{decoding}: {DECODINGS[decoding]}" if labels else None,
        "image": {"shape_czyx": list(img.shape), "dtype": str(img.dtype), "channel_names": channel_names},
        "labels": {n: {"ids": int(len(np.unique(a)) - (1 if (a == 0).any() else 0)), "dtype": str(a.dtype)}
                   for n, a in lab_arrays.items()},
        "levels": "one, full resolution",
        "checks": checks,
        "versions": {"zarr": md.version("zarr"), "numpy": np.__version__, "tifffile": tifffile.__version__},
        "elapsed_s": round(time.time() - t0, 2),
    }
    record_path.write_text(json.dumps(record, indent=1) + "\n")
    return record


def _compare(sel, expected: np.ndarray, cal: Calibration, ids: bool = False) -> dict:
    same = bool(sel.array.shape == expected.shape and np.array_equal(sel.array, expected))
    sp_ok = all(abs(a - b) <= 1e-12 * b for a, b in zip(sel.calibration.spacing_zyx_um, cal.spacing_zyx_um))
    org_ok = tuple(sel.calibration.origin_zyx_um) == tuple(cal.origin_zyx_um)
    out = {"values_identical": same, "spacing_um": list(sel.calibration.spacing_zyx_um), "spacing_ok": sp_ok,
           "origin_ok": org_ok, "dtype": str(sel.array.dtype)}
    if ids:
        a, b = np.unique(expected, return_counts=True), np.unique(sel.array, return_counts=True)
        out["id_counts_unchanged"] = bool(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]))
    out["pass"] = bool(same and sp_ok and org_ok and out.get("id_counts_unchanged", True))
    return out


def main(argv=None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="A calibrated 3D TIFF and its label maps to one OME-Zarr store (NGFF 0.5).")
    p.add_argument("image", help="calibrated 3D TIFF (ImageJ or OME); channels kept, voxel size from its metadata")
    p.add_argument("out", help="output store, e.g. Tile_1.ome.zarr; must not exist")
    p.add_argument("--labels", action="append", default=[], metavar="NAME=PATH",
                   help="a label TIFF on the image's grid, written to labels/NAME; repeatable")
    p.add_argument("--decoding", choices=sorted(DECODINGS), default="integer", help="how label values become IDs")
    p.add_argument("--time-index", type=int, default=None, help="the time point to convert, if the files have several")
    p.add_argument("--channel-names", default=None, help="comma-separated, one per image channel")
    a = p.parse_args(argv)
    labels = {}
    for item in a.labels:
        name, sep, path = item.partition("=")
        if not sep:
            p.error(f"--labels expects NAME=PATH, got {item!r}")
        if name in labels:
            p.error(f"label name {name!r} given twice")
        labels[name] = path
    names = a.channel_names.split(",") if a.channel_names else None
    try:
        rec = convert(a.image, a.out, labels, a.decoding, a.time_index, names)
    except Refusal as e:
        print(json.dumps({"refused": str(e)}))
        return 2
    print(json.dumps({"output": rec["output"], "shape_czyx": rec["image"]["shape_czyx"],
                      "labels": rec["labels"], "checks_passed": all(v["pass"] for v in rec["checks"].values())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
