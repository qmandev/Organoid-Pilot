// D3 (organoid-local/v1 lab check; truth in ~/organoid-pilot/README.md, fixed before this run):
// DM3D 1.7.0 (381cb8a) in Fiji, headless. F8a (F1's image, ImageJ TIFF) opened into DM3D's own
// SegmentationModel; a mesh of F1's cuboid added; exported through the model's own methods, as the
// GUI's File menu does: saveMeshes (BMF), exportAsStl, exportAsPly. A second case moves the box 1 um
// past the image edge in x, so the STL writer's silent shift is exercised and recorded.
import ij.IJ
import deformablemesh.SegmentationModel
import deformablemesh.geometry.DeformableMesh3D
import groovy.json.JsonOutput

def home = System.getProperty("user.home")
def out = new File(home + "/organoid-pilot/runs/D3"); out.mkdirs()
def imp = IJ.openImage(home + "/organoid-pilot/fixtures/F8a_imagej.tif")
def cal = imp.getCalibration()
// F1's cuboid: voxels x 2..17, y 2..11, z 2..7 at (0.25, 0.5, 2.0) um; DM3D puts voxel centres at index x size,
// so the box spans x 0.375-4.375, y 0.75-5.75, z 3-15 um (edges 4, 5, 12).
def tris = [[0,2,1],[1,2,3],[4,5,6],[5,7,6],[0,1,4],[1,5,4],[2,6,3],[3,6,7],[0,4,2],[2,4,6],[1,3,5],[3,7,5]]
def record = [dm3d: "1.7.0 (381cb8a)", image: [file: "F8a_imagej.tif", width: imp.getWidth(), height: imp.getHeight(),
              slices: imp.getNSlices(), pixelWidth: cal.pixelWidth, pixelHeight: cal.pixelHeight, pixelDepth: cal.pixelDepth,
              unit: cal.getUnit(), xOrigin: cal.xOrigin, yOrigin: cal.yOrigin, zOrigin: cal.zOrigin], cases: [:]]
[["inside", 0.0], ["past_edge", -1.0]].each { c ->
    def name = c[0]; def dx = c[1]
    def model = new SegmentationModel()
    model.setOriginalPlus(imp)
    def st = model.stack
    def lo = [0.375 + dx, 0.75, 3.0], hi = [4.375 + dx, 5.75, 15.0]
    def pos = new double[24]
    (0..7).each { i ->
        def p = [(i & 1) ? hi[0] : lo[0], (i & 2) ? hi[1] : lo[1], (i & 4) ? hi[2] : lo[2]]
        (0..2).each { k -> pos[3 * i + k] = p[k] / st.SCALE - st.offsets[k] }     // DM3D: normalised = physical/SCALE - offsets
    }
    def edges = [] as Set
    tris.each { t -> [[t[0], t[1]], [t[1], t[2]], [t[2], t[0]]].each { e -> edges << [Math.min(e[0], e[1]), Math.max(e[0], e[1])] } }
    def conn = edges.collect { it }.flatten() as int[]
    def tri = tris.flatten() as int[]
    def mesh = new DeformableMesh3D(pos, conn, tri)
    model.startMeshTrack(model.getCurrentFrame(), mesh)
    model.saveMeshes(new File(out, "cuboid_${name}.bmf"))
    model.exportAsStl(new File(out, "cuboid_${name}.stl"))
    model.exportAsPly(new File(out, "cuboid_${name}.ply"))
    record.cases[name] = [box_lo_um: lo, box_hi_um: hi, SCALE: st.SCALE, offsets: st.offsets as List,
                          pixel_dimensions: st.pixel_dimensions as List, frame: model.getCurrentFrame()]
}
new File(out, "d3-export.json").text = JsonOutput.prettyPrint(JsonOutput.toJson(record))
println "D3 export done"
System.exit(0)
