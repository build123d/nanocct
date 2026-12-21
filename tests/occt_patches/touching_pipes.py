"""Shared by the tests of nanocct's OCCT patches 0001 to 0003 and 0022 to 0026: two pipes whose bases touch from inside.

A small pipe starts inside the base of a large one, tangent to it, and both bend away. Their exact volumes, also of what they have in
common, are computed without OCCT."""
import math
import random

import numpy as np

from nanocct import (BRep, BRepAlgoAPI, BRepBuilderAPI, BRepOffsetAPI, GCPnts, GeomAdaptor, GeomAPI, NCollection, TopAbs, TopExp, TopoDS,
                     gp)
from patch_shapes import is_valid, precise_volume, shape_list, unified

TURNS = (0, 90, 180, 270)


class Pipe:
    """Round, from the point (x, 0, 0) upwards, then bending towards +x or -x (reach) by the end at the height `rise`. The sections of a
    lofted one are placed at equal lengths of its path, as build123d does, or at equal steps of the path's parameter."""

    def __init__(self, x: float, radius: float, reach: float, rise: float, by_length: bool = True) -> None:
        points = NCollection.NCollection_HArray1[gp.gp_Pnt](1, 2)
        points.SetValue(1, gp.gp_Pnt(x, 0, 0))
        points.SetValue(2, gp.gp_Pnt(x + reach, 0, rise))
        maker = GeomAPI.GeomAPI_Interpolate(points, False, 1e-7)
        maker.Load(gp.gp_Vec(0, 0, 1), gp.gp_Vec(math.copysign(1, reach), 0, 0), True)
        maker.Perform()
        self.curve, self.radius, self.by_length = maker.Curve(), radius, by_length

    def _circle(self, share: float, turn: float) -> TopoDS.TopoDS_Wire:
        """Square to the path after this share of it, its seam turned by `turn` degrees from +x."""
        path = GeomAdaptor.GeomAdaptor_Curve(self.curve)
        first, last = path.FirstParameter(), path.LastParameter()
        parameter = first + share * (last - first)
        if self.by_length and share > 0:
            length = GCPnts.GCPnts_AbscissaPoint.Length_s(path, first, last)
            parameter = GCPnts.GCPnts_AbscissaPoint(path, share * length, first).Parameter()
        point, tangent = gp.gp_Pnt(), gp.gp_Vec()
        self.curve.D1(parameter, point, tangent)
        side = gp.gp_Dir(gp.gp_Vec(0, 1, 0).Crossed(tangent))          # +x at the base
        axes = gp.gp_Ax2(point, gp.gp_Dir(tangent), side).Rotated(gp.gp_Ax1(point, gp.gp_Dir(tangent)), math.radians(turn))
        return BRepBuilderAPI.BRepBuilderAPI_MakeWire(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(gp.gp_Circ(axes, self.radius)).Edge()).Wire()

    def points(self, number: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
        """(points, first and second derivatives along the path, each as (x, z), and the step of the parameter)."""
        first, last = self.curve.FirstParameter(), self.curve.LastParameter()
        rows = []
        for t in np.linspace(first, last, number):
            p, d1, d2 = gp.gp_Pnt(), gp.gp_Vec(), gp.gp_Vec()
            self.curve.D2(float(t), p, d1, d2)
            rows.append((p.X(), p.Z(), d1.X(), d1.Z(), d2.X(), d2.Z()))
        table = np.array(rows)
        return table[:, :2], table[:, 2:4], table[:, 4:], (last - first) / (number - 1)

    def volume(self) -> float:
        """The section, which is square to the path, times the path's length."""
        speed = np.hypot(*self.points(2001)[1].T)
        return math.pi * self.radius ** 2 * float(speed.sum() - (speed[0] + speed[-1]) / 2) * self.points(2001)[3]

    def solid(self, made: str, turn: float) -> TopoDS.TopoDS_Shape:
        if made == "lofted":
            loft = BRepOffsetAPI.BRepOffsetAPI_ThruSections(True, False)
            for k in range(11):
                loft.AddWire(self._circle(k / 10, turn))
            loft.Build()
            return loft.Shape()
        path = BRepBuilderAPI.BRepBuilderAPI_MakeWire(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(self.curve).Edge()).Wire()
        sweep = BRepOffsetAPI.BRepOffsetAPI_MakePipeShell(path)
        sweep.SetMode(False)
        sweep.Add(self._circle(0, turn), False, False)
        sweep.Build()
        assert sweep.MakeSolid()
        return sweep.Shape()


def boolean(maker: BRepAlgoAPI.BRepAlgoAPI_BooleanOperation, first: TopoDS.TopoDS_Shape, second: TopoDS.TopoDS_Shape, fuzzy: float,
            keeps_input: bool = False) -> TopoDS.TopoDS_Shape:
    """As build123d calls it, which lets OCCT use the operands' own vertices; its + on a Part has a fuzzy value."""
    maker.SetArguments(shape_list(first))
    maker.SetTools(shape_list(second))
    maker.SetNonDestructive(keeps_input)
    if fuzzy > 0:
        maker.SetFuzzyValue(fuzzy)
    maker.Build()
    return maker.Shape()


def shared_volume(small: Pipe, large: Pipe, number: int = 241) -> float:
    """What the pipes have in common, without OCCT: the part of the small one within the large one's radius of the large one's path. An
    integral over `number` sections of the small pipe, along its path; a point off the path towards the inside of its bend counts less."""
    path, d1, d2, step = small.points(number)
    other = large.points(3001)[0][::3]
    speed = np.hypot(*d1.T)
    across = np.stack([d1[:, 1], -d1[:, 0]], axis=1) / speed[:, None]
    bend = (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / speed ** 3
    nodes, weights = np.polynomial.legendre.leggauss(40)
    distance, angle = np.meshgrid(small.radius * (nodes + 1) / 2, (np.arange(96) + .5) / 96 * 2 * math.pi, indexing="ij")
    area = np.repeat((weights * small.radius / 2)[:, None], 96, axis=1) * distance * 2 * math.pi / 96
    u, v = distance * np.cos(angle), distance * np.sin(angle)
    total = 0.0
    for i in range(number):
        points = path[i] + u[..., None] * across[i]
        squared = np.full(u.shape, np.inf)
        for part in np.array_split(other, 12):
            squared = np.minimum(squared, ((points[..., None, :] - part) ** 2).sum(-1).min(-1))
        inside = squared + v * v < large.radius ** 2
        total += (1 if 0 < i < number - 1 else .5) * step * speed[i] * float((area * inside * (1 + bend[i] * u)).sum())
    return total


def vertex_tolerance(shape: TopoDS.TopoDS_Shape) -> float:
    """0 for an empty result."""
    vertices = TopExp.TopExp_Explorer(shape, TopAbs.TopAbs_VERTEX)
    return max((BRep.BRep_Tool.Tolerance_s(TopoDS.Vertex(vertex)) for vertex in vertices), default=0.0)


def fuse_errors(small: Pipe, large: Pipe, expected: float, made: str, fuzzy: float, turns: list[tuple[float, float]],
                tolerance: float = math.inf, keeps_input: bool = False) -> list[tuple]:
    """Fuses the pipes in both orders with their seams turned as in `turns`; returns (turns, order, valid, volume, vertex tolerance) of the
    wrong ones and of those with a larger vertex tolerance. The volume is measured with OCCT's adaptive integration: its default one is up
    to 1 per cent off on these faces; a loft itself is up to 0.03 per cent off the ideal pipe. Checked after merging, as build123d does:
    OCCT's check refuses the bottom face before, where the small circle touches the large one from inside."""
    wrong = []
    for turn_small, turn_large in turns:
        for order in ("small + large", "large + small"):
            # new pipes for each fuse: it may raise the tolerances of its operands
            first, second = small.solid(made, turn_small), large.solid(made, turn_large)
            if order == "large + small":
                first, second = second, first
            result = boolean(BRepAlgoAPI.BRepAlgoAPI_Fuse(), first, second, fuzzy, keeps_input)
            reached = vertex_tolerance(result)
            result = unified(result)
            valid, measured = is_valid(result), precise_volume(result)
            if not valid or abs(measured / expected - 1) > 5e-4 or reached > tolerance:
                wrong.append((turn_small, turn_large, order, valid, measured, reached))
    return wrong


def random_pipes(number: int) -> tuple[Pipe, Pipe, str, float, list[tuple[float, float]]]:
    """(the small one, the large one, how they are made, fuzzy value, turns of their seams); the same ones for the same number."""
    rng = random.Random(f"wide {number}")
    made = ("swept", "lofted")[number % 2]
    outer = rng.uniform(15, 25)
    inner, rise = outer * rng.uniform(.3, .7), rng.uniform(35, 55)
    small = Pipe(-(outer - inner), inner, -rng.uniform(1.8, 2.5) * inner, rise)
    large = Pipe(0, outer, rng.uniform(1.8, 2.5) * outer, rise)
    fuzzy = rng.choice((0.0, 1e-6))
    # 180 and 180: the seams of build123d's circles that are not turned, both where the pipes touch
    turns = [(180, 180), (0, 0), (0, 180), (rng.choice(TURNS), rng.choice(TURNS)), (rng.uniform(0, 360), rng.uniform(0, 360))]
    return small, large, made, fuzzy, turns


def sized_pipes_errors(inner: float, outer: float, turns: list[tuple[float, float]], fuzzy: float,
                       others: tuple[float, float, float] = (20, 40, 40)) -> list[tuple]:
    """fuse_errors() of lofted pipes as in build123d #1390 with these radii; `others` are the reaches of the two and their rise."""
    reach_small, reach_large, rise = others
    small, large = Pipe(-(outer - inner), inner, -reach_small, rise), Pipe(0, outer, reach_large, rise)
    expected = small.volume() + large.volume() - shared_volume(small, large, 61)
    return fuse_errors(small, large, expected, "lofted", fuzzy, turns)


def random_pipes_errors(number: int, tolerance: float = math.inf) -> list[tuple]:
    """fuse_errors() of random_pipes()."""
    small, large, made, fuzzy, turns = random_pipes(number)
    expected = small.volume() + large.volume() - shared_volume(small, large, 121)
    return fuse_errors(small, large, expected, made, fuzzy, turns, tolerance)


def cut_and_common_errors(number: int) -> list[tuple]:
    """Cuts random_pipes() from each other and takes what they have in common; returns (turns, operation, volume, exact volume) of the wrong
    ones. Only the volume is checked: in the large pipe minus the small one the bottom face is left with a circle that touches its rim from
    inside, and OCCT's check refuses such a face."""
    small, large, made, fuzzy, turns = random_pipes(number)
    shared = shared_volume(small, large, 121)
    both = small.volume() + large.volume()
    wrong = []
    for turn_small, turn_large in turns:
        for name, maker, swapped, expected in (("common", BRepAlgoAPI.BRepAlgoAPI_Common, False, shared),
                                               ("common, swapped", BRepAlgoAPI.BRepAlgoAPI_Common, True, shared),
                                               ("small - large", BRepAlgoAPI.BRepAlgoAPI_Cut, False, small.volume() - shared),
                                               ("large - small", BRepAlgoAPI.BRepAlgoAPI_Cut, True, large.volume() - shared)):
            first, second = small.solid(made, turn_small), large.solid(made, turn_large)
            if swapped:
                first, second = second, first
            measured = precise_volume(boolean(maker(), first, second, fuzzy))
            if abs(measured - expected) > 5e-4 * both:
                wrong.append((turn_small, turn_large, name, measured, expected))
    return wrong
