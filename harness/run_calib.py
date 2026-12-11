"""Protocol organoid-calib/v2 (protocol/organoid-calib-v2.md): K1-K4 on Zenodo 7544194,
Tile 2 excluded. One tile in memory at a time."""
import gc
import json
import sys
from pathlib import Path

import binarymeshformat as bmf
import numpy as np
import tifffile
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
X = ROOT / "data" / "zenodo-7544194" / "extracted"
TILES = [1, 3, 4, 5, 6]
out = {"protocol": "organoid-calib/v2", "tiles": TILES, "excluded": "Tile 2 (its other frames trained the published models)"}


def calib(path):
    """(dz, dy, dx) in um and (nz, ny, nx), from the file's own tags."""
    with tifffile.TiffFile(path) as t:
        tg, ij, s = t.pages[0].tags, t.imagej_metadata, t.series[0]
        assert ij and ij.get("unit") in ("micron", "microns", "um", "µm"), f"unit {ij and ij.get('unit')}"
        xr, yr = tg["XResolution"].value, tg["YResolution"].value
        dx, dy, dz = xr[1] / xr[0], yr[1] / yr[0], float(ij["spacing"])
        shp = dict(zip(s.axes, s.shape))
        return (dz, dy, dx), (shp["Z"], shp["Y"], shp["X"])


# K1: binned (tutorial Tile 3) against full resolution (Tile 3 t45).
sb, nb = calib(X / "tutorial-data" / "tile_3-sample.tif")
sf, nf = calib(X / "unseen-data" / "images" / "Tile_3_t45.tif")
ratio = [b / f for b, f in zip(sb, sf)]
ext_b = [n * s for n, s in zip(nb, sb)]
ext_f = [n * s for n, s in zip(nf, sf)]
k1 = all(abs(r - 2) <= 1e-4 for r in ratio) and all(abs(a - b) <= 0.35 for a, b in zip(ext_b, ext_f))
out["K1"] = {"binned_voxel_zyx_um": sb, "binned_shape_zyx": nb, "full_voxel_zyx_um": sf, "full_shape_zyx": nf,
             "ratio_zyx": ratio, "extent_binned_zyx_um": ext_b, "extent_full_zyx_um": ext_f,
             "extent_diff_um": [a - b for a, b in zip(ext_b, ext_f)], "pass": bool(k1)}


def vertices(path):
    v = []
    for tr in bmf.loadMeshTracks(str(path)):
        for m in tr.meshes.values():
            v.append(np.asarray(m.positions, float).reshape(-1, 3))
    return np.concatenate(v), sum(len(tr.meshes) for tr in bmf.loadMeshTracks(str(path)))


def to_index(norm_xyz, spacing_zyx, shape_zyx, swap_xz=False):
    """DM3D (381cb8a): physical = (normalised + offsets) * SCALE; index = physical / pixel size."""
    px = np.array([spacing_zyx[2], spacing_zyx[1], spacing_zyx[0]])      # x, y, z
    n = np.array([shape_zyx[2], shape_zyx[1], shape_zyx[0]])
    ext = px * n
    scale = ext.max()
    phys = (norm_xyz + 0.5 * ext / scale) * scale
    idx_xyz = phys / px
    if swap_xz:
        idx_xyz = idx_xyz[:, [2, 1, 0]]
    return np.rint(idx_xyz[:, [2, 1, 0]]).astype(int), phys                 # (z, y, x) indices


def measure(idx, dist, shape):
    inside = np.all((idx >= 0) & (idx < np.array(shape)), axis=1)
    near = np.zeros(len(idx), bool)
    ii = idx[inside]
    near[inside] = dist[ii[:, 0], ii[:, 1], ii[:, 2]] <= 1.0
    return float(inside.mean()), float(near.mean())


k2 = {}
for t in TILES:
    sp, shp = calib(X / "unseen-data" / "images" / f"Tile_{t}_t45.tif")
    for kind in ("dna", "membrane"):
        mos = tifffile.imread(X / "unseen-data" / "mosaics" / f"Tile_{t}_t45_{kind}-mosaic.tif")
        assert mos.shape[:3] == tuple(shp), (mos.shape, shp)
        fg = np.any(mos > 0, axis=-1)
        del mos
        dist = ndimage.distance_transform_edt(~fg, sampling=sp).astype(np.float32)
        fg_frac = float(fg.mean())
        del fg
        norm, nmesh = vertices(X / "unseen-data" / "meshes" / f"Tile_{t}_t45_{kind}.bmf")
        r = {"meshes": int(nmesh), "vertices": int(len(norm)), "mosaic_foreground_fraction": fg_frac,
             "voxel_zyx_um": sp, "shape_zyx": shp}
        idx, phys = to_index(norm, sp, shp)
        r["as_read"] = dict(zip(("inside", "within_1um"), measure(idx, dist, shp)))
        idx_a, _ = to_index(norm, (1.0, sp[1], sp[2]), shp)
        r["z_spacing_1um"] = dict(zip(("inside", "within_1um"), measure(idx_a, dist, shp)))
        idx_b, _ = to_index(norm, sp, shp, swap_xz=True)
        r["x_z_swapped"] = dict(zip(("inside", "within_1um"), measure(idx_b, dist, shp)))
        ok = lambda m: m["inside"] >= 0.99 and m["within_1um"] >= 0.90            # noqa: E731
        r["pass_as_read"] = ok(r["as_read"])
        r["sensitive"] = not ok(r["z_spacing_1um"]) and not ok(r["x_z_swapped"])
        r["result"] = ("pass" if r["sensitive"] else "inconclusive") if r["pass_as_read"] else "fail"
        if t == TILES[0] and kind == "dna":        # K4
            c = phys.mean(axis=0)
            d1 = float(np.linalg.norm(phys - c, axis=1).mean())
            _, phys2 = to_index(norm, tuple(2 * s for s in sp), shp)
            d2 = float(np.linalg.norm(phys2 - phys2.mean(axis=0), axis=1).mean())
            out["K4"] = {"file": f"Tile_{t}_t45_{kind}.bmf", "mean_radius_um_as_read": d1,
                         "mean_radius_um_doubled": d2, "ratio": d2 / d1}
        k2[f"Tile_{t}_{kind}"] = r
        print(f"Tile {t} {kind}: {r['result']}  as read {r['as_read']}  z=1um {r['z_spacing_1um']}  "
              f"swap {r['x_z_swapped']}", flush=True)
        del dist
        gc.collect()
out["K2_K3"] = k2
res = [r["result"] for r in k2.values()]
out["outcome"] = ("calibration confirmed" if k1 and all(x == "pass" for x in res)
                  else "calibration error" if (not k1 or "fail" in res) else "inconclusive")
(ROOT / "runs" / "calib.json").write_text(json.dumps(out, indent=2))
print(json.dumps({k: v for k, v in out.items() if k != "K2_K3"}, indent=2))
