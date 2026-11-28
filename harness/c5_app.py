"""organoid-c5-revised/v1 driver (protocol stamped before the run). Builds 3DCellScope's real window offscreen
(Xvfb), opens the input folder through the app's own openFolder() (only the folder dialog is answered), selects
each image with the app's imageSelected() (which reads its voxel size), adds StarDist's 3D demo model as the GUI's
'add model' does, and runs the app's own processFile(). Everything else stays at the GUI's defaults."""
import json, os, shutil, sys, traceback
from pathlib import Path
H = Path.home() / "organoid-pilot"
APP = H / "upstream/3DcellScope"
OUT = H / "runs/C5r"; shutil.rmtree(OUT, ignore_errors=True); (OUT / "inputs").mkdir(parents=True)
# The app's input convention (its own error text): names end in _C<n>, and a single-channel 3D file is accepted
# only with a sibling channel file. Each fixture becomes <stem>_C1.tif with an identical _C2.tif (recorded).
for f, stem in (("F8a_imagej.tif", "F8a"), ("F8b_plain_cm.tif", "F8b"), ("F8c_ome.ome.tif", "F8c")):
    for c in ("C1", "C2"):
        shutil.copy(H / "fixtures" / f, OUT / "inputs" / f"{stem}_{c}.tif")
os.chdir(APP); sys.path.insert(0, str(APP))
from PySide6.QtWidgets import QFileDialog
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(OUT / "inputs"))     # the one answered dialog
from PySide6.QtWidgets import QMessageBox
DIALOGS = []
def _no_modal(self, *a, **k):                       # a modal dialog would block under Xvfb: log it instead
    DIALOGS.append({"title": self.windowTitle(), "text": self.text()}); return 0
QMessageBox.exec = _no_modal
QMessageBox.critical = staticmethod(lambda *a, **k: DIALOGS.append({"critical": [str(x) for x in a[1:3]]}) or 0)
import OS_Manager as M                                                                   # creates the app and window
res = {"protocol": "organoid-c5-revised/v1", "deviations": [], "images": {}}
M.openFolder()
names = [M.my_window.FileListWidget.item(i).text() for i in range(M.my_window.FileListWidget.count())]
res["file_list"] = names
model_dir = APP / "models/StarDist_3D_demo"
model_dir = next(p.parent for p in model_dir.rglob("config.json"))
res["model_dir"] = str(model_dir)
for i, name in enumerate(names):
    r = {}
    try:
        M.my_window.FileListWidget.setCurrentRow(i)
        M.imageSelected(M.my_window.FileListWidget.item(i))
        r["voxel_size_app_dz_dy_dx"] = [M.my_window.getImageParameters()[k] for k in ("dz", "dy", "dx")]
        cb = M.my_window.DefaultModelComboBox
        if cb.findText("StarDist_3D_demo") < 0:
            cb.addItem("StarDist_3D_demo", userData=str(model_dir))
        cb.setCurrentIndex(cb.findText("StarDist_3D_demo"))
        M.my_window.ChangeModelTextBrowser.setText(str(model_dir))    # what OS_Demo's index-changed handler does
        r["nuclei_params"] = M.my_window.getNucleiParam()
        d = M.processFile()
        r["result_folder"] = d.get("result_folder")
        r["mask_paths"] = d.get("images_paths", {}).get("mask_nuclei")
        df = d["dataframes"]["dt_nuclei"]
        if df is not None:
            df.to_csv(OUT / f"{Path(name).stem}-app-table.csv", index=False)
            r["table_columns"] = list(df.columns)
            r["objects"] = len(df)
    except Exception:
        r["exception"] = traceback.format_exc()
    res["images"][name] = r
res["dialogs"] = DIALOGS
json.dump(res, open(OUT / "c5r-run.json", "w"), indent=1, default=str)
print("C5r run done")
os._exit(0)
