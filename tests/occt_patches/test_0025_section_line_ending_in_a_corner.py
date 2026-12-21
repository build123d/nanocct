"""nanocct's OCCT patch 0025: a section line that ends in a corner of a surface, on its seam and on its boundary, keeps its end.

Unpatched OCCT computed such an end anew, by extending the last step of the line straight to the seam. Two swept pipes touch in a point on
the seam of one of them, and the loop in which they intersect began 0.0005 above that point. The fuse lost a part; with patch 0024 it is
right, but its vertex there gets a tolerance that covers the gap."""
import pytest

from touching_pipes import random_pipes_errors


@pytest.mark.parametrize("number", [136])
def test_the_loop_begins_in_the_touching_point(number):
    """Random pipes, with 4 positions of the seams, in both orders: a vertex tolerance of 0.0004 to 0.001 without the patch."""
    assert random_pipes_errors(number, tolerance=2e-4) == []
