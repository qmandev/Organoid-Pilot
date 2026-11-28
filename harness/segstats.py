"""OrganoidProject.md §12.4 Phase 3 cross-check: Slicer's Segment Statistics (ITK shape statistics via
LabelmapSegmentStatisticsPlugin, VTK closed-surface statistics) on Tile 1 t45, against Organoid Measure.
Both read the same label map, loaded by Organoid Measure (calibration from the TIFF). Recorded, not graded:
there is no frozen tolerance between these implementations yet (§14.3)."""
import csv, json, os, sys
import numpy as np
import slicer
H = os.path.expanduser("~/organoid-pilot")
sys.path.insert(0, H + "/SlicerOrganoidAnalysis/OrganoidMeasure")
import OrganoidMeasure as om
D = H + "/data/zenodo-7544194/extracted/unseen-data"
OUT = H + "/runs/segstats"; os.makedirs(OUT, exist_ok=True)
res = {}
for kind in ("dna", "membrane"):
    slicer.mrmlScene.Clear()
    logic = om.OrganoidMeasureLogic()
    img, lab = logic.load(f"{D}/images/Tile_1_t45.tif", f"{D}/mosaics/Tile_1_t45_{kind}-mosaic.tif", "packed-rgb")
    _, ours_csv, _ = logic.measure(lab, OUT)
    ours = {int(r["id"]): r for r in csv.DictReader(open(ours_csv))}
    seg = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", f"{kind}-seg")
    slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(lab, seg)
    seg.CreateClosedSurfaceRepresentation()
    smoothing = seg.GetSegmentation().GetConversionParameter("Smoothing factor")
    import SegmentStatistics
    ss = SegmentStatistics.SegmentStatisticsLogic()
    p = ss.getParameterNode()
    p.SetParameter("Segmentation", seg.GetID())
    p.SetParameter("ScalarVolume", img.GetID())
    for k in ("LabelmapSegmentStatisticsPlugin.enabled", "ClosedSurfaceSegmentStatisticsPlugin.enabled"):
        p.SetParameter(k, "True")
    for k in ("surface_area_mm2", "roundness", "flatness", "elongation", "principal_moments", "centroid_ras",
              "feret_diameter_mm", "obb_diameter_mm"):
        p.SetParameter(f"LabelmapSegmentStatisticsPlugin.{k}.enabled", "True")
    ss.computeStatistics()
    st = ss.getStatistics()
    rows = []
    s = seg.GetSegmentation()
    for i in range(s.GetNumberOfSegments()):
        sid = s.GetNthSegmentID(i)
        label = int(s.GetSegment(sid).GetLabelValue()) if hasattr(s.GetSegment(sid), "GetLabelValue") else int(s.GetSegment(sid).GetName().split("_")[-1])
        o = ours[label]
        g = lambda key: st.get((sid, key))
        rows.append({
            "id": label,
            "voxels_ours": int(o["voxels"]), "voxels_slicer": g("LabelmapSegmentStatisticsPlugin.voxel_count"),
            "volume_um3_ours": float(o["voxel_volume_um3"]),
            "volume_um3_slicer_labelmap": g("LabelmapSegmentStatisticsPlugin.volume_mm3") * 1e9,
            "volume_um3_slicer_closed_surface": g("ClosedSurfaceSegmentStatisticsPlugin.volume_mm3") * 1e9,
            "area_um2_ours_mc": float(o["mc_area_um2"]),
            "area_um2_slicer_labelmap_itk": (g("LabelmapSegmentStatisticsPlugin.surface_area_mm2") or float("nan")) * 1e6,
            "area_um2_slicer_closed_surface": g("ClosedSurfaceSegmentStatisticsPlugin.surface_mm2") * 1e6,
            "elongation_ours": float(o["elongation"]), "elongation_slicer": g("LabelmapSegmentStatisticsPlugin.elongation"),
            "flatness_ours": float(o["flatness"]), "flatness_slicer": g("LabelmapSegmentStatisticsPlugin.flatness"),
            "roundness_slicer": g("LabelmapSegmentStatisticsPlugin.roundness"),
            "sphericity_ours": float(o["sphericity_voxel_mc"]),
        })
    rows.sort(key=lambda r: r["id"])
    def rel(a, b): return abs(a - b) / abs(b)
    res[kind] = {
        "closed_surface_smoothing_factor": smoothing,
        "objects": len(rows),
        "voxels_identical": all(r["voxels_ours"] == r["voxels_slicer"] for r in rows),
        "volume_max_rel_diff_labelmap": max(rel(r["volume_um3_ours"], r["volume_um3_slicer_labelmap"]) for r in rows),
        "elongation_max_rel_diff": max(rel(r["elongation_ours"], r["elongation_slicer"]) for r in rows),
        "flatness_max_rel_diff": max(rel(r["flatness_ours"], r["flatness_slicer"]) for r in rows),
        "area_ratio_ours_over_itk": [round(r["area_um2_ours_mc"] / r["area_um2_slicer_labelmap_itk"], 4) for r in rows],
        "area_ratio_ours_over_closed_surface": [round(r["area_um2_ours_mc"] / r["area_um2_slicer_closed_surface"], 4) for r in rows],
        "rows": rows,
    }
json.dump(res, open(OUT + "/segstats.json", "w"), indent=1, default=float)
slicer.app.exit(0)
