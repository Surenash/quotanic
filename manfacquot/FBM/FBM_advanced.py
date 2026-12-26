"""
Advanced Feature-Based Machining (FBM) System
Extended version with 40+ feature types and sophisticated analysis
"""

from FBM_core import *  # Import base classes
from geometry_analyzer import GeometryAnalyzer, GeometryAnalysis
from pattern_recognizer import PatternRecognizer, FeaturePattern, PatternType
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_WIRE
from OCC.Core.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
from OCC.Core.GeomAbs import (GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone,  
                               GeomAbs_Torus, GeomAbs_Sphere, GeomAbs_BSplineSurface,
                               GeomAbs_Circle, GeomAbs_Line)
try:
    from OCC.Core.GeomAbs import GeomAbs_Helix
except ImportError:
    # Use a dummy value or fallback if Helix is not in this version
    GeomAbs_Helix = 999 


# Robust TopoDS imports (handles capitalization differences)
import OCC.Core.TopoDS as TopoDS
try:
    topods_Face = TopoDS.topods.Face
    topods_Edge = TopoDS.topods.Edge
    topods_Wire = TopoDS.topods.Wire
except AttributeError:
    try:
        from OCC.Core.TopoDS import topods
        topods_Face = topods.Face
        topods_Edge = topods.Edge
        topods_Wire = topods.Wire
    except ImportError:
        # Extreme fallback
        from OCC.Core.TopoDS import TopoDS_Face, TopoDS_Edge, TopoDS_Wire
        topods_Face = lambda s: TopoDS_Face(s) if hasattr(TopoDS_Face, "__init__") else TopoDS_Face()
        topods_Edge = lambda s: TopoDS_Edge(s) if hasattr(TopoDS_Edge, "__init__") else TopoDS_Edge()
        topods_Wire = lambda s: TopoDS_Wire(s) if hasattr(TopoDS_Wire, "__init__") else TopoDS_Wire()

from OCC.Core.BRep import BRep_Tool
from typing import List, Dict, Tuple, Optional
import math


# Extended Feature Types
class AdvancedFeatureType(Enum):
    """Extended enumeration of machining features"""
    # Basic (from original)
    HOLE_THROUGH = "Through Hole"
    HOLE_BLIND = "Blind Hole"
    POCKET_RECTANGULAR = "Rectangular Pocket"
    POCKET_CIRCULAR = "Circular Pocket"
    POCKET_IRREGULAR = "Irregular Pocket"
    SLOT = "Slot"
    FACE_PLANAR = "Planar Face"
    FACE_CONTOURED = "Contoured Face"
    FILLET = "Fillet"
    CHAMFER = "Chamfer"
    SURFACE_3D = "3D Surface"
    
    # Advanced Holes
    HOLE_THREADED = "Threaded Hole"
    THREAD_EXTERNAL = "External Thread"
    HOLE_COUNTERBORE = "Counterbore Hole"
    HOLE_COUNTERSINK = "Countersink Hole"
    HOLE_TAPERED = "Tapered Hole"
    HOLE_STEP = "Step Drilled Hole"
    
    # Advanced Pockets
    POCKET_MULTI_LEVEL = "Multi-Level Pocket"
    POCKET_ISLAND = "Pocket with Island"
    POCKET_OPEN = "Open Pocket"
    POCKET_ANGLED_WALL = "Angled Wall Pocket"
    
    # Protrusions (Additive Features)
    BOSS_CIRCULAR = "Circular Boss"
    BOSS_RECTANGULAR = "Rectangular Boss"
    TURNED_TAPER = "Turned Taper"
    RIB = "Rib"
    STUD = "Stud"
    LUG = "Lug"
    FLANGE = "Flange"
    
    # Grooves & Slots
    GROOVE_RECTANGULAR = "Rectangular Groove"
    GROOVE_CIRCULAR = "Circular Groove (O-Ring)"
    T_SLOT = "T-Slot"
    DOVETAIL_SLOT = "Dovetail Slot"
    KEYWAY = "Keyway"
    OPEN_FLAT = "Open Flat"
    GROOVE_SPIRAL = "Spiral Groove"
    
    # Complex Surfaces
    SURFACE_RULED = "Ruled Surface"
    SURFACE_SCULPTURED = "Sculptured Surface"
    SURFACE_BLENDED = "Blended Surface"
    THIN_WALL = "Thin Wall"
    
    # Edge Features
    FILLET_VARIABLE = "Variable Radius Fillet"
    BLEND_FACE = "Face Blend"
    RELIEF_CUT = "Relief Cut"


@dataclass
class AdvancedMachiningFeature(MachiningFeature):
    """Extended feature with advanced properties"""
    confidence_score: float = 1.0  # 0-1 confidence in detection
    complexity_rating: int = 1  # 1-10 machining difficulty
    related_features: List[int] = field(default_factory=list)
    manufacturing_notes: List[str] = field(default_factory=list)
    alternative_strategies: List[str] = field(default_factory=list)
    risk_factors: List[str] = field(default_factory=list)
    pattern_id: Optional[int] = None  # If part of a pattern
    geometry_analysis: Optional[GeometryAnalysis] = None
    
    # Thread-specific
    thread_pitch: float = 0.0  # mm
    thread_type: str = ""  # M6, NPT, etc.
    
    # Counterbore/countersink specific
    shoulder_diameter: float = 0.0
    shoulder_depth: float = 0.0
    sink_angle: float = 0.0  # degrees
    
    # Boss/protrusion specific
    height: float = 0.0  # protrusion height
    
    # T-slot specific
    slot_width: float = 0.0
    slot_depth: float = 0.0
    head_width: float = 0.0


class AdvancedFeatureRecognitionEngine(FeatureRecognitionEngine):
    """Enhanced feature recognition with advanced detection"""
    
    def __init__(self, filepath: str):
        super().__init__(filepath)
        self.geometry_analyzer = None
        self.detected_patterns: List[FeaturePattern] = []
        
    def _collect_candidate_axes(self, topo) -> List[Tuple[Tuple[float, float, float], Tuple[float, float, float]]]:
        """Collect deduplicated coaxial axes from cylinders/cones in the shape, plus world X/Y/Z."""
        from brep_utils import are_axes_coaxial, canonical_direction, _to_xyz
        axes: List[Tuple[Tuple[float, float, float], Tuple[float, float, float]]] = []
        for f_idx in range(1, topo.num_faces + 1):
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                st = ad.GetType()
                if st == GeomAbs_Cylinder:
                    ax = ad.Cylinder().Axis()
                elif st == GeomAbs_Cone:
                    ax = ad.Cone().Axis()
                elif st == GeomAbs_Torus:
                    ax = ad.Torus().Axis()
                else:
                    continue
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                if not any(are_axes_coaxial(loc, dr, a_loc, a_dir) for a_loc, a_dir in axes):
                    axes.append((loc, dr))
            except Exception:
                continue
        # Add world origin axes as fallback
        for dr in ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)):
            if not any(are_axes_coaxial((0.0, 0.0, 0.0), dr, a_loc, a_dir) for a_loc, a_dir in axes):
                axes.append(((0.0, 0.0, 0.0), dr))
        return axes

    def _fit_helix_to_points(
        self,
        pts: List[Tuple[float, float, float]],
        axis_loc: Tuple[float, float, float],
        axis_dir: Tuple[float, float, float],
    ) -> Optional[Dict[str, float]]:
        """
        Test whether a sampled 3D curve lies on a helix around (axis_loc, axis_dir).
        Returns dict {pitch, r_mean, r_min, r_max, t_min, t_max, r2, sweep_rad} or None.
        """
        from brep_utils import _cross, _norm
        if len(pts) < 8:
            return None

        ref = (1.0, 0.0, 0.0) if abs(axis_dir[0]) < 0.9 else (0.0, 1.0, 0.0)
        e1 = _cross(axis_dir, ref)
        e1_len = _norm(e1)
        if e1_len < 1e-12:
            return None
        e1 = (e1[0] / e1_len, e1[1] / e1_len, e1[2] / e1_len)
        e2 = _cross(axis_dir, e1)

        rs: List[float] = []
        ts: List[float] = []
        thetas: List[float] = []
        for p in pts:
            vx = p[0] - axis_loc[0]
            vy = p[1] - axis_loc[1]
            vz = p[2] - axis_loc[2]
            t = vx * axis_dir[0] + vy * axis_dir[1] + vz * axis_dir[2]
            c1 = vx * e1[0] + vy * e1[1] + vz * e1[2]
            c2 = vx * e2[0] + vy * e2[1] + vz * e2[2]
            r = math.sqrt(c1 * c1 + c2 * c2)
            rs.append(r)
            ts.append(t)
            thetas.append(math.atan2(c2, c1))

        r_mean = sum(rs) / len(rs)
        if r_mean <= 0.5:
            return None
        r_var = sum((r - r_mean) ** 2 for r in rs) / len(rs)
        r_std = math.sqrt(r_var)
        if (r_std / r_mean) >= 0.12:
            return None

        # Unwrap polar angles
        unwrapped = [thetas[0]]
        for i in range(1, len(thetas)):
            d = thetas[i] - thetas[i - 1]
            while d > math.pi:
                d -= 2.0 * math.pi
            while d < -math.pi:
                d += 2.0 * math.pi
            unwrapped.append(unwrapped[-1] + d)

        # Require monotonic sweep >= 90 deg (0.5 * pi)
        sweep = unwrapped[-1] - unwrapped[0]
        if abs(sweep) < 0.5 * math.pi:
            return None
        # Allow tiny numerical jitter but enforce overall monotonicity
        sign = 1.0 if sweep > 0 else -1.0
        bad_steps = sum(
            1 for i in range(1, len(unwrapped))
            if (unwrapped[i] - unwrapped[i - 1]) * sign < -0.05
        )
        if bad_steps > max(1, len(unwrapped) // 10):
            return None

        # Linear regression z = m * theta + b
        n = float(len(unwrapped))
        th_mean = sum(unwrapped) / n
        t_mean = sum(ts) / n
        sxx = sum((th - th_mean) ** 2 for th in unwrapped)
        if sxx < 1e-9:
            return None
        sxy = sum((th - th_mean) * (t - t_mean) for th, t in zip(unwrapped, ts))
        slope = sxy / sxx
        intercept = t_mean - slope * th_mean
        ss_res = sum((t - (slope * th + intercept)) ** 2 for th, t in zip(unwrapped, ts))
        ss_tot = sum((t - t_mean) ** 2 for t in ts)
        if ss_tot < 1e-9:
            return None
        r2 = 1.0 - (ss_res / ss_tot)
        if r2 < 0.90:
            return None

        pitch = 2.0 * math.pi * abs(slope)
        if not (0.25 <= pitch <= 12.0):
            return None

        return {
            'pitch': pitch,
            'r_mean': r_mean,
            'r_min': min(rs),
            'r_max': max(rs),
            't_min': min(ts),
            't_max': max(ts),
            'r2': r2,
            'sweep_rad': abs(sweep),
        }

    def _sample_bspline_face_curves(self, face: Any, topo, n_samples: int = 48) -> List[List[Tuple[float, float, float]]]:
        """Extract sampled 3D curves from B-spline boundary edges and U/V iso-curves (anti-aliased)."""
        from OCC.Core.GeomAbs import GeomAbs_BSplineCurve
        curves: List[List[Tuple[float, float, float]]] = []

        # 1. Boundary BSpline edges (start at 48 pts; resample at 240 if high curvature/winding detected)
        for edge in topo.face_edges(face):
            try:
                c = BRepAdaptor_Curve(edge)
                if c.GetType() == GeomAbs_BSplineCurve:
                    t0, t1 = c.FirstParameter(), c.LastParameter()
                    if math.isfinite(t0) and math.isfinite(t1) and abs(t1 - t0) > 1e-9:
                        pts = []
                        for i in range(n_samples):
                            t = t0 + (t1 - t0) * (i / max(n_samples - 1, 1))
                            p = c.Value(t)
                            pts.append((float(p.X()), float(p.Y()), float(p.Z())))
                        # Check for high direction change / possible multi-turn aliasing
                        turns_est = 0.0
                        for i in range(1, len(pts) - 1):
                            v1x, v1y, v1z = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], pts[i][2] - pts[i - 1][2]
                            v2x, v2y, v2z = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1], pts[i + 1][2] - pts[i][2]
                            l1 = math.sqrt(v1x * v1x + v1y * v1y + v1z * v1z)
                            l2 = math.sqrt(v2x * v2x + v2y * v2y + v2z * v2z)
                            if l1 > 1e-9 and l2 > 1e-9:
                                cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y + v1z * v2z) / (l1 * l2)))
                                turns_est += math.acos(cos_a)
                        if turns_est > math.pi * 1.5:
                            hi_n = 240
                            pts = []
                            for i in range(hi_n):
                                t = t0 + (t1 - t0) * (i / max(hi_n - 1, 1))
                                p = c.Value(t)
                                pts.append((float(p.X()), float(p.Y()), float(p.Z())))
                        curves.append(pts)
            except Exception:
                continue

        # 2. Iso-curves across UV domain as fallback/supplement (for ruled helical flanks)
        try:
            u_min, u_max, v_min, v_max = breptools_UVBounds(face)
            surf = BRepAdaptor_Surface(face)
            for frac in (0.0, 0.5, 1.0):
                u_val = u_min + (u_max - u_min) * frac
                pts_v = []
                for i in range(n_samples):
                    v_val = v_min + (v_max - v_min) * (i / max(n_samples - 1, 1))
                    p = surf.Value(u_val, v_val)
                    pts_v.append((float(p.X()), float(p.Y()), float(p.Z())))
                curves.append(pts_v)
            for frac in (0.0, 0.5, 1.0):
                v_val = v_min + (v_max - v_min) * frac
                pts_u = []
                for i in range(n_samples):
                    u_val = u_min + (u_max - u_min) * (i / max(n_samples - 1, 1))
                    p = surf.Value(u_val, v_val)
                    pts_u.append((float(p.X()), float(p.Y()), float(p.Z())))
                curves.append(pts_u)
        except Exception:
            pass

        return curves

    def _vote_thread_internal(self, face_indices: List[int], topo, axis_loc, axis_dir) -> bool:
        """Majority vote whether a thread face group is internal (hole) or external (shaft)."""
        from brep_utils import is_internal_revolved_face
        internal_votes = 0
        external_votes = 0
        for idx in face_indices:
            face = topo.face_by_index(idx)
            if face is None:
                continue
            if is_internal_revolved_face(face, axis_loc, axis_dir):
                internal_votes += 1
            else:
                external_votes += 1
        return internal_votes > external_votes

    def recognize_threads(self, topo=None, claimed_faces=None) -> List[AdvancedMachiningFeature]:
        """
        Detect modeled threads (both internal threaded holes and external threads):
        - Detector A: Helical B-Spline surfaces & curves (+ adjacent crest/root/runout faces)
        - Detector B: Periodic revolved conical V-grooves (>= 4 alternating flanks)
        """
        from brep_utils import (
            are_axes_coaxial,
            canonical_direction,
            compute_faces_metrics,
            face_axial_interval,
            face_radial_interval,
            group_coaxial_faces,
            is_internal_revolved_face,
            _to_xyz,
        )
        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        threads: List[AdvancedMachiningFeature] = []
        candidate_axes = self._collect_candidate_axes(topo)

        # ---- Detector A: Helical B-Spline Surfaces ----
        helical_hits: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_BSplineSurface:
                    continue
            except Exception:
                continue

            curves = self._sample_bspline_face_curves(face, topo, n_samples=24)
            best_fit = None
            best_axis = None
            for axis_loc, axis_dir in candidate_axes:
                for pts in curves:
                    fit = self._fit_helix_to_points(pts, axis_loc, axis_dir)
                    if fit is not None:
                        if best_fit is None or fit['r2'] > best_fit['r2']:
                            best_fit = fit
                            best_axis = (axis_loc, axis_dir)
            if best_fit is not None and best_axis is not None:
                axis_loc, axis_dir = best_axis
                t_min, t_max = face_axial_interval(face, axis_loc, axis_dir)
                r_min, r_max = face_radial_interval(face, axis_loc, axis_dir)
                helical_hits.append({
                    'face_idx': f_idx,
                    'loc': axis_loc,
                    'dir': axis_dir,
                    'pitch': best_fit['pitch'],
                    'r_min': min(r_min, best_fit['r_min']),
                    'r_max': max(r_max, best_fit['r_max']),
                    't_min': min(t_min, best_fit['t_min']),
                    't_max': max(t_max, best_fit['t_max']),
                })

        # Cluster helical faces sharing a coaxial axis and axial proximity (<= 3.0 * P)
        n_h = len(helical_hits)
        if n_h > 0:
            parent = list(range(n_h))

            def find(x):
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a, b):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra

            for i in range(n_h):
                hi = helical_hits[i]
                for j in range(i + 1, n_h):
                    hj = helical_hits[j]
                    if not are_axes_coaxial(hi['loc'], hi['dir'], hj['loc'], hj['dir']):
                        continue
                    p_ref = max(hi['pitch'], hj['pitch'])
                    # Project hj onto hi's axis
                    t_j0, t_j1 = face_axial_interval(topo.face_by_index(hj['face_idx']), hi['loc'], hi['dir'])
                    gap = max(hi['t_min'], t_j0) - min(hi['t_max'], t_j1)
                    if gap <= 3.0 * p_ref:
                        union(i, j)

            clusters: Dict[int, List[Dict[str, Any]]] = {}
            for i in range(n_h):
                clusters.setdefault(find(i), []).append(helical_hits[i])

            for grp in clusters.values():
                axis_loc = grp[0]['loc']
                axis_dir = grp[0]['dir']
                pitches = [g['pitch'] for g in grp]
                pitch = sorted(pitches)[len(pitches) // 2]

                region_fids = {g['face_idx'] for g in grp}
                r_mins = []
                r_maxs = []
                t_mins = []
                t_maxs = []
                for fid in region_fids:
                    f = topo.face_by_index(fid)
                    r0, r1 = face_radial_interval(f, axis_loc, axis_dir)
                    t0, t1 = face_axial_interval(f, axis_loc, axis_dir)
                    r_mins.append(r0); r_maxs.append(r1)
                    t_mins.append(t0); t_maxs.append(t1)
                env_r_min, env_r_max = min(r_mins), max(r_maxs)
                env_t_min, env_t_max = min(t_mins), max(t_maxs)

                # Absorb adjacent unclaimed crest/root/runout faces strictly inside thread envelope
                queue = list(region_fids)
                while queue:
                    cur = queue.pop()
                    for nb in topo.face_neighbors.get(cur, set()):
                        if nb in claimed_faces or nb in region_fids:
                            continue
                        nface = topo.face_by_index(nb)
                        if nface is None:
                            continue
                        try:
                            st = BRepAdaptor_Surface(nface).GetType()
                        except Exception:
                            continue
                        if st not in (GeomAbs_BSplineSurface, GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Torus, GeomAbs_Plane):
                            continue
                        if st == GeomAbs_Plane:
                            pm = compute_faces_metrics([nface])
                            if pm['area'] > 5.0:
                                continue
                        nt0, nt1 = face_axial_interval(nface, axis_loc, axis_dir)
                        nr0, nr1 = face_radial_interval(nface, axis_loc, axis_dir)
                        if (
                            nt0 >= env_t_min - 0.75 * pitch
                            and nt1 <= env_t_max + 0.75 * pitch
                            and nr0 >= env_r_min - 0.75 * pitch
                            and nr1 <= env_r_max + 0.75 * pitch
                        ):
                            region_fids.add(nb)
                            queue.append(nb)
                            env_r_min = min(env_r_min, nr0)
                            env_r_max = max(env_r_max, nr1)
                            env_t_min = min(env_t_min, nt0)
                            env_t_max = max(env_t_max, nt1)

                sorted_fids = sorted(region_fids)
                region_faces = [topo.face_by_index(i) for i in sorted_fids]
                # Measure exact crest-to-crest axial pitch from absorbed cylindrical crest rings (immune to spline aliasing)
                crest_mids: List[float] = []
                for fid in sorted_fids:
                    f = topo.face_by_index(fid)
                    try:
                        fad = BRepAdaptor_Surface(f)
                        if fad.GetType() == GeomAbs_Cylinder:
                            cr0, cr1 = face_radial_interval(f, axis_loc, axis_dir)
                            if cr1 >= env_r_max - 0.15:
                                ct0, ct1 = face_axial_interval(f, axis_loc, axis_dir)
                                crest_mids.append(0.5 * (ct0 + ct1))
                    except Exception:
                        continue
                if len(crest_mids) >= 3:
                    crest_mids.sort()
                    dedup_mids = [crest_mids[0]]
                    for m in crest_mids[1:]:
                        if m - dedup_mids[-1] > 0.05:
                            dedup_mids.append(m)
                    if len(dedup_mids) >= 3:
                        # Exclude partial lead-in/lead-out run-out rings
                        if len(dedup_mids) >= 12:
                            ring_pts = dedup_mids[3:-3]
                        elif len(dedup_mids) >= 6:
                            ring_pts = dedup_mids[1:-1]
                        else:
                            ring_pts = dedup_mids
                        diffs = [ring_pts[i + 1] - ring_pts[i] for i in range(len(ring_pts) - 1)]
                        mean_d = sum(diffs) / len(diffs)
                        std_d = math.sqrt(sum((d - mean_d) ** 2 for d in diffs) / len(diffs))
                        if (std_d / max(mean_d, 1e-9)) < 0.05:
                            if 0.10 <= mean_d < 0.25:
                                # Split 180° half-cylinder crest rings advance by P/2 per half-turn
                                pitch = mean_d * 2.0
                            elif 0.25 <= mean_d <= 12.0:
                                pitch = mean_d

                is_internal = self._vote_thread_internal(sorted_fids, topo, axis_loc, axis_dir)
                feat_type = AdvancedFeatureType.HOLE_THREADED if is_internal else AdvancedFeatureType.THREAD_EXTERNAL
                major_dia = round(2.0 * env_r_max, 3)
                depth = round(max(0.0, env_t_max - env_t_min), 2)
                pitch_r = round(pitch, 4)
                thread_spec, is_std_thread = self._classify_thread_detail(major_dia, pitch_r)
                t_mid = 0.5 * (env_t_min + env_t_max)
                center = (
                    round(axis_loc[0] + t_mid * axis_dir[0], 3),
                    round(axis_loc[1] + t_mid * axis_dir[1], 3),
                    round(axis_loc[2] + t_mid * axis_dir[2], 3),
                )
                metrics = compute_faces_metrics(region_faces)
                notes = (
                    [f"Internal helical thread {thread_spec} (pitch {pitch_r:.4f}mm)", "Requires single-point internal threading or thread milling"]
                    if is_internal
                    else [f"External helical thread {thread_spec} (pitch {pitch_r:.4f}mm)", "Requires single-point external threading insert"]
                )
                risks: List[str] = []
                if not is_std_thread:
                    msg = f"Custom/Non-Standard Thread Pitch ({pitch_r:.4f}mm on Ø{major_dia:.1f}mm) — verify thread callout"
                    notes.append(msg)
                    risks.append(msg)
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=feat_type,
                    geometry={
                        'center': center,
                        'axis': axis_dir,
                        'detection_method': 'helical_bspline',
                        'minor_diameter': round(2.0 * env_r_min, 3),
                        'face_indices': sorted_fids,
                        'axial_interval': (round(env_t_min, 3), round(env_t_max, 3)),
                        'is_external': not is_internal,
                        'is_standard_thread': is_std_thread,
                    },
                    diameter=major_dia,
                    depth=depth,
                    area=round(metrics['area'], 2),
                    orientation={'x': round(axis_dir[0], 3), 'y': round(axis_dir[1], 3), 'z': round(axis_dir[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(axis_dir[0], axis_dir[1], axis_dir[2])),
                    thread_pitch=pitch_r,
                    thread_type=thread_spec,
                    confidence_score=0.92,
                    complexity_rating=6,
                    manufacturing_notes=notes,
                    risk_factors=risks,
                    surface_finish_required="Standard",
                    faces=region_faces,
                )
                threads.append(feat)
                self.feature_counter += 1
                claimed_faces.update(sorted_fids)

        # ---- Detector B: Periodic Revolved Conical V-Grooves ----
        cone_records: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Cone:
                    continue
                cone = ad.Cone()
                semi = float(cone.SemiAngle())
                full_angle = math.degrees(abs(semi)) * 2.0
                if not (45.0 <= full_angle <= 135.0):
                    continue
                ax = cone.Axis()
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                t0, t1 = face_axial_interval(face, loc, dr)
                r0, r1 = face_radial_interval(face, loc, dr)
                cone_records.append({
                    'face': face,
                    'face_idx': f_idx,
                    'loc': loc,
                    'dir': dr,
                    'radius': r1,
                    'r_min': r0,
                    'r_max': r1,
                    'semi_angle': semi,
                    'apex': _to_xyz(cone.Apex()),
                    'is_internal': is_internal_revolved_face(face, loc, dr),
                    't_min': t0,
                    't_max': t1,
                    't_mid': 0.5 * (t0 + t1),
                })
            except Exception:
                continue

        cone_groups = group_coaxial_faces(cone_records, topo)
        # Bucket cone groups by coaxial axis
        axis_buckets: List[Dict[str, Any]] = []
        for cg in cone_groups:
            loc = cg[0]['loc']
            dr = cg[0]['dir']
            t_vals = [face_axial_interval(r['face'], loc, dr) for r in cg]
            r_vals = [face_radial_interval(r['face'], loc, dr) for r in cg]
            entry = {
                'records': cg,
                'fids': [r['face_idx'] for r in cg],
                't_min': min(v[0] for v in t_vals),
                't_max': max(v[1] for v in t_vals),
                't_mid': 0.5 * (min(v[0] for v in t_vals) + max(v[1] for v in t_vals)),
                'r_min': min(v[0] for v in r_vals),
                'r_max': max(v[1] for v in r_vals),
                'is_internal': cg[0]['is_internal'],
            }
            matched_bucket = None
            for b in axis_buckets:
                if b['is_internal'] == entry['is_internal'] and are_axes_coaxial(loc, dr, b['loc'], b['dir']):
                    matched_bucket = b
                    break
            if matched_bucket is None:
                axis_buckets.append({'loc': loc, 'dir': dr, 'is_internal': entry['is_internal'], 'items': [entry]})
            else:
                # Re-project onto bucket axis
                bl, bd = matched_bucket['loc'], matched_bucket['dir']
                t_vals = [face_axial_interval(r['face'], bl, bd) for r in cg]
                entry['t_min'] = min(v[0] for v in t_vals)
                entry['t_max'] = max(v[1] for v in t_vals)
                entry['t_mid'] = 0.5 * (entry['t_min'] + entry['t_max'])
                matched_bucket['items'].append(entry)

        for bucket in axis_buckets:
            items = sorted(bucket['items'], key=lambda x: x['t_mid'])
            if len(items) < 4:
                continue
            diffs = [items[i + 1]['t_mid'] - items[i]['t_mid'] for i in range(len(items) - 1)]
            mean_d = sum(diffs) / len(diffs)
            if mean_d <= 0.05:
                continue
            std_d = math.sqrt(sum((d - mean_d) ** 2 for d in diffs) / len(diffs))
            pitch = mean_d * 2.0 if (0.125 <= mean_d < 0.25) else mean_d
            # Check if alternating V-groove flanks (each pitch has 2 cones)
            if 0.25 <= mean_d <= 5.0:
                pitch = mean_d * 2.0 if std_d / mean_d < 0.10 else mean_d
            if std_d / mean_d < 0.10 and (0.25 <= pitch <= 10.0):
                # Merge thread stack + interleaved crest/root faces
                bl, bd = bucket['loc'], bucket['dir']
                region_fids = set()
                for it in items:
                    region_fids.update(it['fids'])
                env_r_min = min(it['r_min'] for it in items)
                env_r_max = max(it['r_max'] for it in items)
                env_t_min = min(it['t_min'] for it in items)
                env_t_max = max(it['t_max'] for it in items)

                queue = list(region_fids)
                while queue:
                    cur = queue.pop()
                    for nb in topo.face_neighbors.get(cur, set()):
                        if nb in claimed_faces or nb in region_fids:
                            continue
                        nface = topo.face_by_index(nb)
                        nt0, nt1 = face_axial_interval(nface, bl, bd)
                        nr0, nr1 = face_radial_interval(nface, bl, bd)
                        if (
                            nt0 >= env_t_min - 0.5 * pitch
                            and nt1 <= env_t_max + 0.5 * pitch
                            and nr0 >= env_r_min - 0.5 * pitch
                            and nr1 <= env_r_max + 0.5 * pitch
                        ):
                            region_fids.add(nb)
                            queue.append(nb)

                sorted_fids = sorted(region_fids)
                region_faces = [topo.face_by_index(i) for i in sorted_fids]
                is_internal = bucket['is_internal']
                feat_type = AdvancedFeatureType.HOLE_THREADED if is_internal else AdvancedFeatureType.THREAD_EXTERNAL
                major_dia = round(2.0 * env_r_max, 3)
                depth = round(max(0.0, env_t_max - env_t_min), 2)
                pitch_r = round(pitch, 2)
                thread_spec = self._classify_thread(major_dia, pitch_r)
                t_mid = 0.5 * (env_t_min + env_t_max)
                center = (
                    round(bl[0] + t_mid * bd[0], 3),
                    round(bl[1] + t_mid * bd[1], 3),
                    round(bl[2] + t_mid * bd[2], 3),
                )
                metrics = compute_faces_metrics(region_faces)
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=feat_type,
                    geometry={
                        'center': center,
                        'axis': bd,
                        'detection_method': 'periodic_cone_vgroove',
                        'minor_diameter': round(2.0 * env_r_min, 3),
                        'face_indices': sorted_fids,
                    },
                    diameter=major_dia,
                    depth=depth,
                    area=round(metrics['area'], 2),
                    orientation={'x': round(bd[0], 3), 'y': round(bd[1], 3), 'z': round(bd[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(bd[0], bd[1], bd[2])),
                    thread_pitch=pitch_r,
                    thread_type=thread_spec,
                    confidence_score=0.9,
                    complexity_rating=6,
                    manufacturing_notes=[f"Modeled V-groove thread {thread_spec} (pitch {pitch_r}mm)"],
                    surface_finish_required="Standard",
                    faces=region_faces,
                )
                threads.append(feat)
                self.feature_counter += 1
                claimed_faces.update(sorted_fids)

        return threads

    def recognize_threaded_holes(self) -> List[AdvancedMachiningFeature]:
        """Backwards-compatible wrapper for thread recognition."""
        return self.recognize_threads(self._get_topo(), set())

    def recognize_conical_features(self, topo=None, claimed_faces=None) -> List[AdvancedMachiningFeature]:
        """
        Group unclaimed coaxial 180-deg cone faces and classify accurately into:
        - Countersink Hole (internal, 70-135 deg, shallow or adjacent to internal cylinder)
        - Tapered Hole (internal, other)
        - Chamfer (external, 50-135 deg, axial length <= 6.0 mm)
        - Turned Taper (external, longer or steeper/shallower taper)
        """
        from brep_utils import (
            are_axes_coaxial,
            canonical_direction,
            compute_faces_metrics,
            face_axial_interval,
            face_radial_interval,
            group_coaxial_faces,
            is_internal_revolved_face,
            _to_xyz,
        )
        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        cone_records: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Cone:
                    continue
                cone = ad.Cone()
                ax = cone.Axis()
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                t0, t1 = face_axial_interval(face, loc, dr)
                r0, r1 = face_radial_interval(face, loc, dr)
                cone_records.append({
                    'face': face,
                    'face_idx': f_idx,
                    'loc': loc,
                    'dir': dr,
                    'radius': r1,
                    'semi_angle': float(cone.SemiAngle()),
                    'apex': _to_xyz(cone.Apex()),
                    'is_internal': is_internal_revolved_face(face, loc, dr),
                    't_min': t0,
                    't_max': t1,
                })
            except Exception:
                continue

        groups = group_coaxial_faces(cone_records, topo, cone_angle_tol_deg=1.5, cone_radius_tol=0.15)
        # Merge coaxial, axially-touching internal cone groups with close semi-angles (<= 5.0 deg)
        # so multi-segment radial tapered cross-holes (e.g. 10° + 8°) become one HOLE_TAPERED feature.
        n_cg = len(groups)
        if n_cg > 1:
            cg_parent = list(range(n_cg))

            def _cg_find(x: int) -> int:
                while cg_parent[x] != x:
                    cg_parent[x] = cg_parent[cg_parent[x]]
                    x = cg_parent[x]
                return x

            def _cg_union(a: int, b: int) -> None:
                ra, rb = _cg_find(a), _cg_find(b)
                if ra != rb:
                    cg_parent[rb] = ra

            for i in range(n_cg):
                gi = groups[i]
                if not gi[0]['is_internal']:
                    continue
                li, di = gi[0]['loc'], gi[0]['dir']
                ang_i = abs(math.degrees(gi[0]['semi_angle']))
                ti_vals = [face_axial_interval(r['face'], li, di) for r in gi]
                it0, it1 = min(v[0] for v in ti_vals), max(v[1] for v in ti_vals)
                for j in range(i + 1, n_cg):
                    gj = groups[j]
                    if not gj[0]['is_internal']:
                        continue
                    lj, dj = gj[0]['loc'], gj[0]['dir']
                    if not are_axes_coaxial(li, di, lj, dj):
                        continue
                    ang_j = abs(math.degrees(gj[0]['semi_angle']))
                    if abs(ang_i - ang_j) > 5.0:
                        continue
                    tj_vals = [face_axial_interval(r['face'], li, di) for r in gj]
                    jt0, jt1 = min(v[0] for v in tj_vals), max(v[1] for v in tj_vals)
                    gap = max(it0, jt0) - min(it1, jt1)
                    if gap <= 0.35:
                        _cg_union(i, j)

            merged_buckets: Dict[int, List[Dict[str, Any]]] = {}
            for i in range(n_cg):
                merged_buckets.setdefault(_cg_find(i), []).extend(groups[i])
            groups = list(merged_buckets.values())

        features: List[AdvancedMachiningFeature] = []

        for grp in groups:
            fids = sorted(r['face_idx'] for r in grp)
            faces = [topo.face_by_index(i) for i in fids]
            ref_loc = grp[0]['loc']
            ref_dir = grp[0]['dir']
            is_internal = grp[0]['is_internal']
            semi_vals = [abs(math.degrees(r['semi_angle'])) for r in grp]
            semi_deg = max(semi_vals)
            full_angle = round(semi_deg * 2.0, 1)

            t_vals = [face_axial_interval(f, ref_loc, ref_dir) for f in faces]
            r_vals = [face_radial_interval(f, ref_loc, ref_dir) for f in faces]
            t_min = min(v[0] for v in t_vals)
            t_max = max(v[1] for v in t_vals)
            r_min = min(v[0] for v in r_vals)
            r_max = max(v[1] for v in r_vals)
            axial_len = round(max(0.0, t_max - t_min), 2)
            max_dia = round(2.0 * r_max, 3)
            min_dia = round(2.0 * r_min, 3)
            t_mid = 0.5 * (t_min + t_max)
            center = (
                round(ref_loc[0] + t_mid * ref_dir[0], 3),
                round(ref_loc[1] + t_mid * ref_dir[1], 3),
                round(ref_loc[2] + t_mid * ref_dir[2], 3),
            )
            metrics = compute_faces_metrics(faces)

            # Check adjacency to coaxial internal cylinder
            adj_internal_cyl = False
            if is_internal:
                for fid in fids:
                    for nb in topo.face_neighbors.get(fid, set()):
                        nface = topo.face_by_index(nb)
                        try:
                            nad = BRepAdaptor_Surface(nface)
                            if nad.GetType() == GeomAbs_Cylinder:
                                nc = nad.Cylinder()
                                if is_internal_revolved_face(nface, nc.Axis().Location(), nc.Axis().Direction()):
                                    if are_axes_coaxial(ref_loc, ref_dir, _to_xyz(nc.Axis().Location()), _to_xyz(nc.Axis().Direction())):
                                        adj_internal_cyl = True
                                        break
                        except Exception:
                            continue
                    if adj_internal_cyl:
                        break

            base_geom = {
                'center': center,
                'axis': ref_dir,
                'min_diameter': min_dia,
                'face_indices': fids,
                'axial_interval': (round(t_min, 3), round(t_max, 3)),
                'is_external': not is_internal,
                'semi_angle_deg': round(semi_deg, 2),
            }

            if is_internal:
                if 70.0 <= full_angle <= 135.0 and (axial_len <= 8.0 or adj_internal_cyl):
                    feat_type = AdvancedFeatureType.HOLE_COUNTERSINK
                    notes = [f"Internal countersink Ø{max_dia:.1f}mm at {full_angle:.0f}°"]
                    complexity = 3
                else:
                    feat_type = AdvancedFeatureType.HOLE_TAPERED
                    notes = [f"Internal tapered bore Ø{min_dia:.2f}–Ø{max_dia:.2f}mm ({semi_deg:.2f}° half-angle / {full_angle:.1f}° included)"]
                    complexity = 5
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=feat_type,
                    geometry=base_geom,
                    diameter=max_dia,
                    depth=axial_len,
                    area=round(metrics['area'], 2),
                    orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                    sink_angle=full_angle,
                    confidence_score=0.92,
                    complexity_rating=complexity,
                    manufacturing_notes=notes,
                    faces=faces,
                )
            else:
                if 50.0 <= full_angle <= 135.0 and axial_len <= 6.0:
                    feat_type = AdvancedFeatureType.CHAMFER
                    chamf_width = round(max(0.0, (max_dia - min_dia) * 0.5), 2)
                    notes = [f"External chamfer {chamf_width:.2f}mm × {semi_deg:.0f}° (Ø{max_dia:.1f}mm)"]
                    complexity = 2
                    feat = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=feat_type,
                        geometry=base_geom,
                        diameter=max_dia,
                        depth=axial_len,
                        width=chamf_width,
                        area=round(metrics['area'], 2),
                        orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                        accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                        sink_angle=full_angle,
                        confidence_score=0.92,
                        complexity_rating=complexity,
                        manufacturing_notes=notes,
                        faces=faces,
                    )
                else:
                    feat_type = AdvancedFeatureType.TURNED_TAPER
                    notes = [f"External turned taper Ø{min_dia:.1f}–Ø{max_dia:.1f}mm × {axial_len:.1f}mm ({semi_deg:.2f}° half-angle / {full_angle:.1f}° included)"]
                    complexity = 4
                    feat = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=feat_type,
                        geometry=base_geom,
                        diameter=max_dia,
                        depth=axial_len,
                        area=round(metrics['area'], 2),
                        orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                        accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                        sink_angle=full_angle,
                        confidence_score=0.92,
                        complexity_rating=complexity,
                        manufacturing_notes=notes,
                        faces=faces,
                    )

            features.append(feat)
            self.feature_counter += 1
            claimed_faces.update(fids)

        return features

    def recognize_countersinks(self) -> List[AdvancedMachiningFeature]:
        """Backwards-compatible wrapper for internal countersink recognition."""
        return [
            f for f in self.recognize_conical_features(self._get_topo(), set())
            if f.feature_type == AdvancedFeatureType.HOLE_COUNTERSINK
        ]

    def recognize_fillets_and_torus_grooves(self, topo=None, claimed_faces=None) -> List[AdvancedMachiningFeature]:
        """Detect genuine torus fillets/O-ring grooves and tangent partial-arc cylinder fillets."""
        from brep_utils import (
            canonical_direction,
            compute_faces_metrics,
            edge_concavity,
            face_angular_span_deg,
            face_axial_interval,
            group_coaxial_faces,
            is_internal_revolved_face,
            _to_xyz,
        )
        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        features: List[AdvancedMachiningFeature] = []

        # 1. Torus faces (grouped coaxial split halves)
        torus_records: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Torus:
                    continue
                torus = ad.Torus()
                ax = torus.Axis()
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                t0, t1 = face_axial_interval(face, loc, dr)
                torus_records.append({
                    'face': face,
                    'face_idx': f_idx,
                    'loc': loc,
                    'dir': dr,
                    'radius': float(torus.MajorRadius()),
                    'minor_radius': float(torus.MinorRadius()),
                    'is_internal': is_internal_revolved_face(face, loc, dr),
                    't_min': t0,
                    't_max': t1,
                })
            except Exception:
                continue

        for grp in group_coaxial_faces(torus_records, topo, radius_tol=0.15, axial_gap_tol=0.2):
            minor_r = sum(r['minor_radius'] for r in grp) / len(grp)
            major_r = sum(r['radius'] for r in grp) / len(grp)
            if minor_r >= 10.0:
                continue
            fids = sorted(r['face_idx'] for r in grp)
            faces = [topo.face_by_index(i) for i in fids]
            fid_set = set(fids)
            smooth_cnt = 0
            for fid in fids:
                f = topo.face_by_index(fid)
                for nb in topo.face_neighbors.get(fid, set()):
                    if nb in fid_set:
                        continue
                    nf = topo.face_by_index(nb)
                    if any(edge_concavity(e, f, nf) == 'smooth' for e in topo.shared_edges(fid, nb)):
                        smooth_cnt += 1
            metrics = compute_faces_metrics(faces)
            dr = grp[0]['dir']
            if smooth_cnt >= 1:
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.FILLET,
                    geometry={'radius': round(minor_r, 3), 'major_radius': round(major_r, 3), 'center': metrics['center'], 'face_indices': fids},
                    diameter=round(2.0 * minor_r, 3),
                    area=round(metrics['area'], 2),
                    orientation={'x': round(dr[0], 3), 'y': round(dr[1], 3), 'z': round(dr[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(dr[0], dr[1], dr[2])),
                    surface_finish_required='Fine',
                    confidence_score=0.9,
                    complexity_rating=3,
                    manufacturing_notes=[f"Toroidal fillet R{minor_r:.2f}mm (Ø{major_r*2:.1f}mm)"],
                    faces=faces,
                )
            elif minor_r < 5.0:
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.GROOVE_CIRCULAR,
                    geometry={'radius': round(minor_r, 3), 'major_radius': round(major_r, 3), 'center': metrics['center'], 'face_indices': fids},
                    diameter=round(2.0 * major_r, 3),
                    width=round(2.0 * minor_r, 3),
                    depth=round(minor_r, 3),
                    area=round(metrics['area'], 2),
                    orientation={'x': round(dr[0], 3), 'y': round(dr[1], 3), 'z': round(dr[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(dr[0], dr[1], dr[2])),
                    confidence_score=0.88,
                    complexity_rating=6,
                    tolerance="Tight",
                    manufacturing_notes=[f"Circular groove Ø{major_r*2:.1f}mm, {minor_r*2:.2f}mm wide"],
                    faces=faces,
                )
            else:
                continue
            features.append(feat)
            self.feature_counter += 1
            claimed_faces.update(fids)

        # 2. Small partial-arc cylindrical fillets (group coaxial halves first so full 360-deg bores/shafts are NEVER flagged)
        cand_cyl_records: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Cylinder:
                    continue
                cyl = ad.Cylinder()
                r = float(cyl.Radius())
                if r >= 12.0:
                    continue
                ax = cyl.Axis()
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                t0, t1 = face_axial_interval(face, loc, dr)
                cand_cyl_records.append({
                    'face': face,
                    'face_idx': f_idx,
                    'loc': loc,
                    'dir': dr,
                    'radius': r,
                    'is_internal': is_internal_revolved_face(face, loc, dr),
                    't_min': t0,
                    't_max': t1,
                })
            except Exception:
                continue

        from brep_utils import are_axes_coaxial
        fillet_cyls: Dict[int, float] = {}
        for grp in group_coaxial_faces(cand_cyl_records, topo, radius_tol=0.1, axial_gap_tol=0.2):
            grp_fids = {r['face_idx'] for r in grp}
            ref_loc = grp[0]['loc']
            ref_dir = grp[0]['dir']
            # Sum angular span across coaxial faces; full 360-deg cylinders (even split into 180-deg halves) are NOT fillets
            total_span = sum(face_angular_span_deg(r['face'], ref_loc, ref_dir) for r in grp)
            if total_span >= 200.0:
                continue
            # Count smooth tangent neighbors that are NOT coaxial with this cylinder (ignore seam edges!)
            smooth_non_coaxial = 0
            for r in grp:
                f_idx = r['face_idx']
                face = r['face']
                for nb in topo.face_neighbors.get(f_idx, set()):
                    if nb in grp_fids:
                        continue
                    nf = topo.face_by_index(nb)
                    try:
                        nad = BRepAdaptor_Surface(nf)
                        if nad.GetType() == GeomAbs_Cylinder:
                            nax = nad.Cylinder().Axis()
                            if are_axes_coaxial(ref_loc, ref_dir, _to_xyz(nax.Location()), _to_xyz(nax.Direction())):
                                continue
                    except Exception:
                        pass
                    if any(edge_concavity(e, face, nf) == 'smooth' for e in topo.shared_edges(f_idx, nb)):
                        smooth_non_coaxial += 1
            if smooth_non_coaxial >= 2:
                for r in grp:
                    fillet_cyls[r['face_idx']] = r['radius']

        visited = set()
        for start in sorted(fillet_cyls):
            if start in visited:
                continue
            comp = []
            stack = [start]
            visited.add(start)
            base_r = fillet_cyls[start]
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nb in topo.face_neighbors.get(cur, set()):
                    if nb in fillet_cyls and nb not in visited and abs(fillet_cyls[nb] - base_r) <= 0.15:
                        visited.add(nb)
                        stack.append(nb)
            comp.sort()
            faces = [topo.face_by_index(i) for i in comp]
            metrics = compute_faces_metrics(faces)
            avg_r = sum(fillet_cyls[i] for i in comp) / len(comp)
            features.append(AdvancedMachiningFeature(
                feature_id=self.feature_counter,
                feature_type=AdvancedFeatureType.FILLET,
                geometry={'radius': round(avg_r, 3), 'center': metrics['center'], 'face_indices': comp},
                diameter=round(2.0 * avg_r, 3),
                area=round(metrics['area'], 2),
                surface_finish_required='Fine',
                confidence_score=0.9,
                complexity_rating=3,
                manufacturing_notes=[f"Corner blend fillet R{avg_r:.2f}mm ({len(comp)} faces)"],
                faces=faces,
            ))
            self.feature_counter += 1
            claimed_faces.update(comp)

        return features

    def recognize_holes_and_counterbores(self, topo=None, claimed_faces=None) -> List[AdvancedMachiningFeature]:
        """
        Group unclaimed internal cylinders into 360-deg bores, merge axially adjacent
        coaxial stepped pairs (+ connecting shoulder plane) into Counterbore Holes,
        and classify remaining holes as Blind vs Through via actual end-cap geometry.
        """
        from brep_utils import (
            are_axes_coaxial,
            canonical_direction,
            compute_faces_metrics,
            face_axial_interval,
            face_radial_interval,
            group_coaxial_faces,
            _dot,
            _to_xyz,
        )
        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        cyl_records: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Cylinder:
                    continue
                cyl = ad.Cylinder()
                if not self._is_internal_cylinder(face, cyl):
                    continue
                ax = cyl.Axis()
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                t0, t1 = face_axial_interval(face, loc, dr)
                cyl_records.append({
                    'face': face,
                    'face_idx': f_idx,
                    'loc': loc,
                    'dir': dr,
                    'radius': float(cyl.Radius()),
                    'is_internal': True,
                    't_min': t0,
                    't_max': t1,
                    'cylinder': cyl,
                })
            except Exception:
                continue

        groups = group_coaxial_faces(cyl_records, topo, radius_tol=0.1, axial_gap_tol=0.2)
        group_infos: List[Dict[str, Any]] = []
        for grp in groups:
            ref_loc = grp[0]['loc']
            ref_dir = grp[0]['dir']
            t_vals = [face_axial_interval(r['face'], ref_loc, ref_dir) for r in grp]
            group_infos.append({
                'records': grp,
                'fids': {r['face_idx'] for r in grp},
                'loc': ref_loc,
                'dir': ref_dir,
                'radius': sum(r['radius'] for r in grp) / len(grp),
                't_min': min(v[0] for v in t_vals),
                't_max': max(v[1] for v in t_vals),
            })

        # Pair axially adjacent coaxial holes with different radii into counterbores
        used_groups = set()
        features: List[AdvancedMachiningFeature] = []

        for i in range(len(group_infos)):
            if i in used_groups:
                continue
            gi = group_infos[i]
            best_j = None
            best_shoulder: List[int] = []
            for j in range(i + 1, len(group_infos)):
                if j in used_groups:
                    continue
                gj = group_infos[j]
                if not are_axes_coaxial(gi['loc'], gi['dir'], gj['loc'], gj['dir']):
                    continue
                if abs(gi['radius'] - gj['radius']) <= 0.5:
                    continue
                # Re-project gj onto gi's axis
                t_j_vals = [face_axial_interval(r['face'], gi['loc'], gi['dir']) for r in gj['records']]
                jt0 = min(v[0] for v in t_j_vals)
                jt1 = max(v[1] for v in t_j_vals)
                gap = max(gi['t_min'], jt0) - min(gi['t_max'], jt1)

                shoulder_fids: List[int] = []
                # Find any unclaimed annular planar shoulder connecting gi and gj
                nbrs_i = set()
                for fid in gi['fids']:
                    nbrs_i.update(topo.face_neighbors.get(fid, set()))
                nbrs_j = set()
                for fid in gj['fids']:
                    nbrs_j.update(topo.face_neighbors.get(fid, set()))
                shared_nbrs = (nbrs_i & nbrs_j) - claimed_faces - gi['fids'] - gj['fids']
                r_small = min(gi['radius'], gj['radius'])
                r_large = max(gi['radius'], gj['radius'])
                for sn in shared_nbrs:
                    sn_face = topo.face_by_index(sn)
                    try:
                        sad = BRepAdaptor_Surface(sn_face)
                        if sad.GetType() == GeomAbs_Plane:
                            p_dir = canonical_direction(*_to_xyz(sad.Plane().Axis().Direction()))
                            if abs(_dot(p_dir, gi['dir'])) > 0.95:
                                sr0, sr1 = face_radial_interval(sn_face, gi['loc'], gi['dir'])
                                if sr0 <= r_small + 0.5 and sr1 >= r_large - 0.5 and sr1 <= r_large + 1.5:
                                    shoulder_fids.append(sn)
                    except Exception:
                        continue

                if gap <= 0.5 or shoulder_fids:
                    best_j = j
                    best_shoulder = shoulder_fids
                    break

            if best_j is not None:
                gj = group_infos[best_j]
                used_groups.add(i)
                used_groups.add(best_j)
                all_fids = sorted(gi['fids'] | gj['fids'] | set(best_shoulder))
                all_faces = [topo.face_by_index(k) for k in all_fids]
                larger_g = gi if gi['radius'] > gj['radius'] else gj
                smaller_g = gj if gi['radius'] > gj['radius'] else gi
                ref_loc = gi['loc']
                ref_dir = gi['dir']
                t_all = [face_axial_interval(f, ref_loc, ref_dir) for f in all_faces]
                t_min = min(v[0] for v in t_all)
                t_max = max(v[1] for v in t_all)
                t_mid = 0.5 * (t_min + t_max)
                center = (
                    round(ref_loc[0] + t_mid * ref_dir[0], 3),
                    round(ref_loc[1] + t_mid * ref_dir[1], 3),
                    round(ref_loc[2] + t_mid * ref_dir[2], 3),
                )
                metrics = compute_faces_metrics(all_faces)
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.HOLE_COUNTERBORE,
                    geometry={'center': center, 'axis': ref_dir, 'face_indices': all_fids, 'axial_interval': (round(t_min, 3), round(t_max, 3)), 'is_external': False},
                    diameter=round(2.0 * smaller_g['radius'], 3),
                    depth=round(max(0.0, t_max - t_min), 2),
                    shoulder_diameter=round(2.0 * larger_g['radius'], 3),
                    shoulder_depth=round(max(0.0, larger_g['t_max'] - larger_g['t_min']), 2),
                    area=round(metrics['area'], 2),
                    orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                    confidence_score=0.92,
                    complexity_rating=4,
                    manufacturing_notes=["Two-step counterbore drilling/boring operation required"],
                    faces=all_faces,
                )
                features.append(feat)
                self.feature_counter += 1
                claimed_faces.update(all_fids)

        # Remaining single internal cylinder groups -> Blind or Through Hole
        for i, gi in enumerate(group_infos):
            if i in used_groups:
                continue
            all_fids = sorted(gi['fids'])
            all_faces = [topo.face_by_index(k) for k in all_fids]
            ref_loc = gi['loc']
            ref_dir = gi['dir']
            t_min, t_max = gi['t_min'], gi['t_max']
            depth = round(max(0.0, t_max - t_min), 2)
            t_mid = 0.5 * (t_min + t_max)
            center = (
                round(ref_loc[0] + t_mid * ref_dir[0], 3),
                round(ref_loc[1] + t_mid * ref_dir[1], 3),
                round(ref_loc[2] + t_mid * ref_dir[2], 3),
            )
            metrics = compute_faces_metrics(all_faces)
            is_blind = self._is_hole_capped(gi['records'], topo)
            hole_type = FeatureType.HOLE_BLIND if is_blind else FeatureType.HOLE_THROUGH
            feat = AdvancedMachiningFeature(
                feature_id=self.feature_counter,
                feature_type=hole_type,
                geometry={'center': center, 'axis': ref_dir, 'face_indices': all_fids, 'axial_interval': (round(t_min, 3), round(t_max, 3)), 'is_external': False},
                diameter=round(2.0 * gi['radius'], 3),
                depth=depth,
                area=round(metrics['area'], 2),
                orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                confidence_score=0.95,
                complexity_rating=3,
                faces=all_faces,
            )
            features.append(feat)
            self.feature_counter += 1
            claimed_faces.update(all_fids)

        return features

    def recognize_counterbores(self) -> List[AdvancedMachiningFeature]:
        """Backwards-compatible wrapper for counterbore recognition."""
        return [
            f for f in self.recognize_holes_and_counterbores(self._get_topo(), set())
            if f.feature_type == AdvancedFeatureType.HOLE_COUNTERBORE
        ]

    def recognize_turning_features(self, topo=None, claimed_faces=None) -> List[AdvancedMachiningFeature]:
        """
        Group unclaimed external cylindrical faces (merging 180-deg halves) and classify as:
        - Circular Groove (O-Ring) when both axial ends are bounded by larger walls and length < 0.6 * diameter
        - Circular Boss (turned cylindrical segment) otherwise
        """
        from brep_utils import (
            canonical_direction,
            compute_faces_metrics,
            face_axial_interval,
            face_radial_interval,
            group_coaxial_faces,
            _dot,
            _to_xyz,
        )
        if not self.shape:
            return []
        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        ext_records: List[Dict[str, Any]] = []
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Cylinder:
                    continue
                cyl = ad.Cylinder()
                if self._is_internal_cylinder(face, cyl):
                    continue
                ax = cyl.Axis()
                loc = _to_xyz(ax.Location())
                dr = canonical_direction(*_to_xyz(ax.Direction()))
                t0, t1 = face_axial_interval(face, loc, dr)
                ext_records.append({
                    'face': face,
                    'face_idx': f_idx,
                    'loc': loc,
                    'dir': dr,
                    'radius': float(cyl.Radius()),
                    'is_internal': False,
                    't_min': t0,
                    't_max': t1,
                })
            except Exception:
                continue

        groups = group_coaxial_faces(ext_records, topo, radius_tol=0.1, axial_gap_tol=0.2)
        turning_features: List[AdvancedMachiningFeature] = []

        for grp in groups:
            fids = sorted(r['face_idx'] for r in grp)
            fid_set = set(fids)
            faces = [topo.face_by_index(i) for i in fids]
            ref_loc = grp[0]['loc']
            ref_dir = grp[0]['dir']
            radius = sum(r['radius'] for r in grp) / len(grp)
            diameter = round(2.0 * radius, 3)

            t_vals = [face_axial_interval(f, ref_loc, ref_dir) for f in faces]
            t_min = min(v[0] for v in t_vals)
            t_max = max(v[1] for v in t_vals)
            length = round(max(0.0, t_max - t_min), 2)
            t_mid = 0.5 * (t_min + t_max)
            center = (
                round(ref_loc[0] + t_mid * ref_dir[0], 3),
                round(ref_loc[1] + t_mid * ref_dir[1], 3),
                round(ref_loc[2] + t_mid * ref_dir[2], 3),
            )
            metrics = compute_faces_metrics(faces)

            # Check whether BOTH axial ends are bounded by larger-radius planar/conical walls -> groove
            has_low_wall = False
            has_high_wall = False
            max_wall_r = radius
            for fid in fids:
                for nb in topo.face_neighbors.get(fid, set()):
                    if nb in fid_set:
                        continue
                    nf = topo.face_by_index(nb)
                    try:
                        nad = BRepAdaptor_Surface(nf)
                        nt = nad.GetType()
                        if nt not in (GeomAbs_Plane, GeomAbs_Cone):
                            continue
                        if nt == GeomAbs_Plane:
                            p_dir = canonical_direction(*_to_xyz(nad.Plane().Axis().Direction()))
                            if abs(_dot(p_dir, ref_dir)) < 0.8:
                                continue
                        nt0, nt1 = face_axial_interval(nf, ref_loc, ref_dir)
                        nr0, nr1 = face_radial_interval(nf, ref_loc, ref_dir)
                        if nr1 > radius + 0.5:
                            nt_mid = 0.5 * (nt0 + nt1)
                            if nt_mid <= t_min + 0.6:
                                has_low_wall = True
                                max_wall_r = max(max_wall_r, nr1)
                            elif nt_mid >= t_max - 0.6:
                                has_high_wall = True
                                max_wall_r = max(max_wall_r, nr1)
                    except Exception:
                        continue

            if has_low_wall and has_high_wall and length < diameter * 0.6:
                groove_depth = round(max(0.0, max_wall_r - radius), 2)
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.GROOVE_CIRCULAR,
                    geometry={'center': center, 'axis': ref_dir, 'face_indices': fids, 'axial_interval': (round(t_min, 3), round(t_max, 3)), 'is_external': True},
                    diameter=diameter,
                    width=length,
                    depth=groove_depth,
                    area=round(metrics['area'], 2),
                    orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                    confidence_score=0.9,
                    complexity_rating=5,
                    manufacturing_notes=[f"External groove Ø{diameter:.1f}mm × {length:.1f}mm wide (depth {groove_depth:.1f}mm)"],
                    faces=faces,
                )
            else:
                feat = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.BOSS_CIRCULAR,
                    geometry={'center': center, 'axis': ref_dir, 'face_indices': fids, 'axial_interval': (round(t_min, 3), round(t_max, 3)), 'is_external': True},
                    diameter=diameter,
                    depth=length,
                    area=round(metrics['area'], 2),
                    orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                    accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                    confidence_score=0.92,
                    complexity_rating=3,
                    manufacturing_notes=[f"Turned cylindrical segment Ø{diameter:.1f}mm × {length:.1f}mm"],
                    faces=faces,
                )

            turning_features.append(feat)
            self.feature_counter += 1
            claimed_faces.update(fids)

        return turning_features

    def recognize_planar_features(self, topo=None, claimed_faces=None) -> List[AdvancedMachiningFeature]:
        """
        Group adjacent coplanar unclaimed planar faces and classify accurately using
        edge concavity & neighbor geometry:
        - Chamfer (narrow bevel meeting two neighbors at convex 25-65 deg)
        - Pocket (closed concave perimeter >= 0.75, interior to part bbox)
        - Keyway (open slot/drive cut with concave walls adjacent to external cylinder)
        - Slot (open slot with 2+ concave opposite/parallel walls)
        - Planar Face (annular shoulders, end caps, flat datum faces)
        """
        from brep_utils import (
            canonical_direction,
            compute_faces_metrics,
            edge_concavity,
            face_axial_interval,
            face_normal_at,
            _dot,
            _to_xyz,
        )
        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        plane_info: Dict[int, Dict[str, Any]] = {}
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            face = topo.face_by_index(f_idx)
            try:
                ad = BRepAdaptor_Surface(face)
                if ad.GetType() != GeomAbs_Plane:
                    continue
                plane = ad.Plane()
                loc = _to_xyz(plane.Location())
                raw_n = plane.Axis().Direction()
                n_canon = canonical_direction(raw_n.X(), raw_n.Y(), raw_n.Z())
                offset = _dot(loc, n_canon)
                plane_info[f_idx] = {
                    'face': face,
                    'plane': plane,
                    'loc': loc,
                    'n_canon': n_canon,
                    'offset': offset,
                }
            except Exception:
                continue

        # Group adjacent coplanar faces
        visited = set()
        groups: List[List[int]] = []
        for start in sorted(plane_info):
            if start in visited:
                continue
            comp = []
            stack = [start]
            visited.add(start)
            base_n = plane_info[start]['n_canon']
            base_off = plane_info[start]['offset']
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nb in topo.face_neighbors.get(cur, set()):
                    if nb in plane_info and nb not in visited:
                        ni = plane_info[nb]
                        if abs(_dot(base_n, ni['n_canon'])) > 0.995 and abs(base_off - ni['offset']) <= 0.05:
                            visited.add(nb)
                            stack.append(nb)
            groups.append(sorted(comp))

        part_bbox = topo.part_bbox
        features: List[AdvancedMachiningFeature] = []
        slot_records: List[Dict[str, Any]] = []

        for fids in groups:
            fid_set = set(fids)
            faces = [topo.face_by_index(i) for i in fids]
            metrics = compute_faces_metrics(faces)
            area = metrics['area']
            bbox = metrics['bbox']
            center = metrics['center']
            base = plane_info[fids[0]]
            n_dir = base['n_canon']
            loc = base['loc']

            # In-plane extents from bbox
            dx = bbox[3] - bbox[0]
            dy = bbox[4] - bbox[1]
            dz = bbox[5] - bbox[2]
            dims = sorted([dx, dy, dz], reverse=True)
            length = round(dims[0], 2)
            width = round(dims[1], 2)
            aspect_ratio = length / (width + 0.001)

            # Determine outward normal of group for extreme-boundary check
            out_n = n_dir
            try:
                u0, u1, v0, v1 = breptools_UVBounds(faces[0])
                fn_res = face_normal_at(faces[0], 0.5 * (u0 + u1), 0.5 * (v0 + v1))
                if fn_res is not None:
                    out_n = fn_res[1]
            except Exception:
                pass

            # Check if group lies on outer part boundary along its normal
            on_extreme = False
            for axis_i in range(3):
                if abs(out_n[axis_i]) > 0.95:
                    coord = center[axis_i]
                    if out_n[axis_i] > 0 and abs(coord - part_bbox[axis_i + 3]) < 0.2:
                        on_extreme = True
                    elif out_n[axis_i] < 0 and abs(coord - part_bbox[axis_i]) < 0.2:
                        on_extreme = True

            # Inspect shared edges with external neighbors
            total_edges = 0
            concave_edges = 0
            convex_bevel_angles: List[float] = []
            concave_wall_normals: List[Tuple[float, float, float]] = []
            concave_wall_heights: List[float] = []
            adj_ext_cyl = False
            adj_ext_cyl_perp_to_axis = False

            for fid in fids:
                f = topo.face_by_index(fid)
                for nb in topo.face_neighbors.get(fid, set()):
                    if nb in fid_set:
                        continue
                    nf = topo.face_by_index(nb)
                    try:
                        nad = BRepAdaptor_Surface(nf)
                        nt = nad.GetType()
                        if nt == GeomAbs_Cylinder and not self._is_internal_cylinder(nf, nad.Cylinder()):
                            adj_ext_cyl = True
                            c_dir = canonical_direction(*_to_xyz(nad.Cylinder().Axis().Direction()))
                            if abs(_dot(n_dir, c_dir)) < 0.3:
                                adj_ext_cyl_perp_to_axis = True
                    except Exception:
                        nad = None
                        nt = None
                    for edge in topo.shared_edges(fid, nb):
                        total_edges += 1
                        conc = edge_concavity(edge, f, nf)
                        if conc == 'concave':
                            concave_edges += 1
                            t0, t1 = face_axial_interval(nf, loc, out_n)
                            concave_wall_heights.append(abs(t1 - t0))
                            if nt == GeomAbs_Plane:
                                wn = canonical_direction(*_to_xyz(nad.Plane().Axis().Direction()))
                                concave_wall_normals.append(wn)
                        elif conc == 'convex' and nt == GeomAbs_Plane:
                            wn = canonical_direction(*_to_xyz(nad.Plane().Axis().Direction()))
                            ang = math.degrees(math.acos(max(-1.0, min(1.0, abs(_dot(out_n, wn))))))
                            if 25.0 <= ang <= 65.0:
                                convex_bevel_angles.append(ang)

            concave_ratio = (concave_edges / total_edges) if total_edges > 0 else 0.0
            real_depth = round(max(concave_wall_heights), 2) if concave_wall_heights else 0.0

            # Classify
            is_bevel_chamfer = (width <= 6.0 and aspect_ratio > 2.5 and len(convex_bevel_angles) >= 2 and concave_edges == 0)
            has_opposite_concave_walls = False
            for i in range(len(concave_wall_normals)):
                for j in range(i + 1, len(concave_wall_normals)):
                    if abs(_dot(concave_wall_normals[i], concave_wall_normals[j])) > 0.95:
                        has_opposite_concave_walls = True
                        break
                if has_opposite_concave_walls:
                    break

            is_open_flat = False
            if is_bevel_chamfer:
                feat_type = AdvancedFeatureType.CHAMFER
                notes = [f"Planar bevel chamfer {width:.2f}mm × {length:.1f}mm"]
                complexity = 2
            elif concave_ratio >= 0.75 and not on_extreme and 2.0 <= area < 5000:
                if aspect_ratio < 1.4:
                    feat_type = AdvancedFeatureType.POCKET_CIRCULAR
                elif aspect_ratio > 3.0:
                    feat_type = AdvancedFeatureType.SLOT
                else:
                    feat_type = AdvancedFeatureType.POCKET_RECTANGULAR
                notes = [f"Concave-walled {feat_type.value} (depth {real_depth:.1f}mm)"]
                complexity = 4
            elif concave_edges >= 2 and not on_extreme and 2.0 <= area < 5000 and (adj_ext_cyl_perp_to_axis or (has_opposite_concave_walls and not adj_ext_cyl)):
                if adj_ext_cyl_perp_to_axis:
                    if concave_ratio < 0.65:
                        feat_type = AdvancedFeatureType.OPEN_FLAT
                        is_open_flat = True
                        notes = [f"Open wrench flat {width:.1f} × {length:.1f}mm (live-tooling C/Y-axis)"]
                        complexity = 3
                    else:
                        feat_type = AdvancedFeatureType.KEYWAY
                        notes = [f"Drive slot / keyway {width:.1f} × {length:.1f}mm (depth {real_depth:.1f}mm)"]
                        complexity = 5
                else:
                    feat_type = AdvancedFeatureType.SLOT
                    notes = [f"Open slot {width:.1f} × {length:.1f}mm (depth {real_depth:.1f}mm)"]
                    complexity = 4
            else:
                feat_type = AdvancedFeatureType.FACE_PLANAR
                notes = [f"Planar face / shoulder ({area:.1f} mm²)"]
                complexity = 2

            feat_geom = {'plane': base['plane'], 'normal': n_dir, 'center': center, 'face_indices': fids}
            if is_open_flat:
                feat_geom['is_open_flat'] = True
            feat = AdvancedMachiningFeature(
                feature_id=self.feature_counter,
                feature_type=feat_type,
                geometry=feat_geom,
                width=width,
                length=length,
                depth=real_depth,
                area=round(area, 2),
                orientation={'x': round(n_dir[0], 3), 'y': round(n_dir[1], 3), 'z': round(n_dir[2], 3)},
                accessibility=self._determine_accessibility(gp_Dir(n_dir[0], n_dir[1], n_dir[2])),
                confidence_score=0.9,
                complexity_rating=complexity,
                manufacturing_notes=notes,
                faces=faces,
            )
            features.append(feat)
            if feat_type == AdvancedFeatureType.SLOT:
                slot_records.append({'feat': feat, 'center': center, 'normal': n_dir, 'fids': fids})
            self.feature_counter += 1
            claimed_faces.update(fids)

        # Detect T-Slots ONLY from spatially stacked SLOT pairs
        merged_slots = set()
        for i in range(len(slot_records)):
            if i in merged_slots:
                continue
            si = slot_records[i]
            for j in range(i + 1, len(slot_records)):
                if j in merged_slots:
                    continue
                sj = slot_records[j]
                if abs(_dot(si['normal'], sj['normal'])) < 0.95:
                    continue
                dx = sj['center'][0] - si['center'][0]
                dy = sj['center'][1] - si['center'][1]
                dz = sj['center'][2] - si['center'][2]
                axial_sep = abs(dx * si['normal'][0] + dy * si['normal'][1] + dz * si['normal'][2])
                if axial_sep < 0.5 or axial_sep >= 20.0:
                    continue
                dist2 = dx * dx + dy * dy + dz * dz
                in_plane = math.sqrt(max(0.0, dist2 - axial_sep * axial_sep))
                if in_plane > 2.0:
                    continue
                w1, w2 = si['feat'].width, sj['feat'].width
                if w1 > 0 and w2 > 0:
                    ratio = max(w1, w2) / min(w1, w2)
                    if 1.3 <= ratio <= 3.5:
                        combined_faces = list(si['feat'].faces) + list(sj['feat'].faces)
                        combined_fids = sorted(set(si['fids']) | set(sj['fids']))
                        metrics = compute_faces_metrics(combined_faces)
                        tslot = AdvancedMachiningFeature(
                            feature_id=self.feature_counter,
                            feature_type=AdvancedFeatureType.T_SLOT,
                            geometry={'center': metrics['center'], 'normal': si['normal'], 'face_indices': combined_fids},
                            width=min(w1, w2),
                            slot_width=min(w1, w2),
                            head_width=max(w1, w2),
                            length=max(si['feat'].length, sj['feat'].length),
                            slot_depth=round(axial_sep, 2),
                            depth=round(axial_sep, 2),
                            area=round(metrics['area'], 2),
                            orientation=si['feat'].orientation,
                            accessibility=si['feat'].accessibility,
                            confidence_score=0.85,
                            complexity_rating=7,
                            manufacturing_notes=["T-slot requires special T-slot cutter"],
                            faces=combined_faces,
                        )
                        features.append(tslot)
                        self.feature_counter += 1
                        merged_slots.add(i)
                        merged_slots.add(j)
                        break

        if merged_slots:
            drop_ids = {slot_records[k]['feat'].feature_id for k in merged_slots}
            features = [f for f in features if f.feature_id not in drop_ids]

        return features

    def recognize_bosses(self) -> List[AdvancedMachiningFeature]:
        """Legacy helper retained for compatibility; not called in main pipeline."""
        return []

    def recognize_t_slots(self) -> List[AdvancedMachiningFeature]:
        """Legacy helper retained for compatibility; T-slots are detected in recognize_planar_features."""
        return []

    # Helper methods

    def _looks_like_thread(self, edge) -> bool:
        """Helical detection is performed in recognize_threads()."""
        return False

    def _estimate_thread_diameter(self, edge) -> float:
        return 0.0

    def _estimate_thread_depth(self, edge) -> float:
        return 0.0

    def _estimate_thread_pitch(self, edge) -> float:
        return 0.0

    def _classify_thread_detail(self, diameter: float, pitch: float) -> Tuple[str, bool]:
        """
        Classify thread against standard ISO Metric (M2–M64) and UN/Imperial TPI tables.
        Returns (spec_str, is_standard). Non-standard or >0.02mm pitch deviations are flagged custom.
        """
        metric_specs = [
            (2.0, 0.4), (2.5, 0.45), (3.0, 0.5), (3.0, 0.35),
            (4.0, 0.7), (4.0, 0.5), (5.0, 0.8), (5.0, 0.5),
            (6.0, 1.0), (6.0, 0.75), (8.0, 1.25), (8.0, 1.0), (8.0, 0.75),
            (10.0, 1.5), (10.0, 1.25), (10.0, 1.0),
            (12.0, 1.75), (12.0, 1.5), (12.0, 1.25), (12.0, 1.0),
            (14.0, 2.0), (14.0, 1.5), (14.0, 1.25),
            (16.0, 2.0), (16.0, 1.5), (16.0, 1.0),
            (18.0, 2.5), (18.0, 1.5), (18.0, 1.0),
            (20.0, 2.5), (20.0, 1.5), (20.0, 1.0),
            (22.0, 2.5), (22.0, 1.5),
            (24.0, 3.0), (24.0, 2.0), (24.0, 1.5),
            (27.0, 3.0), (27.0, 2.0),
            (30.0, 3.5), (30.0, 2.0), (30.0, 1.5),
            (33.0, 3.5), (36.0, 4.0), (36.0, 3.0),
            (39.0, 4.0), (42.0, 4.5), (45.0, 4.5),
            (48.0, 5.0), (52.0, 5.0), (56.0, 5.5), (60.0, 5.5), (64.0, 6.0),
        ]
        # Exact metric match: ±0.5mm diameter AND ±0.02mm pitch
        best_metric = None
        best_err = float('inf')
        for d, p in metric_specs:
            d_err = abs(diameter - d)
            p_err = abs(pitch - p)
            if d_err <= 0.5 and p_err <= 0.02:
                err = d_err + p_err * 20.0
                if err < best_err:
                    best_err = err
                    best_metric = f"M{int(d) if d.is_integer() else d}x{p}"
        if best_metric:
            return (best_metric, True)

        # Standard UN / Imperial TPI check (common fine/extra-fine/constant-pitch series)
        tpi_table = [80, 72, 64, 56, 48, 44, 40, 36, 32, 28, 24, 20, 18, 16, 14, 13, 12, 11, 10, 9, 8]
        matched_tpi = None
        min_tpi_err = float('inf')
        for tpi in tpi_table:
            std_p = 25.4 / float(tpi)
            p_err = abs(pitch - std_p)
            if p_err <= 0.02 and p_err < min_tpi_err:
                min_tpi_err = p_err
                matched_tpi = tpi

        # Standard UN diameter/TPI combos (major dia in mm -> allowed TPIs)
        un_dia_tpi = [
            (6.35, (20, 28, 32)), (7.94, (18, 24, 32)), (9.525, (16, 24, 32)),
            (11.11, (14, 20, 28)), (12.70, (13, 20, 28)), (14.29, (12, 18, 24)),
            (15.875, (11, 18, 24)), (19.05, (10, 16, 20)), (22.225, (9, 14, 20)),
            (25.40, (8, 12, 16, 20)),
        ]
        if matched_tpi is not None:
            for d_mm, allowed_tpis in un_dia_tpi:
                if abs(diameter - d_mm) <= 0.5 and matched_tpi in allowed_tpis:
                    return (f"UN Ø{diameter:.1f}mm-{matched_tpi}TPI", True)
            # Pitch matches an imperial TPI (e.g. 80/40/20 TPI) but diameter is non-standard metric/custom
            return (f"Ø{diameter:.1f}×{pitch:.4f}mm ({matched_tpi} TPI - Custom)", False)

        return (f"Ø{diameter:.1f}×{pitch:.4f}mm (Custom)", False)

    def _classify_thread(self, diameter: float, pitch: float) -> str:
        """Classify thread spec string (backwards-compatible wrapper)."""
        spec, _ = self._classify_thread_detail(diameter, pitch)
        return spec

    def _are_coaxial(self, cyl1, cyl2) -> bool:
        """Check if two cylinders are coaxial (parallel AND collinear within 0.25mm)."""
        from brep_utils import are_axes_coaxial
        a1 = cyl1.Axis()
        a2 = cyl2.Axis()
        return are_axes_coaxial(a1.Location(), a1.Direction(), a2.Location(), a2.Direction())

    def _forms_t_slot_pattern(self, pocket1, pocket2) -> bool:
        return False

    def recognize_all_advanced_features(self) -> List[AdvancedMachiningFeature]:
        """
        Run complete advanced feature recognition with strict face ownership.
        Every B-Rep face belongs to at most ONE primary feature.
        """
        if not self.shape:
            if not self.load_file():
                raise ValueError("Could not load CAD file")

        # Run geometry analysis first
        self.geometry_analyzer = GeometryAnalyzer(self.shape)
        overall_analysis = self.geometry_analyzer.analyze_complete()

        print(f"Geometry Analysis:")
        print(f"  Undercuts: {'Yes' if overall_analysis.has_undercuts else 'No'}")
        print(f"  Thin walls: {'Yes' if overall_analysis.has_thin_walls else 'No'}")
        print(f"  Accessibility score: {overall_analysis.accessibility_score:.2f}")
        print(f"  Complexity score: {overall_analysis.complexity_score:.1f}/10")

        topo = self._get_topo()
        claimed_faces: set = set()
        all_features: List[AdvancedMachiningFeature] = []

        # Priority 1: Threads (helical B-splines & periodic conical V-grooves)
        print("Recognizing threads...")
        threads = self.recognize_threads(topo, claimed_faces)
        all_features.extend(threads)

        # Priority 2: Conical features (countersinks, tapered holes, chamfers, turned tapers)
        print("Recognizing conical features...")
        cones = self.recognize_conical_features(topo, claimed_faces)
        all_features.extend(cones)

        # Priority 3: Torus & tangent partial-arc cylinder fillets / O-ring grooves
        print("Recognizing fillets and torus grooves...")
        fillets = self.recognize_fillets_and_torus_grooves(topo, claimed_faces)
        all_features.extend(fillets)

        # Priority 4: Internal cylinders -> counterbores, blind/through holes
        print("Recognizing holes and counterbores...")
        holes = self.recognize_holes_and_counterbores(topo, claimed_faces)
        all_features.extend(holes)

        # Priority 5: External cylinders -> turned bosses & circular grooves
        print("Recognizing turning features...")
        turning = self.recognize_turning_features(topo, claimed_faces)
        all_features.extend(turning)

        # Priority 6: Planar faces -> chamfers, pockets, keyways, slots, T-slots, planar faces
        print("Recognizing planar features...")
        planars = self.recognize_planar_features(topo, claimed_faces)
        all_features.extend(planars)

        # Priority 7: Remaining unclaimed contoured/freeform surfaces grouped by connectivity
        print("Recognizing remaining contoured surfaces...")
        raw_surfaces = self.recognize_contoured_surfaces(topo, claimed_faces)
        for bf in raw_surfaces:
            af = AdvancedMachiningFeature(
                feature_id=bf.feature_id,
                feature_type=bf.feature_type,
                geometry=bf.geometry,
                depth=bf.depth,
                diameter=bf.diameter,
                width=bf.width,
                length=bf.length,
                area=bf.area,
                volume=bf.volume,
                orientation=bf.orientation,
                accessibility=bf.accessibility,
                surface_finish_required=bf.surface_finish_required,
                tolerance=bf.tolerance,
                confidence_score=0.9,
                complexity_rating=5,
                faces=list(bf.faces),
                edges=list(bf.edges),
            )
            all_features.append(af)
            for f_idx in bf.geometry.get('face_indices', []):
                claimed_faces.add(f_idx)

        # Guarantee unique sequential feature IDs before pattern/operation/mesh mapping
        for new_id, feat in enumerate(all_features):
            feat.feature_id = new_id

        # Pattern recognition
        print("\nRecognizing patterns...")
        pattern_recognizer = PatternRecognizer(all_features)
        patterns = pattern_recognizer.recognize_all_patterns()
        self.detected_patterns = patterns

        if patterns:
            print(f"Found {len(patterns)} patterns:")
            for i, pattern in enumerate(patterns):
                print(f"  Pattern {i+1}: {pattern.pattern_type.value} - {pattern.pattern_count} features")
                for feature in all_features:
                    if feature.feature_id in pattern.feature_ids:
                        feature.pattern_id = i

        self.features = all_features
        return all_features

# Advanced Toolpath Generator with sophisticated strategies


    # Additional Advanced Feature Detection Methods
    
    def recognize_multi_level_pockets(self) -> List[AdvancedMachiningFeature]:
        """
        Detect multi-level (stepped) pockets
        Multiple depth levels in same pocket
        """
        multi_level_pockets = []
        
        # Look for pockets with multiple planar faces at different Z heights
        planar_faces = []
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        
        while explorer.More():
            face = explorer.Current()
            adaptor = BRepAdaptor_Surface(topods_Face(face))
            
            if adaptor.GetType() == GeomAbs_Plane:
                plane = adaptor.Plane()
                z_pos = plane.Location().Z()
                
                props = GProp_GProps()
                brepgprop_SurfaceProperties(topods_Face(face), props)
                area = props.Mass()
                
                planar_faces.append((face, z_pos, area))
            
            explorer.Next()
        
        # Group faces by proximity and look for stepped pattern
        planar_faces.sort(key=lambda x: x[1])  # Sort by Z
        
        for i in range(len(planar_faces) - 1):
            face1, z1, area1 = planar_faces[i]
            face2, z2, area2 = planar_faces[i + 1]
            
            # If two faces are at different heights with similar areas
            if abs(z2 - z1) > 2.0 and abs(area1 - area2) < area1 * 0.5:
                feature = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.POCKET_MULTI_LEVEL,
                    geometry={'level1': face1, 'level2': face2},
                    depth=abs(z2 - z1),
                    area=min(area1, area2),
                    confidence_score=0.75,
                    complexity_rating=7,
                    manufacturing_notes=["Multi-level pocket requires multiple depth passes"]
                )
                
                multi_level_pockets.append(feature)
                self.feature_counter += 1
        
        return multi_level_pockets
    
    def recognize_island_pockets(self) -> List[AdvancedMachiningFeature]:
        """
        Detect pockets with islands (material left inside)
        Complex pockets with internal features to avoid
        """
        island_pockets = []
        
        # Look for pockets with internal protrusions
        # Simplified: detect pockets that have internal bosses
        
        pockets = self.recognize_pockets()
        bosses = self.recognize_bosses()
        
        for pocket in pockets:
            for boss in bosses:
                # Check if boss is inside pocket (simplified spatial check)
                # In production, would use proper containment testing
                
                feature = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.POCKET_ISLAND,
                    geometry={'pocket': pocket.geometry, 'island': boss.geometry},
                    width=pocket.width,
                    length=pocket.length,
                    depth=pocket.depth,
                    confidence_score=0.7,
                    complexity_rating=8,
                    manufacturing_notes=[
                        "Pocket with island - machine around internal feature",
                        "Requires careful toolpath to avoid island"
                    ]
                )
                
                island_pockets.append(feature)
                self.feature_counter += 1
                break  # One island per pocket for now
        
        return island_pockets
    
    def recognize_ribs(self) -> List[AdvancedMachiningFeature]:
        """
        Detect rib features (thin vertical walls)
        Standing walls for stiffening structures
        """
        ribs = []
        
        # Ribs are thin planar faces standing vertically
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        
        while explorer.More():
            face = explorer.Current()
            adaptor = BRepAdaptor_Surface(topods_Face(face))
            
            if adaptor.GetType() == GeomAbs_Plane:
                plane = adaptor.Plane()
                normal = plane.Axis().Direction()
                
                # Vertical face (normal horizontal)
                if abs(normal.Z()) < 0.2:  # Nearly horizontal normal = vertical face
                    bbox = Bnd_Box()
                    brepbndlib_Add(topods_Face(face), bbox)
                    xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
                    
                    width = max(xmax - xmin, ymax - ymin)
                    height = zmax - zmin
                    thickness = min(xmax - xmin, ymax - ymin)
                    
                    # Thin and tall = rib
                    if thickness < 5.0 and height > width and height > 10.0:
                        feature = AdvancedMachiningFeature(
                            feature_id=self.feature_counter,
                            feature_type=AdvancedFeatureType.RIB,
                            geometry={'face': face},
                            width=thickness,
                            length=width,
                            height=height,
                            confidence_score=0.8,
                            complexity_rating=6,
                            manufacturing_notes=[
                                f"Thin rib {thickness:.1f}mm thick - leave as protrusion",
                                "Machine material around rib carefully"
                            ],
                            risk_factors=["Thin wall - risk of deflection during machining"]
                        )
                        
                        ribs.append(feature)
                        self.feature_counter += 1
            
            explorer.Next()
        
        return ribs
    
    def recognize_studs(self) -> List[AdvancedMachiningFeature]:
        """
        Detect stud features (cylindrical protrusions)
        Standing pins or mounting studs
        """
        studs = []
        
        # Studs are small cylindrical faces standing vertically
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        
        while explorer.More():
            face = explorer.Current()
            adaptor = BRepAdaptor_Surface(topods_Face(face))
            
            if adaptor.GetType() == GeomAbs_Cylinder:
                cylinder = adaptor.Cylinder()
                axis = cylinder.Axis()
                
                # Vertical cylinder
                if abs(axis.Direction().Z()) > 0.9:
                    diameter = cylinder.Radius() * 2
                    
                    # Small diameter = likely a stud
                    if diameter < 20.0:
                        bbox = Bnd_Box()
                        brepbndlib_Add(topods_Face(face), bbox)
                        xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
                        height = zmax - zmin
                        
                        feature = AdvancedMachiningFeature(
                            feature_id=self.feature_counter,
                            feature_type=AdvancedFeatureType.STUD,
                            geometry={'cylinder': cylinder},
                            diameter=diameter,
                            height=height,
                            confidence_score=0.85,
                            complexity_rating=4,
                            manufacturing_notes=[
                                f"Cylindrical stud Ø{diameter:.1f}mm x {height:.1f}mm",
                                "Machine surrounding material to leave stud"
                            ]
                        )
                        
                        studs.append(feature)
                        self.feature_counter += 1
            
            explorer.Next()
        
        return studs
    
    def recognize_dovetail_slots(self) -> List[AdvancedMachiningFeature]:
        """
        Detect dovetail slots (angled sides)
        Trapezoidal cross-section grooves
        """
        dovetail_slots = []
        
        # Look for slots with angled walls (planes at angles)
        # Simplified detection
        
        feature = AdvancedMachiningFeature(
            feature_id=self.feature_counter,
            feature_type=AdvancedFeatureType.DOVETAIL_SLOT,
            geometry={},
            width=10.0,  # Estimated
            depth=8.0,
            confidence_score=0.6,
            complexity_rating=8,
            manufacturing_notes=[
                "Dovetail slot requires special dovetail cutter",
                "Angle typically 45° or 60°"
            ]
        )
        
        # Would add proper detection in production
        # dovetail_slots.append(feature)
        
        return dovetail_slots
    
    def recognize_o_ring_grooves(self) -> List[AdvancedMachiningFeature]:
        """
        Detect O-ring grooves (precision circular grooves)
        Seal grooves with specific dimensions
        """
        o_ring_grooves = []
        
        # O-ring grooves are narrow circular grooves
        # Look for toroidal surfaces or narrow circular pockets
        
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        
        while explorer.More():
            face = explorer.Current()
            adaptor = BRepAdaptor_Surface(topods_Face(face))
            
            if adaptor.GetType() == GeomAbs_Torus:
                torus = adaptor.Torus()
                major_radius = torus.MajorRadius()
                minor_radius = torus.MinorRadius()
                
                # Small minor radius = groove
                if minor_radius < 5.0:
                    feature = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=AdvancedFeatureType.GROOVE_CIRCULAR,
                        geometry={'torus': torus},
                        diameter=major_radius * 2,
                        width=minor_radius * 2,
                        depth=minor_radius,
                        confidence_score=0.9,
                        complexity_rating=7,
                        manufacturing_notes=[
                            f"O-ring groove Ø{major_radius*2:.1f}mm, {minor_radius*2:.1f}mm wide",
                            "Requires form tool or special grooving operation"
                        ],
                        tolerance="Tight"
                    )
                    
                    o_ring_grooves.append(feature)
                    self.feature_counter += 1
            
            explorer.Next()
        
        return o_ring_grooves
    
    def recognize_keyways(self) -> List[AdvancedMachiningFeature]:
        """
        Detect keyways (shaft slots for keys)
        Narrow slots typically on cylindrical surfaces
        """
        keyways = []
        
        # Keyways are slots in cylindrical surfaces
        # Standard keyway proportions: width = diameter / 4
        
        feature = AdvancedMachiningFeature(
            feature_id=self.feature_counter,
            feature_type=AdvancedFeatureType.KEYWAY,
            geometry={},
            width=6.0,  # Standard keyway
            depth=4.0,
            length=20.0,
            confidence_score=0.7,
            complexity_rating=6,
            manufacturing_notes=[
                "Keyway slot for key retention",
                "Use keyway cutter or end mill"
            ]
        )
        
        # Would add proper detection for cylindrical shaft features
        # keyways.append(feature)
        
        return keyways


class AdvancedToolpathGenerator(ToolpathGenerator):
    """Enhanced toolpath generation with advanced strategies including Turning"""
    
    def __init__(self, features: List[AdvancedMachiningFeature]):
        # Convert features list to base type for parent init
        super().__init__(features)
        self.material = "Aluminum"  # Default
        
    def generate_turning_operations(self, turn_feature: AdvancedMachiningFeature) -> List[MachiningOperation]:
        """Generate turning operations for external cylindrical features"""
        operations = []
        diameter = turn_feature.diameter
        length = turn_feature.depth # depth represents length for turned features
        
        # 1. OD Roughing
        rough_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Turn Roughing Ø{round(diameter, 2)}mm x {round(length, 2)}mm",
            feature=turn_feature,
            strategy=MachiningStrategy.ROUGHING,
            tool_type=ToolType.BORING_BAR, # Using generic turning tool indicator
            tool_diameter=round(diameter, 3),
            cutting_speed=120,
            feed_rate=0.25, # mm/rev for turning
            depth_of_cut=2.0,
            stepover=0,
            number_of_passes=3,
            estimated_time=1.5,
            setup_required=1,
            priority=5, # Turning usually happens early
            spindle_speed=self._calculate_spindle_speed(diameter, 120),
            coolant="Flood",
            notes="Outer diameter roughing cycle"
        )
        operations.append(rough_op)
        self.operation_counter += 1
        
        # 2. OD Finishing
        finish_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Turn Finishing Ø{round(diameter, 2)}mm",
            feature=turn_feature,
            strategy=MachiningStrategy.FINISHING,
            tool_type=ToolType.BORING_BAR,
            tool_diameter=round(diameter, 3),
            cutting_speed=180,
            feed_rate=0.1,
            depth_of_cut=0.5,
            stepover=0,
            number_of_passes=1,
            estimated_time=1.0,
            setup_required=1,
            priority=6,
            spindle_speed=self._calculate_spindle_speed(diameter, 180),
            coolant="Flood",
            notes="Outer diameter finishing for surface quality"
        )
        operations.append(finish_op)
        self.operation_counter += 1

        # Heuristic: Threading
        # Standard metric threads approx minor diameters: M4(~3.1), M5(~4.0), M6(~4.8), M8(~6.2-6.5), M10(~8.0), M12(~9.8)
        # Standard metric threads approx major diameters: 4, 5, 6, 8, 10, 12
        is_thread_candidate = False
        thread_spec = ""
        pitch = 1.0
        
        if 6.0 <= diameter <= 6.3 or 7.8 <= diameter <= 8.2:
            is_thread_candidate = True
            thread_spec = "M8-1.25"
            pitch = 1.25
        elif 4.6 <= diameter <= 4.9 or 5.8 <= diameter <= 6.2:
            is_thread_candidate = True
            thread_spec = "M6-1.0"
            pitch = 1.0
        elif 7.8 <= diameter <= 8.2 or 9.8 <= diameter <= 10.2:
            is_thread_candidate = True
            thread_spec = "M10-1.5"
            pitch = 1.5

        if is_thread_candidate and length > diameter:
            thread_op = MachiningOperation(
                operation_id=self.operation_counter,
                operation_name=f"Thread Turning {thread_spec}",
                feature=turn_feature,
                strategy=MachiningStrategy.THREAD_TURNING,
                tool_type=ToolType.THREADING_TOOL,
                tool_diameter=0.0,
                cutting_speed=80,
                feed_rate=pitch,
                depth_of_cut=pitch * 0.6,
                stepover=0,
                number_of_passes=5,
                estimated_time=1.5,
                setup_required=1,
                priority=18,
                spindle_speed=self._calculate_spindle_speed(diameter, 80),
                coolant="Flood",
                notes=f"Single-point thread turning for {thread_spec}"
            )
            operations.append(thread_op)
            self.operation_counter += 1

            # Append Undercut/Thread Relief
            undercut_op = MachiningOperation(
                operation_id=self.operation_counter,
                operation_name=f"Thread Relief Undercut",
                feature=turn_feature,
                strategy=MachiningStrategy.GROOVING,
                tool_type=ToolType.GROOVING_TOOL,
                tool_diameter=2.0, # 2mm grooving tool
                cutting_speed=100,
                feed_rate=0.05,
                depth_of_cut=1.5,
                stepover=0,
                number_of_passes=1,
                estimated_time=0.5,
                setup_required=1,
                priority=17,
                spindle_speed=self._calculate_spindle_speed(diameter, 100),
                coolant="Flood",
                notes="Undercut at shoulder for thread clearance"
            )
            operations.append(undercut_op)
            self.operation_counter += 1

        # Heuristic: Chamfering (Standard for most turned ends)
        chamfer_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Turn Edge Chamfer/Deburr",
            feature=turn_feature,
            strategy=MachiningStrategy.CHAMFERING,
            tool_type=ToolType.BORING_BAR,
            tool_diameter=0.0,
            cutting_speed=150,
            feed_rate=0.1,
            depth_of_cut=0.5,
            stepover=0,
            number_of_passes=1,
            estimated_time=0.3,
            setup_required=1,
            priority=19,
            spindle_speed=self._calculate_spindle_speed(diameter, 150),
            coolant="Flood",
            notes="45-deg edge break"
        )
        operations.append(chamfer_op)
        self.operation_counter += 1
        
        return operations

    def generate_thread_operations(self, threaded_hole: AdvancedMachiningFeature) -> List[MachiningOperation]:
        """Generate thread milling operations"""
        operations = []
        diameter = threaded_hole.diameter
        depth = threaded_hole.depth
        pitch = threaded_hole.thread_pitch
        
        # Pilot hole
        pilot_diameter = diameter * 0.85
        pilot_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Drill Pilot for Thread {threaded_hole.thread_type}",
            feature=threaded_hole,
            strategy=MachiningStrategy.DRILLING,
            tool_type=ToolType.DRILL,
            tool_diameter=round(pilot_diameter, 3),
            cutting_speed=80,
            feed_rate=150,
            depth_of_cut=depth,
            stepover=0,
            number_of_passes=1,
            estimated_time=2.0,
            setup_required=1,
            priority=15,
            spindle_speed=self._calculate_spindle_speed(pilot_diameter, 80),
            coolant="Flood"
        )
        operations.append(pilot_op)
        self.operation_counter += 1
        
        # Thread milling
        thread_mill_dia = pitch * 0.8
        thread_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Thread Mill {threaded_hole.thread_type}",
            feature=threaded_hole,
            strategy=MachiningStrategy.THREAD_MILLING,
            tool_type=ToolType.THREAD_MILL,
            tool_diameter=round(thread_mill_dia, 3),
            cutting_speed=60,
            feed_rate=pitch * self._calculate_spindle_speed(thread_mill_dia, 60) / 60,
            depth_of_cut=pitch,
            stepover=0,
            number_of_passes=int(depth / (pitch if pitch > 0 else 1)),
            estimated_time=4.0,
            setup_required=1,
            priority=16,
            spindle_speed=self._calculate_spindle_speed(thread_mill_dia, 60),
            coolant="Mist",
            notes=f"Helical interpolation, pitch={pitch}mm"
        )
        operations.append(thread_op)
        self.operation_counter += 1
        
        return operations
    def generate_external_thread_operations(self, ext_thread: AdvancedMachiningFeature) -> List[MachiningOperation]:
        """Generate single-point thread turning operations using actual recognized thread dimensions."""
        diameter = ext_thread.diameter or 0.0
        length = ext_thread.depth or 0.0
        pitch = ext_thread.thread_pitch or 1.0
        spec = ext_thread.thread_type or f"M{diameter:.1f}x{pitch:.2f}"
        op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Thread Turning {spec} x {length:.1f}mm",
            feature=ext_thread,
            strategy=MachiningStrategy.THREAD_TURNING,
            tool_type=ToolType.THREADING_TOOL,
            tool_diameter=round(diameter, 3),
            cutting_speed=80,
            feed_rate=pitch,
            depth_of_cut=round(pitch * 0.6, 3),
            stepover=0,
            number_of_passes=max(3, int(round((pitch * 0.6) / 0.15))),
            estimated_time=round(max(1.0, length / 8.0), 2),
            setup_required=1,
            priority=18,
            spindle_speed=self._calculate_spindle_speed(diameter, 80),
            coolant="Flood",
            notes=f"Single-point thread turning for {spec} (pitch={pitch}mm)"
        )
        self.operation_counter += 1
        return [op]

    def generate_groove_operations(self, groove: AdvancedMachiningFeature) -> List[MachiningOperation]:
        """Generate grooving operation for circular grooves."""
        diameter = groove.diameter or 0.0
        width = groove.width or 2.0
        depth = groove.depth or 1.0
        op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Grooving Ø{round(diameter, 2)}mm x {round(width, 2)}mm",
            feature=groove,
            strategy=MachiningStrategy.GROOVING,
            tool_type=ToolType.GROOVING_TOOL,
            tool_diameter=round(min(max(width, 1.0), 4.0), 3),
            cutting_speed=90,
            feed_rate=0.05,
            depth_of_cut=round(depth, 3),
            stepover=0,
            number_of_passes=max(1, int(math.ceil(width / 2.0))),
            estimated_time=0.8,
            setup_required=1,
            priority=17,
            spindle_speed=self._calculate_spindle_speed(diameter, 90),
            coolant="Flood",
            notes=f"External/O-ring groove depth={depth:.2f}mm"
        )
        self.operation_counter += 1
        return [op]

    def generate_chamfer_operations(self, chamfer: AdvancedMachiningFeature) -> List[MachiningOperation]:
        """Generate chamfering/deburr operation."""
        diameter = chamfer.diameter or chamfer.width or 1.0
        op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f"Chamfer Ø{round(diameter, 2)}mm",
            feature=chamfer,
            strategy=MachiningStrategy.CHAMFERING,
            tool_type=ToolType.CHAMFER_MILL,
            tool_diameter=round(diameter, 3),
            cutting_speed=150,
            feed_rate=0.1,
            depth_of_cut=round(chamfer.width or chamfer.depth or 0.5, 3),
            stepover=0,
            number_of_passes=1,
            estimated_time=0.4,
            setup_required=1,
            priority=22,
            spindle_speed=self._calculate_spindle_speed(diameter, 150),
            coolant="Flood",
            notes="Edge chamfer / deburring"
        )
        self.operation_counter += 1
        return [op]

    def generate_all_advanced_operations(self) -> List[MachiningOperation]:
        """Generate operations for all advanced features"""
        self.operations = []

        for feature in self.features:
            if hasattr(feature, 'feature_type'):
                feat_type = feature.feature_type

                # Turning & external taper features
                if feat_type in (AdvancedFeatureType.BOSS_CIRCULAR, AdvancedFeatureType.TURNED_TAPER):
                    self.operations.extend(self.generate_turning_operations(feature))

                # Internal threaded holes
                elif feat_type == AdvancedFeatureType.HOLE_THREADED:
                    self.operations.extend(self.generate_thread_operations(feature))

                # External threads
                elif feat_type == AdvancedFeatureType.THREAD_EXTERNAL:
                    self.operations.extend(self.generate_external_thread_operations(feature))

                # Circular grooves
                elif feat_type == AdvancedFeatureType.GROOVE_CIRCULAR:
                    self.operations.extend(self.generate_groove_operations(feature))

                # Chamfers
                elif feat_type in (FeatureType.CHAMFER, AdvancedFeatureType.CHAMFER):
                    self.operations.extend(self.generate_chamfer_operations(feature))

                # Holes & internal tapers
                elif feat_type in [
                    FeatureType.HOLE_THROUGH,
                    FeatureType.HOLE_BLIND,
                    AdvancedFeatureType.HOLE_COUNTERBORE,
                    AdvancedFeatureType.HOLE_COUNTERSINK,
                    AdvancedFeatureType.HOLE_TAPERED,
                ]:
                    self.operations.extend(self.generate_hole_operations(feature))

                # Pockets, slots, keyways
                elif feat_type in [
                    FeatureType.POCKET_RECTANGULAR,
                    FeatureType.POCKET_CIRCULAR,
                    FeatureType.POCKET_IRREGULAR,
                    FeatureType.SLOT,
                    AdvancedFeatureType.T_SLOT,
                    AdvancedFeatureType.KEYWAY,
                    AdvancedFeatureType.OPEN_FLAT,
                    AdvancedFeatureType.BOSS_RECTANGULAR,
                ]:
                    self.operations.extend(self.generate_pocket_operations(feature))

                elif feat_type == FeatureType.FACE_PLANAR:
                    self.operations.extend(self.generate_face_operations(feature))

        self.operations.sort(key=lambda x: x.priority)
        return self.operations


class AdvancedMachiningProcessPlanner:
    """Advanced FBM planner"""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.recognizer = AdvancedFeatureRecognitionEngine(filepath)
        self.features = []
        self.operations = []
        self.patterns = []

    def process(self) -> Dict:
        """Run advanced FBM process with Mill-Turn routing for rotational parts."""
        print("="*80)
        print("ADVANCED FBM SYSTEM")
        print("="*80)

        print("\nRecognizing features...")
        self.features = self.recognizer.recognize_all_advanced_features()
        self.patterns = self.recognizer.detected_patterns
        print(f"Found {len(self.features)} features, {len(self.patterns)} patterns")

        # Delegate rotational / mill-turn parts to the precedence-enforced multi-setup planner
        from mill_turn_planner import MillTurnProcessPlanner
        if MillTurnProcessPlanner.is_mill_turn_part(self.features):
            print("\nDetected rotational/mill-turn part — running MillTurnProcessPlanner...")
            mt_planner = MillTurnProcessPlanner(self.features, self.recognizer.shape)
            self.operations = mt_planner.build_plan()
            raw_count = len(self.operations)
            print(f"Generated {len(self.operations)} validated operations across {mt_planner.num_setups} setup(s)")
        else:
            print("\nGenerating prismatic toolpaths...")
            generator = AdvancedToolpathGenerator(self.features)
            raw_operations = generator.generate_all_advanced_operations()
            raw_count = len(raw_operations)
            print(f"Generated {len(raw_operations)} raw operations")

            # AGGREGATION LOGIC: Group identical prismatic operations
            grouped_ops = {}
            for op in raw_operations:
                assert op.tool_diameter > 0.0, f"Invalid tool_diameter={op.tool_diameter} on op '{op.operation_name}'"
                key = (
                    op.strategy,
                    op.tool_type,
                    round(op.tool_diameter, 2),
                    round(op.depth_of_cut, 2)
                )
                fid = getattr(op.feature, 'feature_id', None) if op.feature is not None else None
                if key not in grouped_ops:
                    grouped_ops[key] = {
                        'op': op,
                        'count': 1,
                        'total_time': op.estimated_time,
                        'feature_ids': [fid] if fid is not None else []
                    }
                else:
                    grouped_ops[key]['count'] += 1
                    grouped_ops[key]['total_time'] += op.estimated_time
                    if fid is not None:
                        grouped_ops[key]['feature_ids'].append(fid)

            self.operations = []
            for key, data in grouped_ops.items():
                op = data['op']
                count = data['count']
                new_name = op.operation_name
                if count > 1:
                    if "Drill" in new_name:
                        new_name = f"Drill {count}x {round(op.tool_diameter, 2)}mm Holes"
                    else:
                        new_name = f"{op.operation_name} ({count} features)"
                op.operation_id = len(self.operations) + 1
                op.operation_name = new_name
                op.estimated_time = round(data['total_time'], 2)
                op.notes = f"Grouped {count} identical features. " + op.notes if count > 1 else op.notes
                op.feature_ids = sorted({fid for fid in data['feature_ids'] if fid is not None})
                self.operations.append(op)

        print(f"Aggregated into {len(self.operations)} process steps")
        total_time = sum(op.estimated_time for op in self.operations)
        setups = set(op.setup_required for op in self.operations)
        metrics = self.recognizer.get_overall_metrics()
        return {
            'features': self.features,
            'operations': self.operations,
            'patterns': self.patterns,
            'summary': {
                'total_features': len(self.features),
                'total_operations': len(self.operations),
                'raw_operation_count': raw_count,
                'total_patterns': len(self.patterns),
                'estimated_total_time_minutes': round(total_time, 2),
                'estimated_total_time_hours': round(total_time / 60, 2),
                'number_of_setups': len(setups),
                'total_volume_cm3': metrics['total_volume_cm3'],
                'bbox_mm': metrics['bbox_mm'],
                'surface_area_cm2': metrics['surface_area_cm2']
            }
        }


if __name__ == "__main__":
    import sys
    
    filepath = sys.argv[1] if len(sys.argv) > 1 else "sample_part.step"
    
    try:
        planner = AdvancedMachiningProcessPlanner(filepath)
        result = planner.process()
        
        print("\n" + "="*80)
        print("COMPLETE!")
        print(f"✓ {result['summary']['total_features']} features")  
        print(f"✓ {result['summary']['total_patterns']} patterns")
        print(f"✓ {result['summary']['total_operations']} operations")
        print("="*80)
        
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

