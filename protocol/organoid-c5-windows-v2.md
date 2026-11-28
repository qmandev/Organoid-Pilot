# organoid-c5-windows/v2 — 3DCellScope's table against its own mask, on an input the model segments (written before the run)

Why: organoid-c5-windows/v1 (stamped cf58eb48…) ran end to end, but StarDist's demo model found no objects in F8a-c
(12 × 5 × 4 µm cuboid on a 10 × 14 × 20 grid), so C5r-2 was vacuous (§15.15). v2 asks the same question on an
input built for the model: does 3DCellScope's per-object table accurately describe the mask the app itself
produced? It does not ask whether the model found the nuclei correctly. The owner chose option A (larger
synthetic nuclei), 2026-11-28; the audit agent's conditions are adopted below.

## Unchanged from v1

The application (quantacell/3DcellScope at 50ec709fe51ce21f30781d790eceae4da9aa7f01, `git archive`, the shipped
Windows `.pyd` binaries, nothing compiled or patched); the model (StarDist's public 3D demo, python_3D_demo.zip,
SHA-256 ea05831e…9f90); the VM, Python 3.9.13 and the venv installed under v1 (reused; `pip freeze` recorded again
and compared with v1's); the driver (the app's own openFolder(), imageSelected(), model folder and processFile();
only the folder dialog is answered and modal message boxes are logged); the GUI's default parameters except those
named below; the app's naming rule (`_C1` with an identical `_C2`).

## Changed

1. **Input: fixture F10** (`harness/make_c5w2_fixture.py`, seed 20261128; `fixtures/F10_MANIFEST.json`).
   - 128 × 128 × 128 voxels, **isotropic 0.4 µm** (voxel volume 0.064 µm³), ImageJ TIFF (`spacing` 0.4, unit
     micron), the TIFF flavour the app read correctly in v1 (F8a). The spacing is not 1 µm, so a silent
     unit-spacing default cannot pass the volume check (it would be off by a factor of 15.625).
   - 20 non-touching axis-aligned ellipsoids, semi-axes 6-10 voxels per axis (12-20 voxels across), 1,234-3,049
     voxels each, all 20 counts distinct; intensity 650-950 on 100, Gaussian σ = 1 voxel, noise σ = 20.
   - SHA-256: `F10_nuclei_C1.tif` = `F10_nuclei_C2.tif` = `bda04a4d838c6567b6388dbb0c49d63eb1a17d546b1ae7d71064d5285c0de1ca`;
     `F10_truth_labels.npy` = `29211a999c4a58069660758f4e1c59953daff0b84b029687e9135d34cbe5f2c1` (record only).
2. **Resample fields (X, Y, Z) = (1, 1, 0.5)**, typed into the GUI's resample fields before processFile(), as a
   user would. The model's config declares anisotropy (2, 1, 1), z sampled half as finely as x and y; the GUI
   default (0.5, 0.5, 1) would make this isotropic input anisotropic the other way. Chosen before the run; no
   other value is tried under v2. The GUI default seen is recorded.
3. **Scripts** (SHA-256):
   - `harness/make_c5w2_fixture.py` `175ce3386ff32690a27bdbe3c82774dc02a9f7caa883e652bb9dddec42db51ac`
   - `harness/c5w2_app_win.py` (v1's driver, input and resample fields only) `f6f51c29da8fa43b2d301b84a19d3e731497371ba6dcadbde085d90007a0c38e`
   - `harness/run_c5w2.ps1` (VM step; native programs under cmd) `16da1581ba15f3623d99bb5a6cdf05a1529a93fcdba810c96c0c623ab141fe3c`
   - `harness/grade_c5w2.py` (grader, run on the box/Mac after the run) `0bfbcc92a495d94db6a1c60e5c0ed5f5ad69b04e2fd63f1c62d60da4bc89aba0`
   The grader was exercised before this stamp on three mock outputs made from F10's truth (correct table;
   unit spacing; empty mask): it graded them correct, wrong (factor 15.625) and inconclusive.

## Checks

The table is the app's own export, `F10_nuclei-statistics.csv`; the mask is the app's own export,
`F10_nuclei-mask.tif`, from the same run. The mask's IDs are enumerated independently (numpy), not taken from
the table.

- **C5r-1 Runs:** the pipeline completes and writes one nuclei mask and one per-object table. Not graded on the
  number of objects.
- **C5r-2 Table against its own mask.**
  - **Conclusive only if** the mask holds at least two nonzero IDs with at least two different voxel counts.
    Otherwise **inconclusive**: neither a pass nor a table defect.
  - **Correct if all hold:** (a) one table row per nonzero mask ID, no missing, extra or duplicate rows, and
    `cell_Id` whole numbers; (b) `volume` equals the ID's voxel count exactly; (c) `volume_um3` equals voxel count
    × 0.064 µm³ (the true voxel volume) within 1e-9 relative. The app declares no rounding: it writes pandas'
    full float representation. **Wrong** otherwise; the record states which part failed and by what factor.
  - 20 detections are **not** required.
- **C5r-3 Calibration used:** the voxel size the app applied, recorded. Correct if (0.4, 0.4, 0.4) µm within
  1e-9 relative; wrong otherwise.
- **Recorded, not graded:** predicted objects against F10's 20 truth objects (best IoU per prediction; count at
  IoU ≥ 0.5); the GUI's default resample values; the driver's copy of the table against the export; mask shape
  and dtype.

## What v2 cannot settle

An isotropic end-to-end pass does **not** clear the known failure modes found on direct masks: sparse IDs
(C1, F3 {1, 7, 40000}: crashed), ellipsoid diameters and elongation on anisotropic or rotated shapes (C2 and its
supplementary check; §13.3), and the TIFF reader's z default and ignored OME sizes (C4, F8b, F8c). Those stay
separate direct-mask tests with their own grades. Real organoid data (Zenodo 7544194, option B) is reserved for a
later workflow check on its approved machine; NIS3D and the Gros et al. data (options C, D) are not requested.

## Rules

Synthetic input only. The VM runs on DLBOXT430 only when no U2 session is running; VNC over SSH only. Nothing in
the run's outputs is changed to make a check pass; a crash is recorded as a crash; a harness failure is recorded
as a harness failure, not an application result. If inconclusive, any change of input or parameters is a v3 with
its own stamp.
