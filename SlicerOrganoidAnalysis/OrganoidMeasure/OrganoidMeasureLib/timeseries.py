"""Time series: the time axis declared, label identity checked, growth reported in physical time.

OrganoidProject.md §12.3-§12.4 Phase 5: growth curves only after the temporal gates pass.
- **Time axis.** A frame interval and its unit, the numbering base of frame names (Zenodo 7544194's "t45" is
  frame index 44: 1-based, §15.10) and an optional start time are declared by the caller. None is ever assumed:
  the files seen so far carry no interval (§15.10) or a wrong one (§15.12).
- **Identity gate.** Equal IDs at consecutive measured frames are claimed to be one object. The claim is checked:
  the object must overlap itself (IoU over the two masks, in voxels) and must not move further than a declared
  limit (µm, centroid to centroid). A failure is reported per ID and blocks that ID's growth series.
- **Gaps.** A frame where an ID is absent is a gap: recorded, never interpolated (§12.2, O2).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .calibration import Calibration, Refusal
from .measures import measure

TIME_UNITS_TO_MIN = {"s": 1 / 60, "sec": 1 / 60, "second": 1 / 60, "seconds": 1 / 60,
                     "min": 1.0, "minute": 1.0, "minutes": 1.0, "h": 60.0, "hour": 60.0, "hours": 60.0}


@dataclass(frozen=True)
class TimeAxis:
    interval: float
    unit: str
    numbering_base: int          # 0 or 1: the number a file or frame name gives the first frame
    start_min: float = 0.0
    source: str = ""             # where the interval came from (a paper, the authors, metadata checked by hand)

    def __post_init__(self):
        if self.unit not in TIME_UNITS_TO_MIN:
            raise Refusal(f"unknown time unit {self.unit!r}")
        if not (self.interval > 0 and np.isfinite(self.interval)):
            raise Refusal(f"frame interval must be positive and finite, got {self.interval!r}")
        if self.numbering_base not in (0, 1):
            raise Refusal("numbering base must be declared as 0 or 1")
        if not self.source:
            raise Refusal("the frame interval's source must be stated; it is never taken from defaults")

    def index_of(self, frame_name_number: int) -> int:
        """Array index of a frame named by its number (e.g. t45 → 44 when 1-based)."""
        return frame_name_number - self.numbering_base

    def minutes(self, index: int) -> float:
        return self.start_min + index * self.interval * TIME_UNITS_TO_MIN[self.unit]


@dataclass
class IdentityCheck:
    id: int
    from_index: int
    to_index: int
    iou: float
    displacement_um: float
    passed: bool
    reason: str = ""
    across_gap: bool = False


@dataclass
class GrowthSeries:
    id: int
    times_min: list = field(default_factory=list)
    voxel_volume_um3: list = field(default_factory=list)
    gaps_at_index: list = field(default_factory=list)
    blocked: str = ""            # why no series is reported, if blocked


def _centroid_um(mask: np.ndarray, cal: Calibration) -> np.ndarray:
    return np.argwhere(mask).mean(axis=0) * np.asarray(cal.spacing_zyx_um) + np.asarray(cal.origin_zyx_um)


def identity_checks(frames: dict[int, np.ndarray], cal: Calibration, *, min_iou: float,
                    max_displacement_um: float) -> list[IdentityCheck]:
    """For each ID, compare it between its consecutive appearances (frame indices). A comparison that spans
    frames where the ID was absent is marked across_gap; it is checked the same way, never assumed."""
    idx = sorted(frames)
    shapes = {frames[k].shape for k in idx}
    if len(shapes) > 1:
        raise Refusal(f"frames have different grids: {sorted(shapes)}")
    present: dict[int, list[int]] = {}
    for k in idx:
        for v in np.unique(frames[k]):
            if v:
                present.setdefault(int(v), []).append(k)
    out = []
    for i in sorted(present):
        for a, b in zip(present[i], present[i][1:]):
            ma, mb = frames[a] == i, frames[b] == i
            iou = float(np.logical_and(ma, mb).sum() / np.logical_or(ma, mb).sum())
            disp = float(np.linalg.norm(_centroid_um(ma, cal) - _centroid_um(mb, cal)))
            bad = []
            if iou < min_iou:
                bad.append(f"IoU {iou:.3f} < {min_iou}")
            if disp > max_displacement_um:
                bad.append(f"moved {disp:.2f} µm > {max_displacement_um}")
            gap = idx.index(b) - idx.index(a) > 1
            out.append(IdentityCheck(i, a, b, iou, disp, not bad, "; ".join(bad), across_gap=gap))
    return out


def growth(frames: dict[int, np.ndarray], cal: Calibration, time: TimeAxis, *, min_iou: float,
           max_displacement_um: float) -> tuple[list[GrowthSeries], list[IdentityCheck]]:
    """Per-ID voxel volume over physical time, after the identity gate. Gaps are recorded, not filled."""
    checks = identity_checks(frames, cal, min_iou=min_iou, max_displacement_um=max_displacement_um)
    failed = {c.id: c for c in checks if not c.passed}
    idx = sorted(frames)
    vols: dict[int, dict[int, float]] = {}
    for k in idx:
        for r in measure(frames[k], cal):
            if r.get("voxels"):
                vols.setdefault(r["id"], {})[k] = r["voxel_volume_um3"]
    series = []
    for i in sorted(vols):
        s = GrowthSeries(i)
        if i in failed:
            c = failed[i]
            s.blocked = f"identity not shown between frames {c.from_index} and {c.to_index}: {c.reason}"
        else:
            present = sorted(vols[i])
            s.gaps_at_index = [k for k in idx if present[0] < k < present[-1] and k not in vols[i]]
            s.times_min = [time.minutes(k) for k in present]
            s.voxel_volume_um3 = [vols[i][k] for k in present]
        series.append(s)
    return series, checks
