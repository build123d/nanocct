"""nanocct's OCCT patch 0018: a thick solid with the join by intersection does not crash where the offset of a chamfer vanishes.

A box of 40 x 40 x 30 with one to four of its top edges cut off, hollowed with the bottom open. Unpatched OCCT looks edges up through
a null pointer in some of them and ends the process; patched it reports "not done", and never returns the box as it was, not
hollowed. All cases run in one process of their own, which prints a line per case: a crash shows as the lines that are missing."""
import itertools
import json
import math
import random
import subprocess
import sys

import numpy as np
import pytest

from nanocct import BRepAlgoAPI, BRepOffset, BRepOffsetAPI, BRepPrimAPI, GeomAbs, TopAbs, TopExp, TopoDS, gp
from patch_shapes import is_valid, lowest_face, shape_list, volume

SIZE = (40.0, 40.0, 30.0)
HalfSpace = tuple[tuple[float, float, float], float]                   # (n, d): the points p with n * p <= d


def _case(number: int) -> tuple[list[HalfSpace], float]:
    """(the half-spaces that cut the top edges off, the wall)."""
    rng = random.Random(f"0018 {number}")
    cuts = []
    for axis, side in rng.sample([(0, 1), (0, -1), (1, 1), (1, -1)], rng.choice((1, 2, 3, 4, 4))):
        on_top, on_side = rng.choice(((3., 3.), (rng.uniform(1.5, 6), rng.uniform(1.5, 6))))
        normal, point = [0.0, 0.0, on_top], [0.0, 0.0, SIZE[2]]
        normal[axis], point[axis] = side * on_side, SIZE[axis] - on_top if side > 0 else on_top
        length = math.hypot(on_top, on_side)
        unit = (normal[0] / length, normal[1] / length, normal[2] / length)
        cuts.append((unit, sum(a * b for a, b in zip(unit, point))))
    return cuts, rng.uniform(2, 9)


def _polyhedron_volume(half_spaces: list[HalfSpace]) -> float:
    """The exact volume of the convex body the half-spaces enclose, from its corners: a sum of pyramids over its faces."""
    normals, limits = np.array([n for n, _ in half_spaces]), np.array([d for _, d in half_spaces])
    corners = []
    for triple in itertools.combinations(range(len(half_spaces)), 3):
        matrix = normals[list(triple)]
        if abs(np.linalg.det(matrix)) > 1e-9:
            corner = np.linalg.solve(matrix, limits[list(triple)])
            if np.all(normals @ corner <= limits + 1e-9):
                corners.append(corner)
    if len(corners) == 0:
        return 0.0
    points = np.unique(np.round(np.array(corners), 9), axis=0)
    centre, total = points.mean(axis=0), 0.0
    for normal, limit in zip(normals, limits):
        face = points[np.abs(points @ normal - limit) < 1e-7]
        if len(face) < 3:
            continue
        middle, u = face.mean(axis=0), np.cross(normal, (1, 0, 0) if abs(normal[0]) < .9 else (0, 1, 0))
        u /= np.linalg.norm(u)
        angles = np.arctan2((face - middle) @ np.cross(normal, u), (face - middle) @ u)
        ring = face[np.argsort(angles)]
        area = np.linalg.norm(np.cross(ring - middle, np.roll(ring, -1, axis=0) - middle).sum(axis=0)) / 2
        total += area * (limit - normal @ centre) / 3
    return float(total)


def _exact_volume(cuts: list[HalfSpace], wall: float) -> float:
    box = [((1, 0, 0), SIZE[0]), ((-1, 0, 0), 0), ((0, 1, 0), SIZE[1]), ((0, -1, 0), 0), ((0, 0, 1), SIZE[2])]
    bottom = ((0, 0, -1), 0)
    cavity = [(n, d - wall) for n, d in box + cuts]
    return _polyhedron_volume([*box, bottom, *cuts]) - _polyhedron_volume([*cavity, bottom])


def _solid(cuts: list[HalfSpace]) -> TopoDS.TopoDS_Shape:
    solid = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(0, 0, 0), *SIZE).Shape()
    for normal, limit in cuts:
        plane = gp.gp_Ax2(gp.gp_Pnt(*(limit * x for x in normal)), gp.gp_Dir(*normal))
        x, y = gp.gp_Vec(plane.XDirection()), gp.gp_Vec(plane.YDirection())
        corner = plane.Location().Translated(x.Multiplied(-200).Added(y.Multiplied(-200)))
        away = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Ax2(corner, gp.gp_Dir(*normal), plane.XDirection()), 400., 400., 200.).Shape()
        solid = BRepAlgoAPI.BRepAlgoAPI_Cut(solid, away).Shape()
    return next(iter(TopExp.TopExp_Explorer(solid, TopAbs.TopAbs_SOLID)))


def _run(numbers: list[int]) -> None:
    """In the process of its own: one JSON line per case, [number, null] for "not done", else [number, [valid, volume]]."""
    for number in numbers:
        cuts, wall = _case(number)
        solid = _solid(cuts)
        maker = BRepOffsetAPI.BRepOffsetAPI_MakeThickSolid()
        maker.MakeThickSolidByJoin(solid, shape_list(lowest_face(solid)), -wall, 1e-4, BRepOffset.BRepOffset_Skin, True, False,
                                   GeomAbs.GeomAbs_Intersection, True)
        result = [is_valid(maker.Shape()), volume(maker.Shape())] if maker.IsDone() else None
        print(json.dumps([number, result]), flush=True)


@pytest.mark.skipif(sys.platform == "emscripten", reason="Pyodide Wasm cannot spawn child processes")
def test_a_chamfered_box_is_hollowed_right_or_reported_not_done():
    numbers = list(range(240))
    run = subprocess.run([sys.executable, __file__, *map(str, numbers)], capture_output=True, text=True, check=False)
    results = dict(json.loads(line) for line in run.stdout.splitlines())
    assert run.returncode == 0, f"crashed in case {numbers[len(results)]}: {_case(numbers[len(results)])}\n{run.stderr[-500:]}"
    wrong = [(n, r, _exact_volume(*_case(n))) for n, r in results.items()
             if r is not None and not (r[0] and r[1] == pytest.approx(_exact_volume(*_case(n)), rel=1e-6))]
    assert wrong == []
    assert sum(r is not None for r in results.values()) > .7 * len(numbers)            # most of them are built


if __name__ == "__main__":
    _run([int(n) for n in sys.argv[1:]])
