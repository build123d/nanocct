"""nanocct's OCCT patch 0010 (build123d #955): two fillets that both run out over the same edge give a valid solid.

A rib on a plate; its front face is upright up to the height `knee` and leans back above. The fillets at its two feet reach over the
edge at the knee as soon as their radius is larger than its height over the plate. Unpatched OCCT then lost a part of that edge
between them: an invalid solid. The fillets cannot touch, so together they add what each adds alone."""
import math
import random

import pytest

from nanocct import BRepAdaptor, BRepBuilderAPI, BRepFilletAPI, BRepPrimAPI, TopoDS, gp
from patch_shapes import edges, fused, is_valid, unified, volume

DEPTH, PLATE = 40.0, 8.0


def _rib_on_plate(knee: float, half_width: float, lean: float) -> TopoDS.TopoDS_Shape:
    """knee: the height of the upright part of the front face; lean: the angle of the part above it."""
    top, front = PLATE + 50, -DEPTH / 2
    outline = [(front, PLATE), (-front, PLATE), (-front, top), (front + (top - PLATE - knee) * math.tan(lean), top), (front, PLATE + knee)]
    polygon = BRepBuilderAPI.BRepBuilderAPI_MakePolygon()
    for x, z in outline:
        polygon.Add(gp.gp_Pnt(x, -half_width, z))
    polygon.Close()
    rib = BRepPrimAPI.BRepPrimAPI_MakePrism(BRepBuilderAPI.BRepBuilderAPI_MakeFace(polygon.Wire(), True).Face(), gp.gp_Vec(0, 2 * half_width, 0)).Shape()
    plate = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(front, -60, 0), DEPTH, 120., PLATE).Shape()
    return unified(fused(plate, rib))


def _feet(solid: TopoDS.TopoDS_Shape, half_width: float) -> list[TopoDS.TopoDS_Edge]:
    found: list[TopoDS.TopoDS_Edge] = []
    for edge in edges(solid):
        curve = BRepAdaptor.BRepAdaptor_Curve(edge)
        a, b = curve.Value(curve.FirstParameter()), curve.Value(curve.LastParameter())
        if (max(abs(a.Z() - PLATE), abs(b.Z() - PLATE), abs(a.Y() - b.Y()), abs(abs(a.Y()) - half_width)) < 1e-6
                and not any(edge.IsSame(other) for other in found)):
            found.append(edge)
    return found


def _blended(solid: TopoDS.TopoDS_Shape, on: list[TopoDS.TopoDS_Edge], size: float, chamfer: bool) -> TopoDS.TopoDS_Shape:
    maker = BRepFilletAPI.BRepFilletAPI_MakeChamfer(solid) if chamfer else BRepFilletAPI.BRepFilletAPI_MakeFillet(solid)
    for edge in on:
        maker.Add(size, edge)
    return maker.Shape()


@pytest.mark.parametrize("chamfer", [False, True], ids=["fillets", "chamfers"])
@pytest.mark.parametrize("over_the_knee", [True, False])
def test_two_blends_that_end_over_one_edge_add_up(over_the_knee, chamfer):
    bad = []
    for i in range(60):
        rng = random.Random(f"0010 {over_the_knee} {chamfer} {i}")
        knee, half_width, lean = rng.uniform(2, 9), rng.uniform(8, 20), math.radians(rng.uniform(10, 40))
        size = knee * (rng.uniform(1.1, 2.0) if over_the_knee else rng.uniform(.3, .9))
        solid = _rib_on_plate(knee, half_width, lean)
        feet = _feet(solid, half_width)
        assert len(feet) == 2
        singles = [_blended(solid, [foot], size, chamfer) for foot in feet]
        expected = volume(solid) + sum(volume(single) - volume(solid) for single in singles)
        for order in (feet, feet[::-1]):
            both = _blended(solid, order, size, chamfer)
            if not (all(is_valid(single) for single in singles) and is_valid(both) and volume(both) == pytest.approx(expected, rel=1e-6)):
                bad.append((i, [is_valid(single) for single in singles], is_valid(both), volume(both), expected))
    assert bad == []


def test_ordinary_fillets_have_the_exact_volume():
    """The upright edges of a box: right without the patch too."""
    for i in range(20):
        rng = random.Random(f"0010 box {i}")
        x, y, z = (rng.uniform(20, 50) for _ in range(3))
        radius, box = rng.uniform(1, 9), BRepPrimAPI.BRepPrimAPI_MakeBox(x, y, z).Shape()
        upright: list[TopoDS.TopoDS_Edge] = []
        for edge in edges(box):
            curve = BRepAdaptor.BRepAdaptor_Curve(edge)
            if abs(curve.Value(curve.FirstParameter()).Z() - curve.Value(curve.LastParameter()).Z()) > 1 and not any(edge.IsSame(e) for e in upright):
                upright.append(edge)
        rounded = _blended(box, upright, radius, False)
        assert is_valid(rounded) and volume(rounded) == pytest.approx((x * y - (4 - math.pi) * radius ** 2) * z, rel=1e-6)
