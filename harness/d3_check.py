"""D3 check: read the BMF, STL and PLY written by DM3D's own export methods and map each back to
physical micrometres with the parameters each format provides (BMF: none in the file -> the image's
offsets and SCALE; STL: (p + offset') * SCALE with offset' possibly shifted; PLY: p * 1.0, the GUI's
hard-coded scale). Truth: the cuboid's edges 4 x 5 x 12 um (x, y, z) at its place in the image."""
import json, os, re, sys
import numpy as np
import binarymeshformat as bmf
D = os.path.expanduser("~/organoid-pilot/runs/D3")
rec = json.load(open(f"{D}/d3-export.json"))
res = {"export": rec, "cases": {}}
def stl_vertices(p):
    v = [list(map(float, m)) for m in re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", open(p).read())]
    return np.unique(np.round(np.array(v), 9), axis=0)
def ply_vertices(p):
    lines = open(p).read().splitlines()
    n = int(next(l for l in lines if l.startswith("element vertex")).split()[-1])
    start = lines.index("end_header") + 1
    return np.array([[float(x) for x in lines[start + i].split()[:3]] for i in range(n)])
for name, c in rec["cases"].items():
    S, off = c["SCALE"], np.array(c["offsets"])
    lo, hi = np.array(c["box_lo_um"]), np.array(c["box_hi_um"])
    t = [tr for tr in bmf.loadMeshTracks(f"{D}/cuboid_{name}.bmf")]
    nb = np.concatenate([np.asarray(m.positions, float).reshape(-1, 3) for tr in t for m in tr.meshes.values()])
    phys_b = (nb + off) * S
    st = stl_vertices(f"{D}/cuboid_{name}.stl")
    ply = ply_vertices(f"{D}/cuboid_{name}.ply")
    def box(v): return v.min(0), v.max(0)
    r = {}
    for k, v in (("bmf_physical", phys_b), ("stl_as_written", st), ("ply_as_written", ply)):
        a, b = box(v)
        r[k] = {"min": a.round(6).tolist(), "max": b.round(6).tolist(), "edges": (b - a).round(6).tolist()}
    # PLY scale: what factor turns the PLY's numbers into micrometres?
    r["ply_scale_needed"] = float(np.round((hi - lo)[0] / (ply.max(0) - ply.min(0))[0], 9))
    r["ply_matches_normalised"] = bool(np.allclose(np.sort(ply, 0), np.sort(nb, 0), atol=1e-5))
    # STL shift: the offset actually applied, in micrometres, relative to the image's offsets.
    shift_um = (st.min(0) - lo) if not np.allclose(st.min(0), lo, atol=1e-5) else np.zeros(3)
    r["stl_shift_um"] = shift_um.round(6).tolist()
    r["bmf_maps_back"] = bool(np.allclose(phys_b.min(0), lo, atol=1e-5) and np.allclose(phys_b.max(0), hi, atol=1e-5))
    r["stl_maps_back_without_shift_knowledge"] = bool(np.allclose(st.min(0), lo, atol=1e-5) and np.allclose(st.max(0), hi, atol=1e-5))
    r["edges_4_5_12_in_bmf_and_stl"] = bool(np.allclose(r["bmf_physical"]["edges"], [4, 5, 12], atol=1e-5)
                                          and np.allclose(r["stl_as_written"]["edges"], [4, 5, 12], atol=1e-5))
    res["cases"][name] = r
json.dump(res, open(f"{D}/d3-check.json", "w"), indent=1)
print(json.dumps(res["cases"], indent=1))
