import json, os, numpy as np, slicer, OMEZarr
H = os.path.expanduser("~/organoid-pilot"); store = H + "/runs/S4/F4.ome.zarr"
nodes = OMEZarr.OMEZarrLogic.loadImage(store, timeIndex=2, labels=True)
out = [{"name": n.GetName(), "class": n.GetClassName(), "time_attr": n.GetAttribute("OMEZarr.TimeIndex"),
        "ids_or_values": sorted({int(v) for v in np.unique(slicer.util.arrayFromVolume(n)) if v})} for n in nodes if n.IsA("vtkMRMLVolumeNode")]
json.dump(out, open(H + "/runs/S4/S4-image-vs-labels.json", "w"), indent=1)
slicer.app.exit(0)
