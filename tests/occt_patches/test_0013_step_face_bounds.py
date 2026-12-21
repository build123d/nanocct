"""nanocct's OCCT patch 0013 (build123d #693, OCCT #1704): a STEP file uses every edge of a closed shell once in each direction.

Unpatched OCCT wrote the bound of some faces the wrong way round, mostly round fillets and chamfers of cylinders. OCCT itself heals that
when it reads the file; other programs show the face inside out or not at all. So the text of the file is checked, not what OCCT reads."""
import math
import random
import re
from collections import Counter
from pathlib import Path
from typing import Callable

import pytest

from nanocct import BRepAdaptor, BRepBuilderAPI, BRepFilletAPI, BRepPrimAPI, GeomAbs, IFSelect, STEPControl, TopoDS, gp
from patch_shapes import cut, edges, faces, fused, height, is_valid, lofted, moved, random_rotation, revolved, rounded_polygon, volume

ENTITY = re.compile(r"#(\d+)\s*=\s*([A-Z_0-9]+)\s*\((.*?)\)\s*;")


def _edges_used_twice_in_one_direction(step_text: str) -> list[tuple[str, bool]]:
    """ISO 10303-42: the sense in which a face uses an edge is the oriented edge's, composed with its face bound's and, for an oriented
    face, with that face's."""
    entities = {number: (kind, args) for number, kind, args in ENTITY.findall(re.sub(r"\s+", " ", step_text.split("DATA;", 1)[1]))}

    def refs(args: str) -> list[str]:
        return re.findall(r"#(\d+)", args)

    def sense(args: str) -> bool:
        return args.rstrip().endswith(".T.")
    uses: Counter = Counter()
    for kind, args in entities.values():
        if kind != "CLOSED_SHELL":
            continue
        for face in refs(args):
            flip, (face_kind, face_args) = False, entities[face]
            if face_kind == "ORIENTED_FACE":
                flip, (face_kind, face_args) = not sense(face_args), entities[refs(face_args)[-1]]
            for bound in refs(face_args)[:-1]:                         # the last reference is the surface
                bound_args = entities[bound][1]
                loop_kind, loop_args = entities[refs(bound_args)[0]]
                if loop_kind == "EDGE_LOOP":
                    for oriented in refs(loop_args):
                        edge_args = entities[oriented][1]
                        uses[(refs(edge_args)[0], (sense(edge_args) == sense(bound_args)) != flip)] += 1
    return sorted(use for use, count in uses.items() if count > 1)


def _circles(solid: TopoDS.TopoDS_Shape) -> list[TopoDS.TopoDS_Edge]:
    found: list[TopoDS.TopoDS_Edge] = []
    for edge in edges(solid):
        curve = BRepAdaptor.BRepAdaptor_Curve(edge)
        if curve.GetType() != GeomAbs.GeomAbs_Circle or any(edge.IsSame(other) for other in found):
            continue
        if curve.Circle().Radius() > 1e-6:                             # the tip of a cone is a circle too
            found.append(edge)
    return found


def _blended(solid: TopoDS.TopoDS_Shape, on: list[TopoDS.TopoDS_Edge], size: float, chamfer: bool) -> TopoDS.TopoDS_Shape:
    maker = BRepFilletAPI.BRepFilletAPI_MakeChamfer(solid) if chamfer else BRepFilletAPI.BRepFilletAPI_MakeFillet(solid)
    for edge in on:
        maker.Add(size, edge)
    return maker.Shape()


def _cylinder(radius: float, low: float, high: float) -> TopoDS.TopoDS_Shape:
    return BRepPrimAPI.BRepPrimAPI_MakeCylinder(gp.gp_Ax2(gp.gp_Pnt(0, 0, low), gp.gp_Dir(0, 0, 1)), radius, high - low).Shape()


def _extruded_disc(radius: float, rise: float) -> TopoDS.TopoDS_Shape:
    """As build123d extrudes a circle: rise < 0 downwards."""
    axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1))
    wire = BRepBuilderAPI.BRepBuilderAPI_MakeWire(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(gp.gp_Circ(axes, radius)).Edge()).Wire()
    return BRepPrimAPI.BRepPrimAPI_MakePrism(BRepBuilderAPI.BRepBuilderAPI_MakeFace(wire, True).Face(), gp.gp_Vec(0, 0, rise)).Shape()


def _puck(rng: random.Random) -> TopoDS.TopoDS_Shape:
    """The model of the issue: a disc, one or both rims rounded or chamfered."""
    radius, rise = rng.uniform(8, 15), rng.choice((-1, 1)) * rng.uniform(15, 40)
    solid = _extruded_disc(radius, rise)
    rims = _circles(solid)
    return _blended(solid, rims if rng.random() < .5 else [rng.choice(rims)], rng.uniform(.2, 5), rng.random() < .4)


def _tube(rng: random.Random) -> TopoDS.TopoDS_Shape:
    radius, rise = rng.uniform(10, 15), rng.uniform(15, 40)
    solid = cut(_extruded_disc(radius, rise), _cylinder(radius * rng.uniform(.3, .6), -1, rise + 1))
    return _blended(solid, _circles(solid), rng.uniform(.2, 1.5), rng.random() < .4)


def _boss_on_plate(rng: random.Random) -> TopoDS.TopoDS_Shape:
    """OCCT #1704: the foot of the boss (hollow fillet) or its top."""
    solid = fused(BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(-50, -50, -20), 100., 100., 20.).Shape(), _cylinder(rng.uniform(15, 25), 0, rng.uniform(30, 60)))
    rims = sorted(_circles(solid), key=lambda e: BRepAdaptor.BRepAdaptor_Curve(e).Value(0).Z())
    return _blended(solid, [rng.choice((rims[0], rims[-1]))], rng.uniform(1, 7), rng.random() < .3)


def _plate_with_hole(rng: random.Random) -> TopoDS.TopoDS_Shape:
    solid = cut(BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(-20, -20, 0), 40., 40., 20.).Shape(), _cylinder(rng.uniform(4, 12), -1, 21))
    return _blended(solid, _circles(solid), rng.uniform(.3, 3), rng.random() < .5)


def _revolution(rng: random.Random) -> TopoDS.TopoDS_Shape:
    """Cones on each other, a tip at the top. OCCT does not blend an edge between faces that are nearly tangent: 10 degrees at least."""
    bends = [0.0]
    while min(bends) < 10:
        profile = [(0, 0), (rng.uniform(5, 15), 0), (rng.uniform(5, 15), rng.uniform(10, 20)), (rng.uniform(2, 10), rng.uniform(22, 30)), (0, 32)]
        slopes = [math.degrees(math.atan2(z1 - z0, r1 - r0)) for (r0, z0), (r1, z1) in zip(profile, profile[1:])]
        bends = [abs(b - a) for a, b in zip(slopes, slopes[1:])]
    solid = revolved(profile)
    return _blended(solid, [rng.choice(_circles(solid))], .5, rng.random() < .5)


def _primitive(rng: random.Random) -> TopoDS.TopoDS_Shape:
    """Faces bounded by a seam and circles or poles only."""
    a, b = rng.uniform(4, 10), rng.uniform(1, 3)
    return rng.choice((lambda: BRepPrimAPI.BRepPrimAPI_MakeSphere(a), lambda: BRepPrimAPI.BRepPrimAPI_MakeTorus(2 * a, b),
                       lambda: BRepPrimAPI.BRepPrimAPI_MakeCone(a, b, 3 * a), lambda: BRepPrimAPI.BRepPrimAPI_MakeCone(a, 0., 3 * a),
                       lambda: BRepPrimAPI.BRepPrimAPI_MakeSphere(a, 0., math.pi / 2)))().Shape()


def _loft(rng: random.Random) -> TopoDS.TopoDS_Shape:
    size = rng.uniform(15, 25)
    corners = [(-size, -size), (size, -size), (size, size), (-size, size)]
    solid = lofted(rounded_polygon(corners, 4, 0), rounded_polygon([(.7 * x, .7 * y) for x, y in corners], 3, 20))
    top = max(faces(solid), key=height)
    return _blended(solid, edges(top), .5, False)


BODIES: tuple[Callable[[random.Random], TopoDS.TopoDS_Shape], ...] = (
    _puck, _tube, _boss_on_plate, _plate_with_hole, _revolution, _primitive, _loft)


@pytest.mark.parametrize("make", BODIES, ids=lambda make: make.__name__.strip("_"))
def test_every_edge_is_used_once_in_each_direction(make, tmp_path):
    bad = []
    for i in range(30):
        rng = random.Random(f"0013 {make.__name__} {i}")
        solid = make(rng)
        if rng.random() < .3:
            mirror = gp.gp_Trsf()
            mirror.SetMirror(gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1)))
            solid = moved(solid, mirror)
        if rng.random() < .5:
            solid = moved(solid, random_rotation(rng))
        path: Path = tmp_path / f"{i}.step"
        writer = STEPControl.STEPControl_Writer()
        writer.Transfer(solid, STEPControl.STEPControl_AsIs)
        assert writer.Write(str(path)) == IFSelect.IFSelect_RetDone
        twice = _edges_used_twice_in_one_direction(path.read_text())
        reader = STEPControl.STEPControl_Reader()
        reader.ReadFile(str(path))
        reader.TransferRoots()
        back = reader.OneShape()
        if not (twice == [] and is_valid(back) and volume(back) == pytest.approx(volume(solid), rel=1e-6)
                and len(faces(back)) == len(faces(solid))):
            bad.append((i, len(twice), is_valid(back), volume(back), volume(solid)))
    assert bad == []
