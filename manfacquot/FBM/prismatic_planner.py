"""
Physics-Based Multi-Setup Prismatic Process Planner (3-Axis / 3+2 / 5-Axis).

Clusters non-rotational features into minimal machining setups via greedy
set-cover over canonical approach vectors (+Z/-Z/+X/-X/+Y/-Y and quantized
3+2/5-axis directions), applies material-aware cutting parameters from
MaterialDatabase, consolidates compatible tooling & canned drilling cycles
(sorted by nearest-neighbor XY path), checks tool L/D reach, schedules rest
machining for tight internal corner radii, and strictly orders every setup by
a physical machining precedence DAG (Stages 10–90).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from FBM_core import MachiningOperation, MachiningStrategy, ToolType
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


def _normalize(v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def _spindle_speed(diameter_mm: float, vc_m_min: float) -> float:
    d = max(float(diameter_mm or 0.0), 0.5)
    return round(min((vc_m_min * 1000.0) / (math.pi * d), 18000.0), 0)


def _opposite_bucket(label: str) -> Optional[str]:
    opposites = {
        "+Z": "-Z", "-Z": "+Z",
        "+X": "-X", "-X": "+X",
        "+Y": "-Y", "-Y": "+Y",
    }
    return opposites.get(label)


def _bucket_from_normal(vec: Optional[Tuple[float, float, float]], accessibility: str = "") -> Tuple[str, Tuple[float, float, float], bool]:
    """
    Map an approach vector to a canonical axis bucket (+Z/-Z/+X/-X/+Y/-Y)
    or a 5-degree quantized 3+2/5-axis direction.
    Returns (bucket_label, unit_vector, is_5axis).
    """
    if vec is not None:
        nx, ny, nz = _normalize(vec)
        axes = (
            (abs(nz), "+Z" if nz >= 0 else "-Z", (0.0, 0.0, 1.0 if nz >= 0 else -1.0)),
            (abs(nx), "+X" if nx >= 0 else "-X", (1.0 if nx >= 0 else -1.0, 0.0, 0.0)),
            (abs(ny), "+Y" if ny >= 0 else "-Y", (0.0, 1.0 if ny >= 0 else -1.0, 0.0)),
        )
        best_abs, best_label, best_vec = max(axes, key=lambda t: t[0])
        if best_abs >= 0.92:
            return (best_label, best_vec, False)

        # Quantize off-axis vector to ~5-degree grid (step ~0.087 rad -> 0.09 component)
        qx = round(nx / 0.09) * 0.09
        qy = round(ny / 0.09) * 0.09
        qz = round(nz / 0.09) * 0.09
        qvec = _normalize((qx, qy, qz))
        label = f"3+2/5-Axis ({qvec[0]:.2f},{qvec[1]:.2f},{qvec[2]:.2f})"
        return (label, qvec, True)

    acc = (accessibility or "").lower()
    if "bottom" in acc or "down" in acc or "-z" in acc:
        return ("-Z", (0.0, 0.0, -1.0), False)
    if "left" in acc or "-x" in acc:
        return ("-X", (-1.0, 0.0, 0.0), False)
    if "right" in acc or "+x" in acc:
        return ("+X", (1.0, 0.0, 0.0), False)
    if "front" in acc or "-y" in acc:
        return ("-Y", (0.0, -1.0, 0.0), False)
    if "back" in acc or "+y" in acc:
        return ("+Y", (0.0, 1.0, 0.0), False)
    return ("+Z", (0.0, 0.0, 1.0), False)


def _basis_for_dir(z_dir: Tuple[float, float, float]) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """Return two orthonormal axes perpendicular to z_dir for 2D hole projection."""
    zx, zy, zz = _normalize(z_dir)
    ref = (1.0, 0.0, 0.0) if abs(zx) < 0.8 else (0.0, 1.0, 0.0)
    # u = ref x z
    ux = ref[1] * zz - ref[2] * zy
    uy = ref[2] * zx - ref[0] * zz
    uz = ref[0] * zy - ref[1] * zx
    u = _normalize((ux, uy, uz))
    # v = z x u
    vx = zy * u[2] - zz * u[1]
    vy = zz * u[0] - zx * u[2]
    vz = zx * u[1] - zy * u[0]
    v = _normalize((vx, vy, vz))
    return (u, v)


def _dot(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _nearest_neighbor_path_mm(points_2d: Sequence[Tuple[float, float]]) -> float:
    if len(points_2d) <= 1:
        return 0.0
    remaining = list(points_2d)
    curr = remaining.pop(0)
    total = 0.0
    while remaining:
        best_idx = min(
            range(len(remaining)),
            key=lambda i: (remaining[i][0] - curr[0]) ** 2 + (remaining[i][1] - curr[1]) ** 2,
        )
        nxt = remaining.pop(best_idx)
        total += math.hypot(nxt[0] - curr[0], nxt[1] - curr[1])
        curr = nxt
    return total


_HOLE_TYPES = {
    "Through Hole",
    "Blind Hole",
    "Counterbore Hole",
    "Countersink Hole",
    "Tapered Hole",
    "Threaded Hole",
}

_ROUGH_MILL_TYPES = {
    "Rectangular Pocket",
    "Circular Pocket",
    "Irregular Pocket",
    "Slot",
    "Keyway",
    "Open Flat",
    "Circular Boss",
    "Rectangular Boss",
    "Boss",
    "Step",
    "Rib",
}

_CONTOURED_TYPES = {
    "Contoured Face",
    "3D Surface",
    "Fillet",
}


class PrismaticProcessPlanner:
    """General, precedence-enforced multi-setup 3-axis / 3+2 / 5-axis planner."""

    def __init__(self, features: Sequence[Any], shape: Any = None, material: Optional[Any] = None):
        self.features: List[Any] = list(features)
        self.shape = shape
        self.profile: MaterialCuttingProfile = material_db.get_machining_profile(material)
        self.material_name: str = self.profile.material_name
        self.op_counter = 0
        self.num_setups: int = 0
        self.setup_labels: Dict[int, str] = {}
        self.requires_5axis: bool = False
        self.meta: Dict[int, Dict[str, Any]] = {}

    def _build_meta(self) -> List[Dict[str, Any]]:
        metas: List[Dict[str, Any]] = []
        for idx, feat in enumerate(self.features):
            fid = int(getattr(feat, "feature_id", idx) if getattr(feat, "feature_id", None) is not None else idx)
            ftype = _ftype_str(feat)
            geom = getattr(feat, "geometry", None) or {}
            center = _to_xyz(geom.get("center")) or (0.0, 0.0, 0.0)
            raw_axis = _to_xyz(geom.get("axis")) or _to_xyz(geom.get("normal")) or _to_xyz(getattr(feat, "orientation", None))
            acc = str(getattr(feat, "accessibility", "") or "")
            bucket, uvec, is_5ax = _bucket_from_normal(raw_axis, acc)

            dia = float(getattr(feat, "diameter", 0.0) or geom.get("diameter", 0.0) or 0.0)
            depth = float(getattr(feat, "depth", 0.0) or geom.get("depth", 0.0) or getattr(feat, "height", 0.0) or 0.0)
            width = float(getattr(feat, "width", 0.0) or geom.get("width", 0.0) or getattr(feat, "slot_width", 0.0) or 0.0)
            length = float(getattr(feat, "length", 0.0) or geom.get("length", 0.0) or 0.0)
            area = float(getattr(feat, "area", 0.0) or geom.get("area", 0.0) or 0.0)
            vol = float(getattr(feat, "volume", 0.0) or geom.get("volume", 0.0) or 0.0)
            radius = float(geom.get("radius", 0.0) or 0.0)
            head_width = float(getattr(feat, "head_width", 0.0) or geom.get("head_width", 0.0) or 0.0)
            tolerance = str(getattr(feat, "tolerance", "") or "")

            m = {
                "fid": fid,
                "feat": feat,
                "ftype": ftype,
                "center": center,
                "bucket": bucket,
                "dir": uvec,
                "is_5axis": is_5ax,
                "diameter": max(dia, 0.0),
                "depth": max(depth, 0.0),
                "width": max(width, 0.0),
                "length": max(length, 0.0),
                "area": max(area, 0.0),
                "volume": max(vol, 0.0),
                "radius": max(radius, 0.0),
                "head_width": max(head_width, 0.0),
                "tolerance": tolerance,
            }
            metas.append(m)
            self.meta[fid] = m
        return metas

    def _partition_setups(self, metas: List[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
        """Greedy set-cover clustering over canonical approach vectors."""
        # Ignore bare Planar Faces unless there is at least one machining feature
        mach_metas = [m for m in metas if m["ftype"] != "Planar Face"]
        if not mach_metas:
            self.num_setups = 0
            self.setup_labels = {}
            return {}

        if any(m["is_5axis"] for m in mach_metas):
            self.requires_5axis = True

        single_access = [m for m in mach_metas if m["ftype"] != "Through Hole"]
        multi_access = [m for m in mach_metas if m["ftype"] == "Through Hole"]

        # Count required buckets from single-access features
        bucket_stats: Dict[str, List[Dict[str, Any]]] = {}
        for m in single_access:
            bucket_stats.setdefault(m["bucket"], []).append(m)

        # If all machining features are through holes, seed buckets from them
        if not bucket_stats:
            for m in multi_access:
                b = m["bucket"]
                opp = _opposite_bucket(b)
                if opp and opp in bucket_stats:
                    bucket_stats[opp].append(m)
                else:
                    bucket_stats.setdefault(b, []).append(m)

        def _rank_bucket(b: str) -> Tuple[int, int, float, str]:
            items = bucket_stats[b]
            total_area = sum(x["area"] for x in items)
            if b == "+Z":
                pref = 0
            elif b == "-Z":
                pref = 1
            elif not b.startswith("3+2"):
                pref = 2
            else:
                pref = 3
            return (pref, -len(items), -total_area, b)

        ordered_buckets = sorted(bucket_stats.keys(), key=_rank_bucket)
        bucket_to_setup: Dict[str, int] = {}
        setups: Dict[int, List[Dict[str, Any]]] = {}
        self.setup_labels = {}

        for s_num, b in enumerate(ordered_buckets, start=1):
            bucket_to_setup[b] = s_num
            self.setup_labels[s_num] = b
            setups[s_num] = []

        # Assign single-access features
        for m in single_access:
            s_num = bucket_to_setup[m["bucket"]]
            setups[s_num].append(m)

        # Greedy absorb multi-access Through Holes into an existing setup (+/- bucket)
        for m in multi_access:
            b = m["bucket"]
            opp = _opposite_bucket(b)
            candidates = []
            if b in bucket_to_setup:
                candidates.append(bucket_to_setup[b])
            if opp and opp in bucket_to_setup:
                candidates.append(bucket_to_setup[opp])
            if candidates:
                setups[min(candidates)].append(m)
            else:
                new_s = len(setups) + 1
                bucket_to_setup[b] = new_s
                self.setup_labels[new_s] = b
                setups[new_s] = [m]

        # Attach co-oriented Planar Faces to matching setups for datum reference
        for m in metas:
            if m["ftype"] == "Planar Face" and m["bucket"] in bucket_to_setup:
                setups[bucket_to_setup[m["bucket"]]].append(m)

        self.num_setups = len(setups)
        return setups

    def _estimate_part_span_mm(self, metas: List[Dict[str, Any]]) -> float:
        if not metas:
            return 50.0
        xs = [m["center"][0] for m in metas]
        ys = [m["center"][1] for m in metas]
        zs = [m["center"][2] for m in metas]
        span_xyz = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        feat_span = max(
            (max(m["length"], m["width"], m["diameter"]) for m in metas),
            default=0.0,
        )
        return max(span_xyz, feat_span, 20.0)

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
        cutting_speed: float = 120.0,
        feed_rate: float = 400.0,
        depth_of_cut: float = 1.5,
        stepover: float = 0.0,
        number_of_passes: int = 1,
        notes: str = "",
        coolant: Optional[str] = None,
    ) -> MachiningOperation:
        assert tool_diameter > 0.0, f"Rejected invalid tool_diameter={tool_diameter} on op '{name}'"
        fids = sorted({m["fid"] for m in feature_metas if m.get("fid") is not None})
        rep_feat = feature_metas[0]["feat"] if feature_metas else None
        op = MachiningOperation(
            operation_id=self.op_counter + 1,
            operation_name=name,
            feature=rep_feat,
            strategy=strategy,
            tool_type=tool_type,
            tool_diameter=round(float(tool_diameter), 3),
            cutting_speed=round(float(cutting_speed), 1),
            feed_rate=round(float(feed_rate), 2),
            depth_of_cut=round(float(depth_of_cut), 3),
            stepover=round(float(stepover), 3),
            number_of_passes=max(1, int(number_of_passes)),
            estimated_time=round(max(0.15, float(estimated_time)), 2),
            setup_required=setup_num,
            priority=setup_num * 1000 + priority,
            spindle_speed=_spindle_speed(tool_diameter, cutting_speed),
            coolant=coolant or self.profile.coolant,
            notes=notes,
            feature_ids=fids,
        )
        self.op_counter += 1
        return op

    def _feature_vol_cm3(self, m: Dict[str, Any]) -> float:
        if m["volume"] > 0.0:
            # FBM volumes are usually mm^3 if > 100, else could already be cm^3
            return m["volume"] / 1000.0 if m["volume"] > 50.0 else m["volume"]
        w = max(m["width"], 4.0)
        ln = max(m["length"], w)
        d = max(m["depth"], 2.0)
        return (w * ln * d) / 1000.0

    def _build_setup_ops(self, setup_num: int, setup_metas: List[Dict[str, Any]]) -> List[MachiningOperation]:
        ops: List[MachiningOperation] = []
        p = self.profile
        label = self.setup_labels.get(setup_num, "+Z")
        span = self._estimate_part_span_mm(setup_metas)
        setup_dir = setup_metas[0]["dir"] if setup_metas else (0.0, 0.0, 1.0)
        u_ax, v_ax = _basis_for_dir(setup_dir)

        planar_faces = [m for m in setup_metas if m["ftype"] == "Planar Face"]
        rough_mills = [m for m in setup_metas if m["ftype"] in _ROUGH_MILL_TYPES]
        t_slots = [m for m in setup_metas if m["ftype"] == "T-Slot"]
        holes = [m for m in setup_metas if m["ftype"] in _HOLE_TYPES]
        contoured = [m for m in setup_metas if m["ftype"] in _CONTOURED_TYPES]
        chamfers = [m for m in setup_metas if m["ftype"] == "Chamfer"]

        # Stage 10: Consolidated Datum Face Milling
        if span >= 60.0:
            fm_dia = 50.0
        elif span >= 30.0:
            fm_dia = 32.0
        else:
            fm_dia = 20.0
        fm_dia = max(fm_dia, 12.0)
        fm_rpm = _spindle_speed(fm_dia, p.vc_rough)
        fm_feed = round(fm_rpm * 5 * p.fz_rough, 1)
        face_area_mm2 = sum(m["area"] for m in planar_faces) if planar_faces else (span * span * 0.6)
        face_time = max(0.3, min(6.0, (0.25 + (face_area_mm2 / 12000.0)) * p.time_scale))
        ops.append(self._make_op(
            name=f"Face Mill Datum ({label})",
            strategy=MachiningStrategy.FACING,
            tool_type=ToolType.FACE_MILL,
            tool_diameter=fm_dia,
            setup_num=setup_num,
            priority=10,
            estimated_time=face_time,
            feature_metas=planar_faces,
            cutting_speed=p.vc_rough,
            feed_rate=fm_feed,
            depth_of_cut=round(max(0.5, 2.0 * (p.doc_factor / 0.38)), 2),
            stepover=round(fm_dia * p.stepover_factor, 2),
            number_of_passes=1,
            notes=f"Setup {setup_num} ({label}) datum facing [{p.material_name}]",
        ))

        # Stage 20: Rough Pockets / Slots / Open Flats / Boss Profiles / Steps
        rough_groups: Dict[float, List[Dict[str, Any]]] = {}
        for m in rough_mills:
            if m["ftype"] in ("Open Flat", "Circular Boss", "Rectangular Boss", "Boss", "Step"):
                em_dia = 10.0 if max(m["width"], m["length"], m["diameter"], 0.0) >= 8.0 else 8.0
                em_dia = max(em_dia, 6.0)
            else:
                w = m["width"] if m["width"] > 0 else (m["diameter"] if m["diameter"] > 0 else 8.0)
                em_dia = round(min(max(w * 0.7, 2.0), 16.0), 1)
                # Snap to common standard end-mill sizes
                for std_d in (2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 12.0, 16.0):
                    if em_dia <= std_d + 0.5:
                        em_dia = std_d
                        break
            rough_groups.setdefault(em_dia, []).append(m)

        finish_em_dia: Optional[float] = None
        for em_dia, grp in sorted(rough_groups.items(), key=lambda kv: -kv[0]):
            if finish_em_dia is None:
                finish_em_dia = em_dia
            total_vol_cm3 = sum(self._feature_vol_cm3(x) for x in grp)
            max_depth = max((x["depth"] for x in grp), default=5.0)
            doc = round(max(0.5, em_dia * p.doc_factor), 2)
            stepover = round(max(0.4, em_dia * p.stepover_factor), 2)
            em_rpm = _spindle_speed(em_dia, p.vc_rough)
            flutes = 4 if em_dia >= 6.0 else 3
            em_feed = round(em_rpm * flutes * p.fz_rough, 1)

            notes_parts = [f"Setup {setup_num} ({label}), {total_vol_cm3:.1f} cm³ [{p.material_name}]"]
            if max_depth > 0 and (max_depth / em_dia) > 4.0:
                em_feed = round(em_feed * 0.75, 1)
                notes_parts.append(f"Long-reach tool required (L/D={max_depth / em_dia:.1f}) — feed derated 25%")

            # Physical MRR in cm³/min = (ap * ae * F) / 1000
            mrr_cm3_min = max(0.4, (doc * stepover * em_feed) / 1000.0)
            rough_time = max(0.35, min(25.0, (0.25 + total_vol_cm3 / mrr_cm3_min) * (0.7 + 0.3 * p.time_scale)))
            has_pocket = any("Pocket" in x["ftype"] for x in grp)
            ops.append(self._make_op(
                name=f"Rough Mill Ø{em_dia:.1f}mm ({len(grp)} feature{'s' if len(grp) != 1 else ''})",
                strategy=MachiningStrategy.POCKETING if has_pocket else MachiningStrategy.ROUGHING,
                tool_type=ToolType.END_MILL,
                tool_diameter=em_dia,
                setup_num=setup_num,
                priority=20,
                estimated_time=rough_time,
                feature_metas=grp,
                cutting_speed=p.vc_rough,
                feed_rate=em_feed,
                depth_of_cut=doc,
                stepover=stepover,
                number_of_passes=max(1, int(math.ceil(max_depth / max(doc, 0.5)))),
                notes="; ".join(notes_parts),
            ))

        # Stage 25: Undercut T-Slots (strictly after slot roughing)
        if t_slots:
            for ts in t_slots:
                cutter_d = round(max(ts["head_width"] or (ts["width"] * 1.4) or 10.0, 6.0), 1)
                ts_rpm = _spindle_speed(cutter_d, p.vc_rough * 0.75)
                ts_feed = round(ts_rpm * 4 * p.fz_rough * 0.7, 1)
                ops.append(self._make_op(
                    name=f"T-Slot Cut Ø{cutter_d:.1f}mm",
                    strategy=MachiningStrategy.CONTOURING,
                    tool_type=ToolType.T_SLOT_CUTTER,
                    tool_diameter=cutter_d,
                    setup_num=setup_num,
                    priority=25,
                    estimated_time=max(0.5, min(6.0, (0.45 + max(ts["length"], 20.0) * 0.02) * p.time_scale)),
                    feature_metas=[ts],
                    cutting_speed=p.vc_rough * 0.75,
                    feed_rate=ts_feed,
                    depth_of_cut=round(max(ts["depth"] * 0.35, 1.0), 2),
                    number_of_passes=2,
                    notes=f"Undercut T-slot cutter after neck roughing [{p.material_name}]",
                ))

        # Stage 30 & 40: Coaxial Hole Deduplication + Spot Drill + Consolidated Canned Cycles
        dedup_holes: List[Dict[str, Any]] = []
        for hm in sorted(holes, key=lambda x: (round(x["diameter"], 1), -x["depth"])):
            pu = _dot(hm["center"], u_ax)
            pv = _dot(hm["center"], v_ax)
            matched = None
            for dh in dedup_holes:
                if abs(dh["pu"] - pu) <= 0.3 and abs(dh["pv"] - pv) <= 0.3 and abs(dh["diameter"] - hm["diameter"]) <= 0.25:
                    matched = dh
                    break
            if matched is None:
                dedup_holes.append({
                    "pu": pu,
                    "pv": pv,
                    "diameter": max(hm["diameter"], 1.0),
                    "depth": max(hm["depth"], 1.0),
                    "metas": [hm],
                })
            else:
                matched["depth"] = max(matched["depth"], hm["depth"])
                matched["metas"].append(hm)

        if dedup_holes:
            # Stage 30: Single Spot Drill op for all hole locations in setup
            all_hole_metas = [m for dh in dedup_holes for m in dh["metas"]]
            spot_pts = [(dh["pu"], dh["pv"]) for dh in dedup_holes]
            spot_rapid_m = _nearest_neighbor_path_mm(spot_pts) / 1000.0
            ops.append(self._make_op(
                name=f"Spot Drill {len(dedup_holes)}x Hole Location{'s' if len(dedup_holes) != 1 else ''}",
                strategy=MachiningStrategy.DRILLING,
                tool_type=ToolType.SPOT_DRILL,
                tool_diameter=6.0,
                setup_num=setup_num,
                priority=30,
                estimated_time=max(0.2, (0.12 + len(dedup_holes) * 0.08 + spot_rapid_m * 0.15) * p.time_scale),
                feature_metas=all_hole_metas,
                cutting_speed=round(p.vc_drill * 0.85, 1),
                feed_rate=round(p.f_drill * 0.8, 3),
                depth_of_cut=1.5,
                number_of_passes=len(dedup_holes),
                notes=f"Single spot-drill cycle across setup {setup_num} ({label}) [{p.material_name}]",
            ))

            # Stage 40: Consolidate identical-diameter holes into canned cycles
            dia_groups: List[Dict[str, Any]] = []
            for dh in sorted(dedup_holes, key=lambda x: x["diameter"]):
                placed = None
                for dg in dia_groups:
                    if abs(dg["diameter"] - dh["diameter"]) <= 0.15:
                        placed = dg
                        break
                if placed is None:
                    dia_groups.append({
                        "diameter": dh["diameter"],
                        "holes": [dh],
                    })
                else:
                    placed["holes"].append(dh)

            for dg in dia_groups:
                d = round(dg["diameter"], 2)
                grp_holes = dg["holes"]
                count = len(grp_holes)
                max_depth = max(h["depth"] for h in grp_holes)
                total_depth = sum(h["depth"] for h in grp_holes)
                is_peck = (max_depth / max(d, 0.5)) >= 3.0
                peck_doc = round(max(1.5, d * p.peck_factor), 2) if is_peck else round(max_depth, 2)
                rapid_mm = _nearest_neighbor_path_mm([(h["pu"], h["pv"]) for h in grp_holes])
                d_rpm = _spindle_speed(d, p.vc_drill)
                feed_mm_min = max(10.0, d_rpm * p.f_drill)
                drill_time = max(
                    0.25,
                    min(
                        15.0,
                        ((total_depth / feed_mm_min) * (1.35 if is_peck else 1.0) + rapid_mm / 3000.0 + count * 0.06)
                        * (0.7 + 0.3 * p.time_scale),
                    ),
                )
                strat = MachiningStrategy.PECK_DRILLING if is_peck else MachiningStrategy.DRILLING
                cycle = "G83 Peck Drill" if is_peck else "G81 Drill"
                verb = "Peck Drill" if is_peck else "Drill"
                op_name = f"{verb} {count}x Ø{d:.1f}mm Holes" if count > 1 else f"{verb} Ø{d:.1f}mm × {max_depth:.1f}mm"
                ops.append(self._make_op(
                    name=op_name,
                    strategy=strat,
                    tool_type=ToolType.DRILL,
                    tool_diameter=d,
                    setup_num=setup_num,
                    priority=40,
                    estimated_time=drill_time,
                    feature_metas=[m for h in grp_holes for m in h["metas"]],
                    cutting_speed=p.vc_drill,
                    feed_rate=p.f_drill,
                    depth_of_cut=peck_doc,
                    number_of_passes=max(1, int(math.ceil(max_depth / max(peck_doc, 1.5)))) if is_peck else 1,
                    notes=f"{cycle} canned cycle ({count} holes, max L/D={max_depth / max(d, 0.1):.1f}, path={rapid_mm:.0f}mm) [{p.material_name}]",
                ))

        # Stage 50: Secondary Hole Operations (Counterbore / Countersink / Taper / Ream)
        cb_holes = [m for m in holes if m["ftype"] == "Counterbore Hole"]
        cs_holes = [m for m in holes if m["ftype"] == "Countersink Hole"]
        tp_holes = [m for m in holes if m["ftype"] == "Tapered Hole"]
        prec_holes = [
            m for m in holes
            if m["ftype"] in ("Through Hole", "Blind Hole")
            and m["tolerance"].lower() in ("tight", "precision")
        ]

        if cb_holes:
            cb_d = round(max(min(max(m["diameter"] for m in cb_holes) * 0.7, 12.0), 3.0), 1)
            cb_rpm = _spindle_speed(cb_d, p.vc_finish)
            ops.append(self._make_op(
                name=f"Counterbore Mill ({len(cb_holes)} hole{'s' if len(cb_holes) != 1 else ''})",
                strategy=MachiningStrategy.HELICAL_INTERPOLATION,
                tool_type=ToolType.END_MILL,
                tool_diameter=cb_d,
                setup_num=setup_num,
                priority=50,
                estimated_time=max(0.25, (0.18 + len(cb_holes) * 0.2) * p.time_scale),
                feature_metas=cb_holes,
                cutting_speed=p.vc_finish * 0.8,
                feed_rate=round(cb_rpm * 4 * p.fz_finish, 1),
                depth_of_cut=1.0,
                notes=f"Helical counterbore interpolation [{p.material_name}]",
            ))

        if cs_holes:
            cs_d = round(max(max(m["diameter"] for m in cs_holes), 6.0), 1)
            cs_rpm = _spindle_speed(cs_d, p.vc_finish * 0.6)
            ops.append(self._make_op(
                name=f"Countersink ({len(cs_holes)} hole{'s' if len(cs_holes) != 1 else ''})",
                strategy=MachiningStrategy.CHAMFERING,
                tool_type=ToolType.CHAMFER_MILL,
                tool_diameter=cs_d,
                setup_num=setup_num,
                priority=52,
                estimated_time=max(0.2, (0.1 + len(cs_holes) * 0.08) * p.time_scale),
                feature_metas=cs_holes,
                cutting_speed=p.vc_finish * 0.6,
                feed_rate=round(cs_rpm * 2 * p.fz_finish, 1),
                depth_of_cut=0.5,
                notes=f"Countersink plunge cycle [{p.material_name}]",
            ))

        if tp_holes:
            tp_d = round(max(max(m["diameter"] for m in tp_holes), 1.5), 2)
            ops.append(self._make_op(
                name=f"Taper Ream ({len(tp_holes)} hole{'s' if len(tp_holes) != 1 else ''})",
                strategy=MachiningStrategy.REAMING,
                tool_type=ToolType.TAPER_REAMER,
                tool_diameter=tp_d,
                setup_num=setup_num,
                priority=54,
                estimated_time=max(0.25, (0.15 + len(tp_holes) * 0.15) * p.time_scale),
                feature_metas=tp_holes,
                cutting_speed=round(p.vc_drill * 0.6, 1),
                feed_rate=round(p.f_drill * 0.7, 3),
                depth_of_cut=1.0,
                notes=f"Tapered hole finishing reamer [{p.material_name}]",
            ))

        if prec_holes:
            r_d = round(max(max(m["diameter"] for m in prec_holes), 2.0), 2)
            ops.append(self._make_op(
                name=f"Ream Precision Holes ({len(prec_holes)}x)",
                strategy=MachiningStrategy.REAMING,
                tool_type=ToolType.REAMER,
                tool_diameter=r_d,
                setup_num=setup_num,
                priority=56,
                estimated_time=max(0.25, (0.15 + len(prec_holes) * 0.14) * p.time_scale),
                feature_metas=prec_holes,
                cutting_speed=round(p.vc_drill * 0.5, 1),
                feed_rate=round(p.f_drill * 1.1, 3),
                depth_of_cut=0.2,
                notes=f"Precision tolerance bore reaming [{p.material_name}]",
            ))

        # Stage 60: Finish Walls/Floors & 3D Surface Ball Milling
        if rough_mills:
            f_dia = finish_em_dia or 8.0
            f_rpm = _spindle_speed(f_dia, p.vc_finish)
            f_feed = round(f_rpm * 4 * p.fz_finish, 1)
            fin_time = max(0.3, min(10.0, (0.25 + len(rough_mills) * 0.25) * p.time_scale))
            ops.append(self._make_op(
                name=f"Finish Mill Walls & Floors ({len(rough_mills)} feature{'s' if len(rough_mills) != 1 else ''})",
                strategy=MachiningStrategy.FINISHING,
                tool_type=ToolType.END_MILL,
                tool_diameter=f_dia,
                setup_num=setup_num,
                priority=60,
                estimated_time=fin_time,
                feature_metas=rough_mills,
                cutting_speed=p.vc_finish,
                feed_rate=f_feed,
                depth_of_cut=0.3,
                stepover=round(f_dia * 0.15, 2),
                number_of_passes=1,
                notes=f"Consolidated finish pass on setup {setup_num} ({label}) [{p.material_name}]",
            ))

        if contoured:
            max_rad = max((m["radius"] for m in contoured if m["radius"] > 0), default=3.0)
            bm_dia = round(min(max(max_rad * 2.0, 2.0), 12.0), 1)
            bm_rpm = _spindle_speed(bm_dia, p.vc_finish)
            bm_feed = round(bm_rpm * 2 * p.fz_finish, 1)
            c_area = sum(m["area"] for m in contoured)
            bm_time = max(0.35, min(12.0, (0.3 + c_area / 2500.0) * p.time_scale))
            ops.append(self._make_op(
                name=f"Ball Mill 3D Surfaces / Fillets ({len(contoured)} feature{'s' if len(contoured) != 1 else ''})",
                strategy=MachiningStrategy.FINISHING,
                tool_type=ToolType.BALL_MILL,
                tool_diameter=bm_dia,
                setup_num=setup_num,
                priority=64,
                estimated_time=bm_time,
                feature_metas=contoured,
                cutting_speed=p.vc_finish,
                feed_rate=bm_feed,
                depth_of_cut=round(max(0.2, bm_dia * 0.1), 2),
                stepover=round(max(0.15, bm_dia * 0.08), 2),
                number_of_passes=1,
                notes=f"3D surface / fillet scallop finishing [{p.material_name}]",
            ))

        # Stage 70: Internal Threading / Tapping (strictly after Stage 40 drilling!)
        threaded_holes = [m for m in holes if m["ftype"] == "Threaded Hole"]
        for th in threaded_holes:
            d = max(th["diameter"], 3.0)
            feat = th["feat"]
            pitch = float(getattr(feat, "thread_pitch", 0.0) or 1.0)
            if d <= 12.0:
                t_tool = ToolType.TAP
                t_strat = MachiningStrategy.TAPPING
                t_dia = d
                t_name = f"Tap M{d:.1f}×{pitch:.2f}"
                t_vc = round(p.vc_thread * 0.35, 1)
            else:
                t_tool = ToolType.THREAD_MILL
                t_strat = MachiningStrategy.THREAD_MILLING
                t_dia = round(max(min(d * 0.7, 16.0), 4.0), 2)
                t_name = f"Thread Mill M{d:.1f}×{pitch:.2f}"
                t_vc = round(p.vc_thread * 0.75, 1)
            ops.append(self._make_op(
                name=t_name,
                strategy=t_strat,
                tool_type=t_tool,
                tool_diameter=t_dia,
                setup_num=setup_num,
                priority=70,
                estimated_time=max(0.25, 0.45 * p.time_scale),
                feature_metas=[th],
                cutting_speed=t_vc,
                feed_rate=pitch,
                depth_of_cut=pitch,
                notes=f"Internal thread after drilling [{p.material_name}]",
            ))

        # Stage 80: Rest Machining for small internal corner radii
        if rough_mills and finish_em_dia:
            small_corner_pockets = [
                m for m in rough_mills
                if "Pocket" in m["ftype"] and 0.0 < m["radius"] < (finish_em_dia * 0.45)
            ]
            if small_corner_pockets:
                min_r = min(m["radius"] for m in small_corner_pockets)
                rest_dia = round(max(min_r * 1.8, 1.5), 2)
                rest_rpm = _spindle_speed(rest_dia, p.vc_finish)
                ops.append(self._make_op(
                    name=f"Rest Machine Pocket Corners Ø{rest_dia:.1f}mm ({len(small_corner_pockets)}x)",
                    strategy=MachiningStrategy.FINISHING,
                    tool_type=ToolType.END_MILL,
                    tool_diameter=rest_dia,
                    setup_num=setup_num,
                    priority=80,
                    estimated_time=max(0.3, (0.25 + len(small_corner_pockets) * 0.25) * p.time_scale),
                    feature_metas=small_corner_pockets,
                    cutting_speed=p.vc_finish,
                    feed_rate=round(rest_rpm * 3 * p.fz_finish, 1),
                    depth_of_cut=round(max(0.3, rest_dia * 0.25), 2),
                    notes=f"Corner cleanup for internal radius R{min_r:.2f}mm < rough tool radius [{p.material_name}]",
                ))

        # Stage 90: Chamfering & Milled Edge Deburr
        deburr_metas = list(chamfers) + list(rough_mills)
        if deburr_metas:
            ch_dia = 10.0 if span >= 80.0 else 6.0
            ch_rpm = _spindle_speed(ch_dia, p.vc_finish * 0.85)
            ops.append(self._make_op(
                name=f"Chamfer & Deburr Edges ({label})",
                strategy=MachiningStrategy.CHAMFERING,
                tool_type=ToolType.CHAMFER_MILL,
                tool_diameter=ch_dia,
                setup_num=setup_num,
                priority=90,
                estimated_time=max(0.2, (0.18 + len(chamfers) * 0.08 + len(rough_mills) * 0.05) * p.time_scale),
                feature_metas=deburr_metas,
                cutting_speed=p.vc_finish * 0.85,
                feed_rate=round(ch_rpm * 4 * p.fz_finish, 1),
                depth_of_cut=0.3,
                number_of_passes=1,
                notes=f"Edge break & chamfer pass on setup {setup_num} ({label}) [{p.material_name}]",
            ))

        return ops

    def validate_prismatic_plan(self, ops: Sequence[MachiningOperation]) -> None:
        """Enforce hard physical machining invariants across every setup."""
        by_setup: Dict[int, List[MachiningOperation]] = {}
        for op in ops:
            if op.tool_diameter <= 0.0:
                raise ValueError(f"Invalid tool_diameter={op.tool_diameter} on op '{op.operation_name}'")
            if op.estimated_time <= 0.0:
                raise ValueError(f"Invalid estimated_time={op.estimated_time} on op '{op.operation_name}'")
            by_setup.setdefault(op.setup_required, []).append(op)

        for s_num, s_ops in by_setup.items():
            ordered = sorted(s_ops, key=lambda o: o.priority)
            if ordered[0].strategy != MachiningStrategy.FACING:
                raise ValueError(f"Setup {s_num} must start with FACING, got {ordered[0].strategy}")

            rough_drill = [
                op.priority for op in ordered
                if op.strategy in (
                    MachiningStrategy.FACING,
                    MachiningStrategy.ROUGHING,
                    MachiningStrategy.POCKETING,
                    MachiningStrategy.DRILLING,
                    MachiningStrategy.PECK_DRILLING,
                )
            ]
            fin_tap_ch = [
                op.priority for op in ordered
                if op.strategy in (
                    MachiningStrategy.FINISHING,
                    MachiningStrategy.TAPPING,
                    MachiningStrategy.THREAD_MILLING,
                    MachiningStrategy.CHAMFERING,
                )
            ]
            if rough_drill and fin_tap_ch and max(rough_drill) >= min(fin_tap_ch):
                raise ValueError(f"Precedence violation in Setup {s_num}: roughing/drilling runs after finishing/tapping/chamfering")

            drill_p = [op.priority for op in ordered if op.strategy in (MachiningStrategy.DRILLING, MachiningStrategy.PECK_DRILLING)]
            tap_ream_p = [op.priority for op in ordered if op.strategy in (MachiningStrategy.TAPPING, MachiningStrategy.THREAD_MILLING, MachiningStrategy.REAMING)]
            if drill_p and tap_ream_p and max(drill_p) >= min(tap_ream_p):
                raise ValueError(f"Precedence violation in Setup {s_num}: tapping/reaming must follow drilling")

    def build_plan(self) -> List[MachiningOperation]:
        metas = self._build_meta()
        setups = self._partition_setups(metas)
        if not setups:
            return []

        all_ops: List[MachiningOperation] = []
        for s_num in sorted(setups.keys()):
            all_ops.extend(self._build_setup_ops(s_num, setups[s_num]))

        all_ops.sort(key=lambda o: (o.setup_required, o.priority))
        for idx, op in enumerate(all_ops, start=1):
            op.operation_id = idx

        self.validate_prismatic_plan(all_ops)
        return all_ops
