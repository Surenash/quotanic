"""
Feature-Based Machining (FBM) System - Core Module
Comprehensive foundation for automated feature recognition and toolpath generation.
Combines geometric analysis with manufacturing intelligence.
"""

import math
import json
import os
from datetime import datetime
from typing import Dict, List, Tuple, Any, Optional
from dataclasses import dataclass, field
from enum import Enum

# OpenCASCADE Imports
try:
    from OCC.Core.STEPControl import STEPControl_Reader
    from OCC.Core.IGESControl import IGESControl_Reader
    from OCC.Core.IFSelect import IFSelect_RetDone
    from OCC.Core.TopExp import TopExp_Explorer
    from OCC.Core.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX, TopAbs_SOLID
    from OCC.Core.BRepGProp import brepgprop_SurfaceProperties, brepgprop_VolumeProperties
    from OCC.Core.GProp import GProp_GProps
    from OCC.Core.BRep import BRep_Tool
    from OCC.Core.GeomAbs import (GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone, 
                                   GeomAbs_Sphere, GeomAbs_Torus, GeomAbs_BSplineSurface, 
                                   GeomAbs_Circle, GeomAbs_Line)
    from OCC.Core.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
    from OCC.Core.Bnd import Bnd_Box
    from OCC.Core.BRepBndLib import brepbndlib_Add
    from OCC.Core.gp import gp_Pnt, gp_Vec, gp_Dir, gp_Ax1
    from OCC.Core.BRepTools import breptools_UVBounds
    
    # Robust TopoDS imports (handles capitalization differences)
    import OCC.Core.TopoDS as TopoDS
    # Static casting methods
    topods_Face = TopoDS.topods.Face
    topods_Edge = TopoDS.topods.Edge
    topods_Wire = TopoDS.topods.Wire
    topods_Shell = TopoDS.topods.Shell
    topods_Solid = TopoDS.topods.Solid
    PYTHONOCC_AVAILABLE = True
except (ImportError, AttributeError):
    try:
        import OCC.Core.TopoDS as TopoDS
        topods_Face = TopoDS.TopoDS.Face
        topods_Edge = TopoDS.TopoDS.Edge
        topods_Wire = TopoDS.TopoDS.Wire
        PYTHONOCC_AVAILABLE = True
    except (ImportError, AttributeError):
        try:
            from OCC.Core.TopoDS import topods
            topods_Face = topods.Face
            topods_Edge = topods.Edge
            topods_Wire = topods.Wire
            PYTHONOCC_AVAILABLE = True
        except Exception:
            PYTHONOCC_AVAILABLE = False
    except Exception as e:
        print(f"OpenCASCADE TopoDS Import Error: {e}")
        PYTHONOCC_AVAILABLE = False

# ==============================================================================
# ENUMERATIONS
# ==============================================================================

class FeatureType(Enum):
    """Enumeration of recognizable machining features"""
    HOLE_THROUGH = 'Through Hole'
    HOLE_BLIND = 'Blind Hole'
    POCKET_RECTANGULAR = 'Rectangular Pocket'
    POCKET_CIRCULAR = 'Circular Pocket'
    POCKET_IRREGULAR = 'Irregular Pocket'
    SLOT = 'Slot'
    FACE_PLANAR = 'Planar Face'
    FACE_CONTOURED = 'Contoured Face'
    BOSS = 'Boss'
    RIB = 'Rib'
    GROOVE = 'Groove'
    THREAD = 'Thread'
    CHAMFER = 'Chamfer'
    FILLET = 'Fillet'
    COUNTERBORE = 'Counterbore'
    COUNTERSINK = 'Countersink'
    SURFACE_3D = '3D Surface'

class ToolType(Enum):
    """Types of cutting tools"""
    FACE_MILL = 'Face Mill'
    END_MILL = 'End Mill'
    BALL_MILL = 'Ball End Mill'
    DRILL = 'Drill'
    REAMER = 'Reamer'
    TAP = 'Tap'
    BORING_BAR = 'Boring Bar'
    CHAMFER_MILL = 'Chamfer Mill'
    THREAD_MILL = 'Thread Mill'
    SLOT_DRILL = 'Slot Drill'
    T_SLOT_CUTTER = 'T-Slot Cutter'
    PARTING_TOOL = 'Parting Tool'
    THREADING_TOOL = 'Threading Tool'
    GROOVING_TOOL = 'Grooving Tool'
    OD_ROUGHING_TOOL = 'OD Turning Insert (Rough)'
    OD_FINISHING_TOOL = 'OD Turning Insert (Finish)'
    OD_THREADING_INSERT = 'Single-Point External Threading Insert'
    SPOT_DRILL = 'Spot Drill'
    TAPER_REAMER = 'Taper Reamer'

class MachiningStrategy(Enum):
    """Machining strategies/operations"""
    FACING = 'Facing'
    ROUGHING = 'Roughing'
    SEMI_FINISHING = 'Semi-Finishing'
    FINISHING = 'Finishing'
    DRILLING = 'Drilling'
    BORING = 'Boring'
    REAMING = 'Reaming'
    TAPPING = 'Tapping'
    POCKETING = 'Pocketing'
    CONTOURING = 'Contouring'
    PLUNGE_MILLING = 'Plunge Milling'
    HELICAL_INTERPOLATION = 'Helical Interpolation'
    ADAPTIVE_CLEARING = 'Adaptive Clearing'
    THREAD_MILLING = 'Thread Milling'
    CHAMFERING = 'Chamfering'
    PARTING = 'Parting / Cut-off'
    THREAD_TURNING = 'Thread Turning'
    GROOVING = 'Grooving'
    TURNING = 'Turning'
    PECK_DRILLING = 'Peck Drilling'
    TAPER_BORING = 'Taper Boring'
    TAPER_TURNING = 'Taper Turning'
    LIVE_MILLING = 'Live-Tool Milling'
    CROSS_DRILLING = 'Live-Tool Cross-Drilling'
    SUB_SPINDLE_TRANSFER = 'Sub-Spindle Transfer'

# ==============================================================================
# DATA STRUCTURES
# ==============================================================================

@dataclass
class MachiningFeature:
    """Represents a recognized machining feature with geometric and manufacturing data"""
    feature_id: int
    feature_type: Any # Can be FeatureType or extended types
    geometry: Dict[str, Any]
    depth: float = 0.0
    diameter: float = 0.0
    width: float = 0.0
    length: float = 0.0
    area: float = 0.0
    volume: float = 0.0
    orientation: Dict[str, float] = field(default_factory=lambda: {'x': 0.0, 'y': 0.0, 'z': 1.0})
    accessibility: str = 'Top'
    surface_finish_required: str = 'Standard'
    tolerance: str = 'Standard'
    faces: List[Any] = field(default_factory=list)
    edges: List[Any] = field(default_factory=list)

@dataclass
class MachiningOperation:
    """Represents a single machining step generated for a feature"""
    operation_id: int
    operation_name: str
    feature: MachiningFeature
    strategy: MachiningStrategy
    tool_type: ToolType
    tool_diameter: float
    cutting_speed: float # m/min
    feed_rate: float # mm/min
    depth_of_cut: float # mm
    stepover: float # mm
    number_of_passes: int
    estimated_time: float # minutes
    setup_required: int = 1
    priority: int = 10
    spindle_speed: float = 0.0 # RPM
    coolant: str = 'Flood'
    notes: str = ''
    feature_ids: List[int] = field(default_factory=list)

    def to_dict(self) -> Dict:
        """Convert operation to dictionary for JSON export"""
        feat_type = getattr(self.feature, 'feature_type', None)
        feat_type_str = feat_type.value if hasattr(feat_type, 'value') else (str(feat_type) if feat_type is not None else None)
        single_fid = getattr(self.feature, 'feature_id', None)
        resolved_fids = list(self.feature_ids) if self.feature_ids else ([single_fid] if single_fid is not None else [])
        return {
            'operation_id': self.operation_id,
            'name': self.operation_name,
            'operation_name': self.operation_name,
            'feature_id': single_fid,
            'feature_ids': resolved_fids,
            'feature_type': feat_type_str,
            'strategy': self.strategy.value if hasattr(self.strategy, 'value') else str(self.strategy),
            'tool_type': self.tool_type.value if hasattr(self.tool_type, 'value') else str(self.tool_type),
            'tool_diameter': round(self.tool_diameter, 3),
            'spindle_speed': round(self.spindle_speed, 0),
            'feed_rate': round(self.feed_rate, 1),
            'estimated_time': round(self.estimated_time, 2),
            'setup': self.setup_required,
            'notes': self.notes
        }

# ==============================================================================
# FEATURE RECOGNITION ENGINE
# ==============================================================================

class FeatureRecognitionEngine:
    """Base class for identifying machining features from CAD shapes"""
    
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.shape = None
        self.features: List[MachiningFeature] = []
        self.feature_counter = 0
        if filepath and os.path.exists(filepath):
            self.load_file()

    def load_file(self) -> bool:
        """Load STEP or IGES file into OpenCASCADE shape"""
        if not PYTHONOCC_AVAILABLE:
            print("Error: pythonocc-core not available")
            return False
            
        file_ext = self.filepath.lower().split('.')[-1]
        try:
            if file_ext in ['step', 'stp']:
                reader = STEPControl_Reader()
                status = reader.ReadFile(self.filepath)
            elif file_ext in ['iges', 'igs']:
                reader = IGESControl_Reader()
                status = reader.ReadFile(self.filepath)
            else:
                return False

            if status != IFSelect_RetDone:
                return False
                
            reader.TransferRoots()
            self.shape = reader.OneShape()
            return True
        except Exception as e:
            print(f"Error loading CAD file: {e}")
            return False

    def _get_topo(self):
        """Build or reuse a BRepTopologyIndex for self.shape."""
        from brep_utils import BRepTopologyIndex
        if getattr(self, '_topo_cache', None) is None or getattr(self, '_topo_shape', None) is not self.shape:
            self._topo_cache = BRepTopologyIndex(self.shape)
            self._topo_shape = self.shape
        return self._topo_cache

    def _is_hole_capped(self, group_records: List[Dict[str, Any]], topo) -> bool:
        """Determine if an internal cylindrical hole has a closed bottom cap (Blind) vs open ends (Through)."""
        from brep_utils import canonical_direction, face_normal_at, _to_xyz, _dot
        ref_loc = _to_xyz(group_records[0]['loc'])
        ref_dir = canonical_direction(*_to_xyz(group_records[0]['dir']))
        group_fids = {r['face_idx'] for r in group_records}

        for r in group_records:
            f_idx = r['face_idx']
            for n_idx in topo.face_neighbors.get(f_idx, set()):
                if n_idx in group_fids:
                    continue
                nface = topo.face_by_index(n_idx)
                if nface is None:
                    continue
                try:
                    n_ad = BRepAdaptor_Surface(nface)
                    ntype = n_ad.GetType()
                except Exception:
                    continue
                if ntype == GeomAbs_Plane:
                    p_dir = n_ad.Plane().Axis().Direction()
                    p_u = canonical_direction(p_dir.X(), p_dir.Y(), p_dir.Z())
                    if abs(_dot(p_u, ref_dir)) > 0.95:
                        # Check whether this planar face is a solid circular cap (no inner hole wire)
                        # A drill bottom or pocket floor covers the center axis or has only 1 wire loop
                        from OCC.Core.TopAbs import TopAbs_WIRE
                        wire_exp = TopExp_Explorer(nface, TopAbs_WIRE)
                        wire_count = 0
                        while wire_exp.More():
                            wire_count += 1
                            wire_exp.Next()
                        if wire_count == 1:
                            # Confirm it's near an end and doesn't span way outside the hole radius
                            from brep_utils import face_radial_interval
                            r_min, r_max = face_radial_interval(nface, ref_loc, ref_dir)
                            if r_min < r['radius'] * 0.5 and r_max <= r['radius'] * 1.25:
                                return True
                elif ntype == GeomAbs_Cone:
                    # Drill tip cone at bottom of a blind hole
                    cone = n_ad.Cone()
                    c_dir = cone.Axis().Direction()
                    c_u = canonical_direction(c_dir.X(), c_dir.Y(), c_dir.Z())
                    if abs(_dot(c_u, ref_dir)) > 0.95:
                        semi_deg = math.degrees(abs(cone.SemiAngle()))
                        if 40.0 <= semi_deg <= 75.0:
                            from brep_utils import is_internal_revolved_face
                            if is_internal_revolved_face(nface, cone.Axis().Location(), cone.Axis().Direction()):
                                return True
        return False

    def recognize_holes(self, topo=None, claimed_faces=None) -> List[MachiningFeature]:
        """Detect internal cylindrical holes with topological/coaxial 180-deg face merging."""
        holes = []
        if not self.shape:
            return []

        from brep_utils import (
            canonical_direction,
            compute_faces_metrics,
            face_axial_interval,
            group_coaxial_faces,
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
            topo_face = topo.face_by_index(f_idx)
            adaptor = BRepAdaptor_Surface(topo_face)
            if adaptor.GetType() != GeomAbs_Cylinder:
                continue
            cylinder = adaptor.Cylinder()
            if not self._is_internal_cylinder(topo_face, cylinder):
                continue
            axis = cylinder.Axis()
            loc = axis.Location()
            direction = axis.Direction()
            t_min, t_max = face_axial_interval(topo_face, loc, direction)
            cyl_records.append({
                'face': topo_face,
                'face_idx': f_idx,
                'loc': _to_xyz(loc),
                'dir': canonical_direction(direction.X(), direction.Y(), direction.Z()),
                'radius': float(cylinder.Radius()),
                'is_internal': True,
                't_min': t_min,
                't_max': t_max,
                'cylinder': cylinder,
                'direction': direction,
                'location': loc,
            })

        groups = group_coaxial_faces(cyl_records, topo, radius_tol=0.1, axial_gap_tol=0.2)
        for grp in groups:
            faces = [r['face'] for r in grp]
            radius = sum(r['radius'] for r in grp) / len(grp)
            diameter = round(2.0 * radius, 3)
            ref_loc = grp[0]['loc']
            ref_dir = grp[0]['dir']
            t_vals = [face_axial_interval(r['face'], ref_loc, ref_dir) for r in grp]
            t_min = min(t[0] for t in t_vals)
            t_max = max(t[1] for t in t_vals)
            depth = round(max(0.0, t_max - t_min), 2)
            t_mid = 0.5 * (t_min + t_max)
            center = (
                round(ref_loc[0] + t_mid * ref_dir[0], 3),
                round(ref_loc[1] + t_mid * ref_dir[1], 3),
                round(ref_loc[2] + t_mid * ref_dir[2], 3),
            )
            metrics = compute_faces_metrics(faces)
            is_blind = self._is_hole_capped(grp, topo)
            hole_type = FeatureType.HOLE_BLIND if is_blind else FeatureType.HOLE_THROUGH

            direction = grp[0]['direction']
            feature = MachiningFeature(
                feature_id=self.feature_counter,
                feature_type=hole_type,
                geometry={'center': center, 'axis': direction, 'face_indices': [r['face_idx'] for r in grp]},
                diameter=diameter,
                depth=depth,
                area=round(metrics['area'], 2),
                orientation={'x': round(ref_dir[0], 3), 'y': round(ref_dir[1], 3), 'z': round(ref_dir[2], 3)},
                accessibility=self._determine_accessibility(gp_Dir(ref_dir[0], ref_dir[1], ref_dir[2])),
                faces=faces,
            )
            holes.append(feature)
            self.feature_counter += 1

        return holes

    def _is_internal_cylinder(self, face, cylinder) -> bool:
        """Helper to determine if a cylindrical face is internal or external."""
        try:
            from brep_utils import is_internal_revolved_face
            axis = cylinder.Axis()
            return is_internal_revolved_face(face, axis.Location(), axis.Direction())
        except Exception:
            return False

    def recognize_pockets(self, topo=None, claimed_faces=None) -> List[MachiningFeature]:
        """Detect pocket-like features ONLY from planar faces bounded by concave outer walls."""
        pockets = []
        if not self.shape:
            return []

        from brep_utils import (
            canonical_direction,
            compute_faces_metrics,
            edge_concavity,
            face_axial_interval,
            _to_xyz,
        )

        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            topo_face = topo.face_by_index(f_idx)
            adaptor = BRepAdaptor_Surface(topo_face)
            if adaptor.GetType() != GeomAbs_Plane:
                continue

            plane = adaptor.Plane()
            normal = plane.Axis().Direction()
            n_dir = canonical_direction(normal.X(), normal.Y(), normal.Z())
            metrics = compute_faces_metrics([topo_face])
            area = metrics['area']
            if area >= 5000 or area < 1.0:
                continue

            nbrs = [n for n in topo.face_neighbors.get(f_idx, set()) if n != f_idx]
            if not nbrs:
                continue

            concave_nbrs = 0
            total_shared = 0
            wall_heights: List[float] = []
            for n_idx in nbrs:
                nface = topo.face_by_index(n_idx)
                for edge in topo.shared_edges(f_idx, n_idx):
                    total_shared += 1
                    conc = edge_concavity(edge, topo_face, nface)
                    if conc == 'concave':
                        concave_nbrs += 1
                        t0, t1 = face_axial_interval(nface, _to_xyz(plane.Location()), n_dir)
                        wall_heights.append(abs(t1 - t0))

            if total_shared == 0 or (concave_nbrs / total_shared) < 0.75:
                continue

            bbox = metrics['bbox']
            dx = bbox[3] - bbox[0]
            dy = bbox[4] - bbox[1]
            dz = bbox[5] - bbox[2]
            dims = sorted([dx, dy, dz], reverse=True)
            length, width = dims[0], dims[1]
            aspect_ratio = length / (width + 0.001)
            depth = round(max(wall_heights), 2) if wall_heights else 0.0

            if aspect_ratio < 1.4:
                pocket_type = FeatureType.POCKET_CIRCULAR
            elif aspect_ratio > 3.0:
                pocket_type = FeatureType.SLOT
            else:
                pocket_type = FeatureType.POCKET_RECTANGULAR

            feature = MachiningFeature(
                feature_id=self.feature_counter,
                feature_type=pocket_type,
                geometry={'plane': plane, 'normal': normal, 'center': metrics['center'], 'face_indices': [f_idx]},
                width=round(width, 2),
                length=round(length, 2),
                area=round(area, 2),
                depth=depth,
                orientation={'x': round(n_dir[0], 3), 'y': round(n_dir[1], 3), 'z': round(n_dir[2], 3)},
                accessibility=self._determine_accessibility(normal),
                faces=[topo_face],
            )
            pockets.append(feature)
            self.feature_counter += 1
        return pockets

    def recognize_planar_faces(self, topo=None, claimed_faces=None) -> List[MachiningFeature]:
        """Detect planar datum/shoulder surfaces with centers."""
        faces = []
        if not self.shape:
            return []

        from brep_utils import canonical_direction, compute_faces_metrics

        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            topo_face = topo.face_by_index(f_idx)
            adaptor = BRepAdaptor_Surface(topo_face)
            if adaptor.GetType() != GeomAbs_Plane:
                continue

            metrics = compute_faces_metrics([topo_face])
            area = metrics['area']
            if area > 5000:
                plane = adaptor.Plane()
                normal = plane.Axis().Direction()
                n_dir = canonical_direction(normal.X(), normal.Y(), normal.Z())

                feature = MachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=FeatureType.FACE_PLANAR,
                    geometry={'plane': plane, 'normal': normal, 'center': metrics['center'], 'face_indices': [f_idx]},
                    area=round(area, 2),
                    orientation={'x': round(n_dir[0], 3), 'y': round(n_dir[1], 3), 'z': round(n_dir[2], 3)},
                    accessibility=self._determine_accessibility(normal),
                    faces=[topo_face],
                )
                faces.append(feature)
                self.feature_counter += 1
        return faces

    def recognize_contoured_surfaces(self, topo=None, claimed_faces=None) -> List[MachiningFeature]:
        """Detect complex 3D surfaces grouped by topological connectivity."""
        surfaces = []
        if not self.shape:
            return []

        from brep_utils import compute_faces_metrics

        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        candidate_indices = set()
        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            topo_face = topo.face_by_index(f_idx)
            adaptor = BRepAdaptor_Surface(topo_face)
            if adaptor.GetType() in (GeomAbs_BSplineSurface, GeomAbs_Sphere, GeomAbs_Torus):
                candidate_indices.add(f_idx)

        visited = set()
        for start in sorted(candidate_indices):
            if start in visited:
                continue
            comp = []
            stack = [start]
            visited.add(start)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nb in topo.face_neighbors.get(cur, set()):
                    if nb in candidate_indices and nb not in visited:
                        visited.add(nb)
                        stack.append(nb)

            comp_faces = [topo.face_by_index(i) for i in comp]
            metrics = compute_faces_metrics(comp_faces)
            feature = MachiningFeature(
                feature_id=self.feature_counter,
                feature_type=FeatureType.SURFACE_3D,
                geometry={'surface_type': 'grouped_freeform', 'center': metrics['center'], 'face_indices': comp},
                area=round(metrics['area'], 2),
                accessibility='Multi-axis',
                surface_finish_required='Fine',
                faces=comp_faces,
            )
            surfaces.append(feature)
            self.feature_counter += 1
        return surfaces

    def recognize_fillets_chamfers(self, topo=None, claimed_faces=None) -> List[MachiningFeature]:
        """
        Detect genuine fillet faces (small-radius torus or tangent partial-arc cylinders)
        and narrow bevel chamfer faces. Never classifies bare circular boundary edges as fillets.
        """
        features = []
        if not self.shape:
            return []

        from brep_utils import (
            compute_faces_metrics,
            edge_concavity,
            face_angular_span_deg,
            is_internal_revolved_face,
        )

        if topo is None:
            topo = self._get_topo()
        if claimed_faces is None:
            claimed_faces = set()

        for f_idx in range(1, topo.num_faces + 1):
            if f_idx in claimed_faces:
                continue
            topo_face = topo.face_by_index(f_idx)
            adaptor = BRepAdaptor_Surface(topo_face)
            stype = adaptor.GetType()

            if stype == GeomAbs_Torus:
                torus = adaptor.Torus()
                minor_r = float(torus.MinorRadius())
                if minor_r < 10.0:
                    metrics = compute_faces_metrics([topo_face])
                    features.append(MachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=FeatureType.FILLET,
                        geometry={'radius': round(minor_r, 3), 'center': metrics['center'], 'face_indices': [f_idx]},
                        diameter=round(2.0 * minor_r, 3),
                        area=round(metrics['area'], 2),
                        surface_finish_required='Fine',
                        faces=[topo_face],
                    ))
                    self.feature_counter += 1
            elif stype == GeomAbs_Cylinder:
                cyl = adaptor.Cylinder()
                radius = float(cyl.Radius())
                if radius < 12.0:
                    from brep_utils import are_axes_coaxial, _to_xyz
                    axis = cyl.Axis()
                    span = face_angular_span_deg(topo_face, axis.Location(), axis.Direction())
                    if span < 200.0:
                        smooth_nbrs = 0
                        for n_idx in topo.face_neighbors.get(f_idx, set()):
                            nface = topo.face_by_index(n_idx)
                            try:
                                nad = BRepAdaptor_Surface(nface)
                                if nad.GetType() == GeomAbs_Cylinder:
                                    nax = nad.Cylinder().Axis()
                                    if are_axes_coaxial(_to_xyz(axis.Location()), _to_xyz(axis.Direction()), _to_xyz(nax.Location()), _to_xyz(nax.Direction())):
                                        continue
                            except Exception:
                                pass
                            if any(edge_concavity(e, topo_face, nface) == 'smooth' for e in topo.shared_edges(f_idx, n_idx)):
                                smooth_nbrs += 1
                        if smooth_nbrs >= 2:
                            metrics = compute_faces_metrics([topo_face])
                            features.append(MachiningFeature(
                                feature_id=self.feature_counter,
                                feature_type=FeatureType.FILLET,
                                geometry={'radius': round(radius, 3), 'center': metrics['center'], 'face_indices': [f_idx]},
                                diameter=round(2.0 * radius, 3),
                                area=round(metrics['area'], 2),
                                surface_finish_required='Fine',
                                faces=[topo_face],
                            ))
                            self.feature_counter += 1
        return features

    def _determine_accessibility(self, normal: Any) -> str:
        """Heuristic to determine if a feature is accessible from Top, Bottom, or Side"""
        if not hasattr(normal, 'Z'): return 'Top'
        z_component = abs(normal.Z())
        if z_component > 0.9:
            return 'Top' if normal.Z() > 0 else 'Bottom'
        return 'Side' if z_component < 0.3 else 'Multi-axis'

    def get_overall_metrics(self) -> Dict[str, Any]:
        """Calculate global geometric properties: volume, bounding box, total area"""
        if not self.shape:
            return {'total_volume_cm3': 0.0, 'bbox_mm': [0, 0, 0], 'surface_area_cm2': 0.0}
            
        try:
            # 1. Volume
            props = GProp_GProps()
            brepgprop_VolumeProperties(self.shape, props)
            volume_mm3 = props.Mass()
            
            # 2. Bounding Box
            bbox = Bnd_Box()
            brepbndlib_Add(self.shape, bbox)
            xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
            bbox_mm = [xmax - xmin, ymax - ymin, zmax - zmin]
            
            # 3. Surface Area
            props_surf = GProp_GProps()
            brepgprop_SurfaceProperties(self.shape, props_surf)
            area_mm2 = props_surf.Mass()
            
            return {
                'total_volume_cm3': round(volume_mm3 / 1000.0, 3),
                'bbox_mm': [round(d, 2) for d in bbox_mm],
                'surface_area_cm2': round(area_mm2 / 100.0, 3)
            }
        except Exception as e:
            print(f"Error calculating overall metrics: {e}")
            return {'total_volume_cm3': 0.0, 'bbox_mm': [0, 0, 0], 'surface_area_cm2': 0.0}

    def recognize_all_features(self) -> List[MachiningFeature]:
        """Run complete recognition pipeline"""
        if not self.shape and not self.load_file():
            return []
            
        self.features = []
        self.features.extend(self.recognize_holes())
        self.features.extend(self.recognize_pockets())
        self.features.extend(self.recognize_planar_faces())
        self.features.extend(self.recognize_contoured_surfaces())
        self.features.extend(self.recognize_fillets_chamfers())
        return self.features

    # Placeholders for Advanced Recognition (to be overridden by FBM_advanced)
    def _looks_like_thread(self, edge) -> bool: return False
    def _estimate_thread_diameter(self, edge) -> float: return 0.0
    def _estimate_thread_depth(self, edge) -> float: return 0.0
    def _estimate_thread_pitch(self, edge) -> float: return 0.0
    def _classify_thread(self, diameter, pitch) -> str: return f"M{diameter}x{pitch}"

# ==============================================================================
# TOOLPATH GENERATOR
# ==============================================================================

class ToolpathGenerator:
    """Generates machining operations and estimated times for recognized features"""
    
    def __init__(self, features: List[MachiningFeature]):
        self.features = features
        self.operations: List[MachiningOperation] = []
        self.operation_counter = 0

    def _calculate_spindle_speed(self, diameter_mm: float, cutting_speed_m_min: float) -> float:
        """Calculate RPM from surface speed and tool diameter"""
        if diameter_mm <= 0: return 0
        rpm = (cutting_speed_m_min * 1000) / (math.pi * diameter_mm)
        return round(rpm, 0)

    def generate_hole_operations(self, hole: MachiningFeature) -> List[MachiningOperation]:
        """Generate drilling sequence for holes"""
        ops = []
        diameter = hole.diameter
        depth = hole.depth
        
        # Add Pilot Drill for large holes
        if diameter > 12:
            pilot_dia = diameter * 0.5
            pilot_op = MachiningOperation(
                operation_id=self.operation_counter,
                operation_name=f'Pilot Drill Ø{pilot_dia:.1f}mm',
                feature=hole,
                strategy=MachiningStrategy.DRILLING,
                tool_type=ToolType.DRILL,
                tool_diameter=pilot_dia,
                cutting_speed=80,
                feed_rate=150,
                depth_of_cut=depth,
                stepover=0,
                number_of_passes=1,
                estimated_time=1.5,
                priority=10,
                spindle_speed=self._calculate_spindle_speed(pilot_dia, 80)
            )
            ops.append(pilot_op)
            self.operation_counter += 1
            
        # Main Drill
        drill_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f'Drill Ø{diameter:.1f}mm x {depth:.1f}mm',
            feature=hole,
            strategy=MachiningStrategy.DRILLING,
            tool_type=ToolType.DRILL,
            tool_diameter=diameter,
            cutting_speed=80,
            feed_rate=200,
            depth_of_cut=depth,
            stepover=0,
            number_of_passes=1,
            estimated_time=2.5,
            priority=20,
            spindle_speed=self._calculate_spindle_speed(diameter, 80)
        )
        ops.append(drill_op)
        self.operation_counter += 1
        return ops

    def generate_pocket_operations(self, pocket: MachiningFeature) -> List[MachiningOperation]:
        """Generate roughing and finishing operations for pockets"""
        ops = []
        tool_dia = min(pocket.width * 0.6 if pocket.width > 0 else 10, 12)
        
        # Roughing
        rough_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f'Pocket Roughing - {pocket.feature_type.value}',
            feature=pocket,
            strategy=MachiningStrategy.ADAPTIVE_CLEARING,
            tool_type=ToolType.END_MILL,
            tool_diameter=tool_dia,
            cutting_speed=150,
            feed_rate=800,
            depth_of_cut=tool_dia * 0.5,
            stepover=tool_dia * 0.4,
            number_of_passes=int(max(1, pocket.depth / (tool_dia * 0.5))),
            estimated_time=5.0,
            priority=40,
            spindle_speed=self._calculate_spindle_speed(tool_dia, 150)
        )
        ops.append(rough_op)
        self.operation_counter += 1
        
        # Finishing
        finish_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name=f'Pocket Finishing - {pocket.feature_type.value}',
            feature=pocket,
            strategy=MachiningStrategy.FINISHING,
            tool_type=ToolType.END_MILL,
            tool_diameter=tool_dia * 0.8,
            cutting_speed=180,
            feed_rate=600,
            depth_of_cut=pocket.depth,
            stepover=0.2,
            number_of_passes=1,
            estimated_time=3.0,
            priority=50,
            spindle_speed=self._calculate_spindle_speed(tool_dia * 0.8, 180)
        )
        ops.append(finish_op)
        self.operation_counter += 1
        return ops

    def generate_face_operations(self, face: MachiningFeature) -> List[MachiningOperation]:
        """Generate high-speed facing operations"""
        ops = []
        tool_dia = 50.0
        
        facing_op = MachiningOperation(
            operation_id=self.operation_counter,
            operation_name='Surface Facing',
            feature=face,
            strategy=MachiningStrategy.FACING,
            tool_type=ToolType.FACE_MILL,
            tool_diameter=tool_dia,
            cutting_speed=200,
            feed_rate=1000,
            depth_of_cut=2.0,
            stepover=tool_dia * 0.75,
            number_of_passes=1,
            estimated_time=4.0,
            priority=5,
            spindle_speed=self._calculate_spindle_speed(tool_dia, 200)
        )
        ops.append(facing_op)
        self.operation_counter += 1
        return ops

    def generate_all_operations(self) -> List[MachiningOperation]:
        """Generate sequence for all detected features"""
        self.operations = []
        for feature in self.features:
            f_type = feature.feature_type
            if f_type in (FeatureType.HOLE_THROUGH, FeatureType.HOLE_BLIND):
                self.operations.extend(self.generate_hole_operations(feature))
            elif f_type in (FeatureType.POCKET_RECTANGULAR, FeatureType.POCKET_CIRCULAR, FeatureType.POCKET_IRREGULAR, FeatureType.SLOT):
                self.operations.extend(self.generate_pocket_operations(feature))
            elif f_type == FeatureType.FACE_PLANAR:
                self.operations.extend(self.generate_face_operations(feature))
        
        self.operations.sort(key=lambda x: x.priority)
        return self.operations

# ==============================================================================
# MACHINING PROCESS PLANNER (MAIN ORCHESTRATOR)
# ==============================================================================

class MachiningProcessPlanner:
    """End-to-end planner: Recognition -> Toolpaths -> Costing"""
    
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.recognizer = FeatureRecognitionEngine(filepath)
        self.features: List[MachiningFeature] = []
        self.operations: List[MachiningOperation] = []

    def process(self) -> Dict:
        """Execute full FBM pipeline"""
        print(f"Processing File: {os.path.basename(self.filepath)}")
        
        # Step 1: Feature Recognition
        self.features = self.recognizer.recognize_all_features()
        
        # Step 2: Toolpath Generation
        generator = ToolpathGenerator(self.features)
        self.operations = generator.generate_all_operations()
        
        # Step 3: Summarization
        total_time = sum(op.estimated_time for op in self.operations)
        setups = len(set(op.setup_required for op in self.operations))
        
        return {
            'features': self.features,
            'operations': self.operations,
            'summary': {
                'total_features': len(self.features),
                'total_operations': len(self.operations),
                'estimated_total_time_minutes': round(total_time, 2),
                'estimated_total_time_hours': round(total_time / 60, 2),
                'number_of_setups': setups
            }
        }

    def generate_operation_sheet(self, output_file: str = None) -> str:
        """Create a human-readable machining report"""
        if not self.operations: self.process()
        
        report = "="*80 + "\nFBM OPERATION SHEET\n" + "="*80 + "\n"
        report += f"Part: {self.filepath}\nDate: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        
        report += "MACHINING SEQUENCE:\n"
        for op in self.operations:
            report += f"Op #{op.operation_id}: {op.operation_name}\n"
            report += f"  - Strategy: {op.strategy.value}\n"
            report += f"  - Tool: {op.tool_type.value} Ø{op.tool_diameter}mm\n"
            report += f"  - Time: {op.estimated_time} min\n\n"
            
        if output_file:
            with open(output_file, 'w') as f:
                f.write(report)
        return report

    def export_json(self, output_file: str = None) -> Dict:
        """Export manufacturing data for downstream integration"""
        if not self.operations: self.process()
        
        data = {
            'metadata': {'file': self.filepath, 'timestamp': str(datetime.now())},
            'summary': {
                'total_features': len(self.features),
                'total_operations': len(self.operations)
            },
            'operations': [op.to_dict() for op in self.operations]
        }
        
        if output_file:
            with open(output_file, 'w') as f:
                json.dump(data, f, indent=2)
        return data

if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    if path:
        planner = MachiningProcessPlanner(path)
        res = planner.process()
        print(f"Success! Found {res['summary']['total_features']} features.")
    else:
        print("Please provide a STEP/IGES file path.")
