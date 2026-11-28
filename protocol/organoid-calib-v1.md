# Protocol `organoid-calib/v1`: image calibration and mesh alignment, Zenodo 7544194

Written 2026-11-26 after unpacking and reading the files' shapes and calibration tags, before any comparison below is computed. Answers OrganoidProject.md §11.4's gate ("confirm each binned image's pixel size against the full-resolution images before any overlay or measurement"). Tile 2 is excluded throughout (§11.6), at the user's instruction.

## Inputs (`data/zenodo-7544194/extracted/`, archives verified against Zenodo's MD5)

- Full resolution: `unseen-data/images/Tile_{1,3,4,5,6}_t45.tif` (ZCYX, uint8, ImageJ calibration), their `mosaics/*_{dna,membrane}-mosaic.tif` (ZYX RGB) and `meshes/*_{dna,membrane}.bmf`.
- Binned: `tutorial-data/tile_3-sample.tif` (TZCYX, 6 frames), the only binned image downloaded.
- Calibration is read from each TIFF's own tags: x and y from XResolution and YResolution (pixels per micron, ImageJ `unit=microns`), z from ImageJ `spacing`.

## Checks

**K1, binned against full resolution (Tile 3).** Ratio of the tutorial image's voxel size to `Tile_3_t45`'s, per axis; and the two images' physical extents (voxel count × voxel size), per axis.
- Pass: each ratio is 2 within 1e-4, and each extent agrees within one binned voxel (0.35 µm).
- A ratio of 1 with half the voxel count (the factor-2 failure in §11.4) fails.

**K2, meshes onto their own images (Tiles 1, 3, 4, 5, 6; DNA and membrane).** Each mesh's vertices are mapped to physical image coordinates with DM3D's convention at `381cb8a`, using that image's own size and calibration (`SCALE` = largest physical extent; `offsets` = 0.5 × extent / `SCALE`; physical = (normalised + offsets) × `SCALE`). Two measures are taken per mesh file:
- the fraction of vertices inside the image volume;
- the fraction of vertices within 1.0 µm of a non-zero voxel of the matching mosaic (DNA mesh → DNA mosaic; membrane → membrane), where non-zero means any of the three channels.

Pass per file: ≥ 99 % inside and ≥ 90 % within 1.0 µm.

**K3, sensitivity of K2.** The same measures with the calibration halved and doubled.
- K2 is conclusive only if both wrong calibrations fall below the pass line.
- If a wrong calibration also passes, K2 is reported **inconclusive** for that file, not passed.

## Reading the outcome

- **Calibration confirmed:** K1 passes and every K2 file passes conclusively.
- **Calibration error:** any K2 file fails while a wrong calibration (K3) passes, or K1 fails.
- **Inconclusive:** anything else, reported as such.

Tolerances are not changed after results are seen. The mosaics' provenance (manual or curated) remains unstated by the dataset (§11.3); this check concerns alignment, not label quality.
