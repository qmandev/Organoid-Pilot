"""O4 preparation (b): three ways to store F5's missed detection (track C absent at time point 5) in OrganoidTracker's
native .aut, each saved and re-read. Truths fixed before running: R1 two tracks, the later starting 'unsure';
R2 one track through an inserted t5 position flagged interpolated=True (the flag must survive and must be the only
way to tell it from an observation); R3 two tracks whose ends name each other ('gap_partner'). Not a choice: the
researcher decides which representation the lab uses (README O4)."""
import json, sys, tempfile
from pathlib import Path
ROOT = Path.home() / "organoid-pilot"
sys.path.insert(0, str(ROOT / "upstream" / "OrganoidTracker"))
from organoid_tracker.core.experiment import Experiment
from organoid_tracker.core.position import Position
from organoid_tracker.core.resolution import ImageResolution
from organoid_tracker.imaging import io
from organoid_tracker.linking_analysis import linking_markers as lm
F5 = json.loads((ROOT / "fixtures/F5_lineage.json").read_text())
def P(v): return Position(v[0], v[1], v[2], time_point_number=v[3])
def base():
    e = Experiment(); e.images.set_resolution(ImageResolution(0.5, 0.5, 2.0, 1.0))
    for track in F5["positions"].values():
        for v in track: e.positions.add(P(v))
        for a, b in zip(track, track[1:]):
            if b[3] - a[3] == 1: e.links.add_link(P(a), P(b))
    for c in F5["division"]["children"]: e.links.add_link(P(F5["division"]["parent"]), P(c))
    return e
a, b = F5["gap"]["link"]
mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, F5["gap"]["absent_t"]]
cases = {}
e = base(); lm.set_track_start_marker(e.positions, P(b), lm.StartMarker.UNSURE); cases["R1_split"] = e
e = base(); e.positions.add(P(mid)); e.positions.set_position_data(P(mid), "interpolated", True)
e.links.add_link(P(a), P(mid)); e.links.add_link(P(mid), P(b)); cases["R2_interpolated"] = e
e = base(); lm.set_track_start_marker(e.positions, P(b), lm.StartMarker.UNSURE)
e.positions.set_position_data(P(a), "gap_partner", json.dumps(b)); e.positions.set_position_data(P(b), "gap_partner", json.dumps(a))
cases["R3_partner"] = e
out, d = {}, Path(tempfile.mkdtemp())
for name, e in cases.items():
    f = d / f"{name}.aut"; io.save_data_to_json(e, str(f)); r = io.load_data_file(str(f))
    tracks = len(list(r.links.find_all_tracks()))
    rec = {"tracks_after_reload": tracks,
           "connected_across_gap": any(True for _ in r.links.find_futures(P(a))),
           "start_marker_at_t6": str(lm.get_track_start_marker(r.positions, P(b))),
           "t5_present": P(mid) in r.positions,
           "t5_interpolated_flag": r.positions.get_position_data(P(mid), "interpolated") if P(mid) in r.positions else None,
           "observed_positions_flagged": sum(1 for p in r.positions if p != P(mid) and r.positions.get_position_data(p, "interpolated")),
           "gap_partner_t4": r.positions.get_position_data(P(a), "gap_partner"), "gap_partner_t6": r.positions.get_position_data(P(b), "gap_partner"),
           "aut_bytes": f.stat().st_size}
    out[name] = rec; print(name, rec)
(ROOT / "runs/O4-prep").mkdir(parents=True, exist_ok=True)
json.dump(out, open(ROOT / "runs/O4-prep/gap-representations.json", "w"), indent=1, default=str)
for name in cases: (ROOT / f"runs/O4-prep/{name}.aut").write_bytes((d / f"{name}.aut").read_bytes())
