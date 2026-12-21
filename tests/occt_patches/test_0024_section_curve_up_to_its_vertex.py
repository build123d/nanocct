"""nanocct's OCCT patch 0024: a section curve ends in the vertex it runs to, also where the faces are not tangent.

Unpatched OCCT gave the end of a curve the vertex next to it only where the faces are tangent, and only for one curve. The loop in which
two touching pipes intersect begins and ends beside the touching point: it got vertices of its own there, and the fuse lost a part."""
import pytest

from touching_pipes import random_pipes_errors


@pytest.mark.parametrize("number", [37, 39, 66])
def test_both_ends_of_the_loop_get_the_touching_point(number):
    """Random pipes with a seam at the touching point or opposite to it among their 4 positions, in both orders."""
    assert random_pipes_errors(number) == []
