"""nanocct's OCCT patch 0009 (build123d #1469, #545): a loft between two polygons whose corners are rounded differently can be hollowed.

Its corners are B-spline surfaces and its sides are B-splines too, but flat: OCCT offsets them as planes. Unpatched, an edge between a
side and a corner was lengthened up to the open end without the curve that belongs to the corner: an invalid solid. The reference is
the same thick solid without taking flat surfaces for planes, which never goes that way. It is approximated too: its edges have
tolerances up to 0.003, so that the volumes agree to some 1e-5 of their value, not better."""
import math
import random

import pytest

from patch_shapes import faces, height, hollowed, is_valid, lofted, rounded_polygon, volume


def _polygon(number: int, size: float, turn: float) -> list[tuple[float, float]]:
    return [(size * math.cos(turn + 2 * math.pi * k / number), size * math.sin(turn + 2 * math.pi * k / number)) for k in range(number)]


@pytest.mark.parametrize("ends_open", ["both", "one"])
@pytest.mark.parametrize("sides", [3, 4, 5, 6])
def test_the_loft_between_rounded_polygons_is_hollowed(sides, ends_open):
    bad = []
    for i in range(8):
        rng = random.Random(f"0009 {sides} {ends_open} {i}")
        turn, size, radius = rng.uniform(0, 2 * math.pi), rng.uniform(18, 25), rng.uniform(3, 5)
        solid = lofted(rounded_polygon(_polygon(sides, size, turn), radius, 0),
                       rounded_polygon(_polygon(sides, size * rng.uniform(.6, .9), turn), radius * rng.uniform(.55, .9), rng.uniform(10, 35)))
        by_height = sorted(faces(solid), key=height)
        openings = [by_height[0], by_height[-1]] if ends_open == "both" else [rng.choice((by_height[0], by_height[-1]))]
        wall = rng.uniform(.3, .6) * radius * .55
        result, reference = hollowed(solid, openings, wall), hollowed(solid, openings, wall, linearize=False)
        assert reference is not None and is_valid(reference), (i, "the reference")
        if result is None:
            bad.append((i, "not done"))
        elif not (is_valid(result) and volume(result) == pytest.approx(volume(reference), rel=1e-4) and len(faces(result)) == len(faces(reference))):
            bad.append((i, is_valid(result), volume(result), volume(reference)))
    assert bad == []
