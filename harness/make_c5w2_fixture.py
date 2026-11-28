"""Fixture F10 for organoid-c5-windows/v2 (protocol/organoid-c5-windows-v2.md): larger synthetic nuclei.

A 128^3 isotropic ImageJ TIFF at 0.4 um per voxel (not 1 um, so a silent unit-spacing default cannot pass), with
about 20 non-touching axis-aligned ellipsoids, 12-20 voxels across, blurred and noised. Seed fixed. The truth
mask is kept for the record only: v2 grades the app's table against the app's own mask, not against this truth.
Writes fixtures/F10_nuclei_C1.tif, F10_nuclei_C2.tif (identical; the app's naming rule), F10_truth_labels.npy
and fixtures/F10_MANIFEST.json (hashes, parameters, per-object truth voxel counts).
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import tifffile
from scipy import ndimage

SEED = 20261128
N_TARGET = 20
SHAPE = (128, 128, 128)                 # z, y, x
SPACING_UM = 0.4                        # isotropic
SEMI_AXIS_VOX = (6.0, 10.0)             # per axis, uniform: diameters 12-20 voxels
MARGIN = 2.0                            # voxels between ellipsoids' bounding spheres

OUT = Path(__file__).resolve().parent.parent / "fixtures"
rng = np.random.default_rng(SEED)
Z, Y, X = np.meshgrid(*(np.arange(n, dtype=np.float64) for n in SHAPE), indexing="ij")

objs, tries = [], 0
while len(objs) < N_TARGET and tries < 100000:
    tries += 1
    ax = rng.uniform(*SEMI_AXIS_VOX, size=3)
    c = np.array([rng.uniform(ax[i] + 2, SHAPE[i] - 1 - ax[i] - 2) for i in range(3)])
    if all(np.linalg.norm(c - o["centre"]) > ax.max() + o["axes"].max() + MARGIN for o in objs):
        objs.append({"centre": c, "axes": ax})

labels = np.zeros(SHAPE, np.uint16)
img = np.full(SHAPE, 100.0)
for i, o in enumerate(objs, start=1):
    (cz, cy, cx), (az, ay, ax_) = o["centre"], o["axes"]
    m = ((Z - cz) / az) ** 2 + ((Y - cy) / ay) ** 2 + ((X - cx) / ax_) ** 2 <= 1.0
    assert not labels[m].any()
    labels[m] = i
    o["brightness"] = float(rng.uniform(650, 950))
    img[m] = o["brightness"]
img = ndimage.gaussian_filter(img, sigma=1.0)
img = img + rng.normal(0.0, 20.0, SHAPE)
img = np.clip(np.rint(img), 0, 65535).astype(np.uint16)

for c in ("C1", "C2"):
    tifffile.imwrite(OUT / f"F10_nuclei_{c}.tif", img, imagej=True, resolution=(1 / SPACING_UM, 1 / SPACING_UM),
                     metadata={"spacing": SPACING_UM, "unit": "micron", "axes": "ZYX"})
np.save(OUT / "F10_truth_labels.npy", labels)

# H: the written TIFF reads back with the declared calibration and the same pixels.
with tifffile.TiffFile(OUT / "F10_nuclei_C1.tif") as t:
    back = t.asarray()
    ij = t.imagej_metadata
    xr = t.pages[0].tags["XResolution"].value
assert np.array_equal(back, img) and abs(ij["spacing"] - SPACING_UM) < 1e-12 and ij["unit"] == "micron"
assert abs(xr[1] / xr[0] - SPACING_UM) < 1e-6

sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
counts = np.bincount(labels.ravel())[1:]
man = {
    "fixture": "F10", "protocol": "organoid-c5-windows/v2", "generator": "harness/make_c5w2_fixture.py",
    "seed": SEED, "shape_zyx": SHAPE, "spacing_zyx_um": [SPACING_UM] * 3, "unit": "micron",
    "voxel_volume_um3": SPACING_UM ** 3, "objects": len(objs), "placement_tries": tries,
    "truth_record_only": [{"id": i, "centre_zyx_vox": o["centre"].round(3).tolist(),
                           "semi_axes_zyx_vox": o["axes"].round(3).tolist(), "voxels": int(counts[i - 1])}
                          for i, o in enumerate(objs, start=1)],
    "files": {n: sha(OUT / n) for n in ("F10_nuclei_C1.tif", "F10_nuclei_C2.tif", "F10_truth_labels.npy")},
    "versions": {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": __import__("scipy").__version__,
                 "tifffile": tifffile.__version__},
}
(OUT / "F10_MANIFEST.json").write_text(json.dumps(man, indent=1))
print(f"F10: {len(objs)} objects, voxels {counts.min()}-{counts.max()}, distinct counts {len(set(counts))}")
print(json.dumps(man["files"], indent=1))
