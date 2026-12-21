"""nanocct's OCCT patch 0015 (OCCT #1541): a circle merged from several arcs keeps its pcurve in step with its curve in space.

A sphere's seam splits the circle in which it cuts another face into arcs. ShapeUpgrade_UnifySameDomain joins them into one closed
edge; unpatched OCCT joined the arcs' pcurves in another order than the arcs, so the merged edge started at two different points: an
invalid solid, or one with a face missing."""
import math
import random
from typing import Callable

import pytest

from nanocct import BRepPrimAPI, TopoDS, gp
from patch_shapes import cut, fused, merge_errors, moved, random_rotation, rotation, translation


def _box() -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(-.5, -.5, -.5), 1.0, 1.0, 1.0).Shape()


def _sphere(radius: float, wedges: int = 1) -> TopoDS.TopoDS_Shape:
    """wedges: fused from so many slices, a face each, so that a circle on it has as many arcs."""
    if wedges == 1:
        return BRepPrimAPI.BRepPrimAPI_MakeSphere(radius).Shape()
    wedge = BRepPrimAPI.BRepPrimAPI_MakeSphere(radius, 2 * math.pi / wedges).Shape()
    result = wedge
    for k in range(1, wedges):
        result = fused(result, moved(wedge, rotation((0, 0, 0), (0, 0, 1), k * 2 * math.pi / wedges)))
    return result


def _box_minus_cap(rng: random.Random, wedges: int) -> tuple[TopoDS.TopoDS_Shape, float, int]:
    """The sphere's centre lies beyond a face of the box, and only that face is cut: a cap is removed."""
    radius = rng.uniform(.15, .45)
    depth = rng.uniform(.05, .9) * radius
    x, y = rng.uniform(-.45 + radius, .45 - radius), rng.uniform(-.45 + radius, .45 - radius)
    tool = moved(moved(_sphere(radius, wedges), random_rotation(rng)), translation(x, y, .5 + radius - depth))
    axis, angle = rng.choice([((1, 0, 0), k * math.pi / 2) for k in range(4)] + [((0, 1, 0), math.pi / 2), ((0, 1, 0), -math.pi / 2)])
    return cut(_box(), moved(tool, rotation((0, 0, 0), axis, angle))), 1 - math.pi * depth ** 2 * (3 * radius - depth) / 3, 7


def _cap(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float, int]:
    return _box_minus_cap(rng, 1)


def _cap_of_a_sphere_in_wedges(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float, None]:
    """Any number of faces: where the sphere's pole lies on the cap the wedges meet in it, and OCCT keeps them apart."""
    solid, volume, _ = _box_minus_cap(rng, rng.randrange(2, 7))
    return solid, volume, None


def _sphere_on_the_axis(rng: random.Random, top: float | None) -> tuple[TopoDS.TopoDS_Shape, float, None]:
    """A cylinder (top None) or a truncated cone, 2 high, minus a sphere wider than it with its centre on the axis."""
    bottom = rng.uniform(.3, .6)
    radius, centre = rng.uniform(bottom * 1.05, bottom * 1.8), rng.uniform(.2, 1.8)
    if top is None:
        body, slope = BRepPrimAPI.BRepPrimAPI_MakeCylinder(bottom, 2.0).Shape(), 0.0
    else:
        body, slope = BRepPrimAPI.BRepPrimAPI_MakeCone(bottom, top, 2.0).Shape(), (top - bottom) / 2
    tool, turn = moved(moved(_sphere(radius), random_rotation(rng)), translation(0, 0, centre)), random_rotation(rng)
    # what is left is the body's section minus the sphere's, both parabolas in z: Simpson's rule is exact between their crossings
    a, b, c = 1 + slope ** 2, bottom * slope - centre, bottom ** 2 + centre ** 2 - radius ** 2
    root = math.sqrt(max(0.0, b * b - a * c))
    stops = sorted(min(2.0, max(0.0, z)) for z in (0, 2, (-b - root) / a, (-b + root) / a, centre - radius, centre + radius))
    left = 0.0
    for z0, z1 in zip(stops, stops[1:]):
        section = [max(0.0, (bottom + slope * z) ** 2 - max(0.0, radius ** 2 - (z - centre) ** 2)) for z in (z0, (z0 + z1) / 2, z1)]
        left += math.pi * (z1 - z0) * (section[0] + 4 * section[1] + section[2]) / 6
    return cut(moved(body, turn), moved(tool, turn)), left, None


def _cylinder_minus_sphere(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float, None]:
    return _sphere_on_the_axis(rng, None)


def _cone_minus_sphere(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float, None]:
    return _sphere_on_the_axis(rng, .1)


def _sphere_inside(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float, int]:
    """No circle: right without the patch too, as are the next two."""
    radius = rng.uniform(.1, .3)
    centre = [rng.uniform(-.5 + radius, .5 - radius) for _ in range(3)]
    return cut(_box(), moved(moved(_sphere(radius), random_rotation(rng)), translation(*centre))), 1 - 4 * math.pi * radius ** 3 / 3, 7


def _sphere_at_an_edge_or_corner(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, None, int]:
    centre = [rng.choice((-.5, .5)) for _ in range(3)]
    if rng.random() < .5:
        centre[rng.randrange(3)] = rng.uniform(-.3, .3)
    return cut(_box(), moved(moved(_sphere(rng.uniform(.2, .45)), random_rotation(rng)), translation(*centre))), None, 7


def _torus(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, None, None]:
    torus = BRepPrimAPI.BRepPrimAPI_MakeTorus(rng.uniform(.25, .4), rng.uniform(.05, .12)).Shape()
    move = translation(rng.uniform(-.2, .2), rng.uniform(-.2, .2), rng.uniform(.35, .6))
    return cut(_box(), moved(moved(torus, random_rotation(rng)), move)), None, None


SETS: tuple[tuple[Callable, int], ...] = (
    (_cap, 300), (_cap_of_a_sphere_in_wedges, 100), (_cylinder_minus_sphere, 60), (_cone_minus_sphere, 60), (_sphere_inside, 60),
    (_sphere_at_an_edge_or_corner, 50), (_torus, 50))


@pytest.mark.parametrize("make, number", SETS, ids=[make.__name__.strip("_") for make, _ in SETS])
def test_a_circle_merged_from_arcs_starts_at_one_point(make, number):
    errors = {i: merge_errors(*make(random.Random(f"0015 {make.__name__} {i}"))) for i in range(number)}
    assert {i: error for i, error in errors.items() if error != ""} == {}
