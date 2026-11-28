"""The results table and its sidecar (OrganoidProject.md §14.4).

Every result records the input files' hashes and the label decoding, the
calibration source, the representation, the algorithm and pinned versions,
border contact, and any refusal with its reason.
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

from .measures import COLUMNS, DEFINITIONS_VERSION
from .mesh import MESH_COLUMNS

TOOL = "OrganoidMeasure 0.1.0 (SlicerOrganoidAnalysis, provisional name; OrganoidProject.md §12.4 Phase 1)"


def sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def versions() -> dict:
    out = {"python": platform.python_version(), "platform": platform.platform()}
    for mod in ("numpy", "scipy", "skimage", "tifffile"):
        try:
            out[mod] = __import__(mod).__version__
        except Exception as e:  # recorded, not hidden
            out[mod] = f"unavailable: {type(e).__name__}"
    try:
        import slicer  # noqa: F401
        out["slicer"] = slicer.app.applicationVersion + " r" + slicer.app.revision
    except Exception:
        out["slicer"] = "not running in Slicer"
    return out


def sidecar(*, inputs: dict, decoding: str, calibration: dict, rows: list[dict],
            refusal: str | None = None, extra: dict | None = None) -> dict:
    return {
        "tool": TOOL,
        "definitions": DEFINITIONS_VERSION,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": inputs,                         # role -> {"path", "sha256"}
        "label_decoding": decoding,
        "calibration": calibration,
        "representation": "voxel (label map); surface by marching cubes at level 0.5, unsmoothed",
        "algorithm": {
            "voxel_volume": "voxels × voxel volume",
            "surface": "skimage.measure.marching_cubes(level=0.5, spacing) on the padded binary mask; mesh_surface_area",
            "sphericity": "pi^(1/3)·(6V)^(2/3)/A, V voxel volume, A marching-cubes area",
            "moments": "eigenvalues of the voxel-centre covariance in µm, largest first; diameters 2·sqrt(5λ)",
            "pieces": "skimage.measure.label, connectivity 3 (26-neighbourhood)",
            "border": "any voxel on the image's outer faces",
        },
        "versions": versions(),
        "units": {"length": "µm", "area": "µm²", "volume": "µm³"},
        "objects": len([r for r in rows if r.get("voxels")]),
        "border_objects": [r["id"] for r in rows if r.get("touches_border")],
        "refusal": refusal,
        **({"extra": extra} if extra else {}),
    }


def _table(path: Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns + ["note", "refusal"], extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write(rows: list[dict], meta: dict, csv_path: str | Path, mesh_rows: list[dict] | None = None) -> tuple[Path, Path]:
    """Write the table (and a `-meshes.csv` if given) and `<name>.sidecar.json`."""
    csv_path = Path(csv_path)
    _table(csv_path, COLUMNS, rows)
    meta = dict(meta)
    meta["outputs"] = {"table": {"path": csv_path.name, "sha256": sha256(csv_path)}}
    if mesh_rows is not None:
        mpath = csv_path.with_name(csv_path.stem + "-meshes.csv")
        _table(mpath, MESH_COLUMNS, mesh_rows)
        meta["outputs"]["mesh_table"] = {"path": mpath.name, "sha256": sha256(mpath)}
    side = csv_path.with_suffix(".sidecar.json")
    side.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return csv_path, side
