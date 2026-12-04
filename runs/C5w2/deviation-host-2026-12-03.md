# organoid-c5-windows/v2: deviation recorded before the run (2026-12-03)

**Protocol:** `protocol/organoid-c5-windows-v2.md`, stamped 2026-11-28, SHA-256 `d6cc346de48fb99ffeb401f3bf734b84216f99cf9e2eab1798612fe334b2cd10`.
- Re-checked 2026-12-03: the protocol file still matches its stamp.
- The four scripts it names still match the hashes written in it: `make_c5w2_fixture.py` `175ce338…`, `c5w2_app_win.py` `f6f51c29…`, `run_c5w2.ps1` `16da1581…`, `grade_c5w2.py` `0bfbcc92…`.

**Decision:** on 2026-12-03 the owner wrote "start Organoid Windows Server run on DLBOX99". This ends the 2026-11-28 pause for this run (OrganoidProject.md §15.16) and chooses the host.

## What deviates, and why

| Protocol says | What happens instead | Why |
| --- | --- | --- |
| "The VM runs on DLBOXT430" (Rules) | The VM runs on **DLBOX99PU164** | DLBOXT430's drive is failing (§15.16, `incident/`). DLBOX99PU164's SSD was checked on 2026-12-03 and is healthy. |
| "the VM, Python 3.9.13 and the venv installed under v1 (reused)" | A **new VM**, with Python 3.9.13 and the venv **reinstalled** | v1's VM disk stays on DLBOXT430, and copying it off a failing drive is not trusted. |

## How the replacement is held to v1

- **VM:** the same `harness/start.sh` (q35, KVM, 4 vCPU, 8 GB, 60 GB qcow2, OVMF, VNC on 127.0.0.1 only, reached over SSH).
- **Windows ISO:** downloaded directly on DLBOX99PU164 and accepted only if it matches v1's:
  - SHA-256 `3e4fa6d8507b554856fc9ca6079cc402df11a8b79344871669f0251535255325`;
  - 5,044,094,976 bytes.
- **Windows edition:** Windows Server 2022 Standard Evaluation (Desktop Experience), as in v1.
- **Python 3.9.13:** the same installer, checked by MD5 against python.org and by its Authenticode signature, via `harness/setup.ps1` as in v1.
- **Packages:** the app's pinned requirements with setuptools 74.1.2, which is v1's recorded deviation, unchanged.
- **Gate before the run:**
  - The new `pip freeze` is compared with v1's (`runs/C5w/results.zip` → `pip-freeze.txt`).
  - **Any difference stops the work before C5 v2 runs.** It is recorded here and goes to the owner; it is never adjusted to match.

## What does not change

The application commit and its shipped binaries, the model, the F10 fixture and its hashes, the resample fields (1, 1, 0.5), the driver, the grader and every check and grade rule in v2. The input is synthetic only. The VM is reached by VNC over SSH only.

**DLBOX99PU164 usage:** no other GPU or heavy jobs run on it while the VM runs. The nnU-Net measurements there finished before this record was written.

## Record of execution

To be filled in as each step happens, with its time:
- ISO hash result;
- Windows install;
- setup transcript;
- `pip freeze` comparison;
- the run;
- the grade.

### 2026-12-03 23:27 UTC: Windows ISO

Downloaded on DLBOX99PU164 from Microsoft's evaluation link (`go.microsoft.com/fwlink/p/?LinkID=2195280`) into `~/winvm/`:
- 5,044,094,976 bytes;
- SHA-256 `3e4fa6d8507b554856fc9ca6079cc402df11a8b79344871669f0251535255325`;
- `sha256sum -c` result: OK.

Identical to v1's ISO.

### 2026-12-04 01:05 UTC: Windows install started

- **VM:** `harness/start.sh install` on DLBOX99PU164 (`~/winvm`, script SHA-256 `6c32716a…`). VNC on 127.0.0.1:5902 only; its password file is mode 600.
- **Setup choices:** English (United States), US keyboard, **Windows Server 2022 Standard Evaluation (Desktop Experience)**, as in v1.
- **Licence:** the Microsoft Software License Terms were accepted on the owner's explicit instruction.
- **Disk:** Custom install onto the empty 60 GB virtual disk. Copying files.
- **01:15 UTC:** Windows setup finished and rebooted to *Customize settings*. The owner sets the Administrator password over VNC; it is not recorded anywhere here.
- **01:47 UTC:** DLBOX99PU164's Wi-Fi dropped (the owner reported it); the box did not reboot (up 13 h 18 m). The VM kept running (pid 13750) and is unchanged at *Customize settings*, with nothing typed. Wi-Fi power saving is on (`wifi.powersave = 3`), signal 55 % on 5 GHz.

### 2026-12-04 02:07 UTC: bundle and setup

- **Owner:** set the Administrator password at DLBOX99PU164 itself and signed in. The password is not recorded here.
- **Bundle:** rebuilt on DLBOX99PU164 with v1's recipe:
  - 3DCellScope `git archive` at `50ec709f`;
  - StarDist `python_3D_demo.zip` from stardist-models v0.1, SHA-256 `ea05831e…9f90` OK;
  - the app's `requirements.txt` converted from UTF-16 to UTF-8 (96 lines);
  - `python-3.9.13-amd64.exe` from python.org, MD5 `e7062b85…eca` OK;
  - v1's F8 fixtures and driver.
- **Manifest:** 226 files, the same count as v1. `bundle.zip` SHA-256 `b0e15434a4355a65db27515e8fc24d8c63bc6c9563fa24cd99736fbd6aa362d9`.
- **Setup script:** `harness/setup_only_c5w2.ps1` (SHA-256 `35e4bde02b15cc9ed6138f177d3c1073c8f498fc7f923436fe12482f4deeb577`).
  - It is v1's `setup.ps1` with the "run the app" step and its outputs removed. Nothing else is changed, so **v1's app step is not run on the new VM.**
  - The same hash was shown by `Get-FileHash` inside the VM.
- **Serving:** `serve.py` on the box's loopback (8088 GET, 8089 PUT), reached from the VM as 10.0.2.2.

### 2026-12-04 02:13 UTC: setup finished; the pip freeze gate PASSED

- **Setup steps** (transcript): all 226 bundle files matched the manifest; the installer's MD5 matched and its Authenticode signature was valid (Python Software Foundation); Python 3.9.13 installed; venv created; setuptools 74.1.2 and the pinned requirements installed; `pip freeze` recorded.
- **Records:** `runs/C5w2/setup-dlbox99/` (`setup-results.zip`, SHA-256 `9a127d8a…`, with `pip-freeze.txt`, `pip-log.txt` and `setup-transcript.txt`).
- **Gate:** the new `pip freeze` against v1's (`runs/C5w/results.zip` → `pip-freeze.txt`): **96 against 96 packages, identical**.
- **Next:** C5 v2 runs as stamped, with `harness/run_c5w2.ps1` in the new VM.
- **02:14 UTC:** `run_c5w2.ps1` fetched into the VM; `Get-FileHash` in the VM showed `16da1581…41fe3c`, matching the protocol. Run started.

### 2026-12-04 02:15 UTC: C5 v2 run and grade

**Run** (`c5w2-transcript.txt`):
- Started 2026-12-03T18:14:27-08:00 in the VM.
- Input checks all **ok**: `F10_nuclei_C1.tif` and `F10_nuclei_C2.tif` `bda04a4d…`; `c5w2_app_win.py` `f6f51c29…`.
- The app step ran once: exit code 0, ended 18:14:58 (31 s). Prediction took 4.8 s, on CPU.
- `pip-freeze-v2.txt` is still identical to v1's (96 packages).
- Results: `runs/C5w2/run-dlbox99/results-v2.zip`, SHA-256 `8db08f805c37aefbff0970f912265fde60bdaa62089ff04d71ce88a3c30bac17`.

**Grade:** `harness/grade_c5w2.py` (`0bfbcc92…`, unchanged) → `run-dlbox99/grade.json` (`7a5d88267e3fe51e…`).

| Check | Grade | Detail |
| --- | --- | --- |
| C5r-1 Runs | **correct** | One nuclei mask (128³, uint16) and one per-object table written |
| C5r-2 Table against its own mask | **correct**, conclusive | 132 mask IDs with 127 distinct voxel counts; 132 table rows; no missing, extra or duplicate rows; whole-number IDs. Voxel counts and `volume_um3` (× 0.064 µm³) agree as the protocol requires. The driver's table equals the export. |
| C5r-3 Calibration used | **correct** | Applied (0.4, 0.4, 0.4) µm |

**Recorded, not graded:**
- The app predicted **132 objects for F10's 20 truth nuclei**. All 20 are matched at IoU ≥ 0.5, so there are 112 extra detections.
- The GUI's default resample was (0.5, 0.5, 1); the protocol's (1, 1, 0.5) was used.

**What this settles, within v2's scope:** on its intended platform, 3DCellScope's per-object table accurately describes the mask the app itself produced, including the physical volume at a non-unit voxel size. It does not settle detection quality (132 against 20), nor the separate direct-mask failure modes the protocol lists under "What v2 cannot settle".
- **02:22 UTC:** the owner, watching the VM's PowerShell window at DLBOX99PU164, confirmed it ended with "DONE: results sent".
