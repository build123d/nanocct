"""Generated bindings for TKShHealing: ShapeAnalysis, ShapeFix, ShapeUpgrade, ShapeCustom, ShapeBuild, ShapeExtend — the healing
packages build123d uses (ShapeAnalysis_FreeBounds, ShapeFix_Shape, ShapeUpgrade_UnifySameDomain). The last two container
instantiations build123d constructs directly (HSequence/Sequence<TopoDS_Shape>) arrive with this toolkit."""
import importlib
import math
from pathlib import Path

import pytest

from generator.report import read_report
from nanocct import (BRep, BRepAlgoAPI, BRepBuilderAPI, BRepCheck, BRepGProp, BRepPrimAPI, GProp, NCollection, ShapeAnalysis, ShapeBuild,
                     ShapeCustom, ShapeExtend, ShapeFix, ShapeUpgrade, TopAbs, TopExp, TopLoc, TopoDS, gp)

PACKAGES = ["ShapeBuild", "ShapeExtend", "ShapeConstruct", "ShapeCustom", "ShapeAnalysis", "ShapeFix", "ShapeUpgrade", "ShapeAlgo",
            "ShapeProcess", "ShapeProcessAPI", "SHMessage"]
REPORT = Path(__file__).parents[1] / "src" / "cpp" / "TKShHealing" / "report.txt"


@pytest.mark.parametrize("pkg", PACKAGES)
def test_every_package_imports(pkg):
    assert importlib.import_module(f"nanocct.{pkg}").__name__ == f"nanocct.{pkg}"


def _edges() -> NCollection.NCollection_HSequence:
    p = [gp.gp_Pnt(0, 0, 0), gp.gp_Pnt(10, 0, 0), gp.gp_Pnt(10, 5, 0), gp.gp_Pnt(0, 5, 0)]
    edges = NCollection.NCollection_HSequence[TopoDS.TopoDS_Shape]()          # build123d: TopTools_HSequenceOfShape()
    for i in range(4):
        edges.Append(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(p[i], p[(i + 1) % 4]).Edge())
    return edges


def test_connect_edges_to_wires_build123d_style():
    edges = _edges()
    assert len(edges) == 4 and isinstance(edges, NCollection.NCollection_Sequence[TopoDS.TopoDS_Shape])
    wires = ShapeAnalysis.ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s(edges, 1e-7, False)     # static, no _s; handle returned
    assert type(wires).__name__ == "NCollection_HSequence__TopoDS_Shape" and len(wires) == 1
    assert wires.Value(1).ShapeType() == TopAbs.TopAbs_WIRE
    # the deprecated overload with the handle<HSequence>& out-parameter carries the R-COLLISION suffix and returns it too
    dep = ShapeAnalysis.ShapeAnalysis_FreeBounds.ConnectEdgesToWires_s__NCollection_HSequence__TopoDS_Shape
    assert "the suffix lists its returned out-parameters (nanocct R-COLLISION)" in dep.__doc__
    assert "Deprecated in OCCT: Use ConnectEdgesToWires() returning handle by value" in dep.__doc__
    assert len(dep(edges, 1e-7, False)) == 1
    # NCollection_Sequence<TopoDS_Shape> (8.7) arrived with ShapeFix
    seq = NCollection.NCollection_Sequence[TopoDS.TopoDS_Shape]()
    seq.Append(wires.Value(1))
    assert len(seq) == 1 and seq[1].IsSame(wires.Value(1))
    # a 10 x 5 wire from ShapeAnalysis, analysed by ShapeAnalysis_Wire (Check* return True when a problem was found)
    wire = TopoDS.Wire(wires.Value(1))
    face = BRepBuilderAPI.BRepBuilderAPI_MakeFace(wire, True).Face()
    saw = ShapeAnalysis.ShapeAnalysis_Wire(wire, face, 1e-7)
    assert saw.CheckClosed() is False and saw.NbEdges() == 4
    assert ShapeAnalysis.ShapeAnalysis.OuterWire_s(face).IsSame(wire)               # namespace-like static class, no _s
    edge = TopoDS.Edge(next(iter(TopExp.TopExp_Explorer(wire, TopAbs.TopAbs_EDGE))))
    assert ShapeAnalysis.ShapeAnalysis_Edge().IsClosed3d(edge) is False
    assert ShapeAnalysis.ShapeAnalysis_ShapeTolerance().Tolerance(face, 0) == pytest.approx(1e-7)


def test_shape_fix_and_upgrade():
    box = BRepPrimAPI.BRepPrimAPI_MakeBox(1, 2, 3).Shape()
    sfs = ShapeFix.ShapeFix_Shape(box)
    sfs.Perform()
    assert BRepCheck.BRepCheck_Analyzer(sfs.Shape()).IsValid() and sfs.Shape().ShapeType() == TopAbs.TopAbs_SOLID
    assert sfs.Status(ShapeExtend.ShapeExtend_DONE) is True                     # R-ENUM: unscoped enumerator exported
    assert isinstance(sfs.Context(), ShapeBuild.ShapeBuild_ReShape)
    cyl = BRepPrimAPI.BRepPrimAPI_MakeCylinder(1.0, 2.0).Shape()
    usd = ShapeUpgrade.ShapeUpgrade_UnifySameDomain(cyl)
    usd.Build()
    assert sum(1 for _ in TopExp.TopExp_Explorer(usd.Shape(), TopAbs.TopAbs_FACE)) == 3
    assert usd.History() is not None                                               # R-CONST-TWIN: the non-const History() is bound
    sda = ShapeUpgrade.ShapeUpgrade_ShapeDivideAngle(math.pi / 2, cyl)
    sda.Perform()
    assert sum(1 for _ in TopExp.TopExp_Explorer(sda.Result(), TopAbs.TopAbs_FACE)) == 6
    scaled = ShapeCustom.ShapeCustom.ScaleShape_s(box, 2.0)
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(scaled, props)
    assert props.Mass() == pytest.approx(48.0)


def test_report():
    rows = read_report(REPORT)
    assert all(cat != "misc" for cat, _, _ in rows)
    msgs = [msg for _, _, msg in rows]
    # the std::bitset overload of ShapeProcess::Perform is bound since the R-BITSET caster (2026-09-22); a
    # function-pointer constructor is an inherent limit
    assert not any("std::bitset" in m for m in msgs)
    assert any(m.startswith("ShapeProcess_UOperator::ShapeProcess_UOperator(): param 'func': function pointer") for m in msgs)
    # R-UNDEFINED: a constructor declared but never defined in libTKShHealing
    assert any(m.startswith("ShapeFix_WireSegment::ShapeFix_WireSegment(const TopoDS_Wire &, const TopAbs_Orientation): declared") for m in msgs)
    sigs = [l for l in ShapeFix.ShapeFix_WireSegment.__init__.__doc__.splitlines() if l.startswith("__init__(self")]
    assert len(sigs) == 3                                                            # (), (WireData, ori), copy


def test_shape_process_operations_are_a_set_of_flags():
    """R-BITSET: ShapeProcess::OperationsFlags is a std::bitset indexed by ShapeProcess::Operation, so Python passes
    the set of enumerators. The name-taking Perform overload stays reachable because the caster rejects a str."""
    from nanocct.ShapeProcess import ShapeProcess, ShapeProcess_Context
    assert ShapeProcess.ToOperationFlag_s("FixShape") == (ShapeProcess.FixShape, True)
    assert ShapeProcess.ToOperationFlag_s("no-such-operation")[1] is False
    overloads = [l for l in ShapeProcess.Perform_s.__doc__.splitlines() if l.startswith("Perform_s(")]
    assert len(overloads) == 2
    assert any("seq: str" in l for l in overloads) and any("theOperations: set[int]" in l for l in overloads)
    context = ShapeProcess_Context()
    assert ShapeProcess.Perform_s(context, set()) is False                    # nothing to do, no operator performed
    assert ShapeProcess.Perform_s(context, "no-such-sequence") is False       # the str overload is still selected


def _cone(z: float, bottom: float, top: float, height: float, turn: float, down: bool) -> TopoDS.TopoDS_Shape:
    """A truncated cone (a full one where top is 0) on the Z axis from z upwards; down: made from its top, axis downwards."""
    x_dir = gp.gp_Dir(math.cos(turn), math.sin(turn), 0)
    if down:
        return BRepPrimAPI.BRepPrimAPI_MakeCone(gp.gp_Ax2(gp.gp_Pnt(0, 0, z + height), gp.gp_Dir(0, 0, -1), x_dir), top, bottom, height).Shape()
    return BRepPrimAPI.BRepPrimAPI_MakeCone(gp.gp_Ax2(gp.gp_Pnt(0, 0, z), gp.gp_Dir(0, 0, 1), x_dir), bottom, top, height).Shape()


@pytest.mark.parametrize("located", [False, True])
@pytest.mark.parametrize("bottom, middle, top, down", [(10, 7, 4, False), (4, 7, 10, False), (10, 7, 4, True), (10, 5, 0, False)])
def test_faces_of_one_cone_merge_with_their_pcurves_in_place(bottom, middle, top, down, located):
    """nanocct's OCCT patch 0020: two cones, one on the other, that are one cone. The surfaces of their side faces have their
    origins at different heights; unpatched OCCT moves the pcurves by the distance along the axis, not along the cone's side,
    so the merged face is invalid or its edges are off it by up to 0.8, hidden in the edge tolerance."""
    height = 6.0 if top > 0 else 5.0
    fused = BRepAlgoAPI.BRepAlgoAPI_Fuse(_cone(0, bottom, middle, height, 0.0, False), _cone(height, middle, top, height, 0.4, down)).Shape()
    if located:
        turn = gp.gp_Trsf()
        turn.SetRotation(gp.gp_Ax1(gp.gp_Pnt(1, 2, 3), gp.gp_Dir(1, 1, 1)), 0.7)
        fused = fused.Moved(TopLoc.TopLoc_Location(turn))
    unify = ShapeUpgrade.ShapeUpgrade_UnifySameDomain(fused, True, True, True)
    unify.Build()
    result = unify.Shape()
    assert BRepCheck.BRepCheck_Analyzer(result).IsValid()
    if top > 0:                                                             # OCCT does not merge cones that end in a tip
        assert sum(1 for _ in TopExp.TopExp_Explorer(result, TopAbs.TopAbs_FACE)) == 3                 # one side face
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(result, props)
    assert props.Mass() == pytest.approx(math.pi * 2 * height * (bottom ** 2 + bottom * top + top ** 2) / 3, rel=1e-6)
    assert max(BRep.BRep_Tool.Tolerance_s(TopoDS.Edge(e)) for e in TopExp.TopExp_Explorer(result, TopAbs.TopAbs_EDGE)) < 1e-6
