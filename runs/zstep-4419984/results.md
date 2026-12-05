# organoid-zstep-4419984/v1 — results (2026-12-04, DLBOX99PU164, inside Slicer 5.12.4's Python)

Protocol stamped 2026-12-04T19:53:08Z (SHA-256 90ef4455…51a5b2). Script harness/zstep_check.py, SHA-256 a355ccbd…859ab
after deviation 1 (RGB reading only; recorded before any result was read; the three single-channel files' results
are identical under both scripts). Inputs: the four approved files, MD5 and size checked against Zenodo
(SHA-256 in inputs-sha256.txt). Time points: first, middle, last frame.

| File | r at t (first / middle / last) | Median r | Band (stamped) | z containment (first / last slice fraction, max) |
| --- | --- | --- | --- | --- |
| Figure_3-4_Organoid_blue_mPO_Hyperstack_0-48h (96 × 31 × 133 × 174) | 0.593 / 0.631 / 0.654 | **0.631** | **not consistent with 2.00 µm** | 0.00 / 0.00 — contained |
| SupplementaryFigure_8_SizeOscillationEvents_mPO_Organoid-1 (14 × 61 × 242 × 247; RGB, channels identical) | 0.592 / 0.593 / 0.559 | **0.592** | **not consistent with 2.00 µm** | 0.17 / 0.00 — contained |
| SupplementaryFigure_8_Rotation_mPO_Organoid-3 (19 × 38 × 125 × 136) | 1.006 / 0.662 / 0.608 | **0.662** | **not consistent with 2.00 µm** | 0.00 / 0.00 — contained |
| SupplementaryFigure_8_Rotation_mPO_Organoid-1 (11 × 37 × 157 × 155) | 1.172 / 1.264 / 1.273 | **1.264** | **consistent with 2.00 µm** | 0.00 / 0.20 at t0 (≈ the 0.20 line), then 0.17, 0.00 |

**Reading, within the protocol's limits:**
- No stack is cut off in z, so cropping does not explain the shallow depth of these files.
- Three of four files fall below every synthetic 2 µm case (min 1.06). Their medians (0.59–0.66) lie in the
  synthetic 4 µm range (0.54–0.81) and below the 3 µm minimum (0.70). That is not a measurement of the step, and
  the synthetic model is an assumption.
- One file (Rotation Organoid-1) is consistent with 2.00 µm. The four files were therefore probably not all
  exported the same way. For example, some could have been exported with every second plane, which would give a
  4 µm step; that is not established.
- Rotation Organoid-3's x width grows over time (12 → 20 µm) while its r falls. The organoid rotates; that file
  is the least clean of the four.

**Consequence:** the paper's 2.00 µm must not be applied to three of these files for any depth, volume or area.
4419984 stays import- and geometry-only (§11.6), and this check does not change that. Settling the real step
needs the authors (the Zenodo record names the corresponding author for the full stacks) or the original data;
that is the owner's call.
