"""nanocct's OCCT patch 0023: a section line that stops one step before the boundary of a surface is led to it.

Unpatched OCCT did so only over 0.001. Where two pipes touch, lines ended 0.0023 before the boundary, and the fuse lost the small pipe
without a warning. With patch 0024 the fuse is right, but its vertex there gets a tolerance that covers the gap."""
import pytest

from touching_pipes import random_pipes_errors


@pytest.mark.parametrize("number", [4, 14, 42, 84, 102])
def test_the_loop_reaches_the_touching_point(number):
    """Random pipes, with 4 positions of the seams each, in both orders: a vertex tolerance of 0.002 to 0.003 without the patch."""
    assert random_pipes_errors(number, tolerance=5e-4) == []
