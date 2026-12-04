"""Weighted local-configuration (WLC) surface area, checked before it is offered to the researcher
(OrganoidProject.md §15.2 candidate 3; §15.11 table). Synthetic only.

Method (Lindblad, Image Vis. Comput. 23 (2005) 111-122): every 2x2x2 window of the binary mask is classified by its
configuration; area = sum over windows of a weight per configuration class. Classes: the 256 configurations under
the voxel grid's symmetries (reflections; axis permutations only between axes of equal spacing) and complement.

Weights are DERIVED HERE with Lindblad's criterion, not copied from the paper: least squares so that the estimate
matches the exact area of digitised planes with uniformly random normals and offsets. One fit per voxel spacing.
Planes alone leave many classes undetermined (corners, edges and isolated voxels never occur on a plane); a first,
plain fit therefore gave zero and negative weights (-4.8 % on a sphere, -12 % on a cube; recorded, not used). Rule,
fixed before any test result: each class starts at its own marching-cubes (level 0.5) patch area, so the starting
weights reproduce "MC 0.5" exactly; a weak ridge (lambda = 1e-4 of the mean diagonal of A'A) pulls every weight
towards that start, so the planes set the weights they determine and the rest keep their MC values.
The fit uses planes only; the test shapes and truths are area_options.py's, imported unchanged, so nothing is tuned
on the test set. Reported as % bias against truth, like §15.11; no option is chosen here."""
import itertools, json, math, sys
from pathlib import Path
import numpy as np

sys.argv = sys.argv[:1]
HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "runs/area-options/area-options-wlc.json"

# ---------- configuration classes ----------
OFFS = [(dz, dy, dx) for dz in (0, 1) for dy in (0, 1) for dx in (0, 1)]          # bit b = dz*4 + dy*2 + dx


def classes_for(spacing):
    sp = tuple(round(float(s), 9) for s in spacing)
    perms = [p for p in itertools.permutations(range(3)) if all(sp[p[i]] == sp[i] for i in range(3))]
    ops = []
    for p in perms:
        for flip in itertools.product((0, 1), repeat=3):
            m = []
            for o in OFFS:
                q = [o[p[i]] for i in range(3)]
                q = [1 - q[i] if flip[i] else q[i] for i in range(3)]
                m.append(q[0] * 4 + q[1] * 2 + q[2])
            ops.append(m)
    cls = np.zeros(256, int)
    for c in range(256):
        bits = [(c >> b) & 1 for b in range(8)]
        orbit = []
        for m in ops:
            img = sum(bits[b] << m[b] for b in range(8))
            orbit += [img, 255 - img]
        cls[c] = min(orbit)
    keys = sorted(set(cls.tolist()) - {0})                   # class 0 = empty/full: no surface, weight 0
    index = {k: i for i, k in enumerate(keys)}
    return np.array([index.get(int(k), -1) for k in cls]), len(keys)


def codes(mask):
    m = np.pad(mask.astype(np.uint8), 1)
    z, y, x = m.shape
    c = np.zeros((z - 1, y - 1, x - 1), np.uint16)
    for b, (dz, dy, dx) in enumerate(OFFS):
        c |= m[dz:z - 1 + dz, dy:y - 1 + dy, dx:x - 1 + dx].astype(np.uint16) << b
    return c


def histogram(code_arr, cls, ncls):
    h = np.bincount(cls[code_arr.ravel()] + 1, minlength=ncls + 1)
    return h[1:].astype(float)


# ---------- fitting on planes ----------
def plane_box_area(n, d, lo, hi):
    """Exact area of {x: n.x = d} inside the box [lo, hi] (convex polygon from edge intersections)."""
    corners = np.array([[lo[0] if i & 4 == 0 else hi[0], lo[1] if i & 2 == 0 else hi[1], lo[2] if i & 1 == 0 else hi[2]]
                        for i in range(8)])
    pts = []
    for a in range(8):
        for b in range(a + 1, 8):
            if bin(a ^ b).count("1") != 1: continue
            fa, fb = corners[a] @ n - d, corners[b] @ n - d
            if fa == 0: pts.append(corners[a])
            if fa * fb < 0: pts.append(corners[a] + (corners[b] - corners[a]) * fa / (fa - fb))
    if len(pts) < 3: return 0.0
    P = np.unique(np.round(np.array(pts), 12), axis=0)
    c = P.mean(0); u = np.cross(n, [1, 0, 0] if abs(n[0]) < 0.9 else [0, 1, 0]); u /= np.linalg.norm(u); v = np.cross(n, u)
    ang = np.arctan2((P - c) @ v, (P - c) @ u); P = P[np.argsort(ang)]
    area = 0.5 * np.linalg.norm(sum(np.cross(P[i], P[(i + 1) % len(P)]) for i in range(len(P))))
    return float(area)


def mc_patch_weights(spacing, cls, ncls):
    """Each class's marching-cubes patch area at level 0.5 within one 2x2x2 window (mean over the class's members)."""
    from skimage.measure import marching_cubes, mesh_surface_area
    acc = [[] for _ in range(ncls)]
    for c in range(1, 255):
        k = cls[c]
        if k < 0: continue
        a = np.zeros((2, 2, 2), np.float32)
        for b, (dz, dy, dx) in enumerate(OFFS): a[dz, dy, dx] = (c >> b) & 1
        v, t, _, _ = marching_cubes(a, 0.5, spacing=tuple(spacing))
        acc[k].append(mesh_surface_area(v, t))
    spread = max(np.ptp(x) for x in acc)
    return np.array([np.mean(x) for x in acc]), float(spread)


def fit_weights(spacing, n_planes=3000, size=36, seed=20261204):
    rng = np.random.default_rng(seed)
    sp = np.array(spacing, float)
    cls, ncls = classes_for(sp)
    w0, spread = mc_patch_weights(sp, cls, ncls)
    grid = np.stack(np.indices((size, size, size)), -1) * sp           # voxel centres (z, y, x), physical
    A, y = [], []
    for _ in range(n_planes):
        n = rng.normal(size=3); n /= np.linalg.norm(n)
        centre = (size - 1) / 2 * sp + (rng.random(3) - 0.5) * sp       # random sub-voxel offset
        d = centre @ n
        mask = (grid @ n) < d
        c = codes(mask)[1:-1, 1:-1, 1:-1]                              # windows fully inside the grid
        # windows (corner i..i+1) inside: corner index 0..size-2; their Voronoi cells tile [0, size-1]*sp
        c = c[2:-2, 2:-2, 2:-2]                                        # stay away from the grid's outer faces
        lo = 2 * sp; hi = (size - 1 - 2) * sp                          # cells of windows 2..size-4
        A.append(histogram(c, cls, ncls)); y.append(plane_box_area(n, d, lo, hi))
    A, y = np.array(A), np.array(y)
    lam = 1e-4 * np.mean(np.diag(A.T @ A))
    w, *_ = np.linalg.lstsq(np.vstack([A, math.sqrt(lam) * np.eye(ncls)]), np.concatenate([y, math.sqrt(lam) * w0]), rcond=None)
    resid = 100 * (A @ w / y - 1); resid0 = 100 * (A @ w0 / y - 1)
    return cls, w, {"classes": ncls, "planes": n_planes, "mc_start_spread_within_class": spread,
                    "mc_start_plane_bias_pct": round(float(resid0.mean()), 3), "negative_weights": int((w < 0).sum()),
                    "plane_fit_bias_pct": round(float(resid.mean()), 3),
                    "plane_fit_sd_pct": round(float(resid.std()), 3), "plane_fit_max_abs_pct": round(float(np.abs(resid).max()), 3)}


def wlc_area(mask, cls, w):
    h = histogram(codes(mask), cls, len(w))
    return float(h @ w)


# ---------- the same cases and truths as area_options.py, imported unchanged ----------
def load_cases():
    import types
    src = (HERE / "area_options.py").read_text()
    head = src.split("\nrows = []")[0]                                 # definitions and cases only; no estimation, no writes
    mod = types.ModuleType("area_options_cases"); exec(compile(head, "area_options.py", "exec"), mod.__dict__)
    return mod.cases, mod


if __name__ == "__main__":
    cases, ao = load_cases()
    fits, rows = {}, []
    for name, m, sp, truth in cases:
        key = tuple(float(s) for s in sp)
        if key not in fits:
            fits[key] = fit_weights(key); print(f"fit {key}: {fits[key][2]}", flush=True)
        cls, w, info = fits[key]
        est = wlc_area(m, cls, w)
        ref = {"MC 0.5": ao.mc(m, sp), "MC σ1.0": ao.mc(m, sp, 1.0), "ITK": ao.itk(m, sp)}
        row = {"case": name, "truth_um2": truth, "WLC": round(100 * (est / truth - 1), 2),
               **{k: round(100 * (v / truth - 1), 2) for k, v in ref.items()}}
        rows.append(row)
        print(f"{name:52s} WLC {row['WLC']:+6.2f}%   MC0.5 {row['MC 0.5']:+6.2f}%   MCσ1 {row['MC σ1.0']:+6.2f}%   ITK {row['ITK']:+6.2f}%", flush=True)
    out = {"method": "weighted local configurations, weights derived here (least squares on random digitised planes)",
           "reference": "Lindblad J. Image Vis Comput 2005;23:111-122",
           "fits": {str(k): {**v[2], "weights": [round(float(x), 6) for x in v[1]]} for k, v in fits.items()},
           "rows": rows}
    OUT.write_text(json.dumps(out, indent=1, default=float))
    print("written", OUT)
