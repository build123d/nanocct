"""Shared by the tests of nanocct's OCCT patches (deps/occt-patches/PATCHES.md): one file per patch, each a set of random shapes of
the kind the patch is about, checked against exact volumes where there is a formula.

The random numbers are seeded per case, so a failing case can be built again alone. They are not the sets PATCHES.md gives the numbers
of, but made the same way; each file fails without its patch."""
import math
import random

from nanocct import (BRep, BRepAdaptor, BRepAlgoAPI, BRepBuilderAPI, BRepCheck, BRepGProp, BRepOffset, BRepOffsetAPI, BRepPrimAPI, GeomAbs,
                     GProp, NCollection, ShapeUpgrade, TopAbs, TopExp, TopLoc, TopoDS, gp)

def faces(shape: TopoDS.TopoDS_Shape) -> list[TopoDS.TopoDS_Face]:
    return [TopoDS.Face(f) for f in TopExp.TopExp_Explorer(shape, TopAbs.TopAbs_FACE)]


def edges(shape: TopoDS.TopoDS_Shape) -> list[TopoDS.TopoDS_Edge]:
    return [TopoDS.Edge(e) for e in TopExp.TopExp_Explorer(shape, TopAbs.TopAbs_EDGE)]


def shape_list(*shapes: TopoDS.TopoDS_Shape) -> NCollection.NCollection_List:
    result = NCollection.NCollection_List[TopoDS.TopoDS_Shape]()
    for shape in shapes:
        result.Append(shape)
    return result


def volume(shape: TopoDS.TopoDS_Shape) -> float:
    """Without a precision: OCCT's adaptive integration (the overload with Eps) does not refine and can be off by many per cent."""
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(shape, props)
    return abs(props.Mass())


def precise_volume(shape: TopoDS.TopoDS_Shape) -> float:
    """OCCT's adaptive integration, to 1e-9. Only for shapes of planes, cylinders, cones, spheres and tori, and for the pipes of
    touching_pipes.py: see volume()."""
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.VolumeProperties_s(shape, props, 1e-9)
    return abs(props.Mass())


def height(shape: TopoDS.TopoDS_Shape) -> float:
    """z of the centre of the shape's surface."""
    props = GProp.GProp_GProps()
    BRepGProp.BRepGProp.SurfaceProperties_s(shape, props)
    return props.CentreOfMass().Z()


def lowest_face(shape: TopoDS.TopoDS_Shape) -> TopoDS.TopoDS_Face:
    return min(faces(shape), key=height)


def is_valid(shape: TopoDS.TopoDS_Shape) -> bool:
    return BRepCheck.BRepCheck_Analyzer(shape).IsValid()


def edge_tolerance(shape: TopoDS.TopoDS_Shape) -> float:
    """0 for a shape without edges, such as a full torus after a merge."""
    return max((BRep.BRep_Tool.Tolerance_s(e) for e in edges(shape)), default=0.0)


def pcurve_deviation(shape: TopoDS.TopoDS_Shape) -> float:
    """The largest distance of an edge's curve on a face from its curve in space, at 21 points of every edge of every face. OCCT hides
    such an error in the edge's tolerance, and the shape stays valid with the right volume."""
    worst = 0.0
    for face in faces(shape):
        surface = BRep.BRep_Tool.Surface_s(face)
        for edge in edges(face):
            if BRep.BRep_Tool.Degenerated_s(edge):
                continue
            pcurve, first, last = BRep.BRep_Tool.CurveOnSurface_s(edge, face)[:3]
            if pcurve is None:
                continue
            curve = BRepAdaptor.BRepAdaptor_Curve(edge)
            start, end = curve.FirstParameter(), curve.LastParameter()
            for k in range(21):
                uv = pcurve.Value(first + k * (last - first) / 20)
                worst = max(worst, surface.Value(uv.X(), uv.Y()).Distance(curve.Value(start + k * (end - start) / 20)))
    return worst


def revolved(profile: list[tuple[float, float]], angle: float = 2 * math.pi) -> TopoDS.TopoDS_Shape:
    """The polygon of (radius, z) points turned round the Z axis."""
    polygon = BRepBuilderAPI.BRepBuilderAPI_MakePolygon()
    for r, z in profile:
        polygon.Add(gp.gp_Pnt(r, 0, z))
    polygon.Close()
    face = BRepBuilderAPI.BRepBuilderAPI_MakeFace(polygon.Wire(), True).Face()
    axis = gp.gp_Ax1(gp.gp_Pnt(0, 0, 0), gp.gp_Dir(0, 0, 1))
    if angle == 2 * math.pi:
        return BRepPrimAPI.BRepPrimAPI_MakeRevol(face, axis).Shape()
    return BRepPrimAPI.BRepPrimAPI_MakeRevol(face, axis, angle).Shape()


def planar_face(*boundary: TopoDS.TopoDS_Edge) -> TopoDS.TopoDS_Face:
    wire = BRepBuilderAPI.BRepBuilderAPI_MakeWire()
    for edge in boundary:
        wire.Add(edge)
    return BRepBuilderAPI.BRepBuilderAPI_MakeFace(wire.Wire(), True).Face()


def line(a: gp.gp_Pnt, b: gp.gp_Pnt) -> TopoDS.TopoDS_Edge:
    return BRepBuilderAPI.BRepBuilderAPI_MakeEdge(a, b).Edge()


def arc(axes: gp.gp_Ax2, radius: float, start: float, end: float) -> TopoDS.TopoDS_Edge:
    return BRepBuilderAPI.BRepBuilderAPI_MakeEdge(gp.gp_Circ(axes, radius), start, end).Edge()


def rounded_polygon(corners: list[tuple[float, float]], radius: float, z: float) -> TopoDS.TopoDS_Wire:
    """A convex polygon, its corners given counter-clockwise, at the height z, every corner rounded by the radius."""
    ends = []                                                          # per corner: where its arc begins and ends, and its centre
    for k, (x, y) in enumerate(corners):
        (x0, y0), (x1, y1) = corners[k - 1], corners[(k + 1) % len(corners)]
        back, ahead = math.hypot(x0 - x, y0 - y), math.hypot(x1 - x, y1 - y)
        u, v = ((x0 - x) / back, (y0 - y) / back), ((x1 - x) / ahead, (y1 - y) / ahead)
        half = math.acos(u[0] * v[0] + u[1] * v[1]) / 2
        reach, depth = radius / math.tan(half), radius / math.sin(half)
        middle = math.hypot(u[0] + v[0], u[1] + v[1])
        ends.append((gp.gp_Pnt(x + reach * u[0], y + reach * u[1], z), gp.gp_Pnt(x + reach * v[0], y + reach * v[1], z),
                     gp.gp_Pnt(x + depth * (u[0] + v[0]) / middle, y + depth * (u[1] + v[1]) / middle, z)))
    wire = BRepBuilderAPI.BRepBuilderAPI_MakeWire()
    for k, (begin, end, centre) in enumerate(ends):
        circle = gp.gp_Circ(gp.gp_Ax2(centre, gp.gp_Dir(0, 0, 1), gp.gp_Dir(gp.gp_Vec(centre, begin))), radius)
        wire.Add(BRepBuilderAPI.BRepBuilderAPI_MakeEdge(circle, begin, end).Edge())
        wire.Add(line(end, ends[(k + 1) % len(ends)][0]))
    return wire.Wire()


def lofted(*wires: TopoDS.TopoDS_Wire) -> TopoDS.TopoDS_Shape:
    loft = BRepOffsetAPI.BRepOffsetAPI_ThruSections(True, True)
    for wire in wires:
        loft.AddWire(wire)
    loft.Build()
    return loft.Shape()


def hollowed(solid: TopoDS.TopoDS_Shape, openings: list[TopoDS.TopoDS_Face], wall: float, linearize: bool = True) -> TopoDS.TopoDS_Shape | None:
    """BRepOffsetAPI_MakeThickSolid, join by arc; linearize: OCCT may take flat surfaces for planes, as it does by default. None: not done."""
    maker = BRepOffset.BRepOffset_MakeOffset()
    maker.Initialize(solid, -wall, 1e-4, BRepOffset.BRepOffset_Skin, True, False, GeomAbs.GeomAbs_Arc, False, True)
    maker.AllowLinearization(linearize)
    for face in openings:
        maker.AddFace(face)
    maker.MakeThickSolid()
    return maker.Shape() if maker.IsDone() else None


def moved(shape: TopoDS.TopoDS_Shape, trsf: gp.gp_Trsf) -> TopoDS.TopoDS_Shape:
    """A copy with the move made in its geometry."""
    return BRepBuilderAPI.BRepBuilderAPI_Transform(shape, trsf, True).Shape()


def random_rotation(rng: random.Random) -> gp.gp_Trsf:
    return rotation((0, 0, 0), (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1) + 1e-3), rng.uniform(0, 2 * math.pi))


def unified(shape: TopoDS.TopoDS_Shape) -> TopoDS.TopoDS_Shape:
    """Faces and edges on the same surface and curve merged, as build123d does after every boolean."""
    unify = ShapeUpgrade.ShapeUpgrade_UnifySameDomain(shape, True, True, True)
    unify.AllowInternalEdges(False)
    unify.Build()
    return unify.Shape()


def merge_errors(shape: TopoDS.TopoDS_Shape, expected: float | None, merged_faces: int | None = None, keeps_input: bool = True) -> str:
    """What is wrong with unified(shape), "" where nothing is: an exception, an invalid solid, another volume than expected (None: than
    before), an edge off its face or a raised tolerance, another number of faces than merged_faces, or (keeps_input) a changed shape:
    OCCT works on edges the result shares with it."""
    before = precise_volume(shape), pcurve_deviation(shape), edge_tolerance(shape)
    try:
        merged = unified(shape)
    except Exception as error:                                         # noqa: BLE001 - any OCCT exception is a failed case
        return f"{type(error).__name__}: {error}"
    wrong = []
    if not is_valid(merged):
        wrong.append("invalid")
    right = before[0] if expected is None else expected
    if abs(precise_volume(merged) - right) > 1e-6 * right:
        wrong.append(f"volume {precise_volume(merged)} instead of {right}")
    if pcurve_deviation(merged) > max(1e-4, 3 * before[1]):
        wrong.append(f"an edge {pcurve_deviation(merged)} off its face")
    if edge_tolerance(merged) > max(1e-3, 3 * before[2]):
        wrong.append(f"edge tolerance {edge_tolerance(merged)}")
    if merged_faces is not None and len(faces(merged)) != merged_faces:
        wrong.append(f"{len(faces(merged))} faces instead of {merged_faces}")
    if keeps_input and not (is_valid(shape) and abs(precise_volume(shape) - before[0]) <= 1e-6 * before[0]):
        wrong.append(f"the input is changed: valid {is_valid(shape)}, volume {precise_volume(shape)} instead of {before[0]}")
    return ", ".join(wrong)


def clipped(profile: list[tuple[float, float]], a: float, b: float, c: float) -> list[tuple[float, float]]:
    """The part of a convex (radius, z) polygon where a * r + b * z <= c."""
    result = []
    for i, p in enumerate(profile):
        q = profile[(i + 1) % len(profile)]
        dp, dq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if dp <= 0:
            result.append(p)
        if dp * dq < 0:
            k = dp / (dp - dq)
            result.append((p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1])))
    return result


def revolved_volume(profile: list[tuple[float, float]]) -> float:
    """The exact volume of revolved(profile): 2 pi times the integral of r over the polygon."""
    total = 0.0
    for i, (r0, z0) in enumerate(profile):
        r1, z1 = profile[(i + 1) % len(profile)]
        total += (r0 + r1) * (r0 * z1 - r1 * z0)
    return abs(2 * math.pi * total / 6)


def rotation(point: tuple[float, float, float], direction: tuple[float, float, float], angle: float) -> gp.gp_Trsf:
    result = gp.gp_Trsf()
    result.SetRotation(gp.gp_Ax1(gp.gp_Pnt(*point), gp.gp_Dir(*direction)), angle)
    return result


def translation(x: float, y: float, z: float) -> gp.gp_Trsf:
    result = gp.gp_Trsf()
    result.SetTranslation(gp.gp_Vec(x, y, z))
    return result


def located(shape: TopoDS.TopoDS_Shape, *moves: TopLoc.TopLoc_Location) -> TopoDS.TopoDS_Shape:
    """The shape placed by locations, one after the other: its geometry is not touched."""
    for move in moves:
        shape = shape.Moved(move)
    return shape


def fused(a: TopoDS.TopoDS_Shape, b: TopoDS.TopoDS_Shape) -> TopoDS.TopoDS_Shape:
    return BRepAlgoAPI.BRepAlgoAPI_Fuse(a, b).Shape()


def cut(a: TopoDS.TopoDS_Shape, b: TopoDS.TopoDS_Shape) -> TopoDS.TopoDS_Shape:
    return BRepAlgoAPI.BRepAlgoAPI_Cut(a, b).Shape()
