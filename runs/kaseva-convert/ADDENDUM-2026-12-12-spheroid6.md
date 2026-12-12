# Addendum to record.json: spheroid 6 stays converted (owner decision, 2026-12-12)

`record.json` is not edited. This note records the owner's decision on spheroid 6, which the conversion accepted
at the edge of the paper's range.

- **Decision: keep spheroid 6 converted.** The back-calculated in-plane spacing at the original 1024 px,
  0.404 / 4 = 0.101 µm, rounds to 0.10 µm at the precision of the paper's reported upper endpoint (Kaseva et al.
  2022, Datasets, https://pmc.ncbi.nlm.nih.gov/articles/PMC9306214/). That makes it consistent at the reported
  precision. It is not proof that the value lies within an exact ≤ 0.100 µm bound.
- **The rule as run was not an exact bound.** `harness/convert_kaseva.py` compares in-plane ÷ 4 *rounded to two
  decimals* with 0.07–0.10, and z rounded to two decimals with 1.01. Spheroid 6 meets that rule as written, so it is
  not recorded as "calibration gate not met". Had the rule required an exact upper bound, it would be: converted,
  gate not met, and excluded from physical-length validation.
- **Spacing unchanged.** The store keeps the NRRD's own values, (z, y, x) = (1.007, 0.404, 0.404); nothing is clamped
  or rescaled.
- **Where the numbers and the unit come from:** the NRRD header supplies the spacing values but no unit. Micrometres
  are inferred from the paper, per spheroid, by the rule above, and given to the converter as `--nrrd-unit
  micrometre` (recorded as given by the user). The unit is **not independently verified**. The store's own metadata
  says only `micrometer`; this provenance lives in `record.json` (`unit_evidence`) and here.
- **Unaffected:** spheroid 2 stays held. Microtissue's Phase 4 spheroid case is spheroid 7 (0.372 / 4 = 0.093 µm),
  which is unchanged.
