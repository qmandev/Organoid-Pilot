# organoid-calib/v3 — Zenodo 7544194 binned movies against full resolution (written before the run)

Closes §13.6's open item: binned-images.zip's six movies were never checked. v2 checked only the tutorial sample.

For each tile movie in binned-images.zip that has a full-resolution t45 image here (Tiles 1, 3, 4, 5, 6; Tile 2
excluded, as in v2):
- B1 Calibration: binned voxel size (z, y, x), read from the TIFF's own ImageJ metadata, equals 2× the
  full-resolution voxel size within 1e-4 relative on each axis; units microns. A missing z spacing or unit is a fail.
- B2 Extent: physical extent of the binned frame equals the full-resolution extent within one binned voxel per axis.
- B3 Same frame, same place: the binned movie's frame 45 (0-based index 45 if the movie has ≥ 46 frames; the frame
  whose name/metadata says t45 otherwise; recorded) is compared with the full-resolution t45 image reduced by 2×2×2
  block means. Correct if the Pearson correlation at zero shift is ≥ 0.95 and higher than at any shift of ±1
  binned voxel along any single axis.
- B4 Time: the movie's frame interval and unit, recorded as read; not graded.

Outcome: pass if B1-B3 pass for every tile checked; anything else is reported per tile, not averaged away.
