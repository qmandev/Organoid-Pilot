"""Reading a 3D NRRD volume and its calibration, refusing when the grid or the unit is not known.

Handles attached-header NRRD (`.nrrd`, magic NRRD0001-NRRD0005) with raw or gzip encoding, one scalar per voxel,
three axes. Voxel size comes from `space directions` (a positive, axis-aligned diagonal; an oblique or permuted
grid is refused) or, without a `space`, from `spacings`. The unit comes from `space units` when the file records
one; otherwise only from the caller (`unit`), and the calibration source says it was given by the user. A file
whose recorded unit contradicts the caller's is refused. A unit is never assumed: Slicer writes NRRD in
millimetres by convention, microscopy exports often in micrometres, and the header alone cannot tell them apart.

Not handled, and refused: detached headers (`data file`), other encodings (ascii, hex, bzip2), vector or list
axes, more or fewer than three axes, and a time axis.

Arrays are (z, y, x).
"""

from __future__ import annotations

import gzip
import re
from pathlib import Path

import numpy as np

from .calibration import Calibration, Refusal, _positive, unit_to_um

TYPES = {
    "signed char": "i1", "int8": "i1", "int8_t": "i1",
    "uchar": "u1", "unsigned char": "u1", "uint8": "u1", "uint8_t": "u1",
    "short": "i2", "short int": "i2", "signed short": "i2", "signed short int": "i2", "int16": "i2", "int16_t": "i2",
    "ushort": "u2", "unsigned short": "u2", "unsigned short int": "u2", "uint16": "u2", "uint16_t": "u2",
    "int": "i4", "signed int": "i4", "int32": "i4", "int32_t": "i4",
    "uint": "u4", "unsigned int": "u4", "uint32": "u4", "uint32_t": "u4",
    "longlong": "i8", "long long": "i8", "int64": "i8", "int64_t": "i8",
    "ulonglong": "u8", "unsigned long long": "u8", "uint64": "u8", "uint64_t": "u8",
    "float": "f4", "double": "f8",
}
_SPATIAL_KINDS = {"domain", "space"}


def _header(raw: bytes, name: str) -> tuple[dict, int]:
    if not re.match(rb"NRRD000[1-5]\n", raw[:9]):
        raise Refusal(f"{name}: not an NRRD file with an attached header")
    end = raw.find(b"\n\n")
    if end < 0:
        raise Refusal(f"{name}: header has no end (blank line)")
    h = {}
    for line in raw[:end].decode("latin-1").splitlines()[1:]:
        if line.startswith("#"):
            continue
        k, sep, v = line.partition(": ")
        if not sep:
            if ":=" in line:                         # key/value pairs, kept for the record only
                continue
            raise Refusal(f"{name}: header line {line!r} not understood")
        h[k.strip().lower()] = v.strip()
    return h, end + 2


def _vectors(s: str, name: str) -> list[list[float] | None]:
    out = []
    for tok in re.findall(r"\([^)]*\)|none", s):
        out.append(None if tok == "none" else [float(v) for v in tok.strip("()").split(",")])
    if not out:
        raise Refusal(f"{name}: space directions {s!r} not understood")
    return out


def read_nrrd(path: str | Path, unit: str | None = None) -> tuple[np.ndarray, Calibration, dict]:
    """(array (z, y, x), calibration, header fields). `unit` is the caller's unit when the file records none."""
    path = Path(path)
    raw = path.read_bytes()
    name = path.name
    h, start = _header(raw, name)
    if "data file" in h or "datafile" in h:
        raise Refusal(f"{name}: a detached-data NRRD is not handled; save it with the data attached")
    if h.get("dimension") != "3":
        raise Refusal(f"{name}: dimension {h.get('dimension')!r}; a 3D scalar volume (z, y, x) is expected")
    kinds = h.get("kinds", "domain domain domain").split()
    if len(kinds) != 3 or any(k.lower() not in _SPATIAL_KINDS for k in kinds):
        raise Refusal(f"{name}: kinds {h.get('kinds')!r}; three spatial axes are expected")
    t = h.get("type", "").lower()
    if t not in TYPES:
        raise Refusal(f"{name}: type {h.get('type')!r} not handled")
    enc = h.get("encoding", "").lower()
    if enc not in ("raw", "gzip", "gz"):
        raise Refusal(f"{name}: encoding {h.get('encoding')!r} not handled (raw or gzip only)")
    dt = np.dtype(TYPES[t])
    if dt.itemsize > 1:
        endian = h.get("endian", "").lower()
        if endian not in ("little", "big"):
            raise Refusal(f"{name}: endian {h.get('endian')!r} not recorded")
        dt = dt.newbyteorder("<" if endian == "little" else ">")
    sizes = [int(v) for v in h.get("sizes", "").split()]
    if len(sizes) != 3:
        raise Refusal(f"{name}: sizes {h.get('sizes')!r}")
    data = raw[start:]
    if enc in ("gzip", "gz"):
        data = gzip.decompress(data)
    n = sizes[0] * sizes[1] * sizes[2]
    if len(data) != n * dt.itemsize:
        raise Refusal(f"{name}: {len(data)} data bytes for {sizes} {t} ({n * dt.itemsize} expected)")
    arr = np.frombuffer(data, dt).reshape(sizes[::-1]).astype(dt.newbyteorder("="))

    # Voxel size, per file axis (x, y, z), in the file's unit.
    if "space directions" in h:
        vec = _vectors(h["space directions"], name)
        if len(vec) != 3 or any(v is None or len(v) != 3 for v in vec):
            raise Refusal(f"{name}: space directions {h['space directions']!r}; three 3-vectors expected")
        for i, v in enumerate(vec):
            off = [abs(c) for j, c in enumerate(v) if j != i]
            if any(off):
                raise Refusal(f"{name}: axis {i} direction {v} is oblique or permuted; only an axis-aligned grid "
                              "is handled")
            if v[i] <= 0:
                raise Refusal(f"{name}: axis {i} direction {v} is not positive; a flipped axis is not handled")
        size_xyz = [_positive(f"axis {i} spacing", vec[i][i]) for i in range(3)]
        origin_xyz = [0.0, 0.0, 0.0]
        if "space origin" in h:
            o = _vectors(h["space origin"], name)
            if len(o) != 1 or o[0] is None or len(o[0]) != 3:
                raise Refusal(f"{name}: space origin {h['space origin']!r}")
            origin_xyz = o[0]
        units = h.get("space units")
    elif "spacings" in h:
        size_xyz = [_positive(f"axis {i} spacing", v) for i, v in enumerate(h["spacings"].split())]
        if len(size_xyz) != 3:
            raise Refusal(f"{name}: spacings {h['spacings']!r}")
        origin_xyz = [0.0, 0.0, 0.0]
        units = h.get("units")
    else:
        raise Refusal(f"{name}: neither space directions nor spacings; voxel size unknown")

    recorded = None
    if units:
        us = re.findall(r'"([^"]*)"', units) or units.split()
        if len(us) != 3 or len(set(us)) != 1:
            raise Refusal(f"{name}: units {units!r}; one length unit for all three axes is expected")
        recorded = us[0]
    if recorded is not None:
        f = unit_to_um(recorded)
        if unit is not None and unit_to_um(unit) != f:
            raise Refusal(f"{name}: the file records unit {recorded!r}, which contradicts the given {unit!r}")
        how = f"unit {recorded!r} from the file"
    elif unit is not None:
        f = unit_to_um(unit)
        how = f"unit {unit!r} given by the user (the file records none)"
    else:
        raise Refusal(f"{name}: the file records no length unit; it is never assumed. Give it with --nrrd-unit "
                      "if it is known from the acquisition")
    spacing_zyx = tuple(s * f for s in reversed(size_xyz))
    origin_zyx = tuple(o * f for o in reversed(origin_xyz))
    cal = Calibration(spacing_zyx, origin_zyx,
                      source=f"{name}: NRRD {'space directions' if 'space directions' in h else 'spacings'} "
                             f"{size_xyz} (x, y, z), {how}")
    return arr, cal, {k: h[k] for k in ("type", "encoding", "space", "space units", "units") if k in h}
