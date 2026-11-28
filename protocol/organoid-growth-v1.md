# organoid-growth/v1 — first real growth series from DM3D mesh tracks (written before the run)

Inputs: Zenodo 7544194 meshes.zip (dna and membrane .bmf per tile), the binned movies (0.3476 µm isotropic, verified
in organoid-calib/v3-v4), and unseen-data's single-frame t45 meshes (full resolution, 0.1738 µm). Tiles 1, 3, 4, 5, 6.
Time axis: TimeAxis(11, "min", numbering_base=1, source="Smith et al. 2023, Appendix D"): DM3D frame index k is movie
frame index k, at 11·k min; "t45" is index 44. Physical frame: DM3D's convention (§13.6) with each binned movie's own
calibration and shape.

- G1 Frame and calibration: for every t45 track (unseen-data, full-resolution calibration), the movie track of the same
  name at frame index 44 is closed, its mesh volume is within 2 % and its centroid within 1 µm of the t45 track's.
  Pass if every t45 track matches. A track name missing from the movie is reported, not counted as a match.
- G2 Series (recorded, not graded): per track, closed-mesh volume against time in minutes; frames missing inside a
  track's span listed as gaps, never filled; centroid step distance per frame (µm). No identity thresholds are
  applied: they are the researcher's (§15.13).
- G3 Count (recorded): tracks with a mesh per frame.
Outcome: the series is reported in physical units only for tiles whose G1 passes.
