"""organoid-local/v1 checks T1-T4: Tapenade at d5c0b3d (installed from the audited
source without its napari dependencies), on the fixtures. No weights: the StarDist
call is replaced by a stub, which is logged."""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
from scipy import ndimage

import tapenade
import tapenade.segmentation._segment as seg
from tapenade.preprocessing import change_array_pixelsize, crop_array_using_mask

ROOT = Path(__file__).resolve().parent.parent
F = ROOT / "fixtures"
T = json.loads((F / "MANIFEST.json").read_text())["truth"]
out = {"tool": "Tapenade", "commit": "d5c0b3da124857f0de2dc985fb153455da2814f3", "version": tapenade.__version__,
       "stubs": ["tapenade.segmentation._segment.segment_stardist replaced by a stub (no model, no weights)"],
       "deviations": ["installed with --no-deps; napari plugins and 3d-registration not installed"]}

# T1: label range through predict_stardist.
f3 = np.load(F / "F3_labels.npy")
seg.segment_stardist = lambda data, model_path: f3.astype(np.int32)
res = seg.predict_stardist(f3.astype(np.float32), "stub", input_voxelsize=(0.7, 0.7, 0.7))
ids = sorted(int(v) for v in np.unique(res) if v != 0)
out["T1"] = {"truth": T["F3"]["ids"], "returned_ids": ids, "returned_dtype": str(res.dtype),
             "outcome": "correct" if ids == T["F3"]["ids"] else "wrong"}

# T2: constant image through normalisation.
seen = {}


def recorder(data, model_path):
    seen["finite"] = bool(np.isfinite(data).all())
    seen["nan"] = int(np.isnan(data).sum())
    seen["inf"] = int(np.isinf(data).sum())
    return np.zeros(data.shape, np.int32)


seg.segment_stardist = recorder
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    try:
        seg.predict_stardist(np.load(F / "F7_constant.npy").astype(np.float32), "stub",
                             input_voxelsize=(0.7, 0.7, 0.7), normalize_input=True)
        refused = None
    except Exception as e:
        refused = repr(e)
out["T2"] = {"truth": "refusal, or a finite input to the predictor", "refused": refused,
             "predictor_input": seen, "warnings": sorted({str(x.message) for x in w}),
             "outcome": "refused" if refused else ("correct" if seen.get("finite") else "wrong")}

# T3: crop: is the origin returned?
f6 = np.load(F / "F6_landmarks.npy")
cropped = crop_array_using_mask(f6 > 0, f6)
out["T3"] = {"truth": "the crop origin is returned or carried",
             "returned_type": type(cropped).__name__, "returned_shape": list(cropped.shape),
             "origin_returned": not isinstance(cropped, np.ndarray),
             "outcome": "origin not provided (the function claims no physical output)"
             if isinstance(cropped, np.ndarray) else "correct"}

# T4: resampling to isotropic 0.5 um: are the landmarks where they were, physically?
sp = T["F6"]["spacing_zyx_um"]
org = T["F6"]["origin_zyx_um"]
iso = change_array_pixelsize(f6.astype(np.float32), input_pixelsize=tuple(sp), output_pixelsize=(0.5, 0.5, 0.5))
lab, n = ndimage.label(iso > 0)
cents = ndimage.center_of_mass(iso, lab, range(1, n + 1))
found = sorted([[org[i] + c[i] * 0.5 for i in range(3)] for c in cents])
want = sorted(T["F6"]["physical_zyx_um"])
errs = [[abs(f[i] - t[i]) for i in range(3)] for f, t in zip(found, want)] if n == 3 else None
ok = errs is not None and all(e <= 0.25 for row in errs for e in row)
out["T4"] = {"truth_physical_zyx_um": want, "found_physical_zyx_um": found, "components": int(n),
             "output_shape": list(iso.shape), "abs_error_um": errs, "tolerance_um": 0.25,
             "outcome": "correct" if ok else "wrong"}

(ROOT / "runs" / "tapenade.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
