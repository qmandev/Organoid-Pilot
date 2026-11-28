"""The lineage gate (OrganoidProject.md §12.3, §15.12-§15.13): native .aut files read into a lineage.
Synthetic only. Truths are F5's (fixtures/MANIFEST.json), written here as constants so the test needs no fixture
files: a division at time point 2 -> 3, and track C missing at time point 5, stored the three ways of §15.12.
Run: envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_lineage.py"""
import copy, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from OrganoidMeasureLib import Calibration, Refusal
from OrganoidMeasureLib.lineage import parse_aut, read_aut
from OrganoidMeasureLib.timeseries import TimeAxis

results = []
def check(n, ok, d=""): results.append((n, bool(ok), str(d)))
def refused(f, text=""):
    try: f(); return False
    except Refusal as e: return text in str(e)

# F5's truth: pixel size (z, y, x) = (2.0, 0.5, 0.5) µm; irregular times; A divides into B and C; C absent at t5.
CAL = Calibration((2.0, 0.5, 0.5))
TIMES = [0, 2, 7, 8, 15, 16, 30]
A = [[20, 5, 3], [21, 5, 3], [22, 5, 3]]
B = [[23, 4, 3], [24, 4, 3], [25, 4, 3], [26, 4, 3]]
C_before, C_after = [[23, 7, 3], [24, 8, 3]], [[26, 9, 3]]

def doc(kind):
    """A v2 .aut as OrganoidTracker 07a379a writes it (fields as in runs/O4-prep), for one gap representation."""
    pos = {t: [] for t in range(7)}
    meta = {t: {} for t in range(7)}
    for t, p in enumerate(A): pos[t].append(p)
    for j, p in enumerate(B): pos[3 + j].append(p)
    for j, p in enumerate(C_before): pos[3 + j].append(p)
    pos[6].append(C_after[0])
    c_track = list(C_before)
    if kind == "R2":                                   # an inserted, flagged position at t5
        pos[5].append([25, 8.5, 3]); meta[5]["interpolated"] = [None, True]
        c_track = C_before + [[25, 8.5, 3]] + C_after
    if kind in ("R1", "R3"):
        meta[6]["starting"] = [None, "unsure"]
    if kind == "R3":
        meta[4]["gap_partner"] = [None, "[26, 9, 3, 6]"]
        meta[6]["gap_partner"] = [None, "[24, 8, 3, 4]"]
    positions = [{"time_point": t, "coords_xyz_px": [[float(v) for v in p] for p in pos[t]],
                  **({"position_meta": meta[t]} if meta[t] else {})} for t in range(7)]
    tracks = [{"time_point_start": 0, "coords_xyz_px": A},
              {"time_point_start": 3, "coords_xyz_px": B, "coords_xyz_px_before": [A[-1]]},
              {"time_point_start": 3, "coords_xyz_px": c_track, "coords_xyz_px_before": [A[-1]]}]
    if kind in ("R1", "R3"):
        tracks.append({"time_point_start": 6, "coords_xyz_px": C_after})
    return {"version": "v2", "positions": positions, "tracks": tracks,
            "image_resolution": {"x_um": 0.5, "y_um": 0.5, "z_um": 2.0, "t_m": 1.0}, "image_offsets": [],
            "image_channel_descriptions": [], "color": [0, 0, 0], "warning_limits": {}}

def node_at(lin, xyz, t):
    return next(n for n in lin.nodes.values() if n.frame == t and n.xyz_px == tuple(float(v) for v in xyz))

# LN1-LN3: what is refused rather than guessed.
check("LN1 version v1 refused", refused(lambda: parse_aut({"version": "v1"}, calibration=CAL, times_min=TIMES), "v1"))
d = doc("R1"); d["connections"] = [{"a": 1}]
check("LN1 unmodelled content (connections) refused", refused(lambda: parse_aut(d, calibration=CAL, times_min=TIMES), "connections"))
d = doc("R1"); d["mystery"] = 1
check("LN1 unknown key refused", refused(lambda: parse_aut(d, calibration=CAL, times_min=TIMES), "mystery"))
d = doc("R1"); d["image_offsets"] = [{"x": 10, "y": 0, "z": 0, "time_point": 0}]
check("LN1 per-frame offsets refused (not modelled)", refused(lambda: parse_aut(d, calibration=CAL, times_min=TIMES), "offsets"))
check("LN2 no frame times: refused (the file's t_m is never used)", refused(lambda: parse_aut(doc("R1"), calibration=CAL), "frame times"))
check("LN2 too few times refused", refused(lambda: parse_aut(doc("R1"), calibration=CAL, times_min=TIMES[:5]), "5 frame times"))
check("LN2 non-increasing times refused", refused(lambda: parse_aut(doc("R1"), calibration=CAL, times_min=[0, 2, 2, 8, 15, 16, 30])))
d = doc("R1"); d["tracks"][0]["coords_xyz_px"][1] = [99, 99, 99]
check("LN3 a track naming an absent position refused", refused(lambda: parse_aut(d, calibration=CAL, times_min=TIMES), "not in the file"))

# LN4: space and time come from the caller.
lin = parse_aut(doc("R1"), calibration=CAL, times_min=TIMES)
n = node_at(lin, A[0], 0)
check("LN4 position in µm from the declared calibration", n.zyx_um == (6.0, 2.5, 10.0), n.zyx_um)
check("LN4 irregular times from the caller", [node_at(lin, B[j], 3 + j).time_min for j in range(4)] == [8, 15, 16, 30])
lin_ax = parse_aut(doc("R1"), calibration=CAL, time=TimeAxis(11, "min", 0, source="test"))
check("LN4 or a TimeAxis", node_at(lin_ax, B[0], 3).time_min == 33.0)
check("LN4 both time sources refused", refused(lambda: parse_aut(doc("R1"), calibration=CAL, times_min=TIMES, time=TimeAxis(11, "min", 0, source="t"))))
check("LN4 matching file resolution: no mismatch recorded", "file_resolution_mismatch" not in lin.source)
lin_y = parse_aut(doc("R1"), calibration=Calibration((2.0, 0.25, 0.5)), times_min=TIMES)
check("LN4 file resolution differing from the calibration: recorded, not used",
      lin_y.source.get("file_resolution_mismatch", {}).get("file_zyx_um") == [2.0, 0.5, 0.5]
      and node_at(lin_y, A[0], 0).zyx_um == (6.0, 1.25, 10.0))

# LN5: the division.
par = node_at(lin, A[2], 2)
kids = sorted(lin.nodes[k].xyz_px for k in dict(lin.divisions).get(par.id, []))
check("LN5 one division, A at t2 -> B and C at t3", len(lin.divisions) == 1 and kids == [(23.0, 4.0, 3.0), (23.0, 7.0, 3.0)], lin.divisions)

# LN6-LN8: the three representations of C's gap.
check("LN6 R1: an unlinked start at t6, identity not claimed",
      [g["kind"] for g in lin.gaps] == ["unlinked-start"] and lin.nodes[lin.gaps[0]["node"]].frame == 6
      and not any(b == lin.gaps[0]["node"] for _, b in lin.links))
l2 = parse_aut(doc("R2"), calibration=CAL, times_min=TIMES)
c0 = node_at(l2, C_before[0], 3)
series = [x.frame for x in l2.observed_series(c0.id)]
check("LN7 R2: the t5 position is linked but not observed", [g["kind"] for g in l2.gaps] == ["interpolated"]
      and not node_at(l2, [25, 8.5, 3], 5).observed)
check("LN7 R2: C's observed series skips t5", series == [3, 4, 6], series)
l3 = parse_aut(doc("R3"), calibration=CAL, times_min=TIMES)
g3 = [g for g in l3.gaps if g["kind"] == "partner"]
check("LN8 R3: one partner gap t4 -> t6, one frame missing, and no unlinked start",
      len(g3) == 1 and l3.nodes[g3[0]["from"]].frame == 4 and l3.nodes[g3[0]["to"]].frame == 6
      and g3[0]["frames_missing"] == 1 and not [g for g in l3.gaps if g["kind"] == "unlinked-start"], l3.gaps)
check("LN8 R3: the partner pair is not an observed link", (g3[0]["from"], g3[0]["to"]) not in l3.links)
d = doc("R3"); d["positions"][6]["position_meta"]["gap_partner"] = [None, "[24, 4, 3, 4]"]
check("LN8 one-sided partner refused", refused(lambda: parse_aut(d, calibration=CAL, times_min=TIMES), "does not name it back"))

# LN9: the files OrganoidTracker itself saved in §15.12, when present (they are run outputs, not in Git).
o4 = Path(__file__).resolve().parents[3] / "runs" / "O4-prep"
if (o4 / "R1_split.aut").exists():
    for name, kind in (("R1_split", "unlinked-start"), ("R2_interpolated", "interpolated"), ("R3_partner", "partner")):
        lx = read_aut(o4 / f"{name}.aut", calibration=CAL, times_min=TIMES)
        check(f"LN9 OrganoidTracker's own {name}.aut: gap read as {kind}, one division",
              [g["kind"] for g in lx.gaps] == [kind] and len(lx.divisions) == 1, lx.gaps)
else:
    check("LN9 OrganoidTracker's own files: not present here (skipped)", True)

for name, ok, detail in results:
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{detail}]"))
print(f"{sum(ok for _, ok, _ in results)} of {len(results)} pass")
sys.exit(0 if all(ok for _, ok, _ in results) else 1)
