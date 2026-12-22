"""nanocct's OCCT patch 0005 (build123d #1597): a closed curve on a cone is projected onto it in one piece across the seam.

ProjLib unwraps the angle of a curve that crosses the line where the surface's angle starts again; for a cone unpatched OCCT did not.
The projected curve jumped by a full turn, and a boolean of two cone faces round the seam returned the first one unchanged. Of a closed curve
it looked at every second point only and left out the last ones, so a curve that goes right round the cone was cut at a wrong place."""
import math
import random

import pytest

from nanocct import (BRepAdaptor, BRepAlgoAPI, BRepGProp, BRepPrimAPI, ElSLib, Geom, GeomAbs, GeomAPI, GeomProjLib, GProp, NCollection, TopoDS, gp)
from patch_shapes import cut, faces, is_valid, random_rotation, unified


def _projection_error(surface: Geom.Geom_Surface, points: list[gp.gp_Pnt]) -> float:
    """The largest distance of the closed curve through the points from its projection onto the surface."""
    array = NCollection.NCollection_HArray1[gp.gp_Pnt](1, len(points))
    for i, point in enumerate(points, 1):
        array.SetValue(i, point)
    maker = GeomAPI.GeomAPI_Interpolate(array, True, 1e-7)
    maker.Perform()
    curve = maker.Curve()
    first, last = curve.FirstParameter(), curve.LastParameter()
    projected = GeomProjLib.GeomProjLib.Curve2d_s(curve, first, last, surface)
    pcurve = projected[0] if isinstance(projected, tuple) else projected
    worst = 0.0
    for k in range(65):
        t = first + (last - first) * k / 64
        uv = pcurve.Value(t)
        worst = max(worst, surface.Value(uv.X(), uv.Y()).Distance(curve.Value(t)))
    return worst


@pytest.mark.parametrize("where", ["across the seam", "clear of the seam"])
@pytest.mark.parametrize("kind", ["cone", "cylinder"])
def test_a_closed_curve_is_projected_in_one_piece(kind, where):
    bad = []
    for i in range(100):
        rng = random.Random(f"0005 projection {kind} {where} {i}")
        axes = gp.gp_Ax3(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1), gp.gp_Dir(1, 0, 0)).Transformed(random_rotation(rng))
        radius = rng.uniform(3, 10)
        surface = (Geom.Geom_ConicalSurface(axes, math.radians(rng.uniform(5, 60)) * rng.choice((-1, 1)), radius) if kind == "cone"
                   else Geom.Geom_CylindricalSurface(axes, radius))
        half_width, half_height = rng.uniform(.1, .5), rng.uniform(.05, .2) * radius
        middle = rng.uniform(-.8, .8) * half_width if where == "across the seam" else rng.uniform(.7, 5.5)
        start = rng.uniform(0, 2 * math.pi)                            # where the curve begins: on either side of the seam
        turns = [start + 2 * math.pi * k / 48 for k in range(48)]
        error = _projection_error(surface, [surface.Value(middle + half_width * math.cos(t), half_height * math.sin(t)) for t in turns])
        if error > 1e-3:
            bad.append((i, error))
    assert bad == []


def _distance_from_exact_projection(surface: Geom.Geom_Surface, points: list[gp.gp_Pnt]) -> float:
    """The largest distance between the projection of the closed curve through the points and the feet of its points on the surface."""
    array = NCollection.NCollection_HArray1[gp.gp_Pnt](1, len(points))
    for i, point in enumerate(points, 1):
        array.SetValue(i, point)
    maker = GeomAPI.GeomAPI_Interpolate(array, True, 1e-7)
    maker.Perform()
    curve = maker.Curve()
    first, last = curve.FirstParameter(), curve.LastParameter()
    projected = GeomProjLib.GeomProjLib.Curve2d_s(curve, first, last, surface)
    pcurve = projected[0] if isinstance(projected, tuple) else projected
    exact = surface.Cone() if isinstance(surface, Geom.Geom_ConicalSurface) else surface.Cylinder()
    worst = 0.0
    for k in range(201):
        t = first + (last - first) * k / 200
        uv = pcurve.Value(t)
        worst = max(worst, surface.Value(uv.X(), uv.Y()).Distance(surface.Value(*ElSLib.ElSLib.Parameters_s(exact, curve.Value(t)))))
    return worst


@pytest.mark.parametrize("start", ["anywhere", "on the seam"])
@pytest.mark.parametrize("waves", ["one wave", "many waves"])
@pytest.mark.parametrize("kind", ["cone", "cylinder"])
def test_a_curve_right_round_is_projected_in_one_piece(kind, waves, start):
    """A wavy line once round the surface, in either direction."""
    bad = []
    for i in range(60):
        rng = random.Random(f"0005 round {waves} {start} {i}")
        axes = gp.gp_Ax3(gp.gp_Pnt(rng.uniform(-50, 50), 3, 7), gp.gp_Dir(0, 0, 1), gp.gp_Dir(1, 0, 0)).Transformed(random_rotation(rng))
        radius = rng.uniform(1, 60)
        surface = (Geom.Geom_ConicalSurface(axes, math.radians(rng.uniform(2, 80)) * rng.choice((-1, 1)), radius) if kind == "cone"
                   else Geom.Geom_CylindricalSurface(axes, radius))
        height, shift = rng.uniform(.02, .2) * radius, rng.uniform(0, 2 * math.pi)
        number, sense = 1 if waves == "one wave" else rng.randint(2, 6), rng.choice((-1, 1))
        begin = 0.0 if start == "on the seam" else rng.uniform(0, 2 * math.pi)
        count = rng.randint(60, 140)
        turns = [2 * math.pi * k / count for k in range(count)]
        error = _distance_from_exact_projection(surface, [surface.Value(begin + sense * t, height * math.sin(number * t + shift)) for t in turns])
        if error > 1e-4 * radius:
            bad.append((i, error))
    assert bad == []


def _area(shape: TopoDS.TopoDS_Shape) -> float:
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.SurfaceProperties_s(shape, props)
    return props.Mass()


@pytest.mark.parametrize("where", ["across the seam", "clear of the seam"])
def test_a_cone_face_minus_a_smaller_one_leaves_the_ring(where):
    """Two faces cut out of a cone by cylinders with one axis, square to the cone: the difference is the ring between them."""
    bad = []
    for i in range(40):
        rng = random.Random(f"0005 ring {where} {i}")
        bottom, height = rng.uniform(8, 16), rng.uniform(5, 10)
        top = bottom * rng.uniform(.3, .7)
        solid = BRepPrimAPI.BRepPrimAPI_MakeCone(bottom, top, height).Shape()
        angle = rng.uniform(-.05, .05) if where == "across the seam" else rng.uniform(1, 5)
        lean = math.atan2(bottom - top, height)                        # the cone's normal points up by this angle
        normal = gp.gp_Dir(math.cos(angle) * math.cos(lean), math.sin(angle) * math.cos(lean), math.sin(lean))
        middle = (bottom + top) / 2
        axes = gp.gp_Ax2(gp.gp_Pnt(middle * math.cos(angle), middle * math.sin(angle), height / 2).Translated(gp.gp_Vec(normal).Multiplied(-top / 2)),
                         normal)
        outer = rng.uniform(.25, .4) * min(height, top)
        caps = []
        for radius in (outer, outer * rng.uniform(.4, .8)):
            tool = BRepPrimAPI.BRepPrimAPI_MakeCylinder(axes, radius, top).Shape()
            common = unified(BRepAlgoAPI.BRepAlgoAPI_Common(solid, tool).Shape())      # its edge on the cone is one closed edge now
            caps.append(next(f for f in faces(common) if BRepAdaptor.BRepAdaptor_Surface(f).GetType() == GeomAbs.GeomAbs_Cone))
        big, small = caps
        ring = cut(big, small)
        if not (is_valid(ring) and _area(ring) == pytest.approx(_area(big) - _area(small), rel=1e-4)):
            bad.append((i, is_valid(ring), _area(ring), _area(big) - _area(small)))
    assert bad == []
