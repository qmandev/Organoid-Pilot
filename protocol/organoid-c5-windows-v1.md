# organoid-c5-windows/v1 — 3DCellScope's application end to end on Windows (written before the run)

Why: organoid-c5-revised/v1 crashed on Linux in non-maximum suppression (8 vs 9 arguments): the repository's C
source and its shipped Windows binaries disagree, so the published sources cannot run on Linux (§15.10). This run
uses the shipped Windows binaries unmodified, as the application is distributed.

Unchanged from organoid-c5-revised/v1 (stamped 2d39f46e…): the application (quantacell/3DcellScope at
50ec709fe51ce21f30781d790eceae4da9aa7f01, `git archive`, nothing compiled or patched), the model (StarDist's
public 3D demo, python_3D_demo.zip, SHA-256 ea05831e…9f90, user's choice 2026-11-27), the inputs (F8a, F8b, F8c,
each as <stem>_C1.tif with an identical _C2.tif, the app's naming rule), the driver (the app's own openFolder(),
imageSelected(), model folder and processFile(); only the folder dialog is answered and modal message boxes are
logged instead of shown), the GUI's default parameters except the model, and the checks and grades C5r-1, C5r-2,
C5r-3, word for word.

Environment: Windows Server 2022 Standard Evaluation (Desktop Experience), QEMU/KVM VM on DLBOXT430, 4 vCPU, 8 GB,
CPU only. Python 3.9.13 from python.org's Windows installer (MD5 e7062b85…eca, as published; Authenticode
signature checked). The app's pinned requirements.txt (as UTF-8) installed with pip into a venv, after
setuptools==74.1.2 (the same recorded deviation as v1: the requirements leave it unpinned and the app imports
pkg_resources). Every input file's SHA-256 is checked in the VM against a manifest made on the box. pip freeze
and the app's console output are kept.

Grading: C5r-2 compares the app's table with Organoid Measure's voxel volume of the app's own exported mask at the
true calibration, computed on the box after the run. Nothing about the run's outputs is changed to make a check
pass; a crash is recorded as a crash.
