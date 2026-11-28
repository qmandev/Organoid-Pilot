# Protocol `organoid-calib/v2`: image calibration and mesh alignment, Zenodo 7544194

Written 2026-11-26, superseding v1 (stamped 11:19 UTC) before either was run. v1's K3 scaled all three axes by the same factor; DM3D's normalised coordinates are relative to the image's own extent, so a uniform error cancels in an overlay on that image, and K3 could never be sensitive. A uniform error does change every physical measurement (by the factor, cubed for volume), and that is what K1 guards. v2 replaces K3 with errors that do not cancel. Originally written after unpacking and reading the files' shapes and calibration tags, before any comparison below is computed. Answers OrganoidProject.md §11.4's gate ("confirm each binned image's pixel size against the full-resolution images before any overlay or measurement"). Tile 2 is excluded throughout (§11.6), at the user's instruction.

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

**K3, sensitivity of K2.** The same measures with two calibration errors that do not cancel:
- (a) z spacing replaced by 1.0 µm while x and y stay correct (the TIFF-reader default found in §13);
- (b) the x and z axes swapped when mapping vertices to the image.

K2 is conclusive for a file only if both errors fall below the pass line. If either also passes, K2 is reported **inconclusive** for that file, not passed.

**K4, physical scale of a uniform error (arithmetic, recorded).** For one file, the mean vertex distance from the mesh centroid with the calibration as read and with it doubled. The doubled value must be exactly 2× (a uniform error is invisible in the overlay but doubles lengths and multiplies volume by 8).

## Reading the outcome

- **Calibration confirmed:** K1 passes and every K2 file passes conclusively.
- **Calibration error:** K1 fails, or any K2 file fails while its calibration as read is the one under test.
- **Inconclusive:** anything else, reported as such.

Tolerances are not changed after results are seen. The mosaics' provenance (manual or curated) remains unstated by the dataset (§11.3); this check concerns alignment, not label quality.
