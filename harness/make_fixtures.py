"""Fixture pack for protocol organoid-local/v1 (protocol/organoid-local-v1.md).

Every truth is computed from geometry here, never by a tool under test.
Arrays are (z, y, x); physical units are micrometres and minutes.
Writes fixtures/*.npy, *.tif, *.json and fixtures/MANIFEST.json (hashes and
truths), and runs check H1.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import tifffile

OUT = Path(__file__).resolve().parent.parent / "fixtures"
OUT.mkdir(exist_ok=True)
truth, files = {}, {}


def save_npy(name, a):
    p = OUT / f"{name}.npy"
    np.save(p, a)
    files[p.name] = None


# F1: cuboid 6 x 10 x 16 voxels inside a padded array, label 1.
SP1 = (2.0, 0.5, 0.25)
ORIGIN1 = (10.0, -3.5, 7.25)
f1 = np.zeros((10, 14, 20), np.uint16)
f1[2:8, 2:12, 2:18] = 1
save_npy("F1_cuboid", f1)
e = (6 * SP1[0], 10 * SP1[1], 16 * SP1[2])                     # 12, 5, 4 um
truth["F1"] = {"spacing_zyx_um": SP1, "origin_zyx_um": ORIGIN1, "edges_zyx_um": e,
               "volume_um3": e[0] * e[1] * e[2],
               "surface_um2": 2 * (e[0] * e[1] + e[0] * e[2] + e[1] * e[2]),
               "voxels": 960, "elongation": e[0] / e[1]}

# F2: ellipsoid, semi-axes 12, 6, 3 um along x', y', z', rotated 30 deg about z.
SP2 = (1.0, 0.5, 0.5)
a, b, c, th = 12.0, 6.0, 3.0, math.radians(30)
zs = (np.arange(10) - 4.5) * SP2[0]
ys = (np.arange(56) - 27.5) * SP2[1]
xs = (np.arange(56) - 27.5) * SP2[2]
Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
xp = X * math.cos(th) + Y * math.sin(th)
yp = -X * math.sin(th) + Y * math.cos(th)
f2 = ((xp / a) ** 2 + (yp / b) ** 2 + (Z / c) ** 2 <= 1).astype(np.uint16)
save_npy("F2_ellipsoid", f2)
truth["F2"] = {"spacing_zyx_um": SP2, "principal_diameters_um": [24.0, 12.0, 6.0], "elongation": 2.0,
               "volume_um3_continuous": 4 / 3 * math.pi * a * b * c, "long_axis_angle_deg_from_x": 30.0}

# F3: three 4^3 cubes, labels 1, 7, 40000.
f3 = np.zeros((16, 16, 16), np.uint16)
for lab, (z, y, x) in [(1, (1, 1, 1)), (7, (6, 6, 6)), (40000, (11, 11, 11))]:
    f3[z:z + 4, y:y + 4, x:x + 4] = lab
save_npy("F3_labels", f3)
truth["F3"] = {"ids": [1, 7, 40000], "voxels_each": 64}

# F4: time series of labels, (t, z, y, x).
f4 = np.zeros((3, 8, 16, 16), np.uint16)
f4[0, 2:5, 2:6, 2:6] = 1
f4[2, 2:5, 8:12, 2:6] = 2
f4[2, 2:5, 2:6, 9:13] = 3
save_npy("F4_time_labels", f4)
truth["F4"] = {"ids_per_t": [[1], [], [2, 3]], "time_scale_min": 5.0, "time_translation_min": 10.0,
               "times_min": [10.0, 15.0, 20.0], "spacing_zyx_um": SP1, "origin_zyx_um": ORIGIN1}

# F5: lineage spec (positions in pixels, OrganoidTracker convention x, y, z).
truth["F5"] = {
    "pixel_size_zyx_um": [2.0, 0.5, 0.5], "offset_x_px": 10, "times_min": [0, 2, 7, 8, 15, 16, 30],
    "positions": {"A": [[20, 5, 3, 0], [21, 5, 3, 1], [22, 5, 3, 2]],
                  "B": [[23, 4, 3, 3], [24, 4, 3, 4], [25, 4, 3, 5], [26, 4, 3, 6]],
                  "C": [[23, 7, 3, 3], [24, 8, 3, 4], [26, 9, 3, 6]]},        # C absent at t5
    "division": {"parent": [22, 5, 3, 2], "children": [[23, 4, 3, 3], [23, 7, 3, 3]]},
    "gap": {"track": "C", "absent_t": 5, "link": [[24, 8, 3, 4], [26, 9, 3, 6]]},
    "link_metadata": {"from": [20, 5, 3, 0], "to": [21, 5, 3, 1], "key": "review_confidence", "value": 0.75},
}
(OUT / "F5_lineage.json").write_text(json.dumps(truth["F5"], indent=2))
files["F5_lineage.json"] = None

# F6: landmarks.
f6 = np.zeros((6, 12, 16), np.uint16)
L = [(1, 2, 3), (1, 2, 12), (4, 9, 3)]
for z, y, x in L:
    f6[z, y, x] = 1000
save_npy("F6_landmarks", f6)
truth["F6"] = {"indices_zyx": L, "spacing_zyx_um": SP1, "origin_zyx_um": ORIGIN1,
               "physical_zyx_um": [[ORIGIN1[i] + L[k][i] * SP1[i] for i in range(3)] for k in range(3)]}

# F7: constant image.
save_npy("F7_constant", np.full((8, 32, 32), 100, np.uint16))
truth["F7"] = {"value": 100}

# F8: F1's intensity image as three TIFF flavours.
img = (f1 * 1000).astype(np.uint16)
tifffile.imwrite(OUT / "F8a_imagej.tif", img, imagej=True, resolution=(1 / SP1[2], 1 / SP1[1]),
                 metadata={"spacing": SP1[0], "unit": "micron", "axes": "ZYX"})
tifffile.imwrite(OUT / "F8b_plain_cm.tif", img, resolution=(1e4 / SP1[2], 1e4 / SP1[1]),
                 resolutionunit="CENTIMETER")
tifffile.imwrite(OUT / "F8c_ome.ome.tif", img, ome=True,
                 metadata={"axes": "ZYX", "PhysicalSizeX": SP1[2], "PhysicalSizeXUnit": "µm",
                           "PhysicalSizeY": SP1[1], "PhysicalSizeYUnit": "µm",
                           "PhysicalSizeZ": SP1[0], "PhysicalSizeZUnit": "µm"})
for n in ("F8a_imagej.tif", "F8b_plain_cm.tif", "F8c_ome.ome.tif"):
    files[n] = None
truth["F8"] = {"voxel_zyx_um": SP1, "F8b_z": "unknown"}

# F9: asymmetric closed mesh in DM3D's (x, y, z) physical frame of a 16 x 10 x 6 (x, y, z) image.
px = (0.25, 0.5, 2.0)                                     # x, y, z pixel sizes
lo, hi = (0.5, 0.5, 1.0), (3.5, 4.5, 11.0)
verts = np.array([[hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2]] for i in range(8)])
verts[7, 0] += 2.0                                        # pull one corner out: no symmetry
tris = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                 [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])
(OUT / "F9_mesh.json").write_text(json.dumps({"pixel_size_xyz_um": px, "image_size_xyz": [16, 10, 6],
                                               "vertices_physical_xyz_um": verts.tolist(),
                                               "triangles": tris.tolist()}, indent=2))
files["F9_mesh.json"] = None
truth["F9"] = {"vertices_physical_xyz_um": verts.tolist()}

# H1: the digitised fixtures against their own analytic truths.
h1 = {}
h1["F1_volume"] = int(f1.sum()) * SP1[0] * SP1[1] * SP1[2] == truth["F1"]["volume_um3"] and int(f1.sum()) == 960
v2 = int(f2.sum()) * SP2[0] * SP2[1] * SP2[2]
h1["F2_volume_rel_err"] = abs(v2 - truth["F2"]["volume_um3_continuous"]) / truth["F2"]["volume_um3_continuous"]
h1["F2_volume_within_3pct"] = h1["F2_volume_rel_err"] <= 0.03
h1["F6_landmarks"] = [tuple(int(v) for v in p) for p in np.argwhere(f6 > 0)] == sorted(L)
h1["pass"] = h1["F1_volume"] and h1["F2_volume_within_3pct"] and h1["F6_landmarks"]

for n in list(files):
    files[n] = hashlib.sha256((OUT / n).read_bytes()).hexdigest()
(OUT / "MANIFEST.json").write_text(json.dumps({"protocol": "organoid-local/v1", "files": files, "truth": truth},
                                              indent=2, default=list))
print(json.dumps(h1, indent=2))
sys.exit(0 if h1["pass"] else 1)
