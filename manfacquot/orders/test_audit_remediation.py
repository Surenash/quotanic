from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User, UserRole
from designs.models import Design, DesignStatus
from quotes.models import Quote, QuoteStatus
from .models import Order, OrderStatus


@override_settings(RAZORPAY_KEY_ID='rzp_test_key', RAZORPAY_KEY_SECRET='rzp_test_secret', RAZORPAY_USD_TO_INR_RATE='84.0')
class OrdersAuditRemediationTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='ord_cust@example.com',
            password='StrongPassword123!',
            role=UserRole.CUSTOMER,
        )
        self.manufacturer = User.objects.create_user(
            email='ord_mfg@example.com',
            password='StrongPassword123!',
            role=UserRole.MANUFACTURER,
        )
        self.design_a = Design.objects.create(
            customer=self.customer,
            design_name='Part A',
            s3_file_key=f'uploads/designs/{self.customer.id}/a.stl',
            material='Aluminum',
            quantity=1,
            status=DesignStatus.ANALYSIS_COMPLETE,
        )
        self.design_b = Design.objects.create(
            customer=self.customer,
            design_name='Part B',
            s3_file_key=f'uploads/designs/{self.customer.id}/b.stl',
            material='Aluminum',
            quantity=1,
            status=DesignStatus.ANALYSIS_COMPLETE,
        )
        self.quote_a = Quote.objects.create(
            design=self.design_a,
            manufacturer=self.manufacturer,
            price_usd=Decimal('10.00'),
            estimated_lead_time_days=5,
            status=QuoteStatus.ACCEPTED,
        )
        self.quote_b = Quote.objects.create(
            design=self.design_b,
            manufacturer=self.manufacturer,
            price_usd=Decimal('1000.00'),
            estimated_lead_time_days=10,
            status=QuoteStatus.ACCEPTED,
        )
        self.order_a = Order.objects.create(
            design=self.design_a,
            accepted_quote=self.quote_a,
            customer=self.customer,
            manufacturer=self.manufacturer,
            status=OrderStatus.PENDING_PAYMENT,
            order_total_price_usd=Decimal('10.00'),
        )
        self.order_b = Order.objects.create(
            design=self.design_b,
            accepted_quote=self.quote_b,
            customer=self.customer,
            manufacturer=self.manufacturer,
            status=OrderStatus.PENDING_PAYMENT,
            order_total_price_usd=Decimal('1000.00'),
        )

    @patch('orders.views.razorpay.Client')
    def test_order_payment_converts_usd_to_inr_and_saves_razorpay_order_id(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client.order.create.return_value = {
            'id': 'order_rzp_123',
            'amount': 84000,
            'currency': 'INR',
        }
        mock_client_cls.return_value = mock_client

        self.client.force_authenticate(user=self.customer)
        resp = self.client.post(reverse('order_process_payment', kwargs={'id': self.order_a.id}))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        sent_data = mock_client.order.create.call_args.kwargs['data']
        self.assertEqual(sent_data['amount'], 84000)
        self.assertEqual(sent_data['currency'], 'INR')

        self.order_a.refresh_from_db()
        self.assertEqual(self.order_a.razorpay_order_id, 'order_rzp_123')

    @patch('orders.views.razorpay.Client')
    def test_payment_callback_blocks_cross_order_replay(self, mock_client_cls):
        self.order_a.razorpay_order_id = 'order_rzp_A'
        self.order_a.save(update_fields=['razorpay_order_id'])

        mock_client = MagicMock()
        mock_client.utility.verify_payment_signature.return_value = None
        mock_client_cls.return_value = mock_client

        resp = self.client.post(
            reverse('payment_callback'),
            {
                'razorpay_order_id': 'order_rzp_A',
                'razorpay_payment_id': 'pay_rzp_1',
                'razorpay_signature': 'valid_sig',
                'internal_order_id': str(self.order_b.id),
            },
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.order_b.refresh_from_db()
        self.assertEqual(self.order_b.status, OrderStatus.PENDING_PAYMENT)

    @patch('orders.views.razorpay.Client')
    def test_payment_callback_verifies_and_rejects_non_pending(self, mock_client_cls):
        self.order_a.razorpay_order_id = 'order_rzp_A'
        self.order_a.save(update_fields=['razorpay_order_id'])

        mock_client = MagicMock()
        mock_client.utility.verify_payment_signature.return_value = None
        mock_client_cls.return_value = mock_client

        ok = self.client.post(
            reverse('payment_callback'),
            {
                'razorpay_order_id': 'order_rzp_A',
                'razorpay_payment_id': 'pay_rzp_A',
                'razorpay_signature': 'valid_sig',
                'internal_order_id': str(self.order_a.id),
            },
            format='json',
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.order_a.refresh_from_db()
        self.assertEqual(self.order_a.status, OrderStatus.PROCESSING)
        self.assertEqual(self.order_a.razorpay_payment_id, 'pay_rzp_A')

        # Non-pending order cannot be marked paid
        self.order_b.razorpay_order_id = 'order_rzp_cancelled'
        self.order_b.status = OrderStatus.CANCELLED_BY_CUSTOMER
        self.order_b.save(update_fields=['razorpay_order_id', 'status'])
        bad = self.client.post(
            reverse('payment_callback'),
            {
                'razorpay_order_id': 'order_rzp_cancelled',
                'razorpay_payment_id': 'pay_rzp_B',
                'razorpay_signature': 'valid_sig',
            },
            format='json',
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.order_b.refresh_from_db()
        self.assertEqual(self.order_b.status, OrderStatus.CANCELLED_BY_CUSTOMER)
