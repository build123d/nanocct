"""nanocct's OCCT patches 0001 to 0003 and 0022 to 0025 for cut and common; the tests of the single patches check fuses.

Touching pipes, against exact volumes: unpatched OCCT gives a wrong one in most of these pairs, OCCT with 0001 to 0021 in each of them but
number 8. And other bodies that touch or cross, as B-splines, whose fuse, cut and common have to add up: without 0022 OCCT loses the small
one of a pair whose bases touch; the others are right without the patches as well."""
import math
import random
from collections.abc import Callable

import pytest

from nanocct import BRepAlgoAPI, BRepBuilderAPI, BRepPrimAPI, TopoDS, gp
from patch_shapes import is_valid, precise_volume
from touching_pipes import boolean, cut_and_common_errors


@pytest.mark.parametrize("number", [3, 4, 8, 11, 33, 40, 54])
def test_the_volumes_of_touching_pipes(number):
    """Random pipes, with 4 positions of the seams each."""
    assert cut_and_common_errors(number) == []


def _axes(point: tuple[float, float, float], rng: random.Random) -> gp.gp_Ax2:
    """Upright, with the seam often at a right angle, where the bodies touch."""
    turn = math.radians(rng.choice((0, 90, 180, 270, rng.uniform(0, 360))))
    return gp.gp_Ax2(gp.gp_Pnt(*point), gp.gp_Dir(0, 0, 1), gp.gp_Dir(math.cos(turn), math.sin(turn), 0))


def _cone(axes: gp.gp_Ax2, radius: float, rng: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeCone(axes, radius, radius * rng.uniform(.2, .9), rng.uniform(10, 50)).Shape()


def _cylinder(axes: gp.gp_Ax2, radius: float, rng: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeCylinder(axes, radius, rng.uniform(10, 50)).Shape()


def _sphere(axes: gp.gp_Ax2, radius: float, rng: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeSphere(axes, radius).Shape()


def _torus(axes: gp.gp_Ax2, radius: float, rng: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeTorus(axes, radius, radius * rng.uniform(.2, .5)).Shape()


Maker = Callable[[gp.gp_Ax2, float, random.Random], TopoDS.TopoDS_Shape]


def _bases_that_touch(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, TopoDS.TopoDS_Shape]:
    makers: tuple[Maker, ...] = (_cone, _cylinder)
    large = rng.uniform(8, 20)
    small = large * rng.uniform(.3, .8)
    return (rng.choice(makers)(_axes((0, 0, 0), rng), large, rng),
            rng.choice(makers)(_axes((small - large, 0, 0), rng), small, rng))


def _a_sphere_that_touches(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, TopoDS.TopoDS_Shape]:
    makers: tuple[Maker, ...] = (_cylinder, _sphere, _torus)
    large = rng.uniform(8, 20)
    small = large * rng.uniform(.3, .8)
    return (rng.choice(makers)(_axes((0, 0, 0), rng), large, rng),
            _sphere(_axes((large - small, 0, rng.uniform(0, 10)), rng), small, rng))


def _bodies_that_cross(rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, TopoDS.TopoDS_Shape]:
    makers: tuple[Maker, ...] = (_cone, _cylinder, _sphere, _torus)
    large = rng.uniform(8, 20)
    axes = _axes((rng.uniform(-large, large), rng.uniform(-large, large), rng.uniform(-large, large)), rng)
    axes.Rotate(gp.gp_Ax1(axes.Location(), gp.gp_Dir(rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))), rng.uniform(.1, 6))
    return rng.choice(makers)(_axes((0, 0, 0), rng), large, rng), rng.choice(makers)(axes, large * rng.uniform(.3, .8), rng)


@pytest.mark.parametrize("make", [_bases_that_touch, _a_sphere_that_touches, _bodies_that_cross], ids=lambda make: make.__name__.strip("_"))
def test_the_volumes_of_other_bodies_add_up(make):
    """Common and what is left of the first one make the first one; fuse and common make both."""
    bad = []
    for i in range(30):
        bodies = make(random.Random(f"booleans {make.__name__} {i}"))
        first, second = (BRepBuilderAPI.BRepBuilderAPI_NurbsConvert(body, True).Shape() for body in bodies)
        results = [boolean(maker(), first, second, 0.0, keeps_input=True)
                   for maker in (BRepAlgoAPI.BRepAlgoAPI_Fuse, BRepAlgoAPI.BRepAlgoAPI_Cut, BRepAlgoAPI.BRepAlgoAPI_Common)]
        fused, left, common = (precise_volume(result) for result in results)
        one, two = precise_volume(first), precise_volume(second)
        if not (all(is_valid(result) for result in results) and left + common == pytest.approx(one, rel=1e-4)
                and fused + common == pytest.approx(one + two, rel=1e-4)):
            bad.append((i, [is_valid(result) for result in results], fused, left, common, one, two))
    assert bad == []
