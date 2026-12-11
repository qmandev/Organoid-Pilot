# Measurement definitions, draft 1 (`organoid-defs/draft-1`)

**Status: a draft to agree with the researcher, not a frozen protocol.** Organoid Measure labels every output
with this version. Once the open items below are decided, the definitions get a new version, are frozen, and the
code follows. Only then are any tool's outputs compared with the researcher's reference.

## Objects and frame

- **Objects measured:** a **nucleus** is one ID in the DNA label map; a **cell** is one ID in the membrane label
  map. A nucleus count is not a cell count, and neither is an organoid measurement.
- **Not covered:** the whole organoid and its lumen. Zenodo 7544194 has no labels for either.
  **Open:** are organoid-level measures needed, and from which labels?
- **Frame and units:** image-local, in micrometres, origin 0 (the files carry none). Voxel size comes from the
  image's own calibration: x and y from XResolution and YResolution, z from ImageJ `spacing`, or OME
  PhysicalSizeX/Y/Z.
- **Missing or unknown units:** a missing z spacing, or an unknown unit, stops the measurement. It is never
  defaulted: the tool checks found two tools that default it silently.
- **Label decoding:** stated with each result. Zenodo 7544194's mosaics pack IDs as colours,
  ID = 65536·R + 256·G + B, with 0 as background.

## Definitions

| Measure | Definition | Notes |
| --- | --- | --- |
| Voxel volume | voxels with the ID × voxel volume (µm³) | Exact for the label map as given. |
| Mesh volume | enclosed volume of the closed native DM3D mesh, summed as signed tetrahedra, in the image's physical frame | Closed meshes only; otherwise refused, not estimated. Never mixed with voxel volume. |
| Mesh surface area | sum of triangle areas of the native mesh, unsmoothed | The measurement mesh, never a simplified display mesh. |
| Voxel surface area | marching cubes at level 0.5 on the object's binary mask, spacing applied, unsmoothed (scikit-image, pinned) | Voxel-face counts are not used: their staircase overstates area. **Known bias:** this reads 7-9 % high (see the questions, item 5). |
| Sphericity | Ψ = π^(1/3)·(6V)^(2/3)/A, with V and A from the **same** representation: mesh with mesh, or voxel volume with marching-cubes area | Reported per representation. Smoothing raises Ψ, so none is applied. It inherits any area error. |
| Elongation, flatness | from the principal moments of the object's voxel coordinates in µm (spacing applied first): √(λ1/λ2) and √(λ2/λ3), largest first | Principal diameters are reported sorted, never labelled x, y or z. |
| Count | distinct IDs. An ID in several pieces is one object, with its number of pieces reported | Two membrane IDs in Tile 1 are in two pieces. |
| Border objects | an object with any voxel on the image's outer faces is flagged | Proposed: counted, but excluded from shape measures. **Open.** |
| Growth | not defined for the first pilot | Needs time-specific labels and the identity rules in the questions, items 1-3. |

## Proposed tolerances

**Software correctness, on synthetic fixtures** (these test the code, not biology):
- voxel volume and counts exact;
- mesh volume and area of an analytic closed mesh within 1e-6 relative;
- marching-cubes area of a sphere of radius ≥ 10 voxels within 3 % of 4πr². **This fails** with the definition
  above (the 7-9 % bias); the choice between another estimator and another tolerance is the researcher's;
- elongation of a digitised ellipsoid within 10 %.

**Agreement between representations on real data** (mesh against voxel volume, mesh against marching-cubes
area): reported per object, with no pass line until the researcher sets one. **Open.** The size seen on
Zenodo 7544194 can inform it, but it must not be chosen after seeing candidate tools' outputs.

**Against the researcher's reference:** set by the researcher before the comparison is unblinded. **Open.**

## Every result records

- the input files' hashes and the label decoding;
- the calibration and where it came from;
- the representation (mesh or voxel);
- the algorithm and its pinned version;
- whether the object touches the border;
- any refusal, and its reason.

## Decisions needed from the researcher

1. Which objects matter (nucleus, cell, organoid), and whether lumen is needed.
2. Mesh or voxel as the primary representation for volume and area, or both reported; and the surface-area
   estimator.
3. The border-object policy.
4. How an ID in several pieces is treated.
5. Tolerances for agreement between representations and with the reference.
6. Which tiles form the comparison set. Proposed: Tiles 1, 3, 4, 5 and 6 at t45. Tile 2 is excluded because its
   other frames trained the dataset authors' models.
