"""organoid-calib/v4 (B3 with frame index 44; stamped before this run): binned movies vs full-resolution t45, Tiles 1,3,4,5,6."""
import json, os, zipfile
import numpy as np, tifffile
H = os.path.expanduser("~/organoid-pilot")
Z = H + "/data/zenodo-7544194/download/binned-images.zip"
FULL = H + "/data/zenodo-7544194/extracted/unseen-data/images"
X = H + "/data/zenodo-7544194/extracted/binned-images"
OUT = H + "/runs/calib-v4"; os.makedirs(OUT, exist_ok=True); os.makedirs(X, exist_ok=True)
def cal(t):
    ij, tags = t.imagej_metadata or {}, t.pages[0].tags
    xr, yr = tags["XResolution"].value, tags["YResolution"].value
    return {"unit": ij.get("unit"), "spacing_z": ij.get("spacing"), "x": xr[1] / xr[0], "y": yr[1] / yr[0],
            "frames": ij.get("frames"), "channels": ij.get("channels"), "slices": ij.get("slices"),
            "finterval": ij.get("finterval"), "tunit": ij.get("tunit"), "axes": t.series[0].axes, "shape": t.series[0].shape}
res = {"protocol": "organoid-calib/v4", "tiles": {}}
z = zipfile.ZipFile(Z)
for tile in (1, 3, 4, 5, 6):
    r = {}
    name = f"binned-images/Tile_{tile}_processed_binned-2b.tif"
    target = os.path.realpath(os.path.join(X, os.path.basename(name)))
    assert target.startswith(os.path.realpath(X) + os.sep)
    if not os.path.exists(target):
        with z.open(name) as src, open(target, "wb") as dst:
            while chunk := src.read(1 << 24): dst.write(chunk)
    with tifffile.TiffFile(target) as tb, tifffile.TiffFile(f"{FULL}/Tile_{tile}_t45.tif") as tf:
        cb, cf = cal(tb), cal(tf)
        r["binned"], r["full"] = cb, cf
        sb = np.array([cb["spacing_z"] or np.nan, cb["y"], cb["x"]], float)
        sf = np.array([cf["spacing_z"], cf["y"], cf["x"]], float)
        r["ratio_zyx"] = (sb / sf).tolist()
        r["B1"] = bool(cb["unit"] in ("micron", "microns", "um", "µm") and np.all(np.abs(sb / sf - 2) <= 2e-4))
        # frame 45 of the binned movie, channel 0; the full t45 image, channel 0
        axes, shape = cb["axes"], cb["shape"]
        tix = axes.index("T") if "T" in axes else None
        r["frame_used"] = 44 if (tix is not None and shape[tix] >= 46) else None
        arrb = tb.series[0].asarray(out="memmap") if tix is not None else tb.series[0].asarray()
        idx = [slice(None)] * len(axes)
        if tix is not None: idx[tix] = r["frame_used"]
        if "C" in axes: idx[axes.index("C")] = 0
        b = np.asarray(arrb[tuple(idx)], np.float64)                       # (Z, Y, X)
        fa = tf.series[0].asarray()
        fidx = [slice(None)] * len(cf["axes"])
        if "C" in cf["axes"]: fidx[cf["axes"].index("C")] = 0
        f = np.asarray(fa[tuple(fidx)], np.float64)
        r["shapes_zyx"] = {"binned_frame": list(b.shape), "full": list(f.shape)}
        nf = np.array(f.shape); ext_f = nf * sf; ext_b = np.array(b.shape) * sb
        r["extent_um"] = {"binned": ext_b.tolist(), "full": ext_f.tolist(), "diff": (ext_b - ext_f).tolist()}
        r["B2"] = bool(np.all(np.abs(ext_b - ext_f) <= sb + 1e-9))
        m = (nf // 2) * 2
        red = f[:m[0], :m[1], :m[2]].reshape(m[0] // 2, 2, m[1] // 2, 2, m[2] // 2, 2).mean(axis=(1, 3, 5))
        n = np.minimum(red.shape, b.shape)
        def corr(dz, dy, dx):
            a = red[max(dz, 0):n[0] + min(dz, 0), max(dy, 0):n[1] + min(dy, 0), max(dx, 0):n[2] + min(dx, 0)]
            c = b[max(-dz, 0):n[0] + min(-dz, 0), max(-dy, 0):n[1] + min(-dy, 0), max(-dx, 0):n[2] + min(-dx, 0)]
            s = tuple(slice(0, k) for k in np.minimum(a.shape, c.shape))
            return float(np.corrcoef(a[s].ravel(), c[s].ravel())[0, 1])
        c0 = corr(0, 0, 0)
        shifts = {f"{ax}{d:+d}": corr(*(d if k == i else 0 for k in range(3))) for i, ax in enumerate("zyx") for d in (-1, 1)}
        r["corr_zero_shift"], r["corr_shifts"] = c0, shifts
        r["B3prime"] = bool(c0 >= 0.95 and all(c0 > v for v in shifts.values()))
        r["B4_time"] = {"finterval": cb["finterval"], "tunit": cb["tunit"], "frames": cb["frames"]}
    r["pass"] = r["B3prime"]
    res["tiles"][tile] = r
    print(tile, {k: r[k] for k in ("B1", "B2", "B3prime", "pass")}, "ratio", np.round(r["ratio_zyx"], 5).tolist(), "corr", round(r["corr_zero_shift"], 4), flush=True)
res["outcome"] = "pass" if all(t["pass"] for t in res["tiles"].values()) else "see tiles"
json.dump(res, open(OUT + "/calib-v4.json", "w"), indent=1, default=str)
