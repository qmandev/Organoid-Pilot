"""OrganoidMeasureLib against the synthetic fixtures' truths (no Slicer).

Truths come from ~/organoid-pilot/fixtures/MANIFEST.json, computed from
geometry by harness/make_fixtures.py, never by this code. Tolerances are
OrganoidProject.md §14.3's software-correctness ones. Run:

    envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_core.py

Exit 0 only if every check passes.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from OrganoidMeasureLib import (Calibration, Refusal, decode, measure, measure_tiffs,  # noqa: E402
                                read_tiff_calibration)

FIX = Path.home() / "organoid-pilot" / "fixtures"
TRUTH = json.loads((FIX / "MANIFEST.json").read_text())["truth"]
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, bool(ok), detail))


def rel(a, b):
    return abs(a - b) / abs(b)


# --- Calibration: the three TIFF flavours (F8) -------------------------------
want = tuple(TRUTH["F8"]["voxel_zyx_um"])
c = read_tiff_calibration(FIX / "F8a_imagej.tif")
check("CAL1 ImageJ TIFF", np.allclose(c.spacing_zyx_um, want, rtol=1e-9), f"{c.spacing_zyx_um} vs {want}")
c = read_tiff_calibration(FIX / "F8c_ome.ome.tif")
check("CAL2 OME-TIFF (3DCellScope read (1, 1, 1))", np.allclose(c.spacing_zyx_um, want, rtol=1e-9),
      f"{c.spacing_zyx_um} vs {want}")
try:
    c = read_tiff_calibration(FIX / "F8b_plain_cm.tif")
    check("CAL3 plain TIFF in cm, no z: refused", False, f"returned {c.spacing_zyx_um}")
except Refusal as e:
    check("CAL3 plain TIFF in cm, no z: refused", "z spacing" in str(e), str(e))

from OrganoidMeasureLib.calibration import unit_to_um  # noqa: E402
try:
    unit_to_um("furlong")
    check("CAL4 unknown unit refused (SlicerOMEZarr gave 1.0)", False, "accepted")
except Refusal as e:
    check("CAL4 unknown unit refused (SlicerOMEZarr gave 1.0)", True, str(e))
check("CAL5 nm and cm convert", unit_to_um("nm") == 1e-3 and unit_to_um("cm") == 1e4, "nm, cm")

# --- F1: the cuboid -----------------------------------------------------------
t = TRUTH["F1"]
f1 = np.load(FIX / "F1_cuboid.npy")
cal1 = Calibration(tuple(t["spacing_zyx_um"]), tuple(t["origin_zyx_um"]))
r = measure((f1 > 0).astype(np.uint32), cal1)[0]
check("F1 voxels exact", r["voxels"] == t["voxels"], f"{r['voxels']} vs {t['voxels']}")
check("F1 voxel volume exact", r["voxel_volume_um3"] == t["volume_um3"], f"{r['voxel_volume_um3']} vs {t['volume_um3']}")
check("F1 elongation within 10 % (3DCellScope gave 1.60)", rel(r["elongation"], t["elongation"]) <= 0.10,
      f"{r['elongation']:.4f} vs {t['elongation']}")
check("F1 flatness within 10 % (truth 5/4)", rel(r["flatness"], 1.25) <= 0.10, f"{r['flatness']:.4f} vs 1.25")
# Marching cubes rounds the cuboid's edges and corners, so its area is below
# the box's 256 µm²; recorded, with no pass line (a digitised mask, §12.1).
check("F1 marching-cubes area recorded", r["mc_area_um2"] > 0, f"{r['mc_area_um2']:.2f} µm² vs box 256 µm² (not graded)")
check("F1 one piece", r["pieces"] == 1, f"pieces {r['pieces']}, touches_border {r['touches_border']} (recorded)")

# --- F2: the rotated ellipsoid ------------------------------------------------
t = TRUTH["F2"]
f2 = np.load(FIX / "F2_ellipsoid.npy")
r = measure((f2 > 0).astype(np.uint32), Calibration(tuple(t["spacing_zyx_um"])))[0]
d = [r[f"principal_diameter_{k}_um"] for k in (1, 2, 3)]
check("F2 principal diameters within 10 %", all(rel(a, b) <= 0.10 for a, b in zip(d, t["principal_diameters_um"])),
      f"{[round(x, 2) for x in d]} vs {t['principal_diameters_um']}")
check("F2 elongation within 10 %", rel(r["elongation"], t["elongation"]) <= 0.10, f"{r['elongation']:.3f} vs {t['elongation']}")
# 3 %: organoid-local/v1's H1 tolerance for this same fixture (§13.1 rounds its 2.01 % to "2.0 %").
check("F2 volume within 3 % of the continuous ellipsoid (H1)", rel(r["voxel_volume_um3"], t["volume_um3_continuous"]) <= 0.03,
      f"{r['voxel_volume_um3']:.1f} vs {t['volume_um3_continuous']:.1f}")

# A long-z ellipsoid (§13.3: 3DCellScope swapped X and Y on this shape).
sp = (1.0, 0.5, 0.25)
z, y, x = np.mgrid[0:40, 0:40, 0:60]
Z, Y, X = (z - 19.5) * sp[0], (y - 19.5) * sp[1], (x - 29.5) * sp[2]
longz = ((Z / 12) ** 2 + (Y / 6) ** 2 + (X / 3) ** 2 <= 1).astype(np.uint32)
r = measure(longz, Calibration(sp))[0]
d = [r[f"principal_diameter_{k}_um"] for k in (1, 2, 3)]
check("ELZ long-z ellipsoid diameters 24, 12, 6 within 10 %",
      all(rel(a, b) <= 0.10 for a, b in zip(d, (24, 12, 6))), f"{[round(v, 2) for v in d]}")

# --- A sphere: marching-cubes area within 3 % of 4πr² (§14.3) ------------------
# §14.3 proposed this line before any test. Binary-mask marching cubes at
# level 0.5 overstates a digitised sphere's area by 7-9 % at every radius
# tried (10-30 voxels), so this check fails against the draft definition.
# It is left failing: the estimator or the tolerance is the researcher's
# decision (§14.5 item 2), not one to make after seeing the result.
rad = 12
g = np.mgrid[0:2 * rad + 5, 0:2 * rad + 5, 0:2 * rad + 5] - (rad + 2)
sphere = ((g ** 2).sum(axis=0) <= rad ** 2).astype(np.uint32)
r = measure(sphere, Calibration((1.0, 1.0, 1.0)))[0]
check("SPH marching-cubes area within 3 % of 4πr²", rel(r["mc_area_um2"], 4 * math.pi * rad ** 2) <= 0.03,
      f"{r['mc_area_um2']:.1f} vs {4 * math.pi * rad ** 2:.1f}")
check("SPH sphericity near 1 (recorded)", 0.85 < r["sphericity_voxel_mc"] <= 1.05, f"{r['sphericity_voxel_mc']:.4f}")
check("SPH not touching the border", r["touches_border"] is False, str(r["touches_border"]))

# --- F3: sparse IDs (Tapenade gave {-25536, 1, 7}; 3DCellScope {1}) ------------
t = TRUTH["F3"]
f3 = np.load(FIX / "F3_labels.npy")
rows = measure(decode(f3, "integer"), Calibration((1.0, 1.0, 1.0)))
check("F3 IDs exact", [r["id"] for r in rows] == t["ids"], f"{[r['id'] for r in rows]} vs {t['ids']}")
check("F3 voxels each exact", all(r["voxels"] == t["voxels_each"] for r in rows), f"{[r['voxels'] for r in rows]}")
try:
    decode(f3.astype(np.int16), "integer")
    check("F3 narrowed to int16 refused", False, "accepted")
except Refusal as e:
    check("F3 narrowed to int16 refused", True, str(e))

# --- Packed RGB decoding (§13.7) ----------------------------------------------
rgb = np.zeros((2, 2, 2, 3), np.uint8)
rgb[0, 0, 0] = (0, 0, 13)
rgb[1, 1, 1] = (0, 156, 64)          # 156·256 + 64 = 40000
ids = sorted(int(v) for v in np.unique(decode(rgb, "packed-rgb")) if v)
check("RGB packed decoding", ids == [13, 40000], str(ids))

# --- Pieces: one ID in two pieces is one object -------------------------------
two = np.zeros((5, 5, 9), np.uint32)
two[1:3, 1:3, 1:3] = 6
two[1:3, 1:3, 5:7] = 6
r = measure(two, Calibration((1.0, 1.0, 1.0)))
check("PCS one ID, two pieces", len(r) == 1 and r[0]["pieces"] == 2, f"rows {len(r)}, pieces {r[0]['pieces']}")

# --- End to end through TIFFs, with sidecar, and a refusal --------------------
import tifffile  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    f1u8 = (f1 > 0).astype(np.uint8) * 200
    t1 = TRUTH["F1"]
    sp = t1["spacing_zyx_um"]
    tifffile.imwrite(tmp / "img.tif", f1u8, imagej=True, resolution=(1 / sp[2], 1 / sp[1]),
                     metadata={"spacing": sp[0], "unit": "micron", "axes": "ZYX"})
    tifffile.imwrite(tmp / "lab.tif", (f1 > 0).astype(np.uint16) * 7)
    meta = measure_tiffs(tmp / "img.tif", tmp / "lab.tif", "integer", tmp / "out.csv")
    side = json.loads((tmp / "out.sidecar.json").read_text())
    ok = (meta["refusal"] is None and meta["objects"] == 1 and side["inputs"]["image"]["sha256"]
          and side["outputs"]["table"]["sha256"] and "draft" in side["definitions"])
    check("E2E ImageJ image + labels → table and sidecar", ok, f"objects {meta['objects']}, refusal {meta['refusal']}")
    tifffile.imwrite(tmp / "noz.tif", f1u8, resolution=(1e4 / sp[2], 1e4 / sp[1]), resolutionunit="CENTIMETER")
    meta = measure_tiffs(tmp / "noz.tif", tmp / "lab.tif", "integer", tmp / "out2.csv")
    check("E2E image without z spacing: refused, sidecar says why, no rows",
          meta["refusal"] and meta["objects"] == 0 and (tmp / "out2.sidecar.json").exists(), str(meta["refusal"]))
    # 5 x 6 x 7: tifffile writes a plain array whose first or last dimension is 3 or 4 as RGB(A), which
    # the reader refuses for that reason instead; this fixture must test the grid check alone.
    tifffile.imwrite(tmp / "lab_wrong.tif", np.zeros((5, 6, 7), np.uint16))
    meta = measure_tiffs(tmp / "img.tif", tmp / "lab_wrong.tif", "integer", tmp / "out3.csv")
    check("E2E labels off the image's grid: refused", bool(meta["refusal"]) and "shape" in meta["refusal"], str(meta["refusal"]))

# --- Report ------------------------------------------------------------------
w = max(len(n) for n, _, _ in results)
for n, ok, d in results:
    print(f"{'PASS' if ok else 'FAIL'}  {n:<{w}}  {d}")
fails = [n for n, ok, _ in results if not ok]
print(f"\n{len(results) - len(fails)} of {len(results)} pass")
sys.exit(1 if fails else 0)
