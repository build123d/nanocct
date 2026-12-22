"""nanocct's OCCT patches 0001 to 0003 and 0022 to 0026 together: touching pipes of any size, anywhere and turned in any way.

The other tests of these patches fuse pipes a few centimetres large whose bases lie in the plane z = 0. Here they are 0.01 to 100 times as
large, turned and moved at random. A few fuses in a thousand still lose a part, and which ones depends on the last digits of the pipes and
so on the platform: some may fail. Unpatched OCCT gets about a quarter of them wrong."""
import random

import pytest

from nanocct import BRepAlgoAPI, gp
from patch_shapes import is_valid, moved, random_rotation, translation, unified
from touching_pipes import Pipe, boolean, precise_volume, shared_volume

SCALES = (0.01, 0.1, 1, 10, 100)


def _placed(rng: random.Random, scale: float) -> gp.gp_Trsf:
    place = translation(*(rng.uniform(-50, 50) * scale for _ in range(3)))
    place.Multiply(random_rotation(rng))
    return place


def _is_right(first, second, fuzzy: float, expected: float) -> bool:
    try:
        fused = boolean(BRepAlgoAPI.BRepAlgoAPI_Fuse(), first, second, fuzzy)
        if fused.IsNull():
            return False
        fused = unified(fused)
        return is_valid(fused) and abs(precise_volume(fused) / expected - 1) < 5e-4
    except RuntimeError:                                               # OCCT's exceptions
        return False


@pytest.mark.parametrize("made", ["lofted", "swept"])
def test_pipes_of_any_size_and_place(made):
    wrong = []
    for number in range(4):
        rng = random.Random(f"placed {made} {number}")
        outer = rng.uniform(12, 25)
        inner, rise = outer * rng.uniform(.3, .7), rng.uniform(35, 50)
        reach_small, reach_large = rng.uniform(1.8, 2.5) * inner, rng.uniform(1.8, 2.5) * outer
        volume = None                                                  # of the pipes as they are, computed without OCCT
        for scale in SCALES:
            small = Pipe(-(outer - inner) * scale, inner * scale, -reach_small * scale, rise * scale)
            large = Pipe(0, outer * scale, reach_large * scale, rise * scale)
            if volume is None:
                volume = (small.volume() + large.volume() - shared_volume(small, large, 61)) / scale ** 3
            place, fuzzy = _placed(rng, scale), rng.choice((0.0, 1e-6))
            for swapped in (False, True):
                pipes = [moved(pipe.solid(made, 180), place) for pipe in (small, large)]   # both seams in the touching point
                if swapped:
                    pipes.reverse()
                if not _is_right(*pipes, fuzzy, volume * scale ** 3):
                    wrong.append((number, scale, swapped, fuzzy))
    assert len(wrong) <= 3, wrong                                      # of 40
