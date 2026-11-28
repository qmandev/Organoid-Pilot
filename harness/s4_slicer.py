"""S4 (organoid-local/v1 lab check; truth in ~/organoid-pilot/README.md, fixed before this run):
SlicerOMEZarr at 0b7e1b9 in Slicer 5.12.4. F4 as an OME-Zarr image with its labels as an
image-label group; load time point 2's labels; load the image as a sequence.
Truth: labels {2, 3} at t2, not {1}; sequence times 10, 15, 20 min."""
import json, os, shutil, traceback
import numpy as np
import slicer
H = os.path.expanduser("~/organoid-pilot")
OUT = H + "/runs/S4"; os.makedirs(OUT, exist_ok=True)
res = {"check": "S4", "slicer": f"{slicer.app.applicationVersion} r{slicer.app.revision}",
       "extension": "SlicerOMEZarr 0b7e1b943f13d78504ed58f17f5e4ba4c9f9c48d (audited snapshot, module path)"}
try:
    slicer.util.pip_install("ngff-zarr[remote]==0.53.0")
    import importlib.metadata as md, ngff_zarr as nz
    res["ngff_zarr"] = md.version("ngff-zarr")
    T = json.load(open(H + "/fixtures/MANIFEST.json"))["truth"]["F4"]
    f4 = np.load(H + "/fixtures/F4_time_labels.npy")
    res["fixture_ids_per_t"] = T["ids_per_t"]
    store = OUT + "/F4.ome.zarr"
    shutil.rmtree(store, ignore_errors=True)
    kw = dict(dims=["t", "z", "y", "x"],
              scale={"t": T["time_scale_min"], **dict(zip("zyx", T["spacing_zyx_um"]))},
              translation={"t": T["time_translation_min"], **dict(zip("zyx", T["origin_zyx_um"]))},
              axes_units={"t": "minute", **{d: "micrometer" for d in "zyx"}})
    nz.to_ngff_zarr(store, nz.to_multiscales(nz.to_ngff_image(f4.astype(np.uint8), **kw), scale_factors=[]))
    lab = store + "/labels/cells"
    nz.to_ngff_zarr(lab, nz.to_multiscales(nz.to_ngff_image(f4.astype(np.uint32), **kw), scale_factors=[]))
    # The labels group and the image-label marker (NGFF 0.5), written by hand: ngff-zarr writes images.
    with open(store + "/labels/zarr.json", "w") as f:
        json.dump({"zarr_format": 3, "node_type": "group", "attributes": {"ome": {"version": "0.5", "labels": ["cells"]}}}, f)
    zj = json.load(open(lab + "/zarr.json"))
    zj["attributes"]["ome"]["image-label"] = {"version": "0.5", "source": {"image": "../../"}}
    json.dump(zj, open(lab + "/zarr.json", "w"))
    import OMEZarr
    L = OMEZarr.OMEZarrLogic
    res["label_groups_seen"] = OMEZarr.labelGroupNames(store)

    # Step 1: time point 2 with its labels.
    slicer.mrmlScene.Clear()
    nodes = L.loadImage(store, timeIndex=2, labels=True)
    maps = [n for n in nodes if n.IsA("vtkMRMLLabelMapVolumeNode")]
    res["t2_label_nodes"] = [n.GetName() for n in maps]
    ids = sorted({int(v) for n in maps for v in np.unique(slicer.util.arrayFromVolume(n)) if v})
    res["t2_label_ids"] = ids
    res["t2_label_time_attr"] = [n.GetAttribute("OMEZarr.TimeIndex") for n in maps]
    res["S4a_grade"] = "correct" if ids == [2, 3] else ("wrong" if maps else "not run: no label map loaded")

    # Step 2: the image as a sequence.
    slicer.mrmlScene.Clear()
    nodes = L.loadImage(store, labels=False, timeMode="sequence")
    seqs = slicer.util.getNodesByClass("vtkMRMLSequenceNode")
    res["sequences"] = [{"name": s.GetName(), "unit": s.GetIndexUnit(),
                         "values": [s.GetNthIndexValue(i) for i in range(s.GetNumberOfDataNodes())]} for s in seqs]
    vals = res["sequences"][0]["values"] if seqs else []
    try:
        times = [float(v) for v in vals]
    except ValueError:
        times = vals
    res["S4b_times"] = times
    res["S4b_grade"] = ("correct" if times == [10.0, 15.0, 20.0] and res["sequences"][0]["unit"] in ("minute", "min")
                        else ("wrong" if seqs else "not run: no sequence created"))
except Exception:
    res["exception"] = traceback.format_exc()
json.dump(res, open(OUT + "/S4.json", "w"), indent=1, default=str)
slicer.app.exit(0)
