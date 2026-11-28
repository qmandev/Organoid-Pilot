"""organoid-local/v1 checks C1-C4: 3DCellScope at 50ec709, unmodified, on the fixtures."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "upstream" / "3DcellScope"))
import numpy as np                                   # noqa: E402
import SimpleITK as sitk                             # noqa: E402
from tifffile import TiffFile                        # noqa: E402
from process.StatisticsForGui import getShapeFeaturesFromArray   # noqa: E402
from process.fileManager import readTiffVoxelSize                # noqa: E402

F = ROOT / "fixtures"
T = json.loads((F / "MANIFEST.json").read_text())["truth"]
out = {"tool": "3DCellScope", "commit": "50ec709fe51ce21f30781d790eceae4da9aa7f01", "stubs": [],
       "deviations": [f"Python {sys.version.split()[0]} (project names 3.9.13)"]}


def within(v, t, rel):
    return abs(v - t) <= rel * abs(t)


# C1: sparse IDs, no spacing, as v1 specifies.
try:
    df = getShapeFeaturesFromArray(sitk.GetImageFromArray(np.load(F / "F3_labels.npy")))
    ids = sorted(int(i) for i in df["cell_Id"])
    out["C1"] = {"truth": T["F3"]["ids"], "reported_ids": ids,
                 "outcome": "correct" if ids == T["F3"]["ids"] else "wrong"}
except Exception as e:
    out["C1"] = {"truth": T["F3"]["ids"], "error": repr(e),
                 "outcome": "crashed: an exception that does not name the problem (no v1 category)"}
# C1-supplementary (beyond v1, added after C1 crashed): the same IDs question with spacing 1, 1, 1.
df = getShapeFeaturesFromArray(sitk.GetImageFromArray(np.load(F / "F3_labels.npy")), dx=1.0, dy=1.0, dz=1.0)
ids = sorted(int(i) for i in df["cell_Id"])
out["C1_supplementary"] = {"note": "not in organoid-local/v1; run after C1 crashed, spacing 1,1,1 supplied",
                           "truth": T["F3"]["ids"], "reported_ids": ids,
                           "outcome": "correct" if ids == T["F3"]["ids"] else "wrong"}

# C2: rotated anisotropic ellipsoid, spacing given to the function.
dz, dy, dx = T["F2"]["spacing_zyx_um"]
df = getShapeFeaturesFromArray(sitk.GetImageFromArray(np.load(F / "F2_ellipsoid.npy")), dx=dx, dy=dy, dz=dz)
r = df.iloc[0]
diam = sorted([float(r["equivalent_ellipsoid_diameter_X_um"]), float(r["equivalent_ellipsoid_diameter_Y_um"]),
               float(r["equivalent_ellipsoid_diameter_Z_um"])], reverse=True)
el = float(r["elongation"])
diam_ok = all(within(d, t, 0.10) for d, t in zip(diam, T["F2"]["principal_diameters_um"]))
el_ok = within(el, T["F2"]["elongation"], 0.10)
out["C2"] = {"truth": {"principal_diameters_um": T["F2"]["principal_diameters_um"], "elongation": 2.0},
             "reported": {"diameters_um_sorted": diam, "elongation": el,
                          "as_labelled": {k: float(r[k]) for k in ("equivalent_ellipsoid_diameter_X_um",
                                                                   "equivalent_ellipsoid_diameter_Y_um",
                                                                   "equivalent_ellipsoid_diameter_Z_um")}},
             "diameters": "correct" if diam_ok else "wrong", "elongation": "correct" if el_ok else "wrong",
             "outcome": "correct" if diam_ok and el_ok else "wrong"}

# C3: cuboid with spacing: volume and elongation.
dz, dy, dx = T["F1"]["spacing_zyx_um"]
df = getShapeFeaturesFromArray(sitk.GetImageFromArray(np.load(F / "F1_cuboid.npy")), dx=dx, dy=dy, dz=dz)
r = df.iloc[0]
vol, el = float(r["volume_um3"]), float(r["elongation"])
vol_ok = math.isclose(vol, T["F1"]["volume_um3"], rel_tol=1e-9)
el_ok = within(el, T["F1"]["elongation"], 0.10)
out["C3"] = {"truth": {"volume_um3": T["F1"]["volume_um3"], "elongation": T["F1"]["elongation"]},
             "reported": {"volume_um3": vol, "elongation": el},
             "volume": "correct" if vol_ok else "wrong", "elongation": "correct" if el_ok else "wrong",
             "outcome": "correct" if vol_ok and el_ok else "wrong"}

# C4: TIFF voxel sizes.
c4 = {}
want = T["F8"]["voxel_zyx_um"]
for name in ("F8a_imagej.tif", "F8b_plain_cm.tif", "F8c_ome.ome.tif"):
    with TiffFile(F / name) as tf:
        try:
            got = [float(v) for v in readTiffVoxelSize(tf)]
        except Exception as e:                        # an explicit stop counts as refused
            c4[name] = {"reported": None, "error": repr(e), "outcome": "refused"}
            continue
    if name == "F8b_plain_cm.tif":
        xy_ok = all(math.isclose(g, w, rel_tol=1e-6) for g, w in zip(got[1:], want[1:]))
        outcome = "correct" if xy_ok else "wrong"       # z can't be correct: the file has no z; 1.0 is a default
        note = "z reported as %g although the file has no z spacing" % got[0]
    else:
        outcome = "correct" if all(math.isclose(g, w, rel_tol=1e-6) for g, w in zip(got, want)) else "wrong"
        note = ""
    c4[name] = {"truth_zyx_um": want if name != "F8b_plain_cm.tif" else [None, want[1], want[2]],
                "reported_zyx": got, "outcome": outcome, "note": note}
out["C4"] = c4

(ROOT / "runs" / "cellscope.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
