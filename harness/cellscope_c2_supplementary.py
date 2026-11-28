"""Supplementary to organoid-local/v1 (not graded under it): C2 passed because F2's
short axis lay along z and dx = dy. Here the long axis lies along the coarse z axis."""
import json, math, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "upstream" / "3DcellScope"))
import numpy as np, SimpleITK as sitk
from process.StatisticsForGui import getShapeFeaturesFromArray
dz, dy, dx = 2.0, 0.5, 0.5                        # coarse z
a_z, b_y, c_x = 12.0, 6.0, 3.0                    # semi-axes: long along z
zs = (np.arange(16) - 7.5) * dz; ys = (np.arange(32) - 15.5) * dy; xs = (np.arange(20) - 9.5) * dx
Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
m = ((Z / a_z) ** 2 + (Y / b_y) ** 2 + (X / c_x) ** 2 <= 1).astype(np.uint16)
r = getShapeFeaturesFromArray(sitk.GetImageFromArray(m), dx=dx, dy=dy, dz=dz).iloc[0]
rep = {k: float(r[k]) for k in ("equivalent_ellipsoid_diameter_X_um", "equivalent_ellipsoid_diameter_Y_um",
                                "equivalent_ellipsoid_diameter_Z_um", "elongation", "volume_um3")}
truth = {"extent_x_um": 2 * c_x, "extent_y_um": 2 * b_y, "extent_z_um": 2 * a_z, "elongation": a_z / b_y,
         "volume_um3_continuous": 4 / 3 * math.pi * a_z * b_y * c_x}
out = {"note": "supplementary, not organoid-local/v1", "truth": truth, "reported": rep}
(ROOT / "runs" / "cellscope_c2_supplementary.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
