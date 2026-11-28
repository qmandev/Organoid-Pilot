"""OrganoidMeasure's core: calibration, label decoding, measurement, export.

Pure Python (NumPy, scikit-image, tifffile); no Slicer import, so the same
code runs in the reference harness and inside Slicer's bundled Python.
"""

from __future__ import annotations

from pathlib import Path

from .calibration import Calibration, Refusal, check_same_grid, read_tiff_calibration
from .export import sha256, sidecar, write
from .labels import DECODINGS, decode
from .measures import COLUMNS, DEFINITIONS_VERSION, measure

__all__ = ["Calibration", "Refusal", "COLUMNS", "DECODINGS", "DEFINITIONS_VERSION",
           "read_tiff_calibration", "read_tiff_zyx", "check_same_grid", "decode", "measure", "measure_tiffs",
           "measure_omezarr"]


def read_tiff_zyx(path: Path, time_index: int | None = None, channel: int = 0, keep_samples: bool = False):
    """A (z, y, x) array (or (z, y, x, s) with keep_samples) by the file's own axis labels, never by shape.

    A time series is refused unless `time_index` is given; a first frame is never assumed. A channel axis is
    reduced to `channel`. Any other leftover axis is refused.
    """
    import tifffile
    import numpy as np

    with tifffile.TiffFile(path) as t:
        s = t.series[0]
        axes, a = s.axes, s.asarray()
    name = Path(path).name
    # A plain multi-page TIFF has no axis metadata; tifffile labels its pages Q. Only the plain stack QYX (and
    # QYXS) is read as a z stack; any other unlabelled layout is refused.
    if axes in ("QYX", "QYXS"):
        axes = "Z" + axes[1:]
    idx = []
    for k, ax in enumerate(axes):
        n = a.shape[k]
        if ax == "T":
            if n > 1 and time_index is None:
                raise Refusal(f"{name} has {n} time points (axes {axes}); choose a time point, a first frame is never assumed")
            i = 0 if n == 1 else time_index
            if not 0 <= i < n:
                raise Refusal(f"{name}: time index {i} outside 0..{n - 1}")
            idx.append(i)
        elif ax == "C":
            if not 0 <= channel < n:
                raise Refusal(f"{name}: channel {channel} outside 0..{n - 1}")
            idx.append(channel)
        elif ax in "ZYX" or (ax == "S" and keep_samples):
            idx.append(slice(None))
        elif ax == "S":
            raise Refusal(f"{name} holds RGB samples; an intensity image must be one channel")
        else:
            raise Refusal(f"{name}: axis {ax!r} in {axes} is not understood")
    out = np.asarray(a[tuple(idx)])
    kept = "".join(ax for ax, i in zip(axes, idx) if isinstance(i, slice))
    want = ("ZYXS" if "S" in kept else "ZYX")
    if kept != want:
        raise Refusal(f"{name}: axes {axes} leave {kept}, expected {want}")
    return out


def measure_tiffs(image: str | Path, labels: str | Path, decoding: str, out_csv: str | Path,
                  time_index: int | None = None) -> dict:
    """Measure every object in `labels`, calibrated by `image`, and export.

    The label map must be on the image's grid: same (z, y, x) shape, and if
    it carries its own calibration, the same spacing. A refusal still writes
    the sidecar, with the reason and no rows. Returns the sidecar dict.
    """
    image, labels, out_csv = Path(image), Path(labels), Path(out_csv)
    inputs = {"image": {"path": str(image), "sha256": sha256(image)},
              "labels": {"path": str(labels), "sha256": sha256(labels)}}
    rows, refusal, cal = [], None, None
    try:
        cal = read_tiff_calibration(image)
        img = read_tiff_zyx(image, time_index=time_index)
        lab = decode(read_tiff_zyx(labels, time_index=time_index, keep_samples=(decoding == "packed-rgb")), decoding)
        img_zyx = img.shape
        try:
            lab_cal = read_tiff_calibration(labels)
        except Refusal:
            lab_cal = None                    # labels without calibration take the image's grid
        check_same_grid(cal, lab_cal or cal, img_zyx, lab.shape)
        rows = measure(lab, cal)
    except Refusal as e:
        refusal = str(e)
    meta = sidecar(inputs=inputs, decoding=f"{decoding}: {DECODINGS.get(decoding, '?')}",
                   calibration=cal.as_dict() if cal else {"refused": refusal}, rows=rows, refusal=refusal)
    write(rows, meta, out_csv)
    return meta


def measure_omezarr(image: str | Path, labels: str | Path, out_csv: str | Path, *, time_index: int | None = None,
                    budget_bytes: int | None = None, level: int | None = None, meshes: str | Path | None = None) -> dict:
    """Measure objects in an OME-Zarr label store on an OME-Zarr image's grid.

    Both stores are read at the same level; the labels must match the image
    in shape, spacing, origin and time (refused otherwise). With `meshes`
    (a DM3D .bmf for the same image), a mesh table is written beside the voxel
    table, each mesh matched to a label ID. A refusal still writes the sidecar.
    """
    from .mesh import measure_meshes
    from .omezarr import check_aligned, check_label_level, open_multiscale

    image, labels, out_csv = Path(image), Path(labels), Path(out_csv)
    inputs = {"image": {"path": str(image), "store": "OME-Zarr"}, "labels": {"path": str(labels), "store": "OME-Zarr"}}
    if meshes:
        inputs["meshes"] = {"path": str(meshes), "sha256": sha256(meshes)}
    rows, mesh_rows, refusal, cal, extra = [], None, None, None, {}
    try:
        im = open_multiscale(image, time_index=time_index, level=level, budget_bytes=budget_bytes)
        lb = open_multiscale(labels, time_index=time_index, level=im.level)
        check_aligned(im, lb)
        check_label_level(lb)
        cal = im.calibration
        extra = {"level": im.level, "level_path": im.level_path, "time": im.time,
                 "label_source": lb.calibration.source}
        lab = decode(lb.array, "integer")
        rows = measure(lab, cal)
        if meshes:
            if im.level != 0:
                raise Refusal("meshes are matched only at full resolution (level 0)")
            mesh_rows = measure_meshes(meshes, cal, lab, rows)
    except Refusal as e:
        refusal = str(e)
    meta = sidecar(inputs=inputs, decoding="integer: " + DECODINGS["integer"],
                   calibration=cal.as_dict() if cal else {"refused": refusal}, rows=rows, refusal=refusal,
                   extra=extra or None)
    if meshes:
        meta["mesh"] = {"frame": "DM3D normalised → physical: (norm + ext/(2S))·S, ext = voxel size × count, "
                                 "S = max(ext) (MeshImageStack.java 381cb8a)",
                        "volume": "signed tetrahedra from the origin, closed meshes only",
                        "area": "sum of triangle areas, unsmoothed",
                        "matching": "label ID holding most vertices (rounded to voxels); vote share reported"}
    write(rows, meta, out_csv, mesh_rows=mesh_rows)
    return meta


def main(argv=None) -> int:
    import argparse
    import json

    p = argparse.ArgumentParser(description="Measure organoid label objects (OrganoidProject.md §14 draft).")
    p.add_argument("image", help="calibrated 3D TIFF (ImageJ or OME); its voxel size is used")
    p.add_argument("labels", help="label TIFF on the image's grid")
    p.add_argument("--decoding", choices=sorted(DECODINGS), required=True)
    p.add_argument("--out", required=True, help="output CSV; the sidecar is written beside it")
    a = p.parse_args(argv)
    meta = measure_tiffs(a.image, a.labels, a.decoding, a.out)
    print(json.dumps({"objects": meta["objects"], "refusal": meta["refusal"]}))
    return 2 if meta["refusal"] else 0
