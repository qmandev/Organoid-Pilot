"""A calibrated 3D TIFF, and label maps on its grid, to one OME-Zarr store (NGFF 0.5).

Command line (run with `OrganoidMeasure/` on `sys.path`):

    python -m OrganoidMeasureLib.convert IMAGE.tif OUT.ome.zarr \
        --labels dna=DNA_LABELS.tif --labels membrane=MEMBRANE_LABELS.tif --decoding packed-rgb

    python -m OrganoidMeasureLib.convert SLICES/ OUT.ome.zarr --labels cells=LABEL_SLICES/ [--z-spacing-um 2.0]

IMAGE may be one multi-page TIFF or a folder of per-slice TIFFs (one 2D plane per file, one channel, one time
point). A folder's slices are ordered by the one number in their names, which must run without gaps or repeats
(`z_0000.tif`, `z_0001.tif`, ...); file-system or alphabetical order is never used. x and y come from the slices'
own calibration, identical in every slice. z comes from the slices' ImageJ `spacing` when every slice records the
same value, otherwise only from `--z-spacing-um`, which is recorded as given by the user; a z spacing that is in
neither is refused, and one that contradicts the slices is refused. A label map may be a folder in the same way.

IMAGE, and any label map, may also be a 3D NRRD (`.nrrd`, attached header, raw or gzip; see `nrrd.py`). Voxel size
comes from its axis-aligned `space directions` or `spacings`; the unit from its `space units`, or else only from
`--nrrd-unit`, recorded as given by the user. Labels must be integer IDs on the image's grid.

    python -m OrganoidMeasureLib.convert IMAGE.nrrd OUT.ome.zarr --labels nuclei=LABELS.nrrd --nrrd-unit micrometre

What it writes:
- the image at full resolution, one level, axes (c, z, y, x) or (z, y, x), in micrometres, origin 0;
- each label map under `labels/<name>` as an NGFF image-label (uint32 IDs, one level, the image's grid),
  so readers that follow the NGFF labels layout find them; `open_multiscale(OUT/labels/<name>)` also reads one;
- `OUT.conversion.json` beside the store: input hashes, calibration and its source, decodings, versions, and
  the read-back checks.

What it refuses, never guesses:
- a missing or unknown voxel size (the module's calibration rules: no defaulted z spacing, no DPI as a size);
- a folder whose slice numbers have a gap or a repeat, whose names do not share one pattern, or whose slices
  differ in shape, type or x/y calibration;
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


def folder_slices(folder: str | Path) -> list[Path]:
    """A folder's TIFF slices in z order, by the one number in their names; refuses any ambiguity."""
    import re

    folder = Path(folder)
    files = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")]
    tifs = [p for p in files if p.suffix.lower() in (".tif", ".tiff")]
    if not tifs:
        raise Refusal(f"{folder.name}/ holds no .tif or .tiff files")
    if len(tifs) != len(files):
        others = sorted(p.name for p in files if p not in tifs)[:5]
        raise Refusal(f"{folder.name}/ holds other files besides the slices ({others}); a folder must hold only "
                      "the slices of one stack")
    if len(tifs) == 1:
        raise Refusal(f"{folder.name}/ holds one file; pass that file instead of the folder")
    pat = re.compile(r"^(.*?)(\d+)(\D*)$")
    parts = []
    for p in tifs:
        m = pat.match(p.stem)
        if not m:
            raise Refusal(f"{folder.name}/{p.name} has no slice number in its name")
        parts.append((m.group(1), int(m.group(2)), m.group(3) + p.suffix, p))
    patterns = {(a, c) for a, _, c, _ in parts}
    if len(patterns) != 1:
        raise Refusal(f"{folder.name}/: slice names follow {len(patterns)} patterns, not one "
                      f"({sorted(patterns)[:3]}); the folder must hold one stack")
    nums = sorted(n for _, n, _, _ in parts)
    if len(set(nums)) != len(nums):
        raise Refusal(f"{folder.name}/: a slice number appears twice")
    missing = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))
    if missing:
        raise Refusal(f"{folder.name}/: slice numbers {nums[0]}..{nums[-1]} miss {missing[:10]}; a missing slice "
                      "would shift every later slice in z")
    return [p for _, _, _, p in sorted(parts, key=lambda t: t[1])]


def _slice_calibration(path: Path) -> tuple[float, float, float | None, str]:
    """(dy, dx, dz or None, source) of one slice, with the module's unit and DPI rules; z may be absent."""
    import tifffile

    from . import calibration as calmod

    with tifffile.TiffFile(path) as t:
        if t.is_ome and t.ome_metadata:
            import xml.etree.ElementTree as ET

            px = next((el for el in ET.fromstring(t.ome_metadata).iter() if el.tag.endswith("Pixels")), None)
            if px is not None and int(px.get("SizeZ", "1")) > 1:
                raise Refusal(f"{path.name} is part of a multi-file OME-TIFF series (SizeZ {px.get('SizeZ')}); "
                              "a folder of independent slices is expected")
            if px is not None and px.get("PhysicalSizeZ") is None:
                px.set("PhysicalSizeZ", "1")
                c = calmod._from_ome(ET.tostring(px, encoding="unicode"), path.name)
                return c.spacing_zyx_um[1], c.spacing_zyx_um[2], None, c.source
            c = calmod._from_ome(t.ome_metadata, path.name)
            return c.spacing_zyx_um[1], c.spacing_zyx_um[2], c.spacing_zyx_um[0], c.source
        ij = t.imagej_metadata
        if ij:
            has_z = "spacing" in ij
            c = calmod._from_imagej(t.pages[0].tags, ij if has_z else {**ij, "spacing": 1.0}, path.name)
            return c.spacing_zyx_um[1], c.spacing_zyx_um[2], c.spacing_zyx_um[0] if has_z else None, c.source
        calmod.read_tiff_calibration(path)                  # raises the module's own refusal
        raise Refusal(f"{path.name}: no calibration")       # not reached


def read_tiff_folder(folder: str | Path, keep_samples: bool = False) -> tuple[np.ndarray, list[Path]]:
    """A folder of per-slice TIFFs as (z, y, x), or (z, y, x, s) with keep_samples; one 2D plane per file."""
    import tifffile

    files = folder_slices(folder)
    planes = []
    for p in files:
        with tifffile.TiffFile(p) as t:
            s = t.series[0]
            axes, a = s.axes, s.asarray()
        want = ("YX", "YXS") if keep_samples else ("YX",)
        if axes not in want:
            if axes == "YXS":
                raise Refusal(f"{Path(folder).name}/{p.name} holds RGB samples; per-slice intensity images must be "
                              "one plane of one channel")
            raise Refusal(f"{Path(folder).name}/{p.name} has axes {axes}; each slice file must hold one 2D plane")
        if planes and (a.shape != planes[0].shape or a.dtype != planes[0].dtype):
            raise Refusal(f"{Path(folder).name}/{p.name}: shape {a.shape} {a.dtype} differs from the first slice's "
                          f"{planes[0].shape} {planes[0].dtype}")
        planes.append(a)
    return np.ascontiguousarray(np.stack(planes)), files


def folder_calibration(folder: str | Path, z_spacing_um: float | None = None) -> Calibration:
    """One calibration for a folder of slices; x/y identical in every slice, z from the slices or the user."""
    files = folder_slices(folder)
    cals = [_slice_calibration(p) for p in files]
    dy, dx, _, src = cals[0]
    for p, (y, x, _, _) in zip(files, cals):
        if abs(y - dy) > 1e-9 * dy or abs(x - dx) > 1e-9 * dx:
            raise Refusal(f"{p.name}: x/y size ({x}, {y}) µm differs from the first slice's ({dx}, {dy}) µm")
    zs = [z for _, _, z, _ in cals]
    recorded = None
    if all(z is not None for z in zs):
        if max(zs) - min(zs) > 1e-9 * max(zs):
            raise Refusal(f"{Path(folder).name}/: the slices record different z spacings ({min(zs)}..{max(zs)} µm)")
        recorded = zs[0]
    elif any(z is not None for z in zs):
        raise Refusal(f"{Path(folder).name}/: some slices record a z spacing and some do not")
    if z_spacing_um is not None:
        z = float(z_spacing_um)
        if not (z > 0 and z < float("inf")):
            raise Refusal(f"--z-spacing-um must be a positive finite size, got {z_spacing_um!r}")
        if recorded is not None and abs(z - recorded) > 1e-6 * recorded:
            raise Refusal(f"--z-spacing-um {z} contradicts the {recorded} µm the slices record")
    if recorded is not None:
        return Calibration((recorded, dy, dx), source=f"{Path(folder).name}/ ({len(files)} slices): {src}; "
                                                       "every slice identical")
    if z_spacing_um is None:
        raise Refusal(f"{Path(folder).name}/: the slices record x and y but no z spacing; it is never defaulted. "
                      "Give it with --z-spacing-um if it is known from the acquisition")
    return Calibration((float(z_spacing_um), dy, dx),
                       source=f"{Path(folder).name}/ ({len(files)} slices): x/y {src}, every slice identical; "
                              f"z {float(z_spacing_um)} µm given by the user (--z-spacing-um)")


def _folder_hashes(files: list[Path]) -> dict:
    import hashlib

    per = [[p.name, _sha256(p)] for p in files]
    combined = hashlib.sha256("\n".join(f"{n} {h}" for n, h in per).encode()).hexdigest()
    return {"slices": len(files), "sha256_of_list": combined, "files": per}


def _read_labels(path: Path, decoding: str, time_index: int | None) -> np.ndarray:
    from . import read_tiff_zyx

    if path.is_dir():
        if time_index is not None:
            raise Refusal(f"--time-index does not apply to a folder of slices ({path.name}/)")
        try:
            raw, _ = read_tiff_folder(path, keep_samples=(decoding == "packed-rgb"))
        except Refusal as e:
            if "RGB samples" in str(e):
                raise Refusal(f"{path.name}/ holds RGB label colours; use --decoding packed-rgb if they pack IDs") from e
            raise
        return decode(raw, decoding)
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
            channel_names: list[str] | None = None, z_spacing_um: float | None = None,
            nrrd_unit: str | None = None) -> dict:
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

    is_nrrd = image.suffix.lower() == ".nrrd"
    if nrrd_unit is not None and not is_nrrd:
        raise Refusal("--nrrd-unit applies only to an NRRD image; a TIFF's own calibration is used")
    if is_nrrd:
        from .nrrd import read_nrrd

        if time_index is not None or z_spacing_um is not None:
            raise Refusal("--time-index and --z-spacing-um do not apply to a 3D NRRD")
        arr, cal, _ = read_nrrd(image, nrrd_unit)
        img, axes, image_files = arr[np.newaxis], "NRRD (x, y, z)", None
    elif image.is_dir():
        if time_index is not None:
            raise Refusal(f"--time-index does not apply to a folder of slices ({image.name}/)")
        cal = folder_calibration(image, z_spacing_um)
        planes, image_files = read_tiff_folder(image)
        img, axes = planes[np.newaxis], "folder of YX slices"
    else:
        if z_spacing_um is not None:
            raise Refusal("--z-spacing-um applies only to a folder of slices; a single TIFF's own calibration is used")
        cal = read_tiff_calibration(image)
        img, axes = read_tiff_czyx(image, time_index)
        image_files = None
    if any(v != 0.0 for v in cal.origin_zyx_um):
        raise Refusal("a non-zero origin is not supported by this converter")
    if channel_names is not None and len(channel_names) != img.shape[0]:
        raise Refusal(f"{len(channel_names)} channel names for {img.shape[0]} channels")
    zyx = img.shape[1:]
    lab_arrays: dict[str, np.ndarray] = {}
    for name, path in labels.items():
        if path.suffix.lower() == ".nrrd":
            from .nrrd import read_nrrd

            if decoding != "integer":
                raise Refusal(f"{path.name}: NRRD labels are read as integer IDs only")
            raw_lab, lab_cal, _ = read_nrrd(path, nrrd_unit if is_nrrd else None)
            lab = decode(raw_lab, "integer")
            if lab_cal.origin_zyx_um != cal.origin_zyx_um:
                raise Refusal(f"{path.name}: origin {lab_cal.origin_zyx_um} differs from the image's")
            check_same_grid(cal, lab_cal, zyx, lab.shape)
            if lab.dtype != np.uint32:
                raise Refusal(f"labels {name!r} need IDs above uint32; not supported")
            lab_arrays[name] = lab
            continue
        lab = _read_labels(path, decoding, time_index)
        if path.is_dir():
            lab_cal = _label_folder_calibration(path, cal)
        else:
            try:
                lab_cal = read_tiff_calibration(path)
            except Refusal:
                lab_cal = None                    # labels without calibration take the image's grid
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
        "inputs": {"image": ({"path": str(image), "sha256": _sha256(image), "axes": axes} if image_files is None
                             else {"path": str(image), "axes": axes, **_folder_hashes(image_files)}),
                   "labels": {n: ({"path": str(p), **_folder_hashes(folder_slices(p))} if p.is_dir()
                                  else {"path": str(p), "sha256": _sha256(p)}) for n, p in labels.items()}},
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


def _label_folder_calibration(folder: Path, image_cal: Calibration) -> Calibration | None:
    """A label folder's x/y (and z, if recorded) for the grid check; uncalibrated slices take the image's grid."""
    files = folder_slices(folder)
    try:
        cals = [_slice_calibration(p) for p in files]
    except Refusal:
        return None
    dy, dx, _, _ = cals[0]
    if any(abs(y - dy) > 1e-9 * dy or abs(x - dx) > 1e-9 * dx for y, x, _, _ in cals):
        raise Refusal(f"{folder.name}/: label slices differ in x/y size")
    zs = {z for _, _, z, _ in cals}
    dz = zs.pop() if len(zs) == 1 and None not in zs else image_cal.spacing_zyx_um[0]
    return Calibration((dz, dy, dx), source=f"{folder.name}/ slices")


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
    p.add_argument("image", help="calibrated 3D TIFF (ImageJ or OME), a folder of numbered per-slice TIFFs, or a 3D NRRD")
    p.add_argument("out", help="output store, e.g. Tile_1.ome.zarr; must not exist")
    p.add_argument("--labels", action="append", default=[], metavar="NAME=PATH",
                   help="a label TIFF on the image's grid, written to labels/NAME; repeatable")
    p.add_argument("--decoding", choices=sorted(DECODINGS), default="integer", help="how label values become IDs")
    p.add_argument("--time-index", type=int, default=None, help="the time point to convert, if the files have several")
    p.add_argument("--channel-names", default=None, help="comma-separated, one per image channel")
    p.add_argument("--nrrd-unit", default=None,
                   help="an NRRD image only: its length unit when the file records none (recorded as given)")
    p.add_argument("--z-spacing-um", type=float, default=None,
                   help="a folder of slices only: z spacing in µm when the slices do not record it (recorded as given)")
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
        rec = convert(a.image, a.out, labels, a.decoding, a.time_index, names, a.z_spacing_um, a.nrrd_unit)
    except Refusal as e:
        print(json.dumps({"refused": str(e)}))
        return 2
    print(json.dumps({"output": rec["output"], "shape_czyx": rec["image"]["shape_czyx"],
                      "labels": rec["labels"], "checks_passed": all(v["pass"] for v in rec["checks"].values())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
