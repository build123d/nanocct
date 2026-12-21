"""nanocct's OCCT patch 0016 (build123d #1123, #1363): a hole through a curved face across the period line stays where it is.

The hole's loop consists of B-spline edges, which ShapeUpgrade_UnifySameDomain merges into one. Where the face lies across the line
at which the surface's angle starts again, unpatched OCCT gave the merged edge a pcurve a period away from the rest of the face: an
invalid solid. The solids are built in memory: one written and read back does not show the defect."""
import math
import random
from typing import Callable

import pytest

from nanocct import BRepAlgoAPI, BRepPrimAPI, TopoDS, gp
from patch_shapes import arc, cut, line, merge_errors, planar_face, revolved, unified
from touching_pipes import fuse_errors, random_pipes, shared_volume

Z_AXIS = gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1), gp.gp_Dir(1, 0, 0))


def _shell_piece(inner: float, outer: float, start: float, span: float, height: float) -> TopoDS.TopoDS_Shape:
    """A piece of a tube, extruded: its cylinders have the angles of the arcs, so that a piece across 0 lies across the period."""
    def at(radius: float, angle: float) -> gp.gp_Pnt:
        return gp.gp_Pnt(radius * math.cos(angle), radius * math.sin(angle), 0)
    end = start + span
    face = planar_face(arc(Z_AXIS, inner, start, end), line(at(inner, end), at(outer, end)), arc(Z_AXIS, outer, start, end),
                       line(at(outer, start), at(inner, start)))
    return BRepPrimAPI.BRepPrimAPI_MakePrism(face, gp.gp_Vec(0, 0, height)).Shape()


def _drill(radius: float, length: float, angle: float, z: float, seam: float, middle: float) -> TopoDS.TopoDS_Shape:
    """A cylinder across the Z axis at the given angle, its middle at the distance `middle`; seam: turned about itself."""
    c, s = math.cos(angle), math.sin(angle)
    start = gp.gp_Pnt((middle - length / 2) * c, (middle - length / 2) * s, z)
    axes = gp.gp_Ax2(start, gp.gp_Dir(c, s, 0), gp.gp_Dir(-s * math.cos(seam), c * math.cos(seam), math.sin(seam)))
    return BRepPrimAPI.BRepPrimAPI_MakeCylinder(axes, radius, length).Shape()


def _issue_1123(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return cut(_shell_piece(50, 60, math.radians(-30), math.radians(60), 50), _drill(10, 100, 0.0, 25, rng.uniform(0, 2 * math.pi), 55))


def _holed_shell(rng: random.Random, across: bool) -> TopoDS.TopoDS_Shape:
    span = rng.choice((60, 90, 120, 200))
    start = -span / 2 + rng.uniform(-.3, .3) * span if across else rng.uniform(20, 340 - span)
    inner, height = rng.uniform(30, 60), rng.uniform(30, 60)
    outer = inner + rng.uniform(5, 15)
    radius = rng.uniform(2, min(.4 * height, .3 * math.radians(span) * inner))
    angle, z = math.radians(start + span * rng.uniform(.3, .7)), rng.uniform(radius + 1, height - radius - 1)
    tool = _drill(radius, 4 * outer, angle, z, rng.uniform(0, 2 * math.pi), (inner + outer) / 2)
    return cut(_shell_piece(inner, outer, math.radians(start), math.radians(span), height), tool)


def _shell_across_the_period(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _holed_shell(rng, True)


def _shell_clear_of_the_period(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _holed_shell(rng, False)


def _drilled_bar(rng: random.Random, top: float) -> TopoDS.TopoDS_Shape:
    """A full cylinder or cone with a hole across its axis: on the seam, opposite to it or anywhere."""
    bottom, height = rng.uniform(4, 10), rng.uniform(15, 30)
    radius = rng.uniform(.5, min(.3 * height, .5 * bottom))
    angle = rng.choice((0.0, math.pi, rng.uniform(0, 2 * math.pi)))
    tool = _drill(radius, 4 * bottom, angle, rng.uniform(radius + 1, height - radius - 1), rng.uniform(0, 2 * math.pi), 0.0)
    return cut(revolved([(0, 0), (bottom, 0), (top * bottom, height), (0, height)]), tool)


def _drilled_cylinder(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _drilled_bar(rng, 1.0)


def _drilled_cone(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _drilled_bar(rng, .6)


def _ring(kind: str, inner: float, wall: float, height: float) -> tuple[TopoDS.TopoDS_Shape, float, float]:
    """(a full ring round the Z axis, the height and the distance of the middle of its wall)."""
    if kind == "cylinder":
        return revolved([(inner, 0), (inner + wall, 0), (inner + wall, height), (inner, height)]), height / 2, inner + wall / 2
    if kind == "cone":
        slope = .4 * height
        profile = [(inner, 0), (inner + wall, 0), (inner + wall + slope, height), (inner + slope, height)]
        return revolved(profile), height / 2, inner + slope / 2 + wall / 2
    if kind == "torus":
        return BRepPrimAPI.BRepPrimAPI_MakeTorus(inner + wall, wall).Shape(), 0.0, inner + wall
    limit = math.radians(50)                                           # a sphere's shell, 50 degrees up and down
    outside, inside = (BRepPrimAPI.BRepPrimAPI_MakeSphere(r, -limit, limit).Shape() for r in (inner + wall, inner))
    return cut(outside, inside), 0.0, inner + wall / 2


def _ring_piece(rng: random.Random, kind: str) -> TopoDS.TopoDS_Shape:
    """A piece of the ring, three of four across the period line, merged once like a boolean of build123d, then drilled."""
    span, inner, wall, height = math.radians(rng.uniform(30, 160)), rng.uniform(15, 30), rng.uniform(3, 8), rng.uniform(15, 30)
    middle_angle = 0.0 if rng.random() < .75 else rng.uniform(.6, 1.0) * (math.pi - span / 2)
    ring, z, middle = _ring(kind, inner, wall, height)
    start = middle_angle - span / 2
    axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, -100), gp.gp_Dir(0, 0, 1), gp.gp_Dir(math.cos(start), math.sin(start), 0))
    sector = BRepPrimAPI.BRepPrimAPI_MakeCylinder(axes, 200, 300, span).Shape()
    piece = unified(BRepAlgoAPI.BRepAlgoAPI_Common(ring, sector).Shape())
    radius = .5 * wall if kind == "torus" else min(.25 * (inner if kind == "sphere" else height), .25 * inner * span)
    tool = _drill(radius, 4 * (inner + 2 * wall + height), middle_angle + rng.uniform(-.3, .3) * span, z, rng.uniform(0, 2 * math.pi), middle)
    return cut(piece, tool)


def _cylinder_ring_piece(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _ring_piece(rng, "cylinder")


def _cone_ring_piece(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _ring_piece(rng, "cone")


def _sphere_ring_piece(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _ring_piece(rng, "sphere")


def _torus_ring_piece(rng: random.Random) -> TopoDS.TopoDS_Shape:
    return _ring_piece(rng, "torus")


SETS: tuple[tuple[Callable[[random.Random], TopoDS.TopoDS_Shape], int], ...] = (
    (_issue_1123, 16), (_shell_across_the_period, 80), (_shell_clear_of_the_period, 80), (_drilled_cylinder, 50), (_drilled_cone, 50),
    (_cylinder_ring_piece, 40), (_cone_ring_piece, 40), (_sphere_ring_piece, 40), (_torus_ring_piece, 40))


@pytest.mark.parametrize("make, number", SETS, ids=[make.__name__.strip("_") for make, _ in SETS])
def test_a_hole_stays_in_its_face_when_its_edges_are_merged(make, number):
    """The volume is compared with the solid's before the merge: there is no simple formula for a hole through a curved wall."""
    errors = {i: merge_errors(make(random.Random(f"0016 {make.__name__} {i}")), None) for i in range(number)}
    assert {i: error for i, error in errors.items() if error != ""} == {}


@pytest.mark.parametrize("number", [11, 27, 31, 49, 63])
def test_a_merged_seam_of_a_closed_surface_keeps_its_two_sides(number):
    """The side of a loft is closed without being periodic. The loop in which two pipes that touch from inside intersect cuts the seam of
    the large one into pieces; both pcurves of the merged seam came out on one side of the face. Unpatched OCCT is right here."""
    small, large, made, fuzzy, _ = random_pipes(number)
    assert made == "lofted"
    expected = small.volume() + large.volume() - shared_volume(small, large, 121)
    assert fuse_errors(small, large, expected, made, fuzzy, [(180, 180)]) == []
