"""nanocct's OCCT patch 0021: a thick solid (join by arc) whose walls leave nothing of the offset of a chamfer is right every time.

Unpatched OCCT makes a face of the vanished offset, bounded by a wire that turns back on its seam, and keeps it or not depending on
the order of a map keyed by addresses. So every body is built several times, among other shapes that stay alive: each time its
faces lie elsewhere in memory. The volumes are exact: the cavity is the body cut by its own sides moved inwards."""
import math
import random

import pytest

from nanocct import BRepBuilderAPI, BRepFilletAPI, BRepOffset, BRepOffsetAPI, BRepPrimAPI, GeomAbs, TopoDS, gp
from patch_shapes import clipped, edges, faces, height, is_valid, revolved_volume, shape_list, volume

HEIGHT = 30.0
RADIUS = 20.0                                                          # at the top


class _Body:
    """A cylinder or a truncated cone with its top rim, or both rims, chamfered."""

    def __init__(self, rng: random.Random, both_rims: bool, tapered: bool, closed: bool) -> None:
        self.bottom = RADIUS + rng.uniform(-6, 8) if tapered else RADIUS
        self.on_plane, self.on_side = rng.uniform(1, 7), rng.uniform(1, 7)          # the top chamfer; the bottom one the other way round
        self.wall, self.both_rims, self.closed = rng.uniform(1, 11), both_rims, closed

    def solid(self) -> TopoDS.TopoDS_Shape:
        if self.bottom == RADIUS:
            shape = BRepPrimAPI.BRepPrimAPI_MakeCylinder(RADIUS, HEIGHT).Shape()
        else:
            shape = BRepPrimAPI.BRepPrimAPI_MakeCone(self.bottom, RADIUS, HEIGHT).Shape()
        by_height = sorted(faces(shape), key=height)
        maker = BRepFilletAPI.BRepFilletAPI_MakeChamfer(shape)
        maker.Add(self.on_plane, self.on_side, edges(by_height[-1])[0], by_height[-1])
        if self.both_rims:
            maker.Add(self.on_side, self.on_plane, edges(by_height[0])[0], by_height[0])
        return maker.Shape()

    def profile(self) -> list[tuple[float, float]]:
        length = math.hypot(HEIGHT, RADIUS - self.bottom)
        dr, dz = (RADIUS - self.bottom) / length, HEIGHT / length      # along the side, upwards
        top = [(RADIUS - self.on_side * dr, HEIGHT - self.on_side * dz), (RADIUS - self.on_plane, HEIGHT), (0, HEIGHT)]
        if not self.both_rims:
            return [(0, 0), (self.bottom, 0), *top]
        return [(0, 0), (self.bottom - self.on_side, 0), (self.bottom + self.on_plane * dr, self.on_plane * dz), *top]

    def cavity(self) -> list[tuple[float, float]]:
        """The profile with each side moved inwards by the wall; the open bottom stays."""
        profile = self.profile()
        result: list[tuple[float, float]] = [(0, -9 if self.closed else 0), (99, -9 if self.closed else 0), (99, 99), (0, 99)]
        for (r0, z0), (r1, z1) in list(zip(profile, profile[1:]))[0 if self.closed else 1:]:
            length = math.hypot(r1 - r0, z1 - z0)
            a, b = (z1 - z0) / length, -(r1 - r0) / length
            result = clipped(result, a, b, a * r0 + b * z0 - self.wall)
        return result

    def has_opening(self) -> bool:
        """Whether the cavity reaches the open bottom. Where the walls are too thick for that, OCCT's result is wrong, patched or not."""
        return self.closed or max((r for r, z in self.cavity() if z == 0), default=0.0) > 0

    def volume(self) -> float:
        """Closed: OCCT returns the offset body itself."""
        return revolved_volume(self.cavity()) if self.closed else revolved_volume(self.profile()) - revolved_volume(self.cavity())


SETS = dict(one_rim=(False, False, False), one_rim_tapered=(False, True, False), two_rims_open=(True, False, False),
            two_rims_closed=(True, False, True), two_rims_tapered_closed=(True, True, True))


@pytest.mark.parametrize("both_rims, tapered, closed", SETS.values(), ids=SETS)
def test_a_chamfered_body_is_hollowed_right_in_every_build(both_rims, tapered, closed):
    bad, alive = [], []
    for i in range(90):
        rng = random.Random(f"0021 {both_rims} {tapered} {closed} {i}")
        body = _Body(rng, both_rims, tapered, closed)
        if not body.has_opening():
            continue
        for build in range(4):
            alive.append([BRepBuilderAPI.BRepBuilderAPI_MakeFace(gp.gp_Pln(), 0., 1., 0., 1.).Face() for _ in range(rng.randrange(60))])
            solid = body.solid()
            opening = shape_list() if closed else shape_list(min(faces(solid), key=height))
            maker = BRepOffsetAPI.BRepOffsetAPI_MakeThickSolid()
            maker.MakeThickSolidByJoin(solid, opening, -body.wall, 1e-4, BRepOffset.BRepOffset_Skin, True, False, GeomAbs.GeomAbs_Arc, True)
            alive.append((solid, maker))
            if not maker.IsDone():
                bad.append((i, build, "not done"))
            elif not (is_valid(maker.Shape()) and volume(maker.Shape()) == pytest.approx(body.volume(), rel=1e-5)):
                bad.append((i, build, is_valid(maker.Shape()), volume(maker.Shape()), body.volume()))
    assert bad == []
