"""nanocct's OCCT patches 0001 to 0004 (build123d #1390): two pipes whose bases touch from inside are fused without losing one.

Where the seam of a pipe lies at the point where the bases touch, unpatched OCCT lost a pipe or a part of it, or failed. Which defect
shows depends on the seams, on the way the pipes are made and on the order: 0001 and 0002 show with swept pipes, 0003 and 0004 with
lofted ones. With 0022 to 0024 the test passes without 0004 as well. The lofted pipes with their seams at 0 and 180 need 0022. Random
pipes: the tests of 0022 to 0024."""
import itertools

import pytest

from touching_pipes import TURNS, Pipe, fuse_errors, shared_volume


@pytest.fixture(scope="module")
def pipes_of_the_issue() -> tuple[Pipe, Pipe, float]:
    """(the small one, the large one, the exact volume of both together)."""
    small, large = Pipe(-10, 10, -20, 40), Pipe(0, 20, 40, 40)
    return small, large, small.volume() + large.volume() - shared_volume(small, large)


@pytest.mark.parametrize("fuzzy", [0.0, 1e-6])
@pytest.mark.parametrize("made", ["swept", "lofted"])
def test_the_pipes_are_fused_with_their_seams_anywhere(pipes_of_the_issue, made, fuzzy):
    """Both seams at every right angle, in both orders."""
    small, large, expected = pipes_of_the_issue
    assert fuse_errors(small, large, expected, made, fuzzy, list(itertools.product(TURNS, TURNS))) == []
