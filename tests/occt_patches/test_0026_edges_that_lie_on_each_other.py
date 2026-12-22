"""nanocct's OCCT patch 0026: two edges are taken for one where they lie on each other over the whole of both, and only there.

OCCT joins pieces of edges between the same vertices. The loop in which two touching pipes intersect was joined with the base circle, which
runs along it for a thousandth of a millimetre, and a vertex got a tolerance of 40; the lowest pieces of the two seams, which do lie on each
other, were not joined, and the solid stayed open."""
import random

import pytest

from nanocct import BRepAlgoAPI
from touching_pipes import Pipe, boolean, precise_volume, shared_volume, sized_pipes_errors


@pytest.mark.parametrize("inner, outer, turns", [(7, 16, (180, 180)), (9, 17, (180, 0)), (10, 16, (180, 0))])
def test_a_loop_is_not_joined_with_the_circle_it_touches(inner, outer, turns):
    assert sized_pipes_errors(inner, outer, [turns], 0.0) == []


@pytest.mark.parametrize("inner, outer, turns, fuzzy", [(12, 21, (180, 180), 0.0), (11, 17, (180, 180), 1e-6), (11, 16, (0, 180), 1e-6),
                                                        (13, 23, (0, 180), 1e-6)])
def test_the_lowest_pieces_of_the_seams_are_one_edge(inner, outer, turns, fuzzy):
    assert sized_pipes_errors(inner, outer, [turns], fuzzy) == []


@pytest.mark.parametrize("inner, outer, others, fuzzy", [(12, 26, (20, 40, 40), 1e-6), (9.6, 21.8, (23.4, 32.3, 40.3), 0.0)])
def test_a_piece_at_the_end_of_a_closed_edge_stays_at_that_end(inner, outer, others, fuzzy):
    """The tiny piece of a base circle before its vertex became the whole circle without that piece."""
    assert sized_pipes_errors(inner, outer, [(180, 180)], fuzzy, others) == []


def test_the_distance_to_an_edge_counts_its_ends():
    assert sized_pipes_errors(14, 23, [(0, 0)], 0.0) == []


def test_the_vertices_of_a_joined_edge_are_known():
    """Unpatched OCCT ends the process here: it read a vertex with the number -1."""
    small, large = Pipe(-24.1, 12.9, -28, 107.8), Pipe(0, 37, 87.2, 107.8)
    fused = boolean(BRepAlgoAPI.BRepAlgoAPI_Fuse(), small.solid("lofted", 1.1010258700413678), large.solid("lofted", 31.291341038295883), 0.0)
    assert precise_volume(fused) == pytest.approx(small.volume() + large.volume() - shared_volume(small, large), rel=1e-4)


def test_the_lowest_pieces_of_the_seams_are_one_edge_whichever_the_section_curve_took():
    """A section curve that runs along both pieces is replaced by one of them; which one a side face then takes on either side of its seam
    depends on the last digits of the pipes. Changed by less than 1e-8, about a third of these fuses lost a pipe."""
    random_source = random.Random("patch 0026")
    wrong = []
    for _ in range(8):
        inner, outer = 12 + random_source.uniform(-1e-8, 1e-8), 19 + random_source.uniform(-1e-8, 1e-8)
        for fuzzy in (0.0, 1e-6):
            wrong += sized_pipes_errors(inner, outer, [(180, 180)], fuzzy)
    assert wrong == []
