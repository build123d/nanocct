"""nanocct's OCCT patches 0001 to 0003 (build123d #1390): two pipes whose bases touch from inside are fused without losing one.

Where the seam of a pipe lies at the point where the bases touch, unpatched OCCT lost a pipe or a part of it, or failed. Which defect
shows depends on the seams, on the way the pipes are made, on the fuse and on the order. The pipes of the issue need 0001 where they are
lofted, and 0003 in a fuse that keeps its input; the random ones here need 0002. More random pipes: the tests of 0022 to 0025."""
import itertools

import pytest

from touching_pipes import TURNS, Pipe, fuse_errors, random_pipes_errors, shared_volume, sized_pipes_errors


@pytest.mark.parametrize("fuzzy", [0.0, 1e-6])
@pytest.mark.parametrize("made, as_build123d", [("swept", True), ("lofted", True), ("lofted", False)],
                         ids=["swept", "lofted", "lofted by parameter, input kept"])
def test_the_pipes_are_fused_with_their_seams_anywhere(made, as_build123d, fuzzy):
    """The pipes of the issue, both seams at every right angle, in both orders."""
    small, large = Pipe(-10, 10, -20, 40, as_build123d), Pipe(0, 20, 40, 40, as_build123d)
    expected = small.volume() + large.volume() - shared_volume(small, large)
    turns = list(itertools.product(TURNS, TURNS))
    assert fuse_errors(small, large, expected, made, fuzzy, turns, keeps_input=not as_build123d) == []


@pytest.mark.parametrize("number", [8, 87, 134])
def test_the_next_edge_of_a_wire_is_found_within_the_tolerance_of_its_vertex(number):
    """Patch 0002: random pipes, with 4 positions of the seams each, in both orders. Without it OCCT does not get round the wire of a split
    side face and takes it for a hole."""
    assert random_pipes_errors(number) == []


@pytest.mark.parametrize("inner, outer", [(7, 18), (8, 24), (9, 21), (10, 23), (11, 23), (12, 17), (12, 19), (13, 20), (14, 21), (14, 24), (15, 25)])
def test_the_pipes_of_the_issue_with_other_radii(inner, outer):
    """The seams as build123d makes them, both at the touching point, with and without a fuzzy value."""
    assert [error for fuzzy in (0.0, 1e-6) for error in sized_pipes_errors(inner, outer, [(180, 180)], fuzzy)] == []


@pytest.mark.parametrize("inner, outer, turns, fuzzy", [(9, 15, (180, 180), 0.0), (8, 19, (180, 180), 0.0), (13, 21, (180, 180), 0.0),
                                                        (9, 19, (0, 180), 1e-6), (14, 25, (0, 180), 0.0)])
def test_a_curve_whose_last_piece_is_left_out_still_reaches_its_vertex(inner, outer, turns, fuzzy):
    """Patch 0003: near the touching point the two curves of the loop cross each other by a few micrometres. The piece beyond the crossing
    lies outside the faces on one curve and inside on the other; left out of one alone, the loop is open there."""
    assert sized_pipes_errors(inner, outer, [turns], fuzzy) == []
