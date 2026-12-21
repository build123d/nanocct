"""Shared by the tests of nanocct's OCCT patches (deps/occt-patches/PATCHES.md): one file per patch, each a set of random shapes of
the kind the patch is about, checked against exact volumes where there is a formula.

The random numbers are seeded per case, so a failing case can be built again alone. They are not the sets PATCHES.md gives the numbers
of, but made the same way; each file fails without its patch."""
import math

from nanocct import (BRep, BRepAdaptor, BRepAlgoAPI, BRepBuilderAPI, BRepCheck, BRepGProp, BRepPrimAPI, GProp, NCollection, TopAbs, TopExp,
                     TopLoc, TopoDS, gp)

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
    return max(BRep.BRep_Tool.Tolerance_s(e) for e in edges(shape))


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
