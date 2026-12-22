from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from django.db import transaction
from .models import Quote, QuoteStatus
from .serializers import QuoteSerializer
from designs.models import Design, DesignStatus
from orders.models import Order, OrderStatus

class IsOwnerOrManufacturerOrReadOnly(permissions.BasePermission):
    """
    Custom permission to only allow:
    - The design owner to view quotes for their design and accept/reject pending quotes (status only).
    - The manufacturer who created the quote to view/edit pricing fields (never status) or delete if pending.
    - Admins to do anything.
    """
    MANUFACTURER_EDITABLE_FIELDS = {'price_usd', 'estimated_lead_time_days', 'notes'}

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            # Allow read access if user is design owner or quoting manufacturer
            return obj.design.customer == request.user or obj.manufacturer == request.user or request.user.is_staff

        if request.user.is_staff:
            return True

        if request.user == obj.manufacturer:
            if obj.status != QuoteStatus.PENDING:
                return False
            if request.method == 'DELETE':
                return True
            if request.method in ('PUT', 'PATCH'):
                payload_keys = set(request.data.keys()) if hasattr(request.data, 'keys') else set()
                return payload_keys.issubset(self.MANUFACTURER_EDITABLE_FIELDS)
            return False

        if request.user == obj.design.customer:
            if obj.status != QuoteStatus.PENDING or request.method != 'PATCH':
                return False
            payload_keys = set(request.data.keys()) if hasattr(request.data, 'keys') else set()
            if payload_keys != {'status'}:
                return False
            return request.data.get('status') in {QuoteStatus.ACCEPTED, QuoteStatus.REJECTED}

        return False

class QuoteListCreateView(generics.ListCreateAPIView):
    """
    GET /api/designs/{design_id}/quotes/ - List quotes for a design.
    POST /api/designs/{design_id}/quotes/ - Create a new quote for a design.
    """
    serializer_class = QuoteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        design_id = self.kwargs.get('design_id')
        design = get_object_or_404(Design, id=design_id)
        
        # Only the design owner or an admin can list all quotes for a design
        if self.request.user == design.customer or self.request.user.is_staff:
            return Quote.objects.filter(design=design)
        
        # A manufacturer viewing the list should only see their own quote for that design
        return Quote.objects.filter(design=design, manufacturer=self.request.user)

    def perform_create(self, serializer):
        design_id = self.kwargs.get('design_id')
        design = get_object_or_404(Design, id=design_id)
        
        # Ensure the user creating the quote is a manufacturer
        if self.request.user.role != 'manufacturer':
            raise permissions.PermissionDenied("Only manufacturers can create quotes.")

        serializer.save(design=design, manufacturer=self.request.user)

class QuoteListView(generics.ListAPIView):
    """
    GET /api/quotes/ - List all quotes for the authenticated user.
    - Manufacturers see quotes they created (or requests sent to them).
    - Customers see quotes for their designs.
    """
    serializer_class = QuoteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'manufacturer':
            return Quote.objects.filter(manufacturer=user)
        elif user.role == 'customer':
            return Quote.objects.filter(design__customer=user)
        return Quote.objects.none()

class QuoteDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET /api/quotes/{id}/ - Retrieve a quote.
    PUT /api/quotes/{id}/ - Update a quote.
    PATCH /api/quotes/{id}/ - Partially update a quote.
    DELETE /api/quotes/{id}/ - Delete a quote.
    """
    queryset = Quote.objects.all()
    serializer_class = QuoteSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrManufacturerOrReadOnly]
    lookup_field = 'id'

    def perform_update(self, serializer):
        new_status = serializer.validated_data.get('status')

        if new_status == QuoteStatus.ACCEPTED:
            with transaction.atomic():
                quote = Quote.objects.select_for_update().get(pk=serializer.instance.pk)
                if quote.status != QuoteStatus.PENDING:
                    raise ValidationError({"status": "Only pending quotes can be accepted."})

                quote = serializer.save()

                # Reject competing pending quotes for the same design
                Quote.objects.filter(
                    design=quote.design,
                    status=QuoteStatus.PENDING,
                ).exclude(pk=quote.pk).update(status=QuoteStatus.REJECTED)

                # Mark design as ordered
                design = quote.design
                design.status = DesignStatus.ORDERED
                design.save(update_fields=['status', 'updated_at'])

                # Check if an order already exists for this quote to prevent duplicates
                if not Order.objects.filter(accepted_quote=quote).exists():
                    order = Order.objects.create(
                        design=design,
                        accepted_quote=quote,
                        customer=design.customer,
                        manufacturer=quote.manufacturer,
                        status=OrderStatus.PENDING_PAYMENT,
                        order_total_price_usd=quote.price_usd,
                    )
                    order.calculate_and_set_estimated_delivery(quote.estimated_lead_time_days)
                    order.save()
        else:
            serializer.save()
