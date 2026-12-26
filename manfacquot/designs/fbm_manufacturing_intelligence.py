"""
FBM Manufacturing Intelligence Module
Provides comprehensive manufacturing analysis and optimization suggestions
as added value to manufacturers using FBM system capabilities
"""
import logging
import math
from typing import Dict, List, Optional, Tuple
from decimal import Decimal
from enum import Enum

logger = logging.getLogger(__name__)

# Import FBM modules
try:
    import sys
    import os
    FBM_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'FBM')
    if FBM_DIR not in sys.path:
        sys.path.insert(0, FBM_DIR)
    
    from tool_library import tool_library, ToolType, ToolMaterial
    from material_database import material_db, MaterialType
    from toolpath_optimizer import toolpath_optimizer
    from quality_control import quality_controller
    from advanced_algorithms import feature_classifier, adjacency_analyzer, machinability_scorer
    
    FBM_INTELLIGENCE_AVAILABLE = True
except ImportError as e:
    FBM_INTELLIGENCE_AVAILABLE = False
    logger.warning(f"FBM intelligence modules not available: {e}")

class ManufacturingProcess(str, Enum):
    # Subtractive (Machining)
    MILLING_3_AXIS = "milling_3_axis"
    MILLING_4_AXIS = "milling_4_axis"
    MILLING_5_AXIS = "milling_5_axis"
    TURNING_STANDARD = "turning_standard"
    TURNING_LIVE_TOOLING = "turning_live_tooling" # Mill-Turn
    SWISS_TURNING = "swiss_turning"
    EDM_WIRE = "edm_wire"
    EDM_SINKER = "edm_sinker"
    GRINDING_SURFACE = "grinding_surface"
    GRINDING_CYLINDRICAL = "grinding_cylindrical"
    BROACHING = "broaching"
    GEAR_HOBBING = "gear_hobbing"
    
    # Forming (Metal)
    SHEET_LASER_CUT = "sheet_laser_cut"
    SHEET_WATERJET = "sheet_waterjet"
    SHEET_PUNCH = "sheet_punch"
    SHEET_BEND_BRAKE = "sheet_bend_brake"
    STAMPING = "stamping"
    DEEP_DRAW = "deep_draw"
    FORGING_COLD = "forging_cold"
    FORGING_HOT = "forging_hot"
    EXTRUSION_METAL = "extrusion_metal"
    HYDROFORMING = "hydroforming"
    SPINNING_METAL = "spinning_metal"
    ROLL_FORMING = "roll_forming"
    
    # Casting
    CASTING_DIE = "casting_die"
    CASTING_SAND = "casting_sand"
    CASTING_INVESTMENT = "casting_investment"
    CASTING_PLASTER = "casting_plaster"
    CASTING_CENTRIFUGAL = "casting_centrifugal"
    
    # Molding (Plastic/Rubber)
    INJECTION_MOLDING = "injection_molding"
    OVERMOLDING = "overmolding"
    INSERT_MOLDING = "insert_molding"
    COMPRESSION_MOLDING = "compression_molding"
    BLOW_MOLDING = "blow_molding"
    ROTATIONAL_MOLDING = "rotational_molding"
    VACUUM_FORMING = "vacuum_forming"
    EXTRUSION_PLASTIC = "extrusion_plastic"
    URETHANE_CASTING = "urethane_casting"
    
    # Additive (3D Printing)
    ADDITIVE_FDM = "additive_fdm"
    ADDITIVE_SLA = "additive_sla"
    ADDITIVE_SLS_MJF = "additive_sls_mjf"
    ADDITIVE_DMLS_METAL = "additive_dmls_metal"
    ADDITIVE_POLYJET = "additive_polyjet"
    ADDITIVE_DLP = "additive_dlp"
    
    # Fabrication / Joining
    WELDING_TIG = "welding_tig"
    WELDING_MIG = "welding_mig"
    WELDING_SPOT = "welding_spot"
    WELDING_LASER = "welding_laser"
    WELDING_ELECTRON_BEAM = "welding_electron_beam"
    BRAZING = "brazing"
    SOLDERING = "soldering"
    RIVETING = "riveting"
    ADHESIVE_BONDING = "adhesive_bonding"

    # Composites
    COMPOSITE_HAND_LAYUP = "composite_hand_layup"
    COMPOSITE_RTM = "composite_rtm"
    COMPOSITE_AUTOCLAVE = "composite_autoclave"
    COMPOSITE_FILAMENT_WINDING = "composite_filament_winding"
    
    # Finishing - Surface/Conversion
    ANODIZE_TYPE_II = "anodize_type_ii_sulfuric" # Standard Color
    ANODIZE_TYPE_III = "anodize_type_iii_hardcoat" # Hard
    CHEM_FILM = "chem_film_alodine" # Conversion coat
    PASSIVATION = "passivation" # Steel
    ELECTROPOLISHING = "electropolishing"
    BLACK_OXIDE = "black_oxide"
    PHOSPHATE_COATING = "phosphate_coating"
    CHROMATE_CONVERSION = "chromate_conversion"
    
    # Finishing - Plating
    PLATING_ZINC = "plating_zinc"
    PLATING_NICKEL = "plating_nickel"
    PLATING_ELECTROLESS_NICKEL = "plating_electroless_nickel"
    PLATING_CHROME = "plating_chrome"
    PLATING_TIN = "plating_tin"
    PLATING_SILVER = "plating_silver"
    PLATING_GOLD = "plating_gold"
    PLATING_CADMIUM = "plating_cadmium"

    # Finishing - Mechanical / Cosmetic
    BEAD_BLAST = "bead_blast"
    TUMBLING = "tumbling"
    BRUSHING = "brushing"
    POLISHING_BUFFING = "polishing_buffing"
    LAPPING = "lapping"
    HONING = "honing"
    POWDER_COATING = "powder_coating"
    WET_PAINTING = "wet_painting"
    SILK_SCREENING = "silk_screening"
    LASER_ENGRAVING = "laser_engraving"
    
    # Heat Treatment
    ANNEALING = "annealing"
    TEMPERING = "tempering"
    QUENCHING = "quenching"
    NORMALIZING = "normalizing"
    CASE_HARDENING = "case_hardening"
    NITRIDING = "nitriding"
    CARBURIZING = "carburizing"
    STRESS_RELIEVING = "stress_relieving"
    CRYOGENIC_TREATMENT = "cryogenic_treatment"
    
    # Advanced Machining
    GUN_DRILLING = "gun_drilling"
    THREAD_ROLLING = "thread_rolling"
    GEAR_GRINDING = "gear_grinding"

class FBMManufacturingIntelligence:
    """
    Provides comprehensive manufacturing intelligence using all FBM capabilities.
    This adds value for manufacturers beyond just pricing.
    """
    
    def __init__(self):
        # We allow running without full FBM modules for partial logic (the decision tree)
        pass # if not FBM_INTELLIGENCE_AVAILABLE: logger.warning("FBM modules missing, some deep analysis will be simulated.")
    
    def _orientation_axis(self, orient) -> str:
        """Normalize orientation (string or {x,y,z} dict) to a canonical axis label."""
        if isinstance(orient, str):
            val = orient.strip().upper().lstrip('+-')
            return val if val in ('X', 'Y', 'Z') else orient
        if isinstance(orient, dict):
            try:
                x = abs(float(orient.get('x', 0.0)))
                y = abs(float(orient.get('y', 0.0)))
                z = abs(float(orient.get('z', 0.0)))
            except (TypeError, ValueError):
                return 'Angled'
            if z > 0.9:
                return 'Z'
            if x > 0.9:
                return 'X'
            if y > 0.9:
                return 'Y'
            return 'Angled'
        return 'Z'

    def _parse_tolerance_band_mm(self, tolerance_str: Optional[str]) -> float:
        """Parse part-level tolerance text (e.g. '±0.05mm', '+/-0.02', 'ISO 2768-f') into bilateral +/- mm."""
        if not tolerance_str:
            return 0.1
        import re
        s = str(tolerance_str).lower().strip()
        if 'iso 2768-f' in s or 'fine' in s:
            return 0.05
        if 'iso 2768-m' in s or 'medium' in s:
            return 0.1
        if 'iso 2768-c' in s or 'coarse' in s:
            return 0.2
        if 'precision' in s or 'ultra' in s:
            return 0.01
        if 'tight' in s:
            return 0.025
        m = re.search(r'(?:±|\+/-|\+\s*/\s*-)?\s*([0-9]*\.?[0-9]+)\s*(mm|um|µm|in|")?', s)
        if m:
            val = float(m.group(1))
            unit = m.group(2) or 'mm'
            if unit in ('um', 'µm'):
                val *= 0.001
            elif unit in ('in', '"'):
                val *= 25.4
            if 0.0005 <= val <= 5.0:
                return val
        return 0.1

    def _classify_feature_category(self, feature_type: str) -> str:
        """Map any FBM feature_type string to one of 6 engineering categories."""
        ft = (feature_type or '').lower()
        if any(k in ft for k in ('hole', 'bore', 'countersink', 'counterbore', 'thread', 'drill')):
            return 'Holes & Bores'
        if any(k in ft for k in ('t-slot', 'slot', 'groove', 'keyway', 'dovetail', 'o-ring', 'open flat', 'flat')):
            return 'Slots & Grooves'
        if 'pocket' in ft:
            return 'Pockets & Cavities'
        if any(k in ft for k in ('boss', 'turn', 'stud', 'rib', 'shaft')):
            return 'Bosses & Turned'
        if any(k in ft for k in ('fillet', 'chamfer', 'blend', 'edge')):
            return 'Fillets & Chamfers'
        return 'Surfaces & Planar'

    def _map_material_type(self, material_name: str):
        """Map free-text material name to FBM MaterialType enum when available."""
        if not FBM_INTELLIGENCE_AVAILABLE:
            return None
        s = (material_name or '').lower()
        checks = [
            (('7075',), 'ALUMINUM_7075'),
            (('6061', 'aluminum', 'aluminium', 'al-'), 'ALUMINUM_6061'),
            (('316',), 'STEEL_STAINLESS_316'),
            (('304', 'stainless', '17-4'), 'STEEL_STAINLESS_304'),
            (('tool steel', 'd2', 'a2', 'o1'), 'STEEL_TOOL'),
            (('4140', 'alloy steel'), 'STEEL_4140'),
            (('mild', '1018', '1045', 'carbon', 'steel'), 'STEEL_MILD'),
            (('titanium', 'ti-6al', 'ti6al'), 'TITANIUM_6AL4V'),
            (('inconel',), 'INCONEL_718'),
            (('brass',), 'BRASS'),
            (('copper',), 'COPPER'),
            (('delrin', 'acetal', 'pom'), 'PLASTIC_DELRIN'),
            (('nylon', 'pa6', 'pa12'), 'PLASTIC_NYLON'),
            (('peek',), 'PLASTIC_PEEK'),
            (('polycarbonate', 'pc'), 'PLASTIC_PC'),
            (('abs',), 'PLASTIC_ABS'),
            (('acrylic', 'pmma'), 'PLASTIC_ACRYLIC'),
        ]
        for keywords, member_name in checks:
            if any(k in s for k in keywords) and hasattr(MaterialType, member_name):
                return getattr(MaterialType, member_name)
        return getattr(MaterialType, 'ALUMINUM_6061', None)

    def _map_tool_type(self, tool_type_str: str):
        """Map operation tool_type string to tool_library.ToolType enum."""
        if not FBM_INTELLIGENCE_AVAILABLE:
            return None
        t = (tool_type_str or '').lower()
        if 't-slot' in t or 'tslot' in t:
            return getattr(ToolType, 'T_SLOT_CUTTER', None)
        if 'threading insert' in t or 'single-point' in t:
            return getattr(ToolType, 'OD_THREADING_INSERT', None) or getattr(ToolType, 'THREAD_MILL', None)
        if 'thread' in t or 'tap' in t:
            return getattr(ToolType, 'THREAD_MILL', None)
        if 'taper ream' in t or 'ream' in t:
            return getattr(ToolType, 'REAMER', None)
        if 'od turning' in t or 'groov' in t or 'part' in t:
            return getattr(ToolType, 'BORING_BAR', None)
        if 'chamfer' in t or 'countersink' in t:
            return getattr(ToolType, 'CHAMFER_MILL', None)
        if 'ball' in t:
            return getattr(ToolType, 'BALL_END_MILL', None)
        if 'face' in t:
            return getattr(ToolType, 'FACE_MILL', None)
        if 'spot' in t:
            return getattr(ToolType, 'SPOT_DRILL', None)
        if 'drill' in t:
            return getattr(ToolType, 'DRILL', None)
        if 'boring' in t:
            return getattr(ToolType, 'BORING_BAR', None)
        if 'end' in t or 'mill' in t:
            return getattr(ToolType, 'END_MILL', None)
        return getattr(ToolType, 'END_MILL', None)

    def determine_manufacturing_requirements(
        self, geometric_data: Dict, material: str, quantity: int, tolerances: Optional[str] = None
    ) -> Dict:
        """
        Extensive Logic to determine the optimal manufacturing process.
        """
        requirements = {
            "primary_process": None,
            "alternative_processes": [],
            "secondary_operations": [],
            "machines_required": [],
            "constraints": [],
            "reasoning": []
        }
        
        fbm_features = geometric_data.get('fbm_features', [])
        
        # 1. Material Analysis
        material_type = self._classify_material(material)
        
        # 2. Topology Analysis (Inferred from features/bbox if full topology not available)
        bbox = geometric_data.get('bbox_mm', [0, 0, 0]) or [0, 0, 0]
        sorted_bbox = sorted(float(d or 0.0) for d in bbox) if len(bbox) == 3 else [0.0, 0.0, 0.0]
        is_sheet_like = False
        is_cylindrical = False
        
        # Heuristic: Sheet like if one dimension is significantly smaller (< 6mm or aspect ratio > 10)
        thickness = sorted_bbox[0]
        if thickness > 0 and (sorted_bbox[1] / thickness > 10) and thickness < 6.0:
            is_sheet_like = True
            
        # Heuristic: Cylindrical if we have explicit Turn features OR 2 bbox dims match closely AND turned bosses exist
        turn_features = [
            f for f in fbm_features
            if f.get('feature_type') in ['Turn', 'Bore', 'Groove_External', 'Thread_External']
            or any('turned' in str(n).lower() for n in (f.get('manufacturing_notes') or []))
        ]
        two_dims_equal = False
        if len(sorted_bbox) == 3 and sorted_bbox[2] > 0:
            if sorted_bbox[0] > 0 and abs(sorted_bbox[1] - sorted_bbox[0]) / sorted_bbox[1] < 0.08 and sorted_bbox[2] > sorted_bbox[1] * 1.15:
                two_dims_equal = True
            elif sorted_bbox[1] > 0 and abs(sorted_bbox[2] - sorted_bbox[1]) / sorted_bbox[2] < 0.08 and sorted_bbox[1] > sorted_bbox[0] * 1.15:
                two_dims_equal = True
        turned_ratio = len(turn_features) / max(len(fbm_features), 1)
        if geometric_data.get('is_cylindrical', False) or (two_dims_equal and (turned_ratio >= 0.15 or any(f.get('feature_type') == 'Circular Boss' for f in fbm_features))):
            is_cylindrical = True
            
        # 3. Complexity & Constraints
        has_undercuts = geometric_data.get('machinability_assessment', {}).get('has_undercuts', False)
        min_tolerance = self._parse_tolerance_band_mm(tolerances)
        for f in fbm_features:
            tol = f.get('tolerance_mm')
            if tol is not None and isinstance(tol, (int, float)) and tol < min_tolerance:
                min_tolerance = float(tol)
            tol_label = str(f.get('tolerance') or '').lower()
            if tol_label == 'precision':
                min_tolerance = min(min_tolerance, 0.01)
            elif tol_label == 'tight':
                min_tolerance = min(min_tolerance, 0.025)
        
        requires_high_precision = min_tolerance < 0.02
        requires_grinding = min_tolerance < 0.005
        
        # --- DECISION TREE EXECUTION ---
        if material_type == 'plastic':
            requirements = self._evaluate_plastic_processes(requirements, quantity, is_sheet_like, fbm_features)
        elif material_type == 'metal':
            requirements = self._evaluate_metal_processes(
                requirements, quantity, is_sheet_like, is_cylindrical, has_undercuts,
                requires_high_precision, requires_grinding, fbm_features, bbox
            )
            
        # Suggest compatible finishes based on material
        requirements = self._suggest_finishes(requirements, material)
        
        if not requirements['primary_process']:
            requirements['primary_process'] = ManufacturingProcess.MILLING_3_AXIS
            requirements['reasoning'].append("Defaulting to 3-Axis Milling.")

        return requirements

    def _classify_material(self, material_name: str) -> str:
        """Simple classifier."""
        normalized = (material_name or '').lower()
        if any(x in normalized for x in ['aluminum', 'aluminium', 'steel', 'titanium', 'brass', 'copper', 'inconel', 'iron']):
            return 'metal'
        if any(x in normalized for x in ['abs', 'nylon', 'pla', 'peek', 'polycarbonate', 'delrin', 'acrylic', 'polyurethane']):
            return 'plastic'
        return 'metal' # Default conservative

    def _suggest_finishes(self, reqs, material_name: str) -> Dict:
        """
        Suggests appropriate finishing processes based on material properties.
        """
        norm_mat = (material_name or '').lower()
        
        if 'aluminum' in norm_mat or 'aluminium' in norm_mat or 'al-' in norm_mat or '6061' in norm_mat or '7075' in norm_mat:
            reqs['secondary_operations'].append(ManufacturingProcess.ANODIZE_TYPE_II)
            reqs['alternative_processes'].append(ManufacturingProcess.CHEM_FILM)
            reqs['alternative_processes'].append(ManufacturingProcess.ANODIZE_TYPE_III)
            reqs['reasoning'].append("Suggested Anodizing (Type II) for Aluminum corrosion resistance.")
        elif 'steel' in norm_mat and 'stainless' not in norm_mat:
            if 'tool' in norm_mat:
                reqs['secondary_operations'].append(ManufacturingProcess.BLACK_OXIDE)
            else:
                reqs['secondary_operations'].append(ManufacturingProcess.PLATING_ZINC)
                reqs['reasoning'].append("Suggested Zinc Plating for Steel corrosion resistance.")
        elif 'stainless' in norm_mat or '304' in norm_mat or '316' in norm_mat or '17-4' in norm_mat:
            reqs['secondary_operations'].append(ManufacturingProcess.PASSIVATION)
            reqs['reasoning'].append("Suggested Passivation for Stainless Steel.")
            if '17-4' in norm_mat:
                reqs['secondary_operations'].append(ManufacturingProcess.TEMPERING)
                reqs['machines_required'].append("Heat Treat Oven")
        elif 'titanium' in norm_mat:
            reqs['alternative_processes'].append(ManufacturingProcess.ANODIZE_TYPE_II)
            
        return reqs

    def _evaluate_plastic_processes(self, reqs, quantity, is_sheet, features) -> Dict:
        if quantity > 1000:
            reqs['primary_process'] = ManufacturingProcess.INJECTION_MOLDING
            reqs['machines_required'].append("Injection Molding Machine")
            reqs['reasoning'].append(f"High quantity ({quantity}) justifies Injection Molding tooling costs.")
            return reqs
        if is_sheet:
            reqs['primary_process'] = ManufacturingProcess.SHEET_LASER_CUT
            reqs['alternative_processes'].append(ManufacturingProcess.SHEET_WATERJET)
            reqs['machines_required'].append("CO2 Laser Cutter")
            reqs['reasoning'].append("Sheet geometry detected; Laser Cutting is optimal for plastics.")
            return reqs
        is_hollow_complex = any('Internal_Void' in str(f.get('feature_type', '')) for f in features)
        if quantity < 50:
            if is_hollow_complex:
                reqs['primary_process'] = ManufacturingProcess.ADDITIVE_SLS_MJF
                reqs['machines_required'].append("SLS 3D Printer")
                reqs['reasoning'].append("Complex internal geometry typically requires Additive Manufacturing (SLS).")
            else:
                reqs['primary_process'] = ManufacturingProcess.MILLING_3_AXIS
                reqs['alternative_processes'].append(ManufacturingProcess.ADDITIVE_FDM)
                reqs['reasoning'].append("Low volume plastic, suitable for machining or printing.")
        else:
            reqs['primary_process'] = ManufacturingProcess.MILLING_3_AXIS
            reqs['machines_required'].append("VMC")
            reqs['reasoning'].append("Mid-volume plastic production, suitable for CNC Machining.")
        return reqs

    def _evaluate_metal_processes(self, reqs, quantity, is_sheet, is_circular, has_undercuts, high_prec, very_high_prec, features, bbox) -> Dict:
        # 1. SHEET METAL
        if is_sheet and not is_circular:
            reqs['primary_process'] = ManufacturingProcess.SHEET_LASER_CUT
            reqs['alternative_processes'].append(ManufacturingProcess.SHEET_WATERJET)
            reqs['machines_required'].append("Fiber Laser")
            if any('Bend' in str(f.get('feature_type', '')) for f in features):
                reqs['secondary_operations'].append(ManufacturingProcess.SHEET_BEND_BRAKE)
                reqs['machines_required'].append("Press Brake")
            reqs['reasoning'].append("Geometry recognized as Sheet Metal.")
            return reqs

        # 2. HIGH VOLUME CASTING / FORGING
        if quantity > 2000:
            reqs['primary_process'] = ManufacturingProcess.CASTING_DIE
            reqs['alternative_processes'].append(ManufacturingProcess.CASTING_INVESTMENT)
            reqs['reasoning'].append(f"High volume ({quantity}) generally optimized for Die Casting.")
            return reqs

        # 3. TURNING / CYLINDRICAL
        if is_circular:
            milling_features = [
                f for f in features
                if any(k in str(f.get('feature_type', '')) for k in ('Pocket', 'Slot', 'Flat', 'T-Slot'))
            ]
            if len(milling_features) > 0:
                reqs['primary_process'] = ManufacturingProcess.TURNING_LIVE_TOOLING
                reqs['machines_required'].append("Mill-Turn Center")
                reqs['reasoning'].append("Cylindrical part with milled features requires Live Tooling Lathe.")
            elif min(bbox) < 3.0 or max(bbox) < 25.0:
                if quantity > 50:
                    reqs['primary_process'] = ManufacturingProcess.SWISS_TURNING
                    reqs['machines_required'].append("Swiss Lathe")
                    reqs['reasoning'].append("Small cylindrical part, high quantity: High precision Swiss Turning.")
                else:
                    reqs['primary_process'] = ManufacturingProcess.TURNING_STANDARD
                    reqs['machines_required'].append("CNC Lathe")
            else:
                reqs['primary_process'] = ManufacturingProcess.TURNING_STANDARD
                reqs['machines_required'].append("CNC Lathe")
                reqs['reasoning'].append("Standard cylindrical geometry.")
            return reqs

        # 4. MACHINING (DEFAULT FOR METALS)
        axes = {self._orientation_axis(f.get('orientation')) for f in features if f.get('orientation') is not None}
        non_z_axes = axes - {'Z'}
        if has_undercuts:
            reqs['primary_process'] = ManufacturingProcess.MILLING_5_AXIS
            reqs['machines_required'].append("5-Axis VMC")
            reqs['reasoning'].append("Complex geometry or undercuts detected requiring 5-Axis machining.")
        elif non_z_axes:
            reqs['primary_process'] = ManufacturingProcess.MILLING_4_AXIS
            reqs['alternative_processes'].append(ManufacturingProcess.MILLING_3_AXIS)
            reqs['machines_required'].append("4-Axis VMC")
            reqs['reasoning'].append(f"Multi-sided features detected across axes: {', '.join(sorted(axes))}.")
        else:
            reqs['primary_process'] = ManufacturingProcess.MILLING_3_AXIS
            reqs['machines_required'].append("3-Axis VMC")
            reqs['reasoning'].append("Standard prismatic geometry.")
            
        # 5. SPECIALTY OPERATIONS (EDM / GRINDING)
        sharp_internal_corners = any(
            'Pocket' in str(f.get('feature_type', '')) and float(f.get('corner_radius', 1) or 1) < 0.2
            for f in features
        )
        if sharp_internal_corners and min(bbox) > 5.0:
            reqs['secondary_operations'].append(ManufacturingProcess.EDM_SINKER)
            reqs['reasoning'].append("Sharp internal corners detected (Radius < 0.2mm), likely requiring Sinker EDM.")
            
        if very_high_prec or high_prec:
            reqs['secondary_operations'].append(ManufacturingProcess.GRINDING_SURFACE)
            reqs['reasoning'].append("Tight tolerances detected; finish grinding may be required on critical faces.")

        return reqs

    def generate_comprehensive_analysis(
        self, geometric_data: Dict, material: str, quantity: int, tolerances: Optional[str] = None
    ) -> Dict:
        """
        Generate complete manufacturing intelligence report.
        """
        if not geometric_data.get('fbm_features'):
            return {"available": False, "reason": "FBM analysis not performed"}
        
        requirements = self.determine_manufacturing_requirements(
            geometric_data, material, quantity, tolerances=tolerances
        )
        material_analysis = self.analyze_material_requirements(material, geometric_data)
        setup_plan, stock_analysis = self.compute_setups_and_stock(
            geometric_data, material, material_analysis=material_analysis
        )
        difficulty = self.assess_manufacturing_difficulty(
            geometric_data,
            material,
            tolerances=tolerances,
            material_analysis=material_analysis,
            setup_plan=setup_plan,
        )
        quality_planning = self.plan_quality_control(geometric_data, tolerances=tolerances)
        tool_analysis = self.analyze_tooling(geometric_data, material)
        optimization_suggestions = self.generate_optimization_suggestions(geometric_data)
        cost_opportunities = self.identify_cost_savings(geometric_data, quantity)
        advanced_insights = self.generate_advanced_insights(geometric_data, setup_plan=setup_plan)

        report = {
            "available": True,
            "difficulty_score": difficulty.get("difficulty_score", 0.0),
            "manufacturing_process_recommendation": requirements,
            "tool_analysis": tool_analysis,
            "material_analysis": material_analysis,
            "setup_plan": setup_plan,
            "stock_analysis": stock_analysis,
            "optimization_suggestions": optimization_suggestions,
            "quality_planning": quality_planning,
            "manufacturing_difficulty": difficulty,
            "cost_opportunities": cost_opportunities,
            "advanced_insights": advanced_insights,
        }
        return report

    def analyze_tooling(self, geometric_data: Dict, material: str) -> Dict:
        """Aggregate unique tooling requirements, estimated wear cost, and specialty tools."""
        fbm_operations = geometric_data.get('fbm_operations', []) or []
        fbm_features = geometric_data.get('fbm_features', []) or []

        grouped: Dict[tuple, Dict] = {}
        for op in fbm_operations:
            tool_type = str(op.get('tool_type') or 'End Mill')
            diam = round(float(op.get('tool_diameter') or 0.0), 2)
            key = (tool_type, diam)
            est_time = float(op.get('estimated_time') or 0.0)
            rpm = int(op.get('spindle_speed') or 0)
            feed = float(op.get('feed_rate') or 0.0)
            fids = op.get('feature_ids')
            if not fids:
                fid = op.get('feature_id')
                fids = [fid] if fid is not None else []

            if key not in grouped:
                grouped[key] = {
                    'tool_type': tool_type,
                    'diameter_mm': diam,
                    'operation_count': 0,
                    'total_time_minutes': 0.0,
                    'max_spindle_speed': rpm,
                    'max_feed_rate': feed,
                    'feature_ids': set(),
                    'is_specialty': False,
                    'specialty_reason': '',
                    'estimated_tool_cost': 0.0,
                    'catalog_match': None,
                }
            entry = grouped[key]
            entry['operation_count'] += 1
            entry['total_time_minutes'] += est_time
            entry['max_spindle_speed'] = max(entry['max_spindle_speed'], rpm)
            entry['max_feed_rate'] = max(entry['max_feed_rate'], feed)
            entry['feature_ids'].update(int(x) for x in fids if x is not None)

        # Build feature depth lookup for long-reach tool detection
        depth_by_fid = {}
        for f in fbm_features:
            if f.get('feature_id') is not None:
                depth_by_fid[int(f['feature_id'])] = float(f.get('depth') or 0.0)

        required_tools = []
        specialty_tools_needed = []
        total_tool_cost = 0.0

        for entry in sorted(grouped.values(), key=lambda e: (-e['total_time_minutes'], e['tool_type'])):
            t_lower = entry['tool_type'].lower()
            diam = entry['diameter_mm']
            reasons = []
            if 0 < diam < 2.0:
                reasons.append(f"Micro diameter (Ø{diam:.2f}mm)")
            if any(k in t_lower for k in ('t-slot', 'tslot', 'thread', 'boring', 'ball', 'reamer')):
                reasons.append("Specialty geometry cutter")
            max_depth = max((depth_by_fid.get(fid, 0.0) for fid in entry['feature_ids']), default=0.0)
            if diam > 0 and max_depth > diam * 4.0:
                reasons.append(f"Long reach required (L/D {(max_depth / diam):.1f})")

            # Lookup cost in tool_library when available
            tool_cost = None
            if FBM_INTELLIGENCE_AVAILABLE and tool_library is not None:
                try:
                    mapped_type = self._map_tool_type(entry['tool_type'])
                    matched = tool_library.find_tool(mapped_type, diam, tolerance=1.0) if (mapped_type and diam > 0) else None
                    if matched is not None:
                        entry['catalog_match'] = getattr(matched, 'tool_id', None) or getattr(matched, 'name', None)
                        tool_cost = float(tool_library.calculate_tool_cost_per_operation(matched, max(entry['total_time_minutes'], 1.0)))
                except Exception:
                    tool_cost = None

            if tool_cost is None:
                # Transparent wear-cost estimate scaled by cutter class & runtime
                hourly_wear = 18.0 if reasons else 8.0
                tool_cost = (max(entry['total_time_minutes'], 1.0) / 60.0) * hourly_wear

            entry['estimated_tool_cost'] = round(tool_cost, 2)
            entry['total_time_minutes'] = round(entry['total_time_minutes'], 2)
            entry['feature_ids'] = sorted(entry['feature_ids'])
            if reasons:
                entry['is_specialty'] = True
                entry['specialty_reason'] = '; '.join(reasons)
                specialty_tools_needed.append(f"{entry['tool_type']} Ø{diam:.1f}mm ({entry['specialty_reason']})")

            total_tool_cost += entry['estimated_tool_cost']
            required_tools.append(entry)

        recommendations = []
        if len(required_tools) > 8:
            recommendations.append("Consolidate similar tool diameters to reduce ATC tool changes and setup cost.")
        if specialty_tools_needed:
            recommendations.append("Verify stock/availability of specialty cutters before quoting lead time.")
        if any(r['diameter_mm'] > 0 and r['diameter_mm'] < 3.0 for r in required_tools):
            recommendations.append("Use peck cycles and reduced feedrates on small-diameter tools to prevent breakage.")
        if not recommendations and required_tools:
            recommendations.append("Standard CNC tooling covers all detected operations.")

        return {
            "required_tools": required_tools,
            "total_tool_cost_estimate": round(total_tool_cost, 2),
            "specialty_tools_needed": specialty_tools_needed,
            "tool_change_count": max(len(required_tools) - 1, 0),
            "unique_tool_count": len(required_tools),
            "recommendations": recommendations,
        }

    def analyze_material_requirements(self, material: str, geometric_data: Dict) -> Dict:
        """Query material_db for real physical properties, machinability, coolant, and stock cost."""
        volume_cm3 = float(geometric_data.get('volume_cm3') or 0.0)
        result = {
            "material": material or "Aluminum 6061",
            "status": "Analyzed",
            "category": self._classify_material(material or "Aluminum 6061").title(),
            "density_g_cm3": None,
            "hardness": "Standard",
            "tensile_strength_mpa": None,
            "machinability_rating": 7.0,
            "chip_formation": "Continuous",
            "thermal_conductivity": None,
            "heat_affected": False,
            "recommended_coolant": "Flood Coolant",
            "cutting_speed_m_min": None,
            "estimated_part_weight_g": None,
            "estimated_stock_cost_usd": None,
            "surface_finish_strategy": None,
            "notes": [],
        }

        if FBM_INTELLIGENCE_AVAILABLE and material_db is not None:
            try:
                m_enum = self._map_material_type(material)
                if m_enum is not None:
                    props = material_db.get_material_properties(m_enum)
                    if props is not None:
                        density = float(getattr(props, 'density', 0.0) or 0.0)
                        result.update({
                            "category": str(material_db.get_material_category(m_enum) or result["category"]).title(),
                            "density_g_cm3": round(density, 2) if density else None,
                            "hardness": str(getattr(props, 'hardness', result["hardness"])),
                            "tensile_strength_mpa": getattr(props, 'tensile_strength', None),
                            "machinability_rating": float(getattr(props, 'machinability_rating', 7.0)),
                            "chip_formation": str(getattr(props, 'chip_formation', 'Continuous')),
                            "thermal_conductivity": getattr(props, 'thermal_conductivity', None),
                            "heat_affected": bool(getattr(props, 'heat_affected', False)),
                            "estimated_part_weight_g": round(volume_cm3 * density, 1) if (volume_cm3 > 0 and density > 0) else None,
                        })
                    try:
                        cut_params = material_db.get_cutting_parameters(m_enum)
                        if cut_params is not None:
                            result["cutting_speed_m_min"] = getattr(cut_params, 'cutting_speed', None)
                    except Exception:
                        pass
                    try:
                        result["recommended_coolant"] = str(material_db.get_coolant_recommendation(m_enum, ToolMaterial.CARBIDE))
                    except Exception:
                        pass
                    try:
                        if volume_cm3 > 0:
                            result["estimated_stock_cost_usd"] = round(float(material_db.estimate_material_cost(m_enum, volume_cm3)), 2)
                    except Exception:
                        pass
                    try:
                        result["surface_finish_strategy"] = str(material_db.get_surface_finish_strategy(m_enum, "Standard"))
                    except Exception:
                        pass
            except Exception as exc:
                logger.warning(f"material_db lookup failed for {material}: {exc}")

        if result["machinability_rating"] < 5.0:
            result["notes"].append("Low machinability material: expect slower cycle times and higher tool wear.")
        if result["heat_affected"]:
            result["notes"].append("Material is heat-sensitive: maintain consistent coolant flow to avoid work hardening.")
        if result["estimated_part_weight_g"] is not None:
            result["notes"].append(f"Estimated finished part mass: {result['estimated_part_weight_g']:.1f} g.")
        return result

    @staticmethod
    def _get_material_density_g_cm3(material: str) -> float:
        m = str(material or '').lower()
        if 'titanium' in m or 'ti-6al' in m:
            return 4.43
        if 'stainless' in m or '304' in m or '316' in m or '17-4' in m:
            return 7.93
        if 'tool steel' in m or 'steel' in m or '4140' in m or '1018' in m:
            return 7.85
        if 'brass' in m:
            return 8.50
        if 'copper' in m:
            return 8.96
        if 'abs' in m:
            return 1.04
        if 'delrin' in m or 'acetal' in m or 'pom' in m:
            return 1.41
        if 'nylon' in m or 'pa6' in m or 'pa12' in m:
            return 1.15
        if 'peek' in m:
            return 1.32
        return 2.70

    @staticmethod
    def _signed_axis_bucket(orient, accessibility: str = 'Top') -> Tuple[str, str, List[float]]:
        """Map a feature orientation dict/str to (axis_key, axis_label, unit_dir)."""
        labels = {
            '+Z': ('+Z', '+Z Top', [0.0, 0.0, 1.0]),
            '-Z': ('-Z', '-Z Bottom', [0.0, 0.0, -1.0]),
            '+X': ('+X', '+X Right', [1.0, 0.0, 0.0]),
            '-X': ('-X', '-X Left', [-1.0, 0.0, 0.0]),
            '+Y': ('+Y', '+Y Back', [0.0, 1.0, 0.0]),
            '-Y': ('-Y', '-Y Front', [0.0, -1.0, 0.0]),
            '5-Axis': ('5-Axis', 'Indexed / 5-Axis', [0.0, 0.0, 1.0]),
        }
        d = None
        if isinstance(orient, dict):
            d = orient
        elif isinstance(orient, str) and orient.strip().startswith('{'):
            import ast
            try:
                parsed = ast.literal_eval(orient)
                if isinstance(parsed, dict):
                    d = parsed
            except Exception:
                d = None
        if d is not None:
            x = float(d.get('x', 0.0) or 0.0)
            y = float(d.get('y', 0.0) or 0.0)
            z = float(d.get('z', 0.0) or 0.0)
            mag = math.sqrt(x * x + y * y + z * z)
            if mag > 1e-6:
                x, y, z = x / mag, y / mag, z / mag
                ax, ay, az = abs(x), abs(y), abs(z)
                if az >= ax and az >= ay and az >= 0.85:
                    return labels['+Z' if z >= 0 else '-Z']
                if ax >= ay and ax >= az and ax >= 0.85:
                    return labels['+X' if x >= 0 else '-X']
                if ay >= ax and ay >= az and ay >= 0.85:
                    return labels['+Y' if y >= 0 else '-Y']
                return ('5-Axis', 'Indexed / 5-Axis', [round(x, 3), round(y, 3), round(z, 3)])
        acc = str(accessibility or 'Top').lower()
        if 'bottom' in acc:
            return labels['-Z']
        if 'side' in acc:
            return labels['+X']
        if 'multi' in acc:
            return labels['5-Axis']
        return labels['+Z']

    @staticmethod
    def _select_standard_round_bar_mm(part_od_mm: float) -> Tuple[float, float]:
        """Select next standard metric round bar diameter with OD-scaled radial clean-up allowance."""
        if part_od_mm <= 40.0:
            radial_per_side = 1.0
        elif part_od_mm <= 100.0:
            radial_per_side = 1.5
        else:
            radial_per_side = 2.0

        min_d = part_od_mm + 2.0 * radial_per_side
        std_bars = (
            6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 30, 32, 35, 38, 40, 42, 45,
            50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 125, 130, 140,
            150, 160, 180, 200, 220, 250, 300,
        )
        for bar in std_bars:
            if bar >= min_d - 1e-6:
                return float(bar), radial_per_side
        return float(math.ceil(min_d / 10.0) * 10.0), radial_per_side

    def compute_setups_and_stock(
        self,
        geometric_data: Dict,
        material: str,
        material_analysis: Optional[Dict] = None,
    ) -> Tuple[List[Dict], Dict]:
        """Group FBM features into physical machining setups and estimate raw stock + cut volume."""
        features = geometric_data.get('fbm_features', []) or []
        operations = geometric_data.get('fbm_operations', []) or []
        raw_bbox = geometric_data.get('bbox_mm') or [0.0, 0.0, 0.0]
        lx = float(raw_bbox[0]) if len(raw_bbox) > 0 and raw_bbox[0] else 0.0
        ly = float(raw_bbox[1]) if len(raw_bbox) > 1 and raw_bbox[1] else 0.0
        lz = float(raw_bbox[2]) if len(raw_bbox) > 2 and raw_bbox[2] else 0.0
        volume_cm3 = float(geometric_data.get('volume_cm3') or 0.0)
        surface_area_cm2 = float(geometric_data.get('surface_area_cm2') or 0.0)

        turned_keywords = ('turn', 'boss', 'thread', 'taper', 'circular groove', 'o-ring')
        turned_features = [
            f for f in features
            if any(k in str(f.get('feature_type') or '').lower() for k in turned_keywords)
        ]
        sorted_dims = sorted([lx, ly, lz])
        two_equal = (
            sorted_dims[1] > 1e-3
            and (abs(sorted_dims[1] - sorted_dims[0]) / sorted_dims[1]) <= 0.12
        )
        is_cylindrical = bool(
            (features and (len(turned_features) / len(features)) >= 0.20)
            or (two_equal and len(turned_features) >= 1)
        )

        stock_allowance_mm = 1.5
        stock_diameter_mm = None
        stock_length_mm = None
        stock_axis: Optional[str] = None

        if is_cylindrical and lx > 0 and ly > 0 and lz > 0:
            # Determine spindle axis by voting over turned_features orientations first,
            # falling back to the unique non-equal bounding-box axis.
            axis_counts: Dict[str, int] = {}
            for f in turned_features:
                if f.get('orientation') is None:
                    continue
                ak, _, _ = self._signed_axis_bucket(f.get('orientation'), f.get('accessibility') or 'Top')
                canon = ak.lstrip('+-') if ak != '5-Axis' else ''
                if canon in ('X', 'Y', 'Z'):
                    axis_counts[canon] = axis_counts.get(canon, 0) + 1

            if axis_counts:
                stock_axis = max(axis_counts.items(), key=lambda kv: kv[1])[0]
            else:
                diffs = [
                    (abs(ly - lz), 'X'),
                    (abs(lx - lz), 'Y'),
                    (abs(lx - ly), 'Z'),
                ]
                diffs.sort(key=lambda t: t[0])
                stock_axis = diffs[0][1]

            if stock_axis == 'X':
                radial_pair, axial_len = (ly, lz), lx
            elif stock_axis == 'Y':
                radial_pair, axial_len = (lx, lz), ly
            else:
                radial_pair, axial_len = (lx, ly), lz

            stock_diameter_mm, radial_allow = self._select_standard_round_bar_mm(max(radial_pair))
            if axial_len <= 50.0:
                axial_allow = 4.0
            elif axial_len <= 150.0:
                axial_allow = 5.0
            else:
                axial_allow = 6.0
            stock_length_mm = round(axial_len + axial_allow, 2)
            stock_allowance_mm = round(radial_allow, 2)

            if stock_axis == 'X':
                stock_bbox_mm = [stock_length_mm, stock_diameter_mm, stock_diameter_mm]
            elif stock_axis == 'Y':
                stock_bbox_mm = [stock_diameter_mm, stock_length_mm, stock_diameter_mm]
            else:
                stock_bbox_mm = [stock_diameter_mm, stock_diameter_mm, stock_length_mm]

            stock_volume_cm3 = (math.pi / 4.0) * (stock_diameter_mm ** 2) * stock_length_mm / 1000.0
            stock_type = "Round Bar"
        else:
            def _plate_pad(dim: float) -> float:
                if dim <= 50.0:
                    return 3.0  # 1.5 mm/side
                if dim <= 150.0:
                    return 4.0  # 2.0 mm/side
                return 6.0  # 3.0 mm/side

            px, py, pz = _plate_pad(lx), _plate_pad(ly), _plate_pad(lz)
            stock_allowance_mm = round(max(px, py, pz) * 0.5, 2) if max(lx, ly, lz) > 0 else 1.5
            stock_bbox_mm = [
                round(max(lx + px, 0.0), 2) if lx > 0 else 0.0,
                round(max(ly + py, 0.0), 2) if ly > 0 else 0.0,
                round(max(lz + pz, 0.0), 2) if lz > 0 else 0.0,
            ]
            stock_volume_cm3 = (stock_bbox_mm[0] * stock_bbox_mm[1] * stock_bbox_mm[2]) / 1000.0
            stock_type = "Plate / Block"

        if volume_cm3 > 0 and stock_volume_cm3 < volume_cm3 * 1.05:
            stock_volume_cm3 = volume_cm3 * 1.15
        stock_volume_cm3 = round(stock_volume_cm3, 2)
        total_cut_volume_cm3 = round(max(0.0, stock_volume_cm3 - volume_cm3), 2)
        buy_to_fly_ratio = round(stock_volume_cm3 / volume_cm3, 2) if volume_cm3 > 0 else 1.0

        density = self._get_material_density_g_cm3(material)
        if isinstance(material_analysis, dict) and material_analysis.get('density_g_cm3'):
            try:
                density = float(material_analysis['density_g_cm3'])
            except (TypeError, ValueError):
                pass
        estimated_part_weight_g = round(volume_cm3 * density, 1)
        estimated_stock_weight_g = round(stock_volume_cm3 * density, 1)

        stock_analysis = {
            "stock_type": stock_type,
            "stock_axis": stock_axis,
            "stock_allowance_mm": stock_allowance_mm,
            "part_bbox_mm": [round(lx, 2), round(ly, 2), round(lz, 2)],
            "stock_bbox_mm": stock_bbox_mm,
            "stock_diameter_mm": stock_diameter_mm,
            "stock_length_mm": stock_length_mm,
            "part_volume_cm3": round(volume_cm3, 2),
            "stock_volume_cm3": stock_volume_cm3,
            "total_cut_volume_cm3": total_cut_volume_cm3,
            "surface_area_cm2": round(surface_area_cm2, 2),
            "buy_to_fly_ratio": buy_to_fly_ratio,
            "density_g_cm3": round(density, 2),
            "estimated_part_weight_g": estimated_part_weight_g,
            "estimated_stock_weight_g": estimated_stock_weight_g,
        }

        # Determine spindle axis for cylindrical parts
        spindle_axis_key = '+Z'
        spindle_axis_label = '+Z Axis'
        spindle_dir = [0.0, 0.0, 1.0]
        if stock_type == "Round Bar":
            axis_votes: Dict[str, Tuple[int, str, List[float]]] = {}
            for f in turned_features:
                ak, al, udir = self._signed_axis_bucket(f.get('orientation'), f.get('accessibility') or 'Top')
                canon = ak.lstrip('+-') if ak != '5-Axis' else 'Z'
                cnt, _, _ = axis_votes.get(canon, (0, al, udir))
                axis_votes[canon] = (cnt + 1, f"{canon} Spindle", [1.0 if canon == 'X' else 0.0, 1.0 if canon == 'Y' else 0.0, 1.0 if canon == 'Z' else 0.0])
            if axis_votes:
                best_canon, (_, best_label, best_dir) = max(axis_votes.items(), key=lambda kv: kv[1][0])
                spindle_axis_key = best_canon
                spindle_axis_label = best_label
                spindle_dir = best_dir

        # Respect authoritative multi-setup routing (e.g. MillTurnProcessPlanner) on Round Bar parts
        explicit_setups = sorted({
            int(op.get('setup_required') or op.get('setup'))
            for op in operations
            if op.get('setup_required') is not None or op.get('setup') is not None
        })
        _mt_strategies = {
            'facing', 'taper turning', 'taper boring', 'thread turning',
            'sub-spindle transfer', 'live-tool milling', 'live-tool cross-drilling',
            'peck drilling',
        }
        is_mill_turn_plan = any(
            str(op.get('strategy') or '').lower() in _mt_strategies
            or 'od turning' in str(op.get('tool_type') or '').lower()
            or 'threading insert' in str(op.get('tool_type') or '').lower()
            for op in operations
        )
        if stock_type == "Round Bar" and len(explicit_setups) >= 2 and is_mill_turn_plan:
            feat_weight_map_mt: Dict[int, float] = {}
            for idx, f in enumerate(features):
                fid = int(f.get('feature_id', idx))
                fvol = float(f.get('volume') or 0.0)
                farea = float(f.get('area') or 0.0)
                feat_weight_map_mt[fid] = fvol if fvol > 0 else (farea * 0.5 if farea > 0 else 10.0)

            mt_groups: Dict[int, Dict] = {
                s_num: {'feature_ids': set(), 'operation_count': 0, 'estimated_time_minutes': 0.0}
                for s_num in explicit_setups
            }
            for op in operations:
                s_num = int(op.get('setup_required') or op.get('setup') or explicit_setups[0])
                g = mt_groups[s_num]
                g['operation_count'] += 1
                g['estimated_time_minutes'] += float(op.get('estimated_time') or 0.0)
                raw_fids = op.get('feature_ids') or ([] if op.get('feature_id') is None else [op.get('feature_id')])
                for fid in raw_fids:
                    if fid is not None:
                        g['feature_ids'].add(int(fid))

            raw_feat_weights = [
                sum(feat_weight_map_mt.get(fid, 10.0) for fid in mt_groups[s_num]['feature_ids'])
                for s_num in explicit_setups
            ]
            if any(w > 0.0 for w in raw_feat_weights):
                weights = raw_feat_weights
            else:
                time_weights = [mt_groups[s_num]['estimated_time_minutes'] for s_num in explicit_setups]
                weights = time_weights if any(w > 0.0 for w in time_weights) else [1.0 for _ in explicit_setups]
            total_weight_mt = sum(weights) or 1.0

            setup_plan_mt: List[Dict] = []
            running_cut_mt = 0.0
            for idx, s_num in enumerate(explicit_setups):
                g = mt_groups[s_num]
                g_fids = sorted(g['feature_ids'])
                if idx == len(explicit_setups) - 1:
                    cut_vol = round(max(0.0, total_cut_volume_cm3 - running_cut_mt), 2)
                else:
                    cut_vol = round(total_cut_volume_cm3 * (weights[idx] / total_weight_mt), 2)
                    running_cut_mt += cut_vol

                if s_num == 1:
                    s_name = 'Setup 1 — Main Spindle'
                    s_id = 'spindle'
                    s_dir = list(spindle_dir)
                elif s_num == 2:
                    s_name = 'Setup 2 — Sub-Spindle / Op 2'
                    s_id = f'spindle_{s_num}'
                    s_dir = [-float(c) for c in spindle_dir]
                else:
                    s_name = f'Setup {s_num} — Mill-Turn'
                    s_id = f'spindle_{s_num}'
                    s_dir = [-float(c) for c in spindle_dir]

                setup_plan_mt.append({
                    'setup_id': s_id,
                    'setup_number': s_num,
                    'name': s_name,
                    'axis_label': spindle_axis_label,
                    'direction': s_dir,
                    'feature_ids': g_fids,
                    'feature_count': len(g_fids),
                    'operation_count': g['operation_count'],
                    'estimated_time_minutes': round(g['estimated_time_minutes'], 2),
                    'cut_volume_cm3': cut_vol,
                })
            return setup_plan_mt, stock_analysis

        # Respect authoritative multi-setup routing from PrismaticProcessPlanner
        is_prismatic_plan = any(
            str(op.get('operation_name') or '').startswith('Face Mill Datum (')
            for op in operations
        )
        if len(explicit_setups) >= 1 and is_prismatic_plan:
            axis_token_map = {
                '+Z': ('Top (+Z)', '+Z Axis', [0.0, 0.0, 1.0]),
                '-Z': ('Bottom (-Z)', '-Z Axis', [0.0, 0.0, -1.0]),
                '+X': ('Right (+X)', '+X Axis', [1.0, 0.0, 0.0]),
                '-X': ('Left (-X)', '-X Axis', [-1.0, 0.0, 0.0]),
                '+Y': ('Back (+Y)', '+Y Axis', [0.0, 1.0, 0.0]),
                '-Y': ('Front (-Y)', '-Y Axis', [0.0, -1.0, 0.0]),
            }
            feat_weight_map_pr: Dict[int, float] = {}
            for idx, f in enumerate(features):
                fid = int(f.get('feature_id', idx))
                fvol = float(f.get('volume') or 0.0)
                farea = float(f.get('area') or 0.0)
                feat_weight_map_pr[fid] = fvol if fvol > 0 else (farea * 0.5 if farea > 0 else 10.0)

            pr_groups: Dict[int, Dict] = {
                s_num: {'feature_ids': set(), 'operation_count': 0, 'estimated_time_minutes': 0.0, 'axis_token': None}
                for s_num in explicit_setups
            }
            for op in operations:
                s_num = int(op.get('setup_required') or op.get('setup') or explicit_setups[0])
                g = pr_groups[s_num]
                g['operation_count'] += 1
                g['estimated_time_minutes'] += float(op.get('estimated_time') or 0.0)
                op_name = str(op.get('operation_name') or '')
                if g['axis_token'] is None and op_name.startswith('Face Mill Datum (') and op_name.endswith(')'):
                    g['axis_token'] = op_name[len('Face Mill Datum ('):-1].strip()
                raw_fids = op.get('feature_ids') or ([] if op.get('feature_id') is None else [op.get('feature_id')])
                for fid in raw_fids:
                    if fid is not None:
                        g['feature_ids'].add(int(fid))

            raw_feat_weights_pr = [
                sum(feat_weight_map_pr.get(fid, 10.0) for fid in pr_groups[s_num]['feature_ids'])
                for s_num in explicit_setups
            ]
            if any(w > 0.0 for w in raw_feat_weights_pr):
                weights_pr = raw_feat_weights_pr
            else:
                time_weights_pr = [pr_groups[s_num]['estimated_time_minutes'] for s_num in explicit_setups]
                weights_pr = time_weights_pr if any(w > 0.0 for w in time_weights_pr) else [1.0 for _ in explicit_setups]
            total_weight_pr = sum(weights_pr) or 1.0

            setup_plan_pr: List[Dict] = []
            running_cut_pr = 0.0
            for idx, s_num in enumerate(explicit_setups):
                g = pr_groups[s_num]
                g_fids = sorted(g['feature_ids'])
                if idx == len(explicit_setups) - 1:
                    cut_vol = round(max(0.0, total_cut_volume_cm3 - running_cut_pr), 2)
                else:
                    cut_vol = round(total_cut_volume_cm3 * (weights_pr[idx] / total_weight_pr), 2)
                    running_cut_pr += cut_vol

                tok = g['axis_token'] or '+Z'
                if tok in axis_token_map:
                    disp_name, ax_label, s_dir = axis_token_map[tok]
                    s_name = f'Setup {s_num} — {disp_name}'
                else:
                    s_name = f'Setup {s_num} — Indexed ({tok})'
                    ax_label = tok
                    s_dir = [0.0, 0.0, 1.0]

                setup_plan_pr.append({
                    'setup_id': f'prismatic_{s_num}',
                    'setup_number': s_num,
                    'name': s_name,
                    'axis_label': ax_label,
                    'direction': s_dir,
                    'feature_ids': g_fids,
                    'feature_count': len(g_fids),
                    'operation_count': g['operation_count'],
                    'estimated_time_minutes': round(g['estimated_time_minutes'], 2),
                    'cut_volume_cm3': cut_vol,
                })
            return setup_plan_pr, stock_analysis

        spindle_coaxial_keywords = (
            'circular boss', 'turned taper', 'external thread', 'circular groove',
            'o-ring', 'through hole', 'tapered hole', 'chamfer', 'counterbore', 'countersink',
        )

        groups: Dict[str, Dict] = {}
        feat_weight_map: Dict[int, float] = {}
        for idx, f in enumerate(features):
            fid = int(f.get('feature_id', idx))
            ftype_l = str(f.get('feature_type') or '').lower()
            ak, al, udir = self._signed_axis_bucket(f.get('orientation'), f.get('accessibility') or 'Top')
            canon_axis = ak.lstrip('+-') if ak != '5-Axis' else '5-Axis'

            if stock_type == "Round Bar" and canon_axis == spindle_axis_key and any(k in ftype_l for k in spindle_coaxial_keywords):
                g_key = 'spindle'
                g_name = 'Spindle / Turning'
                g_axis_label = spindle_axis_label
                g_dir = spindle_dir
            else:
                g_key = ak
                g_name = f"Milling ({al})" if ak != '5-Axis' else "Indexed / 5-Axis"
                g_axis_label = al
                g_dir = udir

            if g_key not in groups:
                groups[g_key] = {
                    'setup_id': g_key,
                    'name': g_name,
                    'axis_label': g_axis_label,
                    'direction': g_dir,
                    'feature_ids': [],
                }
            groups[g_key]['feature_ids'].append(fid)
            fvol = float(f.get('volume') or 0.0)
            farea = float(f.get('area') or 0.0)
            feat_weight_map[fid] = fvol if fvol > 0 else (farea * 0.5 if farea > 0 else 10.0)

        def _sort_key(item: Dict):
            if item['setup_id'] in ('spindle', '+Z'):
                return (0, -len(item['feature_ids']))
            return (1, -len(item['feature_ids']), item['setup_id'])

        ordered_groups = sorted(groups.values(), key=_sort_key)

        # Map each feature_id to setup_id for operation time allocation
        fid_to_setup: Dict[int, str] = {}
        for g in ordered_groups:
            for fid in g['feature_ids']:
                fid_to_setup[fid] = g['setup_id']

        op_time_by_setup: Dict[str, float] = {g['setup_id']: 0.0 for g in ordered_groups}
        op_count_by_setup: Dict[str, int] = {g['setup_id']: 0 for g in ordered_groups}
        for op in operations:
            t_min = float(op.get('estimated_time') or 0.0)
            raw_fids = op.get('feature_ids') or ([] if op.get('feature_id') is None else [op.get('feature_id')])
            touched = sorted({fid_to_setup[int(fid)] for fid in raw_fids if fid is not None and int(fid) in fid_to_setup})
            if not touched and ordered_groups:
                touched = [ordered_groups[0]['setup_id']]
            if touched:
                share = t_min / len(touched)
                for sk in touched:
                    op_time_by_setup[sk] = op_time_by_setup.get(sk, 0.0) + share
                    op_count_by_setup[sk] = op_count_by_setup.get(sk, 0) + 1

        total_weight = sum(feat_weight_map.values()) or 1.0
        setup_plan: List[Dict] = []
        running_cut = 0.0
        for s_idx, g in enumerate(ordered_groups, start=1):
            g_fids = sorted(set(g['feature_ids']))
            g_weight = sum(feat_weight_map.get(fid, 10.0) for fid in g_fids)
            if s_idx == len(ordered_groups):
                cut_vol = round(max(0.0, total_cut_volume_cm3 - running_cut), 2)
            else:
                cut_vol = round(total_cut_volume_cm3 * (g_weight / total_weight), 2)
                running_cut += cut_vol
            setup_plan.append({
                'setup_id': g['setup_id'],
                'setup_number': s_idx,
                'name': g['name'],
                'axis_label': g['axis_label'],
                'direction': g['direction'],
                'feature_ids': g_fids,
                'feature_count': len(g_fids),
                'operation_count': op_count_by_setup.get(g['setup_id'], 0),
                'estimated_time_minutes': round(op_time_by_setup.get(g['setup_id'], 0.0), 2),
                'cut_volume_cm3': cut_vol,
            })

        return setup_plan, stock_analysis

    def assess_manufacturing_difficulty(
        self,
        geometric_data: Dict,
        material: str,
        tolerances: Optional[str] = None,
        material_analysis: Optional[Dict] = None,
        setup_plan: Optional[List[Dict]] = None,
    ) -> Dict:
        """Compute per-feature and overall manufacturing difficulty scores, drivers, and machinist DFM traps."""
        from types import SimpleNamespace

        features = geometric_data.get('fbm_features', []) or []
        mach_assess = geometric_data.get('machinability_assessment', {}) or {}
        geom_analysis = geometric_data.get('fbm_geometry_analysis', {}) or {}
        geom_risks = geometric_data.get('manufacturing_risks', []) or []
        mat_info = material_analysis or self.analyze_material_requirements(material, geometric_data)
        hardness_str = str(mat_info.get('hardness') or '')
        mat_mach_rating = float(mat_info.get('machinability_rating') or 7.0)
        part_tol_mm = self._parse_tolerance_band_mm(tolerances)

        per_feature_difficulty: Dict[str, Dict] = {}
        driver_buckets: Dict[str, Dict] = {}
        dfm_warnings: List[Dict] = []

        def _add_driver(
            key: str,
            title: str,
            severity: str,
            description: str,
            recommendation: str,
            fid: Optional[int] = None,
            metric_label: Optional[str] = None,
        ):
            if key not in driver_buckets:
                driver_buckets[key] = {
                    'id': key,
                    'code': key,
                    'title': title,
                    'severity': severity,
                    'description': description,
                    'recommendation': recommendation,
                    'feature_ids': [],
                    'metric_label': metric_label,
                }
            elif metric_label and not driver_buckets[key].get('metric_label'):
                driver_buckets[key]['metric_label'] = metric_label
            if fid is not None and int(fid) not in driver_buckets[key]['feature_ids']:
                driver_buckets[key]['feature_ids'].append(int(fid))

        # Trackers for 12 specific machinist DFM traps
        deep_hole_fids: List[int] = []
        max_hole_ld = 0.0
        small_hole_fids: List[int] = []
        min_hole_diam = math.inf
        flat_bottom_hole_fids: List[int] = []
        deep_cut_fids: List[int] = []
        max_cut_ratio = 0.0
        small_radius_fids: List[int] = []
        min_radius_mm = math.inf
        sharp_corner_fids: List[int] = []
        threaded_fids: List[int] = []
        thread_specs: List[str] = []
        min_thread_pitch = math.inf
        taper_fids: List[int] = []
        undercut_fids: List[int] = []
        tight_tol_fids: List[int] = []
        angled_fids: List[int] = []

        scores = []
        for idx, f in enumerate(features):
            fid = int(f.get('feature_id', idx))
            ftype = str(f.get('feature_type') or 'Feature')
            ft_l = ftype.lower()
            diam = float(f.get('diameter') or 0.0)
            depth = float(f.get('depth') or 0.0)
            width = float(f.get('width') or f.get('slot_width') or 0.0)
            length = float(f.get('length') or 0.0)
            radius = float(f.get('radius') or 0.0)
            tol_label = str(f.get('tolerance') or 'Standard')
            access = str(f.get('accessibility') or 'Top')
            comp_rating = float(f.get('complexity_rating') or 3.0)
            risk_factors = list(f.get('risk_factors') or [])

            score = 1.0
            factors = []

            if FBM_INTELLIGENCE_AVAILABLE and machinability_scorer is not None:
                try:
                    ns = SimpleNamespace(
                        depth=depth,
                        diameter=diam if diam > 0 else 999.0,
                        tolerance=tol_label,
                        accessibility=access,
                    )
                    scored = machinability_scorer.score_feature(ns, hardness_str)
                    score = float(scored.get('score', 1.0))
                    factors.extend(scored.get('factors') or [])
                except Exception:
                    score = 1.0

            # Blend FBM complexity rating
            if comp_rating >= 7:
                score += 2.0
                factors.append(f"High geometric complexity ({int(comp_rating)}/10)")
                _add_driver('high_complexity', 'High Geometric Complexity Features', 'high',
                            'Features rated 7+/10 complexity increase CAM programming and cycle time.',
                            'Review internal reliefs, corner radii, and tool access.', fid,
                            metric_label=f"Complexity {int(comp_rating)}/10")
            elif comp_rating >= 5:
                score += 1.0
                factors.append(f"Moderate geometric complexity ({int(comp_rating)}/10)")

            is_hole = any(k in ft_l for k in ('hole', 'bore', 'counterbore', 'countersink'))
            is_cavity = any(k in ft_l for k in ('pocket', 'slot', 'keyway', 'groove', 'o-ring'))
            is_radius_feat = any(k in ft_l for k in ('fillet', 'blend', 'groove', 'o-ring'))
            is_thread = 'thread' in ft_l or bool(f.get('thread_type'))
            is_taper = 'taper' in ft_l

            # 1. Deep Hole (L/D > 4)
            if is_hole and diam > 0 and depth > 0:
                ld = depth / diam
                if ld > 4.0:
                    deep_hole_fids.append(fid)
                    max_hole_ld = max(max_hole_ld, ld)
                    score += 1.5 if ld <= 8.0 else 2.2
                    factors.append(f"Deep hole (L/D {ld:.1f}x)")
                elif ld > 3.0:
                    score += 1.0
                    factors.append(f"Deep feature (L/D {ld:.1f}x)")

            # 2. Small Hole Diameter (< 2.5mm)
            if is_hole and 0 < diam < 2.5:
                small_hole_fids.append(fid)
                min_hole_diam = min(min_hole_diam, diam)
                score += 1.2 if diam < 1.5 else 0.8
                factors.append(f"Small hole (Ø{diam:.2f}mm)")
            elif 0 < diam < 3.0 and not is_hole:
                score += 0.75
                factors.append(f"Micro diameter (Ø{diam:.2f}mm)")

            # 3. Flat-Bottom Blind Hole
            if 'blind' in ft_l and 'hole' in ft_l:
                flat_bottom_hole_fids.append(fid)
                factors.append("Flat-bottom / blind hole")

            # 4. Deep Cut Cavity / Slot / Pocket (depth / min_span > 3)
            if is_cavity and depth > 0:
                spans = [s for s in (width, length, diam) if s > 0]
                if spans:
                    ratio = depth / min(spans)
                    if ratio > 3.0:
                        deep_cut_fids.append(fid)
                        max_cut_ratio = max(max_cut_ratio, ratio)
                        score += 1.5 if ratio <= 5.0 else 2.2
                        factors.append(f"Deep cut cavity ({ratio:.1f}x span)")

            # 5. Small Internal Radius (< 1.5mm)
            eff_radius = radius if radius > 0 else (diam / 2.0 if is_radius_feat and diam > 0 else 0.0)
            if is_radius_feat and 0 < eff_radius < 1.5:
                small_radius_fids.append(fid)
                min_radius_mm = min(min_radius_mm, eff_radius)
                score += 0.9
                factors.append(f"Small radius (R{eff_radius:.2f}mm)")

            # 6. Sharp Internal Corner
            if any(k in ft_l for k in ('keyway', 't-slot', 'dovetail', 'rectangular pocket')):
                sharp_corner_fids.append(fid)
                score += 0.75
                factors.append("Internal corner geometry")

            # 7. Threaded Features
            if is_thread:
                threaded_fids.append(fid)
                tspec = f.get('thread_type')
                if tspec:
                    thread_specs.append(str(tspec))
                tpitch = float(f.get('thread_pitch') or 0.0)
                if tpitch > 0:
                    min_thread_pitch = min(min_thread_pitch, tpitch)
                score += 1.25
                factors.append(f"Threaded feature ({tspec or ftype})")

            # 8. Taper / Conical Features
            if is_taper:
                taper_fids.append(fid)
                score += 0.75
                factors.append(f"Tapered geometry ({ftype})")

            # 10. Undercut feature types
            if any(k in ft_l for k in ('t-slot', 'dovetail', 'o-ring', 'groove')):
                undercut_fids.append(fid)
                score += 1.0
                factors.append(f"Undercut / groove ({ftype})")

            # 12. Tight tolerance check (feature-level OR part-level)
            if tol_label.lower() in ('tight', 'precision') or part_tol_mm <= 0.05:
                tight_tol_fids.append(fid)
                if "Tight tolerance" not in factors:
                    score += 1.5 if (tol_label.lower() == 'precision' or part_tol_mm <= 0.02) else 1.0
                    factors.append(f"Tight tolerance ({tol_label if tol_label.lower() != 'standard' else f'±{part_tol_mm:g}mm'})")

            # Multi-axis / non-top access
            if access in ('Bottom', 'Multi-axis', 'Side') or self._orientation_axis(f.get('orientation')) == 'Angled':
                angled_fids.append(fid)
                if "Poor accessibility" not in factors:
                    score += 0.75
                    factors.append(f"Non-top tool access ({access})")

            for rf in risk_factors:
                factors.append(str(rf))

            score = round(min(max(score, 1.0), 10.0), 2)
            level = (
                'Easy' if score < 3.0 else
                'Moderate' if score < 5.0 else
                'Difficult' if score < 7.0 else
                'Very Difficult'
            )
            per_feature_difficulty[str(fid)] = {
                'score': score,
                'level': level,
                'factors': list(dict.fromkeys(factors)) or ['Standard machining geometry'],
            }
            scores.append(score)

        # Register the 12 machinist DFM trap warnings
        if deep_hole_fids:
            sev = 'high' if max_hole_ld > 8.0 else 'medium'
            for fid in deep_hole_fids:
                _add_driver(
                    'deep_hole', 'Deep Holes (L/D > 4)', sev,
                    'High depth-to-diameter holes require peck/gun drilling and risk tool deflection or poor chip evacuation.',
                    'Keep hole depth ≤ 4× diameter where possible, or step up hole diameter.',
                    fid, metric_label=f"Max L/D {max_hole_ld:.1f}x",
                )
        if small_hole_fids:
            sev = 'high' if min_hole_diam < 1.5 else 'medium'
            for fid in small_hole_fids:
                _add_driver(
                    'small_hole_diameter', 'Small Hole Diameter (< 2.5mm)', sev,
                    'Micro-drills deflect and snap easily, requiring slow peck feeds and specialty tooling.',
                    'Enlarge holes to ≥ 2.5mm–3.0mm if functionally acceptable.',
                    fid, metric_label=f"Min Ø{min_hole_diam:.2f}mm",
                )
        if flat_bottom_hole_fids:
            for fid in flat_bottom_hole_fids:
                _add_driver(
                    'flat_bottom_hole', 'Flat-Bottom Blind Holes', 'low',
                    'Blind holes require flat-bottom end milling or secondary clean-up if standard 118°/135° drill tips are unacceptable.',
                    'Allow standard conical drill bottoms or add drill relief depth.',
                    fid, metric_label=f"{len(flat_bottom_hole_fids)} blind",
                )
        if deep_cut_fids:
            sev = 'high' if max_cut_ratio > 5.0 else 'medium'
            for fid in deep_cut_fids:
                _add_driver(
                    'deep_cut_cavity', 'Deep Cut Cavities & Slots', sev,
                    'Deep pockets/slots relative to opening width increase chatter, deflection, and roughing passes.',
                    'Reduce depth below 3× cavity width or open entry width for a stiffer end mill.',
                    fid, metric_label=f"Max Ratio {max_cut_ratio:.1f}x",
                )
        if small_radius_fids:
            for fid in small_radius_fids:
                _add_driver(
                    'small_internal_radius', 'Small Internal Radii (< 1.5mm)', 'medium',
                    'Tiny internal fillets force small-diameter cutters with short reach and slow finishing feeds.',
                    'Increase internal radii to ≥ 1.5mm–3.0mm (ideally ⅓ of pocket depth).',
                    fid, metric_label=f"Min R{min_radius_mm:.2f}mm",
                )
        if sharp_corner_fids:
            for fid in sharp_corner_fids:
                _add_driver(
                    'sharp_internal_corner', 'Sharp Internal Corners', 'medium',
                    'Keyways, T-slots, dovetails, and rectangular pockets require corner reliefs or small finishing cutters.',
                    'Add dogbone reliefs or generous corner radii to match standard end mills.',
                    fid, metric_label=f"{len(sharp_corner_fids)} feature(s)",
                )
        if threaded_fids:
            sev = 'medium' if min_thread_pitch < 1.25 else 'low'
            mlabel = thread_specs[0] if thread_specs else f"{len(threaded_fids)} thread(s)"
            for fid in threaded_fids:
                _add_driver(
                    'threaded_features', 'Threaded Features', sev,
                    'Threads require thread-milling, single-point turning, or tapping plus thread-gauge inspection.',
                    'Use standard coarse pitches and specify thread class/engagement explicitly on drawings.',
                    fid, metric_label=mlabel,
                )
        if taper_fids:
            for fid in taper_fids:
                _add_driver(
                    'taper_or_conical', 'Tapered / Conical Features', 'low',
                    'Tapered bores or turned tapers require profiling passes, taper reamers, or dedicated tool setup.',
                    'Verify taper angle/datum with mating part and confirm standard taper callouts.',
                    fid, metric_label=f"{len(taper_fids)} taper(s)",
                )

        # 9. Thin Wall
        min_wt = float(geom_analysis.get('min_wall_thickness') or mach_assess.get('min_wall_thickness') or 0.0)
        has_thin = bool(geom_analysis.get('has_thin_walls') or mach_assess.get('has_thin_walls') or (0 < min_wt < 1.5))
        part_bonus = 0.0
        if has_thin:
            part_bonus += 1.0
            sev = 'high' if (0 < min_wt < 1.0) else 'medium'
            mlabel = f"Min {min_wt:.2f}mm" if min_wt > 0 else "Thin wall"
            _add_driver(
                'thin_wall', 'Thin Walls Detected', sev,
                f"Minimum estimated wall thickness ({mlabel}) risks deflection, chatter, and warping.",
                'Increase wall thickness above 1.5mm for metals (2.0mm for plastics).',
                metric_label=mlabel,
            )

        # 10. Undercuts
        has_undercuts_flag = bool(geom_analysis.get('has_undercuts') or mach_assess.get('has_undercuts'))
        if has_undercuts_flag or undercut_fids:
            part_bonus += 1.2 if undercut_fids else 0.6
            sev = 'high' if undercut_fids else 'medium'
            mlabel = f"{len(undercut_fids)} feature(s)" if undercut_fids else "Geometry check"
            if undercut_fids:
                for fid in undercut_fids:
                    _add_driver(
                        'undercuts', 'Undercuts & Groove Features', sev,
                        'Grooves, T-slots, or undercut faces require specialized cutters or multi-axis access.',
                        'Use standard groove widths/inserts or redesign to eliminate unnecessary undercuts.',
                        fid, metric_label=mlabel,
                    )
            else:
                _add_driver(
                    'undercuts', 'Potential Undercuts Detected', sev,
                    'Downward-facing surfaces may be inaccessible from a standard 3-axis top setup.',
                    'Verify setup orientation or consider 5-axis indexing.',
                    metric_label=mlabel,
                )

        # 11. Multi-Setup Access
        setup_count = len(setup_plan) if setup_plan else 1
        if setup_count > 1 or angled_fids:
            mlabel = f"{setup_count} setups" if setup_count > 1 else f"{len(angled_fids)} non-top"
            for fid in angled_fids[:25]:
                _add_driver(
                    'multi_setup_access', 'Multi-Setup / Side Access', 'medium',
                    'Features accessed from multiple orientations require re-fixturing or 4/5-axis indexing.',
                    'Consolidate feature orientations onto fewer orthogonal faces to lower setup cost.',
                    fid, metric_label=mlabel,
                )
            if not angled_fids and setup_count > 1:
                _add_driver(
                    'multi_setup_access', 'Multi-Setup / Side Access', 'medium',
                    f'Part requires approximately {setup_count} machining setups.',
                    'Consolidate feature orientations to lower fixturing and flip time.',
                    metric_label=mlabel,
                )

        # 12. Tight Tolerance
        if tight_tol_fids:
            sev = 'high' if part_tol_mm <= 0.025 else 'medium'
            mlabel = f"±{part_tol_mm:.3f}mm" if part_tol_mm <= 0.05 else f"{len(tight_tol_fids)} feature(s)"
            for fid in tight_tol_fids[:30]:
                _add_driver(
                    'tight_tolerance', 'Tight Tolerance Callouts', sev,
                    'Sub-0.05mm tolerances require slower finishing passes, thermal control, and CMM/optical inspection.',
                    'Relax non-functional faces to ±0.10mm (ISO 2768-m) to reduce cost.',
                    fid, metric_label=mlabel,
                )

        if mat_mach_rating < 5.0:
            part_bonus += 1.0
            _add_driver('hard_material', f'Difficult Material ({material})', 'high',
                        f'{material} has a low machinability rating ({mat_mach_rating:.1f}/10), increasing cycle time and tool wear.',
                        'Specify rigid fixturing, coated carbide tooling, and flood coolant.',
                        metric_label=f"Rating {mat_mach_rating:.1f}/10")

        for r_idx, risk_txt in enumerate(geom_risks):
            _add_driver(f'geom_risk_{r_idx}', 'Geometry DFM Risk', 'medium', str(risk_txt),
                        'Review part geometry and machining setup plan.')

        # Precision steep-taper tool-holder secondary process & DFM flags
        ext_tapers = [
            f for f in features
            if 'turned taper' in str(f.get('feature_type') or '').lower() and float(f.get('depth') or 0.0) >= 15.0
        ]
        int_bores_or_tapers = [
            f for f in features
            if any(k in str(f.get('feature_type') or '').lower() for k in ('through hole', 'blind hole', 'tapered hole', 'counterbore'))
            and float(f.get('diameter') or 0.0) >= 8.0
        ]
        if ext_tapers and int_bores_or_tapers:
            taper_ids = [int(f['feature_id']) for f in ext_tapers + int_bores_or_tapers if f.get('feature_id') is not None]
            for fid in (taper_ids or [None]):
                _add_driver(
                    'grinding_stock',
                    'Leave Grinding Stock (+0.2–0.3 mm/side)',
                    'high',
                    'Steep-taper tool-holder geometry requires AT3 taper accuracy and <0.005mm runout that turning alone cannot hold.',
                    'Leave +0.2–0.3 mm/side grinding allowance on external steep taper, flange datum face, and internal bore/taper.',
                    fid,
                    metric_label='+0.2–0.3 mm/side',
                )
                _add_driver(
                    'heat_treatment',
                    'Heat Treatment Required (58–62 HRC)',
                    'high',
                    'Precision tool holders require case/through hardening (58–62 HRC) prior to finish grinding.',
                    'Schedule heat treatment after rough/semi-finish machining and before final cylindrical/taper grinding.',
                    fid,
                    metric_label='58–62 HRC',
                )
                _add_driver(
                    'taper_grinding',
                    'Cylindrical & Taper Grinding Required',
                    'high',
                    'External steep taper and coaxial internal bore/taper must be finish ground post-heat-treat to meet concentricity and taper fit.',
                    'Add OD cylindrical, flange face, and ID/OD steep-taper grinding operations to the routing.',
                    fid,
                    metric_label=f'{len(ext_tapers)} OD + {len(int_bores_or_tapers)} ID',
                )
            # Detect integral pull stud (small stepped external boss/neck <= 12mm on same part)
            small_bosses = [
                f for f in features
                if 'circular boss' in str(f.get('feature_type') or '').lower()
                and 0.0 < float(f.get('diameter') or 0.0) <= 12.0
            ]
            if len(small_bosses) >= 2:
                small_boss_ids = [int(b['feature_id']) for b in small_bosses if b.get('feature_id') is not None]
                for fid in (small_boss_ids or [None]):
                    _add_driver(
                        'integral_pull_stud',
                        'Integral Pull Stud Detected (DFM Review)',
                        'medium',
                        'Machining a small pull stud integrally from bar stock increases scrap risk and precludes replacing worn retention knobs.',
                        'Consider machining the holder with an internal threaded tail for a replaceable screwed-in pull stud.',
                        fid,
                        metric_label=f'{len(small_bosses)} boss(es) ≤12mm',
                    )

        avg_score = sum(scores) / len(scores) if scores else 2.0
        peak_score = max(scores) if scores else 2.0
        overall_score = round(min(max((avg_score * 0.55 + peak_score * 0.45) + part_bonus, 1.0), 10.0), 2)
        difficulty_score = round(overall_score / 10.0, 3)
        difficulty_rating = (
            'Easy' if overall_score < 3.0 else
            'Moderate' if overall_score < 5.0 else
            'Difficult' if overall_score < 7.0 else
            'Very Difficult'
        )

        # Build prioritized DFM warnings list from driver buckets
        sev_rank = {'high': 0, 'medium': 1, 'low': 2}
        drivers = sorted(driver_buckets.values(), key=lambda d: (sev_rank.get(d['severity'], 2), -len(d['feature_ids'])))
        for d in drivers:
            dfm_warnings.append({
                'id': d['id'],
                'code': d.get('code') or d['id'],
                'severity': d['severity'],
                'category': 'DFM',
                'title': d['title'],
                'metric_label': d.get('metric_label'),
                'description': d['description'],
                'recommendation': d['recommendation'],
                'feature_ids': d['feature_ids'],
            })

        return {
            "overall_score": overall_score,
            "difficulty_score": difficulty_score,
            "difficulty_rating": difficulty_rating,
            "average_feature_score": round(avg_score, 2),
            "peak_feature_score": round(peak_score, 2),
            "difficult_feature_count": sum(1 for s in scores if s >= 5.0),
            "accessibility_score": round(float(mach_assess.get('accessibility_score', 1.0) or 1.0), 3),
            "has_undercuts": bool(has_undercuts_flag or undercut_fids),
            "has_thin_walls": has_thin,
            "min_wall_thickness": min_wt,
            "drivers": drivers,
            "dfm_warnings": dfm_warnings,
            "per_feature_difficulty": per_feature_difficulty,
        }

    def plan_quality_control(self, geometric_data: Dict, tolerances: Optional[str] = None) -> Dict:
        """Build a tolerance & inspection plan using a fresh QualityController instance (no singleton mutation)."""
        features = geometric_data.get('fbm_features', []) or []
        base_tol_mm = self._parse_tolerance_band_mm(tolerances)

        qc = None
        if FBM_INTELLIGENCE_AVAILABLE:
            try:
                from quality_control import QualityController
                qc = QualityController()
            except Exception:
                qc = None

        # Rank features by criticality (tight tol -> threaded/cbore/csink/pocket/boss -> complexity)
        def _priority(f):
            ft = str(f.get('feature_type') or '').lower()
            tol_l = str(f.get('tolerance') or '').lower()
            score = int(f.get('complexity_rating') or 3)
            if tol_l == 'precision':
                score += 20
            elif tol_l == 'tight':
                score += 12
            if any(k in ft for k in ('thread', 'o-ring', 'counterbore', 'countersink', 't-slot')):
                score += 6
            elif any(k in ft for k in ('hole', 'pocket', 'boss')):
                score += 3
            return -score

        ranked = sorted(features, key=_priority)[:40]
        critical_dimensions = []
        method_counts: Dict[str, int] = {}
        gdt_callouts = []

        for idx, f in enumerate(ranked):
            fid = int(f.get('feature_id', idx))
            ftype = str(f.get('feature_type') or 'Feature')
            tol_label = str(f.get('tolerance') or 'Standard')
            diam = f.get('diameter')
            width = f.get('width')
            length = f.get('length')
            depth = f.get('depth')

            if diam and float(diam) > 0:
                dim_type = 'diameter'
                nominal = float(diam)
            elif width and float(width) > 0:
                dim_type = 'width'
                nominal = float(width)
            elif length and float(length) > 0:
                dim_type = 'length'
                nominal = float(length)
            elif depth and float(depth) > 0:
                dim_type = 'depth'
                nominal = float(depth)
            else:
                dim_type = 'profile'
                nominal = 0.0

            if tol_label.lower() == 'precision':
                tol_band = min(base_tol_mm, 0.01)
            elif tol_label.lower() == 'tight':
                tol_band = min(base_tol_mm, 0.025)
            else:
                tol_band = base_tol_mm

            if qc is not None:
                spec = qc.define_tolerance(fid, dim_type, nominal, tol_band)
                method_name = spec.inspection_method.value
                tol_type_name = spec.tolerance_type.value
            else:
                total_tol = tol_band * 2.0
                if total_tol < 0.01:
                    method_name = 'Coordinate Measuring Machine'
                elif total_tol < 0.05:
                    method_name = 'Optical Comparator'
                elif total_tol < 0.1:
                    method_name = 'Caliper/Micrometer'
                else:
                    method_name = 'Go/No-Go Gauge'
                tol_type_name = 'Bilateral (±)'

            method_counts[method_name] = method_counts.get(method_name, 0) + 1
            critical_dimensions.append({
                'feature_id': fid,
                'feature_type': ftype,
                'dimension_type': dim_type,
                'nominal_mm': round(nominal, 3),
                'tolerance_label': tol_label,
                'plus_tol_mm': tol_band,
                'minus_tol_mm': -tol_band,
                'tolerance_type': tol_type_name,
                'inspection_method': method_name,
                'surface_finish': f.get('surface_finish_required') or 'Standard',
            })

            ft_l = ftype.lower()
            if 'counterbore' in ft_l or 'hole' in ft_l:
                gdt_callouts.append({'feature_id': fid, 'symbol': '⌖', 'callout': f'True Position Ø{tol_band * 2:.3f}mm', 'applies_to': f'{ftype} #{fid}'})
            elif 'boss' in ft_l and dim_type == 'diameter':
                gdt_callouts.append({'feature_id': fid, 'symbol': '◎', 'callout': f'Concentricity Ø{tol_band * 2:.3f}mm', 'applies_to': f'{ftype} #{fid}'})
            elif 'planar' in ft_l or 'pocket' in ft_l:
                gdt_callouts.append({'feature_id': fid, 'symbol': '⏥', 'callout': f'Flatness {tol_band:.3f}mm', 'applies_to': f'{ftype} #{fid}'})

        # Deduplicate GD&T callouts down to top 12
        gdt_callouts = gdt_callouts[:12]
        recommended_methods = [
            {'method': m, 'count': c}
            for m, c in sorted(method_counts.items(), key=lambda x: -x[1])
        ]
        est_minutes = sum(
            (3.0 if 'Coordinate' in item['method'] else 1.5 if 'Optical' in item['method'] else 0.75) * item['count']
            for item in recommended_methods
        )

        return {
            "part_tolerance_spec": tolerances or f"Standard (±{base_tol_mm:g}mm)",
            "baseline_tolerance_mm": base_tol_mm,
            "critical_dimensions": critical_dimensions,
            "recommended_inspection_methods": recommended_methods,
            "estimated_inspection_time_minutes": round(est_minutes, 1),
            "first_article_required": bool(base_tol_mm <= 0.05 or any(d['tolerance_label'].lower() in ('tight', 'precision') for d in critical_dimensions)),
            "gd_and_t_callouts": gdt_callouts,
        }

    def generate_optimization_suggestions(self, geometric_data: Dict) -> Dict:
        """Identify time-saving opportunities from patterns, tool consolidation, and cycle optimization."""
        patterns = geometric_data.get('fbm_patterns', []) or []
        operations = geometric_data.get('fbm_operations', []) or []
        mach_assess = geometric_data.get('machinability_assessment', {}) or {}
        suggestions = []
        total_savings = 0.0

        # 1. Pattern programming reuse
        pattern_count = 0
        for p in patterns:
            cnt = int(p.get('pattern_count') or 0)
            if cnt > 1:
                pattern_count += 1
                pct = min(18.0, (cnt - 1) * 2.5)
                total_savings += pct
                suggestions.append({
                    'title': f"Program {p.get('pattern_type', 'Repeated')} Pattern Once ({cnt} features)",
                    'category': 'Pattern Optimization',
                    'impact': 'high' if cnt >= 4 else 'medium',
                    'estimated_time_savings_percent': round(pct, 1),
                    'description': f"Use canned/subroutine pattern cycling for {cnt} matching features instead of individual toolpaths.",
                    'feature_ids': [int(x) for x in (p.get('feature_ids') or []) if x is not None],
                })

        # 2. Tool consolidation (near-duplicate diameters within 0.5mm of same tool_type)
        tools_by_type: Dict[str, List[float]] = {}
        for op in operations:
            tt = str(op.get('tool_type') or '')
            d = float(op.get('tool_diameter') or 0.0)
            if tt and d > 0:
                tools_by_type.setdefault(tt, []).append(d)

        consolidation_count = 0
        for tt, diams in tools_by_type.items():
            uniq = sorted(set(round(d, 2) for d in diams))
            for i in range(len(uniq) - 1):
                if 0.05 < (uniq[i + 1] - uniq[i]) <= 0.5:
                    consolidation_count += 1
                    pct = 3.0
                    total_savings += pct
                    suggestions.append({
                        'title': f"Consolidate {tt} Sizes (Ø{uniq[i]:.2f}mm / Ø{uniq[i + 1]:.2f}mm)",
                        'category': 'Tool Consolidation',
                        'impact': 'medium',
                        'estimated_time_savings_percent': pct,
                        'description': f"Standardizing these two {tt} diameters saves a tool change and simplifies inventory.",
                        'feature_ids': [],
                    })

        # 3. High-speed / air-time reduction hint
        if len(operations) >= 10:
            pct = 6.0
            total_savings += pct
            suggestions.append({
                'title': 'Group Operations by Tool Diameter to Cut ATC Time',
                'category': 'Cycle Time',
                'impact': 'medium',
                'estimated_time_savings_percent': pct,
                'description': f"Re-sequencing {len(operations)} operations by tool rather than feature order reduces rapid moves and tool swaps.",
                'feature_ids': [],
            })

        if mach_assess.get('has_undercuts'):
            suggestions.append({
                'title': 'Review Undercut Reliefs for 3-Axis Feasibility',
                'category': 'DFM',
                'impact': 'high',
                'estimated_time_savings_percent': 0.0,
                'description': 'Eliminating unnecessary undercuts can move this part from 5-axis to 3-axis machining.',
                'feature_ids': [],
            })

        total_savings = round(min(total_savings, 35.0), 1)
        return {
            "suggestions": suggestions[:12],
            "estimated_total_time_savings_percent": total_savings,
            "pattern_savings_count": pattern_count,
            "tool_consolidation_count": consolidation_count,
        }

    def identify_cost_savings(self, geometric_data: Dict, quantity: int) -> List[Dict]:
        """Return concrete cost-saving opportunities including batch-size scaling."""
        qty = max(int(quantity or 1), 1)
        summary = geometric_data.get('fbm_summary', {}) or {}
        mach_hours = float(summary.get('estimated_machining_time_hours') or 0.0)
        setups = int(summary.get('number_of_setups') or 1)
        patterns = geometric_data.get('fbm_patterns', []) or []
        opportunities = []

        if qty < 25:
            opportunities.append({
                'title': 'Increase Order Batch Size (10–25 pcs)',
                'category': 'Volume Amortization',
                'estimated_savings_percent': 25 if qty == 1 else 15,
                'description': 'CAM programming and machine setup fees amortize heavily beyond prototypes (1–5 units).',
            })
        if mach_hours > 2.0:
            opportunities.append({
                'title': 'Relax Non-Critical Surface Finishes & Tolerances',
                'category': 'Cycle Time',
                'estimated_savings_percent': 12,
                'description': f'Estimated {mach_hours:.1f} hrs machining time benefits strongly from coarser roughing/finishing tolerances on non-mating faces.',
            })
        if len(patterns) > 0:
            opportunities.append({
                'title': 'Leverage Repeated Feature Patterns',
                'category': 'Programming',
                'estimated_savings_percent': 8,
                'description': f'{len(patterns)} geometric pattern(s) detected; subroutine programming reduces CAM setup labor.',
            })
        if setups > 1:
            opportunities.append({
                'title': 'Reduce Multi-Setup Fixturing',
                'category': 'Fixturing',
                'estimated_savings_percent': 10,
                'description': f'{setups} setups estimated. Consolidating feature access to fewer orientations cuts flip time and fixture cost.',
            })
        return opportunities

    def generate_advanced_insights(self, geometric_data: Dict, setup_plan: Optional[List[Dict]] = None) -> Dict:
        """Compute category/type breakdowns, time by strategy, and setup summary."""
        features = geometric_data.get('fbm_features', []) or []
        operations = geometric_data.get('fbm_operations', []) or []

        by_category: Dict[str, int] = {}
        by_type: Dict[str, int] = {}
        for f in features:
            ftype = str(f.get('feature_type') or 'Feature')
            by_type[ftype] = by_type.get(ftype, 0) + 1
            cat = self._classify_feature_category(ftype)
            by_category[cat] = by_category.get(cat, 0) + 1

        time_by_strategy: Dict[str, float] = {}
        setups_map: Dict[int, Dict] = {}
        for op in operations:
            strat = str(op.get('strategy') or 'General')
            t_min = float(op.get('estimated_time') or 0.0)
            time_by_strategy[strat] = round(time_by_strategy.get(strat, 0.0) + t_min, 2)
            setup_num = int(op.get('setup_required') or op.get('setup') or 1)
            if setup_num not in setups_map:
                setups_map[setup_num] = {'setup': setup_num, 'operation_count': 0, 'estimated_time_minutes': 0.0}
            setups_map[setup_num]['operation_count'] += 1
            setups_map[setup_num]['estimated_time_minutes'] += t_min

        if setup_plan:
            setup_summary = [
                {
                    'setup': s['setup_number'],
                    'name': s['name'],
                    'axis_label': s['axis_label'],
                    'feature_count': s['feature_count'],
                    'operation_count': s['operation_count'],
                    'estimated_time_minutes': round(float(s['estimated_time_minutes']), 2),
                    'cut_volume_cm3': round(float(s['cut_volume_cm3']), 2),
                }
                for s in setup_plan
            ]
        else:
            setup_summary = [
                {
                    'setup': s['setup'],
                    'operation_count': s['operation_count'],
                    'estimated_time_minutes': round(s['estimated_time_minutes'], 2),
                }
                for s in sorted(setups_map.values(), key=lambda x: x['setup'])
            ]

        axes = {self._orientation_axis(f.get('orientation')) for f in features if f.get('orientation') is not None}
        multi_axis_required = bool(
            geometric_data.get('machinability_assessment', {}).get('has_undercuts')
            or len(axes - {'Z'}) > 0
        )

        return {
            "feature_breakdown": {
                "total_features": len(features),
                "by_category": by_category,
                "by_type": by_type,
            },
            "time_by_strategy": time_by_strategy,
            "setup_summary": setup_summary,
            "multi_axis_required": multi_axis_required,
            "orientations_detected": sorted(axes),
        }


# Singleton instance (always constructable with safe fallbacks)
fbm_manufacturing_intelligence = FBMManufacturingIntelligence()

