# organoid-calib/v4 — B3 with the frame numbering corrected (written before the run)

Supersedes v3's B3 only. v3 took "t45" as 0-based frame index 45 and B3 failed on all five tiles (r 0.86-0.91,
flat across shifts). A diagnostic on Tiles 1 and 6 (not a grade; runs/calib-v3/calib-v3-frame-diagnostic.json)
found frame index 44 matches full t45 at r = 0.997: the dataset's time points are 1-based. This version is
written after that diagnostic, so Tiles 1 and 6 are not independent evidence; Tiles 3, 4 and 5 are.

- B3' Same frame, same place: binned movie frame index 44 (= t45, 1-based), channel 0, against the full-resolution
  t45 image (channel 0) reduced by 2×2×2 block means. Correct if Pearson r at zero shift is ≥ 0.95 and higher than
  at any shift of ±1 binned voxel along any single axis. Same tiles (1, 3, 4, 5, 6), same code as v3 otherwise.
- B1, B2 as v3 (already run; not repeated). Outcome: pass if B3' passes for every tile; reported per tile.
