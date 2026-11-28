"""Grader for organoid-c5-windows/v2 (protocol/organoid-c5-windows-v2.md), written before the run.

Usage: grade_c5w2.py <unpacked results dir> <fixtures dir> <out.json>
Reads the app's own exported nuclei mask and nuclei-statistics table, enumerates the mask's nonzero IDs
independently (numpy), and grades C5r-1 to C5r-3 as the protocol words them. Detection against F10's truth is
recorded, never graded. Nothing in the run's outputs is changed.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import tifffile

res_dir, fix_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
man = json.loads((fix_dir / "F10_MANIFEST.json").read_text())
SP = man["spacing_zyx_um"]
VV = SP[0] * SP[1] * SP[2]
REL = 1e-9
run = json.loads(next(res_dir.rglob("c5w2-run.json")).read_text())
img = run["images"].get("F10_C1.tif") or next(iter(run["images"].values()), {})
g = {"protocol": "organoid-c5-windows/v2", "voxel_volume_um3_true": VV, "run_record": img}

# C5r-1: the pipeline completes and writes a nuclei mask and a per-object table.
masks = sorted(res_dir.rglob("F10_nuclei-mask.tif"))
tables = sorted(res_dir.rglob("F10_nuclei-statistics.csv"))
ok1 = "exception" not in img and len(masks) == 1 and len(tables) == 1
g["C5r-1"] = {"grade": "correct" if ok1 else ("crash" if "exception" in img else "wrong"),
              "masks": [str(p.relative_to(res_dir)) for p in masks],
              "tables": [str(p.relative_to(res_dir)) for p in tables]}

# C5r-2: the table against the app's own mask.
if ok1:
    m = tifffile.imread(masks[0])
    ids, counts = np.unique(m[m != 0], return_counts=True)
    t = pd.read_csv(tables[0])
    r2 = {"mask_shape": list(m.shape), "mask_dtype": str(m.dtype), "input_shape": man["shape_zyx"],
          "mask_ids": len(ids), "distinct_voxel_counts": int(len(set(counts.tolist()))), "table_rows": len(t)}
    if len(ids) < 2 or len(set(counts.tolist())) < 2:
        r2["grade"] = "inconclusive"
        r2["why"] = "fewer than two predicted instances of different voxel counts"
    else:
        tid = t["cell_Id"].to_numpy(dtype=float)
        whole = np.all(tid == np.rint(tid))
        tid_i = np.rint(tid).astype(np.int64)
        dup = sorted(int(x) for x in pd.Series(tid_i).value_counts().loc[lambda s: s > 1].index)
        missing = sorted(set(ids.tolist()) - set(tid_i.tolist()))
        extra = sorted(set(tid_i.tolist()) - set(ids.tolist()))
        cnt = dict(zip(ids.tolist(), counts.tolist()))
        per = []
        for _, row in t.iterrows():
            i = int(round(row["cell_Id"]))
            if i not in cnt:
                continue
            n = cnt[i]
            v_ok = float(row["volume"]) == float(n)
            want = n * VV
            um3 = float(row["volume_um3"])
            um3_ok = abs(um3 - want) <= REL * want
            per.append({"id": i, "mask_voxels": n, "table_volume": float(row["volume"]), "volume_ok": v_ok,
                        "table_volume_um3": um3, "want_um3": want, "factor": um3 / want if want else None,
                        "volume_um3_ok": um3_ok})
        ok2 = whole and not dup and not missing and not extra and all(p["volume_ok"] and p["volume_um3_ok"] for p in per)
        r2.update({"ids_whole_numbers": bool(whole), "duplicate_rows": dup, "missing_rows": missing,
                   "extra_rows": extra, "per_object": per, "grade": "correct" if ok2 else "wrong"})
        # Recorded: the driver's copy of the same dataframe agrees with the app's export.
        drv = sorted(res_dir.rglob("F10-app-table.csv"))
        if drv:
            d = pd.read_csv(drv[0])
            same = d[["cell_Id", "volume", "volume_um3"]].equals(t[["cell_Id", "volume", "volume_um3"]])
            r2["driver_table_same_as_export"] = bool(same)
    g["C5r-2"] = r2
else:
    g["C5r-2"] = {"grade": "not run", "why": "C5r-1 did not produce one mask and one table"}

# C5r-3: the voxel size the app applied (dz, dy, dx).
vs = img.get("voxel_size_app_dz_dy_dx")
if vs is None:
    g["C5r-3"] = {"grade": "not run"}
else:
    vsf = [float(v) for v in vs]
    g["C5r-3"] = {"applied_dz_dy_dx": vsf, "truth": SP,
                  "grade": "correct" if all(abs(a - b) <= REL * b for a, b in zip(vsf, SP)) else "wrong"}

# Recorded, not graded: detections against F10's truth (best IoU per predicted object).
if ok1:
    truth = np.load(fix_dir / "F10_truth_labels.npy")
    rec = []
    if m.shape == truth.shape:
        for i in ids.tolist():
            p = m == i
            tv, tc = np.unique(truth[p], return_counts=True)
            best, biou = 0, 0.0
            for v in tv[tv != 0].tolist():
                q = truth == v
                iou = float(np.logical_and(p, q).sum() / np.logical_or(p, q).sum())
                if iou > biou:
                    best, biou = v, iou
            rec.append({"pred": i, "truth": best, "iou": round(biou, 4)})
    g["recorded_detection"] = {"truth_objects": man["objects"], "predicted": len(ids),
                               "matched_iou_ge_0.5": sum(r["iou"] >= 0.5 for r in rec), "pairs": rec,
                               "note": "not graded: v2 tests the table against the app's own mask"}

out.write_text(json.dumps(g, indent=1, default=str))
print(json.dumps({k: g[k].get("grade") for k in ("C5r-1", "C5r-2", "C5r-3")}))
