"""Lineage from OrganoidTracker's native .aut files (OrganoidProject.md §12.3, §15.12-§15.13: the lineage gate).

What is read, and what is never taken from the file:
- **Version:** only "v2" is read. Any other version is refused, as is any content this reader does not model
  (connections, splines/data axes, link sets): refused, never silently dropped.
- **Space:** positions are pixels (x, y, z). They become micrometres through the caller's Calibration only. The
  file's `image_resolution` is compared with it and a difference is recorded, never used: OrganoidTracker's loader
  is known to write wrong y and frame-interval values (§15.12).
- **Time:** frame times come from the caller, as a TimeAxis or a list of minutes (irregular timestamps allowed).
  The file's `t_m` is never used: files saved without timings carry a default.
- **Offsets:** per-frame image offsets are not modelled yet; a file that has any is refused.
- **Lineage:** consecutive positions in a track are links; `coords_xyz_px_before` links a track's first position
  to its parent(s), so a position with two or more children is a division.
- **Missed detections** (§15.12; which representation the lab uses is the researcher's decision):
  - `interpolated` positions are kept, linked, and marked not observed. A measurement must skip them.
  - `gap_partner` names the position across a gap. Both ends must name each other, or the file is refused. The
    pair is reported as a gap link, never as an observed link.
  - a track that starts "unsure" with no partner is reported as an unlinked start: identity across the gap is
    not claimed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .calibration import Calibration, Refusal
from .timeseries import TimeAxis

KNOWN_KEYS = {"version", "positions", "tracks", "warning_limits", "image_resolution", "image_offsets",
              "image_channel_descriptions", "color", "timings", "name"}
UNMODELLED_KEYS = {"connections", "data_axes", "data_axes_meta", "links", "links_scratch", "links_baseline",
                   "beacons", "global_data", "family_scores", "position_data", "link_data"}


@dataclass(frozen=True)
class Node:
    id: int
    frame: int
    xyz_px: tuple[float, float, float]
    zyx_um: tuple[float, float, float]
    time_min: float
    observed: bool                       # False for an interpolated position
    meta: dict = field(default_factory=dict, compare=False, hash=False)


@dataclass
class Lineage:
    nodes: dict[int, Node]
    links: list[tuple[int, int]]         # parent -> child, observed track links and division links
    divisions: list[tuple[int, list[int]]]
    gaps: list[dict]                     # {"kind": interpolated | partner | unlinked-start, ...}
    source: dict                         # version, file resolution and any mismatch, notes

    def children(self, i: int) -> list[int]:
        return [b for a, b in self.links if a == i]

    def observed_series(self, start: int) -> list[Node]:
        """Follow a cell from `start` until it divides or ends; interpolated positions are left out."""
        out, i = [], start
        while True:
            n = self.nodes[i]
            if n.observed:
                out.append(n)
            ch = self.children(i)
            if len(ch) != 1:
                return out
            i = ch[0]


def _times(frames: int, time: TimeAxis | None, times_min: Sequence[float] | None) -> list[float]:
    if (time is None) == (times_min is None):
        raise Refusal("declare frame times: exactly one of a TimeAxis or a list of minutes; the file's are never used")
    if time is not None:
        return [time.minutes(i) for i in range(frames)]
    t = [float(x) for x in times_min]
    if len(t) < frames:
        raise Refusal(f"{len(t)} frame times declared for {frames} frames")
    if any(b <= a for a, b in zip(t, t[1:])):
        raise Refusal("frame times must increase")
    return t


def read_aut(path: str | Path, *, calibration: Calibration, time: TimeAxis | None = None,
             times_min: Sequence[float] | None = None) -> Lineage:
    data = json.loads(Path(path).read_text())
    return parse_aut(data, calibration=calibration, time=time, times_min=times_min)


def parse_aut(data: dict, *, calibration: Calibration, time: TimeAxis | None = None,
              times_min: Sequence[float] | None = None) -> Lineage:
    version = data.get("version", "v1")
    if version != "v2":
        raise Refusal(f".aut version {version!r} is not read (only v2)")
    unmodelled = sorted(k for k in data if k in UNMODELLED_KEYS and data[k])
    if unmodelled:
        raise Refusal(f".aut holds content this reader does not model: {unmodelled}")
    unknown = sorted(k for k in data if k not in KNOWN_KEYS | UNMODELLED_KEYS)
    if unknown:
        raise Refusal(f".aut has unknown keys: {unknown}")
    if data.get("image_offsets"):
        raise Refusal("the file has per-frame image offsets, which this reader does not model yet")

    positions = data.get("positions", [])
    frames = 1 + max((p["time_point"] for p in positions), default=-1)
    tmin = _times(frames, time, times_min)
    sz, sy, sx = calibration.spacing_zyx_um
    oz, oy, ox = calibration.origin_zyx_um

    nodes: dict[int, Node] = {}
    index: dict[tuple, int] = {}
    for p in positions:
        t = int(p["time_point"])
        meta = p.get("position_meta", {})
        for k, xyz in enumerate(p["coords_xyz_px"]):
            x, y, z = (float(v) for v in xyz)
            m = {key: vals[k] for key, vals in meta.items() if k < len(vals) and vals[k] is not None}
            interp = m.get("interpolated") is True
            i = len(nodes)
            nodes[i] = Node(i, t, (x, y, z), (oz + z * sz, oy + y * sy, ox + x * sx), tmin[t], not interp, m)
            index[(x, y, z, t)] = i

    def at(xyz, t) -> int:
        key = (float(xyz[0]), float(xyz[1]), float(xyz[2]), int(t))
        if key not in index:
            raise Refusal(f"a track names position {list(xyz)} at time point {t}, which is not in the file's positions")
        return index[key]

    links: list[tuple[int, int]] = []
    for tr in data.get("tracks", []):
        t0 = int(tr["time_point_start"])
        ids = [at(xyz, t0 + j) for j, xyz in enumerate(tr["coords_xyz_px"])]
        links += list(zip(ids, ids[1:]))
        for parent in tr.get("coords_xyz_px_before", []):
            links.append((at(parent, t0 - 1), ids[0]))
    links = sorted(set(links))

    kids: dict[int, list[int]] = {}
    for a, b in links:
        kids.setdefault(a, []).append(b)
    divisions = sorted((a, sorted(b)) for a, b in kids.items() if len(b) >= 2)

    gaps: list[dict] = []
    for n in nodes.values():
        if not n.observed:
            gaps.append({"kind": "interpolated", "node": n.id, "frame": n.frame})
    partners = {}
    for n in nodes.values():
        if "gap_partner" in n.meta:
            x, y, z, t = json.loads(n.meta["gap_partner"])
            partners[n.id] = at((x, y, z), t)
    for a, b in partners.items():
        if partners.get(b) != a:
            raise Refusal(f"gap_partner at node {a} names node {b}, which does not name it back")
        if nodes[a].frame < nodes[b].frame:
            gaps.append({"kind": "partner", "from": a, "to": b, "frames_missing": nodes[b].frame - nodes[a].frame - 1})
    for n in nodes.values():
        if n.meta.get("starting") == "unsure" and n.id not in partners:
            gaps.append({"kind": "unlinked-start", "node": n.id, "frame": n.frame})

    source = {"version": version, "file_image_resolution": data.get("image_resolution"),
              "notes": ["frame times and spacing from the caller; the file's resolution and t_m are not used"]}
    r = data.get("image_resolution")
    if r:
        file_zyx = (r.get("z_um"), r.get("y_um"), r.get("x_um"))
        if any(f is None or abs(f - c) > 1e-9 * max(abs(c), 1) for f, c in zip(file_zyx, calibration.spacing_zyx_um)):
            source["file_resolution_mismatch"] = {"file_zyx_um": list(file_zyx),
                                                  "declared_zyx_um": list(calibration.spacing_zyx_um)}
    return Lineage(nodes, links, divisions, gaps, source)
