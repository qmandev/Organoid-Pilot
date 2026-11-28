"""organoid-local/v1 checks D1-D2: DM3D's coordinate convention at 381cb8a
(MeshImageStack: SCALE = largest physical extent, offsets = 0.5 * extent / SCALE,
normalized = physical / SCALE - offsets), with the .bmf format through the pinned
binarymeshformat reader/writer. No Java: DM3D's own formula is re-implemented here
from the pinned source and its lines cited."""
import importlib.metadata as md
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import binarymeshformat as bmf
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
F9 = json.loads((ROOT / "fixtures" / "F9_mesh.json").read_text())
truth = np.array(F9["vertices_physical_xyz_um"])
out = {"tool": "DM3D (convention) + binarymeshformat", "dm3d_commit": "381cb8a896c7f222d5aa899beeb0ac0648b2e08e",
       "formula_source": "src/main/java/deformablemesh/MeshImageStack.java lines 180-197 and 287-290",
       "binarymeshformat": md.version("binarymeshformat"), "stubs": [],
       "deviations": ["the Java application is not run; the formula is re-implemented from the pinned source"]}


def frame(px, size):
    ext = np.array(px) * np.array(size)              # dim3d: physical extent per axis (x, y, z)
    scale = ext.max()                                # SCALE
    return scale, 0.5 * ext / scale                  # offsets


def to_norm(phys, px, size):
    s, o = frame(px, size)
    return phys / s - o


def to_phys(norm, px, size):
    s, o = frame(px, size)
    return (norm + o) * s


px, size = F9["pixel_size_xyz_um"], F9["image_size_xyz"]
norm = to_norm(truth, px, size)
with TemporaryDirectory() as d:
    tr = bmf.Track("F9")
    tr.addMesh(0, bmf.Mesh(norm.ravel().tolist(), [], np.array(F9["triangles"]).ravel().tolist()))
    p = Path(d) / "f9.bmf"
    bmf.saveMeshTracks([tr], str(p))
    raw = p.read_bytes()
    back = bmf.loadMeshTracks(str(p))
mesh = back[0].meshes[0]
norm_back = np.array(mesh.positions).reshape(-1, 3)
phys_back = to_phys(norm_back, px, size)
rel = float(np.max(np.abs(phys_back - truth)) / np.max(np.abs(truth)))
out["D1"] = {"truth_vertices_um": truth.tolist(), "recovered_vertices_um": phys_back.tolist(),
             "max_rel_error": rel, "tolerance": 1e-6, "triangles_equal": list(mesh.triangles) == np.array(F9["triangles"]).ravel().tolist(),
             "bmf_bytes": len(raw), "bmf_holds_calibration": False,
             "note": "the .bmf holds only positions, connections and triangles: the image's pixel size and size must come from elsewhere",
             "outcome": "correct" if rel <= 1e-6 and list(mesh.triangles) == np.array(F9["triangles"]).ravel().tolist() else "wrong"}

# D2: the same normalised mesh on a 2x-binned image.
binned_size = [size[0] // 2, size[1] // 2, size[2] // 2]
a = to_phys(norm_back, [2 * v for v in px], binned_size)      # pixel size doubled: correct calibration
b = to_phys(norm_back, px, binned_size)                       # pixel size kept: wrong calibration
ratio = (truth / np.where(b == 0, np.nan, b))
out["D2"] = {"a_pixel_size_doubled_max_abs_error_um": float(np.max(np.abs(a - truth))),
             "b_pixel_size_kept_ratio_truth_over_recovered": sorted({round(float(r), 9) for r in ratio.ravel() if np.isfinite(r)}),
             "outcome": "correct" if np.allclose(a, truth, rtol=1e-9) and np.allclose(truth, 2 * b, rtol=1e-9) else "wrong",
             "meaning": "(a) identical; (b) every coordinate off by exactly 2: the gate in OrganoidProject.md 11.4 is needed"}
(ROOT / "runs" / "dm3d.json").write_text(json.dumps(out, indent=2))
print(json.dumps({k: (v if k not in ("D1",) else {kk: vv for kk, vv in v.items() if "vertices" not in kk}) for k, v in out.items()}, indent=2))
