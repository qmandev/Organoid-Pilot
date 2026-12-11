# SlicerOrganoidAnalysis (provisional name, not published)

OrganoidProject.md §12.4, Phase 1: a thin Slicer scripted module, `OrganoidMeasure`, over a pure-Python
core, `OrganoidMeasureLib`. Kept in the temporary private repository Organoid-Pilot (`~/organoid-pilot/`) until the owner, name,
licence and maintainer are decided (§12.4, §13.5). No data, weights or results belong in it.

- **What it does:** loads a calibrated 3D TIFF (ImageJ or OME) and its label map, refuses unknown units,
  a missing z spacing, an off-grid label map or narrowed labels, and measures each ID by the §14 draft
  definitions. It exports a CSV plus a `.sidecar.json` (inputs' hashes, decoding, calibration source,
  representation, algorithms, versions, border objects, refusal).
- **Definitions:** `organoid-defs/draft-1`, OrganoidProject.md §14, **not agreed with the researcher**.
  When they are frozen, `DEFINITIONS_VERSION` changes and the code follows.
- **Core tests (no Slicer):** `envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_core.py`
- **Lineage (`OrganoidMeasureLib/lineage.py`):** reads OrganoidTracker's native `.aut` (v2) into positions in µm,
  links, divisions and missed detections (interpolated, partner or unlinked start). Spacing and frame times come
  from the caller, never from the file; unmodelled content and per-frame offsets are refused. Tests:
  `envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_lineage.py`
- **Command line (no Slicer):**
  `python -m OrganoidMeasureLib IMAGE.tif LABELS.tif --decoding packed-rgb --out out.csv`
  (run with `OrganoidMeasure/` on `sys.path`).
- **In Slicer:** add `OrganoidMeasure/` to Additional module paths (Application Settings → Modules), restart,
  open Quantification → Organoid Measure. The first Load offers to install the pinned scikit-image 0.26.0
  and tifffile 2026.3.3 into Slicer's Python. The module's self-test (Reload and Test) builds F1's cuboid.
  Run in Slicer 5.12.4 (r34645): the self-test passes on the Mac (`~/Applications/Slicer-5.12.4.app`, amd64
  under Rosetta) and on Linux, run headless with `xvfb-run` (DLBOXT430, then DLBOX99PU164, which replaced it); the
  interactive panel was run over VNC on DLBOXT430 (OrganoidProject.md §15.5-15.8, §15.21-15.23).
- **Calibration rule:** the module measures only label maps it loaded itself and tagged with the calibration
  it read, because Slicer gives an uncalibrated TIFF 1 mm spacing silently.
