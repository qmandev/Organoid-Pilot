"""Read-only inspection of Zenodo 7544194's unpacked TIFFs: shape, dtype, calibration tags."""
import sys
from pathlib import Path
import tifffile
root = Path(sys.argv[1])
for p in sorted(root.rglob("*.tif")):
    with tifffile.TiffFile(p) as t:
        s = t.series[0]
        tg = t.pages[0].tags
        xr = tg["XResolution"].value if "XResolution" in tg else None
        yr = tg["YResolution"].value if "YResolution" in tg else None
        ij = t.imagej_metadata or {}
        print(f"{p.relative_to(root)} | shape {s.shape} axes {s.axes} {s.dtype} | XRes {xr} YRes {yr} unit-tag {tg['ResolutionUnit'].value if 'ResolutionUnit' in tg else None} "
              f"| ij spacing {ij.get('spacing')} unit {ij.get('unit')} frames {ij.get('frames')} channels {ij.get('channels')} slices {ij.get('slices')} | ome {bool(t.ome_metadata)}")
