"""nanocct's OCCT patch 0022: two section lines may end in the same point, and a line walked from a seam does not fold back on itself.

The loop in which two touching pipes intersect begins and ends in the touching point. Unpatched OCCT took its last piece for a duplicate
of the first, the loop stayed open, and the fuse lost one of the pipes, or both, without a warning."""
import pytest

from touching_pipes import random_pipes_errors


@pytest.mark.parametrize("number", [40, 54, 56, 60, 78])
def test_no_piece_of_the_loop_is_dropped(number):
    """Random pipes whose loop is walked in several pieces, with 4 positions of the seams each, in both orders."""
    assert random_pipes_errors(number) == []
