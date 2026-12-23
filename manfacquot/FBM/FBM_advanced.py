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
        
    def recognize_threaded_holes(self) -> List[AdvancedMachiningFeature]:
        """
        Detect threaded holes by looking for helical curves/surfaces
        """
        threaded_holes = []
        
        explorer = TopExp_Explorer(self.shape, TopAbs_EDGE)
        
        while explorer.More():
            edge = explorer.Current()
            topo_edge = topods_Edge(edge)
            adaptor = BRepAdaptor_Curve(topo_edge)
            
            # Check for helical curves (threads)
            if adaptor.GetType() == GeomAbs_Helix or self._looks_like_thread(topo_edge):
                # Get parent face to determine hole diameter
                diameter = self._estimate_thread_diameter(topo_edge)
                depth = self._estimate_thread_depth(topo_edge)
                pitch = self._estimate_thread_pitch(topo_edge)
                
                feature = AdvancedMachiningFeature(
                    feature_id=self.feature_counter,
                    feature_type=AdvancedFeatureType.HOLE_THREADED,
                    geometry={'edge': topo_edge},
                    diameter=diameter,
                    depth=depth,
                    thread_pitch=pitch,
                    thread_type=self._classify_thread(diameter, pitch),
                    confidence_score=0.85,
                    complexity_rating=6,
                    manufacturing_notes=["Requires thread milling or tapping"],
                    surface_finish_required="Standard",
                    edges=[topo_edge],
                )
                
                threaded_holes.append(feature)
                self.feature_counter += 1
            
            explorer.Next()
        
        return threaded_holes
    
    def recognize_counterbores(self) -> List[AdvancedMachiningFeature]:
        """
        Detect internal counterbore holes (larger diameter shoulder + smaller hole)
        """
        counterbores = []
        
        # Look only for internal stepped cylindrical features (ignore external turned shafts)
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        cylindrical_faces = []
        
        while explorer.More():
            face = explorer.Current()
            topo_face = topods_Face(face)
            adaptor = BRepAdaptor_Surface(topo_face)
            
            if adaptor.GetType() == GeomAbs_Cylinder:
                cylinder = adaptor.Cylinder()
                if self._is_internal_cylinder(topo_face, cylinder):
                    radius = cylinder.Radius()
                    cylindrical_faces.append((topo_face, radius, cylinder))
            
            explorer.Next()
        
        # Look for coaxial collinear cylinders with different radii (counterbore pattern)
        for i in range(len(cylindrical_faces)):
            for j in range(i + 1, len(cylindrical_faces)):
                face1, r1, cyl1 = cylindrical_faces[i]
                face2, r2, cyl2 = cylindrical_faces[j]
                
                # Check if cylinders are coaxial and one is larger
                if self._are_coaxial(cyl1, cyl2) and abs(r1 - r2) > 0.5:
                    larger_r = max(r1, r2)
                    smaller_r = min(r1, r2)
                    
                    feature = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=AdvancedFeatureType.HOLE_COUNTERBORE,
                        geometry={'face1': face1, 'face2': face2},
                        diameter=2 * smaller_r,
                        shoulder_diameter=2 * larger_r,
                        shoulder_depth=5.0,  # Estimate
                        confidence_score=0.9,
                        complexity_rating=4,
                        manufacturing_notes=["Two-step drilling operation required"],
                        faces=[face1, face2],
                    )
                    
                    counterbores.append(feature)
                    self.feature_counter += 1
                    break
        
        return counterbores
    
    def recognize_countersinks(self) -> List[AdvancedMachiningFeature]:
        """
        Detect countersink holes (conical entry + cylindrical hole)
        """
        countersinks = []
        
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        
        while explorer.More():
            face = explorer.Current()
            topo_face = topods_Face(face)
            adaptor = BRepAdaptor_Surface(topo_face)
            
            # Look for conical surfaces
            if adaptor.GetType() == GeomAbs_Cone:
                cone = adaptor.Cone()
                semi_angle = cone.SemiAngle()
                sink_angle = math.degrees(semi_angle) * 2  # Full angle
                
                # Common countersink angles: 82°, 90°, 100°, 120°
                if 75 < sink_angle < 125:
                    apex_radius = cone.RefRadius()
                    
                    feature = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=AdvancedFeatureType.HOLE_COUNTERSINK,
                        geometry={'cone': cone},
                        diameter=2 * apex_radius,
                        sink_angle=sink_angle,
                        confidence_score=0.95,
                        complexity_rating=3,
                        manufacturing_notes=[f"Countersink at {sink_angle:.0f}°"],
                        faces=[topo_face],
                    )
                    
                    countersinks.append(feature)
                    self.feature_counter += 1
            
            explorer.Next()
        
        return countersinks
    
    def recognize_bosses(self) -> List[AdvancedMachiningFeature]:
        """
        Detect boss features (raised protrusions)
        These are material to LEAVE, not remove
        """
        bosses = []
        
        # Bosses are typically detected by looking at the negative space
        # They appear as protrusions above the base surface
        
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        base_faces = []
        raised_faces = []
        
        while explorer.More():
            face = explorer.Current()
            topo_face = topods_Face(face)
            adaptor = BRepAdaptor_Surface(topo_face)
            
            if adaptor.GetType() == GeomAbs_Plane:
                plane = adaptor.Plane()
                z_pos = plane.Location().Z()
                
                props = GProp_GProps()
                brepgprop_SurfaceProperties(topo_face, props)
                area = props.Mass()
                
                # Classify by Z position and area
                if area > 1000:  # Large face = likely base
                    base_faces.append((topo_face, z_pos, area))
                else:  # Small face = possibly top of boss
                    raised_faces.append((topo_face, z_pos, area))
            
            explorer.Next()
        
        # Find raised faces above base
        for raised_face, raised_z, raised_area in raised_faces:
            for base_face, base_z, base_area in base_faces:
                if raised_z > base_z + 1.0:  # At least 1mm raised
                    # Estimate boss dimensions
                    bbox = Bnd_Box()
                    brepbndlib_Add(raised_face, bbox)
                    xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
                    
                    width = xmax - xmin
                    length = ymax - ymin
                    height = raised_z - base_z
                    
                    # Classify boss type
                    aspect_ratio = max(width, length) / (min(width, length) + 0.001)
                    
                    if aspect_ratio < 1.5:
                        boss_type = AdvancedFeatureType.BOSS_CIRCULAR
                    else:
                        boss_type = AdvancedFeatureType.BOSS_RECTANGULAR
                    
                    feature = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=boss_type,
                        geometry={'top_face': raised_face, 'base_face': base_face},
                        width=width,
                        length=length,
                        height=height,
                        area=raised_area,
                        confidence_score=0.75,
                        complexity_rating=5,
                        manufacturing_notes=[
                            "Boss feature - machine around to leave protrusion",
                            "Consider face milling base, then profiling around boss"
                        ],
                        faces=[raised_face],
                    )
                    
                    bosses.append(feature)
                    self.feature_counter += 1
                    break
        
        return bosses
    
    def recognize_t_slots(self) -> List[AdvancedMachiningFeature]:
        """
        Detect T-slot features (T-shaped grooves for hold-down bolts)
        """
        t_slots = []
        
        # T-slots have characteristic geometry: narrow slot opening to wider slot
        # Look for combinations of rectangular pockets
        
        pockets = self.recognize_pockets()
        
        # Analyze pocket relationships to find T-slot patterns
        for i in range(len(pockets)):
            for j in range(i + 1, len(pockets)):
                # Check if pockets are adjacent and form T shape
                if self._forms_t_slot_pattern(pockets[i], pockets[j]):
                    p1_width = pockets[i].width
                    p2_width = pockets[j].width
                    
                    slot_width = min(p1_width, p2_width)
                    head_width = max(p1_width, p2_width)
                    
                    feature = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=AdvancedFeatureType.T_SLOT,
                        geometry={'pocket1': pockets[i].geometry, 'pocket2': pockets[j].geometry},
                        width=slot_width,
                        slot_width=slot_width,
                        head_width=head_width,
                        slot_depth=max(pockets[i].depth, pockets[j].depth),
                        confidence_score=0.8,
                        complexity_rating=7,
                        manufacturing_notes=[
                            "T-slot requires special T-slot cutter",
                            "Mill narrow slot first, then widen bottom with T-cutter"
                        ],
                        alternative_strategies=[
                            "Could use multiple setups with end mills if T-cutter unavailable"
                        ],
                        faces=list(pockets[i].faces) + list(pockets[j].faces),
                    )
                    
                    t_slots.append(feature)
                    self.feature_counter += 1
                    break
        
        return t_slots
    
    # Helper methods
    
    def _looks_like_thread(self, edge) -> bool:
        """Check if edge geometry resembles a thread"""
        # Simplified check - in production would analyze curve more thoroughly
        return False
    
    def _estimate_thread_diameter(self, edge) -> float:
        """Estimate thread diameter from edge"""
        return 6.0  # Placeholder
    
    def _estimate_thread_depth(self, edge) -> float:
        """Estimate thread depth"""
        return 10.0  # Placeholder
    
    def _estimate_thread_pitch(self, edge) -> float:
        """Estimate thread pitch"""
        return 1.0  # Placeholder - standard M6
    
    def _classify_thread(self, diameter: float, pitch: float) -> str:
        """Classify thread type based on diameter and pitch"""
        # Common metric threads
        thread_specs = {
            (3.0, 0.5): "M3x0.5",
            (4.0, 0.7): "M4x0.7",
            (5.0, 0.8): "M5x0.8",
            (6.0, 1.0): "M6x1.0",
            (8.0, 1.25): "M8x1.25",
            (10.0, 1.5): "M10x1.5",
            (12.0, 1.75): "M12x1.75",
        }
        
        # Find closest match
        for (d, p), name in thread_specs.items():
            if abs(diameter - d) < 0.5 and abs(pitch - p) < 0.2:
                return name
        
        return f"M{diameter:.0f}x{pitch:.1f}"
    
    def _are_coaxial(self, cyl1, cyl2) -> bool:
        """Check if two cylinders are coaxial (parallel AND collinear within 1.0mm)"""
        axis1 = cyl1.Axis()
        axis2 = cyl2.Axis()
        
        dir1 = axis1.Direction()
        dir2 = axis2.Direction()
        
        dot_product = abs(dir1.X() * dir2.X() + dir1.Y() * dir2.Y() + dir1.Z() * dir2.Z())
        if dot_product <= 0.99:
            return False

        # Compute perpendicular distance between axis2.Location() and axis1 line
        p1 = axis1.Location()
        p2 = axis2.Location()
        dx, dy, dz = p2.X() - p1.X(), p2.Y() - p1.Y(), p2.Z() - p1.Z()
        ux, uy, uz = dir1.X(), dir1.Y(), dir1.Z()
        cx = dy * uz - dz * uy
        cy = dz * ux - dx * uz
        cz = dx * uy - dy * ux
        perp_dist = math.sqrt(cx * cx + cy * cy + cz * cz)
        return perp_dist < 1.0
    
    def _forms_t_slot_pattern(self, pocket1, pocket2) -> bool:
        """Check if two pockets form a T-slot pattern"""
        # Simplified check - would need more sophisticated geometry analysis
        # Check if one pocket is significantly wider than the other
        w1, w2 = pocket1.width, pocket2.width
        
        if w1 > 0 and w2 > 0:
            ratio = max(w1, w2) / min(w1, w2)
            return ratio > 1.5 and ratio < 3.0
        
        return False
    
    def recognize_turning_features(self) -> List[AdvancedMachiningFeature]:
        """Detect external cylindrical features for turning"""
        turning_features = []
        if not self.shape: return []
        
        explorer = TopExp_Explorer(self.shape, TopAbs_FACE)
        while explorer.More():
            face = explorer.Current()
            topo_face = topods_Face(face)
            adaptor = BRepAdaptor_Surface(topo_face)
            
            if adaptor.GetType() == GeomAbs_Cylinder:
                cylinder = adaptor.Cylinder()
                # Check if it's external (shaft/boss)
                # Reuse the _is_internal_cylinder logic from base if possible, 
                # or implement here if not available.
                # Since I added it to FBM_core, I can use it.
                is_internal = self._is_internal_cylinder(topo_face, cylinder)
                
                if not is_internal:
                    radius = round(cylinder.Radius(), 4)
                    diameter = round(2 * radius, 3)
                    
                    props = GProp_GProps()
                    brepgprop_SurfaceProperties(topo_face, props)
                    area = props.Mass()
                    length = area / (2 * math.pi * radius) if radius > 0 else 0
                    
                    axis = cylinder.Axis()
                    direction = axis.Direction()
                    
                    feature = AdvancedMachiningFeature(
                        feature_id=self.feature_counter,
                        feature_type=AdvancedFeatureType.BOSS_CIRCULAR, # Representing a turned segment
                        geometry={'face': topo_face, 'cylinder': cylinder},
                        diameter=diameter,
                        depth=round(length, 2), # Using depth to store length
                        orientation={'x': round(direction.X(), 3), 'y': round(direction.Y(), 3), 'z': round(direction.Z(), 3)},
                        confidence_score=0.9,
                        complexity_rating=4,
                        manufacturing_notes=["Turned cylindrical segment"],
                        faces=[topo_face],
                    )
                    turning_features.append(feature)
                    self.feature_counter += 1
            explorer.Next()
        return turning_features

    def recognize_all_advanced_features(self) -> List[AdvancedMachiningFeature]:
        """
        Run complete advanced feature recognition with consolidation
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
        
        # Recognize all feature types
        advanced_features = []
        
        # Advanced features (higher priority)
        print("Recognizing advanced features...")
        turning = self.recognize_turning_features()
        threaded = self.recognize_threaded_holes()
        cbore = self.recognize_counterbores()
        csink = self.recognize_countersinks()
        bosses = self.recognize_bosses()
        tslots = self.recognize_t_slots()
        
        advanced_features.extend(turning)
        advanced_features.extend(threaded)
        advanced_features.extend(cbore)
        advanced_features.extend(csink)
        advanced_features.extend(bosses)
        advanced_features.extend(tslots)
        
        # Track which geometry (edges/faces) is already "used" by advanced features
        used_geometry_ids = set()
        for af in advanced_features:
            for geom_key, geom_obj in af.geometry.items():
                if hasattr(geom_obj, 'HashCode'):
                    used_geometry_ids.add(geom_obj.HashCode(1000000))
        
        # Basic features (from parent class)
        print("\nRecognizing basic features...")
        basic_features = super().recognize_all_features()
        
        # Consolidation logic: only add basic features if their geometry isn't part of an advanced feature
        consolidated_features = []
        for bf in basic_features:
            is_redundant = False
            # Check if this basic feature's geometry was already handled
            for geom_key, geom_obj in bf.geometry.items():
                if hasattr(geom_obj, 'HashCode'):
                    if geom_obj.HashCode(1000000) in used_geometry_ids:
                        is_redundant = True
                        break
            
            if not is_redundant:
                # Convert to advanced feature type while preserving face/edge references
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
                    confidence_score=0.95,
                    complexity_rating=3,
                    faces=list(bf.faces),
                    edges=list(bf.edges),
                )
                consolidated_features.append(af)
            else:
                print(f"  Skipping redundant basic feature: {bf.feature_type.value} (ID {bf.feature_id})")
        
        all_features = advanced_features + consolidated_features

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
                # Assign pattern ID to features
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
    def generate_all_advanced_operations(self) -> List[MachiningOperation]:
        """Generate operations for all advanced features"""
        self.operations = []
        
        for feature in self.features:
            if hasattr(feature, 'feature_type'):
                feat_type = feature.feature_type
                
                # Handle Turning Features
                if feat_type == AdvancedFeatureType.BOSS_CIRCULAR:
                    self.operations.extend(self.generate_turning_operations(feature))
                
                # Handle Threaded Features
                elif feat_type == AdvancedFeatureType.HOLE_THREADED:
                    self.operations.extend(self.generate_thread_operations(feature))
                
                # Standard & Advanced Features
                elif feat_type in [
                    FeatureType.HOLE_THROUGH,
                    FeatureType.HOLE_BLIND,
                    AdvancedFeatureType.HOLE_COUNTERBORE,
                    AdvancedFeatureType.HOLE_COUNTERSINK,
                ]:
                    self.operations.extend(self.generate_hole_operations(feature))
                elif feat_type in [
                    FeatureType.POCKET_RECTANGULAR,
                    FeatureType.POCKET_CIRCULAR,
                    FeatureType.POCKET_IRREGULAR,
                    FeatureType.SLOT,
                    AdvancedFeatureType.T_SLOT,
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
        """Run advanced FBM process with operation grouping"""
        print("="*80)
        print("ADVANCED FBM SYSTEM")
        print("="*80)
        
        print("\nRecognizing features...")
        self.features = self.recognizer.recognize_all_advanced_features()
        self.patterns = self.recognizer.detected_patterns
        print(f"Found {len(self.features)} features, {len(self.patterns)} patterns")
        
        print("\nGenerating toolpaths...")
        generator = AdvancedToolpathGenerator(self.features)
        raw_operations = generator.generate_all_advanced_operations()
        print(f"Generated {len(raw_operations)} raw operations")
        
        # AGGREGATION LOGIC: Group identical operations
        # Key: (strategy, tool_type, tool_diameter, depth_of_cut)
        grouped_ops = {}
        for op in raw_operations:
            # Round diameter for grouping key
            key = (
                op.strategy, 
                op.tool_type, 
                round(op.tool_diameter, 2), 
                round(op.depth_of_cut, 2)
            )
            if key not in grouped_ops:
                grouped_ops[key] = {
                    'op': op,
                    'count': 1,
                    'total_time': op.estimated_time,
                    'feature_ids': [op.feature.feature_id]
                }
            else:
                grouped_ops[key]['count'] += 1
                grouped_ops[key]['total_time'] += op.estimated_time
                grouped_ops[key]['feature_ids'].append(op.feature.feature_id)
        
        # Create final operation list from grouped data
        self.operations = []
        has_turning = any(op.strategy in [MachiningStrategy.ROUGHING, MachiningStrategy.FINISHING] and op.tool_type == ToolType.BORING_BAR for op in raw_operations)
        max_diameter = 0.0
        
        for i, (key, data) in enumerate(grouped_ops.items()):
            op = data['op']
            count = data['count']
            
            if has_turning and op.tool_type == ToolType.BORING_BAR and op.tool_diameter > max_diameter:
                max_diameter = op.tool_diameter

            # If multiple features, update name to reflect grouping
            new_name = op.operation_name
            if count > 1:
                if "Drill" in new_name:
                    new_name = f"Drill {count}x {round(op.tool_diameter, 2)}mm Holes"
                else:
                    new_name = f"{op.operation_name} ({count} features)"
            
            # Contextual Renaming: Rectangular Pocket on a turned part is usually a slotted drive
            if has_turning and "Rectangular Pocket" in new_name:
                new_name = new_name.replace("Rectangular Pocket", "Slotted Drive (Live Tooling)")

            # Update operation properties
            op.operation_id = len(self.operations) + 1
            op.operation_name = new_name
            op.estimated_time = round(data['total_time'], 2)
            op.notes = f"Grouped {count} identical features. " + op.notes if count > 1 else op.notes
            op.feature_ids = sorted({fid for fid in data['feature_ids'] if fid is not None})
            
            self.operations.append(op)
            
        # Add Parting/Cut-off if it's a turned part
        if has_turning:
            parting_op = MachiningOperation(
                operation_id=len(self.operations) + 1,
                operation_name=f"Parting / Cut-off (from Ø{round(max_diameter, 2)}mm bar)",
                feature=AdvancedMachiningFeature(
                    feature_id=999,
                    feature_type=AdvancedFeatureType.FACE_PLANAR,
                    geometry={},
                ),
                strategy=MachiningStrategy.PARTING,
                tool_type=ToolType.PARTING_TOOL,
                tool_diameter=2.0,
                cutting_speed=80,
                feed_rate=0.05,
                depth_of_cut=max_diameter / 2,
                stepover=0,
                number_of_passes=1,
                estimated_time=0.5,
                setup_required=1,
                priority=99, # Always last
                spindle_speed=800, # Approx for parting
                coolant="Flood",
                notes="Final cut to separate from bar stock"
            )
            self.operations.append(parting_op)
            
        print(f"Aggregated into {len(self.operations)} process steps")
        
        total_time = sum(op.estimated_time for op in self.operations)
        setups = set(op.setup_required for op in self.operations)
        
        # Calculate overall geometric metrics
        metrics = self.recognizer.get_overall_metrics()
        
        return {
            'features': self.features,
            'operations': self.operations,
            'patterns': self.patterns,
            'summary': {
                'total_features': len(self.features),
                'total_operations': len(self.operations),
                'raw_operation_count': len(raw_operations),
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

