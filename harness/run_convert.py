"""Protocol organoid-convert/v1 (protocol/organoid-convert-v1.md): Tile 1 TIFFs to OME-Zarr with
ngff-zarr, read back and compared. Stores are kept in data/zenodo-7544194/omezarr/ for later use."""
import json
import shutil
import time
from pathlib import Path

import ngff_zarr as nz
import importlib.metadata as md
import numpy as np
import tifffile
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
X = ROOT / "data" / "zenodo-7544194" / "extracted" / "unseen-data"
OUTD = ROOT / "data" / "zenodo-7544194" / "omezarr"
OUTD.mkdir(exist_ok=True)
t0 = time.time()
res = {"protocol": "organoid-convert/v1", "ngff_zarr": md.version("ngff-zarr"), "tile": 1}

with tifffile.TiffFile(X / "images" / "Tile_1_t45.tif") as t:
    tg, ij = t.pages[0].tags, t.imagej_metadata
    xr, yr = tg["XResolution"].value, tg["YResolution"].value
    sp = {"z": float(ij["spacing"]), "y": yr[1] / yr[0], "x": xr[1] / xr[0]}
    img = t.series[0].asarray()                                    # Z C Y X
img_czyx = np.ascontiguousarray(np.moveaxis(img, 1, 0))
units = {d: "micrometer" for d in "zyx"}
res["calibration_um"] = sp


def write_read(arr, dims, name):
    p = OUTD / name
    if p.exists():
        shutil.rmtree(p)
    scale = {d: sp[d] for d in "zyx"}
    if "c" in dims:
        scale["c"] = 1.0
    image = nz.to_ngff_image(arr, dims=dims, scale=scale, translation={d: 0.0 for d in dims},
                             axes_units=units, name=name)
    nz.to_ngff_zarr(str(p), nz.to_multiscales(image, scale_factors=[]))
    b = nz.from_ngff_zarr(str(p)).images[0]
    size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    meta = next((f for f in (p / "zarr.json", p / ".zattrs") if f.exists()), None)
    ver = None
    if meta:
        j = json.loads(meta.read_text())
        ver = (j.get("attributes", {}).get("ome", {}) or {}).get("version") or \
              (j.get("multiscales") or [{}])[0].get("version")
    return np.asarray(b.data), b, size, ver


def geom_ok(b, dims):
    s_ok = all(abs(float(b.scale[d]) - sp[d]) <= 1e-12 * sp[d] for d in "zyx")
    t_ok = all(float(b.translation.get(d, 0.0)) == 0.0 for d in dims)
    u_ok = all(str((b.axes_units or {}).get(d)) == "micrometer" for d in "zyx")
    return s_ok, t_ok, u_ok, {d: float(b.scale[d]) for d in b.scale}, {d: float(v) for d, v in b.translation.items()}


# V1: image.
back, b, size, ver = write_read(img_czyx, ["c", "z", "y", "x"], "Tile_1_t45_image.ome.zarr")
s_ok, t_ok, u_ok, sc, tr = geom_ok(b, ["c", "z", "y", "x"])
v1 = {"values_identical": bool(np.array_equal(back, img_czyx)), "dims": list(b.dims), "dtype": str(back.dtype),
      "scale": sc, "translation": tr, "units": {k: str(v) for k, v in (b.axes_units or {}).items()},
      "store_bytes": size, "ngff_version": ver}
v1["pass"] = bool(v1["values_identical"] and v1["dims"] == ["c", "z", "y", "x"] and s_ok and t_ok and u_ok
                  and v1["dtype"] == "uint8")
res["V1"] = v1
spatial = img_czyx.shape[1:]
del img, back

calib = json.loads((ROOT / "runs" / "calib.json").read_text())["K2_K3"]
res["V2"], res["V3"] = {}, {}
for kind in ("dna", "membrane"):
    m = tifffile.imread(X / "mosaics" / f"Tile_1_t45_{kind}-mosaic.tif").astype(np.uint32)
    lab = (m[..., 0] << 16) | (m[..., 1] << 8) | m[..., 2]
    del m
    ids, counts = np.unique(lab[lab > 0], return_counts=True)
    back, b, size, ver = write_read(lab, ["z", "y", "x"], f"Tile_1_t45_{kind}_labels.ome.zarr")
    s_ok, t_ok, u_ok, sc, tr = geom_ok(b, ["z", "y", "x"])
    ids2, counts2 = np.unique(back[back > 0], return_counts=True)
    pieces = {int(i): int(ndimage.label(lab == i, structure=np.ones((3, 3, 3)))[1]) for i in ids}
    v2 = {"values_identical": bool(np.array_equal(back, lab)), "shape_equals_image": list(back.shape) == list(spatial),
          "ids": ids.tolist(), "id_count": int(len(ids)), "voxels_per_id_unchanged":
          bool(np.array_equal(ids, ids2) and np.array_equal(counts, counts2)),
          "scale": sc, "translation": tr, "store_bytes": size, "ngff_version": ver,
          "recorded_pieces_per_id": pieces, "recorded_mesh_tracks_in_bmf": calib[f"Tile_1_{kind}"]["meshes"]}
    v2["pass"] = bool(v2["values_identical"] and v2["shape_equals_image"] and v2["voxels_per_id_unchanged"]
                      and s_ok and t_ok and u_ok)
    res["V2"][kind] = v2
    # V3: centroids from the TIFF calibration vs from the read-back metadata.
    c_idx = np.array(ndimage.center_of_mass(lab > 0, lab, ids))
    c_tiff = c_idx * np.array([sp["z"], sp["y"], sp["x"]])
    c_idx2 = np.array(ndimage.center_of_mass(back > 0, back, ids2))
    c_zarr = c_idx2 * np.array([float(b.scale[d]) for d in "zyx"]) + np.array([float(b.translation.get(d, 0)) for d in "zyx"])
    rel = float(np.max(np.abs(c_zarr - c_tiff)) / np.max(np.abs(c_tiff)))
    res["V3"][kind] = {"max_rel_diff": rel, "pass": rel <= 1e-9,
                       "first_centroid_um": c_tiff[0].round(4).tolist()}
    del lab, back

res["elapsed_s"] = round(time.time() - t0, 1)
res["outcome"] = "pass" if res["V1"]["pass"] and all(v["pass"] for v in res["V2"].values()) and \
    all(v["pass"] for v in res["V3"].values()) else "fail"
(ROOT / "runs" / "convert.json").write_text(json.dumps(res, indent=2))
print(json.dumps(res, indent=2))
