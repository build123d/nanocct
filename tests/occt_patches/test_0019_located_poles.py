"""nanocct's OCCT patch 0019: the offset of a shape with a pole or a cone tip does not depend on where a location puts the shape.

Unpatched OCCT refuses such a shape once it is placed by a TopLoc_Location (BRepOffset_BadNormalsOnGeometry), and, past that check,
leaves the tip of the offset cone where it is without the location: a valid solid with a wrong volume."""
import math
import random

import pytest

from nanocct import BRepFilletAPI, BRepGProp, BRepOffset, BRepOffsetAPI, BRepPrimAPI, GProp, GeomAbs, TopLoc, TopoDS, gp
from patch_shapes import edges, faces, fused, is_valid, located, lowest_face, rotation, shape_list, translation, volume


def _sphere(size: float, _: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeSphere(size).Shape()


def _hemisphere(size: float, _: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeSphere(size, 0.0, math.pi / 2).Shape()


def _cone(size: float, _: random.Random) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeCone(size, 0.0, 1.5 * size).Shape()


def _two_cones(size: float, _: random.Random) -> TopoDS.TopoDS_Shape:
    """Base on base: a tip at each end."""
    below = BRepPrimAPI.BRepPrimAPI_MakeCone(gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, -1)), size, 0.0, 1.2 * size).Shape()
    return fused(BRepPrimAPI.BRepPrimAPI_MakeCone(size, 0.0, 1.5 * size).Shape(), below)


def _truncated_cone(size: float, _: random.Random) -> TopoDS.TopoDS_Shape:
    """No pole: unpatched OCCT gets it right too."""
    return BRepPrimAPI.BRepPrimAPI_MakeCone(size, size / 2, size).Shape()


def _rounded_box(size: float, rng: random.Random) -> TopoDS.TopoDS_Shape:
    """All 12 edges rounded: a piece of a sphere with a pole at every corner."""
    box = BRepPrimAPI.BRepPrimAPI_MakeBox(2 * size, 2 * size, 2 * size).Shape()
    maker = BRepFilletAPI.BRepFilletAPI_MakeFillet(box)
    radius = rng.uniform(4, 6)
    for edge in edges(box):
        maker.Add(radius, edge)
    return maker.Shape()


ARC, INTERSECTION = GeomAbs.GeomAbs_Arc, GeomAbs.GeomAbs_Intersection
# (the shape, the joins, whether its lowest face can be opened). A cone tip with the join by arc is another, older OCCT defect,
# with and without a location: an exception or an unbounded solid.
KINDS = ((_sphere, (ARC, INTERSECTION), False), (_hemisphere, (ARC, INTERSECTION), True), (_cone, (INTERSECTION,), True),
         (_two_cones, (INTERSECTION,), False), (_truncated_cone, (ARC, INTERSECTION), True), (_rounded_box, (ARC, INTERSECTION), False))


def _offset(shape, opening, distance, join):
    maker = BRepOffsetAPI.BRepOffsetAPI_MakeThickSolid()
    maker.MakeThickSolidByJoin(shape, shape_list(*opening), distance, 1e-4, BRepOffset.BRepOffset_Skin, True, False, join, True)
    return maker.Shape() if maker.IsDone() else None


def _centre(shape: TopoDS.TopoDS_Shape) -> gp.gp_Pnt:
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(shape, props)
    return props.CentreOfMass()


@pytest.mark.parametrize("make, joins, can_open", KINDS, ids=[kind[0].__name__.strip("_") for kind in KINDS])
def test_the_offset_of_a_located_shape_is_the_located_offset(make, joins, can_open):
    bad = []
    for i in range(40):
        rng = random.Random(f"0019 {make.__name__} {i}")
        shape = make(rng.uniform(10, 25), rng)
        distance, join = rng.choice((-1, 1)) * rng.uniform(.5, 3), rng.choice(joins)
        opening = [lowest_face(shape)] if can_open and rng.random() < .5 else []
        turn = rotation((1, 2, 3), (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)), rng.uniform(.1, 6))
        shift = translation(*(rng.uniform(-50, 50) for _ in range(3)))
        moves = [[TopLoc.TopLoc_Location(shift), TopLoc.TopLoc_Location(turn)], [TopLoc.TopLoc_Location(turn.Multiplied(shift))]]
        reference = _offset(shape, opening, distance, join)
        assert reference is not None and is_valid(reference), (i, "without a location")
        for move in moves:                                             # two locations, one in the other, and one
            result = _offset(located(shape, *move), [located(face, *move) for face in opening], distance, join)
            if result is None:
                bad.append((i, len(move), "not done"))
                continue
            centre = _centre(reference).Transformed(turn.Multiplied(shift))
            if not (is_valid(result) and volume(result) == pytest.approx(volume(reference), rel=1e-6)
                    and _centre(result).Distance(centre) < 1e-3 and len(faces(result)) == len(faces(reference))):
                bad.append((i, len(move), is_valid(result), volume(result), volume(reference)))
    assert bad == []


@pytest.mark.parametrize("distance", [-3.0, -1.0, 2.0])
def test_the_offsets_of_a_located_sphere_and_cone_have_the_exact_volume(distance):
    move = TopLoc.TopLoc_Location(rotation((1, 2, 3), (1, 1, 1), .7).Multiplied(translation(100, -20, 5)))
    sphere = _offset(located(BRepPrimAPI.BRepPrimAPI_MakeSphere(15.0).Shape(), move), [], distance, INTERSECTION)
    assert volume(sphere) == pytest.approx(4 / 3 * math.pi * (15 + distance) ** 3, rel=1e-6)
    cone = _offset(located(BRepPrimAPI.BRepPrimAPI_MakeCone(20.0, 0.0, 30.0).Shape(), move), [], distance, INTERSECTION)
    height = 30 + distance + distance * math.hypot(20, 30) / 20        # the base and the side moved outwards by distance
    assert volume(cone) == pytest.approx(math.pi * (height * 20 / 30) ** 2 * height / 3, rel=1e-6)
