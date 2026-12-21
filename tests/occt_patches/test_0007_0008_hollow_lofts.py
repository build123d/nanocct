"""nanocct's OCCT patches 0007 and 0008 (build123d #1351): a loft between a rounded rectangle and its offset can be hollowed.

The corners of such a loft are cones. 0008: the edges of the offset faces keep the period of the original face's; 0007: a curve on a
cone that reaches the seam is mapped into one turn. Without them the thick solid fails, is invalid or falls short, depending on how
the loft is turned. The volumes are exact: all walls lean by one angle, so every level section of the cavity is the outer one,
moved inwards by one distance."""
import math
import random

import pytest

from patch_shapes import faces, height, hollowed, is_valid, lofted, rounded_polygon, volume


class _Loft:
    """From z = 0 up to `rise` a rounded rectangle grows by `growth` on every side."""

    def __init__(self, rng: random.Random, turn: float) -> None:
        self.x, self.y, self.radius = rng.uniform(40, 70), rng.uniform(25, 38), rng.uniform(4, 11)
        self.growth, self.rise, self.turn = rng.uniform(.5, 2), rng.uniform(20, 50), turn
        self.wall = rng.uniform(.4, .8) * min(self.radius, 3)

    def _section(self, z: float):
        d = self.growth * z / self.rise
        a, b = self.x / 2 + d, self.y / 2 + d
        c, s = math.cos(self.turn), math.sin(self.turn)
        return rounded_polygon([(x * c - y * s, x * s + y * c) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))], self.radius + d, z)

    def solid(self):
        return lofted(self._section(0), self._section(self.rise))

    def _area(self, z: float, inwards: float) -> float:
        d = self.growth * z / self.rise - inwards
        return (self.x + 2 * d) * (self.y + 2 * d) - (4 - math.pi) * (self.radius + d) ** 2

    def volume(self, inwards: float, low: float, high: float) -> float:
        """Between two heights; the area is quadratic in z, so Simpson's rule is exact."""
        return (high - low) * (self._area(low, inwards) + 4 * self._area((low + high) / 2, inwards) + self._area(high, inwards)) / 6

    def hollow_volume(self, bottom_open: bool, top_open: bool) -> float:
        inwards = self.wall * math.hypot(1, self.growth / self.rise)  # the wall is measured square to the side
        low, high = 0 if bottom_open else self.wall, self.rise if top_open else self.rise - self.wall
        return self.volume(0, 0, self.rise) - self.volume(inwards, low, high)


@pytest.mark.parametrize("bottom_open, top_open", [(True, True), (False, True), (True, False)], ids=["both ends", "top", "bottom"])
def test_the_loft_is_hollowed_however_it_is_turned(bottom_open, top_open):
    bad = []
    for i in range(48):
        rng = random.Random(f"0007 {bottom_open} {top_open} {i}")
        loft = _Loft(rng, math.radians(15 * i) if i < 24 else rng.uniform(0, 2 * math.pi))       # right round, then anywhere
        solid = loft.solid()
        ends = sorted(faces(solid), key=height)
        result = hollowed(solid, [face for face, is_open in ((ends[0], bottom_open), (ends[-1], top_open)) if is_open], loft.wall)
        expected = loft.hollow_volume(bottom_open, top_open)
        if result is None:
            bad.append((i, "not done"))
        elif not (is_valid(result) and volume(result) == pytest.approx(expected, rel=1e-5)):
            bad.append((i, is_valid(result), volume(result), expected))
    assert bad == []
