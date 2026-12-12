"""The TIFF to OME-Zarr converter (OrganoidMeasureLib/convert.py), on synthetic inputs (no Slicer).

Inputs are built here from the fixtures, with their truths fixed before conversion: voxel size
(2.0, 0.5, 0.25) µm (z, y, x), the fixtures' arrays, and label IDs chosen to need uint32. Two optional
checks run only where their inputs exist: a read by the third-party ngff-zarr package (envs/omezarr), and
Tile 1 of Zenodo 7544194 against the stores made by protocol organoid-convert/v1. Run:

    envs/measure/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_convert.py

Exit 0 only if every check passes.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import tifffile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from OrganoidMeasureLib import Refusal, measure_omezarr, measure_tiffs  # noqa: E402
from OrganoidMeasureLib.convert import convert, main  # noqa: E402
from OrganoidMeasureLib.omezarr import open_multiscale  # noqa: E402

ROOT = Path.home() / "organoid-pilot"
FIX = ROOT / "fixtures"
SPACING = (2.0, 0.5, 0.25)                         # z, y, x in µm: F8a's truth
results: list[tuple[str, bool, str]] = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), str(detail)))


def imagej(path: Path, data: np.ndarray, axes: str, spacing=SPACING, unit="micron"):
    tifffile.imwrite(path, data, imagej=True, resolution=(1 / spacing[2], 1 / spacing[1]),
                     metadata={"axes": axes, "spacing": spacing[0], "unit": unit})


def refused(name, fn, out: Path, expect: str):
    try:
        fn()
        check(name, False, "converted; expected a refusal")
    except Refusal as e:
        left = [p.name for p in out.parent.iterdir() if p.name.startswith(out.name) or p.name.startswith("." + out.name)]
        check(name, expect.lower() in str(e).lower() and not left, f"{e}; left behind: {left or 'nothing'}")


tmp = Path(tempfile.mkdtemp(prefix="convert-test-"))

# --- Inputs, truths fixed here ----------------------------------------------
base = np.asarray(tifffile.imread(FIX / "F8a_imagej.tif"))           # (10, 14, 20) uint16
ch2 = (base.astype(np.uint32) * 3 % 65521).astype(np.uint16)          # a second, different channel
img = np.stack([base, ch2], axis=1)                                   # ZCYX
imagej(tmp / "image.tif", img, "ZCYX")
cuboid = np.load(FIX / "F1_cuboid.npy").astype(np.uint16)             # IDs {0, 1}
imagej(tmp / "cuboid.tif", cuboid, "ZYX")
ids = np.zeros(base.shape, np.uint32)                                 # IDs that need uint32
ids[1:4, 2:6, 3:9], ids[5:9, 8:13, 10:18], ids[2:6, 9:12, 1:4] = 1, 70000, 16777215
rgb = np.stack([(ids >> 16) & 255, (ids >> 8) & 255, ids & 255], -1).astype(np.uint8)
tifffile.imwrite(tmp / "packed.tif", rgb, photometric="rgb")         # no calibration: takes the image's grid

# --- C1-C5: a two-channel image with two label maps ---------------------------
out = tmp / "case.ome.zarr"
rec = convert(tmp / "image.tif", out, {"cuboid": tmp / "cuboid.tif"}, decoding="integer",
              channel_names=["DNA", "membrane"])
for c in range(2):
    s = open_multiscale(out, channel=c)
    check(f"C1 channel {c}: values identical, spacing {SPACING} µm, origin 0",
          np.array_equal(s.array, img[:, c]) and s.calibration.spacing_zyx_um == SPACING
          and s.calibration.origin_zyx_um == (0.0, 0.0, 0.0), s.calibration.spacing_zyx_um)
lab = open_multiscale(out / "labels" / "cuboid")
check("C2 integer labels: identical, uint32, on the image's grid",
      np.array_equal(lab.array, cuboid) and lab.array.dtype == np.uint32
      and lab.calibration.spacing_zyx_um == SPACING, lab.array.dtype)

out2 = tmp / "packed.ome.zarr"
convert(tmp / "image.tif", out2, {"nuclei": tmp / "packed.tif"}, decoding="packed-rgb")
p = open_multiscale(out2 / "labels" / "nuclei")
u, n = np.unique(p.array, return_counts=True)
u0, n0 = np.unique(ids, return_counts=True)                           # also F3's truth
check("C3 packed-RGB labels: IDs {1, 70000, 16777215} and voxel counts unchanged",
      np.array_equal(u, u0) and np.array_equal(n, n0), dict(zip(u.tolist(), n.tolist())))

meta = json.loads((out / "zarr.json").read_text())["attributes"]["ome"]
lmeta = json.loads((out / "labels" / "zarr.json").read_text())["attributes"]["ome"]
cmeta = json.loads((out / "labels" / "cuboid" / "zarr.json").read_text())["attributes"]["ome"]
ms = meta["multiscales"][0]
check("C4 NGFF 0.5 layout: axes c,z,y,x with micrometre units; one level; labels listed; image-label source",
      meta["version"] == "0.5" and [a["name"] for a in ms["axes"]] == ["c", "z", "y", "x"]
      and all(a.get("unit") == "micrometer" for a in ms["axes"][1:]) and len(ms["datasets"]) == 1
      and ms["datasets"][0]["coordinateTransformations"][0]["scale"] == [1.0, *SPACING]
      and lmeta["labels"] == ["cuboid"] and cmeta["image-label"]["source"]["image"] == "../../"
      and meta["omero"]["channels"][1]["label"] == "membrane", ms["datasets"][0])

record = json.loads((tmp / "case.ome.zarr.conversion.json").read_text())
check("C5 conversion record: input hashes, calibration source, every read-back check passed",
      len(record["inputs"]["image"]["sha256"]) == 64 and "ImageJ" in record["calibration"]["source"]
      and all(v["pass"] for v in record["checks"].values()) and len(record["checks"]) == 3,
      list(record["checks"]))

# --- C6: the module measures the store exactly as it measures the TIFFs -------
imagej(tmp / "ch0.tif", base, "ZYX")
a = measure_tiffs(tmp / "ch0.tif", tmp / "cuboid.tif", "integer", tmp / "tiff.csv")
b = measure_omezarr(out, out / "labels" / "cuboid", tmp / "zarr.csv")
ta, tb = (tmp / "tiff.csv").read_text(), (tmp / "zarr.csv").read_text()
check("C6 measure_omezarr on the store = measure_tiffs on the TIFFs, every value",
      a["refusal"] is None and b["refusal"] is None and ta == tb and a["objects"] == 1, f"{a['objects']} object(s)")

# --- C7-C8: single-channel ImageJ and OME-TIFF inputs ------------------------
convert(FIX / "F8a_imagej.tif", tmp / "f8a.ome.zarr")
s = open_multiscale(tmp / "f8a.ome.zarr")
check("C7 F8a (ImageJ, no channel axis): c = 1, values and spacing kept",
      np.array_equal(s.array, base) and s.calibration.spacing_zyx_um == SPACING, s.calibration.spacing_zyx_um)
convert(FIX / "F8c_ome.ome.tif", tmp / "f8c.ome.zarr")
s = open_multiscale(tmp / "f8c.ome.zarr")
check("C8 F8c (OME-TIFF): spacing from PhysicalSize, values kept",
      np.allclose(s.calibration.spacing_zyx_um, SPACING, rtol=1e-12, atol=0)
      and np.array_equal(s.array, np.asarray(tifffile.imread(FIX / "F8c_ome.ome.tif"))), s.calibration.spacing_zyx_um)

# --- C9: one time point, named ----------------------------------------------
t4 = np.load(FIX / "F4_time_labels.npy")                              # (3, 8, 16, 16)
imagej(tmp / "time.tif", t4.astype(np.uint16), "TZYX")
imagej(tmp / "time_labels.tif", t4.astype(np.uint16), "TZYX")
convert(tmp / "time.tif", tmp / "t2.ome.zarr", {"cells": tmp / "time_labels.tif"}, time_index=2)
s = open_multiscale(tmp / "t2.ome.zarr" / "labels" / "cells")
check("C9 --time-index 2: that time point's labels {2, 3}, not t0's {1}",
      np.array_equal(s.array, t4[2]) and set(np.unique(s.array)) - {0} == {2, 3}, sorted(set(np.unique(s.array))))

# --- R1-R9: refusals, each leaving nothing behind -----------------------------
refused("R1 F8b (cm, no z spacing) refused", lambda: convert(FIX / "F8b_plain_cm.tif", tmp / "r1.ome.zarr"),
        tmp / "r1.ome.zarr", "z spacing")
imagej(tmp / "short.tif", cuboid[:9], "ZYX")
refused("R2 labels off the image's grid (shape) refused",
        lambda: convert(tmp / "image.tif", tmp / "r2.ome.zarr", {"x": tmp / "short.tif"}), tmp / "r2.ome.zarr", "shape")
imagej(tmp / "otherspacing.tif", cuboid, "ZYX", spacing=(1.0, 0.5, 0.25))
refused("R3 labels with another z spacing refused",
        lambda: convert(tmp / "image.tif", tmp / "r3.ome.zarr", {"x": tmp / "otherspacing.tif"}), tmp / "r3.ome.zarr",
        "spacing differs")
before = sorted(p.name for p in out.rglob("*"))
try:
    convert(tmp / "image.tif", out)
    check("R4 an existing output is never overwritten", False, "converted over it")
except Refusal as e:
    check("R4 an existing output is never overwritten", sorted(p.name for p in out.rglob("*")) == before, e)
refused("R5 several time points without --time-index refused",
        lambda: convert(tmp / "time.tif", tmp / "r5.ome.zarr"), tmp / "r5.ome.zarr", "time points")
refused("R6 RGB labels read as integer refused",
        lambda: convert(tmp / "image.tif", tmp / "r6.ome.zarr", {"x": tmp / "packed.tif"}), tmp / "r6.ome.zarr", "--decoding packed-rgb")
narrowed = ids.astype(np.int64)
narrowed[ids == 70000] = 70000 - 65536 * 2                            # what a cast to int16 leaves
imagej(tmp / "narrowed.tif", narrowed.astype(np.int16), "ZYX")
refused("R7 labels narrowed to a signed type refused",
        lambda: convert(tmp / "image.tif", tmp / "r7.ome.zarr", {"x": tmp / "narrowed.tif"}), tmp / "r7.ome.zarr",
        "negative")
imagej(tmp / "furlong.tif", base, "ZYX", unit="furlong")
refused("R8 an unknown unit refused", lambda: convert(tmp / "furlong.tif", tmp / "r8.ome.zarr"), tmp / "r8.ome.zarr",
        "unknown length unit")
tifffile.imwrite(tmp / "dpi.tif", base, imagej=True, resolution=(96, 96), metadata={"spacing": 1 / 96, "unit": "inch"})
refused("R9 a 96 px/inch DPI default refused", lambda: convert(tmp / "dpi.tif", tmp / "r9.ome.zarr"),
        tmp / "r9.ome.zarr", "DPI")

# --- R10: a read-back failure after writing leaves no store or partial folder --
import OrganoidMeasureLib.omezarr as _om  # noqa: E402

_real = _om.open_multiscale


def _corrupt(*a, **k):                                                # the stored values read back wrong
    sel = _real(*a, **k)
    object.__setattr__(sel, "array", sel.array + 1)
    return sel


_om.open_multiscale = _corrupt
try:
    refused("R10 a failed read-back check refused after writing, nothing left behind",
            lambda: convert(tmp / "image.tif", tmp / "r10.ome.zarr", {"cuboid": tmp / "cuboid.tif"}),
            tmp / "r10.ome.zarr", "read-back check failed")
finally:
    _om.open_multiscale = _real

# --- F1-F3, FR1-FR9: a folder of per-slice TIFFs ---------------------------
def slices(folder: Path, stack: np.ndarray, start=5, spacing=SPACING, with_z=True, calibrated=True, rgb=False):
    """One file per z plane, numbered from `start` without padding, so alphabetical order is wrong."""
    folder.mkdir()
    for k, plane in enumerate(stack):
        f = folder / f"z_{start + k}.tif"
        if rgb or not calibrated:
            tifffile.imwrite(f, plane, photometric="rgb" if rgb else "minisblack")
        else:
            md = {"unit": "micron", **({"spacing": spacing[0]} if with_z else {})}
            tifffile.imwrite(f, plane, imagej=True, resolution=(1 / spacing[2], 1 / spacing[1]), metadata=md)


slices(tmp / "sl", base)
slices(tmp / "sl_lab", cuboid, calibrated=False)
rec_f = convert(tmp / "sl", tmp / "f1.ome.zarr", {"cuboid": tmp / "sl_lab"})
s, lb = open_multiscale(tmp / "f1.ome.zarr"), open_multiscale(tmp / "f1.ome.zarr" / "labels" / "cuboid")
check("F1 folder z_5..z_14 (ImageJ spacing in every slice): numeric order, values, spacing, label folder identical",
      np.array_equal(s.array, base) and s.calibration.spacing_zyx_um == SPACING and np.array_equal(lb.array, cuboid)
      and rec_f["inputs"]["image"]["slices"] == 10 and rec_f["inputs"]["image"]["files"][5][0] == "z_10.tif"
      and "every slice identical" in rec_f["calibration"]["source"]
      and rec_f["inputs"]["labels"]["cuboid"]["slices"] == 10, rec_f["calibration"]["source"])
slices(tmp / "sl_noz", base, with_z=False)
rec_f2 = convert(tmp / "sl_noz", tmp / "f2.ome.zarr", z_spacing_um=2.0)
s = open_multiscale(tmp / "f2.ome.zarr")
check("F2 folder without z spacing + z_spacing_um=2.0: spacing used and recorded as given by the user",
      np.array_equal(s.array, base) and s.calibration.spacing_zyx_um == SPACING
      and "given by the user" in rec_f2["calibration"]["source"], rec_f2["calibration"]["source"])
slices(tmp / "sl_rgb", rgb, rgb=True)
convert(tmp / "sl", tmp / "f3.ome.zarr", {"nuclei": tmp / "sl_rgb"}, decoding="packed-rgb")
p3 = open_multiscale(tmp / "f3.ome.zarr" / "labels" / "nuclei")
u3, n3 = np.unique(p3.array, return_counts=True)
check("F3 packed-RGB label folder: IDs {1, 70000, 16777215} and voxel counts unchanged",
      np.array_equal(u3, u0) and np.array_equal(n3, n0), dict(zip(u3.tolist(), n3.tolist())))

slices(tmp / "sl_gap", base)
(tmp / "sl_gap" / "z_9.tif").unlink()
refused("FR1 a missing slice number refused", lambda: convert(tmp / "sl_gap", tmp / "fr1.ome.zarr"),
        tmp / "fr1.ome.zarr", "miss [9]")
refused("FR2 no z spacing in the slices and none given refused",
        lambda: convert(tmp / "sl_noz", tmp / "fr2.ome.zarr"), tmp / "fr2.ome.zarr", "never defaulted")
refused("FR3 --z-spacing-um contradicting the slices refused",
        lambda: convert(tmp / "sl", tmp / "fr3.ome.zarr", z_spacing_um=1.0), tmp / "fr3.ome.zarr", "contradicts")
slices(tmp / "sl_xy", base)
imagej(tmp / "sl_xy" / "z_8.tif", base[3], "YX", spacing=(2.0, 0.5, 0.3))
refused("FR4 one slice with another x size refused", lambda: convert(tmp / "sl_xy", tmp / "fr4.ome.zarr"),
        tmp / "fr4.ome.zarr", "differs from the first slice")
slices(tmp / "sl_extra", base)
(tmp / "sl_extra" / "notes.txt").write_text("x")
refused("FR5 a folder holding other files refused", lambda: convert(tmp / "sl_extra", tmp / "fr5.ome.zarr"),
        tmp / "fr5.ome.zarr", "other files")
slices(tmp / "sl_two", base)
(tmp / "sl_two" / "z_7.tif").rename(tmp / "sl_two" / "y_7.tif")
refused("FR6 slice names in two patterns refused", lambda: convert(tmp / "sl_two", tmp / "fr6.ome.zarr"),
        tmp / "fr6.ome.zarr", "patterns")
refused("FR7 --z-spacing-um with a single TIFF refused",
        lambda: convert(tmp / "image.tif", tmp / "fr7.ome.zarr", z_spacing_um=2.0), tmp / "fr7.ome.zarr",
        "only to a folder")
refused("FR8 --time-index with a folder refused",
        lambda: convert(tmp / "sl", tmp / "fr8.ome.zarr", time_index=0), tmp / "fr8.ome.zarr", "does not apply")
slices(tmp / "sl_lab9", cuboid[:9], calibrated=False)
refused("FR9 a label folder one slice short refused",
        lambda: convert(tmp / "sl", tmp / "fr9.ome.zarr", {"x": tmp / "sl_lab9"}), tmp / "fr9.ome.zarr", "shape")
rc_f = main([str(tmp / "sl_noz"), str(tmp / "cli_f.ome.zarr"), "--z-spacing-um", "2.0"])
rc_fb = main([str(tmp / "sl_noz"), str(tmp / "cli_fb.ome.zarr")])
check("F4 command line, folder: 0 with --z-spacing-um, 2 without it", rc_f == 0 and rc_fb == 2, (rc_f, rc_fb))

# --- N1-N5, NR1-NR11: 3D NRRD input --------------------------------------------
import gzip as _gzip  # noqa: E402


def nrrd(path: Path, a: np.ndarray, spacing=SPACING, units='"microns" "microns" "microns"', enc="gzip",
         endian="little", directions=None, origin="(0,0,0)", extra="", dims=3, ntype=None):
    """A minimal NRRD writer: a is (z, y, x); spacing is (z, y, x)."""
    types = {"uint16": "ushort", "int16": "short", "float64": "double", "uint8": "uchar", "uint32": "uint"}
    sz, sy, sx = spacing
    d = directions or f"({sx},0,0) (0,{sy},0) (0,0,{sz})"
    head = ["NRRD0004", f"type: {ntype or types[str(a.dtype)]}", f"dimension: {dims}",
            "space: left-posterior-superior", "sizes: " + " ".join(str(v) for v in a.shape[::-1]),
            f"space directions: {d}", "kinds: domain domain domain", f"endian: {endian}", f"encoding: {enc}",
            f"space origin: {origin}"] + ([f"space units: {units}"] if units else []) + ([extra] if extra else [])
    b = a.astype(a.dtype.newbyteorder("<" if endian == "little" else ">")).tobytes()
    path.write_bytes(("\n".join(head) + "\n\n").encode() + (_gzip.compress(b) if enc == "gzip" else b))


nrrd(tmp / "img.nrrd", base)
nrrd(tmp / "lab.nrrd", cuboid.astype(np.int16))
rec_n = convert(tmp / "img.nrrd", tmp / "n1.ome.zarr", {"cuboid": tmp / "lab.nrrd"})
s, lb = open_multiscale(tmp / "n1.ome.zarr"), open_multiscale(tmp / "n1.ome.zarr" / "labels" / "cuboid")
check("N1 gzip NRRD with space units: values, spacing, labels identical; unit from the file",
      np.array_equal(s.array, base) and s.calibration.spacing_zyx_um == SPACING and np.array_equal(lb.array, cuboid)
      and lb.array.dtype == np.uint32 and "from the file" in rec_n["calibration"]["source"], rec_n["calibration"]["source"])
nrrd(tmp / "img_nou.nrrd", base, units=None)
nrrd(tmp / "lab_nou.nrrd", cuboid.astype(np.int16), units=None)
rec_n2 = convert(tmp / "img_nou.nrrd", tmp / "n2.ome.zarr", {"cuboid": tmp / "lab_nou.nrrd"}, nrrd_unit="micrometre")
s = open_multiscale(tmp / "n2.ome.zarr")
check("N2 NRRD without a unit + nrrd_unit=micrometre: spacing used, recorded as given by the user",
      s.calibration.spacing_zyx_um == SPACING and "given by the user" in rec_n2["calibration"]["source"],
      rec_n2["calibration"]["source"])
flt = base.astype(np.float64) / 7.0
nrrd(tmp / "img_raw_be.nrrd", flt, enc="raw", endian="big")
convert(tmp / "img_raw_be.nrrd", tmp / "n3.ome.zarr")
s = open_multiscale(tmp / "n3.ome.zarr")
check("N3 raw big-endian double NRRD: float64 values identical", np.array_equal(s.array, flt)
      and s.array.dtype == np.float64, s.array.dtype)
head = ("NRRD0004\ntype: ushort\ndimension: 3\nsizes: " + " ".join(str(v) for v in base.shape[::-1])
        + f"\nspacings: {SPACING[2]} {SPACING[1]} {SPACING[0]}\nunits: \"um\" \"um\" \"um\"\nendian: little\nencoding: raw\n\n")
(tmp / "img_spacings.nrrd").write_bytes(head.encode() + base.astype("<u2").tobytes())
convert(tmp / "img_spacings.nrrd", tmp / "n4.ome.zarr")
s = open_multiscale(tmp / "n4.ome.zarr")
check("N4 NRRD with `spacings` and `units` (no space): spacing kept", s.calibration.spacing_zyx_um == SPACING,
      s.calibration.spacing_zyx_um)
a_n = measure_tiffs(tmp / "ch0.tif", tmp / "cuboid.tif", "integer", tmp / "tiff_n.csv")
b_n = measure_omezarr(tmp / "n1.ome.zarr", tmp / "n1.ome.zarr" / "labels" / "cuboid", tmp / "zarr_n.csv")
check("N5 measure_omezarr on the NRRD-converted store = measure_tiffs on the TIFFs, every value",
      b_n["refusal"] is None and (tmp / "tiff_n.csv").read_text() == (tmp / "zarr_n.csv").read_text(), b_n["objects"])

refused("NR1 NRRD without a unit, none given, refused", lambda: convert(tmp / "img_nou.nrrd", tmp / "nr1.ome.zarr"),
        tmp / "nr1.ome.zarr", "never assumed")
nrrd(tmp / "img_mm.nrrd", base, units='"mm" "mm" "mm"')
refused("NR2 file unit mm contradicting nrrd_unit=micrometre refused",
        lambda: convert(tmp / "img_mm.nrrd", tmp / "nr2.ome.zarr", nrrd_unit="micrometre"), tmp / "nr2.ome.zarr",
        "contradicts")
nrrd(tmp / "img_obl.nrrd", base, directions="(0.25,0.01,0) (0,0.5,0) (0,0,2.0)")
refused("NR3 oblique space directions refused", lambda: convert(tmp / "img_obl.nrrd", tmp / "nr3.ome.zarr"),
        tmp / "nr3.ome.zarr", "oblique")
nrrd(tmp / "img_flip.nrrd", base, directions="(-0.25,0,0) (0,0.5,0) (0,0,2.0)")
refused("NR4 a flipped axis refused", lambda: convert(tmp / "img_flip.nrrd", tmp / "nr4.ome.zarr"),
        tmp / "nr4.ome.zarr", "flipped")
nrrd(tmp / "img_4d.nrrd", base, dims=4)
refused("NR5 a 4D NRRD refused", lambda: convert(tmp / "img_4d.nrrd", tmp / "nr5.ome.zarr"), tmp / "nr5.ome.zarr",
        "dimension")
nrrd(tmp / "img_det.nrrd", base, extra="data file: img.raw")
refused("NR6 detached data refused", lambda: convert(tmp / "img_det.nrrd", tmp / "nr6.ome.zarr"),
        tmp / "nr6.ome.zarr", "detached")
neg = cuboid.astype(np.int16).copy(); neg[0, 0, 0] = -5
nrrd(tmp / "lab_neg.nrrd", neg)
refused("NR7 NRRD labels with a negative ID refused",
        lambda: convert(tmp / "img.nrrd", tmp / "nr7.ome.zarr", {"x": tmp / "lab_neg.nrrd"}), tmp / "nr7.ome.zarr",
        "negative")
nrrd(tmp / "lab_sp.nrrd", cuboid.astype(np.int16), spacing=(1.0, 0.5, 0.25))
refused("NR8 NRRD labels on another z spacing refused",
        lambda: convert(tmp / "img.nrrd", tmp / "nr8.ome.zarr", {"x": tmp / "lab_sp.nrrd"}), tmp / "nr8.ome.zarr",
        "spacing differs")
refused("NR9 nrrd_unit with a TIFF image refused",
        lambda: convert(tmp / "image.tif", tmp / "nr9.ome.zarr", nrrd_unit="micrometre"), tmp / "nr9.ome.zarr",
        "only to an NRRD")
nrrd(tmp / "img_org.nrrd", base, origin="(1.5,0,0)")
refused("NR10 a non-zero origin refused", lambda: convert(tmp / "img_org.nrrd", tmp / "nr10.ome.zarr"),
        tmp / "nr10.ome.zarr", "non-zero origin")
trunc = (tmp / "img_raw_be.nrrd").read_bytes()[:-8]
(tmp / "img_trunc.nrrd").write_bytes(trunc)
refused("NR11 truncated NRRD data refused", lambda: convert(tmp / "img_trunc.nrrd", tmp / "nr11.ome.zarr"),
        tmp / "nr11.ome.zarr", "data bytes")
rc_nb = main([str(tmp / "img_nou.nrrd"), str(tmp / "cli_n.ome.zarr")])
rc_ng = main([str(tmp / "img_nou.nrrd"), str(tmp / "cli_n2.ome.zarr"), "--nrrd-unit", "micrometre"])
check("N6 command line, NRRD: 2 without --nrrd-unit, 0 with it", rc_nb == 2 and rc_ng == 0, (rc_nb, rc_ng))

# --- C10: the command line --------------------------------------------------
rc_ok = main([str(tmp / "image.tif"), str(tmp / "cli.ome.zarr"), "--labels", f"cuboid={tmp / 'cuboid.tif'}"])
rc_bad = main([str(FIX / "F8b_plain_cm.tif"), str(tmp / "cli2.ome.zarr")])
check("C10 command line: 0 on success, 2 on a refusal", rc_ok == 0 and rc_bad == 2, (rc_ok, rc_bad))

# --- X1 (optional): the third-party ngff-zarr reader agrees -------------------
other = ROOT / "envs" / "omezarr" / "bin" / "python"
if other.exists():
    probe = ("import sys,json,hashlib,numpy as np,ngff_zarr as nz\n"
             "out={}\n"
             "for p in sys.argv[1:]:\n"
             "    im=nz.from_ngff_zarr(p).images[0]; a=np.ascontiguousarray(np.asarray(im.data))\n"
             "    out[p]={'dims':list(im.dims),'scale':{k:float(v) for k,v in im.scale.items()},"
             "'sha':hashlib.sha256(a.tobytes()).hexdigest(),'dtype':str(a.dtype)}\n"
             "print(json.dumps(out))\n")
    r = subprocess.run([str(other), "-I", "-c", probe, str(out), str(out2 / "labels" / "nuclei")],
                       capture_output=True, text=True)
    if r.returncode == 0:
        got = json.loads(r.stdout)
        import hashlib
        gi, gl = got[str(out)], got[str(out2 / "labels" / "nuclei")]
        want = {"z": SPACING[0], "y": SPACING[1], "x": SPACING[2]}
        check("X1 ngff-zarr 0.53.0 reads the image and the labels: dims, scale and every value",
              gi["dims"] == ["c", "z", "y", "x"] and all(gi["scale"][k] == v for k, v in want.items())
              and gi["sha"] == hashlib.sha256(np.ascontiguousarray(np.moveaxis(img, 1, 0)).tobytes()).hexdigest()
              and gl["sha"] == hashlib.sha256(ids.tobytes()).hexdigest() and gl["dtype"] == "uint32",
              {"image": gi["dims"], "labels dtype": gl["dtype"]})
    else:
        check("X1 ngff-zarr 0.53.0 reads the store", False, r.stderr.strip().splitlines()[-1:] or r.returncode)

# --- X2 (optional): Tile 1 against organoid-convert/v1's stores ---------------
DATA = ROOT / "data" / "zenodo-7544194"
src = DATA / "extracted" / "unseen-data"
v1 = DATA / "omezarr"
if (src / "images" / "Tile_1_t45.tif").exists() and (v1 / "Tile_1_t45_image.ome.zarr").exists():
    import zarr

    t1 = tmp / "tile1.ome.zarr"
    convert(src / "images" / "Tile_1_t45.tif", t1,
            {k: src / "mosaics" / f"Tile_1_t45_{k}-mosaic.tif" for k in ("dna", "membrane")}, decoding="packed-rgb")

    def v1_array(name):
        g = zarr.open_group(str(v1 / name), mode="r")
        ds = g.attrs["ome"]["multiscales"][0]["datasets"][0]
        return np.asarray(zarr.open_array(str(v1 / name / ds["path"]), mode="r")[...]), \
            ds["coordinateTransformations"][0]["scale"]

    a_img, sc_img = v1_array("Tile_1_t45_image.ome.zarr")
    new = zarr.open_array(str(t1 / "0"), mode="r")[...]
    ok = np.array_equal(new, a_img)
    new_scale = json.loads((t1 / "zarr.json").read_text())["attributes"]["ome"]["multiscales"][0]["datasets"][0][
        "coordinateTransformations"][0]["scale"]
    ok = ok and new_scale == sc_img
    for k in ("dna", "membrane"):
        a_lab, _ = v1_array(f"Tile_1_t45_{k}_labels.ome.zarr")
        ok = ok and np.array_equal(zarr.open_array(str(t1 / "labels" / k / "0"), mode="r")[...], a_lab)
    check("X2 Tile 1: image, both label maps and the scale identical to organoid-convert/v1's stores", ok, new_scale)

# --- X3 (optional): Kaseva et al. 2022 spheroid 7, the NRRD path on real data ------
kz = ROOT / "data" / "kaseva-12-spheroids" / "12spheroids.zip"
if kz.exists():
    import zipfile  # noqa: E402

    from OrganoidMeasureLib.nrrd import read_nrrd  # noqa: E402

    kd = tmp / "kaseva"; kd.mkdir()
    with zipfile.ZipFile(kz) as zf:
        for member in ("spheroids/7_smoothed_spheroid.nrrd", "GT/7_GT.nrrd"):
            (kd / Path(member).name).write_bytes(zf.read(member))
    direct, _, _ = read_nrrd(kd / "7_GT.nrrd", "micrometre")
    rec_k = convert(kd / "7_smoothed_spheroid.nrrd", tmp / "k7.ome.zarr", {"nuclei": kd / "7_GT.nrrd"},
                    nrrd_unit="micrometre")
    lk = open_multiscale(tmp / "k7.ome.zarr" / "labels" / "nuclei")
    mk = measure_omezarr(tmp / "k7.ome.zarr", tmp / "k7.ome.zarr" / "labels" / "nuclei", tmp / "k7.csv")
    check("X3 Kaseva spheroid 7 NRRD: labels identical to the file (104 IDs), spacing (1.007, 0.372, 0.372) um, "
          "the module measures every nucleus",
          np.array_equal(lk.array, direct.astype(np.uint32)) and len(np.unique(lk.array)) - 1 == 104
          and np.allclose(lk.calibration.spacing_zyx_um, (1.007, 0.372, 0.372), rtol=1e-12, atol=0)
          and mk["refusal"] is None and mk["objects"] == 104, (lk.calibration.spacing_zyx_um, mk["objects"]))

fails = [r for r in results if not r[1]]
for name, ok, detail in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name}   {detail}")
print(f"\n{len(results) - len(fails)} of {len(results)} pass")
import shutil  # noqa: E402

shutil.rmtree(tmp)
sys.exit(1 if fails else 0)
