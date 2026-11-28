# organoid-c5-revised/v1 — 3DCellScope's application end to end (written before the run)

Why revised: C5 as written (organoid-local/v1 README) asks for F1, F2, F3 "through the app". The app cannot take
given masks: it always segments with a StarDist model, and its own model (DeepStar3D) is not publicly available
(no repository release; the paper says it ships inside the company's Windows executable). The user chose
(2026-11-27) to run the app with StarDist's public 3D demo model (BSD-3; stardist-models v0.1
python_3D_demo.zip, SHA-256 ea05831e…9f90) added through the app's own model folder mechanism.

Environment: the app's pinned requirements.txt on Python 3.9.13 (uv), DLBOXT430, CPU. The pipeline is called as
the GUI's processFile() calls it (process/processManager.predict_file_global), with the GUI's default parameters
except the model; any parameter set differently is logged.

Inputs: F8a (ImageJ TIFF, voxel z,y,x = 2.0, 0.5, 0.25 µm), F8b (plain TIFF, x/y in cm, no z), F8c (OME-TIFF).
All three hold F1's image: one bright cuboid 12 × 5 × 4 µm.

Checks and grades (correct / wrong / refused / not run, as organoid-local/v1):
- C5r-1 Runs: the pipeline completes and writes a nuclei mask and a per-object table for each input. Not graded
  on the number of objects: the demo model was not trained on this image.
- C5r-2 Table against its own mask: for every object in the app's table, its volume equals Organoid Measure's
  voxel volume of the same ID in the app's own exported mask at the TRUE calibration (2.0, 0.5, 0.25) µm,
  within 1e-6 relative. Correct if all match; wrong if any differs (the record states by what factor).
- C5r-3 Calibration used: the voxel size the app applied for each input, recorded (truth 2.0, 0.5, 0.25).
  F8b's z is unknown: correct only if the app refuses or reports it unknown; a silent default is wrong.
