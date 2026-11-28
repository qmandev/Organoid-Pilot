"""Surface-area estimator options for the researcher (OrganoidProject.md §15.2, §14.5 item 2). Synthetic only.
Truth from geometry: sphere 4πr²; ellipsoid by numerical integration of its parametric surface; F1 cuboid 256 µm².
Estimators: MC on the binary mask at 0.5 (current draft); MC after Gaussian smoothing (sigma 0.5 and 1.0 voxel,
in voxel units per axis); ITK's perimeter (SimpleITK LabelShapeStatistics, Slicer's Segment Statistics estimator);
voxel-face count. Reported as % bias against truth; no option is chosen here."""
import json, math
import numpy as np, SimpleITK as sitk
from scipy import ndimage
from skimage.measure import marching_cubes, mesh_surface_area

def mc(mask, sp, sigma=None):
    f = mask.astype(np.float32)
    if sigma: f = ndimage.gaussian_filter(f, sigma)
    v, t, _, _ = marching_cubes(np.pad(f, 2), 0.5, spacing=sp)
    return mesh_surface_area(v, t)

def itk(mask, sp):
    im = sitk.GetImageFromArray(mask.astype(np.uint8)); im.SetSpacing(tuple(float(s) for s in sp[::-1]))
    f = sitk.LabelShapeStatisticsImageFilter(); f.SetComputePerimeter(True); f.Execute(im)
    return f.GetPerimeter(1)

def faces(mask, sp):
    m = np.pad(mask, 1).astype(np.int8); a = 0.0
    for ax in range(3):
        d = np.abs(np.diff(m, axis=ax)).sum()
        other = [sp[i] for i in range(3) if i != ax]; a += d * other[0] * other[1]
    return a

def ellipsoid_area(a, b, c, n=2000):
    th = (np.arange(n) + 0.5) * math.pi / n; ph = (np.arange(2 * n) + 0.5) * math.pi / n
    T, P = np.meshgrid(th, ph, indexing="ij")
    st, ct, sp_, cp = np.sin(T), np.cos(T), np.sin(P), np.cos(P)
    dA = np.sqrt((b * c * st**2 * cp)**2 + (a * c * st**2 * sp_)**2 + (a * b * st * ct)**2)
    return float(dA.sum() * (math.pi / n) * (math.pi / n))

def ellipsoid_mask(semi, sp, angle_deg, shape):
    z, y, x = np.indices(shape).astype(float)
    c = (np.array(shape) - 1) / 2
    Z, Y, X = (z - c[0]) * sp[0], (y - c[1]) * sp[1], (x - c[2]) * sp[2]
    t = math.radians(angle_deg); Xr = X * math.cos(t) + Y * math.sin(t); Yr = -X * math.sin(t) + Y * math.cos(t)
    return (Xr / semi[0])**2 + (Yr / semi[1])**2 + (Z / semi[2])**2 <= 1

cases = []
for r in (5, 8, 10, 15, 20):
    n = 2 * r + 7; g = np.indices((n, n, n)) - (n - 1) / 2
    cases.append((f"sphere r={r} vox, iso 1 µm", (g**2).sum(0) <= r * r, (1.0, 1.0, 1.0), 4 * math.pi * r * r))
for semi, sp, ang, shape in (((12, 6, 3), (0.25, 0.25, 0.25), 30, (30, 104, 104)),   # isotropic, nucleus-like size in voxels
                             ((12, 6, 3), (1.0, 0.5, 0.5), 30, (14, 60, 60)), ((12, 6, 3), (0.5, 0.25, 0.25), 30, (26, 120, 120)),
                             ((6, 6, 12), (2.0, 0.5, 0.5), 0, (20, 40, 40))):
    m = ellipsoid_mask((semi[0], semi[1], semi[2]), sp, ang, shape)
    cases.append((f"ellipsoid {semi} µm, spacing {sp}, {ang}°", m, sp, ellipsoid_area(*semi)))
f1 = np.zeros((10, 14, 20), bool); f1[2:8, 2:12, 2:18] = True
cases.append(("F1 cuboid 12×5×4 µm, spacing (2,0.5,0.25)", f1, (2.0, 0.5, 0.25), 256.0))

rows = []
for name, m, sp, truth in cases:
    est = {"MC 0.5": mc(m, sp), "MC σ0.5": mc(m, sp, 0.5), "MC σ1.0": mc(m, sp, 1.0), "ITK": itk(m, sp), "faces": faces(m, sp)}
    rows.append({"case": name, "truth_um2": truth, **{k: round(100 * (v / truth - 1), 2) for k, v in est.items()}})
    print(f"{name:52s} " + "  ".join(f"{k} {rows[-1][k]:+6.2f}%" for k in est))
json.dump(rows, open("/Users/ma_sports26/organoid-pilot/runs/area-options/area-options.json", "w"), indent=1, default=float)
