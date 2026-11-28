"""DM3D meshes: into the image's physical frame, measured, and matched to labels.

OrganoidProject.md §10.6, §13.6 and §14.2.
- **Frame.** A `.bmf` file holds DM3D's normalised coordinates and no
  calibration (§13, D1). With the image's voxel size and shape, DM3D's own
  convention (MeshImageStack.java 381cb8a, lines 180–197, 287–290) gives
  physical µm: phys = (norm + ext / (2·S))·S, ext = voxel size × voxel count
  per axis (x, y, z), S = max(ext). Then index = phys / voxel size, as in
  §13.6's K2, so a voxel centre at index i sits at i × voxel size.
- **Measures.** Mesh volume by signed tetrahedra from the origin, area as the
  sum of triangle areas, both unsmoothed. Only for a closed mesh (every edge
  in exactly two triangles); otherwise refused for that mesh, not estimated.
- **Matching.** A mesh is matched to the label ID holding most of its vertices
  (each vertex rounded to its voxel), and the share of votes is reported.
  Mesh and voxel measures are reported side by side, never mixed (§14.2).
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import numpy as np

from .calibration import Calibration, Refusal

MESH_COLUMNS = [
    "track", "track_name", "frame", "label_id", "label_vote_share", "closed",
    "mesh_volume_um3", "mesh_area_um2", "sphericity_mesh",
    "voxel_volume_um3", "mesh_over_voxel_volume", "mc_area_um2", "mesh_over_mc_area",
    "vertices_inside_image",
]


def to_physical(norm_xyz: np.ndarray, cal: Calibration, shape_zyx) -> np.ndarray:
    """DM3D normalised (x, y, z) → physical (z, y, x) µm in the image's frame."""
    px = np.array([cal.spacing_zyx_um[2], cal.spacing_zyx_um[1], cal.spacing_zyx_um[0]])
    n = np.array([shape_zyx[2], shape_zyx[1], shape_zyx[0]], float)
    ext = px * n
    s = ext.max()
    phys_xyz = (np.asarray(norm_xyz, float) + 0.5 * ext / s) * s
    return phys_xyz[:, ::-1] + np.asarray(cal.origin_zyx_um)


def closed(tri: np.ndarray) -> bool:
    edges = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return bool(len(counts)) and bool(np.all(counts == 2))


def volume_area(v: np.ndarray, tri: np.ndarray) -> tuple[float, float]:
    a, b, c = v[tri[:, 0]], v[tri[:, 1]], v[tri[:, 2]]
    vol = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
    area = float(0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1).sum())
    return vol, area


def load_bmf(path: str | Path):
    """[(track index, name, frame, vertices (n, 3) normalised xyz, triangles (m, 3))]."""
    import binarymeshformat as bmf

    out = []
    for k, tr in enumerate(bmf.loadMeshTracks(str(path))):
        for frame, m in sorted(tr.meshes.items()):
            v = np.asarray(m.positions, float).reshape(-1, 3)
            t = np.asarray(m.triangles, np.int64).reshape(-1, 3)
            out.append((k, tr.name, int(frame), v, t))
    return out


def measure_meshes(bmf_path, cal: Calibration, labels: np.ndarray, voxel_rows: list[dict]) -> list[dict]:
    """One row per mesh, matched to a label ID, with voxel measures alongside."""
    by_id = {r["id"]: r for r in voxel_rows}
    sp = np.asarray(cal.spacing_zyx_um)
    org = np.asarray(cal.origin_zyx_um)
    rows = []
    for k, name, frame, vn, tri in load_bmf(bmf_path):
        v = to_physical(vn, cal, labels.shape)
        idx = np.rint((v - org) / sp).astype(int)
        inside = np.all((idx >= 0) & (idx < np.array(labels.shape)), axis=1)
        votes = Counter(int(x) for x in labels[tuple(idx[inside].T)] if x != 0)
        lab, share = (votes.most_common(1)[0][0], votes.most_common(1)[0][1] / max(len(v), 1)) if votes else (None, 0.0)
        row = {"track": k, "track_name": name, "frame": frame, "label_id": lab,
               "label_vote_share": share, "vertices_inside_image": float(inside.mean())}
        if not closed(tri):
            row.update(closed=False, refusal="mesh not closed: volume and area not measured")
            rows.append(row)
            continue
        vol, area = volume_area(v, tri)
        if vol < 0:                                   # inward-facing triangles: same solid
            vol = -vol
            row["note"] = "triangles wound inward; |volume| reported"
        sph = (math.pi ** (1 / 3)) * (6 * vol) ** (2 / 3) / area if area > 0 else float("nan")
        row.update(closed=True, mesh_volume_um3=vol, mesh_area_um2=area, sphericity_mesh=sph)
        vr = by_id.get(lab)
        if vr and vr.get("voxels"):
            row.update(voxel_volume_um3=vr["voxel_volume_um3"], mc_area_um2=vr["mc_area_um2"],
                       mesh_over_voxel_volume=vol / vr["voxel_volume_um3"],
                       mesh_over_mc_area=area / vr["mc_area_um2"])
        rows.append(row)
    return rows
