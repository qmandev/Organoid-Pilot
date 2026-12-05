# DLBOX99PU164 reproduces DLBOXT430's recorded runs (2026-12-04)

Host: DLBOX99PU164 (Intel i7-6850K, AVX2/FMA), Slicer 5.12.4 r34645's Python 3.12.10 with the pinned packages
(same as DLBOXT430). Inputs: the approved Zenodo 7544194 set, every file hash-checked (OrganoidProject.md §15.21).
Code: the committed Organoid-Pilot tree.

1. **Tiles 3-6 measurements** (§15.11; recorded `runs/measure-tiles3-6/dl_*.csv`): all 8 tables recomputed.
   Columns and every discrete value (IDs, voxel counts, pieces, border flags) identical; continuous values differ
   in the last bits only, at most 1.0e-15 relative, in eigenvalue-derived columns (principal diameters,
   elongation, flatness). Not byte-identical: DLBOX99's CPU has AVX2/FMA and DLBOXT430's does not, so NumPy's
   linear-algebra kernels round differently. Detail: `tiles3-6-vs-DLBOXT430.txt`.
2. **Growth series** (organoid-growth/v1, stamped 936b2d3a…; `harness/growth_v1.py`; recorded
   `runs/growth-v1/growth-v1.json`): rerun from `download/meshes.zip` and the extracted movies. **All 32,999
   values identical**, including the recorded outcome (G1 FAIL). 65 s, 1.0 GB peak. The recorded file was set
   aside before the run and restored after it in the box's copy.

These are reproductions of recorded runs, not new evidence; they remain candidate outputs, withheld from the
researcher (§15.3).
