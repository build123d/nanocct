"""nanocct's OCCT patches 0011 and 0012 (build123d #1474): a sweep with a guide has the shape its frame gives.

The frame's second derivative was wrong: in the binormal (0011), and by a factor on a path of several edges (0012). The surfaces were
approximated with it and bulged. A section that stays centred on the path and square to it sweeps its area times the path's length,
whatever way the guide turns it."""
import math
import random
from typing import Callable

import pytest

from nanocct import (BRepAdaptor, BRepBuilderAPI, BRepFill, BRepLib, BRepOffsetAPI, GCPnts, Geom, Geom2d, GeomAPI, GeomFill, NCollection,
                     TopoDS, gp)
from patch_shapes import arc, edges, is_valid, line, moved, translation, volume


def _wire(*parts: TopoDS.TopoDS_Edge) -> TopoDS.TopoDS_Wire:
    maker = BRepBuilderAPI.BRepBuilderAPI_MakeWire()
    for part in parts:
        maker.Add(part)
    return maker.Wire()


def _upright(x: float, y: float, *heights: float) -> TopoDS.TopoDS_Wire:
    """A straight line parallel to Z in as many edges as there are steps between the heights."""
    return _wire(*(line(gp.gp_Pnt(x, y, a), gp.gp_Pnt(x, y, b)) for a, b in zip(heights, heights[1:])))


def _circle_part(radius: float, z: float, angle: float) -> TopoDS.TopoDS_Wire:
    return _wire(arc(gp.gp_Ax2(gp.gp_Pnt(0, 0, z), gp.gp_Dir(0, 0, 1), gp.gp_Dir(1, 0, 0)), radius, 0, angle))


def _helix(radius: float, pitch: float, rise: float) -> TopoDS.TopoDS_Wire:
    cylinder = Geom.Geom_CylindricalSurface(gp.gp_Ax3(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1), gp.gp_Dir(1, 0, 0)), radius)
    step = gp.gp_Dir2d(2 * math.pi, pitch)
    edge = BRepBuilderAPI.BRepBuilderAPI_MakeEdge(Geom2d.Geom2d_Line(gp.gp_Pnt2d(0, 0), step), cylinder, 0.0, rise / step.Y()).Edge()
    BRepLib.BRepLib.BuildCurves3d_s(edge)
    return _wire(edge)


def _spline(points: list[tuple[float, float]]) -> Geom.Geom_BSplineCurve:
    array = NCollection.NCollection_HArray1[gp.gp_Pnt](1, len(points))
    for i, (x, y) in enumerate(points, 1):
        array.SetValue(i, gp.gp_Pnt(x, y, 0))
    maker = GeomAPI.GeomAPI_Interpolate(array, False, 1e-7)
    maker.Perform()
    return maker.Curve()


def _spline_wire(curve: Geom.Geom_BSplineCurve, parts: int) -> TopoDS.TopoDS_Wire:
    first, last = curve.FirstParameter(), curve.LastParameter()
    stops = [first + (last - first) * k / parts for k in range(parts + 1)]
    return _wire(*(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(curve, a, b).Edge() for a, b in zip(stops, stops[1:])))


def _length(wire: TopoDS.TopoDS_Wire) -> float:
    return sum(GCPnts.GCPnts_AbscissaPoint.Length_s(BRepAdaptor.BRepAdaptor_Curve(edge)) for edge in edges(wire))


def _section(path: TopoDS.TopoDS_Wire, a: float, b: float) -> TopoDS.TopoDS_Wire:
    """A rectangle a by b at the start of the path, square to it and centred on it."""
    curve = BRepAdaptor.BRepAdaptor_Curve(edges(path)[0])
    point, tangent = gp.gp_Pnt(), gp.gp_Vec()
    curve.D1(curve.FirstParameter(), point, tangent)
    axes = gp.gp_Ax2(point, gp.gp_Dir(tangent))
    x, y = gp.gp_Vec(axes.XDirection()), gp.gp_Vec(axes.YDirection())
    polygon = BRepBuilderAPI.BRepBuilderAPI_MakePolygon()
    for u, v in ((-a, -b), (a, -b), (a, b), (-a, b)):
        polygon.Add(point.Translated(x.Multiplied(u / 2).Added(y.Multiplied(v / 2))))
    polygon.Close()
    return polygon.Wire()


Paths = tuple[TopoDS.TopoDS_Wire, TopoDS.TopoDS_Wire]                  # the path and the guide


def _straight_beside_straight(rng: random.Random) -> Paths:
    rise, angle, distance = rng.uniform(20, 100), rng.uniform(0, 2 * math.pi), rng.uniform(.5, 20)
    return _upright(0, 0, 0, rise), _upright(distance * math.cos(angle), distance * math.sin(angle), 0, rise)


def _helix_round_straight(rng: random.Random) -> Paths:
    rise = rng.uniform(20, 40)
    return _upright(0, 0, 0, rise), _helix(rng.uniform(4, 10), rise * rng.uniform(.8, 3), rise)


def _arcs_side_by_side(rng: random.Random) -> Paths:
    angle, radius = rng.uniform(.5, 5), rng.uniform(18, 30)
    return _circle_part(radius, 0, angle), _circle_part(radius + rng.choice((-1, 1)) * rng.uniform(5, 12), 0, angle)


def _spline_below_its_copy(rng: random.Random) -> Paths:
    curve = _spline([(10 * k, rng.uniform(-5, 5)) for k in range(4)])
    path = _spline_wire(curve, 1)
    return path, TopoDS.Wire(moved(path, translation(0, 0, rng.uniform(3, 8))))


def _straight_in_parts(rng: random.Random) -> Paths:
    rise, angle, distance = rng.uniform(20, 60), rng.uniform(0, 2 * math.pi), rng.uniform(3, 12)
    x, y = distance * math.cos(angle), distance * math.sin(angle)
    stop, other_stop = rng.uniform(.2, .8) * rise, rng.uniform(.2, .8) * rise
    return _upright(0, 0, 0, stop, rise), _upright(x, y, 0, rise) if rng.random() < .5 else _upright(x, y, 0, other_stop, rise)


def _spline_in_parts(rng: random.Random) -> Paths:
    curve, parts = _spline([(10 * k, rng.uniform(-4, 4)) for k in range(5)]), rng.choice((2, 3))
    path = _spline_wire(curve, parts)
    return path, TopoDS.Wire(moved(_spline_wire(curve, rng.choice((1, parts))), translation(0, 0, rng.uniform(3, 8))))


SETS: tuple[Callable[[random.Random], Paths], ...] = (
    _straight_beside_straight, _helix_round_straight, _arcs_side_by_side, _spline_below_its_copy, _straight_in_parts, _spline_in_parts)


@pytest.mark.parametrize("make", SETS, ids=lambda make: make.__name__.strip("_"))
def test_the_swept_volume_is_area_times_length(make):
    bad = []
    for i in range(25):
        rng = random.Random(f"0011 {make.__name__} {i}")
        path, guide = make(rng)
        a, b = rng.uniform(1.5, 4), rng.uniform(1.5, 4)
        maker = BRepOffsetAPI.BRepOffsetAPI_MakePipeShell(path)
        maker.SetMode(guide, True, BRepFill.BRepFill_NoContact)
        maker.Add(_section(path, a, b), False, False)
        maker.Build()
        if not (maker.IsDone() and maker.MakeSolid()):
            bad.append((i, "not done"))
            continue
        solid, expected = maker.Shape(), a * b * _length(path)
        if not (is_valid(solid) and volume(solid) == pytest.approx(expected, rel=1e-4)):
            bad.append((i, is_valid(solid), volume(solid), expected))
    assert bad == []


@pytest.mark.parametrize("whole_guide", [True, False], ids=["path of one edge", "path of several edges"])
def test_the_second_derivative_of_the_frame_is_that_of_the_first(whole_guide):
    """D2 against central differences of D1. An edge of a path of several gets a part of the guide (Origine): only 0012 shows there."""
    bad = []
    for i in range(60):
        rng = random.Random(f"0012 {whole_guide} {i}")
        curve = _spline([(10 * k, rng.uniform(-4, 4)) for k in range(4)])
        guide = moved(_spline_wire(curve, 1), translation(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(3, 8)))
        path, along = BRepAdaptor.BRepAdaptor_Curve(edges(_spline_wire(curve, 1))[0]), BRepAdaptor.BRepAdaptor_Curve(edges(guide)[0])
        law = GeomFill.GeomFill_GuideTrihedronAC(along)
        law.SetCurve(path)
        if not whole_guide:
            start = rng.uniform(0, .6)
            law.Origine(start, start + rng.uniform(.2, 1 - start))
        first, last = path.FirstParameter(), path.LastParameter()
        step = 1e-5 * (last - first)
        for share in (.1, .3, .5, .7, .9):
            t = first + share * (last - first)
            second, before, after = [gp.gp_Vec() for _ in range(9)], [gp.gp_Vec() for _ in range(6)], [gp.gp_Vec() for _ in range(6)]
            law.D2(t, *second)
            law.D1(t - step, *before)
            law.D1(t + step, *after)
            for axis in range(3):                                      # tangent, normal, binormal: each with its derivatives
                found, expected = second[3 * axis + 2], after[2 * axis + 1].Subtracted(before[2 * axis + 1]).Divided(2 * step)
                if found.Subtracted(expected).Magnitude() > 1e-4 * max(1.0, expected.Magnitude()):
                    bad.append((i, share, axis, found.Magnitude(), expected.Magnitude()))
    assert bad == []
