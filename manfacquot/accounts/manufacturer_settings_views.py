from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from accounts.models import Manufacturer


def get_default_settings():
    """Returns default settings structure for manufacturer pricing"""
    return {
        'pricing_factors': {
            'material_properties': {
                'Aluminum': {'density_g_cm3': 2.7, 'cost_usd_kg': 4.0},
                'Aluminum 6061': {'density_g_cm3': 2.7, 'cost_usd_kg': 4.5},
                'Aluminum 7075': {'density_g_cm3': 2.81, 'cost_usd_kg': 6.0},
                'Steel': {'density_g_cm3': 7.85, 'cost_usd_kg': 2.0},
                'Stainless Steel 304': {'density_g_cm3': 8.0, 'cost_usd_kg': 5.0},
                'Stainless Steel 316': {'density_g_cm3': 8.0, 'cost_usd_kg': 6.5},
                'Titanium': {'density_g_cm3': 4.5, 'cost_usd_kg': 40.0},
                'Brass': {'density_g_cm3': 8.5, 'cost_usd_kg': 8.0},
                'Copper': {'density_g_cm3': 8.96, 'cost_usd_kg': 10.0}
            },
            'machining': {
                'machining_rate_usd_min': 1.5,
                'setup_fee_usd': 150.0,
                'base_run_cost_unit': 5.0,
                'material_removal_rate_cm3_min': 20.0,
                '5_axis_multiplier': 2.0
            },
            'labor': {
                'skilled_rate_hourly': 25.0,
                'efficiency_factor': 1.0
            },
            'overheads': {
                'rate_percent': 0.20
            },
            'material_factors': {
                'scrap_rate_percent': 0.10,
                'yield_rate_percent': 0.95
            },
            'tooling': {
                'custom_tooling_cost_usd': 0.0,
                'amortize': True
            },
            'engineering': {
                'review_fee_usd': 50.0
            },
            'qc': {
                'inspection_costs': {
                    'cmm': 50.0,
                    'material_cert': 25.0,
                    'dimensional': 30.0
                }
            },
            'packaging': {
                'standard_cost_unit': 2.0,
                'custom_cost_unit': 5.0,
                'export_cost_unit': 10.0
            },
            'logistics': {
                'base_fee_usd': 50.0,
                'cost_per_kg': 2.0
            },
            'risk_contingency': {
                'rate_percent': 0.05
            },
            'profit_margin': {
                'rate_percent': 0.25
            },
            'urgency_premium': {
                'rate_percent': 0.20
            },
            'terms': {
                'validity_days': 30,
                'payment_terms': 'Net 30'
            },
            'finishing': {},
            'estimated_lead_time_base_days': 14
        },
        'processes': ['milling_3_axis'],
        'materials_supported': [
            'Aluminum',
            'Aluminum 6061', 
            'Aluminum 7075',
            'Steel',
            'Stainless Steel 304',
            'Stainless Steel 316',
            'Titanium',
            'Brass',
            'Copper'
        ]
    }


import copy
from .views import IsManufacturerUser


def _deep_merge(target, source):
    """Recursively merge dict source into a copy of target without mutating inputs."""
    merged = copy.deepcopy(target) if isinstance(target, dict) else {}
    if not isinstance(source, dict):
        return merged
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _validate_pricing_factors(pricing_factors):
    """Validate numeric bounds on pricing factors to prevent zero/negative division errors."""
    if not isinstance(pricing_factors, dict):
        return

    def _check_positive(val, label):
        if val is None:
            return
        num = float(val)
        if num <= 0:
            raise ValueError(f"{label} must be greater than 0.")

    def _check_non_negative(val, label):
        if val is None:
            return
        num = float(val)
        if num < 0:
            raise ValueError(f"{label} must be non-negative.")

    mat_factors = pricing_factors.get('material_factors')
    if isinstance(mat_factors, dict):
        _check_positive(mat_factors.get('yield_rate_percent'), 'yield_rate_percent')
        _check_non_negative(mat_factors.get('scrap_rate_percent'), 'scrap_rate_percent')

    labor = pricing_factors.get('labor')
    if isinstance(labor, dict):
        _check_positive(labor.get('efficiency_factor'), 'efficiency_factor')
        _check_non_negative(labor.get('skilled_rate_hourly'), 'skilled_rate_hourly')

    machining = pricing_factors.get('machining')
    if isinstance(machining, dict):
        _check_positive(machining.get('material_removal_rate_cm3_min'), 'material_removal_rate_cm3_min')
        _check_non_negative(machining.get('machining_rate_usd_min'), 'machining_rate_usd_min')
        rates = machining.get('rates')
        if isinstance(rates, dict):
            for machine_name, rate_val in rates.items():
                _check_non_negative(rate_val, f'machining.rates.{machine_name}')

    mat_props = pricing_factors.get('material_properties')
    if isinstance(mat_props, dict):
        for mat_name, props in mat_props.items():
            if isinstance(props, dict):
                _check_positive(props.get('density_g_cm3'), f'material_properties.{mat_name}.density_g_cm3')
                _check_non_negative(props.get('cost_usd_kg'), f'material_properties.{mat_name}.cost_usd_kg')


class ManufacturerSettingsView(APIView):
    """
    GET: Retrieve manufacturer settings
    PUT: Update manufacturer settings
    """
    permission_classes = [IsAuthenticated, IsManufacturerUser]

    def get(self, request):
        """Get current manufacturer settings"""
        try:
            manufacturer = Manufacturer.objects.get(user=request.user)
            capabilities = manufacturer.capabilities or {}
            
            # If no settings exist, return defaults
            if not capabilities:
                capabilities = get_default_settings()
                
            return Response({
                'capabilities': capabilities,
                'company_name': manufacturer.user.company_name or '',
                'location': manufacturer.location or '',
                'about': manufacturer.about or ''
            }, status=status.HTTP_200_OK)
            
        except Manufacturer.DoesNotExist:
            return Response(
                {'error': 'Manufacturer profile not found'},
                status=status.HTTP_404_NOT_FOUND
            )

    def put(self, request):
        """Update manufacturer settings"""
        try:
            manufacturer = Manufacturer.objects.get(user=request.user)
            data = request.data
            
            # 1. Deep-merge capabilities (JSON field) without mutating request.data
            if 'capabilities' in data:
                if not isinstance(data['capabilities'], dict):
                    return Response(
                        {'error': 'capabilities must be an object'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                current_caps = manufacturer.capabilities or get_default_settings()
                new_caps = copy.deepcopy(data['capabilities'])

                if 'pricing_factors' in new_caps:
                    _validate_pricing_factors(new_caps['pricing_factors'])

                manufacturer.capabilities = _deep_merge(current_caps, new_caps)
            
            # 2. Update core Manufacturer fields
            if 'location' in data:
                manufacturer.location = data['location']
            if 'about' in data:
                manufacturer.about = data['about']
            
            # 3. Update related User fields (Company Name)
            user = manufacturer.user
            if 'company_name' in data:
                user.company_name = data['company_name']
                user.save(update_fields=['company_name', 'updated_at'])
            
            manufacturer.save()
            
            return Response({
                'message': 'Settings updated successfully',
                'capabilities': manufacturer.capabilities,
                'company_name': user.company_name,
                'location': manufacturer.location
            }, status=status.HTTP_200_OK)
            
        except Manufacturer.DoesNotExist:
            return Response(
                {'error': 'Manufacturer profile not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'error': f'Failed to update settings: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST
            )


class ManufacturerSettingsResetView(APIView):
    """POST: Reset settings to defaults"""
    permission_classes = [IsAuthenticated, IsManufacturerUser]

    def post(self, request):
        """Reset manufacturer settings to defaults"""
        try:
            manufacturer = Manufacturer.objects.get(user=request.user)
            manufacturer.capabilities = get_default_settings()
            manufacturer.save()
            
            return Response({
                'message': 'Settings reset to defaults successfully',
                'capabilities': manufacturer.capabilities
            }, status=status.HTTP_200_OK)
            
        except Manufacturer.DoesNotExist:
            return Response(
                {'error': 'Manufacturer profile not found'},
                status=status.HTTP_404_NOT_FOUND
            )
