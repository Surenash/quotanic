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
        self.assertEqual(len(adv["setup_summary"]), 2)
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
