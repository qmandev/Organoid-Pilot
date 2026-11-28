"""organoid-local/v1 checks O2-O3: OrganoidTracker at 07a379a, on fixture F5, through
native .aut and through the TrackMate XML writer and reader."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "upstream" / "OrganoidTracker"))
import numpy as np                                                         # noqa: E402
from organoid_tracker.core import TimePoint                                # noqa: E402
from organoid_tracker.core.experiment import Experiment                    # noqa: E402
from organoid_tracker.core.position import Position                        # noqa: E402
from organoid_tracker.core.resolution import ImageResolution, ImageTimings  # noqa: E402
from organoid_tracker.imaging import io, trackmate_io                      # noqa: E402

F5 = json.loads((ROOT / "fixtures" / "F5_lineage.json").read_text())
pz, py, px = F5["pixel_size_zyx_um"]
P = lambda v: Position(v[0], v[1], v[2], time_point_number=v[3])             # noqa: E731
key = lambda p: (round(p.x, 6), round(p.y, 6), round(p.z, 6), p.time_point_number())  # noqa: E731

exp = Experiment()
exp.images.set_resolution(ImageResolution(px, py, pz, 1))
exp.images.set_timings(ImageTimings(0, np.array(F5["times_min"], dtype=float)))
exp.images.offsets.update_offset(F5["offset_x_px"], 0, 0, 0, len(F5["times_min"]) - 1)
edges = []
for track in F5["positions"].values():
    for v in track:
        exp.positions.add(P(v))
    for a, b in zip(track, track[1:]):
        edges.append((a, b))
for child in F5["division"]["children"]:
    edges.append((F5["division"]["parent"], child))
refusals = []
kept = []
for a, b in edges:
    try:
        exp.links.add_link(P(a), P(b))
        kept.append((a, b))
    except ValueError as ex:                      # an explicit refusal, recorded; the edge is left out
        refusals.append({"edge": [a, b], "error": str(ex)})
edges = kept
md = F5["link_metadata"]
exp.links.set_link_data(P(md["from"]), P(md["to"]), md["key"], md["value"])

truth_pos = sorted(tuple(v) for t in F5["positions"].values() for v in t)
truth_edges = sorted(tuple(sorted([tuple(a), tuple(b)])) for a, b in edges)


def inspect(e):
    pos = sorted(key(p) for p in e.positions)
    lk = sorted(tuple(sorted([key(a), key(b)])) for a, b in e.links.find_all_links())
    parent = P(F5["division"]["parent"])
    kids = sorted(key(p) for p in e.links.find_futures(parent)) if parent in e.positions else None
    times = [e.images.timings().get_time_m_since_start(TimePoint(t)) for t in range(len(F5["times_min"]))]
    off = e.images.offsets.of_time_point(TimePoint(0)).x
    try:
        meta = e.links.get_link_data(P(md["from"]), P(md["to"]), md["key"])
    except Exception as ex:                                                 # noqa: BLE001
        meta = f"error: {ex!r}"
    invented = sorted(set(pos) - set(truth_pos))
    missing = sorted(set(truth_pos) - set(pos))
    return {"positions_equal": pos == [tuple(map(float, v[:3])) + (v[3],) for v in truth_pos],
            "invented_positions": invented, "missing_positions": missing,
            "edges_equal": lk == [tuple(sorted([tuple(map(float, a[:3])) + (a[3],), tuple(map(float, b[:3])) + (b[3],)]))
                                  for a, b in [(list(x), list(y)) for x, y in truth_edges]],
            "edge_count": len(lk), "truth_edge_count": len(truth_edges),
            "division_children": kids, "times_min": times, "offset_x_px": off, "link_metadata": meta}


out = {"tool": "OrganoidTracker", "commit": "07a379a1c485f717548a906d2141b97e03fde3c1", "stubs": [],
       "deviations": ["keras and torch (declared dependencies) not installed; the I/O code under test doesn't import them"]}
want = {"times_min": [float(t) for t in F5["times_min"]], "offset_x_px": F5["offset_x_px"], "link_metadata": md["value"]}
with TemporaryDirectory() as d:
    io.save_data_to_json(exp, str(Path(d) / "f5.aut"))
    nat = inspect(io.load_data_file(str(Path(d) / "f5.aut")))
    trackmate_io.save_tracking_data(exp, str(Path(d) / "f5.xml"))
    tm = inspect(trackmate_io.load_data_file(str(Path(d) / "f5.xml"), 0, len(F5["times_min"]) - 1))


def grade(r):
    losses = []
    if not r["positions_equal"]:
        losses.append("positions")
    if r["invented_positions"]:
        losses.append(f"{len(r['invented_positions'])} invented position(s)")
    if not r["edges_equal"]:
        losses.append("edges")
    if r["times_min"] != want["times_min"]:
        losses.append("timestamps")
    if r["offset_x_px"] != want["offset_x_px"]:
        losses.append("image offset")
    if r["link_metadata"] != want["link_metadata"]:
        losses.append("link metadata")
    return losses


out["O2_native_aut"] = {**nat, "losses": grade(nat), "outcome": "correct" if not grade(nat) else "wrong"}
out["O3_trackmate"] = {**tm, "losses": grade(tm), "outcome": "correct" if not grade(tm) else "wrong"}
out["gap_link_refused_at_creation"] = refusals
out["note"] = "graded on F5 without the refused gap edge; the gap itself is graded 'refused'"
out["truth"] = {**want, "edge_count": len(truth_edges), "positions": len(truth_pos)}
(ROOT / "runs" / "tracker.json").write_text(json.dumps(out, indent=2, default=str))
print(json.dumps(out, indent=2, default=str))
