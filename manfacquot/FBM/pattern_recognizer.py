"""
Pattern Recognizer Module
Detects feature patterns and symmetry for FBM system
"""

from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field
import math
from enum import Enum


class PatternType(Enum):
    """Types of geometric patterns - EXPANDED"""
    # Basic patterns
    LINEAR = "Linear Pattern"
    CIRCULAR = "Circular Pattern (Bolt Circle)"
    GRID = "Grid Pattern (2D Array)"
    MIRROR = "Mirror Symmetry"
    
    # Advanced patterns - NEW
    HEXAGONAL = "Hexagonal Pattern"
    RADIAL = "Radial Pattern (Star)"
    CONCENTRIC = "Concentric Circles"
    SPIRAL = "Spiral Pattern"
    CUSTOM_PATH = "Custom Path Pattern"
    RANDOM_SCATTER = "Random Scatter (Statistical)"
    IRREGULAR = "Irregular Pattern"
    
    # Symmetry types - NEW
    ROTATIONAL_SYMMETRY = "Rotational Symmetry"
    BILATERAL_SYMMETRY = "Bilateral Symmetry"
    POINT_SYMMETRY = "Point Symmetry"
    PATH = "Path Pattern"
    NONE = "No Pattern"


@dataclass
class FeaturePattern:
    """Represents a detected pattern of features"""
    pattern_type: PatternType
    feature_ids: List[int]
    pattern_count: int
    spacing: float = 0.0  # For linear patterns
    angle: float = 0.0  # For circular patterns (degrees between features)
    center: Any = None  # For circular patterns
    direction: Any = None  # For linear patterns
    confidence: float = 1.0  # 0-1 confidence in pattern detection
    radius: float = 0.0  # For circular patterns
    angle_step: float = 0.0  # Alias for angle


class PatternRecognizer:
    """Detects and analyzes feature patterns"""
    
    def __init__(self, features: List):
        self.features = features
        self.POSITION_TOLERANCE = 0.5  # mm tolerance for position matching
        self.ANGLE_TOLERANCE = 2.0  # degrees tolerance for angle matching
        self.MIN_PATTERN_COUNT = 2  # Minimum features to form a pattern
        
    NON_PATTERNABLE_TYPES = {
        "Planar Face",
        "Circular Boss",
        "Turned Taper",
        "3D Surface",
        "External Thread",
        "Thread",
    }

    def recognize_all_patterns(self) -> List[FeaturePattern]:
        """Recognize all patterns in the feature set"""
        patterns = []
        
        # Group patternable features by type (only features with valid centers)
        feature_groups = self._group_features_by_type()
        
        for feature_type, feature_list in feature_groups.items():
            if len(feature_list) < self.MIN_PATTERN_COUNT:
                continue
            
            linear_patterns = self.detect_linear_patterns(feature_list)
            patterns.extend(linear_patterns)
            
            circular_patterns = self.detect_circular_patterns(feature_list)
            patterns.extend(circular_patterns)
            
            grid_patterns = self.detect_grid_patterns(feature_list)
            patterns.extend(grid_patterns)
            
            mirror_patterns = self.detect_mirror_patterns(feature_list)
            patterns.extend(mirror_patterns)
        
        return patterns
    
    def _group_features_by_type(self) -> Dict:
        """Group patternable features that have a valid center position by their type."""
        groups = {}
        for feature in self.features:
            feat_type = feature.feature_type.value if hasattr(feature.feature_type, 'value') else str(feature.feature_type)
            if feat_type in self.NON_PATTERNABLE_TYPES:
                continue
            if self._get_feature_center(feature) is None:
                continue
            groups.setdefault(feat_type, []).append(feature)
        return groups
    
    def _get_feature_center(self, feature) -> Optional[Tuple[float, float, float]]:
        """Extract center position from feature geometry, or return None if unavailable."""
        geom = getattr(feature, 'geometry', None)
        if not isinstance(geom, dict) or 'center' not in geom:
            return None
        center = geom['center']
        if center is None:
            return None
        if isinstance(center, (tuple, list)) and len(center) >= 3:
            return (float(center[0]), float(center[1]), float(center[2]))
        if isinstance(center, dict) and all(k in center for k in ('x', 'y', 'z')):
            return (float(center['x']), float(center['y']), float(center['z']))
        if hasattr(center, 'X') and hasattr(center, 'Y') and hasattr(center, 'Z'):
            return (float(center.X()), float(center.Y()), float(center.Z()))
        return None
    
    def _diameters_match(self, f1, f2) -> bool:
        """Ensure patterned features have compatible primary diameters."""
        d1 = float(getattr(f1, 'diameter', 0.0) or 0.0)
        d2 = float(getattr(f2, 'diameter', 0.0) or 0.0)
        if d1 <= 0.0 and d2 <= 0.0:
            return True
        if d1 <= 0.0 or d2 <= 0.0:
            return False
        return abs(d1 - d2) <= max(0.5, 0.10 * max(d1, d2))

    def detect_linear_patterns(self, features: List) -> List[FeaturePattern]:
        """
        Detect linear patterns (3+ identical features arranged in a straight line).
        """
        patterns = []
        valid = [(f, self._get_feature_center(f)) for f in features]
        valid = [(f, c) for f, c in valid if c is not None]
        if len(valid) < 3:
            return patterns
        
        features = [f for f, _ in valid]
        centers = [c for _, c in valid]
        used_features = set()
        
        for i in range(len(features)):
            if i in used_features:
                continue
                
            for j in range(i + 1, len(features)):
                if j in used_features or not self._diameters_match(features[i], features[j]):
                    continue
                
                dx = centers[j][0] - centers[i][0]
                dy = centers[j][1] - centers[i][1]
                dz = centers[j][2] - centers[i][2]
                
                spacing = math.sqrt(dx**2 + dy**2 + dz**2)
                if spacing < 0.1:
                    continue
                
                direction = (dx/spacing, dy/spacing, dz/spacing)
                pattern_features = [i, j]
                
                for k in range(len(features)):
                    if k in [i, j] or k in used_features:
                        continue
                    if not self._diameters_match(features[i], features[k]):
                        continue
                    if self._is_on_line(centers[i], direction, spacing, centers[k]):
                        pattern_features.append(k)
                
                if len(pattern_features) >= 3:
                    pattern_features.sort(key=lambda idx: self._distance_along_line(
                        centers[i], direction, centers[idx]
                    ))
                    spacings = []
                    for p in range(len(pattern_features) - 1):
                        idx1, idx2 = pattern_features[p], pattern_features[p + 1]
                        dist = math.sqrt(sum((centers[idx2][d] - centers[idx1][d])**2 for d in range(3)))
                        spacings.append(dist)
                    
                    avg_spacing = sum(spacings) / len(spacings)
                    max_deviation = max(abs(s - avg_spacing) for s in spacings)
                    
                    if avg_spacing > 0.1 and max_deviation < self.POSITION_TOLERANCE:
                        feature_ids = [features[idx].feature_id for idx in pattern_features]
                        pattern = FeaturePattern(
                            pattern_type=PatternType.LINEAR,
                            feature_ids=feature_ids,
                            pattern_count=len(feature_ids),
                            spacing=avg_spacing,
                            direction=direction,
                            confidence=1.0 - (max_deviation / avg_spacing)
                        )
                        patterns.append(pattern)
                        used_features.update(pattern_features)
                        break
        
        return patterns
    
    def detect_circular_patterns(self, features: List) -> List[FeaturePattern]:
        """
        Detect circular/radial patterns (3+ identical-size features arranged in a circle).
        """
        patterns = []
        valid = [(f, self._get_feature_center(f)) for f in features]
        valid = [(f, c) for f, c in valid if c is not None]
        if len(valid) < 3:
            return patterns
        
        features = [f for f, _ in valid]
        centers = [c for _, c in valid]
        
        for i in range(len(features)):
            for j in range(i + 1, len(features)):
                if not self._diameters_match(features[i], features[j]):
                    continue
                for k in range(j + 1, len(features)):
                    if not self._diameters_match(features[i], features[k]):
                        continue
                    circle_center = self._calculate_circle_center_3d(
                        centers[i], centers[j], centers[k]
                    )
                    if circle_center is None:
                        continue
                    radius = math.sqrt(sum((centers[i][d] - circle_center[d])**2 for d in range(3)))
                    if radius < 0.5:
                        continue
                    
                    pattern_features = [i, j, k]
                    for m in range(len(features)):
                        if m in pattern_features or not self._diameters_match(features[i], features[m]):
                            continue
                        dist = math.sqrt(sum((centers[m][d] - circle_center[d])**2 for d in range(3)))
                        if abs(dist - radius) < self.POSITION_TOLERANCE:
                            pattern_features.append(m)
                    
                    if len(pattern_features) >= 3:
                        avg_angle = 360.0 / len(pattern_features)
                        feature_ids = [features[idx].feature_id for idx in pattern_features]
                        pattern = FeaturePattern(
                            pattern_type=PatternType.CIRCULAR,
                            feature_ids=feature_ids,
                            pattern_count=len(feature_ids),
                            angle=avg_angle,
                            center=circle_center,
                            radius=radius,
                            confidence=0.9
                        )
                        patterns.append(pattern)
                        return patterns
        
        return patterns
    
    def detect_grid_patterns(self, features: List) -> List[FeaturePattern]:
        """
        Detect 2D grid patterns (rows and columns) and verify exact grid membership.
        """
        patterns = []
        valid = [(f, self._get_feature_center(f)) for f in features]
        valid = [(f, c) for f, c in valid if c is not None]
        if len(valid) < 4:
            return patterns
        
        features = [f for f, _ in valid]
        centers = [c for _, c in valid]
        
        x_spacings = []
        y_spacings = []
        for i in range(len(centers)):
            for j in range(i + 1, len(centers)):
                dx = abs(centers[j][0] - centers[i][0])
                dy = abs(centers[j][1] - centers[i][1])
                dz = abs(centers[j][2] - centers[i][2])
                if dz < self.POSITION_TOLERANCE:
                    if dx > 0.5:
                        x_spacings.append(dx)
                    if dy > 0.5:
                        y_spacings.append(dy)
        
        if x_spacings and y_spacings:
            x_spacing = self._find_dominant_spacing(x_spacings)
            y_spacing = self._find_dominant_spacing(y_spacings)
            if x_spacing and y_spacing:
                # Verify which features actually lie on the (x_spacing, y_spacing) lattice
                ref_x = min(c[0] for c in centers)
                ref_y = min(c[1] for c in centers)
                ref_z = centers[0][2]
                verified = []
                for idx, c in enumerate(centers):
                    if abs(c[2] - ref_z) > self.POSITION_TOLERANCE:
                        continue
                    rx = (c[0] - ref_x) / x_spacing
                    ry = (c[1] - ref_y) / y_spacing
                    err_x = abs(rx - round(rx)) * x_spacing
                    err_y = abs(ry - round(ry)) * y_spacing
                    if err_x < self.POSITION_TOLERANCE and err_y < self.POSITION_TOLERANCE:
                        verified.append(idx)
                
                if len(verified) >= 4:
                    distinct_rows = len({round((centers[i][1] - ref_y) / y_spacing) for i in verified})
                    distinct_cols = len({round((centers[i][0] - ref_x) / x_spacing) for i in verified})
                    if distinct_rows >= 2 and distinct_cols >= 2:
                        feature_ids = [features[idx].feature_id for idx in verified]
                        pattern = FeaturePattern(
                            pattern_type=PatternType.GRID,
                            feature_ids=feature_ids,
                            pattern_count=len(feature_ids),
                            spacing=min(x_spacing, y_spacing),
                            confidence=0.85
                        )
                        patterns.append(pattern)
        
        return patterns
    
    def detect_mirror_patterns(self, features: List) -> List[FeaturePattern]:
        """
        Detect mirror symmetry across XY, XZ, YZ planes (excluding on-plane features).
        """
        patterns = []
        valid = [(f, self._get_feature_center(f)) for f in features]
        valid = [(f, c) for f, c in valid if c is not None]
        if len(valid) < 2:
            return patterns
        
        features = [f for f, _ in valid]
        centers = [c for _, c in valid]
        
        mirror_planes = [
            ('XY', 2),  # Mirror across XY plane (flip Z)
            ('XZ', 1),  # Mirror across XZ plane (flip Y)
            ('YZ', 0)   # Mirror across YZ plane (flip X)
        ]
        
        for plane_name, flip_axis in mirror_planes:
            mirrored_pairs = []
            used_indices = set()
            
            for i in range(len(features)):
                if i in used_indices:
                    continue
                # Ignore features lying directly on the mirror plane
                if abs(centers[i][flip_axis]) < self.POSITION_TOLERANCE:
                    continue
                
                mirrored_pos = list(centers[i])
                mirrored_pos[flip_axis] = -mirrored_pos[flip_axis]
                
                for j in range(i + 1, len(features)):
                    if j in used_indices:
                        continue
                    if abs(centers[j][flip_axis]) < self.POSITION_TOLERANCE:
                        continue
                    if not self._diameters_match(features[i], features[j]):
                        continue
                    pair_sep = math.sqrt(sum((centers[j][d] - centers[i][d])**2 for d in range(3)))
                    if pair_sep <= 1.0:
                        continue
                    dist = math.sqrt(sum((centers[j][d] - mirrored_pos[d])**2 for d in range(3)))
                    if dist < self.POSITION_TOLERANCE:
                        mirrored_pairs.append((i, j))
                        used_indices.add(i)
                        used_indices.add(j)
                        break
            
            if len(mirrored_pairs) >= 1:
                feature_ids = []
                for pair in mirrored_pairs:
                    feature_ids.extend([features[pair[0]].feature_id, features[pair[1]].feature_id])
                
                pattern = FeaturePattern(
                    pattern_type=PatternType.MIRROR,
                    feature_ids=feature_ids,
                    pattern_count=len(feature_ids),
                    direction=(plane_name,),
                    confidence=0.85
                )
                patterns.append(pattern)
        
        return patterns
    
    def _is_on_line(self, line_point: Tuple, direction: Tuple, spacing: float, 
                    test_point: Tuple) -> bool:
        """Check if a point lies on a line within tolerance"""
        # Calculate distance from point to line
        dx = test_point[0] - line_point[0]
        dy = test_point[1] - line_point[1]
        dz = test_point[2] - line_point[2]
        
        # Projection onto line
        proj = dx * direction[0] + dy * direction[1] + dz * direction[2]
        
        # Point on line closest to test point
        closest_x = line_point[0] + proj * direction[0]
        closest_y = line_point[1] + proj * direction[1]
        closest_z = line_point[2] + proj * direction[2]
        
        # Distance from test point to line
        dist = math.sqrt(
            (test_point[0] - closest_x)**2 +
            (test_point[1] - closest_y)**2 +
            (test_point[2] - closest_z)**2
        )
        
        return dist < self.POSITION_TOLERANCE
    
    def _distance_along_line(self, line_point: Tuple, direction: Tuple, 
                            test_point: Tuple) -> float:
        """Calculate distance along line from line_point to projection of test_point"""
        dx = test_point[0] - line_point[0]
        dy = test_point[1] - line_point[1]
        dz = test_point[2] - line_point[2]
        
        proj = dx * direction[0] + dy * direction[1] + dz * direction[2]
        return proj
    
    def _calculate_circle_center_3d(self, p1: Tuple, p2: Tuple, p3: Tuple) -> Optional[Tuple]:
        """Calculate circle center from 3 points in 3D space"""
        # Simplified: assume points are coplanar in XY plane
        # For production, would use full 3D circle fitting
        
        x1, y1 = p1[0], p1[1]
        x2, y2 = p2[0], p2[1]
        x3, y3 = p3[0], p3[1]
        
        # Calculate circle center in 2D
        d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
        
        if abs(d) < 0.001:  # Collinear points
            return None
        
        ux = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + 
              (x3**2 + y3**2) * (y1 - y2)) / d
        uy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + 
              (x3**2 + y3**2) * (x2 - x1)) / d
        
        # Use average Z
        uz = (p1[2] + p2[2] + p3[2]) / 3.0
        
        return (ux, uy, uz)
    
    def _find_dominant_spacing(self, spacings: List[float]) -> Optional[float]:
        """Find the most common spacing value from a list"""
        if not spacings:
            return None
        
        # Group similar spacings
        spacing_groups = {}
        for spacing in spacings:
            found_group = False
            for key in spacing_groups:
                if abs(spacing - key) < self.POSITION_TOLERANCE:
                    spacing_groups[key].append(spacing)
                    found_group = True
                    break
            if not found_group:
                spacing_groups[spacing] = [spacing]
        
        # Find largest group
        max_group = max(spacing_groups.values(), key=len)
        if len(max_group) >= 2:
            return sum(max_group) / len(max_group)
        
        return None
