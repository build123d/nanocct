"""nanocct's OCCT patch 0023: a section line that stops one step before the boundary of a surface is led to it.

Unpatched OCCT did so only over 0.001. Where two pipes touch, lines ended 0.0023 before the boundary, and the fuse lost the small pipe
without a warning. With patch 0024 the fuse is right, but its vertex there gets a tolerance that covers the gap."""
import pytest

from touching_pipes import random_pipes_errors, sized_pipes_errors


@pytest.mark.parametrize("number", [4, 14, 42, 84, 102])
def test_the_loop_reaches_the_touching_point(number):
    """Random pipes, with 4 positions of the seams each, in both orders: a vertex tolerance of 0.002 to 0.003 without the patch."""
    assert random_pipes_errors(number, tolerance=5e-4) == []


@pytest.mark.parametrize("inner, outer, others", [(11, 16, (20, 40, 40)), (12, 16, (20, 40, 40)), (11.5, 23.6, (23, 46.6, 40.3)),
                                                  (11.8, 22.1, (24.3, 49.7, 36.2))])
def test_a_line_that_ends_on_a_seam_is_not_led_on_along_it(inner, outer, others):
    """The loop crosses the seams up to 0.1 above the touching point. Its lines were led down along the seam to that point, got a corner
    there, and the curve laid through them missed the vertex at the crossing."""
    assert [error for fuzzy in (0.0, 1e-6) for error in sized_pipes_errors(inner, outer, [(180, 180)], fuzzy, others)] == []
