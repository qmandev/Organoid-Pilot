"""Label maps: decoding to integer IDs without losing any.

§13 found Tapenade casting labels to int16 (40000 became -25536). Here labels
are held as uint32 or wider, never narrowed, and an RGB label image is decoded
only by a named rule (§13.7: Zenodo 7544194's mosaics pack IDs as colours).
"""

from __future__ import annotations

import numpy as np

from .calibration import Refusal

DECODINGS = {
    "integer": "the stored integer value is the ID; 0 is background",
    "packed-rgb": "ID = 65536·R + 256·G + B; 0 is background (OrganoidProject.md §13.7)",
}


def decode(array: np.ndarray, decoding: str) -> np.ndarray:
    """An integer label map (z, y, x), uint32 or int64, from `array`."""
    if decoding not in DECODINGS:
        raise Refusal(f"unknown label decoding {decoding!r}; known: {sorted(DECODINGS)}")
    a = np.asarray(array)
    if decoding == "integer":
        if a.ndim != 3:
            raise Refusal(f"an integer label map must be 3D (z, y, x); got shape {a.shape}")
        if not np.issubdtype(a.dtype, np.integer):
            raise Refusal(f"label values are {a.dtype}, not integers")
        if a.size and a.min() < 0:
            raise Refusal("negative label values: the map was probably narrowed to a signed type")
        return a.astype(np.uint32) if a.dtype.itemsize <= 4 else a.astype(np.int64)
    # packed-rgb
    if a.ndim != 4 or a.shape[-1] != 3:
        raise Refusal(f"packed-rgb labels must be (z, y, x, 3); got shape {a.shape}")
    if a.dtype != np.uint8:
        raise Refusal(f"packed-rgb labels must be uint8 per channel; got {a.dtype}")
    a = a.astype(np.uint32)
    return (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
