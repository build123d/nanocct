# nanocct's patches to OCCT 8.0.2

The patches in this directory fix OCCT defects that build123d's tests show (`tests/test_occt_defects.py` and `tests/test_direct_api/test_shape.py` in build123d). `deps/fetch-occt-src.sh` calls `deps/patch-occt.sh`, which applies every `*.patch` here to `deps/occt-src` in the order of their names and stamps the set's hash into the checkout's `.git`: a tree patched with another set stops the build. Each patch file starts with its own description; this page puts them side by side per defect. The patches are under OCCT's licence (LGPL-2.1-only WITH OCCT-exception-1.0).

| Patch | Files | Toolkit | Defect |
|---|---|---|---|
| 0001 | `BOPAlgo_WireSplitter_1.cxx`, `IntTools_WLineTool.cxx` | TKBO | build123d #1390 |
| 0002 | `BRepTools_WireExplorer.cxx` | TKBRep | build123d #1390 |
| 0003 | `BOPAlgo_PaveFiller_6.cxx` (`PostTreatFF`) | TKBO | build123d #1390 |
| 0004 | `BOPAlgo_PaveFiller_6.cxx` (`FilterPavesOnCurves`) | TKBO | build123d #1390 |
| 0005 | `ProjLib_ComputeApprox.cxx` | TKGeomBase | build123d #1597 |
| 0006 | `IntPatch_ImpPrmIntersection.cxx` | TKGeomAlgo | build123d #1464 |
| 0007 | `ProjLib_ComputeApprox.cxx` | TKGeomBase | build123d #1351 |
| 0008 | `BRepOffset_Tool.cxx`, `BRepOffset_MakeOffset.cxx` | TKOffset | build123d #1351 |
| 0009 | `BRepOffset_Tool.cxx` (`ExtentEdge`) | TKOffset | build123d #1469, #545 |
| 0010 | `TopOpeBRepBuild_PaveSet.cxx` | TKBool | build123d #955 |
| 0011 | `GeomFill_GuideTrihedronAC.cxx` (`D2`, binormal) | TKGeomAlgo | build123d #1474 (upstream fix, OCCT #1863) |
| 0012 | `GeomFill_GuideTrihedronAC.cxx` (`D2`, guide parameter) | TKGeomAlgo | build123d #1474 (collateral finding) |
| 0013 | `TopoDSToStep_MakeStepWire.cxx`, `TopoDSToStep_MakeStepFace.cxx` | TKDESTEP | build123d #693 (OCCT #1704) |

## build123d #1390: a fuse of two pipes that touch from inside loses a pipe

Two lofted or swept pipes whose bases touch from inside: a small pipe (radius 10) inside a large one (radius 20), the base circles tangent at one point. Where the seam of a pipe lies at that touching point, the fuse loses one of the pipes, or the whole small pipe, without an error (the solid builder leaves its faces unused), or the intersection of the two side faces fails with an exception. build123d's test is `test_fuse_tangent_lofts`.

The check behind the numbers below turns the profile circle of each pipe to 0, 90, 180 and 270 degrees, which moves its seam (16 positions), and fuses the pipes in both orders with build123d's `fuse` and `+`. A position counts only if both orders give a valid solid with the expected volume.

build123d's `loft` and `sweep` return a `Part`, and `+` on a `Part` fuses with a fuzzy value of 1e-6 (`TOLERANCE`); `+` on a `Solid` and `fuse` fuse without one. The two paths give different results.

build123d's test `TestFuseTangentPipes` (`tests/test_direct_api/test_shape.py`) runs all 16 positions, both orders and both paths, for swept and lofted pipes (128 cases): each fuse must be valid and its `.volume` within 100 mm³ of the fuse with both seams turned 90 degrees. With 0001 to 0004 all 128 cases pass.

**Part path** (the pipes as `loft` and `sweep` return them, `+`): with 0001 to 0003 swept 16 of 16 positions, lofted 15 of 16; the lofted pipes with seams at 0/90 lose the large pipe when the small one is the argument. With 0004 lofted 16 of 16.

**Solid path** (the pipes taken as `Solid` with `.solid()`):

| OCCT | swept: fuse / `+` | lofted: fuse / `+` |
|---|---|---|
| 8.0.2, unpatched | 9 / 9 of 16 | 9 / 9 of 16 |
| with 0001 | 15 / 15 of 16 | 13 / 13 of 16 |
| with 0001 + 0002 | 16 / 16 of 16 | 13 / 13 of 16 |
| with 0001 + 0002 + 0003 | 16 / 16 of 16 | 14 / 14 of 16 |
| with 0001 to 0004 | 16 / 16 of 16 | 14 / 14 of 16 |

This table's check is stricter than build123d's test: it integrates the volume to a relative error of 1e-9 and allows lofted pipes 1.1 to 1.3 mm³ below the volume of the ideal tubes. The two lofted positions it counts as failing (seams 90/180 and 270/180) give valid solids in both orders, 1.282 to 1.314 mm³ below the ideal tubes, and pass build123d's test. A plain OCCT fuse of the lofts at 0/0 gives an invalid planar cap (the two base circles share the touching vertex); build123d's clean repairs it, so build123d's fuse and `+` pass there, and neither 0003 nor 0004 changes it.

### 0001: a seam vertex within its tolerance, and a walking point on the boundary

0001 fixes two defects, both in TKBO.

**Part 1, `BOPAlgo_WireSplitter_1.cxx`**

- **What it does:** when the face builder walks along the edges of a split face and comes back to a vertex on a seam (closed) edge, the loop counts as closed only if the point it came back to and the vertex's point lie within twice the surface's resolution of the vertex tolerance, in u and in v. The patch accepts the two points also where they lie within twice the vertex's tolerance over the surface's speed at that point, in u and in v (new function `IsSameLocally`). Along a direction the surface does not move in there (a pole) only the resolution counts.
- **What it fixes:** on a B-spline surface the resolution is an estimate for the whole surface and can be far smaller than the vertex's tolerance on the face at the vertex. The walk that does come back within the vertex's tolerance is rejected, the side face of the pipe with the seam at the touching point stays unsplit, and the solid builder drops the other pipe's pieces. In the swept case the vertex's point and the walk's end lie 2.55e-6 apart in v against an accepted 1.81e-6.
- **When it kicks in:** only in the face builder's path building, at a vertex of a closed (seam) edge, when the walk is back at the same vertex, the two points already lie within twice the vertex's 2D tolerance (the larger of its tolerance and its u and v resolutions), and the resolution check rejects them.
- **Why it does not break other cases:** it only accepts what the old check rejected, and only points that lie within twice the vertex's tolerance on the face; points that close are one vertex by OCCT's tolerance rule. The outer check, which stays as it was, still bounds the accepted distance. The old check is evaluated first and decides as before wherever it accepts.

**Part 2, `IntTools_WLineTool.cxx`**

- **What it does:** `FindPoint` looks for the point where a walking line of a face/face intersection leaves the parameter box. When the last walking point lies on a boundary of the box itself, the vector to that boundary is null; the patch takes that point as the point where the line meets the boundary instead of computing an angle to the null vector.
- **What it fixes:** `gp_Vec2d::Angle` raised `gp_VectorWithNullMagnitude` for the null vector, the face/face intersection failed (`BOPAlgo_AlertIntersectionOfPairOfShapesFailed`) and the fuse lost a pipe. Seen with swept pipes, seams at 180/180, the large pipe as the argument.
- **When it kicks in:** only for a vector of squared length up to `gp::Resolution()`, that is of length up to about 1.5e-154 in the face's parameters.
- **Why it does not break other cases:** for a vector of length up to `gp::Resolution()` (about 2.2e-308) the old code raised the exception, so no result that worked changes there. Between that and about 1.5e-154 the old code computed an angle from a vector at the limit of double precision; the patch takes the point as on the boundary, as it lies on it within any tolerance.

### 0002: the next edge within the vertex's tolerance on the face

- **What it does:** `BRepTools_WireExplorer::Next` picks the edge that leaves the current vertex: one whose start lies within the wire's room of the vertex in u and in v (the surface's resolution of the largest vertex tolerance, on a B-spline surface from the surface's speed at one point). Where that search finds no edge, the patch searches a second time with the vertex's own room at the point: twice its tolerance over the surface's speed along u or v there (new function `LocalTolerances`). Along a direction the surface does not move in (a pole) the wire's room stays.
- **What it fixes:** on a B-spline surface the wire's room can be far smaller than the vertex's tolerance on the face at the vertex. No edge is found, the explorer stops ("probably unclosed in 2d space wire"), `IntTools_FClass2d` takes the wire for a hole, the face builder drops the split face's outer piece as a hole without a growth, and the solid builder leaves the other pipe's faces unused. Seen with swept pipes, seams at 90/180, the small pipe as the argument: at the seam vertex (tolerance 1.07e-5) the right edge starts 6.1e-6 away in v, the wire's room is 3.2e-6, the vertex's own room there 1.2e-5.
- **When it kicks in:** only where the first search finds no edge, and only if the vertex's own room is wider than the wire's room in u or in v.
- **Why it does not break other cases:** where the first search finds an edge, nothing changes. Where it finds none, the old code ended the walk with a null edge; the second search only finds an edge whose start lies within twice the vertex's tolerance on the face, which is the same vertex by OCCT's tolerance rule.

### 0003: pieces of split section edges lie on both faces

- **What it does:** after the face/face intersections, `BOPAlgo_PaveFiller::PostTreatFF` fuses the new section edges with each other and with the edges they touch, and puts a section edge that this fuse splits into its section curve as its pieces. The patch puts such a piece into the curve only if it lies on both faces: the check `MakeBlocks` makes for every pave block of a section curve (`IntTools_Context::IsValidBlockForFaces`, new function `IsValidSplitForFaces`).
- **What it fixes:** the pieces of that split come after the check `MakeBlocks` makes and went in unchecked. Lofted pipes, seams at 0/180, the large pipe as the argument: the end of a section curve runs 0.84 µm along the base circle, up to 2.8e-5 below the base plane and outside both side faces (edge tolerance 5e-6). The fuse of the section edges cuts it off where it meets the circle again; the piece is 2.8e-5 from the circle piece between the same two vertices, so the two stay separate edges. One split face takes the piece, its neighbours take the circle piece, the piece belongs to one face only, the small pipe's shell stays open and the solid builder drops the whole small pipe.
- **When it kicks in:** only for a new section edge that the fuse in `PostTreatFF` splits into more than one piece, and only for a piece that is not a common block with another edge.
- **Why it does not break other cases:** a section edge the fuse does not split, the pieces in common blocks, and existing edges are taken as before. A piece is left out only if it fails the check `MakeBlocks` already applies to every pave block before the fuse; such a piece would have been left out there had the curve been split at that point already.

### 0004: a vertex whose tolerance stays is kept on the curves it reaches

- **What it does:** `BOPAlgo_PaveFiller::FilterPavesOnCurves` removes a vertex from a section curve it was put on when the vertex lies far from that curve and beside its end while it lies close to another curve of the same face/face intersection (farther than ten times the larger of the curve's tolerance and its distance to the nearest curve, projected at a flat angle). It then reduces the vertex's tolerance to the largest distance it keeps, but only where `MakeBlocks` saved the vertex's initial tolerance. The patch keeps a vertex whose tolerance is not reduced (no initial value saved) on every curve that its tolerance and the curve's tolerance reach.
- **What it fixes:** a vertex whose tolerance was raised before `MakeBlocks` keeps that tolerance after its removal and still reaches the curve. The curve's ends get new vertices inside its tolerance, the fuse of the section edges in `PostTreatFF` unites them with it, a curve whose two ends both lie inside it loses its edge as a micro edge, the face stays whole and the solid builder drops a solid, without an alert. Lofted pipes, seams at 0/90, the small pipe as the argument, build123d's `+` on a `Part` (fuzzy value 1e-6): the edge/face intersection of a base circle with the other pipe's side face, which touch tangentially, raises the vertex at the touching point to a tolerance of 1.09e-3. With the fuzzy value a short section curve starts exactly at that vertex, so the vertex is removed from the 98 mm section loop whose ends lie 1.09e-3 from it; the loop is lost and so is the large pipe. Without the fuzzy value that curve starts 2.2e-4 away, the vertex stays on the loop and the fuse is right.
- **When it kicks in:** only in `FilterPavesOnCurves`, only for a vertex the old rule removes from a curve, only if no initial tolerance was saved for it, and only where its tolerance plus the curve's tolerance reaches the point on the curve.
- **Why it does not break other cases:** a vertex whose tolerance is reduced after the filter, and every curve beyond the vertex's reach, are treated as before. Where the patch keeps a vertex, the old code removed it from the curve although its unchanged tolerance still covered the point; the post treatment then united the curve's new end vertex with it anyway, so keeping it gives the curve the vertex it ends up with, without losing the edge on the way.

## build123d #1597: a boolean of cone faces with a closed edge across the seam does nothing

Two faces on the same cone, one of them with a closed edge (one edge, not a conic) across the cone's seam: the piece of the cone inside a cylinder standing on its seam. `big - small` returns `big` unchanged (area 28.4665 for 15.8627), without an error, and leaves the smaller face's edge with a tolerance of 19.6, about the cone's diameter. The same faces clear of the seam, and the same construction on a cylinder, are right. build123d's test is `test_cut_of_round_faces_across_a_cone_seam`.

The cause is the projection of the edge onto the cone: projecting a closed curve across the seam with `GeomProjLib::Curve2d` from 8 start points round it gives 3 pcurves wrong by 3.85 to 8.51; the same curve clear of the seam is right from every start point.

### 0005: the cone unwraps u across the seam as the cylinder does

- **What it does:** `ProjLib_ComputeApprox` projects a curve that is not a conic onto a cone by approximating the function that maps curve points to the cone's (u, v); `Function_SetUVBounds` picks the 2π window that u is mapped into, from the extremes of u sampled along the curve and unwrapped across the seam. The patch changes two lines of the cone's unwrapping: where the seam is crossed, the old shift is taken out of u before the new one is added, as the cylinder's unwrapping in the same function does; and where the seam lies in the curve's first step, the extremes move with the start when it is taken on the seam's other side.
- **What it fixes:** the cone added the shift twice: right on the first crossing, a period off on the way back, which then counted as a further crossing. The extremes, and the window centred between them, came out wrong, and depending on where the curve starts the window cut through the curve: the pcurve jumps a period and is far from the edge, and the boolean raises the edge's tolerance to cover it and cuts nothing. A curve that crosses the seam in its first step (the projection from the start at 90 degrees, which starts on the seam) kept the start's first value as an extreme, with the same effect.
- **When it kicks in:** only for a cone, only for a curve that is not a conic (the conics take another branch), and only where its samples cross the seam: a crossing after the first step, or one in the first step.
- **Why it does not break other cases:** a curve whose samples do not cross the seam is unwrapped as before, and so is the first crossing of any curve (the old shift is zero there). On later crossings the cone now computes what the cylinder's unwrapping computes. The end-of-curve protection is unchanged.

## build123d #1464: a cut by a plane through an edge of a ruled face does nothing

A box cut by two lofted slopes, then by a lofted ramp: the slope faces are bilinear ruled B-spline faces (lofts between skew lines), and the ramp's bottom plane contains the top edge of each slope face. The cut silently removes nothing (common volume 0); a ramp whose plane meets the slopes elsewhere cuts. Such a plane meets the ruled face in the edge and in an interior ruling of the other family that runs straight to the edge; OCCT's face/face intersection returned the edge alone, so the slope faces were not split. A plane through two interior rulings was right. build123d's test is `test_cut_through_edge_of_ruled_face`.

### 0006: a walking line that runs into a restriction line is no tangent zone

- **What it does:** `IntPatch_ImpPrmIntersection` intersects a quadric (here the plane) with a parametric surface. It turns boundary isolines of the parametric surface that lie on the quadric into restriction lines, walks the other intersection lines, and then deletes a walking line that coincides with a restriction line (`IsCoincide`). A point of a walking line counts as coinciding where it lies on the restriction line, or where the 2D segment from it to the restriction line is all intersection points (a tangent zone beside the restriction line). The patch first continues the walking line straight along its direction at the point; where that passes the point's projection on the restriction line within the same 2D tolerance, the line runs into the restriction line there, and `IsCoincide` answers no.
- **What it fixes:** the interior ruling runs straight to the edge, so the segment from each of its points to the edge is a piece of the ruling itself; every point of it is an intersection point, and the ruling was deleted as a tangent zone. The walking had found it (1001 points); with the patch the section of the plane through the edge is the ruling and the edge split where they meet (3 edges, before 1), and the cut of build123d's test removes 18310.5 (cut plus common give the uncut solid).
- **When it kicks in:** only in `IsCoincide`, only for a walking line against a restriction line, only at a point that is off the restriction line, and only where the line, continued straight from that point, reaches the restriction line at the point's projection.
- **Why it does not break other cases:** points on the restriction line, and walking lines that do not run straight to it, are tested as before. Where the patch answers no, the old test's evidence was the walking line's own points, which say nothing about the surfaces beside it; a walking line in a genuine tangent zone that ran straight into the restriction line would now be kept, an extra edge rather than a lost one. The plane through two interior rulings gives the same 4 edges as before.

## build123d #1351: the hollow of a loft between a profile and its offset fails

A loft between a rounded rectangle and its offset by -1, hollowed by -1 with both end faces open (`offset` with openings, OCCT's `BRepOffsetAPI_MakeThickSolid`), fails with `BRepOffset_UnknownError`; so does the issue's own loft, whose corners are convex and concave. The corners of such a loft are cones. build123d's test is `test_loft_of_offset_profile`; it opens the two end faces (`group_by(Axis.Z)`), as the issue does: `filter_by(Axis.Z)` would also select the corner cones by their axis, and the remaining side faces would not form one shell.

Two defects make it fail, both about the period of u on a periodic surface:

1. While the offset faces are intersected, they have no edges of their own: their edges are kept in the offset's AsDes map until `MakeLoops` builds the faces. `BRepOffset_Tool`'s `PutInBounds`, which puts a new edge's pcurve into its face's bounds, took the bounds from those absent edges and worked on uninitialised values. Edges of one offset cone ended a period apart, `MakeLoops` built no face for it, the shell had free edges, `SelectShells` dropped it, and the thick solid failed.
2. A side edge of a corner that lies exactly on the seam of its offset cone has its curve's points on either side of the seam, by a rounding. `ProjLib_ComputeApprox` took the cone's own parameter for a curve whose u stayed within [0, 2π], also where it reached the seam, and fitted the pcurve through the jumps between 0 and 2π.

### 0007: a cone curve that reaches the seam is mapped into a window

- **What it does:** projecting a curve that is not a conic onto a cone, `Function_SetUVBounds` decides from the curve's unwrapped u whether the approximation maps u into a window round the curve or takes the cone's own parameter. The patch takes the cone's own parameter only where the curve's u lies strictly inside (0, 2π), by `Precision::PConfusion()`; a curve that reaches 0 or 2π is mapped into a window centred on it, as a curve that crosses the seam already was.
- **What it fixes:** the pcurve of a side edge on the seam of an offset cone came out with both ends at 2π and its middle near 0.2. With the loft turned so that a corner's seam falls on a side edge, the hollow failed, or (285 degrees) was valid but 19 per cent short.
- **When it kicks in:** only for a cone, only for a curve that is not a conic, and only where the curve's unwrapped u reaches 0 or 2π without crossing out of [0, 2π].
- **Why it does not break other cases:** a curve strictly inside one period is handled as before, and a curve that crosses the seam was mapped into a window before. The projections of #1597 (patch 0005) are unchanged.

### 0008: the pcurves of offset faces in the period of their original face

- **What it does:** 1. `FindPeriod` reports whether it found bounds, and `PutInBounds` leaves the pcurve as it is where there were none. 2. Before `MakeLoops` builds the loops of the join by arc, the pcurves of each offset face's edges, and of their split pieces, are moved by whole periods into the period of the original face. The window is the original face's, mapped onto the offset surface by projecting its middle point, as `BRepOffset::Surface` may turn the offset surface about its axis.
- **What it fixes:** the edges of an offset face on a periodic surface ended in different periods, depending on uninitialised values; the face could not be built and the thick solid failed. With 0007, the test's loft and the issue's loft are hollowed.
- **When it kicks in:** part 1 only where the face gives no bounds (an offset face before its loops are built); part 2 only in the join by arc, for an offset face made from a face (not the pipes and spheres made from edges and vertices), on a periodic surface, whose original face spans less than a whole period, and only for pcurves that are not seams.
- **Why it does not break other cases:** where the face gives bounds, `PutInBounds` works as before, and the period it now aligns to is the one the face must lie in anyway. The generalization step below kept the shapes that worked before at their volumes.

**Generalization** (0007 and 0008 together): the test's loft turned in 15 degree steps right round (24 positions), with corner radii 3 and 12, outward by +1, and the issue's loft: all valid; the turned lofts and the two radii 0.031 per cent above the loft minus a loft of the cavity, which is the wall's slant (before, all failed). A drafted extrusion, a straight extrusion, a filleted box (cylinders, spheres), a cylinder with a filleted rim (torus), a hemisphere, and outward offsets by arc of a box, a box with a hole and a cylinder, closed and with a face open, give the same volumes as before. Each part is needed: without part 2 of 0008, three positions and the issue's loft fail; without 0007, four positions fail and two more are valid but short; 0007 alone fixes none of the lofts. `Kind.INTERSECTION`, which gives an invalid shape for these lofts, is unchanged. The related defects #545 and #1469 (same test class) are not affected by these patches; 0009 fixes them.

## build123d #1469 and #545: the hollow of a loft with rounded corners is invalid

A loft between two hexagons with rounded corners, hollowed by -2 with both end faces open, is invalid; build123d's `offset` repairs the result with `fix`, which collapses five walls and gives a volume of 11328.010 for a shell of about 5378. A loft between two slots, hollowed by -0.5 with the top open (#545), is invalid the same way. build123d's tests are `test_loft_of_rounded_hexagons` and `test_loft_of_slots`; both open the faces the issues open. The issue #1469 puts the failure on zero-width arcs at the tangent edges; the trace shows another cause.

OCCT's thick solid itself has the right volume (5377.846), but five of the twelve side edges have a range beyond the end of their 3D curve (`BRepCheck_InvalidRange`): the range is [0.015003, 1.015001], the curve's [0, 1]. The walls of the hexagon loft are planar B-spline faces, which the offset turns into planes (its linearization, on by default); the plane gives the edge between a wall and a corner a 3D curve and a pcurve on [0, 1], while on the corner's offset surface the edge is an iso line. The walls lean, so the offset faces meet the planes of the open ends at 0.015 and 1.015. With the linearization turned off the edges have no 3D curve at that point and the hollow is valid (5377.843). The slot loft has three such edges (range up to 1.030063 on [0, 1]), with and without the linearization.

### 0009: an edge with an unbounded pcurve reaches the open face without its bounded curves

- **What it does:** with faces left open, `ExtentFace` brings each offset face next to an open face out to it: `ExtentEdge` extends a side edge's pcurve in tangency up to the bounds of the surface and makes a new edge with only that pcurve; `ExtentFace` then trims it at the open face. Where the pcurve is a line, nothing can be extended, and `ExtentEdge` returned a copy of the edge with all its representations. The patch gives the new edge only the line, on the extended face, with the edge's range, as an extended pcurve gets it.
- **What it fixes:** the copy kept the 3D curve and the pcurve on the neighbouring face, which end where the edge ended, and the trim at the open face went past their ends. Which face of an edge is extended first decides: the plane extends its pcurve and the edge is right (7 edges), the corner's offset surface has the line and the edge is copied (5 edges). With the patch the 3D curve is made later for the trimmed edge, on its range, as for an edge that had none.
- **When it kicks in:** only in a thick solid or offset shape with open faces and the join by arc (`ToContext` is the only caller of `ExtentFace`, in `BuildOffsetByArc`), only for a side edge next to an open face, and only where its pcurve on the face is not a bounded curve.
- **Why it does not break other cases:** a bounded pcurve is extended as before, and an edge whose 3D curve is a line or a conic is copied as before. An edge without a 3D curve, as the hexagon loft's side edges are without the linearization, gets its curves after the trim with and without the patch: the twisted loft below runs the patched branch 72 times with the same volume. The generalization step below kept every shape that worked before at its volume.

**Generalization:** 46 hollows with the join by arc: the issue's loft offset by -2 to +2 with both ends, one end or none open, turned by 7 to 90 degrees; lofts of 3, 4, 5 and 8 sides, other corner radii, a straight, a twisted and a short loft; the slot loft with the top, both ends or the bottom open; the lofts of #1351; prisms converted to B-splines, whose walls are linearized too; boxes, a box with a hole, cylinders, a filleted box, a cylinder with a filleted rim, a hemisphere, a drafted extrusion, and outward offsets of a box and a cylinder. 22 went from invalid to valid, within 0.009 of the volume without the linearization (the slot loft, invalid both ways before, at 61.121 for -0.5 with the top open); the other 24 are unchanged, among them cases that run the patched branch: the loft with only its bottom open, whose range stays inside the curves, and the twisted loft, whose edges have no 3D curve there. One loft fails before and after: offset by -1 with a top corner radius of 1, its top corners reach radius 0.

## build123d #955: two fillets that end over the same edge give an invalid shape

A block with a pocket whose middle is filled again: the two interior edges at the foot of the filling, 42 apart, filleted together with radius 5, give an invalid solid; each edge alone is right. OCCT reports the fillet as done, without faulty contours; build123d refuses the invalid result. build123d's test is `test_two_interior_edges_together`.

Both fillets end on the front face of the block, 1.867 below its top edge, where a slanted face begins. From a radius of 1.90 the end of each fillet runs over that top edge onto the slanted face, and the top edge runs exactly from one fillet to the other. The fillet extends an edge it runs over: one fillet extends the top edge to the parameter -1.10539, the other to 43.1054, both outside its range of 0 to 42. The top edge came out as [-1.10539, 42], the front face and the slanted face were left with open wires (`BRepCheck_NotClosed`), and the solid with 158170.819 instead of 158490.024, the input plus the two single fillets.

### 0010: an edge vertex with a point beyond it bounds no part of the edge

- **What it does:** to split an edge, TopOpeBRepBuild sorts the points the data structure has on it and adds the edge's own vertices as bounds; `MakeEdges` builds each piece from the points of an area and keeps the first FORWARD and the first REVERSED one. The patch does not add an edge vertex as a bound where a point of the same orientation lies beyond it: a FORWARD point before the first vertex, a REVERSED point after the last.
- **What it fixes:** with points beyond both vertices the paves were [-1.10539 FORWARD] [0 FORWARD, vertex] [42 REVERSED, vertex] [43.1054 REVERSED], and the piece ended at the vertex at 42. With one fillet the point beyond the first vertex comes first and the piece was right, which is why each fillet alone works.
- **When it kicks in:** only in `TopOpeBRepBuild_PaveSet::Prepare`, only for an edge with two vertices on a curve that is not periodic, and only for a vertex with a point of its orientation beyond it, outside the edge's parameters. Outside its own toolkit TopOpeBRepBuild is used only by the fillets and chamfers of ChFi3d (and by Draw); the booleans of BOPAlgo do not use it.
- **Why it does not break other cases:** points inside the edge's range, and degenerated, closed and periodic edges, are handled as before. Where the patch leaves a vertex out, the edge runs past it to the point beyond, so the vertex bounds no piece of it; `MakeEdges` already left such a vertex out where the point beyond it came first.

**Generalization:** the fillet of the issue at radii from 0.5 to 8: below 1.90 the same volumes as before; from 1.90 valid, each to 0.001 of the input plus the two single fillets (before, all invalid). The edges added in reverse order, the mirror image, other angles of the block, a narrower filling, a chamfer of 3 and all ten interior edges together: valid (before, invalid); a chamfer of 1.5 unchanged. A rib on a plate 8 thick, its front face vertical up to a height h and slanted above, two fillets at its foot: unpatched they fail above a radius of h - 8 (checked on both sides at h 12 and 10, above it at h 20 and 9); with the patch all are valid with the volume of the single fillets added; a rib with a vertical front (one face) is unchanged; a chamfer of 5 on the rib is fixed too. Fillets and chamfers of boxes, of a box with holes and of L and cross blocks give the same volumes as before.

## build123d #1474: a sweep with a guide has the wrong shape

A 6 x 6 square swept 30 along a line with a guide line parallel to it, 6 away (`Solid.sweep_multi(..., guide=...)`, which calls `BRepOffsetAPI_MakePipeShell::SetMode(guide, true)`: an auxiliary spine with curvilinear equivalence), gives a valid solid of 1068.005 instead of 1080: its sides bulge out to y = +-3.166. The trihedron of this mode, `GeomFill_GuideTrihedronAC`, gives the sweep's approximation wrong second derivatives. build123d's test is `test_sweep_with_guide`; its `test_sweep_multi` asserts the volume of a guided sweep too, which with the patches is 23.785 (before 23.775) and is tested again with 23.78, its earlier value (at two places, the unpatched 23.775 passes it too).

### 0011: the second derivative of the guide trihedron's binormal

- **What it does:** for the unit binormal b = TN / |TN| the second derivative has the term -(|DTN|^2 + b.D2TN) b; `D2` used `TN.SquareMagnitude()`, which is 1 as TN is already normalized, in place of `DTN.SquareMagnitude()`. The patch is the upstream fix of OCCT issue #1681, pull request #1863 (merged into OCCT's `IR` branch), unchanged; once nanocct's OCCT contains it, this patch is dropped.
- **What it fixes:** D2 was wrong by 79% to 100% for every guide and path checked against central differences of D1; with the patch it agrees to 3.4e-9 on a path of one edge.
- **When it kicks in:** only in `GeomFill_GuideTrihedronAC::D2`, the trihedron of a sweep with a guide and curvilinear equivalence (`BRepFill_PipeShell`, `GeomFill_Pipe`); build123d's `guide` uses it.
- **Why it does not break other cases:** the line computes the term the derivative of a unit vector has; the trihedrons of all other sweep modes (Frenet, corrected Frenet, fixed, binormal, a guide without curvilinear equivalence) do not use it.

### 0012: the second derivative of the guide parameter on a path of several edges

A collateral finding of build123d #1474: found while checking patch 0011, not part of the upstream fix.

- **What it does:** on a path of several edges each edge maps onto its part [Orig1, Orig2] of the guide (`BRepFill_ACRLaw`), and the guide parameter moves with dtG/dt = (Orig2 - Orig1) * (Lguide / L) * |To| / |TG|. In its second derivative the term of the guide's curvature (TG.DTG) used Lguide / L for dtG/dt without (Orig2 - Orig1); the patch adds the factor.
- **What it fixes:** with Origine (0, 0.5), (0.3, 0.8) and (0.5, 1) on a B-spline guide over a B-spline path, D2 differed from central differences of D1 by up to 8.35e-02 after patch 0011; with the patch by at most 3.71e-9.
- **When it kicks in:** only on paths of more than one edge (Orig2 - Orig1 is 1 on a path of one edge) and only with a guide whose speed changes along it (the term is zero for lines, arcs and helices).
- **Why it does not break other cases:** paths of one edge compute the same value as before; the patch applies with or without 0011.

**Generalization (0011 and 0012):** sweeps whose section stays centred on the path and square to it have the volume section area times path length. Parallel guides at seven positions, six section shapes (square, circle, hexagon, slot, off-centre and narrow rectangles), a path of 100 (before: invalid) and a diagonal path, a reversed guide, helix guides round a straight path at five pitches and radii, concentric and lifted guides of arcs of 90, 180 and 270 degrees, a spline path with lifted guides, a helix path with helix guides outside and inside: within 0.00023 of it (before: off by 0.0011 to 451, except the lifted arc guides and the helix path, which were right already). Spline paths of two and three edges, guides of one edge or split like the path: within 0.00086 (0011 alone: 0.0018; before: off by 0.43 to 3.31). Where there is no such volume, a check that moves the section with the trihedron's position (`D0`, not changed) and measures its distance to the solid's faces: skewed, S-shaped and longer guides are on the law (before: up to 0.55 off); a guide that turns the section plane through the path's tangent gives an invalid solid, as the sweep folds there. A guide without curvilinear equivalence, Frenet, corrected Frenet and fixed binormal sweeps give the same results as before; the contact modes fail in `MakeSolid` before and after.

## build123d #693: a filleted cylinder is written to STEP with a face bound the wrong way round

A cylinder extruded both ways with both circles filleted, written to STEP: OnShape and SolidWorks rejected the file in 2024 (current versions import it). The file is wrong by ISO 10303-42, which wants each edge of a closed shell traversed once in each direction: two circle edges of the lower fillet are each traversed twice in the same direction. OCCT's own reader heals that on import; read without shape healing, the fillet face has a negative area. The lower fillet is a torus face with an indirect frame; the same model revolved instead of extruded has direct frames and was always written right. OCCT issue #1704 reports the same defect for a concave fillet. build123d's test is `test_each_edge_is_traversed_once_in_each_direction`; it checks the traversal in the file's text.

### 0013: a reversed wire is written as the face uses it

- **What it does:** the writer wrote every wire's edge loop as the wire turned FORWARD and gave the face bound the sense `.F.` where the wire was REVERSED. The patch writes the edge loop as the face uses the wire (`ShapeFix_Wire` on the wire itself instead of on the wire turned FORWARD) and its bound as for a FORWARD wire.
- **What it fixes:** the writer's `DirectFaces` step turns the indirect torus into a direct one and leaves its wire REVERSED. Turned FORWARD, each seam edge takes its other pcurve and the loop no longer closes on the face; `ShapeFix_Wire::FixReorder(true)`, which orders the edges in 2D and 3D, closed it by reversing the two closed circle edges. The loop then already ran as the face uses it, and the bound `.F.` turned it round a second time.
- **When it kicks in:** only for REVERSED wires of faces written with edge loops; FORWARD wires are written as before, poly loops (faceted faces) are unchanged.
- **Why it does not break other cases:** a REVERSED wire on a face without a seam is the same loop as before, written the other way round with the other bound sense. On a face with a seam it is now the loop the face uses, which closes on the face.

**Generalization:** 42 models: the issue's three, fillets from 0.2 to 5, the puck on other planes and rotated, mirror images, tubes, boxes with holes (filleted and chamfered), the concave and convex fillets of OCCT #1704, spheres, cones, tori, a drafted extrusion, a revolved spline, lofts, pipes along an arc, filleted boxes, a cross hole and a counterbore. Unpatched 20 of them have edges traversed twice in one direction, with the patch none. Compared face by face, the patch changes exactly the wrong faces, and the sense of the loop of a mirrored sphere and a mirrored torus, single faces bounded by seams only, whose sense no neighbour fixes; every other changed loop is the same loop written the other way round with the other bound sense. 32 of the 42 files change. The issue's file now equals, face by face, the file corrected by hand in the issue that OnShape accepted. Read back by OCCT all solids are valid with the same volumes as before (to 1.9e-10). Read back without shape healing is no measure: faces that are right fail it too (a filleted box has 8 such faces with and without the patch).

## Regression

With all thirteen patches (nanocct 8.0.2.3.dev0), test by test against the released nanocct 8.0.2.2 (unpatched OCCT 8.0.2):

- build123d's tests (its `main`, with the #1390, #1597, #1464, #1351, #1469, #545, #955, #1474 and #693 markers removed, #1351's openings corrected, `test_sweep_multi` asserting 23.78 again, the #693 test checking the edge traversal instead of the bound senses, and `TestFuseTangentPipes` added): 3493 passed, 4 xfailed; `TestFuseTangentPipes` passes all 128 cases. Unpatched: 3483 passed, 1 failed (`test_fuse_tangent_lofts`), 12 xfailed (among them `test_cut_of_round_faces_across_a_cone_seam`, `test_cut_through_edge_of_ruled_face`, `test_loft_of_offset_profile`, `test_loft_of_rounded_hexagons`, `test_loft_of_slots`, `test_two_interior_edges_together`, `test_sweep_with_guide` and the earlier #693 test `test_face_bounds_are_written_forward`), `TestFuseTangentPipes` not run. No other test changes its outcome.
- OCCT's GTests as ported to nanocct (nanocct-tests, all 27 toolkit directories): 5896 passed, 10 skipped, the same tests as unpatched.
- nanocct's own tests (`make test`): 1242 passed, 1 skipped; parallel 116 passed, 1 xfailed.
