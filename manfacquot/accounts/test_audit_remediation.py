from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Customer, Manufacturer, User, UserRole


class AccountsAuditRemediationTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='cust@example.com',
            password='StrongPassword123!',
            company_name='Cust Co',
            role=UserRole.CUSTOMER,
        )
        self.manufacturer_user = User.objects.create_user(
            email='mfg@example.com',
            password='StrongPassword123!',
            company_name='Mfg Co',
            role=UserRole.MANUFACTURER,
        )
        self.manufacturer = Manufacturer.objects.create(
            user=self.manufacturer_user,
            location='Mumbai',
            capabilities={
                'materials_supported': ['Aluminum 6061'],
                'pricing_factors': {
                    'labor': {'skilled_rate_hourly': 35.0, 'efficiency_factor': 0.85},
                    'material_factors': {'yield_rate_percent': 0.95, 'scrap_rate_percent': 0.05},
                },
            },
        )

    def test_register_rejects_admin_role(self):
        resp = self.client.post(
            reverse('user_register'),
            {
                'email': 'hacker@example.com',
                'company_name': 'Evil',
                'password': 'StrongPassword123!',
                'password2': 'StrongPassword123!',
                'role': 'admin',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(email='hacker@example.com').exists())

    def test_me_patch_cannot_escalate_role(self):
        self.client.force_authenticate(user=self.customer)
        resp = self.client.patch(
            reverse('current_user'),
            {'role': UserRole.MANUFACTURER, 'company_name': 'Updated Co'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.role, UserRole.CUSTOMER)
        self.assertEqual(self.customer.company_name, 'Updated Co')

    def test_public_manufacturer_list_hides_pii_and_pricing_factors(self):
        resp = self.client.get(reverse('manufacturer_list'))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(len(resp.data) >= 1)
        item = resp.data[0]
        self.assertNotIn('email', item)
        self.assertNotIn('phone_number', item)
        self.assertNotIn('address', item)
        self.assertNotIn('pricing_factors', str(item))

    def test_manufacturer_settings_rejects_customer(self):
        self.client.force_authenticate(user=self.customer)
        resp = self.client.put(
            reverse('manufacturer_settings'),
            {'capabilities': {'location': 'x'}},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_manufacturer_settings_validates_bounds_and_deep_merges(self):
        self.client.force_authenticate(user=self.manufacturer_user)
        bad = self.client.put(
            reverse('manufacturer_settings'),
            {'capabilities': {'pricing_factors': {'material_factors': {'yield_rate_percent': 0}}}},
            format='json',
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        good = self.client.put(
            reverse('manufacturer_settings'),
            {'capabilities': {'pricing_factors': {'labor': {'skilled_rate_hourly': 50.0}}}},
            format='json',
        )
        self.assertEqual(good.status_code, status.HTTP_200_OK)
        self.manufacturer.refresh_from_db()
        labor = self.manufacturer.capabilities['pricing_factors']['labor']
        self.assertEqual(labor['skilled_rate_hourly'], 50.0)
        self.assertEqual(labor['efficiency_factor'], 0.85)


class CustomerManagerTests(TestCase):
    def test_create_user_hashes_password_and_returns_instance(self):
        user = Customer.objects.create_user(
            email='NEW@EXAMPLE.COM',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.assertIsNotNone(user)
        self.assertEqual(user.role, UserRole.CUSTOMER)
        self.assertTrue(user.check_password('StrongPassword123!'))
        self.assertEqual(user.email, 'NEW@example.com')
