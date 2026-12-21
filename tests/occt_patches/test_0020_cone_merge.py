"""nanocct's OCCT patch 0020 (nanocct #6): ShapeUpgrade_UnifySameDomain merges the faces of one cone with their pcurves in place.

Unpatched OCCT moves the pcurves of the second face by the distance of the two origins along the axis instead of along the cone's
side. The merged solid is invalid, or valid with an edge off the cone by up to several units, hidden in the edge tolerance: only
the pcurves and the tolerance show it, not the volume."""
import math
import random
from typing import Callable, NamedTuple

import pytest

from nanocct import BRepBuilderAPI, BRepPrimAPI, ShapeUpgrade, TopLoc, TopoDS, gp
from patch_shapes import (cut, edge_tolerance, faces, fused, is_valid, located, pcurve_deviation, revolved, revolved_volume, rotation,
                          volume)


class Body(NamedTuple):
    solid: TopoDS.TopoDS_Shape
    volume: float
    merged_faces: tuple[int, ...]          # the numbers of faces the merged solid may have


class Cone(NamedTuple):
    """One truncated cone (a full one where top is 0) of the given height, made of two pieces that meet at `joint`."""
    bottom: float
    top: float
    height: float
    joint: float

    @property
    def middle(self) -> float:
        return self.bottom + self.joint / self.height * (self.top - self.bottom)

    @property
    def volume(self) -> float:
        return math.pi * self.height * (self.bottom ** 2 + self.bottom * self.top + self.top ** 2) / 3


def _random_cone(rng: random.Random) -> Cone:
    bottom, top, height = rng.uniform(6, 30), rng.uniform(6, 30), rng.uniform(5, 30)
    if abs(bottom - top) < .5:
        top = bottom + 1
    return Cone(bottom, top, height, rng.uniform(.15, .85) * height)


def _piece(z0: float, r0: float, z1: float, r1: float, seam: float, down: bool, mirrored: bool) -> TopoDS.TopoDS_Shape:
    """A piece of a cone or cylinder on the Z axis; down: made from its top with the axis downwards; mirrored: a left-handed copy."""
    z, bottom, top = (z1, r1, r0) if down else (z0, r0, r1)
    axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, z), gp.gp_Dir(0, 0, -1 if down else 1), gp.gp_Dir(math.cos(seam), math.sin(seam), 0))
    if r0 == r1:
        shape = BRepPrimAPI.BRepPrimAPI_MakeCylinder(axes, r0, z1 - z0).Shape()
    else:
        shape = BRepPrimAPI.BRepPrimAPI_MakeCone(axes, bottom, top, z1 - z0).Shape()
    if not mirrored:
        return shape
    mirror = gp.gp_Trsf()
    mirror.SetMirror(gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(-math.sin(seam * .7), math.cos(seam * .7), 0)))
    return BRepBuilderAPI.BRepBuilderAPI_Transform(shape, mirror, True).Shape()


def _stack(cone: Cone, rng: random.Random, turned: bool) -> TopoDS.TopoDS_Shape:
    """The two pieces, one on the other, their seams anywhere; turned: each may also be upside down or mirrored."""
    flips = [turned and rng.random() < .5 for _ in range(4)]
    return fused(_piece(0, cone.bottom, cone.joint, cone.middle, rng.uniform(0, 6.28), flips[0], flips[1]),
                 _piece(cone.joint, cone.middle, cone.height, cone.top, rng.uniform(0, 6.28), flips[2], flips[3]))


def _stacked(rng: random.Random) -> Body:
    cone = _random_cone(rng)
    return Body(_stack(cone, rng, False), cone.volume, (3,))


def _stacked_turned(rng: random.Random) -> Body:
    cone = _random_cone(rng)
    return Body(_stack(cone, rng, True), cone.volume, (3,))


def _stacked_located(rng: random.Random) -> Body:
    cone = _random_cone(rng)
    move = rotation((1, 2, 3), (rng.uniform(-1, 1), rng.uniform(-1, 1), 1), rng.uniform(.2, 6))
    return Body(located(_stack(cone, rng, False), TopLoc.TopLoc_Location(move)), cone.volume, (3,))


def _stacked_with_tip(rng: random.Random) -> Body:
    cone = _random_cone(rng)._replace(top=0.0)
    return Body(_stack(cone, rng, False), cone.volume, (2, 3))         # OCCT gives up the merge at a tip: 3, and valid


def _stacked_with_hole(rng: random.Random) -> Body:
    """A blind hole from the axis outwards, across the joint of the pieces."""
    cone = _random_cone(rng)
    angle, radius = rng.uniform(0, 6.28), rng.uniform(.5, min(3., cone.height * .12))
    axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, cone.joint + rng.uniform(-.5, .5) * radius), gp.gp_Dir(math.cos(angle), math.sin(angle), 0))
    solid = cut(_stack(cone, rng, True), BRepPrimAPI.BRepPrimAPI_MakeCylinder(axes, radius, 60.).Shape())
    return Body(solid, volume(solid), (5,))                            # no formula: the volume before the merge


def _stacked_cylinders(rng: random.Random) -> Body:
    cylinder = _random_cone(rng)
    cylinder = cylinder._replace(top=cylinder.bottom)
    return Body(_stack(cylinder, rng, True), cylinder.volume, (3,))


def _side(cone: Cone, parts: list[float], up: int) -> list[tuple[float, float]]:
    """The profile of the cone with its sloping side in collinear pieces; up -1: drawn downwards, which turns the surfaces' axis."""
    points = [(cone.bottom + q * (cone.top - cone.bottom), up * q * cone.height) for q in [0.0, *parts, 1.0]]
    return [(0, 0), *points] + ([(0, up * cone.height)] if cone.top > 0 else [])


def _revolved(rng: random.Random) -> Body:
    cone = _random_cone(rng)
    return Body(revolved(_side(cone, [cone.joint / cone.height], rng.choice((-1, 1)))), cone.volume, (3,))


def _revolved_in_many_pieces(rng: random.Random) -> Body:
    cone = _random_cone(rng)
    parts = sorted(rng.uniform(.05, .95) for _ in range(rng.choice((2, 3, 4))))
    return Body(revolved(_side(cone, parts, rng.choice((-1, 1)))), cone.volume, (3,))


def _revolved_in_part(rng: random.Random) -> Body:
    cone, angle = _random_cone(rng), rng.uniform(.4, 5.9)
    solid = revolved(_side(cone, [cone.joint / cone.height], rng.choice((-1, 1))), angle)
    return Body(solid, cone.volume * angle / (2 * math.pi), (5,))


def _revolved_with_tip(rng: random.Random) -> Body:
    cone = _random_cone(rng)._replace(top=0.0)
    return Body(revolved(_side(cone, [cone.joint / cone.height], rng.choice((-1, 1)))), cone.volume, (2, 3))


def _two_different_cones(rng: random.Random) -> Body:
    """They meet in a circle, but are not one cone: nothing to merge."""
    r1, r2, length = rng.uniform(6, 30), rng.uniform(6, 30), rng.uniform(5, 30)
    profile = [(0, 0), (r1, 0), (r2, length), (r2 + (3 if r2 >= r1 else -3), 3 * length), (0, 3 * length)]
    return Body(revolved(profile), revolved_volume(profile), (4,))


BODIES: tuple[Callable[[random.Random], Body], ...] = (
    _stacked, _stacked_turned, _stacked_located, _stacked_with_tip, _stacked_with_hole, _stacked_cylinders, _revolved, _revolved_in_many_pieces,
    _revolved_in_part, _revolved_with_tip, _two_different_cones)


@pytest.mark.parametrize("make", BODIES, ids=lambda make: make.__name__.strip("_"))
def test_the_faces_of_one_cone_merge_with_their_edges_on_it(make):
    bad = []
    for i in range(60):
        body = make(random.Random(f"0020 {make.__name__} {i}"))
        before = (faces(body.solid), pcurve_deviation(body.solid), edge_tolerance(body.solid))
        try:
            unify = ShapeUpgrade.ShapeUpgrade_UnifySameDomain(body.solid, True, True, True)
            unify.AllowInternalEdges(False)
            unify.Build()
            merged = unify.Shape()
        except Exception as error:                                     # noqa: BLE001 - any OCCT exception is a failed case
            bad.append((i, f"{type(error).__name__}: {error}"))
            continue
        found = dict(valid=is_valid(merged), volume=volume(merged), faces=len(faces(merged)), deviation=pcurve_deviation(merged),
                     tolerance=edge_tolerance(merged))
        if not (found["valid"] and found["volume"] == pytest.approx(body.volume, rel=1e-5) and found["faces"] in body.merged_faces
                and found["deviation"] < max(1e-5, 3 * before[1]) and found["tolerance"] < max(1e-5, 3 * before[2])):
            bad.append((i, found, f"volume {body.volume}, faces {body.merged_faces}"))
    assert bad == []
