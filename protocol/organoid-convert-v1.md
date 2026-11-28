# Protocol `organoid-convert/v1`: TIFF to OME-Zarr conversion gate on real data (Zenodo 7544194, Tile 1)

Written 2026-11-26, before the conversion below is run. Implements OrganoidProject.md §11.6 item 3 ("TIFF to OME-Zarr, verified numerically, before SlicerOMEZarr is evaluated on this data") and §9.3, with the converter SlicerOMEZarr itself requires (ngff-zarr ≥ 0.52.0; 0.53.0 installed, as in check S1).

## Inputs

`data/zenodo-7544194/extracted/unseen-data/`:
- `images/Tile_1_t45.tif`: ZCYX, 2 channels (DNA, membrane), uint8, ImageJ calibration in microns;
- `mosaics/Tile_1_t45_dna-mosaic.tif` and `Tile_1_t45_membrane-mosaic.tif`: ZYX RGB, uint8.

Calibration comes from the image's own tags: x and y from XResolution and YResolution, z from ImageJ `spacing`. Origin is 0, because the files carry none.

**The label decoding is an assumption, stated here.** Inspection before this protocol found the mosaic's colours are (0, 0, k): 13 values plus black in the DNA mosaic. They are read as packed IDs, `label = 65536·R + 256·G + B`, with black as background. Whether the dataset's authors intended exactly this is not documented. The check records the IDs found, and whether each forms one connected piece, without grading either.

## Checks

**V1, image.** The image is written as one OME-Zarr image (single scale level), with:
- dims (c, z, y, x);
- scale and units micrometre for z, y and x from the calibration;
- translation 0.

It is then read back. Pass if all of these hold:
- every voxel value is identical, per channel;
- dims are exactly (c, z, y, x);
- the z, y and x scale equal the calibration within 1e-12 relative;
- translations are 0;
- the units are micrometre;
- the dtype is uint8.

**V2, labels (DNA and membrane mosaics).** Decoded to uint32 labels, written as OME-Zarr images with dims (z, y, x) on the image's grid, and read back. Pass if all of these hold:
- the read-back labels are identical to the decoded ones;
- the shape equals the image's spatial shape;
- scale, translation and units equal the image's;
- the set of IDs and each ID's voxel count are unchanged.

**V3, physical position.** For each label, its centroid in micrometres is computed twice: from the TIFF calibration and the decoded array, and from the read-back OME-Zarr metadata and array. Pass if every centroid agrees within 1e-9 relative.

**Recorded, not graded:**
- the NGFF version written;
- the store's size on disk;
- the IDs and their count per mosaic;
- each ID's number of 26-connected pieces;
- the number of mesh tracks in the matching `.bmf` (as a consistency note against the label count);
- elapsed time and peak memory.

## Outcome

- **Pass:** V1, V2 (both mosaics) and V3 all pass.
- **Fail:** anything else; the failing measure and values are reported.

A pass means the conversion preserves values and geometry for this tile. It does not mean SlicerOMEZarr loads it correctly in Slicer: that is the lab's S4. Tolerances are not changed after results are seen.
