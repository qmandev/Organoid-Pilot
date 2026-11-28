"""TIFF axes and DPI calibration (OrganoidProject.md §15.11): found on Zenodo 4419984's hyperstacks.
Run: envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_tiff_axes.py"""
import sys, tempfile
from pathlib import Path
import numpy as np, tifffile
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from OrganoidMeasureLib import Refusal, measure_tiffs, read_tiff_calibration, read_tiff_zyx
results = []
def check(n, ok, d=""): results.append((n, bool(ok), str(d)))
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    # A time-lapse: 3 frames of 4 slices, object at a different place in each frame, microns.
    t = np.zeros((3, 4, 10, 12), np.uint16)
    for k in range(3): t[k, 1:3, 2:5, 2 + 3 * k:5 + 3 * k] = 7
    tifffile.imwrite(d / "tl.tif", t, imagej=True, resolution=(1 / 0.5, 1 / 0.5),
                     metadata={"axes": "TZYX", "spacing": 2.0, "unit": "micron", "frames": 3, "slices": 4})
    try:
        read_tiff_zyx(d / "tl.tif"); check("AX1 time-lapse without a time point: refused", False, "accepted")
    except Refusal as e: check("AX1 time-lapse without a time point: refused", "time point" in str(e), e)
    z = read_tiff_zyx(d / "tl.tif", time_index=2)
    check("AX2 time index 2 is frame 2, not slice 2", z.shape == (4, 10, 12) and z[1, 2, 8] == 7 and z[1, 2, 2] == 0, z.shape)
    # T=3, Z=4 must never be read as Z=3, C=4 (the old shape heuristic would have).
    meta = measure_tiffs(d / "tl.tif", d / "tl.tif", "integer", d / "o.csv", time_index=1)
    check("AX3 measure at a chosen time point", meta["refusal"] is None and meta["objects"] == 1, meta["refusal"])
    # DPI-style calibration: refused with the real reason.
    tifffile.imwrite(d / "dpi.tif", t[0], imagej=True, resolution=(300, 300), metadata={"spacing": 1 / 300, "unit": "inch"})
    try:
        read_tiff_calibration(d / "dpi.tif"); check("AX4 300 px/inch DPI default: refused", False, "accepted")
    except Refusal as e: check("AX4 300 px/inch DPI default: refused", "DPI" in str(e), e)
    # ZCYX ImageJ image (as Zenodo 7544194's tiles): channel 0 by axis.
    zc = np.zeros((4, 2, 10, 12), np.uint8); zc[:, 1] = 9
    tifffile.imwrite(d / "zc.tif", zc, imagej=True, resolution=(2, 2), metadata={"axes": "ZCYX", "spacing": 2.0, "unit": "micron"})
    check("AX5 ZCYX: channel 0 selected by axis", read_tiff_zyx(d / "zc.tif").max() == 0 and read_tiff_zyx(d / "zc.tif", channel=1).max() == 9, "")
w = max(len(n) for n, _, _ in results)
for n, ok, dd in results: print(f"{'PASS' if ok else 'FAIL'}  {n:<{w}}  {dd}")
fails = [n for n, ok, _ in results if not ok]
print(f"\n{len(results) - len(fails)} of {len(results)} pass"); sys.exit(1 if fails else 0)
