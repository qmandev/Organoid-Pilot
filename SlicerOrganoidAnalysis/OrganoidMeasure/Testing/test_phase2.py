"""Phase 2: OME-Zarr reading with refusals, and DM3D meshes (no Slicer needed).

Synthetic stores are written here with zarr from fixture truths; the real
check uses §13.7's Tile 1 stores and Tile 1's DM3D meshes, if present. Run:

    envs/measure/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_phase2.py
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from OrganoidMeasureLib import Calibration, Refusal, measure, measure_omezarr  # noqa: E402
from OrganoidMeasureLib.mesh import closed, to_physical, volume_area  # noqa: E402
from OrganoidMeasureLib.omezarr import check_aligned, check_label_level, open_multiscale  # noqa: E402

PILOT = Path.home() / "organoid-pilot"
FIX = PILOT / "fixtures"
TRUTH = json.loads((FIX / "MANIFEST.json").read_text())["truth"]
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), str(detail)))


def write_store(path: Path, levels: list[np.ndarray], scales: list[list[float]], axes: list[dict],
                translation: list[float], method: str = "itkwasm_bin_shrink", version: str = "0.5"):
    """A minimal NGFF multiscale store (zarr v3 for 0.5)."""
    import zarr

    g = zarr.open_group(str(path), mode="w", zarr_format=3)
    ds = []
    for k, (a, s) in enumerate(zip(levels, scales)):
        g.create_array(f"s{k}", data=a, chunks=a.shape)
        ds.append({"path": f"s{k}", "coordinateTransformations": [
            {"type": "scale", "scale": s}, {"type": "translation", "translation": translation}]})
    g.attrs["ome"] = {"version": version, "multiscales": [{"axes": axes, "datasets": ds, "type": method}]}


SPACE = [{"name": "z", "type": "space", "unit": "micrometer"},
         {"name": "y", "type": "space", "unit": "micrometer"},
         {"name": "x", "type": "space", "unit": "micrometer"}]
TIME = {"name": "t", "type": "time", "unit": "minute"}

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    t4 = TRUTH["F4"]
    f4 = np.load(FIX / "F4_time_labels.npy").astype(np.uint32)          # (t, z, y, x)
    sp, org = t4["spacing_zyx_um"], t4["origin_zyx_um"]
    ax = [TIME] + SPACE
    write_store(tmp / "f4.ome.zarr", [f4, f4[:, :, ::2, ::2]],
                [[t4["time_scale_min"]] + sp, [t4["time_scale_min"], sp[0], sp[1] * 2, sp[2] * 2]],
                ax, [t4["time_translation_min"]] + org)

    # Z1-Z3: calibration, time required, time-specific labels (S4's truth)
    try:
        open_multiscale(tmp / "f4.ome.zarr")
        check("Z1 time axis without a chosen time point: refused", False, "accepted")
    except Refusal as e:
        check("Z1 time axis without a chosen time point: refused", True, e)
    s = open_multiscale(tmp / "f4.ome.zarr", time_index=2)
    check("Z2 spacing and origin from the store", np.allclose(s.calibration.spacing_zyx_um, sp)
          and np.allclose(s.calibration.origin_zyx_um, org), s.calibration.as_dict())
    ids = sorted(int(v) for v in np.unique(s.array) if v)
    check("Z3 labels at t index 2 are {2, 3} at 20 min (S4's truth)", ids == [2, 3] and s.time["value"] == 20.0,
          f"{ids} at {s.time}")

    # Z4: memory budget (S2: SlicerOMEZarr returned an over-budget level)
    try:
        open_multiscale(tmp / "f4.ome.zarr", time_index=0, budget_bytes=100)
        check("Z4 no level fits 100 bytes: refused (S2 gave a level)", False, "accepted")
    except Refusal as e:
        check("Z4 no level fits 100 bytes: refused (S2 gave a level)", True, e)
    full = int(np.prod(f4.shape[1:])) * 4
    s = open_multiscale(tmp / "f4.ome.zarr", time_index=0, budget_bytes=full - 1)
    check("Z5 budget just under level 0: level 1 chosen, spacing doubled in y, x",
          s.level == 1 and np.isclose(s.calibration.spacing_zyx_um[1], sp[1] * 2), f"level {s.level}")

    # Z6-Z7: units (S3: an unknown unit got 1.0)
    for name, unit, label in (("furlong", "furlong", "Z6 unknown unit: refused (S3 gave 1.0)"),
                              (None, None, "Z7 missing unit: refused")):
        axs = [dict(a) for a in SPACE]
        if unit is None:
            axs[1].pop("unit")
        else:
            axs[1]["unit"] = unit
        write_store(tmp / f"u{label[:2]}.ome.zarr", [f4[0]], [sp], axs, org)
        try:
            open_multiscale(tmp / f"u{label[:2]}.ome.zarr")
            check(label, False, "accepted")
        except Refusal as e:
            check(label, True, e)

    # Z8: nanometre store reads as µm
    axs = [dict(a, unit="nanometer") for a in SPACE]
    write_store(tmp / "nm.ome.zarr", [f4[0]], [[v * 1000 for v in sp]], axs, [v * 1000 for v in org])
    s = open_multiscale(tmp / "nm.ome.zarr")
    check("Z8 nanometre store converted to µm", np.allclose(s.calibration.spacing_zyx_um, sp), s.calibration.spacing_zyx_um)

    # Z9-Z10: alignment and label levels
    write_store(tmp / "img.ome.zarr", [f4[2].astype(np.uint8)], [sp], SPACE, org)
    write_store(tmp / "lab_shift.ome.zarr", [f4[2]], [sp], SPACE, [org[0] + sp[0], org[1], org[2]])
    try:
        check_aligned(open_multiscale(tmp / "img.ome.zarr"), open_multiscale(tmp / "lab_shift.ome.zarr"))
        check("Z9 labels one voxel off in z: refused", False, "accepted")
    except Refusal as e:
        check("Z9 labels one voxel off in z: refused", True, e)
    write_store(tmp / "lab_gauss.ome.zarr", [f4[2], f4[2][:, ::2, ::2]], [sp, [sp[0], sp[1] * 2, sp[2] * 2]],
                SPACE, org, method="itkwasm_gaussian")
    try:
        check_label_level(open_multiscale(tmp / "lab_gauss.ome.zarr", level=1))
        check("Z10 Gaussian-downsampled label level: refused", False, "accepted")
    except Refusal as e:
        check("Z10 Gaussian-downsampled label level: refused", True, e)

    # Z11: the pipeline end to end, with a sidecar
    write_store(tmp / "lab.ome.zarr", [f4[2]], [sp], SPACE, org)
    meta = measure_omezarr(tmp / "img.ome.zarr", tmp / "lab.ome.zarr", tmp / "z.csv")
    check("Z11 OME-Zarr pipeline: 2 objects, sidecar with level", meta["objects"] == 2 and meta["extra"]["level"] == 0,
          f"objects {meta['objects']}, refusal {meta['refusal']}")

# --- Meshes: analytic --------------------------------------------------------
cube_v = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], float)
cube_t = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                   [2, 3, 7], [2, 7, 6], [1, 2, 6], [1, 6, 5], [0, 4, 7], [0, 7, 3]])
box = cube_v * np.array([12.0, 5.0, 4.0])                 # F1's edges, µm
vol, area = volume_area(box, cube_t)
check("M1 closed box mesh: volume 240, area 256 within 1e-6 (§14.3)",
      abs(abs(vol) - 240) / 240 < 1e-6 and abs(area - 256) / 256 < 1e-6, f"{vol}, {area}")
check("M2 closed detected; a missing triangle is not closed", closed(cube_t) and not closed(cube_t[:-1]), "")
# DM3D frame: the normalised coordinates of known physical points map back.
cal = Calibration((2.0, 0.5, 0.25))
shape = (6, 10, 16)                                        # extents z 12, y 5, x 4 µm
px = np.array([0.25, 0.5, 2.0])
ext = px * np.array([16, 10, 6])
S = ext.max()
phys_xyz = np.array(TRUTH["F9"]["vertices_physical_xyz_um"])
norm = phys_xyz / S - 0.5 * ext / S                        # DM3D's forward map, inverted by hand
back = to_physical(norm, cal, shape)[:, ::-1]
check("M3 DM3D frame: F9's physical vertices recovered", np.allclose(back, phys_xyz, atol=1e-9),
      f"max error {np.abs(back - phys_xyz).max():.2e} µm")

# --- Real: §13.7's Tile 1 stores, and Tile 1's DM3D meshes --------------------
OZ = PILOT / "data/zenodo-7544194/omezarr"
UNSEEN = PILOT / "data/zenodo-7544194/extracted/unseen-data"
BMF = UNSEEN / "meshes"
if (OZ / "Tile_1_t45_image.ome.zarr").exists() and (UNSEEN / "images/Tile_1_t45.tif").exists():
    # A temporary folder, never runs/: the recorded outputs in runs/measure-tile1(-omezarr) are not rewritten by tests.
    out = Path(tempfile.mkdtemp(prefix="organoid-phase2-tile1-"))
    from OrganoidMeasureLib import COLUMNS, measure_tiffs
    for kind in ("dna", "membrane"):
        meta = measure_omezarr(OZ / "Tile_1_t45_image.ome.zarr", OZ / f"Tile_1_t45_{kind}_labels.ome.zarr",
                               out / f"Tile_1_t45_{kind}.csv", meshes=BMF / f"Tile_1_t45_{kind}.bmf")
        # R1 compares the two paths on the SAME machine. It used to read the TIFF-path tables recorded on the Mac
        # (runs/measure-tile1), so on x86-64 it failed on arm64-vs-x86-64 rounding (≤ 8.4e-15 relative, §15.21)
        # rather than on any difference between the paths. The TIFF path is now computed here, from the same files.
        tmeta = measure_tiffs(UNSEEN / "images/Tile_1_t45.tif", UNSEEN / f"mosaics/Tile_1_t45_{kind}-mosaic.tif",
                              "packed-rgb", out / f"Tile_1_t45_{kind}-tiffpath.csv")
        a = list(csv.DictReader(open(out / f"Tile_1_t45_{kind}.csv")))
        b = list(csv.DictReader(open(out / f"Tile_1_t45_{kind}-tiffpath.csv")))
        same = len(a) == len(b) and all(ra[c] == rb[c] for ra, rb in zip(a, b) for c in COLUMNS)
        check(f"R1 {kind}: OME-Zarr path equals the TIFF path, every measurement value",
              same and meta["refusal"] is None and tmeta["refusal"] is None,
              f"{len(a)} rows; refusal {meta['refusal']}; TIFF path {len(b)} rows, refusal {tmeta['refusal']}")
        m = list(csv.DictReader(open(out / f"Tile_1_t45_{kind}-meshes.csv")))
        matched = [r["label_id"] for r in m]
        check(f"R2 {kind}: 13 meshes, all closed, each matched to a distinct label",
              len(m) == 13 and all(r["closed"] == "True" for r in m) and len(set(matched)) == 13 and "" not in matched,
              f"{len(m)} meshes, {len(set(matched))} distinct IDs, min vote share "
              f"{min(float(r['label_vote_share']) for r in m):.2f}")
        ratios = [float(r["mesh_over_voxel_volume"]) for r in m if r.get("mesh_over_voxel_volume")]
        aratios = [float(r["mesh_over_mc_area"]) for r in m if r.get("mesh_over_mc_area")]
        check(f"R3 {kind}: mesh/voxel volume and mesh/MC area recorded (no pass line, §14.3)", bool(ratios),
              f"volume {min(ratios):.3f}-{max(ratios):.3f}, area {min(aratios):.3f}-{max(aratios):.3f}")
else:
    check("R real stores", True, "not present on this machine: skipped")

w = max(len(n) for n, _, _ in results)
for n, ok, d in results:
    print(f"{'PASS' if ok else 'FAIL'}  {n:<{w}}  {d}")
fails = [n for n, ok, _ in results if not ok]
print(f"\n{len(results) - len(fails)} of {len(results)} pass")
sys.exit(1 if fails else 0)
