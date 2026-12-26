from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User, UserRole
from designs.fbm_manufacturing_intelligence import fbm_manufacturing_intelligence
from designs.models import Design, DesignStatus
from designs.serializers import DesignSerializer, FBMAnalysisSerializer


SAMPLE_GEOMETRIC_DATA = {
    "volume_cm3": 42.5,
    "bbox_mm": [30.0, 90.0, 30.0],
    "surface_area_cm2": 118.4,
    "complexity_score": 0.48,
    "analysis_engine": "FBM-Comprehensive",
    "fbm_features": [
        {
            "feature_id": 0,
            "feature_type": "Blind Hole",
            "diameter": 2.5,
            "depth": 12.0,
            "area": 94.2,
            "orientation": {"x": 0.0, "y": 0.0, "z": 1.0},
            "accessibility": "Top",
            "tolerance": "Tight",
            "complexity_rating": 6,
            "surface_finish_required": "Fine",
            "risk_factors": ["Small diameter hole"],
            "pattern_id": 0,
        },
        {
            "feature_id": 1,
            "feature_type": "Circular Boss",
            "diameter": 30.0,
            "depth": 20.0,
            "area": 1884.0,
            "orientation": {"x": 0.0, "y": 1.0, "z": 0.0},
            "accessibility": "Side",
            "tolerance": "Standard",
            "complexity_rating": 4,
            "manufacturing_notes": ["Turned cylindrical segment"],
        },
        {
            "feature_id": 2,
            "feature_type": "T-Slot",
            "width": 8.0,
            "slot_width": 8.0,
            "depth": 10.0,
            "area": 240.0,
            "orientation": {"x": 1.0, "y": 0.0, "z": 0.0},
            "accessibility": "Side",
            "tolerance": "Precision",
            "complexity_rating": 7,
        },
    ],
    "fbm_operations": [
        {
            "operation_id": 1,
            "operation_name": "Drill Ø2.5mm Hole",
            "feature_id": 0,
            "feature_ids": [0],
            "feature_type": "Blind Hole",
            "strategy": "Drilling",
            "tool_type": "Drill",
            "tool_diameter": 2.5,
            "cutting_speed": 90.0,
            "feed_rate": 120.0,
            "spindle_speed": 11459,
            "depth_of_cut": 2.0,
            "stepover": 0.0,
            "number_of_passes": 6,
            "estimated_time": 4.5,
            "setup_required": 1,
            "priority": 3,
            "coolant": "Flood",
            "notes": "",
        },
        {
            "operation_id": 2,
            "operation_name": "Mill T-Slot",
            "feature_id": 2,
            "feature_ids": [2],
            "feature_type": "T-Slot",
            "strategy": "Slotting",
            "tool_type": "T-Slot Cutter",
            "tool_diameter": 8.0,
            "cutting_speed": 110.0,
            "feed_rate": 180.0,
            "spindle_speed": 4376,
            "depth_of_cut": 1.5,
            "stepover": 0.0,
            "number_of_passes": 4,
            "estimated_time": 9.0,
            "setup_required": 2,
            "priority": 5,
            "coolant": "Flood",
            "notes": "",
        },
    ],
    "fbm_patterns": [
        {
            "pattern_type": "Linear",
            "feature_ids": [0],
            "pattern_count": 4,
            "spacing": 10.0,
            "confidence": 0.9,
        }
    ],
    "fbm_geometry_analysis": {
        "has_undercuts": True,
        "has_thin_walls": True,
        "min_wall_thickness": 1.1,
        "accessibility_score": 0.72,
        "complexity_score": 6.4,
        "manufacturing_risks": ["Potential chatter on thin wall"],
    },
    "fbm_summary": {
        "total_features": 3,
        "total_operations": 2,
        "total_patterns": 1,
        "estimated_machining_time_hours": 2.5,
        "number_of_setups": 2,
    },
    "machinability_assessment": {
        "has_undercuts": True,
        "has_thin_walls": True,
        "min_wall_thickness": 1.1,
        "accessibility_score": 0.72,
        "complexity_score": 6.4,
    },
    "manufacturing_risks": ["Potential chatter on thin wall"],
    "feature_mesh_key": "uploads/designs/demo/part_features.json",
}


class SmartViewIntelligenceTests(TestCase):
    def test_comprehensive_analysis_populates_all_sections(self):
        report = fbm_manufacturing_intelligence.generate_comprehensive_analysis(
            geometric_data=SAMPLE_GEOMETRIC_DATA,
            material="Aluminum 6061",
            quantity=1,
            tolerances="±0.02mm",
        )
        self.assertTrue(report["available"])
        self.assertGreater(report["difficulty_score"], 0.0)
        self.assertLessEqual(report["difficulty_score"], 1.0)

        diff = report["manufacturing_difficulty"]
        self.assertIn("overall_score", diff)
        self.assertIn("difficulty_rating", diff)
        self.assertTrue(len(diff["drivers"]) > 0)
        self.assertTrue(len(diff["dfm_warnings"]) > 0)
        self.assertEqual(set(diff["per_feature_difficulty"].keys()), {"0", "1", "2"})
        # Deep small hole (L/D > 3, < 3mm, Tight) should score higher than simple boss
        self.assertGreater(
            diff["per_feature_difficulty"]["0"]["score"],
            diff["per_feature_difficulty"]["1"]["score"],
        )

        qc = report["quality_planning"]
        self.assertEqual(len(qc["critical_dimensions"]), 3)
        self.assertTrue(len(qc["recommended_inspection_methods"]) > 0)
        self.assertTrue(qc["first_article_required"])

        # Confirm fresh QualityController per call (no cross-call leakage)
        qc2 = fbm_manufacturing_intelligence.plan_quality_control(SAMPLE_GEOMETRIC_DATA, tolerances="±0.1mm")
        self.assertEqual(len(qc2["critical_dimensions"]), 3)

        tools = report["tool_analysis"]
        self.assertEqual(tools["unique_tool_count"], 2)
        self.assertGreater(tools["total_tool_cost_estimate"], 0)
        self.assertTrue(len(tools["specialty_tools_needed"]) > 0)

        mat = report["material_analysis"]
        self.assertEqual(mat["material"], "Aluminum 6061")
        self.assertIsNotNone(mat["machinability_rating"])

        opt = report["optimization_suggestions"]
        self.assertGreater(opt["estimated_total_time_savings_percent"], 0)
        self.assertTrue(len(opt["suggestions"]) > 0)

        self.assertTrue(len(report["cost_opportunities"]) > 0)

        adv = report["advanced_insights"]
        self.assertEqual(adv["feature_breakdown"]["total_features"], 3)
        self.assertEqual(len(adv["setup_summary"]), 3)
        self.assertTrue(adv["multi_axis_required"])

    def test_orientation_axis_dict_and_string(self):
        self.assertEqual(fbm_manufacturing_intelligence._orientation_axis({"x": 0.0, "y": 0.0, "z": -1.0}), "Z")
        self.assertEqual(fbm_manufacturing_intelligence._orientation_axis({"x": 1.0, "y": 0.0, "z": 0.0}), "X")
        self.assertEqual(fbm_manufacturing_intelligence._orientation_axis({"x": 0.6, "y": 0.6, "z": 0.5}), "Angled")
        self.assertEqual(fbm_manufacturing_intelligence._orientation_axis("Z"), "Z")


class SmartViewSerializerAndPermissionTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email="sv_customer@example.com",
            password="Password@123",
            role=UserRole.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            email="sv_other@example.com",
            password="Password@123",
            role=UserRole.CUSTOMER,
        )
        self.mfg = User.objects.create_user(
            email="sv_mfg@example.com",
            password="Password@123",
            role=UserRole.MANUFACTURER,
        )
        intel = fbm_manufacturing_intelligence.generate_comprehensive_analysis(
            SAMPLE_GEOMETRIC_DATA, "Aluminum 6061", 1, tolerances="±0.02mm"
        )
        gd = dict(SAMPLE_GEOMETRIC_DATA)
        gd["manufacturing_intelligence"] = intel
        self.design = Design.objects.create(
            customer=self.customer,
            design_name="SmartView Test Part",
            s3_file_key="uploads/designs/demo/part.step",
            material="Aluminum 6061",
            quantity=1,
            tolerances="±0.02mm",
            status=DesignStatus.ANALYSIS_COMPLETE,
            geometric_data=gd,
            is_internal=False,
        )
        self.internal_design = Design.objects.create(
            customer=self.customer,
            design_name="Private Internal Part",
            s3_file_key="uploads/designs/demo/private.step",
            material="Aluminum 6061",
            quantity=1,
            status=DesignStatus.ANALYSIS_COMPLETE,
            geometric_data=gd,
            is_internal=True,
        )

    def test_serializers_expose_feature_map_orientation_and_operation_ids(self):
        with self.settings(USE_LOCAL_STORAGE=True, MEDIA_URL="/media/"):
            d_data = DesignSerializer(self.design).data
        self.assertEqual(d_data["feature_map_url"], "/media/uploads/designs/demo/part_features.json")

        fbm_data = FBMAnalysisSerializer(self.design.geometric_data).data
        self.assertIsInstance(fbm_data["fbm_features"][0]["orientation"], dict)
        self.assertEqual(fbm_data["fbm_operations"][0]["feature_ids"], [0])
        self.assertIn("fbm_geometry_analysis", fbm_data)
        self.assertTrue(fbm_data["fbm_geometry_analysis"]["has_undercuts"])
        self.assertIn("manufacturing_intelligence", fbm_data)
        self.assertIn("manufacturing_difficulty", fbm_data["manufacturing_intelligence"])

    def test_permissions_remain_enforced_no_idor(self):
        client = APIClient()

        # Owner can access FBM analysis and intelligence
        client.force_authenticate(user=self.customer)
        r = client.get(reverse("fbm_analysis", kwargs={"id": self.design.id}))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn("manufacturing_intelligence", r.data["fbm_analysis"])

        # Manufacturer can read non-internal design FBM + intelligence
        client.force_authenticate(user=self.mfg)
        r_ext = client.get(reverse("fbm_analysis", kwargs={"id": self.design.id}))
        self.assertEqual(r_ext.status_code, status.HTTP_200_OK)
        r_int_intel = client.get(reverse("fbm_intelligence", kwargs={"id": self.design.id}))
        self.assertEqual(r_int_intel.status_code, status.HTTP_200_OK)

        # Manufacturer CANNOT read another user's internal design
        r_priv = client.get(reverse("fbm_analysis", kwargs={"id": self.internal_design.id}))
        self.assertEqual(r_priv.status_code, status.HTTP_403_FORBIDDEN)
        r_priv_det = client.get(reverse("design_detail", kwargs={"id": self.internal_design.id}))
        self.assertEqual(r_priv_det.status_code, status.HTTP_404_NOT_FOUND)

        # Another customer CANNOT read owner's design
        client.force_authenticate(user=self.other_customer)
        r_other = client.get(reverse("fbm_analysis", kwargs={"id": self.design.id}))
        self.assertEqual(r_other.status_code, status.HTTP_403_FORBIDDEN)


class SmartViewFBMRegressionTests(TestCase):
    def test_pattern_recognizer_ignores_missing_centers_and_on_plane_features(self):
        import os
        import sys
        from types import SimpleNamespace

        fbm_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "FBM")
        if fbm_dir not in sys.path:
            sys.path.insert(0, fbm_dir)
        from pattern_recognizer import PatternRecognizer

        class _EnumLike:
            def __init__(self, val):
                self.value = val

        # Missing centers must NOT default to (0,0,0) or form a mirror pattern
        no_center = [
            SimpleNamespace(feature_id=i, feature_type=_EnumLike("Fillet"), geometry={"radius": 1.0})
            for i in range(10)
        ]
        self.assertEqual(PatternRecognizer(no_center).recognize_all_patterns(), [])

        # On-axis / on-plane holes at x=0 must NOT mirror against each other across YZ plane
        on_axis = [
            SimpleNamespace(feature_id=0, feature_type=_EnumLike("Blind Hole"), geometry={"center": (0.0, 0.0, 10.0)}),
            SimpleNamespace(feature_id=1, feature_type=_EnumLike("Blind Hole"), geometry={"center": (0.0, 0.0, 20.0)}),
        ]
        mirror_only = PatternRecognizer(on_axis).detect_mirror_patterns(on_axis)
        yz_mirrors = [p for p in mirror_only if p.direction == ("YZ",)]
        self.assertEqual(yz_mirrors, [])

        # True symmetric holes across YZ plane SHOULD be detected
        sym_holes = [
            SimpleNamespace(feature_id=0, feature_type=_EnumLike("Through Hole"), geometry={"center": (-10.0, 5.0, 0.0)}),
            SimpleNamespace(feature_id=1, feature_type=_EnumLike("Through Hole"), geometry={"center": (10.0, 5.0, 0.0)}),
        ]
        sym_patterns = PatternRecognizer(sym_holes).detect_mirror_patterns(sym_holes)
        self.assertTrue(any(p.direction == ("YZ",) and set(p.feature_ids) == {0, 1} for p in sym_patterns))

        # Non-patternable feature types must be excluded
        non_pat = [
            SimpleNamespace(feature_id=0, feature_type=_EnumLike("Planar Face"), geometry={"center": (-10.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=1, feature_type=_EnumLike("Planar Face"), geometry={"center": (10.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=2, feature_type=_EnumLike("External Thread"), geometry={"center": (-10.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=3, feature_type=_EnumLike("External Thread"), geometry={"center": (10.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=4, feature_type=_EnumLike("Turned Taper"), geometry={"center": (-10.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=5, feature_type=_EnumLike("Turned Taper"), geometry={"center": (10.0, 0.0, 0.0)}),
        ]
        self.assertEqual(PatternRecognizer(non_pat).recognize_all_patterns(), [])

    def test_pattern_recognizer_grid_filters_only_lattice_members(self):
        import os
        import sys
        from types import SimpleNamespace

        fbm_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "FBM")
        if fbm_dir not in sys.path:
            sys.path.insert(0, fbm_dir)
        from pattern_recognizer import PatternRecognizer

        class _EnumLike:
            def __init__(self, val):
                self.value = val

        holes = [
            SimpleNamespace(feature_id=0, feature_type=_EnumLike("Through Hole"), geometry={"center": (0.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=1, feature_type=_EnumLike("Through Hole"), geometry={"center": (10.0, 0.0, 0.0)}),
            SimpleNamespace(feature_id=2, feature_type=_EnumLike("Through Hole"), geometry={"center": (0.0, 10.0, 0.0)}),
            SimpleNamespace(feature_id=3, feature_type=_EnumLike("Through Hole"), geometry={"center": (10.0, 10.0, 0.0)}),
            # Outlier NOT on grid
            SimpleNamespace(feature_id=4, feature_type=_EnumLike("Through Hole"), geometry={"center": (3.7, 6.2, 0.0)}),
        ]
        grids = PatternRecognizer(holes).detect_grid_patterns(holes)
        self.assertEqual(len(grids), 1)
        self.assertEqual(set(grids[0].feature_ids), {0, 1, 2, 3})

    def test_feature_mesh_prefers_faces_over_edges(self):
        from designs.feature_mesh import _resolve_feature_face_indices

        class _FakeShape:
            def __init__(self, stype, key):
                self._stype = stype
                self.key = key

            def ShapeType(self):
                return self._stype

        class _FakeFaceMap:
            def __init__(self, mapping):
                self._m = mapping

            def FindIndex(self, obj):
                return self._m.get(obj.key, 0)

        class _FakeEdgeFaceMap:
            def __init__(self, mapping):
                self._m = mapping

            def Contains(self, obj):
                return obj.key in self._m

            def FindFromKey(self, obj):
                return self._m[obj.key]

        class _FakeFeature:
            def __init__(self, faces, edges):
                self.faces = faces
                self.edges = edges

        f_map = _FakeFaceMap({"f1": 1, "f2": 2})
        ef_map = _FakeEdgeFaceMap({"e1": [_FakeShape("FACE", "f1"), _FakeShape("FACE", "f2")]})

        # When faces are present, auxiliary edges must NOT pull in adjacent face f2
        feat_with_faces = _FakeFeature([_FakeShape("FACE", "f1")], [_FakeShape("EDGE", "e1")])
        self.assertEqual(_resolve_feature_face_indices(feat_with_faces, f_map, ef_map, "FACE", "EDGE"), {1})

        # When faces are empty, edges still fall back cleanly
        feat_edges_only = _FakeFeature([], [_FakeShape("EDGE", "e1")])
        self.assertEqual(_resolve_feature_face_indices(feat_edges_only, f_map, ef_map, "FACE", "EDGE"), {1, 2})

    def test_intelligence_categorizes_new_feature_types(self):
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("External Thread"), "Holes & Bores")
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("Turned Taper"), "Bosses & Turned")
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("Tapered Hole"), "Holes & Bores")
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("Chamfer"), "Fillets & Chamfers")
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("Keyway"), "Slots & Grooves")
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("Open Flat"), "Slots & Grooves")
        self.assertEqual(fbm_manufacturing_intelligence._classify_feature_category("Circular Groove (O-Ring)"), "Slots & Grooves")

    def test_mill_turn_planner_enforces_all_invariants(self):
        import os
        import sys
        from types import SimpleNamespace

        fbm_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "FBM")
        if fbm_dir not in sys.path:
            sys.path.insert(0, fbm_dir)
        from FBM_core import MachiningStrategy, ToolType
        from mill_turn_planner import MillTurnProcessPlanner

        class _EnumLike:
            def __init__(self, val):
                self.value = val

        def _f(fid, ftype, center, axis=(0.0, 1.0, 0.0), dia=0.0, depth=0.0, width=0.0, area=100.0, is_ext=True, **kw):
            geom = {"center": center, "axis": axis, "is_external": is_ext}
            if "min_diameter" in kw:
                geom["min_diameter"] = kw.pop("min_diameter")
            if "is_standard_thread" in kw:
                geom["is_standard_thread"] = kw.pop("is_standard_thread")
            if "semi_angle_deg" in kw:
                geom["semi_angle_deg"] = kw.pop("semi_angle_deg")
            return SimpleNamespace(
                feature_id=fid,
                feature_type=_EnumLike(ftype),
                geometry=geom,
                diameter=dia,
                depth=depth,
                width=width,
                area=area,
                orientation={"x": axis[0], "y": axis[1], "z": axis[2]},
                **kw,
            )

        feats = [
            _f(0, "External Thread", (0.0, 5.2, 0.0), dia=18.0, depth=10.5, thread_pitch=0.3175, thread_type="Ø18.0×0.3175mm (80 TPI - Custom)", is_standard_thread=False),
            _f(1, "Circular Boss", (0.0, 19.0, 0.0), dia=22.5, depth=10.0, area=385.0),
            _f(2, "Through Hole", (0.0, 25.0, 0.0), dia=16.0, depth=50.0, is_ext=False, area=2500.0),
            _f(3, "Tapered Hole", (0.0, 63.0, 0.0), dia=16.0, depth=26.0, is_ext=False, min_diameter=10.5, semi_angle_deg=6.0, sink_angle=12.0),
            _f(4, "Circular Boss", (0.0, 26.0, 0.0), dia=30.0, depth=4.0, area=377.0),
            _f(5, "Circular Groove (O-Ring)", (0.0, 32.5, 0.0), dia=24.0, width=3.0, depth=3.0, area=223.0),
            _f(6, "Circular Boss", (0.0, 39.0, 0.0), dia=30.0, depth=4.0, area=377.0),
            _f(7, "Turned Taper", (0.0, 58.5, 0.0), dia=22.5, depth=35.0, min_diameter=13.0, semi_angle_deg=7.73, sink_angle=15.5, area=1969.0),
            _f(8, "Chamfer", (0.0, 86.5, 0.0), dia=8.0, depth=1.0, width=1.0),
            _f(9, "Circular Boss", (0.0, 83.5, 0.0), dia=6.0, depth=5.0, area=94.0),
            _f(10, "Open Flat", (0.0, 19.0, 8.5), axis=(0.0, 0.0, 1.0), width=10.0, length=10.0, depth=3.0, is_ext=True),
            _f(11, "Tapered Hole", (11.0, 31.954, 0.0), axis=(1.0, 0.0, 0.0), dia=2.0, depth=2.5, is_ext=False, semi_angle_deg=10.0, sink_angle=20.0),
        ]
        planner = MillTurnProcessPlanner(feats)
        ops = planner.build_plan()
        self.assertEqual(planner.num_setups, 2)
        self.assertTrue(all(op.tool_diameter > 0.0 for op in ops))
        # No boring bar on external features
        for op in ops:
            if op.tool_type == ToolType.BORING_BAR:
                for fid in op.feature_ids:
                    self.assertFalse(planner.meta[fid]["is_external"])
        # Both setups start with Facing
        self.assertEqual([o for o in ops if o.setup_required == 1][0].strategy, MachiningStrategy.FACING)
        self.assertEqual([o for o in ops if o.setup_required == 2][0].strategy, MachiningStrategy.FACING)
        # External thread uses single-point threading insert
        thr_ops = [o for o in ops if o.strategy == MachiningStrategy.THREAD_TURNING]
        self.assertEqual(len(thr_ops), 1)
        self.assertEqual(thr_ops[0].tool_type, ToolType.OD_THREADING_INSERT)
        # Open flat uses rigid >= 6mm end mill
        flat_ops = [o for o in ops if "Open Flat" in o.operation_name]
        self.assertTrue(flat_ops and all(o.tool_diameter >= 6.0 for o in flat_ops))
        # Single cross-drill op for radial tapered hole
        cross_ops = [o for o in ops if o.strategy == MachiningStrategy.CROSS_DRILLING]
        self.assertEqual(len(cross_ops), 1)

    def test_intelligence_emits_tool_holder_secondary_process_flags(self):
        gd = {
            "volume_cm3": 25.0,
            "bbox_mm": [30.0, 90.0, 30.0],
            "surface_area_cm2": 95.0,
            "fbm_features": [
                {"feature_id": 0, "feature_type": "Turned Taper", "diameter": 22.5, "depth": 35.0},
                {"feature_id": 1, "feature_type": "Through Hole", "diameter": 16.0, "depth": 50.0},
                {"feature_id": 2, "feature_type": "Circular Boss", "diameter": 6.0, "depth": 5.0},
                {"feature_id": 3, "feature_type": "Circular Boss", "diameter": 8.0, "depth": 2.0},
            ],
            "fbm_operations": [
                {"operation_id": 1, "strategy": "Facing", "tool_type": "OD Turning Insert (Rough)", "tool_diameter": 12.0, "estimated_time": 0.4, "setup": 1},
                {"operation_id": 2, "strategy": "Facing", "tool_type": "OD Turning Insert (Rough)", "tool_diameter": 12.0, "estimated_time": 0.4, "setup": 2},
            ],
        }
        report = fbm_manufacturing_intelligence.generate_comprehensive_analysis(gd, "Steel 4140", 1, tolerances="±0.01mm")
        warnings_by_id = {w["id"]: w for w in report["manufacturing_difficulty"]["dfm_warnings"]}
        for wid in ("grinding_stock", "heat_treatment", "taper_grinding"):
            self.assertIn(wid, warnings_by_id)
            self.assertEqual(sorted(warnings_by_id[wid]["feature_ids"]), [0, 1])
            self.assertTrue(warnings_by_id[wid].get("metric_label"))
        self.assertIn("integral_pull_stud", warnings_by_id)
        self.assertEqual(sorted(warnings_by_id["integral_pull_stud"]["feature_ids"]), [2, 3])
        self.assertTrue(warnings_by_id["integral_pull_stud"].get("metric_label"))
        setups = report["advanced_insights"]["setup_summary"]
        self.assertEqual([s["setup"] for s in setups], [1, 2])

    def test_calculate_quote_price_handles_none_feature_type_mill_turn_ops(self):
        import json
        from decimal import Decimal
        from accounts.models import Manufacturer
        from designs.models import Design
        from quotes.pricing import calculate_quote_price

        customer = User.objects.create_user(email="mt_cust@quotanic.com", password="Password123!", role=UserRole.CUSTOMER)
        mfg_user = User.objects.create_user(email="mt_mfg@quotanic.com", password="Password123!", role=UserRole.MANUFACTURER)
        mfg = Manufacturer.objects.create(
            user=mfg_user,
            capabilities={
                "selected_materials": ["Steel 4140", "Aluminum 6061"],
                "pricing_factors": {
                    "material_properties": {
                        "Steel 4140": {"density_g_cm3": 7.85, "cost_usd_kg": 8.0},
                        "Aluminum 6061": {"density_g_cm3": 2.70, "cost_usd_kg": 7.5},
                    },
                    "machining": {"material_removal_rate_cm3_min": 20.0, "rates": {"CNC Turning": 1.5, "CNC Milling": 1.4}},
                    "labor": {"skilled_rate_hourly": 45.0, "efficiency_factor": 0.9},
                    "material_factors": {"yield_rate_percent": 0.95, "scrap_rate_percent": 0.05},
                    "overheads": {"rate_percent": 0.15},
                    "profit_margin": {"rate_percent": 0.25},
                    "risk_contingency": {"rate_percent": 0.05},
                },
            },
        )
        design = Design.objects.create(
            customer=customer,
            design_name="MT Holder",
            material="Steel 4140",
            quantity=1,
            s3_file_key="designs/mt.step",
            geometric_data={
                "volume_cm3": 25.0,
                "bbox_mm": [30.0, 90.0, 30.0],
                "surface_area_cm2": 95.0,
                "fbm_features": [
                    {"feature_id": 0, "feature_type": "External Thread", "diameter": 18.0, "depth": 10.5},
                ],
                "fbm_operations": [
                    {
                        "operation_id": 1,
                        "operation_name": "Face Raw Ø30.0mm Bar Stock (Establish Z0)",
                        "feature_id": None,
                        "feature_type": None,
                        "strategy": "Facing",
                        "tool_type": "OD Turning Insert (Rough)",
                        "tool_diameter": 12.0,
                        "estimated_time": 0.36,
                        "setup_required": 1,
                    },
                    {
                        "operation_id": 2,
                        "operation_name": "Single-Point External Thread Ø18.0×0.3175mm",
                        "feature_id": 0,
                        "feature_type": "External Thread",
                        "strategy": "Thread Turning",
                        "tool_type": "Single-Point External Threading Insert",
                        "tool_diameter": 12.0,
                        "estimated_time": 1.2,
                        "setup_required": 1,
                    },
                    {
                        "operation_id": 3,
                        "operation_name": "Part Off / Transfer to Sub-Spindle",
                        "feature_id": None,
                        "feature_type": None,
                        "strategy": "Sub-Spindle Transfer",
                        "tool_type": "Parting Tool",
                        "tool_diameter": 3.0,
                        "estimated_time": 0.5,
                        "setup_required": 1,
                    },
                ],
            },
        )
        details = calculate_quote_price(design, mfg)
        self.assertEqual(details.errors, [])
        self.assertGreater(details.price_usd, Decimal("0"))
        seqs = json.loads(details.calculation_details["feature_sequences"])
        self.assertIn("Setup & Parting", seqs)
        self.assertNotIn("Feature #None", seqs)
        self.assertIn("Face Raw", seqs["Setup & Parting"])
        self.assertIn("Transfer to Sub-Spindle", seqs["Setup & Parting"])

    def test_material_database_resolve_and_cutting_profile(self):
        import os
        import sys

        fbm_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "FBM")
        if fbm_dir not in sys.path:
            sys.path.insert(0, fbm_dir)
        from material_database import MaterialType, material_db, resolve_material_type

        self.assertEqual(resolve_material_type("Aluminum 6061-T6"), MaterialType.ALUMINUM_6061)
        self.assertEqual(resolve_material_type("4140 alloy steel"), MaterialType.STEEL_4140)
        self.assertEqual(resolve_material_type("Titanium Ti-6Al-4V"), MaterialType.TITANIUM_6AL4V)
        self.assertEqual(resolve_material_type("316L Stainless"), MaterialType.STEEL_STAINLESS_316)
        self.assertEqual(resolve_material_type("Delrin"), MaterialType.PLASTIC_DELRIN)
        self.assertEqual(resolve_material_type("unknown-exotic"), MaterialType.STEEL_MILD)

        p_al = material_db.get_machining_profile("Aluminum 6061")
        p_4140 = material_db.get_machining_profile("Steel 4140")
        p_ti = material_db.get_machining_profile("Titanium 6Al-4V")
        p_mild = material_db.get_machining_profile("Mild Steel (1018)")

        self.assertAlmostEqual(p_mild.time_scale, 1.0, places=3)
        self.assertLess(p_al.time_scale, p_4140.time_scale)
        self.assertLess(p_4140.time_scale, p_ti.time_scale)
        self.assertGreater(p_al.vc_rough, p_4140.vc_rough)
        self.assertGreater(p_4140.vc_rough, p_ti.vc_rough)
        self.assertGreater(p_al.peck_factor, p_ti.peck_factor)
        self.assertLess(p_al.thread_pass_mult, p_ti.thread_pass_mult)

    def test_mill_turn_planner_scales_cycle_time_by_material(self):
        import os
        import sys
        from types import SimpleNamespace

        fbm_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "FBM")
        if fbm_dir not in sys.path:
            sys.path.insert(0, fbm_dir)
        from FBM_core import MachiningStrategy
        from mill_turn_planner import MillTurnProcessPlanner

        class _EnumLike:
            def __init__(self, val):
                self.value = val

        def _f(fid, ftype, center, axis=(0.0, 1.0, 0.0), dia=0.0, depth=0.0, width=0.0, area=100.0, is_ext=True, **kw):
            geom = {"center": center, "axis": axis, "is_external": is_ext}
            if "min_diameter" in kw:
                geom["min_diameter"] = kw.pop("min_diameter")
            return SimpleNamespace(
                feature_id=fid,
                feature_type=_EnumLike(ftype),
                geometry=geom,
                diameter=dia,
                depth=depth,
                width=width,
                area=area,
                orientation={"x": axis[0], "y": axis[1], "z": axis[2]},
                **kw,
            )

        feats = [
            _f(0, "External Thread", (0.0, 5.0, 0.0), dia=18.0, depth=12.0, thread_pitch=1.5, thread_type="M18x1.5"),
            _f(1, "Circular Boss", (0.0, 20.0, 0.0), dia=30.0, depth=20.0, area=1884.0),
            _f(2, "Through Hole", (0.0, 25.0, 0.0), dia=16.0, depth=50.0, is_ext=False, area=2500.0),
            _f(3, "Turned Taper", (0.0, 55.0, 0.0), dia=24.0, depth=30.0, min_diameter=14.0, area=1800.0),
            _f(4, "Open Flat", (0.0, 20.0, 12.0), axis=(0.0, 0.0, 1.0), width=10.0, length=12.0, depth=3.0),
        ]

        ops_al = MillTurnProcessPlanner(feats, material="Aluminum 6061").build_plan()
        ops_4140 = MillTurnProcessPlanner(feats, material="Steel 4140").build_plan()
        ops_ti = MillTurnProcessPlanner(feats, material="Titanium 6Al-4V").build_plan()

        t_al = sum(o.estimated_time for o in ops_al)
        t_4140 = sum(o.estimated_time for o in ops_4140)
        t_ti = sum(o.estimated_time for o in ops_ti)

        self.assertLess(t_al, t_4140)
        self.assertLess(t_4140, t_ti)

        thr_al = [o for o in ops_al if o.strategy == MachiningStrategy.THREAD_TURNING][0]
        thr_ti = [o for o in ops_ti if o.strategy == MachiningStrategy.THREAD_TURNING][0]
        self.assertLess(thr_al.number_of_passes, thr_ti.number_of_passes)
        self.assertEqual(thr_al.coolant, "Mist")
        self.assertEqual(thr_ti.coolant, "Flood")

    def test_prismatic_planner_multi_setup_dag_and_material_scaling(self):
        import os
        import sys
        from types import SimpleNamespace

        fbm_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "FBM")
        if fbm_dir not in sys.path:
            sys.path.insert(0, fbm_dir)
        from FBM_core import MachiningStrategy, ToolType
        from prismatic_planner import PrismaticProcessPlanner

        class _EnumLike:
            def __init__(self, val):
                self.value = val

        def _f(fid, ftype, center, normal, dia=0.0, depth=0.0, width=0.0, length=0.0, area=200.0, vol=0.0, radius=0.0, tol="Standard", **kw):
            geom = {"center": center, "normal": normal, "axis": normal, "radius": radius}
            return SimpleNamespace(
                feature_id=fid,
                feature_type=_EnumLike(ftype),
                geometry=geom,
                diameter=dia,
                depth=depth,
                width=width,
                length=length,
                area=area,
                volume=vol,
                tolerance=tol,
                orientation={"x": normal[0], "y": normal[1], "z": normal[2]},
                accessibility="Top",
                **kw,
            )

        # Pure planar cube -> 0 ops, 0 setups
        cube_feats = [
            _f(i, "Planar Face", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), area=100.0)
            for i in range(6)
        ]
        cube_p = PrismaticProcessPlanner(cube_feats, material="Aluminum 6061")
        self.assertEqual(cube_p.build_plan(), [])
        self.assertEqual(cube_p.num_setups, 0)

        # Multi-setup prismatic housing (+Z, -Z, +X, and 5-axis angled hole)
        feats = [
            _f(0, "Planar Face", (0.0, 0.0, 20.0), (0.0, 0.0, 1.0), area=6000.0),
            _f(1, "Rectangular Pocket", (0.0, 0.0, 12.0), (0.0, 0.0, 1.0), width=40.0, length=60.0, depth=12.0, vol=28800.0, radius=2.0),
            _f(2, "Through Hole", (-25.0, -20.0, 10.0), (0.0, 0.0, 1.0), dia=6.0, depth=20.0),
            _f(3, "Through Hole", (25.0, -20.0, 10.0), (0.0, 0.0, -1.0), dia=6.0, depth=20.0),  # opposite -Z absorbed into +Z!
            _f(4, "Through Hole", (25.0, 20.0, 10.0), (0.0, 0.0, 1.0), dia=6.0, depth=20.0),
            _f(5, "Threaded Hole", (0.0, 0.0, 10.0), (0.0, 0.0, 1.0), dia=8.0, depth=16.0, thread_pitch=1.25),
            _f(6, "Rectangular Pocket", (0.0, 0.0, -10.0), (0.0, 0.0, -1.0), width=30.0, length=40.0, depth=8.0, vol=9600.0),
            _f(7, "Slot", (40.0, 0.0, 0.0), (1.0, 0.0, 0.0), width=10.0, length=35.0, depth=6.0, vol=2100.0),
            _f(8, "Blind Hole", (20.0, 20.0, 10.0), (0.5, 0.0, 0.866), dia=5.0, depth=12.0),
            _f(9, "Chamfer", (0.0, 0.0, 20.0), (0.0, 0.0, 1.0), width=1.0, depth=1.0),
        ]

        p_al = PrismaticProcessPlanner(feats, material="Aluminum 6061")
        ops_al = p_al.build_plan()
        p_ti = PrismaticProcessPlanner(feats, material="Titanium 6Al-4V")
        ops_ti = p_ti.build_plan()

        self.assertEqual(p_al.num_setups, 4)  # +Z, -Z, +X, 3+2/5-Axis
        self.assertTrue(p_al.requires_5axis)
        self.assertTrue(all(o.tool_diameter > 0.0 for o in ops_al))

        # Verify through-hole consolidation: all 3 Ø6mm holes (including -Z) share ONE Setup 1 drill op
        d6_ops = [o for o in ops_al if o.tool_type == ToolType.DRILL and abs(o.tool_diameter - 6.0) < 0.2]
        self.assertEqual(len(d6_ops), 1)
        self.assertEqual(set(d6_ops[0].feature_ids), {2, 3, 4})

        # Verify rest machining triggered for R2.0mm corner inside wide pocket
        self.assertTrue(any("Rest Machine" in o.operation_name for o in ops_al))

        # Verify Tap runs strictly after Drill in Setup 1
        s1_ops = [o for o in ops_al if o.setup_required == 1]
        self.assertEqual(s1_ops[0].strategy, MachiningStrategy.FACING)
        drill_p = max(o.priority for o in s1_ops if o.strategy in (MachiningStrategy.DRILLING, MachiningStrategy.PECK_DRILLING))
        tap_p = min(o.priority for o in s1_ops if o.strategy == MachiningStrategy.TAPPING)
        self.assertLess(drill_p, tap_p)

        # Verify material scaling: Al < Ti
        self.assertLess(sum(o.estimated_time for o in ops_al), sum(o.estimated_time for o in ops_ti))

    def test_compute_setups_respects_prismatic_planner_routing(self):
        gd = {
            "volume_cm3": 45.0,
            "bbox_mm": [80.0, 60.0, 25.0],
            "surface_area_cm2": 180.0,
            "fbm_features": [
                {"feature_id": 0, "feature_type": "Rectangular Pocket", "orientation": {"x": 0, "y": 0, "z": 1}, "volume": 12.0},
                {"feature_id": 1, "feature_type": "Through Hole", "orientation": {"x": 0, "y": 0, "z": -1}, "volume": 2.0},
                {"feature_id": 2, "feature_type": "Slot", "orientation": {"x": 1, "y": 0, "z": 0}, "volume": 6.0},
            ],
            "fbm_operations": [
                {"operation_id": 1, "operation_name": "Face Mill Datum (+Z)", "feature_ids": [], "estimated_time": 0.5, "setup_required": 1},
                {"operation_id": 2, "operation_name": "Rough Pocket", "feature_ids": [0], "estimated_time": 2.0, "setup_required": 1},
                {"operation_id": 3, "operation_name": "Drill Through Hole Ø6.0mm", "feature_ids": [1], "estimated_time": 0.4, "setup_required": 1},
                {"operation_id": 4, "operation_name": "Face Mill Datum (+X)", "feature_ids": [], "estimated_time": 0.4, "setup_required": 2},
                {"operation_id": 5, "operation_name": "Rough Slot", "feature_ids": [2], "estimated_time": 1.1, "setup_required": 2},
            ],
        }
        setups, stock = fbm_manufacturing_intelligence.compute_setups_and_stock(gd, "Aluminum 6061")
        self.assertEqual(len(setups), 2)
        self.assertEqual(setups[0]["name"], "Setup 1 — Top (+Z)")
        self.assertEqual(setups[1]["name"], "Setup 2 — Right (+X)")
        self.assertEqual(setups[0]["axis_label"], "+Z Axis")
        self.assertEqual(setups[1]["axis_label"], "+X Axis")
        self.assertEqual(set(setups[0]["feature_ids"]), {0, 1})
        self.assertEqual(set(setups[1]["feature_ids"]), {2})
        total_alloc = round(sum(s["cut_volume_cm3"] for s in setups), 2)
        self.assertAlmostEqual(total_alloc, stock["total_cut_volume_cm3"], places=2)

    def test_simulate_quote_normalizes_material_scaled_fbm_times(self):
        from designs.models import Design
        from quotes.pricing import simulate_quote_what_if

        customer = User.objects.create_user(email="norm_cust@quotanic.com", password="Password123!", role=UserRole.CUSTOMER)
        design = Design.objects.create(
            customer=customer,
            design_name="Ti Bracket",
            material="Titanium Ti-6Al-4V",
            quantity=1,
            s3_file_key="designs/ti_bracket.step",
            geometric_data={
                "volume_cm3": 20.0,
                "bbox_mm": [50.0, 50.0, 20.0],
                "surface_area_cm2": 110.0,
                "fbm_operations": [
                    {"operation_id": 1, "operation_name": "Rough Pocket", "estimated_time": 60.0, "setup_required": 1},
                ],
            },
        )
        # Same material as design -> should NOT double-scale 60 min by 2.4x (approx $95/hr * 1hr = $95 machining)
        sim_ti = simulate_quote_what_if(design, material="Titanium Ti-6Al-4V", quantity=1)
        sim_al = simulate_quote_what_if(design, material="Aluminum 6061", quantity=1)
        mach_ti = sim_ti["breakdown_per_unit"]["machining"]
        mach_al = sim_al["breakdown_per_unit"]["machining"]
        self.assertAlmostEqual(mach_ti, 95.0, delta=1.0)
        self.assertLess(mach_al, mach_ti)
        self.assertAlmostEqual(mach_al, 95.0 / 2.4, delta=1.5)


class Tier1SmartViewTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email="tier1_cust@quotanic.com", password="Password123!", role=UserRole.CUSTOMER
        )
        self.other_customer = User.objects.create_user(
            email="tier1_other@quotanic.com", password="Password123!", role=UserRole.CUSTOMER
        )
        self.mfg = User.objects.create_user(
            email="tier1_mfg@quotanic.com", password="Password123!", role=UserRole.MANUFACTURER
        )
        self.design = Design.objects.create(
            customer=self.customer,
            design_name="Tier 1 Test Part",
            s3_file_key="uploads/designs/tier1_test.step",
            material="Aluminum 6061",
            quantity=1,
            tolerances="±0.125 mm",
            surface_finish="As Machined",
            status=DesignStatus.ANALYSIS_COMPLETE,
            geometric_data=SAMPLE_GEOMETRIC_DATA,
        )
        self.client = APIClient()

    def test_compute_setups_and_stock_round_bar_and_plate(self):
        # Round Bar (turned/cylindrical part)
        cyl_data = {
            "volume_cm3": 30.0,
            "bbox_mm": [30.0, 90.0, 30.0],
            "surface_area_cm2": 120.0,
            "fbm_features": [
                {"feature_id": 0, "feature_type": "Circular Boss", "orientation": {"x": 0, "y": 1, "z": 0}, "volume": 20.0},
                {"feature_id": 1, "feature_type": "External Thread", "orientation": {"x": 0, "y": 1, "z": 0}, "volume": 5.0, "thread_type": "M18.0x1.18", "thread_pitch": 1.18},
                {"feature_id": 2, "feature_type": "Keyway", "orientation": {"x": 1, "y": 0, "z": 0}, "volume": 5.0},
            ],
            "fbm_operations": [
                {"operation_id": 1, "feature_ids": [0, 1], "estimated_time": 6.0},
                {"operation_id": 2, "feature_ids": [2], "estimated_time": 4.0},
            ],
        }
        setups, stock = fbm_manufacturing_intelligence.compute_setups_and_stock(cyl_data, "Aluminum 6061")
        self.assertEqual(stock["stock_type"], "Round Bar")
        self.assertEqual(stock["stock_axis"], "Y")
        self.assertEqual(stock["stock_diameter_mm"], 32.0)
        self.assertEqual(stock["stock_length_mm"], 95.0)
        self.assertEqual(stock["stock_bbox_mm"], [32.0, 95.0, 32.0])
        self.assertGreater(stock["stock_volume_cm3"], stock["part_volume_cm3"])
        self.assertGreater(stock["buy_to_fly_ratio"], 1.0)
        self.assertGreaterEqual(len(setups), 2)
        self.assertAlmostEqual(
            sum(s["cut_volume_cm3"] for s in setups), stock["total_cut_volume_cm3"], places=1
        )
        self.assertEqual(setups[0]["setup_id"], "spindle")

        # Round Bar oriented along X-axis (OD 45mm -> min 48mm -> snaps to Ø50mm, len 120mm -> 125mm)
        cyl_x_data = {
            "volume_cm3": 140.0,
            "bbox_mm": [120.0, 45.0, 45.0],
            "surface_area_cm2": 220.0,
            "fbm_features": [
                {"feature_id": 0, "feature_type": "Circular Boss", "orientation": {"x": 1, "y": 0, "z": 0}, "volume": 100.0},
            ],
            "fbm_operations": [],
        }
        _, stock_x = fbm_manufacturing_intelligence.compute_setups_and_stock(cyl_x_data, "Steel 4140")
        self.assertEqual(stock_x["stock_type"], "Round Bar")
        self.assertEqual(stock_x["stock_axis"], "X")
        self.assertEqual(stock_x["stock_diameter_mm"], 50.0)
        self.assertEqual(stock_x["stock_length_mm"], 125.0)
        self.assertEqual(stock_x["stock_bbox_mm"], [125.0, 50.0, 50.0])

        # Plate / Block (prismatic part with proportional per-axis allowances)
        plate_data = {
            "volume_cm3": 80.0,
            "bbox_mm": [180.0, 60.0, 20.0],
            "surface_area_cm2": 180.0,
            "fbm_features": [
                {"feature_id": 0, "feature_type": "Rectangular Pocket", "orientation": {"x": 0, "y": 0, "z": 1}, "volume": 15.0},
                {"feature_id": 1, "feature_type": "Through Hole", "orientation": {"x": 0, "y": 0, "z": -1}, "volume": 5.0},
            ],
            "fbm_operations": [
                {"operation_id": 1, "feature_ids": [0], "estimated_time": 5.0},
                {"operation_id": 2, "feature_ids": [1], "estimated_time": 2.0},
            ],
        }
        p_setups, p_stock = fbm_manufacturing_intelligence.compute_setups_and_stock(plate_data, "Steel 1018")
        self.assertEqual(p_stock["stock_type"], "Plate / Block")
        self.assertIsNone(p_stock["stock_axis"])
        self.assertEqual(p_stock["stock_bbox_mm"], [186.0, 64.0, 23.0])
        self.assertEqual(len(p_setups), 2)
        self.assertAlmostEqual(
            sum(s["cut_volume_cm3"] for s in p_setups), p_stock["total_cut_volume_cm3"], places=1
        )

    def test_machinist_dfm_traps_emitted_with_metric_labels(self):
        trap_data = {
            "volume_cm3": 25.0,
            "bbox_mm": [50.0, 50.0, 40.0],
            "surface_area_cm2": 100.0,
            "fbm_geometry_analysis": {"has_thin_walls": True, "min_wall_thickness": 0.9, "has_undercuts": False},
            "fbm_features": [
                {"feature_id": 0, "feature_type": "Blind Hole", "diameter": 2.0, "depth": 12.0, "orientation": {"x": 0, "y": 0, "z": 1}},
                {"feature_id": 1, "feature_type": "Rectangular Pocket", "width": 6.0, "depth": 22.0, "orientation": {"x": 0, "y": 0, "z": 1}},
                {"feature_id": 2, "feature_type": "Fillet", "radius": 0.8, "orientation": {"x": 1, "y": 0, "z": 0}},
                {"feature_id": 3, "feature_type": "External Thread", "thread_type": "M12.0x1.0", "thread_pitch": 1.0, "orientation": {"x": 0, "y": 0, "z": 1}},
            ],
            "fbm_operations": [],
        }
        intel = fbm_manufacturing_intelligence.generate_comprehensive_analysis(
            trap_data, "Aluminum 6061", quantity=1, tolerances="±0.025 mm"
        )
        warnings = intel["manufacturing_difficulty"]["dfm_warnings"]
        codes = {w["code"]: w for w in warnings}
        for expected in (
            "deep_hole",
            "small_hole_diameter",
            "flat_bottom_hole",
            "deep_cut_cavity",
            "small_internal_radius",
            "sharp_internal_corner",
            "threaded_features",
            "thin_wall",
            "tight_tolerance",
        ):
            self.assertIn(expected, codes, f"Missing DFM trap code: {expected}")
            self.assertTrue(codes[expected].get("metric_label"), f"Missing metric_label on {expected}")
        self.assertIn("setup_plan", intel)
        self.assertIn("stock_analysis", intel)

    def test_simulate_quote_endpoint_permissions_and_what_if(self):
        url = reverse("design_simulate_quote", args=[self.design.id])

        # Unauthenticated -> 401
        self.assertEqual(self.client.post(url, {}, format="json").status_code, status.HTTP_401_UNAUTHORIZED)

        # Unrelated customer -> 403
        self.client.force_authenticate(user=self.other_customer)
        self.assertEqual(self.client.post(url, {}, format="json").status_code, status.HTTP_403_FORBIDDEN)

        # Invalid quantity -> 400
        self.client.force_authenticate(user=self.customer)
        self.assertEqual(self.client.post(url, {"quantity": 0}, format="json").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.post(url, {"lead_time_tier": "invalid"}, format="json").status_code, status.HTTP_400_BAD_REQUEST)

        # Create a real Quote (manufacturer FK is User) to cover baseline resolution
        from decimal import Decimal
        from accounts.models import Manufacturer
        from quotes.models import Quote

        Manufacturer.objects.create(
            user=self.mfg,
            capabilities={"pricing_factors": {"machining": {"setup_fee_usd": 90.0}}},
        )
        Quote.objects.create(
            design=self.design,
            manufacturer=self.mfg,
            price_usd=Decimal("500.00"),
            estimated_lead_time_days=10,
        )

        # Baseline simulation (customer)
        base_res = self.client.post(url, {"material": "Aluminum 6061", "quantity": 1, "tolerances": "±0.125 mm", "surface_finish": "As Machined", "lead_time_tier": "standard"}, format="json")
        self.assertEqual(base_res.status_code, status.HTTP_200_OK)
        self.assertEqual(base_res.data["baseline_quote_usd"], 500.0)
        self.assertIsNotNone(base_res.data["delta_usd"])
        base_total = base_res.data["total_price_usd"]
        self.assertGreater(len(base_res.data["quantity_breaks"]), 4)

        # Tougher spec must cost more and lower lead time on rush
        rush_res = self.client.post(url, {"material": "Titanium Ti-6Al-4V", "quantity": 1, "tolerances": "±0.025 mm", "surface_finish": "Anodize Type III", "lead_time_tier": "rush"}, format="json")
        self.assertEqual(rush_res.status_code, status.HTTP_200_OK)
        self.assertGreater(rush_res.data["total_price_usd"], base_total)

        # Manufacturer can simulate non-internal design too
        self.client.force_authenticate(user=self.mfg)
        mfg_res = self.client.post(url, {"quantity": 25}, format="json")
        self.assertEqual(mfg_res.status_code, status.HTTP_200_OK)
        self.assertLess(mfg_res.data["unit_price_usd"], base_res.data["unit_price_usd"])

        # Design row must NOT be mutated
        self.design.refresh_from_db()
        self.assertEqual(self.design.material, "Aluminum 6061")
        self.assertEqual(self.design.quantity, 1)


