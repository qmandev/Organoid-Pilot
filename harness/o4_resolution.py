"""O4 preparation (a): what OrganoidTracker 07a379a's TIFF loader reports as resolution, on files with known truth.
Truths fixed here before running: F8a (x, y, z) = (0.25, 0.5, 2.0) µm; F8b unit cm with no z; F8c OME 0.25/0.5/2.0;
'binned-like' ImageJ micron (0.3476, 0.3476, 0.3476), no frame interval; 'dpi-inch' 300 px/inch (no physical size);
'xy-differ' ImageJ micron x 0.25, y 0.5, z 2.0, finterval 120 s; 'finterval-min' finterval 2 with tunit 'min' (= 2 min)."""
import json, sys, tempfile
from pathlib import Path
import numpy as np, tifffile
ROOT = Path.home() / "organoid-pilot"
sys.path.insert(0, str(ROOT / "upstream" / "OrganoidTracker"))
from organoid_tracker.core.experiment import Experiment
from organoid_tracker.image_loading.merged_tiff_image_loader import load_from_tif_file
d = Path(tempfile.mkdtemp())
a = np.zeros((3, 4, 10, 12), np.uint16)                                       # T, Z, Y, X
def ij(name, xres, yres, meta):
    tifffile.imwrite(d / name, a, imagej=True, resolution=(xres, yres), metadata={"axes": "TZYX", **meta})
ij("binned-like.tif", 1 / 0.3476, 1 / 0.3476, {"spacing": 0.3476, "unit": "micron"})
ij("dpi-inch.tif", 300, 300, {"spacing": 1 / 300, "unit": "inch"})
ij("xy-differ.tif", 1 / 0.25, 1 / 0.5, {"spacing": 2.0, "unit": "micron", "finterval": 120.0})
ij("finterval-min.tif", 1 / 0.25, 1 / 0.25, {"spacing": 2.0, "unit": "micron", "finterval": 2.0, "tunit": "min"})
truth = {"F8a_imagej.tif": (0.25, 0.5, 2.0, None), "F8b_plain_cm.tif": (0.25, 0.5, None, None), "F8c_ome.ome.tif": (0.25, 0.5, 2.0, None),
         "binned-like.tif": (0.3476, 0.3476, 0.3476, None), "dpi-inch.tif": (None, None, None, None),
         "xy-differ.tif": (0.25, 0.5, 2.0, 2.0), "finterval-min.tif": (0.25, 0.25, 2.0, 2.0)}
out = {}
for name, t in truth.items():
    p = (ROOT / "fixtures" / name) if name.startswith("F8") else d / name
    e = Experiment(); load_from_tif_file(e, str(p))
    try:
        r = e.images.resolution(); got = (r.pixel_size_x_um, r.pixel_size_y_um, r.pixel_size_z_um, r.time_point_interval_m)
    except Exception as ex:
        got = f"no resolution: {type(ex).__name__}: {ex}"
    def ok(g, w): return (w is None and (g in (0, None))) or (w is not None and g is not None and abs(g - w) <= 1e-6 * max(1, abs(w)))
    verdict = isinstance(got, tuple) and all(ok(g, w) for g, w in zip(got, t))
    out[name] = {"truth_x_y_z_t": t, "reported_x_y_z_t": got, "correct": verdict}
    print(f"{'ok   ' if verdict else 'WRONG'} {name:18s} truth {t}  reported {got}")
json.dump(out, open(ROOT / "runs/O4-prep/resolution.json", "w"), indent=1, default=str)
