"""
Physics-Based Mill-Turn Process Planner.

Automatically detects rotational/mill-turn parts, partitions opposing-end
features into 1 or 2 setups (Main Spindle + Sub-Spindle / Soft Jaws), enforces
strict OD vs. ID tool separation, consolidates coaxial turning & chamfer passes,
deduplicates/merges coaxial drills, routes internal/external tapers and modeled
threads properly, applies rigid live-tooling milling for open flats, and sorts
every setup strictly by a physical machining precedence DAG (Stages 10–110).

Zero part-specific hardcoding — all decisions derive from B-Rep feature geometry.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from FBM_core import FeatureType, MachiningOperation, MachiningStrategy, ToolType
from material_database import MaterialCuttingProfile, material_db


def _ftype_str(feat: Any) -> str:
    ft = getattr(feat, "feature_type", None)
    return ft.value if hasattr(ft, "value") else str(ft or "")


def _to_xyz(obj: Any) -> Optional[Tuple[float, float, float]]:
    if obj is None:
        return None
    if isinstance(obj, (tuple, list)) and len(obj) >= 3:
        return (float(obj[0]), float(obj[1]), float(obj[2]))
    if isinstance(obj, dict) and all(k in obj for k in ("x", "y", "z")):
        return (float(obj["x"]), float(obj["y"]), float(obj["z"]))
    if hasattr(obj, "X") and hasattr(obj, "Y") and hasattr(obj, "Z"):
        return (float(obj.X()), float(obj.Y()), float(obj.Z()))
    return None


def _dot(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _canon(v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        return (0.0, 0.0, 1.0)
    x, y, z = v[0] / length, v[1] / length, v[2] / length
    for c in (x, y, z):
        if abs(c) > 1e-6:
            return (-x, -y, -z) if c < 0 else (x, y, z)
    return (x, y, z)


def _cross_norm(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    cx = a[1] * b[2] - a[2] * b[1]
    cy = a[2] * b[0] - a[0] * b[2]
    cz = a[0] * b[1] - a[1] * b[0]
    return math.sqrt(cx * cx + cy * cy + cz * cz)


def _spindle_speed(diameter_mm: float, vc_m_min: float) -> float:
    d = max(float(diameter_mm or 0.0), 0.5)
    return round(min((vc_m_min * 1000.0) / (math.pi * d), 18000.0), 0)


_EXTERNAL_REVOLVED_TYPES = {
    "Circular Boss",
    "Turned Taper",
    "External Thread",
    "Circular Groove (O-Ring)",
}

_INTERNAL_AXIAL_TYPES = {
    "Through Hole",
    "Blind Hole",
    "Counterbore Hole",
    "Countersink Hole",
    "Tapered Hole",
    "Threaded Hole",
}

_MILLED_TYPES = {
    "Open Flat",
    "Keyway",
    "Slot",
    "T-Slot",
    "Rectangular Pocket",
    "Circular Pocket",
    "Irregular Pocket",
}

_OD_ONLY_TOOLS = {
    ToolType.OD_ROUGHING_TOOL,
    ToolType.OD_FINISHING_TOOL,
    ToolType.OD_THREADING_INSERT,
    ToolType.GROOVING_TOOL,
    ToolType.PARTING_TOOL,
}


class MillTurnProcessPlanner:
    """General, precedence-enforced mill-turn process planner."""

    def __init__(self, features: Sequence[Any], shape: Any = None, material: Optional[Any] = None):
        self.features: List[Any] = list(features)
        self.shape = shape
        self.profile: MaterialCuttingProfile = material_db.get_machining_profile(material)
        self.material_name: str = self.profile.material_name
        self.op_counter = 0
        self.axis_loc: Tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.axis_dir: Tuple[float, float, float] = (0.0, 0.0, 1.0)
        self.t_start: float = 0.0
        self.t_end: float = 0.0
        self.part_length: float = 0.0
        self.max_od: float = 0.0
        self.num_setups: int = 1
        self.meta: Dict[int, Dict[str, Any]] = {}

    @classmethod
    def detect_rotational_axis(
        cls, features: Sequence[Any]
    ) -> Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float]]]:
        """
        Identify dominant spindle axis weighted by surface area of external revolved features.
        Returns (axis_loc, axis_dir) if part qualifies as rotational/mill-turn, else None.
        """
        ext_feats = [f for f in features if _ftype_str(f) in _EXTERNAL_REVOLVED_TYPES]
        if not ext_feats:
            return None

        total_area = sum(max(float(getattr(f, "area", 0.0) or 0.0), 0.0) for f in features)
        clusters: List[Dict[str, Any]] = []

        for f in ext_feats:
            geom = getattr(f, "geometry", None) or {}
            center = _to_xyz(geom.get("center"))
            axis = _to_xyz(geom.get("axis")) or _to_xyz(getattr(f, "orientation", None))
            if center is None or axis is None:
                continue
            adir = _canon(axis)
            area = max(float(getattr(f, "area", 0.0) or 0.0), 1.0)
            matched = None
            for cl in clusters:
                if abs(_dot(adir, cl["dir"])) < 0.99:
                    continue
                diff = (center[0] - cl["loc"][0], center[1] - cl["loc"][1], center[2] - cl["loc"][2])
                if _cross_norm(diff, cl["dir"]) <= 0.5:
                    matched = cl
                    break
            if matched is None:
                clusters.append({"loc": center, "dir": adir, "area": area, "count": 1})
            else:
                matched["area"] += area
                matched["count"] += 1

        if not clusters:
            return None

        best = max(clusters, key=lambda c: (c["area"], c["count"]))
        area_ratio = (best["area"] / total_area) if total_area > 0 else 0.0
        if best["count"] >= 2 or area_ratio >= 0.25:
            return (best["loc"], best["dir"])
        return None

    @classmethod
    def is_mill_turn_part(cls, features: Sequence[Any]) -> bool:
        return cls.detect_rotational_axis(features) is not None

    def _project_point(self, p: Tuple[float, float, float]) -> float:
        return (
            (p[0] - self.axis_loc[0]) * self.axis_dir[0]
            + (p[1] - self.axis_loc[1]) * self.axis_dir[1]
            + (p[2] - self.axis_loc[2]) * self.axis_dir[2]
        )

    def _analyze_features_on_axis(self) -> None:
        """Compute axial span [t0, t1], coaxial/radial flag, and global part envelope."""
        t_vals: List[float] = []
        max_od = 0.0

        # Also check shape bounding box for true overall length & OD
        if self.shape is not None:
            try:
                from OCC.Core.Bnd import Bnd_Box
                from OCC.Core.BRepBndLib import brepbndlib

                bbox = Bnd_Box()
                brepbndlib.Add(self.shape, bbox)
                x0, y0, z0, x1, y1, z1 = bbox.Get()
                corners = [
                    (x, y, z)
                    for x in (x0, x1)
                    for y in (y0, y1)
                    for z in (z0, z1)
                ]
                proj = [self._project_point(c) for c in corners]
                t_vals.extend(proj)
            except Exception:
                pass

        for idx, f in enumerate(self.features):
            fid = getattr(f, "feature_id", idx)
            ft = _ftype_str(f)
            geom = getattr(f, "geometry", None) or {}
            center = _to_xyz(geom.get("center")) or (0.0, 0.0, 0.0)
            f_axis = _to_xyz(geom.get("axis")) or _to_xyz(getattr(f, "orientation", None))
            t_center = self._project_point(center)

            is_coaxial = False
            is_radial = False
            if f_axis is not None:
                f_dir = _canon(f_axis)
                dp = abs(_dot(f_dir, self.axis_dir))
                if dp > 0.95:
                    # Also ensure collinearity within 1.0mm
                    diff = (
                        center[0] - self.axis_loc[0],
                        center[1] - self.axis_loc[1],
                        center[2] - self.axis_loc[2],
                    )
                    if _cross_norm(diff, self.axis_dir) <= 1.0:
                        is_coaxial = True
                elif dp < 0.25:
                    is_radial = True

            # Determine axial span [t0, t1] along spindle axis
            t0 = t1 = t_center
            half_len = 0.0
            if is_coaxial:
                length_val = float(getattr(f, "depth", 0.0) or 0.0)
                if ft in ("Circular Groove (O-Ring)",):
                    length_val = float(getattr(f, "width", 0.0) or length_val)
                half_len = 0.5 * length_val
                t0, t1 = t_center - half_len, t_center + half_len
            elif ft in ("Open Flat", "Keyway", "Slot", "T-Slot"):
                # Span from faces bbox if available, else length/width
                span_est = float(getattr(f, "length", 0.0) or getattr(f, "width", 0.0) or 0.0)
                half_len = 0.5 * span_est
                t0, t1 = t_center - half_len, t_center + half_len
            elif is_radial:
                r_rad = 0.5 * float(getattr(f, "diameter", 0.0) or 0.0)
                t0, t1 = t_center - r_rad, t_center + r_rad

            if ft in _EXTERNAL_REVOLVED_TYPES or ft == "Chamfer":
                d = float(getattr(f, "diameter", 0.0) or 0.0)
                if is_coaxial and d > max_od:
                    max_od = d

            t_vals.extend([t0, t1])
            self.meta[fid] = {
                "feat": f,
                "fid": fid,
                "ftype": ft,
                "center": center,
                "t_center": t_center,
                "t0": t0,
                "t1": t1,
                "is_coaxial": is_coaxial,
                "is_radial": is_radial,
                "diameter": float(getattr(f, "diameter", 0.0) or 0.0),
                "depth": float(getattr(f, "depth", 0.0) or 0.0),
                "width": float(getattr(f, "width", 0.0) or 0.0),
                "area": float(getattr(f, "area", 0.0) or 0.0),
                "is_external": bool(geom.get("is_external", ft in _EXTERNAL_REVOLVED_TYPES)),
            }

        if t_vals:
            self.t_start = min(t_vals)
            self.t_end = max(t_vals)
            self.part_length = max(0.0, self.t_end - self.t_start)
        self.max_od = max(max_od, 1.0)

    def _partition_setups(self) -> Dict[int, List[Dict[str, Any]]]:
        """
        Automatically partition features into 1 or 2 setups based on opposing-end
        accessibility. Returns {1: [meta...], 2: [meta...]} (or {1: [meta...]}).
        """
        if self.part_length < 1.0:
            self.num_setups = 1
            return {1: list(self.meta.values())}

        # 1. Identify natural chucking flange band (largest-OD boss cluster in interior)
        flange_bosses = [
            m for m in self.meta.values()
            if m["ftype"] == "Circular Boss"
            and m["is_coaxial"]
            and m["diameter"] >= self.max_od * 0.92
            and (self.t_start + 0.12 * self.part_length) < m["t_center"] < (self.t_end - 0.12 * self.part_length)
        ]
        if flange_bosses:
            flange_lo = min(m["t0"] for m in flange_bosses)
            flange_hi = max(m["t1"] for m in flange_bosses)
            t_split = 0.5 * (flange_lo + flange_hi)
        else:
            t_split = 0.5 * (self.t_start + self.t_end)
            flange_lo = t_split
            flange_hi = t_split

        # 2. Group coaxial internal axial bore/taper features into connected chains so
        #    an internal cone terminating a blind bore stays in the SAME setup as the bore opening.
        internal_axial = [
            m for m in self.meta.values()
            if m["is_coaxial"] and m["ftype"] in _INTERNAL_AXIAL_TYPES
        ]
        low_side: Set[int] = set()
        high_side: Set[int] = set()

        if internal_axial:
            internal_axial.sort(key=lambda m: m["t0"])
            chains: List[List[Dict[str, Any]]] = [[internal_axial[0]]]
            for m in internal_axial[1:]:
                if m["t0"] <= max(x["t1"] for x in chains[-1]) + 1.0:
                    chains[-1].append(m)
                else:
                    chains.append([m])
            for ch in chains:
                ch_t0 = min(x["t0"] for x in ch)
                ch_t1 = max(x["t1"] for x in ch)
                dist_low = abs(ch_t0 - self.t_start)
                dist_high = abs(self.t_end - ch_t1)
                target = low_side if dist_low <= dist_high else high_side
                for x in ch:
                    target.add(x["fid"])

        # 3. Assign remaining features to low vs high side relative to split/flange band
        for m in self.meta.values():
            fid = m["fid"]
            if fid in low_side or fid in high_side:
                continue
            # Flange band & anything centered inside the flange band stays grouped together
            if flange_bosses and (flange_lo - 0.5) <= m["t_center"] <= (flange_hi + 0.5):
                high_side.add(fid)
            elif m["t_center"] >= t_split:
                high_side.add(fid)
            else:
                low_side.add(fid)

        # 4. Determine whether opposing-end machining necessitates 2 setups
        def _has_opposing_feature(fids: Set[int]) -> bool:
            for fid in fids:
                ft = self.meta[fid]["ftype"]
                if ft in ("External Thread", "Threaded Hole", "Turned Taper", "Tapered Hole", "Through Hole", "Blind Hole", "Counterbore Hole"):
                    return True
                if ft == "Circular Boss" and self.meta[fid]["diameter"] < self.max_od * 0.9:
                    return True
            return False

        needs_two_setups = _has_opposing_feature(low_side) and _has_opposing_feature(high_side)
        if not needs_two_setups:
            self.num_setups = 1
            return {1: list(self.meta.values())}

        # Put the larger external profile / taper / flange side in Setup 1 (Main Spindle),
        # and the opposing bore / thread / nose side in Setup 2 (Sub-Spindle / Soft Jaws).
        def _external_profile_score(fids: Set[int]) -> float:
            score = 0.0
            for fid in fids:
                m = self.meta[fid]
                if m["ftype"] in ("Circular Boss", "Turned Taper", "Circular Groove (O-Ring)"):
                    score += m["area"]
                if m["ftype"] == "Turned Taper":
                    score += 500.0
            return score

        def _internal_or_thread_score(fids: Set[int]) -> float:
            score = 0.0
            for fid in fids:
                m = self.meta[fid]
                if m["ftype"] in _INTERNAL_AXIAL_TYPES and m["is_coaxial"]:
                    score += 1000.0 + m["area"]
                if m["ftype"] == "External Thread":
                    score += 800.0
            return score

        low_s1 = _external_profile_score(low_side) - _internal_or_thread_score(low_side)
        high_s1 = _external_profile_score(high_side) - _internal_or_thread_score(high_side)
        if high_s1 >= low_s1:
            setup1_fids, setup2_fids = high_side, low_side
        else:
            setup1_fids, setup2_fids = low_side, high_side

        self.num_setups = 2
        return {
            1: [self.meta[fid] for fid in sorted(setup1_fids)],
            2: [self.meta[fid] for fid in sorted(setup2_fids)],
        }

    def _estimate_od_removal_cm3(self, turn_metas: List[Dict[str, Any]]) -> float:
        """Compute true cylindrical + conical frustum stock removal volume (cm³) from max_od bar."""
        r_stock = 0.5 * self.max_od
        vol_mm3 = 0.0
        for m in turn_metas:
            length = max(m["depth"], 0.1)
            if m["ftype"] == "Turned Taper":
                geom = getattr(m["feat"], "geometry", None) or {}
                r_max = 0.5 * max(m["diameter"], 0.1)
                r_min = 0.5 * float(geom.get("min_diameter") or m["diameter"] * 0.7)
                frustum = (math.pi * length / 3.0) * (r_max * r_max + r_max * r_min + r_min * r_min)
                stock = math.pi * r_stock * r_stock * length
                vol_mm3 += max(0.0, stock - frustum)
            else:
                r = 0.5 * max(m["diameter"], 0.1)
                vol_mm3 += max(0.0, math.pi * (r_stock * r_stock - r * r) * length)
        return vol_mm3 / 1000.0

    def _make_op(
        self,
        name: str,
        strategy: MachiningStrategy,
        tool_type: ToolType,
        tool_diameter: float,
        setup_num: int,
        priority: int,
        estimated_time: float,
        feature_metas: Sequence[Dict[str, Any]] = (),
        cutting_speed: float = 150.0,
        feed_rate: float = 0.2,
        depth_of_cut: float = 1.5,
        number_of_passes: int = 1,
        notes: str = "",
        rpm_diameter: Optional[float] = None,
        coolant: Optional[str] = None,
    ) -> MachiningOperation:
        assert tool_diameter > 0.0, f"Rejected invalid tool_diameter={tool_diameter} for op '{name}'"
        fids = sorted({m["fid"] for m in feature_metas if m.get("fid") is not None})
        rep_feat = feature_metas[0]["feat"] if feature_metas else None
        op = MachiningOperation(
            operation_id=self.op_counter + 1,
            operation_name=name,
            feature=rep_feat,
            strategy=strategy,
            tool_type=tool_type,
            tool_diameter=round(float(tool_diameter), 3),
            cutting_speed=cutting_speed,
            feed_rate=round(float(feed_rate), 4),
            depth_of_cut=round(float(depth_of_cut), 3),
            stepover=0.0,
            number_of_passes=max(1, int(number_of_passes)),
            estimated_time=round(max(0.15, float(estimated_time)), 2),
            setup_required=setup_num,
            priority=setup_num * 1000 + priority,
            spindle_speed=_spindle_speed(rpm_diameter or tool_diameter, cutting_speed),
            coolant=coolant or self.profile.coolant,
            notes=notes,
            feature_ids=fids,
        )
        self.op_counter += 1
        return op

    def _build_setup_ops(self, setup_num: int, setup_metas: List[Dict[str, Any]], has_setup2: bool) -> List[MachiningOperation]:
        ops: List[MachiningOperation] = []
        p = self.profile

        od_profile = [m for m in setup_metas if m["is_coaxial"] and m["ftype"] in ("Circular Boss", "Turned Taper")]
        od_tapers = [m for m in od_profile if m["ftype"] == "Turned Taper"]
        od_chamfers = [m for m in setup_metas if m["is_coaxial"] and m["ftype"] == "Chamfer" and m["is_external"]]
        od_grooves = [m for m in setup_metas if m["is_coaxial"] and m["ftype"] == "Circular Groove (O-Ring)"]
        ext_threads = [m for m in setup_metas if m["is_coaxial"] and m["ftype"] == "External Thread"]

        axial_straight_holes = [
            m for m in setup_metas
            if m["is_coaxial"] and m["ftype"] in ("Through Hole", "Blind Hole", "Counterbore Hole")
        ]
        axial_internal_tapers = [
            m for m in setup_metas
            if m["is_coaxial"] and m["ftype"] in ("Tapered Hole", "Countersink Hole")
        ]
        int_threads = [m for m in setup_metas if m["is_coaxial"] and m["ftype"] == "Threaded Hole"]

        open_flats = [m for m in setup_metas if m["ftype"] == "Open Flat"]
        other_milled = [m for m in setup_metas if m["ftype"] in ("Keyway", "Slot", "T-Slot", "Rectangular Pocket", "Circular Pocket", "Irregular Pocket")]
        radial_holes = [
            m for m in setup_metas
            if m["is_radial"] and m["ftype"] in ("Through Hole", "Blind Hole", "Tapered Hole", "Countersink Hole", "Counterbore Hole")
        ]

        # Stage 10: Mandatory Facing
        face_name = (
            f"Face Raw Ø{self.max_od:.1f}mm Bar Stock (Establish Z0)"
            if setup_num == 1
            else f"Face Back End to {self.part_length:.1f}mm Overall Length"
        )
        face_time = round(max(0.2, min(1.2, self.max_od * 0.012 * p.time_scale)), 2)
        ops.append(self._make_op(
            name=face_name,
            strategy=MachiningStrategy.FACING,
            tool_type=ToolType.OD_ROUGHING_TOOL,
            tool_diameter=12.0,
            setup_num=setup_num,
            priority=10,
            estimated_time=face_time,
            cutting_speed=round(p.vc_rough * 1.15, 1),
            feed_rate=p.f_turn_rough,
            depth_of_cut=1.0,
            notes=f"CNMG/WNMG OD roughing insert — establish axial datum [{p.material_name}]",
            rpm_diameter=self.max_od,
        ))

        # Stage 20: Consolidated OD Rough Turn Profile (Cylinders + External Tapers)
        if od_profile:
            vol_cm3 = self._estimate_od_removal_cm3(od_profile)
            taper_desc = ""
            if od_tapers:
                t_parts = []
                for tm in od_tapers:
                    geom = getattr(tm["feat"], "geometry", None) or {}
                    ang = geom.get("semi_angle_deg", round((getattr(tm["feat"], "sink_angle", 0.0) or 0.0) * 0.5, 2))
                    t_parts.append(f"{ang:.2f}° taper × {tm['depth']:.1f}mm")
                taper_desc = f" incl. {', '.join(t_parts)}"
            rough_doc = round(max(0.5, 2.0 * (p.doc_factor / 0.38)), 2)
            rough_time = round(max(0.35, min(9.0, (0.4 + vol_cm3 * 0.08) * p.time_scale)), 2)
            ops.append(self._make_op(
                name=f"OD Rough Turn Profile (Setup {setup_num}){taper_desc}",
                strategy=MachiningStrategy.TAPER_TURNING if od_tapers else MachiningStrategy.ROUGHING,
                tool_type=ToolType.OD_ROUGHING_TOOL,
                tool_diameter=12.0,
                setup_num=setup_num,
                priority=20,
                estimated_time=rough_time,
                feature_metas=od_profile,
                cutting_speed=round(p.vc_rough, 1),
                feed_rate=p.f_turn_rough,
                depth_of_cut=rough_doc,
                number_of_passes=max(1, int(math.ceil(vol_cm3 / max(4.0, 8.0 * (rough_doc / 2.0))))),
                notes=f"Single CNMG/WNMG OD roughing tool ({vol_cm3:.1f} cm³ frustum/cyl stock removed); leaves 0.3mm finish stock [{p.material_name}]",
                rpm_diameter=self.max_od,
            ))

        # Stage 30: Center/Spot Drill + Deduplicated Axial Peck Drilling
        dedup_holes: List[Dict[str, Any]] = []
        for hm in sorted(axial_straight_holes, key=lambda x: (round(x["diameter"], 1), -x["depth"])):
            matched = None
            for dh in dedup_holes:
                if abs(dh["diameter"] - hm["diameter"]) <= 0.25:
                    matched = dh
                    break
            if matched is None:
                dedup_holes.append({
                    "diameter": hm["diameter"],
                    "depth": hm["depth"],
                    "metas": [hm],
                })
            else:
                matched["depth"] = max(matched["depth"], hm["depth"])
                matched["metas"].append(hm)

        if dedup_holes or axial_internal_tapers:
            ops.append(self._make_op(
                name="Center / Spot Drill Centerline",
                strategy=MachiningStrategy.DRILLING,
                tool_type=ToolType.SPOT_DRILL,
                tool_diameter=6.0,
                setup_num=setup_num,
                priority=30,
                estimated_time=round(max(0.15, 0.25 * p.time_scale), 2),
                feature_metas=(dedup_holes[0]["metas"] if dedup_holes else axial_internal_tapers[:1]),
                cutting_speed=round(p.vc_drill * 0.85, 1),
                feed_rate=round(p.f_drill * 0.8, 3),
                depth_of_cut=2.0,
                notes=f"Establish concentric start for centerline drilling [{p.material_name}]",
                rpm_diameter=6.0,
            ))

        for dh in dedup_holes:
            d = dh["diameter"]
            depth = dh["depth"]
            peck_doc = round(max(1.5, d * p.peck_factor), 2)
            peck_time = round(max(0.3, min(8.0, (0.3 + depth * 0.025) * p.time_scale)), 2)
            ops.append(self._make_op(
                name=f"Peck Drill Ø{d:.1f}mm × {depth:.1f}mm",
                strategy=MachiningStrategy.PECK_DRILLING,
                tool_type=ToolType.DRILL,
                tool_diameter=d,
                setup_num=setup_num,
                priority=35,
                estimated_time=peck_time,
                feature_metas=dh["metas"],
                cutting_speed=round(p.vc_drill, 1),
                feed_rate=p.f_drill,
                depth_of_cut=peck_doc,
                number_of_passes=max(1, int(math.ceil(depth / max(peck_doc, 1.5)))),
                notes=f"Single peck-drilling cycle to {depth:.1f}mm depth (L/D={depth / max(d, 0.1):.1f}, peck={peck_doc:.1f}mm) [{p.material_name}]",
                rpm_diameter=d,
            ))

        # Stage 40: ID Rough Bore (straight precision bore + internal taper cone)
        needs_id_boring = bool(axial_internal_tapers) or any(
            (dh["depth"] >= 2.0 * dh["diameter"]) or (dh["diameter"] >= 10.0)
            for dh in dedup_holes
        )
        id_metas: List[Dict[str, Any]] = list(axial_straight_holes) + list(axial_internal_tapers)
        boring_bar_dia = 0.0
        if needs_id_boring and id_metas:
            ref_id = min(
                (m["diameter"] for m in id_metas if m["diameter"] > 0),
                default=10.0,
            )
            boring_bar_dia = round(min(max(ref_id * 0.6, 4.0), 12.0), 2)
            if boring_bar_dia >= ref_id:
                boring_bar_dia = round(max(ref_id * 0.5, 1.0), 2)
            has_cone = bool(axial_internal_tapers)
            taper_txt = ""
            if has_cone:
                ang = (getattr(axial_internal_tapers[0]["feat"], "geometry", None) or {}).get(
                    "semi_angle_deg",
                    round((getattr(axial_internal_tapers[0]["feat"], "sink_angle", 0.0) or 0.0) * 0.5, 2),
                )
                taper_txt = f" & Internal Taper ({ang:.1f}°)"
            ops.append(self._make_op(
                name=f"ID Rough Bore{taper_txt}",
                strategy=MachiningStrategy.TAPER_BORING if has_cone else MachiningStrategy.BORING,
                tool_type=ToolType.BORING_BAR,
                tool_diameter=boring_bar_dia,
                setup_num=setup_num,
                priority=40,
                estimated_time=round(max(0.35, sum(m["depth"] for m in id_metas) * 0.016 * p.time_scale), 2),
                feature_metas=id_metas,
                cutting_speed=round(p.vc_rough * 0.72, 1),
                feed_rate=round(p.f_turn_rough * 0.65, 3),
                depth_of_cut=round(max(0.25, 0.5 * (p.doc_factor / 0.38)), 2),
                number_of_passes=2,
                notes=f"ID boring bar Ø{boring_bar_dia:.1f}mm (clearance for internal taper/bore finish) [{p.material_name}]",
                rpm_diameter=ref_id,
            ))

        # Stage 50: OD Grooving
        for gm in od_grooves:
            w = max(gm["width"], 1.5)
            d = gm["diameter"]
            tool_w = round(min(max(w, 2.0), 4.0), 2)
            ops.append(self._make_op(
                name=f"OD Groove Ø{d:.1f}mm × {w:.1f}mm",
                strategy=MachiningStrategy.GROOVING,
                tool_type=ToolType.GROOVING_TOOL,
                tool_diameter=tool_w,
                setup_num=setup_num,
                priority=50,
                estimated_time=round(max(0.25, min(3.0, (0.3 + w * 0.12) * p.time_scale)), 2),
                feature_metas=[gm],
                cutting_speed=round(p.vc_rough * 0.6, 1),
                feed_rate=round(p.f_turn_finish * 0.75, 3),
                depth_of_cut=round(max(gm["depth"], 0.5), 2),
                number_of_passes=max(1, int(math.ceil(w / tool_w))),
                notes=f"Plunge/finish OD groove (depth {gm['depth']:.1f}mm) [{p.material_name}]",
                rpm_diameter=d,
            ))

        # Stage 60: Consolidated OD Finish Turn Profile (incl. tapers + absorbed turned chamfers)
        finish_od_metas = list(od_profile) + list(od_chamfers)
        if finish_od_metas:
            total_od_len = sum(m["depth"] for m in od_profile)
            notes_parts = [f"Single DNMG/VNMG OD finishing insert [{p.material_name}]"]
            if od_tapers:
                notes_parts.append(f"sweeps {len(od_tapers)} external taper(s)")
            if od_chamfers:
                notes_parts.append(f"absorbs {len(od_chamfers)} coaxial turned edge chamfer(s)")
            chamf_suffix = f" (+{len(od_chamfers)} chamfers)" if od_chamfers else ""
            ops.append(self._make_op(
                name=f"OD Finish Turn Profile (Setup {setup_num}){chamf_suffix}",
                strategy=MachiningStrategy.TAPER_TURNING if od_tapers else MachiningStrategy.FINISHING,
                tool_type=ToolType.OD_FINISHING_TOOL,
                tool_diameter=12.0,
                setup_num=setup_num,
                priority=60,
                estimated_time=round(max(0.3, min(6.0, (0.35 + total_od_len * 0.018) * p.time_scale)), 2),
                feature_metas=finish_od_metas,
                cutting_speed=round(p.vc_finish, 1),
                feed_rate=p.f_turn_finish,
                depth_of_cut=0.3,
                number_of_passes=1,
                notes="; ".join(notes_parts),
                rpm_diameter=self.max_od,
            ))

        # Stage 70: ID Finish Bore & Internal Taper Bore
        if needs_id_boring and id_metas and boring_bar_dia > 0:
            has_cone = bool(axial_internal_tapers)
            ref_id = min((m["diameter"] for m in id_metas if m["diameter"] > 0), default=10.0)
            taper_txt = ""
            if has_cone:
                ang = (getattr(axial_internal_tapers[0]["feat"], "geometry", None) or {}).get(
                    "semi_angle_deg",
                    round((getattr(axial_internal_tapers[0]["feat"], "sink_angle", 0.0) or 0.0) * 0.5, 2),
                )
                taper_txt = f" & Internal Taper ({ang:.1f}°)"
            ops.append(self._make_op(
                name=f"ID Finish Bore{taper_txt}",
                strategy=MachiningStrategy.TAPER_BORING if has_cone else MachiningStrategy.BORING,
                tool_type=ToolType.BORING_BAR,
                tool_diameter=boring_bar_dia,
                setup_num=setup_num,
                priority=70,
                estimated_time=round(max(0.35, sum(m["depth"] for m in id_metas) * 0.018 * p.time_scale), 2),
                feature_metas=id_metas,
                cutting_speed=round(p.vc_finish * 0.75, 1),
                feed_rate=p.f_turn_finish,
                depth_of_cut=0.2,
                number_of_passes=1,
                notes=f"Spring/finish ID boring pass for concentricity & surface finish (leave grinding stock if hardened) [{p.material_name}]",
                rpm_diameter=ref_id,
            ))

        # Stage 80: External / Internal Thread Turning
        for tm in ext_threads:
            feat = tm["feat"]
            pitch = float(getattr(feat, "thread_pitch", 0.0) or 1.0)
            spec = getattr(feat, "thread_type", "") or f"Ø{tm['diameter']:.1f}×{pitch:.4f}mm"
            length = max(tm["depth"], 1.0)
            geom = getattr(feat, "geometry", None) or {}
            is_std = geom.get("is_standard_thread", True)
            passes = max(4, min(20, int(round(((pitch * 0.65) / 0.08) * p.thread_pass_mult))))
            note = f"60° laydown single-point external threading insert; pitch={pitch:.4f}mm, {passes} passes [{p.material_name}]"
            if not is_std:
                note += " [CUSTOM/NON-STANDARD PITCH — verify callout]"
            thr_time = round(max(0.4, min(4.5, (0.35 + passes * 0.08) * (0.6 + 0.4 * p.time_scale))), 2)
            ops.append(self._make_op(
                name=f"External Thread Turn {spec} × {length:.2f}mm",
                strategy=MachiningStrategy.THREAD_TURNING,
                tool_type=ToolType.OD_THREADING_INSERT,
                tool_diameter=12.0,
                setup_num=setup_num,
                priority=80,
                estimated_time=thr_time,
                feature_metas=[tm],
                cutting_speed=round(p.vc_thread, 1),
                feed_rate=pitch,
                depth_of_cut=round(pitch * 0.6134, 4),
                number_of_passes=passes,
                notes=note,
                rpm_diameter=tm["diameter"],
            ))

        for itm in int_threads:
            feat = itm["feat"]
            pitch = float(getattr(feat, "thread_pitch", 0.0) or 1.0)
            spec = getattr(feat, "thread_type", "") or f"M{itm['diameter']:.1f}"
            tool_d = round(max(min(itm["diameter"] * 0.7, 12.0), 3.0), 2)
            ops.append(self._make_op(
                name=f"Internal Thread Mill/Turn {spec}",
                strategy=MachiningStrategy.THREAD_MILLING,
                tool_type=ToolType.THREAD_MILL,
                tool_diameter=tool_d,
                setup_num=setup_num,
                priority=82,
                estimated_time=round(max(0.45, 1.0 * p.time_scale), 2),
                feature_metas=[itm],
                cutting_speed=round(p.vc_thread * 0.75, 1),
                feed_rate=pitch,
                depth_of_cut=pitch,
                number_of_passes=max(1, int(math.ceil(itm["depth"] / max(pitch, 0.2)))),
                notes=f"Internal thread pitch={pitch:.4f}mm [{p.material_name}]",
                rpm_diameter=tool_d,
            ))

        # Stage 90: Live-Tool Milling (Open Flats, Keyways/Pockets) & Radial Cross-Drilling
        if open_flats:
            max_len = max(m["width"] for m in open_flats)
            # Always use rigid end mill >= 6.0mm for open flats (never micro end mills!)
            em_dia = 10.0 if max_len >= 8.0 else 8.0
            em_dia = max(em_dia, 6.0)
            em_rpm = _spindle_speed(em_dia, p.vc_rough)
            em_feed = round(em_rpm * 4 * p.fz_rough, 1)
            flat_doc = round(max(1.0, em_dia * p.doc_factor * 0.65), 2)
            flat_time = round(max(0.3, min(4.5, (0.25 + len(open_flats) * 0.32) * p.time_scale)), 2)
            ops.append(self._make_op(
                name=f"Live-Tool Mill Open Flats ({len(open_flats)} flat{'s' if len(open_flats) != 1 else ''})",
                strategy=MachiningStrategy.LIVE_MILLING,
                tool_type=ToolType.END_MILL,
                tool_diameter=em_dia,
                setup_num=setup_num,
                priority=90,
                estimated_time=flat_time,
                feature_metas=open_flats,
                cutting_speed=round(p.vc_rough, 1),
                feed_rate=em_feed,
                depth_of_cut=flat_doc,
                number_of_passes=2,
                notes=f"C/Y-axis rigid Ø{em_dia:.1f}mm end mill — open parallel wrench flats (1–2 passes) [{p.material_name}]",
                rpm_diameter=em_dia,
            ))

        for mm in other_milled:
            w = max(mm["width"], 4.0)
            em_dia = round(max(min(w * 0.75, 12.0), 3.0), 2)
            em_rpm = _spindle_speed(em_dia, p.vc_rough)
            em_feed = round(em_rpm * 4 * p.fz_rough, 1)
            mm_doc = round(max(0.5, em_dia * p.doc_factor), 2)
            ops.append(self._make_op(
                name=f"Live-Tool Mill {mm['ftype']}",
                strategy=MachiningStrategy.LIVE_MILLING,
                tool_type=ToolType.END_MILL,
                tool_diameter=em_dia,
                setup_num=setup_num,
                priority=92,
                estimated_time=round(max(0.35, min(6.5, (0.4 + mm["area"] * 0.004) * p.time_scale)), 2),
                feature_metas=[mm],
                cutting_speed=round(p.vc_rough, 1),
                feed_rate=em_feed,
                depth_of_cut=mm_doc,
                number_of_passes=max(1, int(math.ceil(max(mm["depth"], 1.0) / max(mm_doc, 0.5)))),
                notes=f"C/Y-axis live-tool milling with rigid Ø{em_dia:.1f}mm end mill [{p.material_name}]",
                rpm_diameter=em_dia,
            ))

        # Radial cross-holes: group coaxial radial holes/tapers into ONE C-axis op
        if radial_holes:
            r_groups: List[List[Dict[str, Any]]] = []
            for rm in radial_holes:
                placed = False
                for grp in r_groups:
                    if abs(rm["t_center"] - grp[0]["t_center"]) <= 0.5:
                        grp.append(rm)
                        placed = True
                        break
                if not placed:
                    r_groups.append([rm])

            for rgrp in r_groups:
                max_d = max(m["diameter"] for m in rgrp)
                total_depth = sum(m["depth"] for m in rgrp)
                is_tapered = any(m["ftype"] == "Tapered Hole" for m in rgrp)
                tool_t = ToolType.TAPER_REAMER if is_tapered else ToolType.DRILL
                tool_d = round(max(max_d, 1.0), 3)
                label = "Cross-Drill / Taper Ream" if is_tapered else "Cross-Drill"
                c0 = rgrp[0]["center"]
                dom_idx = max(range(3), key=lambda k: abs(self.axis_dir[k]))
                ax_label = ("X", "Y", "Z")[dom_idx]
                ops.append(self._make_op(
                    name=f"Live-Tool {label} Ø{max_d:.2f}mm × {total_depth:.2f}mm",
                    strategy=MachiningStrategy.CROSS_DRILLING,
                    tool_type=tool_t,
                    tool_diameter=tool_d,
                    setup_num=setup_num,
                    priority=95,
                    estimated_time=round(max(0.2, min(2.0, (0.2 + total_depth * 0.06) * p.time_scale)), 2),
                    feature_metas=rgrp,
                    cutting_speed=round(p.vc_drill, 1),
                    feed_rate=round(p.f_drill * 0.65, 3),
                    depth_of_cut=round(total_depth, 2),
                    number_of_passes=1,
                    notes=f"Single C-axis live-tooling op at {ax_label}={c0[dom_idx]:.3f}mm [{p.material_name}]",
                    rpm_diameter=tool_d,
                ))

        # Stage 100: Milled-Edge Deburr (ONLY for non-axisymmetric milled features!)
        if open_flats or other_milled:
            ch_rpm = _spindle_speed(6.0, p.vc_finish)
            ch_feed = round(ch_rpm * 4 * p.fz_finish, 1)
            ops.append(self._make_op(
                name="Deburr / Chamfer Milled Flat Edges",
                strategy=MachiningStrategy.CHAMFERING,
                tool_type=ToolType.CHAMFER_MILL,
                tool_diameter=6.0,
                setup_num=setup_num,
                priority=100,
                estimated_time=round(max(0.2, 0.3 * p.time_scale), 2),
                feature_metas=list(open_flats) + list(other_milled),
                cutting_speed=round(p.vc_finish * 0.85, 1),
                feed_rate=ch_feed,
                depth_of_cut=0.3,
                number_of_passes=1,
                notes=f"Non-axisymmetric milled edge break only (turned chamfers handled in OD Finish Turn) [{p.material_name}]",
                rpm_diameter=6.0,
            ))

        # Stage 110: Part-Off / Sub-Spindle Transfer at end of Setup 1
        if setup_num == 1:
            if has_setup2:
                ops.append(self._make_op(
                    name="Part Off / Transfer to Sub-Spindle",
                    strategy=MachiningStrategy.SUB_SPINDLE_TRANSFER,
                    tool_type=ToolType.PARTING_TOOL,
                    tool_diameter=3.0,
                    setup_num=1,
                    priority=110,
                    estimated_time=round(max(0.3, min(1.8, 0.5 * p.time_scale)), 2),
                    cutting_speed=round(p.vc_rough * 0.6, 1),
                    feed_rate=round(p.f_turn_finish * 0.75, 3),
                    depth_of_cut=round(self.max_od * 0.5, 2),
                    number_of_passes=1,
                    notes=f"Pick-off / flip to Setup 2 (Sub-Spindle or soft jaws) [{p.material_name}]",
                    rpm_diameter=self.max_od,
                ))
            else:
                ops.append(self._make_op(
                    name=f"Parting / Cut-off (from Ø{self.max_od:.1f}mm bar)",
                    strategy=MachiningStrategy.PARTING,
                    tool_type=ToolType.PARTING_TOOL,
                    tool_diameter=3.0,
                    setup_num=1,
                    priority=110,
                    estimated_time=round(max(0.25, min(1.6, 0.45 * p.time_scale)), 2),
                    cutting_speed=round(p.vc_rough * 0.6, 1),
                    feed_rate=round(p.f_turn_finish * 0.75, 3),
                    depth_of_cut=round(self.max_od * 0.5, 2),
                    number_of_passes=1,
                    notes=f"Final cut to separate from bar stock [{p.material_name}]",
                    rpm_diameter=self.max_od,
                ))

        return ops

    def validate_mill_turn_plan(self, ops: Sequence[MachiningOperation]) -> None:
        """Enforce hard physical machining invariants across the generated routing."""
        by_setup: Dict[int, List[MachiningOperation]] = {}
        for op in ops:
            if op.tool_diameter <= 0.0:
                raise ValueError(f"Invalid tool_diameter={op.tool_diameter} on op '{op.operation_name}'")
            if op.tool_type == ToolType.BORING_BAR:
                for fid in op.feature_ids:
                    m = self.meta.get(fid)
                    if m and m["is_external"]:
                        raise ValueError(f"OD/ID inversion: Boring Bar assigned to external feature #{fid} ({m['ftype']})")
            if op.tool_type == ToolType.CHAMFER_MILL:
                for fid in op.feature_ids:
                    m = self.meta.get(fid)
                    if m and m["ftype"] == "Chamfer" and m["is_coaxial"] and m["is_external"]:
                        raise ValueError(f"Chamfer Mill assigned to coaxial turned chamfer #{fid}")
            by_setup.setdefault(op.setup_required, []).append(op)

        for s_num, s_ops in by_setup.items():
            rough_drill_priorities = [
                op.priority for op in s_ops
                if op.strategy in (MachiningStrategy.FACING, MachiningStrategy.ROUGHING, MachiningStrategy.DRILLING, MachiningStrategy.PECK_DRILLING)
            ]
            finish_priorities = [
                op.priority for op in s_ops
                if op.strategy in (MachiningStrategy.FINISHING,) or (op.strategy in (MachiningStrategy.TAPER_BORING, MachiningStrategy.BORING) and "Finish" in op.operation_name)
                or (op.strategy == MachiningStrategy.TAPER_TURNING and "Finish" in op.operation_name)
            ]
            if rough_drill_priorities and finish_priorities:
                if max(rough_drill_priorities) >= min(finish_priorities):
                    raise ValueError(f"Precedence violation in Setup {s_num}: roughing/drilling runs after finishing")

    def build_plan(self) -> List[MachiningOperation]:
        axis_info = self.detect_rotational_axis(self.features)
        if axis_info is None:
            return []
        self.axis_loc, self.axis_dir = axis_info
        self._analyze_features_on_axis()
        setups = self._partition_setups()
        has_setup2 = 2 in setups

        all_ops: List[MachiningOperation] = []
        for s_num in sorted(setups.keys()):
            all_ops.extend(self._build_setup_ops(s_num, setups[s_num], has_setup2=has_setup2))

        all_ops.sort(key=lambda o: (o.setup_required, o.priority))
        for idx, op in enumerate(all_ops, start=1):
            op.operation_id = idx

        self.validate_mill_turn_plan(all_ops)
        return all_ops
