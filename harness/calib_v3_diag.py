"""Diagnostic for organoid-calib/v3's B3 fail (not a grade): which binned frame best matches full t45?"""
import json, os
import numpy as np, tifffile
H = os.path.expanduser("~/organoid-pilot")
X = H + "/data/zenodo-7544194/extracted/binned-images"; FULL = H + "/data/zenodo-7544194/extracted/unseen-data/images"
out = {}
for tile in (1, 6):
    f = tifffile.imread(f"{FULL}/Tile_{tile}_t45.tif")[:, 0].astype(np.float64)
    m = (np.array(f.shape) // 2) * 2
    red = f[:m[0], :m[1], :m[2]].reshape(m[0] // 2, 2, m[1] // 2, 2, m[2] // 2, 2).mean(axis=(1, 3, 5))
    mov = tifffile.TiffFile(f"{X}/Tile_{tile}_processed_binned-2b.tif").series[0].asarray(out="memmap")
    r = {}
    for t in range(38, 53):
        b = np.asarray(mov[t, :, 0], np.float64)
        n = np.minimum(red.shape, b.shape)
        r[t] = round(float(np.corrcoef(red[:n[0], :n[1], :n[2]].ravel(), b[:n[0], :n[1], :n[2]].ravel())[0, 1]), 4)
    best = max(r, key=r.get)
    out[tile] = {"corr_by_frame": r, "best_frame": best}
    print(tile, "best frame", best, r[best], "| 44:", r[44], "45:", r[45], "46:", r[46], flush=True)
json.dump(out, open(H + "/runs/calib-v3/calib-v3-frame-diagnostic.json", "w"), indent=1)
