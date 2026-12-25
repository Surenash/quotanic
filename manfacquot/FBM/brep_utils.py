"""
B-Rep Topology & Geometry Utilities for Feature-Based Machining (FBM).

Provides version-safe OpenCASCADE helpers for:
- Face/edge adjacency indexing (`BRepTopologyIndex`)
- Outward normal evaluation & internal/external classification for revolved faces
- Edge concavity detection ('smooth', 'concave', 'convex')
- Coaxial axis matching, axial/radial intervals, and Union-Find clustering
- Angular span and combined face metrics computation
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    from OCC.Core.Bnd import Bnd_Box
    from OCC.Core.BRep import BRep_Tool
    from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
    from OCC.Core.BRepBndLib import brepbndlib_Add
    from OCC.Core.BRepGProp import brepgprop_SurfaceProperties
    from OCC.Core.BRepTools import breptools_UVBounds
    from OCC.Core.GeomLProp import GeomLProp_SLProps
    from OCC.Core.gp import gp_Dir, gp_Pnt, gp_Vec
    from OCC.Core.GProp import GProp_GProps
    from OCC.Core.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED, TopAbs_VERTEX
    from OCC.Core.TopExp import TopExp_Explorer, topexp
    from OCC.Core.TopoDS import topods
    from OCC.Core.TopTools import (
        TopTools_IndexedDataMapOfShapeListOfShape,
        TopTools_IndexedMapOfShape,
    )

    PYTHONOCC_AVAILABLE = True
except ImportError:
    PYTHONOCC_AVAILABLE = False


def iter_occ_list(shape_list) -> Any:
    """Iterate a TopTools_ListOfShape across pythonocc versions."""
    try:
        for item in shape_list:
            yield item
        return
    except TypeError:
        pass
    from OCC.Core.TopTools import TopTools_ListIteratorOfListOfShape

    it = TopTools_ListIteratorOfListOfShape(shape_list)
    while it.More():
        yield it.Value()
        it.Next()


def _to_xyz(obj: Any) -> Tuple[float, float, float]:
    """Convert gp_Pnt/gp_Dir/gp_Vec/tuple/list/dict to a 3-float tuple."""
    if isinstance(obj, (tuple, list)) and len(obj) >= 3:
        return (float(obj[0]), float(obj[1]), float(obj[2]))
    if isinstance(obj, dict):
        return (float(obj.get("x", 0.0)), float(obj.get("y", 0.0)), float(obj.get("z", 0.0)))
    if hasattr(obj, "X") and hasattr(obj, "Y") and hasattr(obj, "Z"):
        return (float(obj.X()), float(obj.Y()), float(obj.Z()))
    return (0.0, 0.0, 0.0)


def _dot(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(
    a: Tuple[float, float, float], b: Tuple[float, float, float]
) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v: Tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def canonical_direction(dx: float, dy: float, dz: float) -> Tuple[float, float, float]:
    """Normalize direction vector and enforce deterministic sign."""
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 1e-12:
        return (0.0, 0.0, 1.0)
    x, y, z = dx / length, dy / length, dz / length
    for c in (x, y, z):
        if abs(c) > 1e-6:
            if c < 0.0:
                return (-x, -y, -z)
            break
    return (x, y, z)


class BRepTopologyIndex:
    """Deterministic face/edge topology index built once per TopoDS_Shape."""

    def __init__(self, shape: Any):
        self.shape = shape
        self.face_map = TopTools_IndexedMapOfShape()
        self.edge_face_map = TopTools_IndexedDataMapOfShapeListOfShape()
        self.face_neighbors: Dict[int, Set[int]] = {}
        self._pair_edges: Dict[Tuple[int, int], List[Any]] = {}
        self._face_cache: Dict[int, Any] = {}
        self._part_bbox: Tuple[float, float, float, float, float, float] = (
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
        )

        if shape is None or not PYTHONOCC_AVAILABLE:
            return

        topexp.MapShapes(shape, TopAbs_FACE, self.face_map)
        topexp.MapShapesAndAncestors(shape, TopAbs_EDGE, TopAbs_FACE, self.edge_face_map)

        num_faces = self.face_map.Extent()
        for idx in range(1, num_faces + 1):
            self.face_neighbors[idx] = set()
            self._face_cache[idx] = topods.Face(self.face_map.FindKey(idx))

        num_edges = self.edge_face_map.Extent()
        for e_idx in range(1, num_edges + 1):
            edge = topods.Edge(self.edge_face_map.FindKey(e_idx))
            try:
                if BRep_Tool.Degenerated(edge):
                    continue
            except Exception:
                pass
            adj_list = self.edge_face_map.FindFromIndex(e_idx)
            adj_indices: List[int] = []
            for f in iter_occ_list(adj_list):
                f_idx = self.face_map.FindIndex(f)
                if f_idx > 0 and f_idx not in adj_indices:
                    adj_indices.append(f_idx)
            if len(adj_indices) < 2:
                continue
            for i in range(len(adj_indices)):
                for j in range(i + 1, len(adj_indices)):
                    a, b = adj_indices[i], adj_indices[j]
                    if a == b:
                        continue
                    self.face_neighbors[a].add(b)
                    self.face_neighbors[b].add(a)
                    pair = (a, b) if a < b else (b, a)
                    self._pair_edges.setdefault(pair, []).append(edge)

        try:
            bbox = Bnd_Box()
            brepbndlib_Add(shape, bbox)
            self._part_bbox = bbox.Get()
        except Exception:
            pass

    @property
    def num_faces(self) -> int:
        return self.face_map.Extent()

    @property
    def part_bbox(self) -> Tuple[float, float, float, float, float, float]:
        return self._part_bbox

    def face_index(self, face: Any) -> int:
        if face is None:
            return 0
        try:
            return int(self.face_map.FindIndex(face))
        except Exception:
            return 0

    def face_by_index(self, idx: int) -> Any:
        return self._face_cache.get(idx)

    def shared_edges(self, f1_idx: int, f2_idx: int) -> List[Any]:
        pair = (f1_idx, f2_idx) if f1_idx < f2_idx else (f2_idx, f1_idx)
        return self._pair_edges.get(pair, [])

    def face_edges(self, face: Any) -> List[Any]:
        edges: List[Any] = []
        seen: Set[int] = set()
        exp = TopExp_Explorer(face, TopAbs_EDGE)
        while exp.More():
            e = topods.Edge(exp.Current())
            try:
                if BRep_Tool.Degenerated(e):
                    exp.Next()
                    continue
            except Exception:
                pass
            e_idx = self.edge_face_map.FindIndex(e)
            if e_idx > 0 and e_idx not in seen:
                seen.add(e_idx)
                edges.append(e)
            elif e_idx == 0:
                edges.append(e)
            exp.Next()
        return edges


def face_normal_at(
    face: Any, u: float, v: float
) -> Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float]]]:
    """Evaluate point and outward unit normal on `face` at (u, v)."""
    try:
        surf = BRep_Tool.Surface(face)
        props = GeomLProp_SLProps(surf, float(u), float(v), 1, 1e-6)
        if not props.IsNormalDefined():
            return None
        pnt = props.Value()
        n = props.Normal()
        nx, ny, nz = float(n.X()), float(n.Y()), float(n.Z())
        if face.Orientation() == TopAbs_REVERSED:
            nx, ny, nz = -nx, -ny, -nz
        nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nlen < 1e-12:
            return None
        return (
            (float(pnt.X()), float(pnt.Y()), float(pnt.Z())),
            (nx / nlen, ny / nlen, nz / nlen),
        )
    except Exception:
        return None


def _sample_face_points(face: Any, grid_n: int = 5) -> List[Tuple[float, float, float]]:
    """Sample face vertices plus a UV grid on the surface."""
    pts: List[Tuple[float, float, float]] = []
    try:
        exp = TopExp_Explorer(face, TopAbs_VERTEX)
        while exp.More():
            vtx = topods.Vertex(exp.Current())
            p = BRep_Tool.Pnt(vtx)
            pts.append((float(p.X()), float(p.Y()), float(p.Z())))
            exp.Next()
    except Exception:
        pass

    try:
        u_min, u_max, v_min, v_max = breptools_UVBounds(face)
        surf = BRepAdaptor_Surface(face)
        for iu in range(grid_n):
            u = u_min + (u_max - u_min) * (iu / max(grid_n - 1, 1))
            for iv in range(grid_n):
                v = v_min + (v_max - v_min) * (iv / max(grid_n - 1, 1))
                try:
                    p = surf.Value(u, v)
                    pts.append((float(p.X()), float(p.Y()), float(p.Z())))
                except Exception:
                    continue
    except Exception:
        pass

    return pts


def _sample_face_uv_points_only(face: Any, grid_n: int = 5) -> List[Tuple[float, float, float]]:
    """Sample only bounded vertex + edge curve points on a face for accurate extents."""
    pts: List[Tuple[float, float, float]] = []
    try:
        exp = TopExp_Explorer(face, TopAbs_VERTEX)
        while exp.More():
            vtx = topods.Vertex(exp.Current())
            p = BRep_Tool.Pnt(vtx)
            pts.append((float(p.X()), float(p.Y()), float(p.Z())))
            exp.Next()
    except Exception:
        pass
    try:
        from OCC.Core.BRepAdaptor import BRepAdaptor_Curve

        exp_e = TopExp_Explorer(face, TopAbs_EDGE)
        while exp_e.More():
            edge = topods.Edge(exp_e.Current())
            try:
                if BRep_Tool.Degenerated(edge):
                    exp_e.Next()
                    continue
                c = BRepAdaptor_Curve(edge)
                t0, t1 = c.FirstParameter(), c.LastParameter()
                if math.isfinite(t0) and math.isfinite(t1) and abs(t1 - t0) > 1e-12:
                    for i in range(grid_n):
                        t = t0 + (t1 - t0) * (i / max(grid_n - 1, 1))
                        p = c.Value(t)
                        pts.append((float(p.X()), float(p.Y()), float(p.Z())))
            except Exception:
                pass
            exp_e.Next()
    except Exception:
        pass
    if not pts:
        pts = _sample_face_points(face, grid_n=grid_n)
    return pts


def is_internal_revolved_face(face: Any, axis_loc: Any, axis_dir: Any) -> bool:
    """
    Determine whether a Cylinder, Cone, or Torus face is internal (hole/cavity)
    or external (shaft/boss/chamfer/taper).
    """
    loc = _to_xyz(axis_loc)
    adir = canonical_direction(*_to_xyz(axis_dir))

    try:
        u_min, u_max, v_min, v_max = breptools_UVBounds(face)
    except Exception:
        return False

    # Try mid UV first, then interior fallbacks in case of degenerate pole/apex
    candidates = [
        (0.5, 0.5),
        (0.37, 0.43),
        (0.63, 0.57),
        (0.25, 0.5),
        (0.75, 0.5),
    ]
    votes_internal = 0
    votes_external = 0

    for fu, fv in candidates:
        u = u_min + (u_max - u_min) * fu
        v = v_min + (v_max - v_min) * fv
        res = face_normal_at(face, u, v)
        if res is None:
            continue
        pnt, normal = res
        vx, vy, vz = pnt[0] - loc[0], pnt[1] - loc[1], pnt[2] - loc[2]
        proj = vx * adir[0] + vy * adir[1] + vz * adir[2]
        rx = vx - proj * adir[0]
        ry = vy - proj * adir[1]
        rz = vz - proj * adir[2]
        rlen = math.sqrt(rx * rx + ry * ry + rz * rz)
        if rlen < 1e-6:
            continue
        dot_nr = (normal[0] * rx + normal[1] * ry + normal[2] * rz) / rlen
        if dot_nr < -1e-4:
            votes_internal += 1
        elif dot_nr > 1e-4:
            votes_external += 1

    if votes_internal + votes_external == 0:
        return False
    return votes_internal > votes_external


def _get_pcurve_and_range(edge: Any, face: Any):
    """Retrieve (curve2d, first, last) for `edge` on `face`, handling OCC return variants."""
    res = BRep_Tool.CurveOnSurface(edge, face)
    if isinstance(res, (tuple, list)) and len(res) >= 3:
        return res[0], float(res[1]), float(res[2])
    return None, 0.0, 0.0


def _interior_offset_point(face: Any, uv_curve: Any, t_mid: float, p_mid: Tuple[float, float, float], n_unit: Tuple[float, float, float]) -> Optional[Tuple[float, float, float]]:
    """
    Compute a point slightly inside `face` from the edge midpoint along the face
    surface perpendicular to the edge tangent (orientation-independent).
    """
    try:
        from OCC.Core.gp import gp_Pnt2d, gp_Vec2d

        u_min, u_max, v_min, v_max = breptools_UVBounds(face)
        du_span = max(abs(u_max - u_min), 1e-6)
        dv_span = max(abs(v_max - v_min), 1e-6)
        u_mid_f = 0.5 * (u_min + u_max)
        v_mid_f = 0.5 * (v_min + v_max)

        p2d = gp_Pnt2d()
        v2d = gp_Vec2d()
        uv_curve.D1(t_mid, p2d, v2d)
        u0, v0 = float(p2d.X()), float(p2d.Y())
        tu, tv = float(v2d.X()), float(v2d.Y())

        # Perpendicular direction in UV space
        pu, pv = -tv, tu
        # Normalize step to ~2% of UV domain (clamped)
        denom = math.sqrt((pu / du_span) ** 2 + (pv / dv_span) ** 2)
        if denom < 1e-12:
            du, dv = (u_mid_f - u0) * 0.05, (v_mid_f - v0) * 0.05
        else:
            step = 0.02
            du, dv = (pu / denom) * step, (pv / denom) * step

        # Pick whichever UV perpendicular side moves closer to the face interior center
        # (u_mid_f, v_mid_f) — works accurately for convex & rectangular UV patches.
        cand_a = (u0 + du, v0 + dv)
        cand_b = (u0 - du, v0 - dv)
        surf = BRep_Tool.Surface(face)

        def _dist_to_uv_center(uv: Tuple[float, float]) -> float:
            nu = (uv[0] - u_mid_f) / du_span
            nv = (uv[1] - v_mid_f) / dv_span
            return nu * nu + nv * nv

        # Clamp inside UV bounds
        best_u, best_v = cand_a if _dist_to_uv_center(cand_a) <= _dist_to_uv_center(cand_b) else cand_b
        best_u = max(u_min, min(u_max, best_u))
        best_v = max(v_min, min(v_max, best_v))

        # Check if inside the actual trimmed face via BRepTopAdaptor_FClass2d when available
        try:
            from OCC.Core.BRepTopAdaptor import BRepTopAdaptor_FClass2d
            from OCC.Core.TopAbs import TopAbs_IN

            classifier = BRepTopAdaptor_FClass2d(face, 1e-6)
            if classifier.Perform(gp_Pnt2d(best_u, best_v)) != TopAbs_IN:
                alt_u, alt_v = cand_b if (best_u, best_v) != cand_b else cand_a
                alt_u = max(u_min, min(u_max, alt_u))
                alt_v = max(v_min, min(v_max, alt_v))
                if classifier.Perform(gp_Pnt2d(alt_u, alt_v)) == TopAbs_IN:
                    best_u, best_v = alt_u, alt_v
        except Exception:
            pass

        pt = surf.Value(best_u, best_v)
        return (float(pt.X()), float(pt.Y()), float(pt.Z()))
    except Exception:
        return None


def edge_concavity(edge: Any, face1: Any, face2: Any, smooth_cos: float = 0.992) -> str:
    """
    Classify the dihedral edge between `face1` and `face2` as:
      - 'smooth'  : tangent continuous (dot(n1, n2) > smooth_cos)
      - 'concave' : internal corner (faces fold toward each other on the outside)
      - 'convex'  : external corner (sharp outer edge)
    """
    try:
        c1, t1_0, t1_1 = _get_pcurve_and_range(edge, face1)
        c2, t2_0, t2_1 = _get_pcurve_and_range(edge, face2)
        if c1 is None or c2 is None:
            return "smooth"

        t1_mid = 0.5 * (t1_0 + t1_1)
        t2_mid = 0.5 * (t2_0 + t2_1)
        uv1 = c1.Value(t1_mid)
        uv2 = c2.Value(t2_mid)

        r1 = face_normal_at(face1, uv1.X(), uv1.Y())
        r2 = face_normal_at(face2, uv2.X(), uv2.Y())
        if r1 is None or r2 is None:
            return "smooth"

        p1_edge, n1 = r1
        p2_edge, n2 = r2
        cos_a = _dot(n1, n2)
        if cos_a > smooth_cos:
            return "smooth"

        p1_in = _interior_offset_point(face1, c1, t1_mid, p1_edge, n1)
        p2_in = _interior_offset_point(face2, c2, t2_mid, p2_edge, n2)
        if p1_in is None or p2_in is None:
            return "convex"

        # If moving from interior of face1 to interior of face2 goes IN the direction
        # of face1's outward normal, the outside space bends inward -> concave.
        d = (p2_in[0] - p1_in[0], p2_in[1] - p1_in[1], p2_in[2] - p1_in[2])
        dlen = _norm(d)
        if dlen < 1e-8:
            return "smooth"
        proj1 = _dot(n1, d) / dlen
        proj2 = _dot(n2, (-d[0], -d[1], -d[2])) / dlen
        score = 0.5 * (proj1 + proj2)
        if score > 1e-3:
            return "concave"
        if score < -1e-3:
            return "convex"
        return "smooth"
    except Exception:
        return "smooth"


def are_axes_coaxial(
    loc1: Any,
    dir1: Any,
    loc2: Any,
    dir2: Any,
    cos_tol: float = 0.995,
    dist_tol: float = 0.25,
) -> bool:
    """Check if two 3D axes are parallel AND collinear within tolerances."""
    u1 = canonical_direction(*_to_xyz(dir1))
    u2 = canonical_direction(*_to_xyz(dir2))
    if abs(_dot(u1, u2)) < cos_tol:
        return False

    p1 = _to_xyz(loc1)
    p2 = _to_xyz(loc2)
    diff = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
    perp_dist = _norm(_cross(diff, u1))
    return perp_dist <= dist_tol


def face_axial_interval(face: Any, axis_loc: Any, axis_dir: Any) -> Tuple[float, float]:
    """Project face boundary/surface samples onto axis line; return (t_min, t_max)."""
    loc = _to_xyz(axis_loc)
    adir = canonical_direction(*_to_xyz(axis_dir))
    pts = _sample_face_uv_points_only(face, grid_n=5)
    if not pts:
        return (0.0, 0.0)
    ts = [
        (p[0] - loc[0]) * adir[0] + (p[1] - loc[1]) * adir[1] + (p[2] - loc[2]) * adir[2]
        for p in pts
    ]
    return (min(ts), max(ts))


def face_radial_interval(face: Any, axis_loc: Any, axis_dir: Any) -> Tuple[float, float]:
    """Compute (r_min, r_max) perpendicular distance from axis across face samples."""
    loc = _to_xyz(axis_loc)
    adir = canonical_direction(*_to_xyz(axis_dir))
    pts = _sample_face_uv_points_only(face, grid_n=5)
    if not pts:
        return (0.0, 0.0)
    rs: List[float] = []
    for p in pts:
        vx, vy, vz = p[0] - loc[0], p[1] - loc[1], p[2] - loc[2]
        proj = vx * adir[0] + vy * adir[1] + vz * adir[2]
        rx = vx - proj * adir[0]
        ry = vy - proj * adir[1]
        rz = vz - proj * adir[2]
        rs.append(math.sqrt(rx * rx + ry * ry + rz * rz))
    return (min(rs), max(rs))


def face_angular_span_deg(face: Any, axis_loc: Any, axis_dir: Any) -> float:
    """Estimate angular sweep (degrees, 0..360) of a revolved face around its axis."""
    loc = _to_xyz(axis_loc)
    adir = canonical_direction(*_to_xyz(axis_dir))

    # Build orthonormal frame (e1, e2, adir)
    ref = (1.0, 0.0, 0.0) if abs(adir[0]) < 0.9 else (0.0, 1.0, 0.0)
    e1 = _cross(adir, ref)
    e1_len = _norm(e1)
    if e1_len < 1e-12:
        return 0.0
    e1 = (e1[0] / e1_len, e1[1] / e1_len, e1[2] / e1_len)
    e2 = _cross(adir, e1)

    pts = _sample_face_uv_points_only(face, grid_n=9)
    angles: List[float] = []
    for p in pts:
        vx, vy, vz = p[0] - loc[0], p[1] - loc[1], p[2] - loc[2]
        c1 = vx * e1[0] + vy * e1[1] + vz * e1[2]
        c2 = vx * e2[0] + vy * e2[1] + vz * e2[2]
        if c1 * c1 + c2 * c2 < 1e-8:
            continue
        angles.append(math.degrees(math.atan2(c2, c1)) % 360.0)

    if len(angles) < 2:
        return 0.0

    # Largest gap between sorted angles determines the complement of the covered arc
    angles.sort()
    max_gap = 0.0
    for i in range(len(angles) - 1):
        gap = angles[i + 1] - angles[i]
        if gap > max_gap:
            max_gap = gap
    wrap_gap = (360.0 - angles[-1]) + angles[0]
    if wrap_gap > max_gap:
        max_gap = wrap_gap

    span = 360.0 - max_gap
    return max(0.0, min(360.0, span))


def _cone_radius_at(record: Dict[str, Any], t_val: float, ref_loc: Tuple[float, float, float], ref_dir: Tuple[float, float, float]) -> float:
    """Evaluate a cone's radius at axial coordinate `t_val` along (ref_loc, ref_dir)."""
    apex = _to_xyz(record["apex"])
    t_apex = (
        (apex[0] - ref_loc[0]) * ref_dir[0]
        + (apex[1] - ref_loc[1]) * ref_dir[1]
        + (apex[2] - ref_loc[2]) * ref_dir[2]
    )
    semi = abs(float(record["semi_angle"]))
    return abs(t_val - t_apex) * math.tan(semi)


def group_coaxial_faces(
    records: List[Dict[str, Any]],
    topo: Optional[BRepTopologyIndex],
    radius_tol: float = 0.1,
    axial_gap_tol: float = 0.2,
    cone_angle_tol_deg: float = 1.5,
    cone_radius_tol: float = 0.15,
) -> List[List[Dict[str, Any]]]:
    """
    Cluster revolved face records using Union-Find.

    Each record should contain:
      face, face_idx, loc, dir, radius, is_internal, t_min, t_max
    Optional for cones:
      semi_angle (radians), apex (gp_Pnt or xyz)

    Two records merge iff:
      1. is_internal matches
      2. axes are coaxial
      3. radius matches (or for cones: semi_angle matches AND same cone sheet)
      4. faces are topological neighbors OR axial intervals overlap/touch
    """
    n = len(records)
    if n == 0:
        return []

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        ri = records[i]
        is_cone_i = "semi_angle" in ri and "apex" in ri
        f1_idx = ri.get("face_idx", 0)
        nbrs_i = topo.face_neighbors.get(f1_idx, set()) if (topo and f1_idx > 0) else set()

        for j in range(i + 1, n):
            rj = records[j]
            if ri.get("is_internal") != rj.get("is_internal"):
                continue

            if not are_axes_coaxial(ri["loc"], ri["dir"], rj["loc"], rj["dir"]):
                continue

            is_cone_j = "semi_angle" in rj and "apex" in rj
            if is_cone_i != is_cone_j:
                continue

            if is_cone_i:
                ang_diff = abs(
                    math.degrees(abs(float(ri["semi_angle"])))
                    - math.degrees(abs(float(rj["semi_angle"])))
                )
                if ang_diff > cone_angle_tol_deg:
                    continue
                ref_loc = _to_xyz(ri["loc"])
                ref_dir = canonical_direction(*_to_xyz(ri["dir"]))
                t_mid = 0.5 * (
                    max(ri["t_min"], rj["t_min"]) + min(ri["t_max"], rj["t_max"])
                )
                rad_i = _cone_radius_at(ri, t_mid, ref_loc, ref_dir)
                rad_j = _cone_radius_at(rj, t_mid, ref_loc, ref_dir)
                if abs(rad_i - rad_j) > cone_radius_tol:
                    continue
            else:
                if abs(float(ri["radius"]) - float(rj["radius"])) > radius_tol:
                    continue

            f2_idx = rj.get("face_idx", 0)
            is_neighbor = f2_idx > 0 and f2_idx in nbrs_i
            axial_touch = min(ri["t_max"], rj["t_max"]) >= max(ri["t_min"], rj["t_min"]) - axial_gap_tol
            if is_neighbor or axial_touch:
                union(i, j)

    groups: Dict[int, List[Dict[str, Any]]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(records[i])
    return list(groups.values())


def compute_faces_metrics(faces: Sequence[Any]) -> Dict[str, Any]:
    """Compute combined surface area, axis-aligned bbox, and centroid for a list of faces."""
    total_area = 0.0
    bmin = [math.inf, math.inf, math.inf]
    bmax = [-math.inf, -math.inf, -math.inf]

    for face in faces:
        try:
            props = GProp_GProps()
            brepgprop_SurfaceProperties(face, props)
            total_area += float(props.Mass())
        except Exception:
            pass
        try:
            box = Bnd_Box()
            brepbndlib_Add(face, box)
            x0, y0, z0, x1, y1, z1 = box.Get()
            if x0 < bmin[0]: bmin[0] = x0
            if y0 < bmin[1]: bmin[1] = y0
            if z0 < bmin[2]: bmin[2] = z0
            if x1 > bmax[0]: bmax[0] = x1
            if y1 > bmax[1]: bmax[1] = y1
            if z1 > bmax[2]: bmax[2] = z1
        except Exception:
            pass

    if not math.isfinite(bmin[0]):
        bbox = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        center = (0.0, 0.0, 0.0)
    else:
        bbox = [round(bmin[0], 3), round(bmin[1], 3), round(bmin[2], 3),
                round(bmax[0], 3), round(bmax[1], 3), round(bmax[2], 3)]
        center = (
            round(0.5 * (bmin[0] + bmax[0]), 3),
            round(0.5 * (bmin[1] + bmax[1]), 3),
            round(0.5 * (bmin[2] + bmax[2]), 3),
        )

    return {
        "area": round(total_area, 3),
        "bbox": bbox,
        "center": center,
        "width": round(bbox[3] - bbox[0], 3),
        "length": round(bbox[4] - bbox[1], 3),
        "height": round(bbox[5] - bbox[2], 3),
    }
