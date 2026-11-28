"""organoid-c5-windows/v2 driver: v1's driver with input F10 and the resample fields set to (X, Y, Z) = (1, 1, 0.5)
before processFile(), as a user types them into the GUI. Otherwise unchanged."""
import json, os, shutil, sys, traceback
from pathlib import Path
H = Path(r"C:\c5")
APP = H / "3DcellScope"
OUT = H / "run"; shutil.rmtree(OUT, ignore_errors=True); (OUT / "inputs").mkdir(parents=True)
for c in ("C1", "C2"):
    shutil.copy(H / "fixtures" / f"F10_nuclei_{c}.tif", OUT / "inputs" / f"F10_{c}.tif")
RESAMPLE_XYZ = ("1", "1", "0.5")
os.chdir(APP); sys.path.insert(0, str(APP))
from PySide6.QtWidgets import QFileDialog
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(OUT / "inputs"))     # the one answered dialog
from PySide6.QtWidgets import QMessageBox
DIALOGS = []
def _no_modal(self, *a, **k):
    DIALOGS.append({"title": self.windowTitle(), "text": self.text()}); return 0
QMessageBox.exec = _no_modal
QMessageBox.critical = staticmethod(lambda *a, **k: DIALOGS.append({"critical": [str(x) for x in a[1:3]]}) or 0)
import OS_Manager as M
res = {"protocol": "organoid-c5-windows/v2", "deviations": [], "images": {}, "python": sys.version}
M.openFolder()
names = [M.my_window.FileListWidget.item(i).text() for i in range(M.my_window.FileListWidget.count())]
res["file_list"] = names
model_dir = next(p.parent for p in (APP / "models/StarDist_3D_demo").rglob("config.json"))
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
        M.my_window.ChangeModelTextBrowser.setText(str(model_dir))
        r["resample_gui_default_xyz"] = [M.my_window.ResampleXLineEdit.text(), M.my_window.ResampleYLineEdit.text(),
                                         M.my_window.ResampleZLineEdit.text()]
        M.my_window.ResampleXLineEdit.setText(RESAMPLE_XYZ[0])
        M.my_window.ResampleYLineEdit.setText(RESAMPLE_XYZ[1])
        M.my_window.ResampleZLineEdit.setText(RESAMPLE_XYZ[2])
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
json.dump(res, open(OUT / "c5w2-run.json", "w"), indent=1, default=str)
print("C5w2 run done")
os._exit(0)
