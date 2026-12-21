"""nanocct's OCCT patch 0014 (build123d #745, OCCT #1781): faces with offset curves are written to STEP.

A STEP face takes no offset curve. Unpatched OCCT left out every face that uses one, without an error: the offset of an ellipse,
extruded, was written as an empty file. Now such a curve is written as a B-spline, the offset of a line as a line."""
import math
import random
from pathlib import Path

import pytest

from nanocct import BRepAdaptor, BRepBuilderAPI, BRepGProp, BRepPrimAPI, GProp, Geom, GeomAbs, IFSelect, Interface, STEPControl, TopoDS, gp
from patch_shapes import cut, edges, faces, fused, height, is_valid, line, moved, pcurve_deviation, planar_face, random_rotation

Z = gp.gp_Dir(0, 0, 1)


class _Ellipse:
    def __init__(self, rng: random.Random) -> None:
        self.a = rng.uniform(4, 10)
        self.b = self.a * rng.uniform(.4, .95)
        smallest_radius = self.b ** 2 / self.a
        self.offset = rng.uniform(.2, 3) if rng.random() < .6 else -rng.uniform(.2, .8) * smallest_radius

    def face(self, z: float, parts: int) -> TopoDS.TopoDS_Face:
        """Inside the curve at the distance `offset` (outwards > 0), made of so many edges."""
        ellipse = Geom.Geom_Ellipse(gp.gp_Ax2(gp.gp_Pnt(0, 0, z), Z), self.a, self.b)
        curve = Geom.Geom_OffsetCurve(ellipse, self.offset, Z)
        stops = [2 * math.pi * k / parts for k in range(parts + 1)]
        return planar_face(*(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(curve, s, e).Edge() for s, e in zip(stops, stops[1:])))

    def area(self) -> float:
        """Steiner's formula; the perimeter by the trapezoid rule, which is exact to rounding for a smooth closed curve."""
        n = 4000
        perimeter = sum(math.hypot(self.a * math.sin(t), self.b * math.cos(t)) for t in (2 * math.pi * k / n for k in range(n))) * 2 * math.pi / n
        return math.pi * self.a * self.b + perimeter * self.offset + math.pi * self.offset ** 2


def _area(face: TopoDS.TopoDS_Shape) -> float:
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.SurfaceProperties_s(face, props)
    return props.Mass()


def _round_trip(shape: TopoDS.TopoDS_Shape, path: Path) -> TopoDS.TopoDS_Shape:
    writer = STEPControl.STEPControl_Writer()
    writer.Transfer(shape, STEPControl.STEPControl_AsIs)
    assert writer.Write(str(path)) == IFSelect.IFSelect_RetDone
    reader = STEPControl.STEPControl_Reader()
    reader.ReadFile(str(path))
    reader.TransferRoots()
    return reader.OneShape()


def _errors(shape: TopoDS.TopoDS_Shape, back: TopoDS.TopoDS_Shape) -> list[str]:
    if back.IsNull():
        return ["nothing was written"]
    found = [f"{len(faces(back))} of {len(faces(shape))} faces"] if len(faces(back)) != len(faces(shape)) else []
    if len(edges(back)) != len(edges(shape)):
        found.append(f"{len(edges(back))} of {len(edges(shape))} edges")
    if len(faces(back)) > 0 and not is_valid(back):
        found.append("invalid")
    if pcurve_deviation(back) > 1e-5:
        found.append(f"an edge {pcurve_deviation(back)} off its face")
    return found


@pytest.fixture(params=["MM", "INCH"])
def unit(request):
    before = Interface.Interface_Static.CVal_s("write.step.unit")
    Interface.Interface_Static.SetCVal_s("write.step.unit", request.param)
    yield request.param
    Interface.Interface_Static.SetCVal_s("write.step.unit", before)


@pytest.mark.parametrize("kind", ["prism", "hole in a plate", "boss on a plate", "revolved"])
def test_a_solid_with_an_offset_ellipse_comes_back(kind, unit, tmp_path):
    bad = []
    for i in range(12):
        rng = random.Random(f"0014 {kind} {i}")                        # the same solids in both units
        ellipse, parts, rise = _Ellipse(rng), rng.choice((1, 2, 3)), rng.uniform(2, 8)
        if kind == "revolved":
            axis = gp.gp_Ax1(gp.gp_Pnt(-20, 0, 0), gp.gp_Dir(0, 1, 0))
            solid = BRepPrimAPI.BRepPrimAPI_MakeRevol(ellipse.face(0, parts), axis, rng.uniform(.5, 5)).Shape()
        else:
            solid = BRepPrimAPI.BRepPrimAPI_MakePrism(ellipse.face(0, parts), gp.gp_Vec(0, 0, rise)).Shape()
        plate = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(-20, -20, .3 * rise), 40., 40., .4 * rise).Shape()
        if kind == "hole in a plate":
            solid = cut(plate, solid)
        if kind == "boss on a plate":
            solid = fused(BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(-20, -20, -5), 40., 40., 5.).Shape(), solid)
        turned = moved(solid, random_rotation(rng))
        errors = _errors(turned, _round_trip(turned, tmp_path / f"{i}.step"))
        if kind in ("prism", "boss on a plate"):                       # its flat top has the exact area
            top = max(faces(_round_trip(solid, tmp_path / f"{i}-flat.step")), key=height, default=None)
            if top is None or _area(top) != pytest.approx(ellipse.area(), rel=1e-5):
                errors.append(f"the top's area {None if top is None else _area(top)} instead of {ellipse.area()}")
        if errors != []:
            bad.append((i, errors))
    assert bad == []


def test_the_offset_of_a_line_is_written_as_a_line(unit, tmp_path):
    for i in range(10):
        rng = random.Random(f"0014 line {i}")
        length, offset, depth = rng.uniform(3, 20), rng.uniform(-2, 2), rng.uniform(3, 9)
        curve = Geom.Geom_OffsetCurve(Geom.Geom_Line(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(1, 0, 0)), offset, Z)
        side = BRepBuilderAPI.BRepBuilderAPI_MakeEdge(curve, 0.0, length).Edge()
        a, b = curve.Value(0), curve.Value(length)
        c, d = (gp.gp_Pnt(p.X(), p.Y() + depth, 0) for p in (b, a))
        solid = BRepPrimAPI.BRepPrimAPI_MakePrism(planar_face(side, line(b, c), line(c, d), line(d, a)), gp.gp_Vec(0, 0, 2)).Shape()
        back = _round_trip(solid, tmp_path / f"{i}.step")
        assert _errors(solid, back) == []
        assert all(BRepAdaptor.BRepAdaptor_Curve(edge).GetType() == GeomAbs.GeomAbs_Line for edge in edges(back))


def test_solids_without_offset_curves_are_written_as_before(unit, tmp_path):
    box, cylinder = BRepPrimAPI.BRepPrimAPI_MakeBox(3., 4., 5.).Shape(), BRepPrimAPI.BRepPrimAPI_MakeCylinder(2., 5.).Shape()
    for name, solid in (("box", box), ("cylinder", cylinder)):
        assert _errors(solid, _round_trip(solid, tmp_path / f"{name}.step")) == []
