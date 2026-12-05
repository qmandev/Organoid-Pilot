"""Does the published z step (2.00 µm) fit Zenodo 4419984's mPO hyperstacks? (OrganoidProject.md §15.20 open check;
protocol organoid-zstep-4419984/v1.)

Two measures per file and time point, from the nuclear signal (Rosa26-nTnG):
  containment  - does the organoid's foreground reach the first or last z slice (stack cut tightly in z)?
  r            - nucleus extent along z against x/y, from the 3D autocorrelation of the high-passed signal:
                 half-max widths along each axis, z converted with the CANDIDATE step (2.00 µm), x and y with
                 1.02 µm; r = width_z / mean(width_x, width_y). Over many nuclei in all orientations around an
                 organoid, r is ~1 or higher (axial blur widens z) if the step is right, and lower if the true
                 step is larger than the candidate.

Modes:
  synthetic  - organoid shells of ellipsoidal nuclei in random orientations, blurred with an anisotropic PSF and
               sampled at known z steps; gives r for each (true step, axial blur), to set the decision bands.
  real FILE  - r and containment for one hyperstack at chosen time points.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import ndimage

XY = 1.02          # µm, published lateral pixel size
Z_CANDIDATE = 2.00  # µm, published z step under test


def autocorr_widths(vol):
    """Half-max widths (in voxels) of the normalised 3D autocorrelation along z, y, x (linear interpolation)."""
    v = vol - vol.mean()
    shape = [2 * s for s in v.shape]
    F = np.fft.rfftn(v, shape)
    ac = np.fft.irfftn(F * np.conj(F), shape)
    ac = np.fft.fftshift(ac)
    c = tuple(s // 2 for s in shape)
    ac = ac / ac[c]
    widths = []
    for ax in range(3):
        idx = list(c); prof = []
        for k in range(0, shape[ax] // 2):
            idx[ax] = c[ax] + k; prof.append(ac[tuple(idx)])
        prof = np.array(prof)
        below = np.where(prof < 0.5)[0]
        if len(below) == 0: widths.append(float("nan")); continue
        k = below[0]; f0, f1 = prof[k - 1], prof[k]
        widths.append(2 * ((k - 1) + (f0 - 0.5) / (f0 - f1)))
    return widths


def highpass(vol, sp_zyx, sigma_um=8.0):
    v = vol.astype(np.float64)
    bg = ndimage.gaussian_filter(v, [sigma_um / s for s in sp_zyx])
    return v - bg


def r_value(vol, z_um=Z_CANDIDATE, xy_um=XY):
    hp = highpass(vol, (z_um, xy_um, xy_um))
    wz, wy, wx = autocorr_widths(hp)
    return {"w_z_um": wz * z_um, "w_y_um": wy * xy_um, "w_x_um": wx * xy_um,
            "r": (wz * z_um) / (0.5 * (wy + wx) * xy_um)}


def containment(vol):
    """Foreground (Otsu on the volume) in the first and last z slices, as fractions of the busiest slice's."""
    from skimage.filters import threshold_otsu
    v = ndimage.gaussian_filter(vol.astype(np.float64), 1.0)
    fg = v > threshold_otsu(v)
    per = fg.reshape(fg.shape[0], -1).sum(1).astype(float)
    m = per.max() if per.max() > 0 else 1.0
    return {"first_slice_frac": per[0] / m, "last_slice_frac": per[-1] / m, "slices": int(fg.shape[0])}


# ---------- synthetic ----------
def synthetic_organoid(rng, fine=0.51, radius=55.0, n_nuclei=160, semi=(3.5, 3.5, 6.0)):
    """Fine isotropic volume of a hollow organoid: ellipsoidal nuclei on a sphere, long axis radial (epithelium)
    with random tilt."""
    L = int(2 * (radius + 20) / fine)
    vol = np.zeros((L, L, L), np.float32)
    zz, yy, xx = np.indices((L, L, L), dtype=np.float32) * fine - (L * fine) / 2
    for _ in range(n_nuclei):
        u = rng.normal(size=3); u /= np.linalg.norm(u)
        c = u * radius
        a = u + 0.4 * rng.normal(size=3); a /= np.linalg.norm(a)          # long axis ~ radial, tilted
        b = np.cross(a, rng.normal(size=3)); b /= np.linalg.norm(b); d = np.cross(a, b)
        lo = np.floor((c - 8 + (L * fine) / 2) / fine).astype(int).clip(0, L - 1)
        hi = np.ceil((c + 8 + (L * fine) / 2) / fine).astype(int).clip(0, L - 1)
        sl = tuple(slice(lo[i], hi[i] + 1) for i in range(3))
        P = np.stack([zz[sl] - c[0], yy[sl] - c[1], xx[sl] - c[2]], -1)
        q = (P @ b / semi[0]) ** 2 + (P @ d / semi[1]) ** 2 + (P @ a / semi[2]) ** 2
        vol[sl][q <= 1] = 1.0 + 0.2 * rng.random()
    return vol, fine


def sample(vol, fine, z_step, xy, sigma_xy, sigma_z, rng, noise=0.05):
    v = ndimage.gaussian_filter(vol, [sigma_z / fine, sigma_xy / fine, sigma_xy / fine])
    zi = np.arange(0, vol.shape[0] * fine, z_step) / fine
    yi = np.arange(0, vol.shape[1] * fine, xy) / fine
    out = ndimage.map_coordinates(v, np.meshgrid(zi, yi, yi, indexing="ij"), order=1)
    return out + noise * rng.normal(size=out.shape)


def run_synthetic(seeds=(1, 2, 3)):
    rows = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        vol, fine = synthetic_organoid(rng)
        for z_true in (2.0, 3.0, 4.0):
            for sigma_z in (0.8, 1.5, 2.5):            # axial blur (light-sheet thickness), bracketing the unknown
                s = sample(vol, fine, z_true, XY, 0.4, sigma_z, rng)
                rv = r_value(s)                         # analysed AS IF the step were the candidate 2.00 µm
                rows.append({"seed": seed, "z_true": z_true, "sigma_z": sigma_z, **{k: round(v, 3) for k, v in rv.items()}})
                print(rows[-1], flush=True)
    return rows


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "synthetic":
        rows = run_synthetic()
        Path(sys.argv[2]).write_text(json.dumps(rows, indent=1))
    elif mode == "real":
        import tifffile
        f = Path(sys.argv[2]); out = Path(sys.argv[3])
        with tifffile.TiffFile(f) as t:
            ij = t.imagej_metadata; arr = t.asarray()
        frames, slices = int(ij.get("frames", 1)), int(ij.get("slices", 1))
        channel_rule = "single channel"
        if arr.shape[-1] in (3, 4) and arr.size == frames * slices * arr.shape[-3] * arr.shape[-2] * arr.shape[-1]:
            # RGB(A) samples (deviation 1, recorded before any result was read): identical channels -> use one;
            # otherwise the channel with the largest variance. Only which channel is read is decided here.
            arr = arr.reshape(frames, slices, arr.shape[-3], arr.shape[-2], arr.shape[-1])[..., :3]
            if all(np.array_equal(arr[..., 0], arr[..., k]) for k in (1, 2)):
                arr, channel_rule = arr[..., 0], "RGB, channels identical: channel 0"
            else:
                k = int(np.argmax([arr[..., i].astype(np.float64).std() for i in range(3)]))
                arr, channel_rule = arr[..., k], f"RGB, channels differ: largest-variance channel {k}"
        else:
            arr = arr.reshape(frames, slices, *arr.shape[-2:]) if arr.ndim != 4 else arr
        picks = sorted({0, frames // 2, frames - 1})
        res = {"file": f.name, "shape_tzyx": list(arr.shape), "channel_rule": channel_rule, "time_points": picks, "per_time": []}
        for ti in picks:
            v = arr[ti].astype(np.float64)
            res["per_time"].append({"t": ti, **{k: round(x, 3) for k, x in r_value(v).items()},
                                    **{k: (round(x, 3) if isinstance(x, float) else x) for k, x in containment(v).items()}})
        out.write_text(json.dumps(res, indent=1)); print(json.dumps(res))
