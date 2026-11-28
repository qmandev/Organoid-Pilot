"""Small synthetic source-level probes; no models, GUI, or dataset downloads.

Extract exact function bodies to avoid loading unrelated GUI/ML dependencies.
Dependency stand-ins are explicitly identified in each probe.
"""
import ast
import logging
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import SimpleITK as sitk
import scipy
import skimage
from scipy.ndimage import zoom
from skimage.transform import resize

ROOT = Path(__file__).parent


def extract(path, name, namespace, class_name=None):
    tree = ast.parse((ROOT / path).read_text())
    body = tree.body
    if class_name:
        body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == class_name).body
    node = next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / path), "exec"), namespace)
    return namespace[name]


print("Environment", {"numpy": np.__version__, "pandas": pd.__version__,
                      "SimpleITK": sitk.Version_VersionString(), "scipy": scipy.__version__,
                      "skimage": skimage.__version__})

shape = extract("3DcellScope/process/StatisticsForGui.py", "getShapeFeaturesFromArray",
                {"np": np, "pd": pd, "sitk": sitk})
labels = np.zeros((12, 12, 12), dtype=np.uint16)
labels[1:4, 1:4, 1:4] = 1
labels[7:10, 7:10, 7:10] = 7
result = shape(sitk.GetImageFromArray(labels), dx=1, dy=1, dz=1)
assert result["cell_Id"].tolist() == [1.0]
print("3DCellScope sparse labels: input [1,7]; reported", result["cell_Id"].tolist())

cube = np.zeros((12, 12, 12), dtype=np.uint16)
cube[2:10, 2:10, 2:10] = 1
reported = shape(sitk.GetImageFromArray(cube), dx=0.5, dy=1, dz=3)
physical = sitk.GetImageFromArray(cube)
physical.SetSpacing((0.5, 1, 3))
oracle = sitk.LabelShapeStatisticsImageFilter()
oracle.Execute(physical)
assert not np.isclose(reported.iloc[0]["elongation"], oracle.GetElongation(1))
print("3DCellScope anisotropic cube: reported elongation", reported.iloc[0]["elongation"],
      "spacing-aware same-library control", oracle.GetElongation(1),
      "reported roundness", reported.iloc[0]["roundness"],
      "control roundness", oracle.GetRoundness(1),
      "volume", reported.iloc[0]["volume_um3"], "control volume", oracle.GetPhysicalSize(1))

tiff_spacing = extract("3DcellScope/process/fileManager.py", "readTiffVoxelSize", {"TiffFile": object})
fake_tiff = SimpleNamespace(imagej_metadata=None, pages=[SimpleNamespace(tags={
    "XResolution": SimpleNamespace(value=(10000, 1)),
    "YResolution": SimpleNamespace(value=(10000, 1)),
    "ResolutionUnit": SimpleNamespace(value=3),  # TIFF centimetre unit
})])
print("3DCellScope TIFF metadata stand-in: 10000 pixels/cm, returned ZYX", tiff_spacing(fake_tiff),
      "rather than XY=1 micrometre; Z unprovided")

captured = []


def fake_predict(data, model_path):
    captured.append(np.isfinite(data).all())
    out = np.zeros(data.shape, dtype=np.uint32)
    out.flat[0] = 40000
    return out


predict = extract("tapenade/src/tapenade/segmentation/_segment.py", "predict_stardist", {
    "np": np, "resize": resize,
    "change_array_pixelsize": lambda array, **kwargs: array,
    "segment_stardist": fake_predict,
})
with np.errstate(divide="ignore", invalid="ignore"):
    output = predict(np.zeros((3, 3, 3)), "not-a-model", (1, 1, 1))
assert not captured[-1] and output.flat[0] == -25536
print("Tapenade wrapper, stub predictor: constant image finite at predictor =", captured[-1],
      "; label 40000 returns", output.flat[0], "; dtype", output.dtype)

rescale = extract("tapenade/src/tapenade/preprocessing/_array_rescaling.py", "_change_array_pixelsize",
                  {"np": np, "zoom": zoom})
ramp = np.broadcast_to(np.arange(5, dtype=float), (2, 2, 5)).copy()
out = rescale(ramp, (1, 1, 1), (1, 1, 0.5))
print("Tapenade rescale x ramp:", out[0, 0].tolist(),
      "; last samples original x=4 at output index=9, not x=4.5")

slicer_file = "SlicerOMEZarr/OMEZarr/OMEZarr.py"
level = extract(slicer_file, "selectLevel", {}, "OMEZarrLogic")
chosen = level(SimpleNamespace(volumeBytes=lambda image: image),
               SimpleNamespace(images=[1024, 512]), 100)
assert chosen == 1
print("SlicerOMEZarr level selection: budget=100 bytes, sizes=[1024,512], chooses", chosen,
      "whose 512 bytes exceed budget")
units = extract(slicer_file, "unitScaleToMm", {
    "SPATIAL_DIMS": ("x", "y", "z"), "LENGTH_UNIT_TO_MM": {"micrometer": 0.001}, "logging": logging,
}, "OMEZarrLogic")
assert units(SimpleNamespace(axes_units={"x": "unknown", "y": "unknown", "z": "unknown"})) == {
    "x": 1., "y": 1., "z": 1.}
print("SlicerOMEZarr unknown units: accepted with factor 1.0 and warning")

class DummyNode:
    def CreateDefaultDisplayNodes(self):
        pass


node = DummyNode()
settings = SimpleNamespace(get=lambda key, default: default, LABELS_AS_SEGMENTATION="labels")
scene = SimpleNamespace(GenerateUniqueName=lambda name: name, AddNewNodeByClass=lambda *args: node)
ns = {"np": np, "slicer": SimpleNamespace(mrmlScene=scene), "Settings": settings,
      "isLabelStore": lambda path: True}
label_loader = extract(slicer_file, "loadLabelStore", ns, "OMEZarrLogic")
image_loader = extract(slicer_file, "loadImage", ns, "OMEZarrLogic")
label_image = SimpleNamespace(dims=("t", "z", "y", "x"),
                              data=np.array([np.full((2, 2, 2), i) for i in (11, 22, 33)], dtype=np.uint16))
ms = SimpleNamespace(images=[label_image], root_attributes={"image-label": {"colors": []}})
selected = []
cls = SimpleNamespace(
    regionIjkToRas=lambda *args: (np.eye(4), "assumed-LPS"),
    defaultNodeName=lambda path: "probe", lengthUnit=lambda image: "micrometer",
    fillVolumeNode=lambda n, im, t, c, *args: selected.append(int(im.data[t, 0, 0, 0])),
    setNodeAttributes=lambda *args: None, colorTableFromImageLabel=lambda *args: None,
    applyDisplayUnits=lambda *args: None)
cls.loadLabelStore = lambda *args, **kwargs: label_loader(cls, *args, **kwargs)
image_loader(cls, "fake-label-store", level=0, timeIndex=2, multiscales=ms)
assert selected == [11]
print("SlicerOMEZarr label path with stub MRML: requested timeIndex=2 (label33), loaded label", selected[0])
print("All probe assertions reproduced the reported behaviors; not full application qualification.")
