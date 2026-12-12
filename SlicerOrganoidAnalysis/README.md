# SlicerOrganoidAnalysis (provisional name, not published)

Phase 1: a thin Slicer scripted module, `OrganoidMeasure`, over a pure-Python
core, `OrganoidMeasureLib`. Kept in Organoid-Pilot, a temporary shared repository (`~/organoid-pilot/`) until the owner, name,
licence and maintainer are decided. No data, weights or results belong in it.

- **What it does:** loads a calibrated 3D TIFF (ImageJ or OME) and its label map, refuses unknown units,
  a missing z spacing, an off-grid label map or narrowed labels, and measures each ID by the draft
  measurement definitions. It exports a CSV plus a `.sidecar.json` (inputs' hashes, decoding, calibration source,
  representation, algorithms, versions, border objects, refusal).
- **Definitions:** `organoid-defs/draft-1`, **not agreed with the researcher**.
  When they are frozen, `DEFINITIONS_VERSION` changes and the code follows.
- **Core tests (no Slicer):** `envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_core.py`
- **Lineage (`OrganoidMeasureLib/lineage.py`):** reads OrganoidTracker's native `.aut` (v2) into positions in µm,
  links, divisions and missed detections (interpolated, partner or unlinked start). Spacing and frame times come
  from the caller, never from the file; unmodelled content and per-frame offsets are refused. Tests:
  `envs/harness/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_lineage.py`
- **Command line (no Slicer):**
  `python -m OrganoidMeasureLib IMAGE.tif LABELS.tif --decoding packed-rgb --out out.csv`
  (run with `OrganoidMeasure/` on `sys.path`).
- **TIFF to OME-Zarr (`OrganoidMeasureLib/convert.py`):** writes a calibrated 3D TIFF and its label maps as one
  NGFF 0.5 store: the image at full resolution with its channels, in micrometres, and each label map under
  `labels/<name>` (uint32 IDs on the image's grid). It uses the module's own calibration and label rules, so it
  refuses what the module refuses: a missing or unknown voxel size, labels off the image's grid or narrowed,
  several time points without `--time-index`, and an existing output. Every value and the spacing are read back
  before the store is kept, and `OUT.conversion.json` records the input hashes, calibration and checks:
  `python -m OrganoidMeasureLib.convert IMAGE.tif OUT.ome.zarr --labels dna=DNA.tif --decoding packed-rgb`
  (run with `OrganoidMeasure/` on `sys.path`). The image, or a label map, may also be a **folder of per-slice
  TIFFs** (one 2D plane per file, one channel, one time point), ordered by the one number in the file names, which
  must run without gaps or repeats. z spacing comes from the slices' ImageJ `spacing`, or else only from
  `--z-spacing-um`, recorded as given by the user; it is never defaulted:
  `python -m OrganoidMeasureLib.convert SLICES/ OUT.ome.zarr --labels cells=LABEL_SLICES/ --z-spacing-um 2.0`.
  It converts one time point per run and writes no time-series store. A **3D NRRD** (`.nrrd`, attached header,
  raw or gzip, axis-aligned grid) is read by `OrganoidMeasureLib/nrrd.py`: the unit comes from its `space units`,
  or else only from `--nrrd-unit`, recorded as given by the user; oblique or flipped axes, detached data and 4D files
  are refused:
  `python -m OrganoidMeasureLib.convert IMAGE.nrrd OUT.ome.zarr --labels nuclei=LABELS.nrrd --nrrd-unit micrometre`. Tests: `envs/measure/bin/python -I SlicerOrganoidAnalysis/OrganoidMeasure/Testing/test_convert.py`.
  The measuring module then reads the store and `OUT.ome.zarr/labels/<name>` as it reads any OME-Zarr input.
- **In Slicer:** add `OrganoidMeasure/` to Additional module paths (Application Settings → Modules), restart,
  open Quantification → Organoid Measure. The first Load offers to install the pinned scikit-image 0.26.0
  and tifffile 2026.3.3 into Slicer's Python. The module's self-test (Reload and Test) builds F1's cuboid.
  Run in Slicer 5.12.4 (r34645): the self-test passes on the Mac (`~/Applications/Slicer-5.12.4.app`, amd64
  under Rosetta) and on Linux, run headless with `xvfb-run` (DLBOXT430, then DLBOX99PU164, which replaced it); the
  interactive panel was run over VNC on DLBOXT430.
- **Calibration rule:** the module measures only label maps it loaded itself and tagged with the calibration
  it read, because Slicer gives an uncalibrated TIFF 1 mm spacing silently.
