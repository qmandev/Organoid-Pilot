"""Phase 5 temporal gates (OrganoidProject.md §15.13). Synthetic only; truths fixed here, from geometry.
Run: envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_timeseries.py"""
import json, math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from OrganoidMeasureLib import Calibration, Refusal
from OrganoidMeasureLib.timeseries import TimeAxis, growth, identity_checks
results = []
def check(n, ok, d=""): results.append((n, bool(ok), str(d)))
def refused(f):
    try: f(); return False
    except Refusal: return True

# TS1-TS2: the time axis is declared, never defaulted.
check("TS1 no stated source: refused", refused(lambda: TimeAxis(10, "min", 1)))
check("TS1 unknown unit: refused", refused(lambda: TimeAxis(10, "fortnight", 1, source="x")))
check("TS1 zero interval: refused", refused(lambda: TimeAxis(0, "min", 1, source="x")))
check("TS1 base 2: refused", refused(lambda: TimeAxis(10, "min", 2, source="x")))
t = TimeAxis(10, "min", 1, source="test")
check("TS2 1-based 't45' is index 44 at 440 min", t.index_of(45) == 44 and t.minutes(44) == 440.0, (t.index_of(45), t.minutes(44)))
check("TS2 seconds convert", TimeAxis(90, "s", 0, source="test").minutes(2) == 3.0)

cal = Calibration((1.0, 1.0, 1.0))
shape = (40, 40, 80)
g = np.indices(shape).astype(float)
def ball(c, r, v, into):
    into[((g[0] - c[0]) ** 2 + (g[1] - c[1]) ** 2 + (g[2] - c[2]) ** 2) <= r * r] = v

# TS3 growth with a gap: ID 5 grows r = 6, 7, 8, 9 voxels at frames 0-3; ID 6 is present at 0, 1, 3 (gap at 2).
frames = {k: np.zeros(shape, np.uint16) for k in range(4)}
for k, r in enumerate((6, 7, 8, 9)): ball((20, 20, 20), r, 5, frames[k])
for k in (0, 1, 3): ball((20, 20, 60), 6, 6, frames[k])
series, checks = growth(frames, cal, TimeAxis(5, "min", 0, source="test"), min_iou=0.3, max_displacement_um=3.0)
s5 = next(s for s in series if s.id == 5); s6 = next(s for s in series if s.id == 6)
want = [4 / 3 * math.pi * r ** 3 for r in (6, 7, 8, 9)]
check("TS3 ID 5: four points at 0, 5, 10, 15 min", s5.times_min == [0, 5, 10, 15] and not s5.blocked, s5.times_min)
check("TS3 ID 5 volumes within 5 % of 4/3πr³", all(abs(v - w) / w < 0.05 for v, w in zip(s5.voxel_volume_um3, want)),
      [round(v) for v in s5.voxel_volume_um3])
check("TS3 ID 6: gap at index 2 recorded, not filled", s6.gaps_at_index == [2] and len(s6.times_min) == 3, (s6.gaps_at_index, s6.times_min))
gapc = [c for c in checks if c.id == 6 and c.across_gap]
check("TS3 ID 6: identity across the gap checked, and passed (did not move)", len(gapc) == 1 and gapc[0].passed, gapc)

# TS4 swap: IDs 7 and 8 exchange places between frames 1 and 2 -> identity fails, growth blocked for both.
fr = {k: np.zeros(shape, np.uint16) for k in range(3)}
for k in range(3):
    a, b = (7, 8) if k < 2 else (8, 7)
    ball((20, 20, 15), 5, a, fr[k]); ball((20, 20, 65), 5, b, fr[k])
series, checks = growth(fr, cal, TimeAxis(5, "min", 0, source="test"), min_iou=0.3, max_displacement_um=3.0)
blk = {s.id: s.blocked for s in series}
check("TS4 swapped IDs: growth blocked for both, with the reason", all(blk[i] and "moved" in blk[i] for i in (7, 8)), blk)

# TS5 a fast-moving object (no overlap) at the same ID: blocked even though it is the "same" ID.
fr = {0: np.zeros(shape, np.uint16), 1: np.zeros(shape, np.uint16)}
ball((20, 20, 20), 5, 9, fr[0]); ball((20, 20, 40), 5, 9, fr[1])
series, _ = growth(fr, cal, TimeAxis(5, "min", 0, source="test"), min_iou=0.3, max_displacement_um=3.0)
check("TS5 same ID, no overlap, 20 µm away: blocked", series[0].blocked and "IoU" in series[0].blocked, series[0].blocked)

# TS6 F4 fixture: IDs per time [[1], [], [2, 3]], times 10, 15, 20 min (scale 5, translation 10).
T = json.loads((Path.home() / "organoid-pilot/fixtures/MANIFEST.json").read_text())["truth"]["F4"]
f4 = np.load(Path.home() / "organoid-pilot/fixtures/F4_time_labels.npy")
cal4 = Calibration(tuple(T["spacing_zyx_um"]), tuple(T["origin_zyx_um"]))
ax4 = TimeAxis(T["time_scale_min"], "min", 0, start_min=T["time_translation_min"], source="F4 manifest")
series, checks = growth({k: f4[k] for k in range(f4.shape[0])}, cal4, ax4, min_iou=0.3, max_displacement_um=3.0)
got = {s.id: s.times_min for s in series}
check("TS6 F4: ID 1 at 10 min only; IDs 2, 3 at 20 min only; no identity claims", got == {1: [10.0], 2: [20.0], 3: [20.0]} and checks == [], got)

w = max(len(n) for n, _, _ in results)
for n, ok, d in results: print(f"{'PASS' if ok else 'FAIL'}  {n:<{w}}  {d if not ok else ''}")
fails = [n for n, ok, _ in results if not ok]
print(f"\n{len(results) - len(fails)} of {len(results)} pass"); sys.exit(1 if fails else 0)
