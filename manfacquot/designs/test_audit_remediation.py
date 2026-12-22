from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Manufacturer, User, UserRole
from .fbm_manufacturing_intelligence import FBMManufacturingIntelligence, ManufacturingProcess
from .matcher import smart_matcher
from .models import Design, DesignStatus


class DesignsAuditRemediationTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='ds_cust@example.com',
            password='StrongPassword123!',
            role=UserRole.CUSTOMER,
        )
        self.other = User.objects.create_user(
            email='ds_other@example.com',
            password='StrongPassword123!',
            role=UserRole.CUSTOMER,
        )
        self.mfg_user = User.objects.create_user(
            email='ds_mfg@example.com',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.design = Design.objects.create(
            customer=self.customer,
            design_name='Plate',
            s3_file_key=f'uploads/designs/{self.customer.id}/plate.step',
            material='Aluminum 6061',
            quantity=5,
            is_internal=False,
            status=DesignStatus.ANALYSIS_COMPLETE,
            geometric_data={
                'volume_cm3': 20.0,
                'fbm_features': [{'feature_id': 1, 'feature_type': 'Hole (Through)'}],
                'fbm_operations': [],
                'fbm_patterns': [],
            },
        )

    def test_upload_url_rejects_non_cad_extensions(self):
        self.client.force_authenticate(user=self.customer)
        for bad_name in ['evil.sh', '../../etc/passwd', 'payload.exe']:
            resp = self.client.post(
                reverse('design_upload_url'),
                {'fileName': bad_name, 'fileType': 'application/octet-stream'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, msg=bad_name)

    @patch('designs.tasks.analyze_cad_file.delay')
    def test_design_create_rejects_traversal_and_foreign_prefix(self, _mock_delay):
        self.client.force_authenticate(user=self.customer)
        for bad_key in [
            f'uploads/designs/{self.other.id}/stolen.stl',
            f'uploads/designs/{self.customer.id}/../../etc/passwd',
            '/etc/passwd',
        ]:
            resp = self.client.post(
                reverse('design_list_create'),
                {
                    'design_name': 'Bad',
                    's3_file_key': bad_key,
                    'material': 'Aluminum',
                    'quantity': 1,
                },
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST, msg=bad_key)

    def test_manufacturer_read_only_on_designs_and_can_read_fbm(self):
        self.client.force_authenticate(user=self.mfg_user)
        detail_url = reverse('design_detail', kwargs={'id': self.design.id})
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.patch(detail_url, {'design_name': 'Hacked'}, format='json').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.delete(detail_url).status_code, status.HTTP_403_FORBIDDEN)

        fbm_url = reverse('fbm_features', kwargs={'id': self.design.id})
        self.assertEqual(self.client.get(fbm_url).status_code, status.HTTP_200_OK)


class MatcherAndIntelligenceTests(TestCase):
    def test_matcher_handles_enum_process_and_no_double_rating_penalty(self):
        cust = User.objects.create_user(email='mc@example.com', password='StrongPassword123!', role=UserRole.CUSTOMER)
        mfg_u = User.objects.create_user(email='mm@example.com', password='StrongPassword123!', role=UserRole.MANUFACTURER)
        mfg = Manufacturer.objects.create(
            user=mfg_u,
            average_rating=0.0,
            capabilities={'processes': ['milling_3_axis']},
        )
        design = Design.objects.create(
            customer=cust,
            design_name='Block',
            s3_file_key=f'uploads/designs/{cust.id}/b.step',
            material='Aluminum',
            quantity=1,
        )
        reqs = {'primary_process': ManufacturingProcess.MILLING_3_AXIS, 'secondary_operations': []}
        score = smart_matcher.calculate_match_score(design, reqs, mfg)
        self.assertEqual(score, 100.0)

    def test_intelligence_17_4_stainless_no_attribute_error(self):
        intel = FBMManufacturingIntelligence()
        reqs = intel.determine_manufacturing_requirements({}, '17-4 Stainless Steel', 10)
        self.assertIn(ManufacturingProcess.TEMPERING, reqs['secondary_operations'])
