"""organoid-growth/v1 (stamped 936b2d3a… before this run). DM3D mesh tracks -> growth series, Tiles 1, 3-6."""
import json, os, sys, zipfile
from pathlib import Path
import numpy as np, tifffile
H = Path.home() / "organoid-pilot"
sys.path.insert(0, str(H / "SlicerOrganoidAnalysis/OrganoidMeasure"))
from OrganoidMeasureLib import Calibration, read_tiff_calibration
from OrganoidMeasureLib.mesh import closed, load_bmf, to_physical, volume_area
from OrganoidMeasureLib.timeseries import TimeAxis
D = H / "data/zenodo-7544194"; OUT = H / "runs/growth-v1"; OUT.mkdir(parents=True, exist_ok=True)
X = D / "extracted/meshes"; X.mkdir(parents=True, exist_ok=True)
z = zipfile.ZipFile(D / "download/meshes.zip")
for n in z.namelist():
    t = os.path.realpath(X / n); assert t.startswith(os.path.realpath(X) + os.sep), n
z.extractall(X)
T = TimeAxis(11, "min", 1, source="Smith et al. 2023, Biophys J, Appendix D")
def solid_centroid(v, tri):
    a, b, c = v[tri[:, 0]], v[tri[:, 1]], v[tri[:, 2]]
    w = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
    return ((a + b + c) / 4.0 * w[:, None]).sum(0) / w.sum()
def tracks(bmf, cal, shape):
    out = {}
    for k, name, frame, vn, tri in load_bmf(bmf):
        v = to_physical(vn, cal, shape)
        if closed(tri):
            vol, _ = volume_area(v, tri)
            out.setdefault(name, {})[frame] = (abs(vol), solid_centroid(v, tri))
        else:
            out.setdefault(name, {})[frame] = (None, None)
    return out
def zyx_shape(p):
    with tifffile.TiffFile(p) as t:
        s = t.series[0]; return tuple(s.shape[s.axes.index(a)] for a in "ZYX")
res = {"protocol": "organoid-growth/v1", "time_axis": T.__dict__, "tiles": {}}
for tile in (1, 3, 4, 5, 6):
    movie = D / f"extracted/binned-images/Tile_{tile}_processed_binned-2b.tif"
    cal_b = read_tiff_calibration(movie); shp_b = zyx_shape(movie)
    full = D / f"extracted/unseen-data/images/Tile_{tile}_t45.tif"
    cal_f = read_tiff_calibration(full); shp_f = zyx_shape(full)
    r = {"binned_calibration": cal_b.as_dict(), "binned_shape_zyx": shp_b}
    for kind in ("dna", "membrane"):
        cands = [p for p in X.rglob(f"Tile_{tile}*{kind}*.bmf")]
        assert len(cands) == 1, (tile, kind, cands)
        mv = tracks(cands[0], cal_b, shp_b)
        t45 = tracks(D / f"extracted/unseen-data/meshes/Tile_{tile}_t45_{kind}.bmf", cal_f, shp_f)
        g1 = []
        for name, frames in t45.items():
            vf, cf = frames[0]
            m = mv.get(name, {}).get(T.index_of(45))
            if m is None or m[0] is None or vf is None:
                g1.append({"track": name, "match": False, "why": "missing or open in the movie at index 44"}); continue
            dv = abs(m[0] - vf) / vf; dc = float(np.linalg.norm(m[1] - cf))
            g1.append({"track": name, "match": bool(dv <= 0.02 and dc <= 1.0), "vol_rel_diff": dv, "centroid_um": dc})
        g1_pass = bool(g1) and all(x["match"] for x in g1)
        series = {}
        for name, frames in mv.items():
            ks = sorted(frames); span = range(ks[0], ks[-1] + 1)
            s = {"frames": ks, "times_min": [T.minutes(k) for k in ks], "volume_um3": [frames[k][0] for k in ks],
                 "gaps_at_index": [k for k in span if k not in frames],
                 "open_meshes_at_index": [k for k in ks if frames[k][0] is None]}
            cs = [frames[k][1] for k in ks if frames[k][1] is not None]
            s["step_um"] = [float(np.linalg.norm(b - a)) for a, b in zip(cs, cs[1:])]
            series[name] = s if g1_pass else {"withheld": "G1 failed for this tile and kind", **{k: s[k] for k in ("frames", "gaps_at_index")}}
        count = {}
        for frames in mv.values():
            for k in frames: count[k] = count.get(k, 0) + 1
        r[kind] = {"G1_pass": g1_pass, "G1": g1, "tracks": len(mv), "G3_count_per_frame": [count.get(k, 0) for k in range(max(count) + 1)],
                   "series": series}
        steps = [x for s in series.values() for x in s.get("step_um", [])]
        print(f"tile {tile} {kind}: G1 {'PASS' if g1_pass else 'FAIL'} ({sum(x['match'] for x in g1)}/{len(g1)} t45 tracks), "
              f"{len(mv)} tracks, frames {min(count)}-{max(count)}, gaps {sum(len(s['gaps_at_index']) for s in series.values())}, "
              f"step µm median {np.median(steps) if steps else float('nan'):.2f} p99 {np.percentile(steps, 99) if steps else float('nan'):.2f}", flush=True)
    res["tiles"][tile] = r
json.dump(res, open(OUT / "growth-v1.json", "w"), indent=1, default=float)
