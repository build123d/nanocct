"""nanocct's OCCT patch 0006 (build123d #1464): a plane through an edge of a ruled face still cuts it along the second line.

The top of the body is the surface z = bilinear in x and y whose edge at y = 0 is level. A plane through that edge meets it in the edge
and in one more line across it. Unpatched OCCT took the place where the two lines meet for a tangent zone and lost the second line:
the cut did nothing. All numbers are exact: over the body, surface and plane differ by y * (slope(x) - the plane's slope).

The second line has to reach the edge as well: OCCT walks along it in ever shorter steps there, and stopped beside the edge or turned and went
on along it. That depends on the edge and on how the body lies in space."""
import math
import random

import numpy as np
import pytest

from nanocct import (BRepAdaptor, BRepAlgoAPI, BRepBuilderAPI, BRepFill, BRepOffsetAPI, BRepPrimAPI, GCPnts, Geom, NCollection, TopoDS, gp)
from patch_shapes import cut, edges, is_valid, line, moved, random_rotation, volume


class _Body:
    """0 <= x <= length, -width <= y <= 0; the top falls from the edge at y = 0 by a slope that goes from slopes[0] to slopes[1] in x."""

    def __init__(self, rng: random.Random) -> None:
        self.length, self.width, self.edge_z = rng.uniform(50, 200), rng.uniform(30, 120), rng.uniform(40, 80)
        limit = .8 * self.edge_z / self.width
        self.slopes = rng.uniform(.02, .3) * limit, rng.uniform(.5, 1) * limit
        if rng.random() < .5:
            self.slopes = self.slopes[1], self.slopes[0]
        share = rng.uniform(.15, .85)                                  # where along the edge the plane's second line starts
        self.plane_slope = self.slopes[0] + share * (self.slopes[1] - self.slopes[0])
        self.x = share * self.length
        self.place = random_rotation(rng)

    def _corner(self, x: float, y: float, slope: float) -> gp.gp_Pnt:
        return gp.gp_Pnt(x, y, self.edge_z + y * slope)

    def ruled_face(self) -> TopoDS.TopoDS_Shape:
        sides = [line(self._corner(x, -self.width, slope), self._corner(x, 0, slope)) for x, slope in zip((0, self.length), self.slopes)]
        return moved(BRepFill.BRepFill.Face_s(*sides), self.place)

    def solid(self) -> TopoDS.TopoDS_Shape:
        loft = BRepOffsetAPI.BRepOffsetAPI_ThruSections(True, True)
        for x, slope in zip((0, self.length), self.slopes):
            loft.AddWire(BRepBuilderAPI.BRepBuilderAPI_MakePolygon(gp.gp_Pnt(x, 0, 0), self._corner(x, 0, slope), self._corner(x, -self.width, slope),
                                                                   gp.gp_Pnt(x, -self.width, 0), True).Wire())
        loft.Build()
        return moved(loft.Shape(), self.place)

    def above_the_plane(self) -> TopoDS.TopoDS_Shape:
        """A block on the plane, larger than the body."""
        axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, self.edge_z), gp.gp_Dir(0, -self.plane_slope, 1), gp.gp_Dir(1, 0, 0))
        corner = gp.gp_Pnt(0, 0, self.edge_z).Translated(gp.gp_Vec(axes.XDirection()).Multiplied(-500).Added(gp.gp_Vec(axes.YDirection()).Multiplied(-500)))
        return moved(BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Ax2(corner, axes.Direction(), axes.XDirection()), 1000., 1000., 500.).Shape(), self.place)

    def plane(self) -> TopoDS.TopoDS_Face:
        plane = gp.gp_Pln(gp.gp_Pnt(0, 0, self.edge_z), gp.gp_Dir(0, -self.plane_slope, 1))
        return TopoDS.Face(moved(BRepBuilderAPI.BRepBuilderAPI_MakeFace(plane, -500., 500., -500., 500.).Face(), self.place))

    def volumes(self) -> tuple[float, float]:
        """(the body's, that of its part above the plane, which lies on the side of the smaller slopes)."""
        whole = self.length * (self.width * self.edge_z - self.width ** 2 / 2 * sum(self.slopes) / 2)
        reach = self.x if self.slopes[0] < self.slopes[1] else self.length - self.x
        return whole, self.width ** 2 / 2 * abs(min(self.slopes) - self.plane_slope) * reach / 2


def _length(shape: TopoDS.TopoDS_Shape) -> float:
    return sum(GCPnts.GCPnts_AbscissaPoint.Length_s(BRepAdaptor.BRepAdaptor_Curve(e)) for e in edges(shape))


def test_the_section_has_the_edge_and_the_line_across():
    bad = []
    for i in range(60):
        body = _Body(random.Random(f"0006 {i}"))
        section = BRepAlgoAPI.BRepAlgoAPI_Section(body.ruled_face(), body.plane()).Shape()
        expected = body.length + body.width * (1 + body.plane_slope ** 2) ** .5
        if not (len(edges(section)) == 3 and _length(section) == pytest.approx(expected, rel=1e-5)):         # the edge in two parts
            bad.append((i, len(edges(section)), _length(section), expected))
    assert bad == []


def test_the_solid_is_cut_along_that_line():
    bad = []
    for i in range(60):
        body = _Body(random.Random(f"0006 {i}"))
        solid, tool, (whole, above) = body.solid(), body.above_the_plane(), body.volumes()
        rest, common = cut(solid, tool), BRepAlgoAPI.BRepAlgoAPI_Common(solid, tool).Shape()
        if not (is_valid(rest) and is_valid(common) and volume(solid) == pytest.approx(whole, rel=1e-6)
                and volume(rest) == pytest.approx(whole - above, rel=1e-5) and volume(common) == pytest.approx(above, rel=1e-4)):
            bad.append((i, is_valid(rest), volume(rest), whole - above, is_valid(common), volume(common), above))
    assert bad == []


# (x, y) of 800 x 800 points in the unit square, for the volumes below
_X, _Y = np.meshgrid((np.arange(800) + .5) / 800, (np.arange(800) + .5) / 800, indexing="ij")


def _top(height, length: float, width: float) -> TopoDS.TopoDS_Face:
    """The face z = height(x, y) over length x width, x and y from 0 to 1; exact for a height of degree 2 in x and in y."""
    steps = np.array([0, .5, 1])
    to_poles = np.linalg.inv(np.stack([(1 - steps) ** 2, 2 * steps * (1 - steps), steps ** 2], axis=1))
    poles = to_poles @ np.array([[height(x, y) for y in steps] for x in steps]) @ to_poles.T
    array = NCollection.NCollection_Array2[gp.gp_Pnt](1, 3, 1, 3)
    for i in range(3):
        for j in range(3):
            array.SetValue(i + 1, j + 1, gp.gp_Pnt(length * i / 2, width * j / 2, float(poles[i, j])))
    return BRepBuilderAPI.BRepBuilderAPI_MakeFace(Geom.Geom_BezierSurface(array), 1e-7).Face()


def _cut_error(top, depth: float, tool, place, whole: float, removed: float) -> tuple | None:
    """Of the body from the face `top` down by `depth` minus the tool, both moved to `place`; None if it is right."""
    body = BRepPrimAPI.BRepPrimAPI_MakePrism(top, gp.gp_Vec(0, 0, -depth)).Shape()
    rest = cut(moved(body, place), moved(tool, place))
    if is_valid(rest) and volume(rest) == pytest.approx(whole - removed, abs=3e-5 * whole):
        return None
    return is_valid(rest), volume(rest), whole - removed


@pytest.mark.parametrize("bend", [0, 1], ids=["straight second line", "curved second line"])
@pytest.mark.parametrize("edge", ["x = 0", "x = 1", "y = 0", "y = 1"])
def test_a_plane_through_any_edge(edge, bend):
    """The top is a plane + the distance from the edge * h; the second line, h = 0, crosses the edge."""
    bad = []
    for i in range(20):
        rng = random.Random(f"0006 {edge} {bend} {i}")
        length, width, start = rng.uniform(30, 150), rng.uniform(30, 120), rng.uniform(.15, .85)
        steep, bow, lean = rng.choice((-1, 1)) * rng.uniform(6, 30), bend * rng.uniform(-.6, .6), bend * rng.uniform(-.5, .5)
        level, sx, sy = rng.uniform(40, 60), rng.uniform(-10, 10), rng.uniform(-10, 10)

        def above(x, y):
            off, along = {"x = 0": (x, y), "x = 1": (1 - x, y), "y = 0": (y, x), "y = 1": (1 - y, x)}[edge]
            return off * steep * ((along - start) * (1 + bow * (along - start)) + lean * off)

        top = _top(lambda x, y: level + sx * x + sy * y + above(x, y), length, width)
        axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, level), gp.gp_Dir(-sx / length, -sy / width, 1))
        corner = gp.gp_Pnt(0, 0, level).Translated(gp.gp_Vec(axes.XDirection()).Multiplied(-500).Added(gp.gp_Vec(axes.YDirection()).Multiplied(-500)))
        tool = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Ax2(corner, axes.Direction(), axes.XDirection()), 1000., 1000., 500.).Shape()
        removed = length * width * float(np.maximum(above(_X, _Y), 0).mean())
        error = _cut_error(top, 200, tool, random_rotation(rng), length * width * 200, removed)
        if error is not None:
            bad.append((i, *error))
    assert bad == []


def test_a_cylinder_through_an_edge():
    """The edge x = 0 is a line of the cylinder, and across it the top leaves the cylinder by a slope that varies along the edge."""
    bad = []
    for i in range(40):
        rng = random.Random(f"0006 cylinder {i}")
        length, width, start = rng.uniform(30, 150), rng.uniform(30, 120), rng.uniform(.15, .85)
        radius, lean, twist = rng.uniform(1.2, 3) * length, rng.uniform(-.25, .25), rng.choice((-1, 1)) * rng.uniform(.1, .4)
        x0, z0 = radius * math.sin(lean), 50 - radius * math.cos(lean)

        def height(x, y):
            return 50 + x * length * (math.tan(lean) + twist * (y - start))

        tool = BRepPrimAPI.BRepPrimAPI_MakeCylinder(gp.gp_Ax2(gp.gp_Pnt(x0, -50, z0), gp.gp_Dir(0, 1, 0)), radius, width + 100).Shape()
        half = np.sqrt(np.maximum(radius ** 2 - (_X * length - x0) ** 2, 0))
        upper, lower = np.minimum(height(_X, _Y), z0 + half), np.maximum(height(_X, _Y) - 3 * radius, z0 - half)
        removed = length * width * float(np.maximum(upper - lower, 0).mean())
        error = _cut_error(_top(height, length, width), 3 * radius, tool, random_rotation(rng), length * width * 3 * radius, removed)
        if error is not None:
            bad.append((i, *error))
    assert bad == []
