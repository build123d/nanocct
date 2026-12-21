"""nanocct's OCCT patch 0024: a section curve ends in the vertex it runs to, also where the faces are not tangent.

Unpatched OCCT gave the end of a curve the vertex next to it only where the faces are tangent, only over 4.5e-4, and only for one curve
and for a new vertex. The loop in which two touching pipes intersect begins and ends beside the touching point: it got vertices of its own
there, and the fuse lost a part."""
import pytest

from touching_pipes import Pipe, fuse_errors, random_pipes_errors, shared_volume


@pytest.mark.parametrize("number", [3, 11, 23])
def test_both_ends_of_the_loop_get_the_touching_point(number):
    """Random lofted pipes, with 4 positions of the seams each, in both orders."""
    assert random_pipes_errors(number) == []


def test_the_ends_get_a_vertex_taken_off_the_curve_before():
    """The pipes of build123d #1390, lofted, with a fuzzy value: the vertex of the touching point has a tolerance of 0.0011, and OCCT takes
    it off the loop, whose ends lie as far beside it."""
    small, large = Pipe(-10, 10, -20, 40), Pipe(0, 20, 40, 40)
    expected = small.volume() + large.volume() - shared_volume(small, large)
    assert fuse_errors(small, large, expected, "lofted", 1e-6, [(180, 90), (180, 270)]) == []
