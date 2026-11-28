"""organoid-local/v1 checks S1-S3: OME-Zarr conversion with ngff-zarr (the extension's
own requirement, >= 0.52.0), and SlicerOMEZarr's pure functions selectLevel and
unitScaleToMm at 0b7e1b9, imported with stub Slicer modules (logged). No Slicer."""
import importlib.metadata as md
import json
import sys
import types
from pathlib import Path
from tempfile import TemporaryDirectory

import ngff_zarr as nz
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
F = ROOT / "fixtures"
T = json.loads((F / "MANIFEST.json").read_text())["truth"]
out = {"tool": "SlicerOMEZarr + ngff-zarr", "commit": "0b7e1b943f13d78504ed58f17f5e4ba4c9f9c48d",
       "ngff_zarr": md.version("ngff-zarr"), "stubs": [], "deviations": []}


# S1: conversion round trips.
def roundtrip(arr, dims, scale, translation, units):
    img = nz.to_ngff_image(arr, dims=dims, scale=scale, translation=translation, axes_units=units)
    ms = nz.to_multiscales(img, scale_factors=[])
    with TemporaryDirectory() as d:
        p = str(Path(d) / "x.ome.zarr")
        nz.to_ngff_zarr(p, ms)
        back = nz.from_ngff_zarr(p)
        b = back.images[0]
        data = np.asarray(b.data)
        return {"values_equal": bool(np.array_equal(data, arr)), "dtype": str(data.dtype),
                "dims": list(b.dims), "scale": {k: float(v) for k, v in b.scale.items()},
                "translation": {k: float(v) for k, v in b.translation.items()},
                "units": {k: str(v) for k, v in (b.axes_units or {}).items()}}


s1 = {}
sp, org = T["F1"]["spacing_zyx_um"], T["F1"]["origin_zyx_um"]
want1 = {"dims": ["z", "y", "x"], "scale": dict(zip("zyx", sp)), "translation": dict(zip("zyx", org)),
         "units": {d: "micrometer" for d in "zyx"}}
s1["F1"] = roundtrip(np.load(F / "F1_cuboid.npy"), ["z", "y", "x"], want1["scale"], want1["translation"],
                     want1["units"])
want4 = {"dims": ["t", "z", "y", "x"],
         "scale": {"t": T["F4"]["time_scale_min"], **dict(zip("zyx", T["F4"]["spacing_zyx_um"]))},
         "translation": {"t": T["F4"]["time_translation_min"], **dict(zip("zyx", T["F4"]["origin_zyx_um"]))},
         "units": {"t": "minute", **{d: "micrometer" for d in "zyx"}}}
s1["F4"] = roundtrip(np.load(F / "F4_time_labels.npy"), want4["dims"], want4["scale"], want4["translation"],
                     want4["units"])
for k, w in (("F1", want1), ("F4", want4)):
    r = s1[k]
    r["outcome"] = "correct" if (r["values_equal"] and r["dims"] == w["dims"] and r["scale"] == w["scale"]
                                 and r["translation"] == w["translation"] and r["units"] == w["units"]) else "wrong"
out["S1"] = s1

# S2, S3: the extension's functions, imported with stubs for Slicer's modules.
class _Any(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (), {"__init__": lambda self, *a, **k: None})


for name in ("qt", "vtk", "ctk", "slicer", "slicer.packaging", "slicer.i18n", "slicer.ScriptedLoadableModule",
             "slicer.util"):
    sys.modules[name] = _Any(name)
sys.modules["slicer.i18n"].tr = lambda s: s
sys.modules["slicer.i18n"].translate = lambda ctx, s: s
out["stubs"].append("qt, vtk, ctk and slicer modules stubbed so OMEZarr.py imports; only selectLevel, volumeBytes, "
                    "spatialShape and unitScaleToMm are called")
sys.path.insert(0, str(ROOT / "upstream" / "SlicerOMEZarr" / "OMEZarr"))
import OMEZarr                                                                # noqa: E402

L = OMEZarr.OMEZarrLogic
lv0 = nz.to_ngff_image(np.zeros((16, 8, 8), np.uint8), dims=["z", "y", "x"])  # 1,024 bytes
lv1 = nz.to_ngff_image(np.zeros((8, 8, 8), np.uint8), dims=["z", "y", "x"])   # 512 bytes
ms = types.SimpleNamespace(images=[lv0, lv1])
sizes = [L.volumeBytes(lv0), L.volumeBytes(lv1)]
try:
    chosen = L.selectLevel(ms, 100)
    out["S2"] = {"level_bytes": sizes, "budget_bytes": 100, "returned_level": chosen,
                 "returned_level_bytes": sizes[chosen], "truth": "refuse: no level fits",
                 "outcome": "wrong"}
except Exception as e:                                                         # noqa: BLE001
    out["S2"] = {"level_bytes": sizes, "budget_bytes": 100, "error": repr(e), "outcome": "refused"}

import logging                                                                 # noqa: E402
records = []
logging.getLogger().addHandler(type("H", (logging.Handler,), {"emit": lambda self, r: records.append(r.getMessage())})())
img_um = nz.to_ngff_image(np.zeros((2, 2, 2), np.uint8), dims=["z", "y", "x"], axes_units={d: "micrometer" for d in "zyx"})
img_bad = nz.to_ngff_image(np.zeros((2, 2, 2), np.uint8), dims=["z", "y", "x"], axes_units={d: "parsec-ish" for d in "zyx"})
f_um = L.unitScaleToMm(img_um)
try:
    f_bad = L.unitScaleToMm(img_bad)
    bad = {"returned": f_bad, "warnings": records[:], "outcome": "wrong"}
except Exception as e:                                                         # noqa: BLE001
    bad = {"error": repr(e), "outcome": "refused"}
out["S3"] = {"micrometer": {"returned": f_um, "truth": 0.001,
                            "outcome": "correct" if all(abs(v - 0.001) < 1e-12 for v in f_um.values()) else "wrong"},
             "unknown_unit": {**bad, "truth": "refusal"}}
(ROOT / "runs" / "omezarr.json").write_text(json.dumps(out, indent=2, default=str))
print(json.dumps(out, indent=2, default=str))
