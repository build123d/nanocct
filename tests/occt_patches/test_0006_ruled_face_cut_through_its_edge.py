"""nanocct's OCCT patch 0006 (build123d #1464): a plane through an edge of a ruled face still cuts it along the second line.

The top of the body is the surface z = bilinear in x and y whose edge at y = 0 is level. A plane through that edge meets it in the edge
and in one more line across it. Unpatched OCCT took the place where the two lines meet for a tangent zone and lost the second line:
the cut did nothing. All numbers are exact: over the body, surface and plane differ by y * (slope(x) - the plane's slope)."""
import random

import pytest

from nanocct import (BRepAdaptor, BRepAlgoAPI, BRepBuilderAPI, BRepFill, BRepOffsetAPI, BRepPrimAPI, GCPnts, TopoDS, gp)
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
