"""Diagnostic for organoid-growth/v1's G1 fail (not a grade): t45 meshes vs movie meshes by nearest centroid,
for movie mesh frames 41-47. Reports, per tile and kind, the frame with the smallest median centroid distance."""
import json, sys
from pathlib import Path
import numpy as np
H = Path.home() / "organoid-pilot"
sys.path.insert(0, str(H)); sys.path.insert(0, str(H / "SlicerOrganoidAnalysis/OrganoidMeasure"))
import importlib.util
spec = importlib.util.spec_from_file_location("g", H / "growth_v1.py")
src = open(H / "growth_v1.py").read().split("res = {")[0]          # reuse the helpers, not the run
ns = {}; exec(src.replace("z.extractall(X)", "pass"), ns)
D = ns["D"]; X = ns["X"]; tracks = ns["tracks"]; zyx_shape = ns["zyx_shape"]; rtc = ns["read_tiff_calibration"]
out = {}
for tile in (1, 3, 4, 5, 6):
    movie = D / f"extracted/binned-images/Tile_{tile}_processed_binned-2b.tif"
    full = D / f"extracted/unseen-data/images/Tile_{tile}_t45.tif"
    cb, sb, cf, sf = rtc(movie), zyx_shape(movie), rtc(full), zyx_shape(full)
    for kind in ("dna", "membrane"):
        mv = tracks(next(X.rglob(f"Tile_{tile}*{kind}*.bmf")), cb, sb)
        t45 = tracks(D / f"extracted/unseen-data/meshes/Tile_{tile}_t45_{kind}.bmf", cf, sf)
        ref = [(v, c) for (v, c) in (fr[0] for fr in t45.values()) if v]
        best = {}
        for k in range(41, 48):
            cand = [(fr[k][0], fr[k][1]) for fr in mv.values() if k in fr and fr[k][0]]
            if not cand: continue
            cc = np.array([c for _, c in cand]); dists, vols = [], []
            for v, c in ref:
                j = int(np.argmin(np.linalg.norm(cc - c, axis=1)))
                dists.append(float(np.linalg.norm(cc[j] - c))); vols.append(abs(cand[j][0] - v) / v)
            best[k] = {"median_centroid_um": float(np.median(dists)), "max_centroid_um": float(np.max(dists)),
                       "median_vol_rel": float(np.median(vols))}
        kbest = min(best, key=lambda k: best[k]["median_centroid_um"])
        out[f"{tile}-{kind}"] = {"best_frame": kbest, **best[kbest]}
        print(tile, kind, "best mesh frame", kbest, {k: round(v["median_centroid_um"], 2) for k, v in best.items()},
              "| at best: max", round(best[kbest]["max_centroid_um"], 2), "µm, median vol diff", round(100 * best[kbest]["median_vol_rel"], 2), "%", flush=True)
json.dump(out, open(H / "runs/growth-v1/growth-v1-frame-diagnostic.json", "w"), indent=1)
