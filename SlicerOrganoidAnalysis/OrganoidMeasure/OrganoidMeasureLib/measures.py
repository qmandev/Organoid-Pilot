"""Per-object voxel measurements, as OrganoidProject.md §14.2 drafts them.

DEFINITIONS_VERSION names that draft. It is not agreed with the researcher;
when the definitions are frozen, the version changes and this module follows.

Per ID, from the label map and its calibration (µm):
- voxels, voxel volume = voxels × voxel volume;
- marching-cubes surface area: scikit-image `marching_cubes` at level 0.5 on
  the object's binary mask, padded by one voxel, spacing applied, unsmoothed;
- sphericity Ψ = π^(1/3)·(6V)^(2/3)/A, V the voxel volume, A the
  marching-cubes area (one representation; a mesh pair is reported apart);
- principal moments of the object's voxel-centre coordinates in µm (spacing
  applied first), largest first: elongation √(λ1/λ2), flatness √(λ2/λ3),
  and principal diameters 2√(5λ) (exact for a solid ellipsoid), sorted and
  never named x, y or z;
- pieces: the number of 26-connected components (an ID in several pieces is
  one object, its pieces reported);
- touches_border: any voxel on the image's outer faces;
- centroid in µm, in the image's frame (origin added).
"""

from __future__ import annotations

import math

import numpy as np

from .calibration import Calibration, Refusal

DEFINITIONS_VERSION = "organoid-defs/draft-1 (OrganoidProject.md §14, not yet agreed with the researcher)"

COLUMNS = [
    "id", "voxels", "voxel_volume_um3", "mc_area_um2", "sphericity_voxel_mc",
    "principal_diameter_1_um", "principal_diameter_2_um", "principal_diameter_3_um",
    "elongation", "flatness", "pieces", "touches_border",
    "centroid_z_um", "centroid_y_um", "centroid_x_um",
]


def _bbox(mask: np.ndarray):
    idx = np.nonzero(mask)
    return tuple(slice(int(i.min()), int(i.max()) + 1) for i in idx)


def mc_area(mask: np.ndarray, spacing_zyx_um) -> float:
    """Marching-cubes area (µm²) of a binary mask, level 0.5, unsmoothed."""
    from skimage.measure import marching_cubes, mesh_surface_area

    padded = np.pad(mask.astype(np.float32), 1)
    verts, faces, _, _ = marching_cubes(padded, level=0.5, spacing=tuple(float(s) for s in spacing_zyx_um))
    return float(mesh_surface_area(verts, faces))


def principal(coords_um: np.ndarray):
    """Eigenvalues of the coordinate covariance, largest first (µm²)."""
    if len(coords_um) < 2:
        return np.zeros(3)
    c = coords_um - coords_um.mean(axis=0)
    cov = c.T @ c / len(c)
    return np.sort(np.linalg.eigvalsh(cov))[::-1]


def measure(labels: np.ndarray, cal: Calibration, ids=None) -> list[dict]:
    """One row per ID (0 is background), in ascending ID order."""
    from skimage.measure import label as components

    if labels.ndim != 3:
        raise Refusal(f"labels must be 3D (z, y, x); got shape {labels.shape}")
    sp = np.asarray(cal.spacing_zyx_um, dtype=float)
    org = np.asarray(cal.origin_zyx_um, dtype=float)
    voxel_um3 = float(np.prod(sp))
    present = np.unique(labels)
    present = present[present != 0]
    wanted = present if ids is None else np.asarray(sorted(ids))
    rows = []
    for i in wanted:
        i = int(i)
        mask_full = labels == i
        n = int(mask_full.sum())
        if n == 0:
            rows.append({"id": i, "voxels": 0, "refusal": "ID not present"})
            continue
        bb = _bbox(mask_full)
        mask = mask_full[bb]
        touches = any(s.start == 0 or s.stop == labels.shape[k] for k, s in enumerate(bb))
        idx = np.argwhere(mask) + np.array([s.start for s in bb])
        coords = idx * sp                              # voxel centres, µm, image-local
        lam = principal(coords)
        v = n * voxel_um3
        a = mc_area(mask, sp)
        sph = (math.pi ** (1 / 3)) * (6 * v) ** (2 / 3) / a if a > 0 else float("nan")
        elong = math.sqrt(lam[0] / lam[1]) if lam[1] > 0 else float("inf")
        flat = math.sqrt(lam[1] / lam[2]) if lam[2] > 0 else float("inf")
        diam = [2 * math.sqrt(5 * max(l, 0.0)) for l in lam]
        cen = coords.mean(axis=0) + org
        rows.append({
            "id": i, "voxels": n, "voxel_volume_um3": v, "mc_area_um2": a,
            "sphericity_voxel_mc": sph,
            "principal_diameter_1_um": diam[0], "principal_diameter_2_um": diam[1],
            "principal_diameter_3_um": diam[2],
            "elongation": elong, "flatness": flat,
            "pieces": int(components(mask, connectivity=3).max()),
            "touches_border": bool(touches),
            "centroid_z_um": float(cen[0]), "centroid_y_um": float(cen[1]), "centroid_x_um": float(cen[2]),
        })
    return rows
