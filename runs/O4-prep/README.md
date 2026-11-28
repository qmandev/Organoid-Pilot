# O4 — prepared for the researcher's review (OrganoidTracker 07a379a)

What is ready (no researcher input used):
1. **Three ways to store a missed detection**, each a native .aut of fixture F5 (a division, and track C
   missing at time point 5). OrganoidTracker refuses a link across a missing time point (§13.3, O2), so the lab
   must choose one. Open each in OrganoidTracker (File → Load tracking data) and decide:
   - `R1_split.aut` — two tracks; the later starts "unsure". Simple; the cell's identity across the gap is lost.
   - `R2_interpolated.aut` — an inserted t5 position flagged `interpolated: true`, linked normally. Identity kept;
     the flag is the only thing distinguishing it from an observation, so every analysis must honour it.
   - `R3_partner.aut` — two tracks whose ends name each other (`gap_partner`). Identity recoverable; not shown by
     the GUI as a link.
   All three were saved and re-read: the markers and flags survive (`gap-representations.json`).
2. **Resolution must be entered by hand, and checked** (`resolution.json`). OrganoidTracker's TIFF loader:
   - refuses ("No image resolution set") files without micron ImageJ calibration, including the binned movies
     and Zenodo 4419984's DPI-calibrated files — enter x, y, z and the frame interval in the Edit menu;
   - **reports y = x** for ImageJ files whose x and y pixel sizes differ (`y_res[1] / x_res[0]`, line 124);
     check y after loading any anisotropic-xy file;
   - **divides `finterval` by 60 regardless of `tunit`**: a file stating 2 min loads as 0.033 min.
   - For the binned movies: x = y = z = 0.34762 µm (organoid-calib/v3-v4); **the frame interval is not in the
     files** and must come from the authors or the paper.

Still for the researcher (O4 itself): a known acquisition with a division and a missed detection, reviewed in the
GUI, and the chosen representation. No tracking model is used or downloaded.
