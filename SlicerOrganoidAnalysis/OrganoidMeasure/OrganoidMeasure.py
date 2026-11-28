"""OrganoidMeasure: a thin Slicer scripted module over OrganoidMeasureLib.

OrganoidProject.md §12.4 Phase 1: load a calibrated 3D image and its label
map, measure each object by the §14 draft definitions, and export a table
with a sidecar (units, grid, algorithm, versions). No AI dependency.

Calibration is never taken from a volume Slicer loaded by itself: Slicer
gives an uncalibrated TIFF a 1 mm spacing without complaint, the silent
default §13 found in other tools. So this module loads the TIFFs itself
(reading ImageJ or OME calibration, refusing when z or the unit is unknown),
tags the nodes with the calibration it read, and measures only tagged label
maps. MRML lengths are millimetres; results are reported in micrometres.
"""

from __future__ import annotations

import json
import os
import sys

import qt
import slicer
import vtk
from slicer.ScriptedLoadableModule import (ScriptedLoadableModule, ScriptedLoadableModuleLogic,
                                           ScriptedLoadableModuleTest, ScriptedLoadableModuleWidget)

sys.path.insert(0, os.path.dirname(__file__))

# The versions the reference harness uses (OrganoidProject.md §12.1 step 3).
PINNED = {"skimage": "scikit-image==0.26.0", "tifffile": "tifffile==2026.3.3"}
CAL_ATTR = "OrganoidMeasure.calibration"


class OrganoidMeasure(ScriptedLoadableModule):
    def __init__(self, parent):
        ScriptedLoadableModule.__init__(self, parent)
        parent.title = "Organoid Measure"
        parent.categories = ["Quantification"]
        parent.contributors = ["SlicerOrganoidAnalysis contributors (provisional; OrganoidProject.md §12.4)"]
        parent.helpText = (
            "Measures each labelled object (nucleus or cell) in a calibrated 3D image: voxel volume, "
            "marching-cubes surface area, sphericity, principal diameters, elongation, flatness, pieces "
            "and border contact, in micrometres. Definitions: OrganoidProject.md §14, a draft not yet "
            "agreed with the researcher. Research use only; not a validated measurement.")
        parent.acknowledgementText = "Synthetic fixtures and Zenodo 7544194 (CC BY 4.0) were used in testing."


def ensure_dependencies(ask: bool = True) -> bool:
    """Import scikit-image and tifffile, offering to install the pinned versions."""
    missing = []
    for mod, spec in PINNED.items():
        try:
            __import__(mod)
        except ImportError:
            missing.append(spec)
    if not missing:
        return True
    if ask and not slicer.util.confirmOkCancelDisplay(
            "Organoid Measure needs " + ", ".join(missing) + " in Slicer's Python. Install now?"):
        return False
    slicer.util.pip_install(" ".join(missing))
    return True


class OrganoidMeasureWidget(ScriptedLoadableModuleWidget):
    def setup(self):
        ScriptedLoadableModuleWidget.setup(self)
        self.logic = OrganoidMeasureLogic()
        form = qt.QFormLayout()
        box = qt.QGroupBox("Inputs")
        box.setLayout(form)
        self.layout.addWidget(box)

        # Source: calibrated TIFFs, or OME-Zarr stores (OrganoidProject.md §15.5-15.6).
        self.sourceKind = qt.QComboBox()
        self.sourceKind.addItems(["TIFF", "OME-Zarr"])
        form.addRow("Source", self.sourceKind)
        self.imagePath = qt.QLineEdit()
        self.labelPath = qt.QLineEdit()
        self.imageLabel, self.labelLabel = qt.QLabel("Image TIFF (calibrated)"), qt.QLabel("Label TIFF")
        for edit, title in ((self.imagePath, self.imageLabel), (self.labelPath, self.labelLabel)):
            row = qt.QHBoxLayout()
            row.addWidget(edit)
            b = qt.QPushButton("…")
            b.clicked.connect(lambda _=False, e=edit: self.choosePath(e))
            row.addWidget(b)
            form.addRow(title, row)
        self.decoding = qt.QComboBox()
        self.decoding.addItems(["integer", "packed-rgb"])
        self.decodingLabel = qt.QLabel("Label decoding")
        form.addRow(self.decodingLabel, self.decoding)
        self.timeIndex = qt.QSpinBox()
        self.timeIndex.setRange(-1, 100000)
        self.timeIndex.setValue(-1)
        self.timeIndex.setSpecialValueText("none (no time axis)")
        self.timeLabel = qt.QLabel("Time index")
        form.addRow(self.timeLabel, self.timeIndex)
        self.budgetMB = qt.QSpinBox()
        self.budgetMB.setRange(0, 1000000)
        self.budgetMB.setSuffix(" MB")
        self.budgetMB.setSpecialValueText("no limit (full resolution)")
        self.budgetLabel = qt.QLabel("Memory budget")
        form.addRow(self.budgetLabel, self.budgetMB)
        self.outDir = qt.QLineEdit(os.path.expanduser("~/organoid-pilot/runs/ui"))   # never the bare home folder
        form.addRow("Output folder", self.outDir)

        self.loadButton = qt.QPushButton("Load")
        self.measureButton = qt.QPushButton("Measure and export")
        self.measureButton.enabled = False
        self.layout.addWidget(self.loadButton)
        self.layout.addWidget(self.measureButton)

        # DM3D meshes over the loaded label map, placed through its own matrix.
        mform = qt.QFormLayout()
        mbox = qt.QGroupBox("DM3D meshes (optional)")
        mbox.setLayout(mform)
        self.layout.addWidget(mbox)
        self.meshPath = qt.QLineEdit()
        mrow = qt.QHBoxLayout()
        mrow.addWidget(self.meshPath)
        mb = qt.QPushButton("…")
        mb.clicked.connect(lambda _=False: self.meshPath.setText(
            qt.QFileDialog.getOpenFileName(None, "Choose a DM3D mesh file", "", "DM3D meshes (*.bmf)") or self.meshPath.text))
        mrow.addWidget(mb)
        mform.addRow("Mesh file (.bmf)", mrow)
        self.meshButton = qt.QPushButton("Load meshes and check overlay")
        self.meshButton.enabled = False
        mform.addRow(self.meshButton)

        self.status = qt.QLabel("")
        self.status.wordWrap = True
        self.layout.addWidget(self.status)
        self.layout.addStretch(1)

        self.sourceKind.currentIndexChanged.connect(self.onSourceKind)
        self.loadButton.clicked.connect(self.onLoad)
        self.measureButton.clicked.connect(self.onMeasure)
        self.meshButton.clicked.connect(self.onLoadMeshes)
        self.labelNode = None
        self.models = []
        self.onSourceKind()

    @property
    def isZarr(self) -> bool:
        return self.sourceKind.currentText == "OME-Zarr"

    def onSourceKind(self, *_):
        z = self.isZarr
        self.imageLabel.text = "Image store (.ome.zarr)" if z else "Image TIFF (calibrated)"
        self.labelLabel.text = "Label store (.ome.zarr)" if z else "Label TIFF"
        for w in (self.decoding, self.decodingLabel):
            w.visible = not z                         # OME-Zarr labels are integer IDs
        for w in (self.timeIndex, self.timeLabel, self.budgetMB, self.budgetLabel):
            w.visible = z

    def choosePath(self, edit):
        if self.isZarr:                               # a store is a folder
            path = qt.QFileDialog.getExistingDirectory(None, "Choose an OME-Zarr store", "")
        else:
            path = qt.QFileDialog.getOpenFileName(None, "Choose a TIFF", "", "TIFF (*.tif *.tiff)")
        if path:
            edit.setText(path)

    def say(self, text: str, refused: bool = False):
        self.status.setStyleSheet("color: #c0392b; font-weight: bold;" if refused else "")
        self.status.text = text

    def onLoad(self):
        if not ensure_dependencies():
            return self.say("Not loaded: the pinned Python packages are needed.", refused=True)
        try:
            if self.isZarr:
                t = None if self.timeIndex.value < 0 else self.timeIndex.value
                budget = self.budgetMB.value * 1024 * 1024 or None
                image, labels = self.logic.load_omezarr(self.imagePath.text, self.labelPath.text,
                                                        time_index=t, budget_bytes=budget)
            else:
                image, labels = self.logic.load(self.imagePath.text, self.labelPath.text, self.decoding.currentText)
        except Exception as e:
            return self.say(f"Refused: {e}", refused=True)
        for m in self.models:
            slicer.mrmlScene.RemoveNode(m)
        self.models = []
        self.labelNode = labels
        slicer.util.setSliceViewerLayers(background=image, label=labels, fit=True)
        cal = json.loads(labels.GetAttribute(CAL_ATTR))
        self.measureButton.enabled = True
        self.meshButton.enabled = True
        self.say(f"Loaded. Voxel size (z, y, x) {cal['spacing_zyx_um']} µm, from {cal['source']}.")

    def onLoadMeshes(self):
        try:
            for m in self.models:
                slicer.mrmlScene.RemoveNode(m)
            self.models = self.logic.load_meshes(self.meshPath.text, self.labelNode)
            ov = self.logic.check_overlay(self.models, self.labelNode)
        except Exception as e:
            return self.say(f"Refused: {e}", refused=True)
        inside = min(o["inside"] for o in ov) if ov else 0.0
        near = min(o["near"] for o in ov) if ov else 0.0
        ok = bool(ov) and inside == 1.0 and near >= 0.99
        os.makedirs(self.outDir.text, exist_ok=True)
        out = os.path.join(self.outDir.text, f"{self.labelNode.GetName()}--{os.path.basename(self.meshPath.text)}-overlay.json")
        with open(out, "w") as f:
            json.dump({"bmf": self.meshPath.text, "label_node": self.labelNode.GetName(),
                       "criterion": "every vertex inside the image and >= 99 % within 1 um of a labelled voxel",
                       "pass": ok, "meshes": ov}, f, indent=1)
        slicer.app.layoutManager().setLayout(slicer.vtkMRMLLayoutNode.SlicerLayoutFourUpView)
        for m in self.models:                          # outlines in the slice views as well as in 3D
            d = m.GetDisplayNode()
            if d:
                d.SetVisibility2D(True)
                d.SetSliceIntersectionThickness(2)
        view = slicer.app.layoutManager().threeDWidget(0).threeDView()
        view.resetFocalPoint()                         # a 50 µm object in a default 3D view is invisible
        view.resetCamera()
        msg = (f"{len(ov)} meshes placed. Lowest share inside the image {inside:.1%}; lowest within 1 µm of a label "
               f"{near:.1%}. Overlay {'consistent' if ok else 'NOT consistent'} with the labels. Record: {out}.")
        self.say(msg, refused=not ok)

    def onMeasure(self):
        try:
            table, csv_path, meta = self.logic.measure(self.labelNode, self.outDir.text)
        except Exception as e:
            return self.say(f"Refused: {e}", refused=True)
        slicer.app.layoutManager().setLayout(slicer.vtkMRMLLayoutNode.SlicerLayoutFourUpTableView)
        slicer.app.applicationLogic().GetSelectionNode().SetActiveTableID(table.GetID())
        slicer.app.applicationLogic().PropagateTableSelection()
        border = meta["border_objects"]
        self.say(f"{meta['objects']} objects measured ({len(border)} touching the border). "
                 f"Table and sidecar: {csv_path}. Definitions: {meta['definitions']}.")


class OrganoidMeasureLogic(ScriptedLoadableModuleLogic):
    def load(self, image_path: str, label_path: str, decoding: str):
        """Load both TIFFs with their calibration read and checked; return (image, labels) nodes."""
        import numpy as np
        import tifffile
        from OrganoidMeasureLib import check_same_grid, decode, read_tiff_calibration, read_tiff_zyx, sha256

        cal = read_tiff_calibration(image_path)
        img = read_tiff_zyx(image_path)                                  # by the file's own axes; channel 0
        lab = decode(read_tiff_zyx(label_path, keep_samples=(decoding == "packed-rgb")), decoding)
        try:
            lab_cal = read_tiff_calibration(label_path)
        except Exception:
            lab_cal = None
        check_same_grid(cal, lab_cal or cal, img.shape, lab.shape)

        inputs = {"image": {"path": image_path, "sha256": sha256(image_path)},
                  "labels": {"path": label_path, "sha256": sha256(label_path)}}
        return self._add_nodes(img, lab, cal, decoding, inputs, os.path.splitext(os.path.basename(label_path))[0])

    def load_omezarr(self, image_store: str, label_store: str, time_index=None, budget_bytes=None):
        """Load an OME-Zarr image (channel 0) and label store, refusing as OrganoidMeasureLib.omezarr does."""
        from OrganoidMeasureLib import decode
        from OrganoidMeasureLib.omezarr import check_aligned, check_label_level, open_multiscale

        im = open_multiscale(image_store, time_index=time_index, budget_bytes=budget_bytes, channel=0)
        lb = open_multiscale(label_store, time_index=time_index, level=im.level)
        check_aligned(im, lb)
        check_label_level(lb)
        inputs = {"image": {"path": image_store, "store": "OME-Zarr", "level": im.level, "time": im.time},
                  "labels": {"path": label_store, "store": "OME-Zarr", "level": lb.level}}
        base = os.path.basename(os.path.normpath(label_store)).replace(".ome.zarr", "")
        return self._add_nodes(im.array, decode(lb.array, "integer"), im.calibration, "integer", inputs, base)

    def _add_nodes(self, img, lab, cal, decoding, inputs, base):
        import numpy as np

        spacing_mm = [s / 1000.0 for s in reversed(cal.spacing_zyx_um)]          # (x, y, z) mm
        origin_mm = [o / 1000.0 for o in reversed(cal.origin_zyx_um)]
        tag = json.dumps({**cal.as_dict(), "decoding": decoding, "inputs": inputs,
                          "shape_zyx": list(lab.shape)})
        nodes = []
        for arr, cls, name in ((img, "vtkMRMLScalarVolumeNode", base + " image"),
                               (lab.astype(np.int32 if lab.max() < 2**31 else np.int64), "vtkMRMLLabelMapVolumeNode", base)):
            node = slicer.mrmlScene.AddNewNodeByClass(cls, name)
            slicer.util.updateVolumeFromArray(node, np.ascontiguousarray(arr))
            node.SetSpacing(spacing_mm)
            node.SetOrigin(origin_mm)
            node.SetAttribute(CAL_ATTR, tag)
            nodes.append(node)
        return nodes[0], nodes[1]

    def load_meshes(self, bmf_path: str, label_node):
        """DM3D meshes as model nodes, placed through the label map's own IJK→RAS matrix.

        Vertices go DM3D normalised → physical µm (DM3D's convention, from the
        calibration read at load) → voxel index → RAS by the node's matrix, so
        the overlay is exactly as right or wrong as the scene's geometry.
        """
        import numpy as np
        from OrganoidMeasureLib import Calibration, Refusal
        from OrganoidMeasureLib.mesh import load_bmf, to_physical

        if label_node is None or not label_node.GetAttribute(CAL_ATTR):
            raise Refusal("meshes are placed only on a label map Organoid Measure loaded")
        tag = json.loads(label_node.GetAttribute(CAL_ATTR))
        cal = Calibration(tuple(tag["spacing_zyx_um"]), tuple(tag["origin_zyx_um"]))
        m = vtk.vtkMatrix4x4()
        label_node.GetIJKToRASMatrix(m)
        ijk_to_ras = np.array([[m.GetElement(r, c) for c in range(4)] for r in range(4)])
        sp, org = np.asarray(cal.spacing_zyx_um), np.asarray(cal.origin_zyx_um)
        models = []
        for k, name, frame, vn, tri in load_bmf(bmf_path):
            idx_zyx = (to_physical(vn, cal, tag["shape_zyx"]) - org) / sp
            ijk = np.c_[idx_zyx[:, ::-1], np.ones(len(idx_zyx))]
            ras = (ijk_to_ras @ ijk.T).T[:, :3]
            pts = vtk.vtkPoints()
            for p in ras:
                pts.InsertNextPoint(*p)
            cells = vtk.vtkCellArray()
            for t in tri:
                cells.InsertNextCell(3)
                for v in t:
                    cells.InsertCellPoint(int(v))
            poly = vtk.vtkPolyData()
            poly.SetPoints(pts)
            poly.SetPolys(cells)
            node = slicer.modules.models.logic().AddModel(poly)
            node.SetName(f"{os.path.basename(bmf_path)} track {k} ({name}) t{frame}")
            node.SetAttribute("OrganoidMeasure.mesh", json.dumps({"bmf": bmf_path, "track": k, "frame": frame}))
            models.append(node)
        return models

    def check_overlay(self, models, label_node, within_um: float = 1.0):
        """For each model, the share of vertices inside the image and within `within_um` of a labelled
        voxel, computed back through the label node's RAS→IJK matrix (§13.6's K2, in Slicer's frame)."""
        import numpy as np
        from scipy import ndimage

        tag = json.loads(label_node.GetAttribute(CAL_ATTR))
        lab = slicer.util.arrayFromVolume(label_node)
        dist = ndimage.distance_transform_edt(lab == 0, sampling=tag["spacing_zyx_um"])
        m = vtk.vtkMatrix4x4()
        label_node.GetRASToIJKMatrix(m)
        ras_to_ijk = np.array([[m.GetElement(r, c) for c in range(4)] for r in range(4)])
        out = []
        for node in models:
            ras = slicer.util.arrayFromModelPoints(node)
            ijk = (ras_to_ijk @ np.c_[ras, np.ones(len(ras))].T).T[:, :3]
            idx = np.rint(ijk[:, ::-1]).astype(int)
            inside = np.all((idx >= 0) & (idx < np.array(lab.shape)), axis=1)
            near = np.zeros(len(idx), bool)
            ii = idx[inside]
            near[inside] = dist[ii[:, 0], ii[:, 1], ii[:, 2]] <= within_um
            mp = vtk.vtkMassProperties()
            mp.SetInputData(node.GetPolyData())
            mp.Update()
            out.append({"model": node.GetName(), "inside": float(inside.mean()), "near": float(near.mean()),
                        "vtk_volume_um3": mp.GetVolume() * 1e9, "vtk_area_um2": mp.GetSurfaceArea() * 1e6})
        return out

    def measure(self, label_node, out_dir: str):
        """Measure a label map this module loaded; export CSV and sidecar; return (table, csv, meta)."""
        import numpy as np
        from OrganoidMeasureLib import Calibration, Refusal, measure
        from OrganoidMeasureLib.export import sidecar, write

        if label_node is None or not label_node.GetAttribute(CAL_ATTR):
            raise Refusal("this label map was not loaded by Organoid Measure, so its calibration is unknown")
        tag = json.loads(label_node.GetAttribute(CAL_ATTR))
        spacing_um = tuple(s * 1000.0 for s in reversed(label_node.GetSpacing()))
        if not np.allclose(spacing_um, tag["spacing_zyx_um"], rtol=1e-9):
            raise Refusal(f"the node's spacing {spacing_um} µm no longer matches the calibration read "
                          f"{tag['spacing_zyx_um']} µm; reload")
        cal = Calibration(tuple(tag["spacing_zyx_um"]), tuple(tag["origin_zyx_um"]), tag["source"])
        rows = measure(slicer.util.arrayFromVolume(label_node), cal)
        m = vtk.vtkMatrix4x4()
        label_node.GetIJKToRASMatrix(m)
        meta = sidecar(inputs=tag["inputs"], decoding=tag["decoding"], calibration=cal.as_dict(), rows=rows,
                       extra={"slicer_ijk_to_ras": [[m.GetElement(r, c) for c in range(4)] for r in range(4)],
                              "label_node": label_node.GetName()})
        os.makedirs(out_dir, exist_ok=True)
        csv_path, _ = write(rows, meta, os.path.join(out_dir, label_node.GetName() + "-measures.csv"))
        table = slicer.util.loadTable(str(csv_path))
        return table, str(csv_path), meta


class OrganoidMeasureTest(ScriptedLoadableModuleTest):
    """Runs inside Slicer: a synthetic cuboid with F1's geometry, through the module's own path."""

    def runTest(self):
        slicer.mrmlScene.Clear()
        self.test_cuboid()

    def test_cuboid(self):
        import tempfile

        import numpy as np
        import tifffile

        self.assertTrue(ensure_dependencies(ask=False))
        sp = (2.0, 0.5, 0.25)                                 # F1's spacing (z, y, x), µm
        mask = np.zeros((10, 14, 20), np.uint8)
        mask[2:8, 2:12, 2:18] = 1                             # 6 × 10 × 16 voxels = 12 × 5 × 4 µm
        tmp = tempfile.mkdtemp()
        img, lab = os.path.join(tmp, "img.tif"), os.path.join(tmp, "lab.tif")
        tifffile.imwrite(img, mask * 200, imagej=True, resolution=(1 / sp[2], 1 / sp[1]),
                         metadata={"spacing": sp[0], "unit": "micron", "axes": "ZYX"})
        tifffile.imwrite(lab, mask.astype(np.uint16) * 40000)
        logic = OrganoidMeasureLogic()
        _, labels = logic.load(img, lab, "integer")
        table, csv_path, meta = logic.measure(labels, tmp)
        self.assertEqual(meta["objects"], 1)
        self.assertEqual(table.GetCellText(0, 0), "40000")                  # ID kept, not narrowed
        vol = float(table.GetCellText(0, 2))
        self.assertAlmostEqual(vol, 240.0, places=6)
        elong = float(table.GetCellText(0, 8))
        self.assertLess(abs(elong - 2.4) / 2.4, 0.10)
        self.assertTrue(os.path.exists(csv_path.replace(".csv", ".sidecar.json")))
        # Uncalibrated: refused, never defaulted.
        tifffile.imwrite(img, mask * 200)
        with self.assertRaises(Exception):
            logic.load(img, lab, "integer")
        self.delayDisplay("Organoid Measure: cuboid test passed")
