"""Generated bindings for TKOffset: BRepOffsetAPI (thick solids, offset shapes, ThruSections lofts, pipes, 2D wire offsets, draft
angles). BRepOffsetAPI_ThruSections holds a NCollection_Handle<BRepFill_Generator> (pointer-like, pointee incomplete in the header):
R-INCOMPLETE now exempts it like handle/unique_ptr."""
import importlib
import math
import subprocess
import sys
from pathlib import Path

import pytest

from generator.report import read_report
from nanocct import (BRepBuilderAPI, BRepCheck, BRepGProp, BRepOffset, BRepOffsetAPI, BRepPrimAPI, Draft, GProp, GeomAbs, NCollection, TopAbs, TopExp,
                     TopLoc, TopoDS, gp)

PACKAGES = ["BRepOffsetAPI", "Draft", "BRepOffset", "BiTgte"]
REPORT = Path(__file__).parents[1] / "src" / "cpp" / "TKOffset" / "report.txt"


@pytest.mark.parametrize("pkg", PACKAGES)
def test_every_package_imports(pkg):
    assert importlib.import_module(f"nanocct.{pkg}").__name__ == f"nanocct.{pkg}"


def _volume(shape: TopoDS.TopoDS_Shape) -> float:
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def _square(z: float, half: float) -> TopoDS.TopoDS_Wire:
    c = 5.0
    return BRepBuilderAPI.BRepBuilderAPI_MakePolygon(gp.gp_Pnt(c - half, c - half, z), gp.gp_Pnt(c + half, c - half, z),
                                                     gp.gp_Pnt(c + half, c + half, z), gp.gp_Pnt(c - half, c + half, z), True).Wire()


def test_thick_solid_offset_and_draft():
    box = BRepPrimAPI.BRepPrimAPI_MakeBox(10, 10, 10).Shape()
    faces = NCollection.NCollection_List[TopoDS.TopoDS_Shape]()
    faces.Append([f for f in TopExp.TopExp_Explorer(box, TopAbs.TopAbs_FACE)][5])            # the top face
    thick = BRepOffsetAPI.BRepOffsetAPI_MakeThickSolid()
    thick.MakeThickSolidByJoin(box, faces, -1.0, 1e-3, BRepOffset.BRepOffset_Skin, False, False, GeomAbs.GeomAbs_Arc)
    assert thick.IsDone() and _volume(thick.Shape()) == pytest.approx(1000 - 8 * 8 * 9) and BRepCheck.BRepCheck_Analyzer(thick.Shape()).IsValid()
    offset = BRepOffsetAPI.BRepOffsetAPI_MakeOffsetShape()
    offset.PerformByJoin(box, 1.0, 1e-3)
    assert 12 ** 3 > _volume(offset.Shape()) > 1000                          # rounded edges (GeomAbs_Arc join)
    draft = BRepOffsetAPI.BRepOffsetAPI_DraftAngle(box)
    face = TopoDS.Face(next(iter(TopExp.TopExp_Explorer(box, TopAbs.TopAbs_FACE))))
    draft.Add(face, gp.gp_Dir(0, 0, 1), math.radians(5), gp.gp_Pln(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1)))
    assert draft.AddDone() and draft.Status() == Draft.Draft_NoError


def test_loft_pipe_and_wire_offset():
    loft = BRepOffsetAPI.BRepOffsetAPI_ThruSections(True, True)              # solid, ruled
    loft.AddWire(_square(0, 5))
    loft.AddWire(_square(5, 3))
    loft.Build()
    assert loft.IsDone() and _volume(loft.Shape()) == pytest.approx(5 * (100 + 36 + 60) / 3)     # frustum of a pyramid
    spine = BRepBuilderAPI.BRepBuilderAPI_MakeWire(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(gp.gp_Pnt(5, 5, 0), gp.gp_Pnt(5, 5, 5)).Edge()).Wire()
    pipe = BRepOffsetAPI.BRepOffsetAPI_MakePipe(spine, BRepBuilderAPI.BRepBuilderAPI_MakeFace(_square(0, 5), True).Face())
    assert _volume(pipe.Shape()) == pytest.approx(500.0)
    offset = BRepOffsetAPI.BRepOffsetAPI_MakeOffset(_square(0, 5))
    offset.Perform(1.0)
    assert sum(1 for _ in TopExp.TopExp_Explorer(offset.Shape(), TopAbs.TopAbs_EDGE)) == 8   # 4 lines + 4 arcs
    rows = read_report(REPORT)
    # every other row is an R-UNDEFINED skip; how many depends on what the platform's libTKOffset exports (macOS 2, Windows 3)
    assert [msg.split("(")[0] for cat, _, msg in rows if cat == "view-guard"] == ["BRepOffset_Inter3d::NewEdges", "BRepOffset_Inter3d::TouchedFaces"]
    assert all(cat in ("undefined", "view-guard") for cat, _, _ in rows)
    assert sum(cat == "undefined" for cat, _, _ in rows) >= 2


def test_optional_pointer_parameters_are_dropped():
    # R-OPTIONAL-PTR: BRepFill_AdvancedEvolved::IsDone(unsigned int* theErrorCode = nullptr) is bound without the pointer
    # (without the rule the method would be skipped)
    from nanocct import BRepFill
    assert BRepFill.BRepFill_AdvancedEvolved().IsDone() is False
    assert "IsDone(self) -> bool" in BRepFill.BRepFill_AdvancedEvolved.IsDone.__doc__


# nanocct's OCCT patch 0018 (deps/occt-patches/PATCHES.md): hollows the box in argv: chamfer, wall
CHAMFERED_BOX = """
import sys
from nanocct import BRepFilletAPI, BRepGProp, BRepOffset, BRepOffsetAPI, BRepPrimAPI, GProp, GeomAbs, NCollection, TopAbs, TopExp, TopoDS

chamfer, wall = float(sys.argv[1]), float(sys.argv[2])


def height(shape):
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.SurfaceProperties_s(shape, props)
    return props.CentreOfMass().Z()


box = BRepPrimAPI.BRepPrimAPI_MakeBox(40.0, 40.0, 30.0).Shape()
top = max(TopExp.TopExp_Explorer(box, TopAbs.TopAbs_FACE), key=height)
maker = BRepFilletAPI.BRepFilletAPI_MakeChamfer(box)
for edge in TopExp.TopExp_Explorer(top, TopAbs.TopAbs_EDGE):
    maker.Add(chamfer, TopoDS.Edge(edge))
solid = maker.Shape()
opening = NCollection.NCollection_List[TopoDS.TopoDS_Shape]()
opening.Append(min(TopExp.TopExp_Explorer(solid, TopAbs.TopAbs_FACE), key=height))
thick = BRepOffsetAPI.BRepOffsetAPI_MakeThickSolid()
thick.MakeThickSolidByJoin(solid, opening, -wall, 1e-4, BRepOffset.BRepOffset_Skin, True, False, GeomAbs.GeomAbs_Intersection, True)
if thick.IsDone():
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(thick.Shape(), props)
    print(f"{props.Mass():.3f}")
else:
    print("not done")
"""


@pytest.mark.skipif(sys.platform == "emscripten", reason="Pyodide Wasm cannot spawn child processes")
@pytest.mark.parametrize("chamfer, wall, expected", [(3.0, 5.1, "25203.813"), (3.0, 5.2, "not done"), (3.0, 6.5, "not done"), (3.7, 6.5, "not done")])
def test_thick_solid_of_a_chamfered_box_does_not_crash(chamfer, wall, expected):
    """With walls that make the offset of a chamfer face vanish, unpatched OCCT reads through a null pointer (join by
    intersection); with patch 0018 it reports "not done". In a process of its own, because the crash cannot be caught."""
    run = subprocess.run([sys.executable, "-c", CHAMFERED_BOX, str(chamfer), str(wall)], capture_output=True, text=True, check=False)
    assert (run.returncode, run.stdout.strip()) == (0, expected), run.stderr


def _offset(shape: TopoDS.TopoDS_Shape, distance: float, join: GeomAbs.GeomAbs_JoinType) -> TopoDS.TopoDS_Shape:
    maker = BRepOffsetAPI.BRepOffsetAPI_MakeThickSolid()
    maker.MakeThickSolidByJoin(shape, NCollection.NCollection_List[TopoDS.TopoDS_Shape](), distance, 1e-4, BRepOffset.BRepOffset_Skin, True, False, join, True)
    assert maker.IsDone(), maker.MakeOffset().Error()
    assert BRepCheck.BRepCheck_Analyzer(maker.Shape()).IsValid()
    return maker.Shape()


@pytest.mark.parametrize("distance", [-3.0, 2.0])
@pytest.mark.parametrize("kind", ["sphere", "cone"])
def test_offset_of_a_located_shape_with_poles(kind, distance):
    """nanocct's OCCT patch 0019: unpatched OCCT refuses a shape with a pole that is placed by a location
    (BRepOffset_BadNormalsOnGeometry), and, past that check, puts the tip of an offset cone where it is without the location."""
    if kind == "sphere":
        shape = BRepPrimAPI.BRepPrimAPI_MakeSphere(15.0).Shape()
        expected = 4 / 3 * math.pi * (15 + distance) ** 3
    else:
        shape = BRepPrimAPI.BRepPrimAPI_MakeCone(20.0, 0.0, 30.0).Shape()
        height = 30 + distance + distance * math.hypot(20, 30) / 20          # the base and the side moved outwards by distance
        expected = math.pi * (height * 20 / 30) ** 2 * height / 3
    turn, shift = gp.gp_Trsf(), gp.gp_Trsf()
    turn.SetRotation(gp.gp_Ax1(gp.gp_Pnt(1, 2, 3), gp.gp_Dir(1, 1, 1)), 0.7)
    shift.SetTranslation(gp.gp_Vec(100, -20, 5))
    for join in (GeomAbs.GeomAbs_Intersection,) if kind == "cone" else (GeomAbs.GeomAbs_Arc, GeomAbs.GeomAbs_Intersection):
        assert abs(_volume(_offset(shape, distance, join))) == pytest.approx(expected, rel=1e-6)
        located = shape.Moved(TopLoc.TopLoc_Location(shift)).Moved(TopLoc.TopLoc_Location(turn))
        assert abs(_volume(_offset(located, distance, join))) == pytest.approx(expected, rel=1e-6)
