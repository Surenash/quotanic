from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Manufacturer, User, UserRole
from designs.models import Design, DesignStatus
from orders.models import Order
from .models import Quote, QuoteStatus
from .pricing import calculate_quote_price


class QuotesAuditRemediationTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='qt_cust@example.com',
            password='StrongPassword123!',
            role=UserRole.CUSTOMER,
        )
        self.mfg1 = User.objects.create_user(
            email='qt_mfg1@example.com',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.mfg2 = User.objects.create_user(
            email='qt_mfg2@example.com',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.design = Design.objects.create(
            customer=self.customer,
            design_name='Bracket',
            s3_file_key=f'uploads/designs/{self.customer.id}/bracket.step',
            material='Aluminum 6061',
            quantity=10,
            status=DesignStatus.ANALYSIS_COMPLETE,
            geometric_data={'volume_cm3': 50.0, 'surface_area_cm2': 120.0},
        )
        self.quote1 = Quote.objects.create(
            design=self.design,
            manufacturer=self.mfg1,
            price_usd=Decimal('250.00'),
            estimated_lead_time_days=7,
            status=QuoteStatus.PENDING,
        )
        self.quote2 = Quote.objects.create(
            design=self.design,
            manufacturer=self.mfg2,
            price_usd=Decimal('300.00'),
            estimated_lead_time_days=5,
            status=QuoteStatus.PENDING,
        )

    def test_create_quote_succeeds_without_duplicate_save_error(self):
        mfg3 = User.objects.create_user(
            email='qt_mfg3@example.com',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.client.force_authenticate(user=mfg3)
        resp = self.client.post(
            reverse('design-quote-list-create', kwargs={'design_id': self.design.id}),
            {'price_usd': '199.00', 'estimated_lead_time_days': 6, 'notes': 'Ready'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_customer_cannot_tamper_with_quote_price(self):
        self.client.force_authenticate(user=self.customer)
        resp = self.client.patch(
            reverse('quote-detail', kwargs={'id': self.quote1.id}),
            {'status': QuoteStatus.ACCEPTED, 'price_usd': '0.01'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.quote1.refresh_from_db()
        self.assertEqual(self.quote1.price_usd, Decimal('250.00'))
        self.assertEqual(self.quote1.status, QuoteStatus.PENDING)

    def test_manufacturer_cannot_self_accept_quote(self):
        self.client.force_authenticate(user=self.mfg1)
        resp = self.client.patch(
            reverse('quote-detail', kwargs={'id': self.quote1.id}),
            {'status': QuoteStatus.ACCEPTED},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.quote1.refresh_from_db()
        self.assertEqual(self.quote1.status, QuoteStatus.PENDING)

    def test_accepting_quote_creates_order_rejects_siblings_and_orders_design(self):
        self.client.force_authenticate(user=self.customer)
        resp = self.client.patch(
            reverse('quote-detail', kwargs={'id': self.quote1.id}),
            {'status': QuoteStatus.ACCEPTED},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.quote1.refresh_from_db()
        self.quote2.refresh_from_db()
        self.design.refresh_from_db()
        self.assertEqual(self.quote1.status, QuoteStatus.ACCEPTED)
        self.assertEqual(self.quote2.status, QuoteStatus.REJECTED)
        self.assertEqual(self.design.status, DesignStatus.ORDERED)
        order = Order.objects.get(accepted_quote=self.quote1)
        self.assertEqual(order.order_total_price_usd, Decimal('250.00'))


class PricingAuditRemediationTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='pr_cust@example.com',
            password='StrongPassword123!',
            role=UserRole.CUSTOMER,
        )
        self.mfg_user = User.objects.create_user(
            email='pr_mfg@example.com',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.manufacturer = Manufacturer.objects.create(
            user=self.mfg_user,
            capabilities={
                'materials_supported': ['Aluminum 6061'],
                'pricing_factors': {
                    'material_properties': {
                        'Aluminum 6061': {'density_g_cm3': 2.7, 'cost_usd_kg': 6.0}
                    },
                    'machining': {'material_removal_rate_cm3_min': 20.0, 'rates': {'CNC Milling (3-Axis)': 1.5}},
                    'labor': {'skilled_rate_hourly': 40.0, 'efficiency_factor': 0.85},
                    'material_factors': {'yield_rate_percent': 0.95, 'scrap_rate_percent': 0.05},
                    'overheads': {'rate_percent': 0.1},
                    'profit_margin': {'rate_percent': 0.2},
                },
            },
        )

    def test_materials_supported_fallback_and_setup_labor_amortized(self):
        d1 = Design.objects.create(
            customer=self.customer,
            design_name='One',
            s3_file_key=f'uploads/designs/{self.customer.id}/one.step',
            material='Aluminum 6061',
            quantity=1,
            geometric_data={'volume_cm3': 40.0, 'surface_area_cm2': 100.0},
        )
        d100 = Design.objects.create(
            customer=self.customer,
            design_name='Hundred',
            s3_file_key=f'uploads/designs/{self.customer.id}/hundred.step',
            material='Aluminum 6061',
            quantity=100,
            geometric_data={'volume_cm3': 40.0, 'surface_area_cm2': 100.0},
        )
        r1 = calculate_quote_price(d1, self.manufacturer)
        r100 = calculate_quote_price(d100, self.manufacturer)
        self.assertEqual(r1.errors, [])
        self.assertEqual(r100.errors, [])
        labor1 = Decimal(r1.calculation_details['labor_cost_per_unit'].split()[0])
        labor100 = Decimal(r100.calculation_details['labor_cost_per_unit'].split()[0])
        self.assertLess(labor100, labor1)
