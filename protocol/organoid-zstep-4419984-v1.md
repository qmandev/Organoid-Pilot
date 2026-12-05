# organoid-zstep-4419984/v1 — does the published 2.00 µm z step fit 4419984's mPO hyperstacks? (written before the run)

Why: OrganoidProject.md §15.20 found the paper's voxel size, 1.02 × 1.02 × 2.00 µm (Hof et al. 2021, Fig. 4 and
Fig. S8 legends), but at those values every stack is about half as deep as it is wide. Tight z-cropping, organoid
flattening, or a larger true z step would each explain it. This check asks which, before any depth, volume or area
on these files relies on z = 2.00 µm. Import and geometry only (§11.6); no measurement table is produced.

## Inputs

The four mPO hyperstacks approved for DLBOX99PU164 (owner, 2026-12-04), from Zenodo 4419985, each checked against
Zenodo's MD5 on download: Figure_3-4_Organoid_blue_mPO_Hyperstack_0-48h, SupplementaryFigure_8_SizeOscillationEvents_
mPO_Organoid-1_Hyperstack, SupplementaryFigure_8_Rotation_mPO_Organoid-1_Hyperstack, SupplementaryFigure_8_Rotation_
mPO_Organoid-3_Hyperstack. Time points: first, middle and last frame of each file (fixed now).

## Method (harness/zstep_check.py, SHA-256 da6c32510aec7ca4abf84b9e85bd5804b461f2ddda810de1681da6fb68356091)

- **Containment:** foreground (Gaussian σ 1 voxel, Otsu) in the first and last z slices as a fraction of the busiest
  slice's. **Truncated in z** if either fraction is ≥ 0.20.
- **r:** the nuclear signal is high-passed (Gaussian background σ 8 µm subtracted); half-max widths of its 3D
  autocorrelation along z, y and x; z converted with 2.00 µm, x and y with 1.02 µm; r = width_z / mean(width_x, width_y).
- **Calibration, run before this protocol** (`runs/zstep-4419984/synthetic.json`, SHA-256 582f184321c33298a7080642f5b67f84d07d3cf7199bbbcfe04e49145b6f7eec): synthetic
  organoid shells (160 radially elongated nuclei, 3 seeds), sampled at true z steps 2, 3 and 4 µm with axial blur
  σ 0.8, 1.5 and 2.5 µm, analysed as if the step were 2.00 µm. r ranges: **2.0 µm 1.06-1.66; 3.0 µm 0.70-1.08;
  4.0 µm 0.54-0.81.**

## Decision, per file (median r over its three time points)

- **r ≥ 1.09 — consistent with 2.00 µm.** (No 3 or 4 µm case reached 1.09.)
- **1.05 ≤ r < 1.09 — inconclusive.** (2 µm with little blur and 3 µm with heavy blur overlap here.)
- **r < 1.05 — not consistent with 2.00 µm** at any axial blur tested; the record states which synthetic step range
  the value falls in. Not a measurement of the step.
- Containment is reported for every time point beside r: a truncated stack explains shallow depth without any
  change of step, whatever r says.

## Limits, stated now

The synthetic model (nucleus size and shape, radial orientation, one organoid geometry) is an assumption; real
nuclei and the real point-spread function may differ. A blur thinner than σ 0.8 µm would lower r for a 2 µm step;
it is not expected for a 10×/0.2 light-sheet illumination. A file whose nuclei are not resolved enough to give
finite widths is **inconclusive**, never passed. Nothing in the bands is changed after the real values are seen; a
change is a v2 with its own stamp.
