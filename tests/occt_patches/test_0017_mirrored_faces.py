"""nanocct's OCCT patch 0017 (build123d #902): a face merges with its mirror image.

ShapeUpgrade_UnifySameDomain maps the pcurves of the mirror image onto the face's own surface. Unpatched OCCT turned them by an angle
without its sign and could leave them a period away, took a shared edge for a seam, or could not close the wire of a full
revolution: an invalid solid, with twice the volume in the case of the issue."""
import math
import random
from typing import Callable

import pytest

from nanocct import BRepPrimAPI, TopoDS, gp
from patch_shapes import arc, cut, fused, line, merge_errors, moved, planar_face, revolved, revolved_volume, rotation

KINDS = ("cylinders", "cones", "spheres", "torus")
Z = (0, 0, 0), (0, 0, 1)


class _Ring:
    """A piece of a ring round the Z axis, from the angle `start` over `span`, with its exact volume."""

    def __init__(self, kind: str, rng: random.Random, start: float, span: float) -> None:
        inner, wall, height = rng.uniform(8, 20), rng.uniform(2, 6), rng.uniform(8, 25)
        self.start, self.span = start, span
        if kind in ("cylinders", "cones"):
            lean_out, lean_in = (.5 * height, .3 * height) if kind == "cones" else (0.0, 0.0)
            profile = [(inner, 0), (inner + wall, 0), (inner + wall + lean_out, height), (inner + lean_in, height)]
            self.unturned, self.volume = revolved(profile, span), revolved_volume(profile) * span / (2 * math.pi)
        elif kind == "torus":
            across = gp.gp_Ax2(gp.gp_Pnt(inner + wall, 0, 0), gp.gp_Dir(0, -1, 0), gp.gp_Dir(1, 0, 0))
            self.unturned = _revolution(planar_face(arc(across, .8 * wall, 0, 2 * math.pi)), span)
            self.volume = math.pi * (.8 * wall) ** 2 * (inner + wall) * span
        else:                                                          # a shell between two spheres; "half spheres": from the equator up
            low, high = (0.0 if kind == "half spheres" else math.radians(-60)), math.radians(70)
            self.unturned = _revolution(_shell_profile(inner, inner + wall, low, high), span)
            self.volume = span * ((inner + wall) ** 3 - inner ** 3) / 3 * (math.sin(high) - math.sin(low))

    def solid(self) -> TopoDS.TopoDS_Shape:
        return moved(self.unturned, rotation(*Z, self.start))


def _revolution(face: TopoDS.TopoDS_Face, span: float) -> TopoDS.TopoDS_Shape:
    axis = gp.gp_Ax1(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1))
    if span == 2 * math.pi:
        return BRepPrimAPI.BRepPrimAPI_MakeRevol(face, axis).Shape()
    return BRepPrimAPI.BRepPrimAPI_MakeRevol(face, axis, span).Shape()


def _shell_profile(inner: float, outer: float, low: float, high: float) -> TopoDS.TopoDS_Face:
    upright = gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, -1, 0), gp.gp_Dir(1, 0, 0))

    def at(radius: float, angle: float) -> gp.gp_Pnt:
        return gp.gp_Pnt(radius * math.cos(angle), 0, radius * math.sin(angle))
    return planar_face(arc(upright, inner, low, high), line(at(inner, high), at(outer, high)), arc(upright, outer, low, high),
                       line(at(outer, low), at(inner, low)))


def _mirror(normal: tuple[float, float, float]) -> gp.gp_Trsf:
    result = gp.gp_Trsf()
    result.SetMirror(gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(*normal)))
    return result


def _across_a_meridian(ring: _Ring, far: bool) -> TopoDS.TopoDS_Shape:
    """The piece and its mirror image at the plane of its first or its last end."""
    angle = ring.start + (ring.span if far else 0)
    return fused(ring.solid(), moved(ring.solid(), _mirror((-math.sin(angle), math.cos(angle), 0))))


def _mirrored_at_an_end(kind: str, rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float]:
    span = math.radians(rng.choice((30, 45, 60, 90, 120, 150, rng.uniform(20, 179))))
    ring = _Ring(kind, rng, rng.uniform(0, 2 * math.pi), span)
    return _across_a_meridian(ring, rng.random() < .5), 2 * ring.volume


def _two_mirrored_halves(kind: str, rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float]:
    """A full revolution: a seam is needed at one of the two shared ends."""
    ring = _Ring(kind, rng, rng.uniform(0, 2 * math.pi), math.pi)
    return _across_a_meridian(ring, rng.random() < .5), 2 * ring.volume


def _mirrored_along_the_axis(kind: str, rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float]:
    kind = "half spheres" if kind in ("spheres", "torus") else kind    # they must end at the plane z = 0
    span = math.radians(rng.choice((45, 90, 180, 270, 360, rng.uniform(20, 340))))
    ring = _Ring(kind, rng, rng.uniform(0, 2 * math.pi), span)
    return fused(ring.solid(), moved(ring.solid(), _mirror((0, 0, 1)))), 2 * ring.volume


def _rotated_copy(kind: str, rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float]:
    """No mirror image: right without the patch too, as is the next one."""
    ring = _Ring(kind, rng, rng.uniform(0, 2 * math.pi), math.radians(rng.uniform(20, 170)))
    return fused(ring.solid(), moved(ring.solid(), rotation(*Z, ring.span))), 2 * ring.volume


def _rotated_to_a_full_ring(kind: str, rng: random.Random) -> tuple[TopoDS.TopoDS_Shape, float]:
    copies = rng.choice((2, 3, 4))
    ring = _Ring(kind, rng, rng.uniform(0, 2 * math.pi), 2 * math.pi / copies)
    solid = ring.solid()
    for k in range(1, copies):
        solid = fused(solid, moved(ring.solid(), rotation(*Z, k * ring.span)))
    return solid, copies * ring.volume


SETS: tuple[tuple[Callable[[str, random.Random], tuple[TopoDS.TopoDS_Shape, float]], int], ...] = (
    (_mirrored_at_an_end, 160), (_two_mirrored_halves, 40), (_mirrored_along_the_axis, 90), (_rotated_copy, 80), (_rotated_to_a_full_ring, 40))


@pytest.mark.parametrize("make, number", SETS, ids=[make.__name__.strip("_") for make, _ in SETS])
def test_a_ring_piece_merges_with_its_copy(make, number):
    errors = {}
    for i in range(number):
        kind = KINDS[i % 4]
        solid, volume = make(kind, random.Random(f"0017 {make.__name__} {i}"))
        # the two halves of a torus merge into one face without edges, and right, but OCCT leaves the halves themselves changed
        errors[(i, kind)] = merge_errors(solid, volume, keeps_input=not (make is _two_mirrored_halves and kind == "torus"))
    assert {case: error for case, error in errors.items() if error != ""} == {}


@pytest.mark.parametrize("start", (0, 45, 90, 180, 270))
@pytest.mark.parametrize("normal", ((0, 1, 0), (1, 0, 0)))
def test_a_quarter_of_a_spherical_shell_merges_with_its_mirror_image(start, normal):
    """The shape of the issue: both poles on it."""
    axes = gp.gp_Ax2(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1), gp.gp_Dir(math.cos(math.radians(start)), math.sin(math.radians(start)), 0))
    outer, inner = (BRepPrimAPI.BRepPrimAPI_MakeSphere(axes, radius, math.pi / 2).Shape() for radius in (40.0, 32.0))
    quarter = cut(outer, inner)
    if start == 45:                                                    # the quarter reaches across the plane: no copies side by side
        assert merge_errors(fused(quarter, moved(quarter, _mirror(normal))), None) == ""
    else:
        assert merge_errors(fused(quarter, moved(quarter, _mirror(normal))), 2 * math.pi / 3 * (40 ** 3 - 32 ** 3)) == ""
