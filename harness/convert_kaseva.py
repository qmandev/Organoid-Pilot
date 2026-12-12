"""Convert Kaseva et al. 2022 "12 spheroids" (image + manual nucleus labels) to OME-Zarr, one store per spheroid.

    envs/measure/bin/python -I harness/convert_kaseva.py            # writes the stores and runs/kaseva-convert/
    envs/measure/bin/python -I harness/convert_kaseva.py --dry-run  # the unit decisions only, nothing written

Input: data/kaseva-12-spheroids/12spheroids.zip (hash-verified; provenance in that folder). For each spheroid N it
converts spheroids/N_smoothed_spheroid.nrrd with GT/N_GT.nrrd as the label map `nuclei`, through
OrganoidMeasureLib.convert (its refusals apply). The interpolated `_expanded_3` files are not used.

The NRRD headers record no unit. A spheroid is given micrometres only when its own spacing agrees with the paper
(Kaseva et al. 2022, PMC9306214: in-plane 0.07-0.1 um at 1024 px, slices downsampled to 256 px, so 4x; z step
1.01 um): in-plane spacing / 4, rounded to 2 decimals, within 0.07..0.10, and z rounded to 2 decimals equal to
1.01. A spheroid that fails is held, not converted, and listed; its unit stays unknown.

Writes data/kaseva-12-spheroids/omezarr/spheroid-N.ome.zarr (+ .conversion.json), never in Git, and the text record
runs/kaseva-convert/record.json. Refuses if the output folder exists.
"""
from __future__ import annotations

import argparse, hashlib, json, platform, re, shutil, sys, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "SlicerOrganoidAnalysis" / "OrganoidMeasure"))
from OrganoidMeasureLib import Refusal  # noqa: E402
from OrganoidMeasureLib.convert import convert  # noqa: E402

DATA = ROOT / "data" / "kaseva-12-spheroids"
ZIP = DATA / "12spheroids.zip"
ZIP_SHA256 = "63a844212936dfd3ac470ddbcfc40e00372a25e9be08dc4dacca131a08d0c866"
OUT = DATA / "omezarr"
RUN = ROOT / "runs" / "kaseva-convert"


def spacing_xyz(raw: bytes) -> tuple[float, float, float]:
    head = raw[:raw.index(b"\n\n")].decode("latin-1")
    d = [float(v) for v in re.findall(r"[-+0-9.eE]+", re.search(r"space directions: (.*)", head).group(1))]
    return d[0], d[4], d[8]


def unit_decision(sx: float, sy: float, sz: float) -> tuple[bool, str]:
    inplane = round(sx / 4, 2)
    ok = sx == sy and 0.07 <= inplane <= 0.10 and round(sz, 2) == 1.01
    why = (f"in-plane {sx} / 4 = {sx / 4:.4f} (rounds to {inplane:.2f}; paper 0.07-0.1 um), z {sz} "
           f"(rounds to {round(sz, 2)}; paper 1.01 um)")
    return ok, why


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    h = hashlib.sha256()
    with open(ZIP, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if h.hexdigest() != ZIP_SHA256:
        print(json.dumps({"refused": "zip hash differs from PROVENANCE.md"}))
        return 2
    if not a.dry_run and (OUT.exists() or RUN.exists()):
        print(json.dumps({"refused": f"{OUT} or {RUN} exists; nothing is overwritten"}))
        return 2
    z = zipfile.ZipFile(ZIP)
    rows, t0 = [], time.time()
    tmp = Path(tempfile.mkdtemp(prefix="kaseva-"))
    try:
        if not a.dry_run:
            OUT.mkdir(parents=True)
        for n in range(1, 13):
            img_m, lab_m = f"spheroids/{n}_smoothed_spheroid.nrrd", f"GT/{n}_GT.nrrd"
            img_b, lab_b = z.read(img_m), z.read(lab_m)
            sx, sy, sz = spacing_xyz(img_b)
            ok, why = unit_decision(sx, sy, sz)
            row = {"spheroid": n, "spacing_xyz_file": [sx, sy, sz], "unit": "micrometre" if ok else "unknown (held)",
                   "unit_evidence": why, "image_sha256": hashlib.sha256(img_b).hexdigest(),
                   "labels_sha256": hashlib.sha256(lab_b).hexdigest()}
            if ok and not a.dry_run:
                (tmp / "img.nrrd").write_bytes(img_b)
                (tmp / "lab.nrrd").write_bytes(lab_b)
                try:
                    rec = convert(tmp / "img.nrrd", OUT / f"spheroid-{n}.ome.zarr", {"nuclei": tmp / "lab.nrrd"},
                                  nrrd_unit="micrometre")
                    row.update(converted=True, nuclei=rec["labels"]["nuclei"]["ids"],
                               shape_czyx=rec["image"]["shape_czyx"], image_dtype=rec["image"]["dtype"],
                               spacing_zyx_um=rec["calibration"]["spacing_zyx_um"],
                               checks_passed=all(v["pass"] for v in rec["checks"].values()))
                except Refusal as e:
                    row.update(converted=False, refused=str(e))
            elif not ok:
                row.update(converted=False, held="spacing does not agree with the paper; unit not given")
            rows.append(row)
    finally:
        shutil.rmtree(tmp)
    record = {"tool": "harness/convert_kaseva.py", "zip_sha256": ZIP_SHA256, "dry_run": a.dry_run,
              "rule": unit_decision.__doc__ or "see module docstring", "spheroids": rows,
              "versions": {"python": platform.python_version()}, "elapsed_s": round(time.time() - t0, 1)}
    if not a.dry_run:
        RUN.mkdir(parents=True)
        (RUN / "record.json").write_text(json.dumps(record, indent=1) + "\n")
    for r in rows:
        print(r["spheroid"], r["unit"], r.get("nuclei", ""), r.get("checks_passed", r.get("held", r.get("refused", ""))))
    return 0 if all(r.get("converted") or r.get("held") or a.dry_run for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
