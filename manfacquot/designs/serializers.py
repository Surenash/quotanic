import os
import boto3
from django.conf import settings
from django.db import transaction
from rest_framework import serializers
from .models import Design, DesignStatus
from accounts.models import UserRole # To validate user role if needed

_s3_client = None


def _get_s3_client():
    """Return a cached module-level boto3 S3 client."""
    global _s3_client
    if _s3_client is None:
        s3_endpoint = settings.AWS_S3_ENDPOINT_URL or f"https://s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com"
        _s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME,
            endpoint_url=s3_endpoint,
            config=boto3.session.Config(
                signature_version=settings.AWS_S3_SIGNATURE_VERSION,
                s3={'addressing_style': 'virtual'},
            ),
        )
    return _s3_client


def _validate_s3_file_key(value, context):
    if not value or len(value.strip()) == 0:
        raise serializers.ValidationError("s3_file_key cannot be empty.")
    if '\x00' in value or '\\' in value or value.startswith('/') or '..' in value.split('/'):
        raise serializers.ValidationError("Invalid s3_file_key path.")
    request = context.get('request') if context else None
    user = getattr(request, 'user', None)
    if user and user.is_authenticated and not user.is_staff:
        prefix = settings.AWS_S3_DESIGNS_UPLOAD_PREFIX.strip('/')
        expected_prefix = f"{prefix}/{user.id}/"
        if not value.startswith(expected_prefix):
            raise serializers.ValidationError("s3_file_key does not match expected user path.")
    return value


class DesignSerializer(serializers.ModelSerializer):
    # customer = serializers.PrimaryKeyRelatedField(read_only=True) # Or SlugRelatedField for username
    customer_email = serializers.EmailField(source='customer.email', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    view_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    feature_map_url = serializers.SerializerMethodField()

    class Meta:
        model = Design
        fields = [
            'id',
            'customer',
            'customer_email', # Read-only display
            'design_name',
            's3_file_key',
            'material',
            'quantity',
            'manufacturing_process',
            'surface_finish',
            'tolerances',
            'post_processing',
            'additional_instructions',
            'required_certifications',
            'shipping_destination',
            'target_price',
            'supporting_files',
            'urgency',
            'packaging_requirements',
            'inspection_requirements',
            'requires_engineering_review',
            'is_internal',
            'status',
            'status_display', # Read-only display
            'view_url',
            'thumbnail_url',
            'feature_map_url',
            'geometric_data', # Typically read-only, populated by backend analysis
            'created_at',
            'updated_at'
        ]
        read_only_fields = [
            'id', 'customer', 'customer_email', 's3_file_key', 'status', 'is_internal',
            'status_display', 'view_url', 'thumbnail_url', 'feature_map_url',
            'geometric_data', 'created_at', 'updated_at'
        ]

    def get_thumbnail_url(self, obj):
        """
        Returns the URL for the static 2D thumbnail (PNG).
        """
        if not obj.geometric_data:
            return None
            
        target_key = obj.geometric_data.get('thumbnail_key')
        if not target_key:
            return None

        if settings.USE_LOCAL_STORAGE:
            return f"{settings.MEDIA_URL}{target_key}"
        else:
            try:
                url = _get_s3_client().generate_presigned_url(
                    ClientMethod='get_object',
                    Params={'Bucket': settings.AWS_STORAGE_BUCKET_NAME, 'Key': target_key},
                    ExpiresIn=3600
                )
                return url
            except Exception:
                return None

    def get_feature_map_url(self, obj):
        """
        Returns the URL for the JSON feature-to-triangle mesh map sidecar.
        """
        if not obj.geometric_data:
            return None

        target_key = obj.geometric_data.get('feature_mesh_key')
        if not target_key:
            return None

        if settings.USE_LOCAL_STORAGE:
            return f"{settings.MEDIA_URL}{target_key}"
        try:
            return _get_s3_client().generate_presigned_url(
                ClientMethod='get_object',
                Params={'Bucket': settings.AWS_STORAGE_BUCKET_NAME, 'Key': target_key},
                ExpiresIn=3600,
            )
        except Exception:
            return None

    def get_view_url(self, obj):
        """
        Returns the URL for the 3D viewer.
        Supports STL/OBJ directly. For STEP/IGES, returns the converted file if available.
        """
        file_key = obj.s3_file_key
        if not file_key:
            return None
            
        file_ext = os.path.splitext(file_key)[1].lower()
        target_key = None
        
        # Priority 1: Converted file for ALL types (if available)
        if obj.geometric_data:
            target_key = obj.geometric_data.get('view_file_key') or obj.geometric_data.get('glb_file_key')
            
        # Priority 2: Original file if it's a browser-supported format (STL/OBJ)
        if not target_key and file_ext in ['.stl', '.obj']:
            target_key = file_key

        # If it's a STEP/IGES and we don't have a conversion, we can't show it yet
        if not target_key:
            return None

        if settings.USE_LOCAL_STORAGE:
            return f"{settings.MEDIA_URL}{target_key}"
        else:
            try:
                url = _get_s3_client().generate_presigned_url(
                    ClientMethod='get_object',
                    Params={
                        'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                        'Key': target_key
                    },
                    ExpiresIn=3600
                )
                return url
            except Exception as e:
                print(f"Error generating presigned URL: {e}")
                return None

    def validate_customer(self, value):
        """
        Ensure the customer has the 'customer' role.
        This validation is good if 'customer' field is part of request data.
        If set from request.user, this specific validation might be redundant here
        but good for direct serializer usage.
        """
        if value.role != UserRole.CUSTOMER:
            raise serializers.ValidationError("Only users with the 'customer' role can own designs.")
        return value

    def validate_s3_file_key(self, value):
        return _validate_s3_file_key(value, self.context)

    def create(self, validated_data):
        """
        Override create to set customer from the request context if not provided,
        and to ensure status is 'pending_analysis' on creation.
        """
        # Set customer from the currently authenticated user making the request
        # This assumes 'request' is in the serializer context
        if 'request' in self.context and not validated_data.get('customer'):
            validated_data['customer'] = self.context['request'].user

        # Ensure the user being associated is indeed a customer
        # (even if set from context, double check role)
        user = validated_data.get('customer')
        if user and user.role != UserRole.CUSTOMER:
             raise serializers.ValidationError({
                 "customer": "Designs can only be associated with users having the 'customer' role."
             })

        # Set initial status
        validated_data['status'] = DesignStatus.PENDING_ANALYSIS

        # Geometric data should not be settable at creation via this serializer by client
        validated_data.pop('geometric_data', None)

        return super().create(validated_data)

class DesignCreateSerializer(serializers.ModelSerializer):
    """
    Serializer specifically for creating a new Design record after file upload.
    The client provides s3Key, designName, material, quantity.
    Customer is set from the authenticated user.
    Status defaults to 'pending_analysis'.
    """
    class Meta:
        model = Design
        fields = [
            'id', # Add id to be included in the response after creation
            'design_name',
            's3_file_key',
            'material',
            'quantity',
            'is_internal',    # Added field
        ]
        read_only_fields = ['id'] # id is read-only, generated by the backend
        # s3_file_key is provided by the client after successful S3 upload.

    def validate_s3_file_key(self, value):
        return _validate_s3_file_key(value, self.context)

    def create(self, validated_data):
        user = self.context['request'].user
        is_internal = validated_data.get('is_internal', False)
        
        # Validation logic: 
        # 1. Customers can create both external and internal designs.
        # 2. Manufacturers can ONLY create internal designs.
        if user.role != UserRole.CUSTOMER and not is_internal:
            raise serializers.ValidationError("Only customers can create external designs. Use 'is_internal=True' for manufacturer uploads.")
        
        if user.role == UserRole.MANUFACTURER and not is_internal:
            raise serializers.ValidationError("Manufacturers can only upload internal designs.")

        design = Design.objects.create(
            customer=user,
            status=DesignStatus.PENDING_ANALYSIS, # Default status
            **validated_data
        )

        # Trigger Celery task for CAD analysis after DB transaction commits
        from .tasks import analyze_cad_file # Import task here to avoid circular dependency issues at module level
        design_id_str = str(design.id)
        transaction.on_commit(lambda: analyze_cad_file.delay(design_id_str))

        return design


# ===================================================================
# FBM-Specific Serializers
# ===================================================================

class FBMFeatureSerializer(serializers.Serializer):
    """Serializer for FBM detected features"""
    feature_id = serializers.IntegerField()
    feature_type = serializers.CharField()
    diameter = serializers.FloatField(allow_null=True, required=False)
    depth = serializers.FloatField(allow_null=True, required=False)
    width = serializers.FloatField(allow_null=True, required=False)
    length = serializers.FloatField(allow_null=True, required=False)
    area = serializers.FloatField(allow_null=True, required=False)
    volume = serializers.FloatField(allow_null=True, required=False)
    orientation = serializers.JSONField(allow_null=True, required=False)
    accessibility = serializers.CharField(allow_null=True, required=False)
    surface_finish_required = serializers.CharField(allow_null=True, required=False)
    tolerance = serializers.CharField(allow_null=True, required=False)
    confidence_score = serializers.FloatField(required=False)
    complexity_rating = serializers.IntegerField(required=False)
    manufacturing_notes = serializers.ListField(child=serializers.CharField(), required=False)
    alternative_strategies = serializers.ListField(child=serializers.CharField(), required=False)
    risk_factors = serializers.ListField(child=serializers.CharField(), required=False)
    pattern_id = serializers.IntegerField(allow_null=True, required=False)
    # Thread-specific
    thread_pitch = serializers.FloatField(required=False)
    thread_type = serializers.CharField(required=False)
    # Counterbore/countersink
    shoulder_diameter = serializers.FloatField(required=False)
    shoulder_depth = serializers.FloatField(required=False)
    sink_angle = serializers.FloatField(required=False)
    # Boss/protrusion
    height = serializers.FloatField(required=False)
    # Optional fillet/groove radius and slot dimensions
    radius = serializers.FloatField(allow_null=True, required=False)
    slot_width = serializers.FloatField(allow_null=True, required=False)
    slot_depth = serializers.FloatField(allow_null=True, required=False)
    head_width = serializers.FloatField(allow_null=True, required=False)


class FBMOperationSerializer(serializers.Serializer):
    """Serializer for FBM machining operations"""
    operation_id = serializers.IntegerField()
    operation_name = serializers.CharField()
    feature_id = serializers.IntegerField(required=False, allow_null=True)
    feature_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    feature_type = serializers.CharField(required=False, allow_null=True)
    strategy = serializers.CharField()
    tool_type = serializers.CharField()
    tool_diameter = serializers.FloatField()
    cutting_speed = serializers.FloatField()
    feed_rate = serializers.FloatField()
    spindle_speed = serializers.IntegerField()
    depth_of_cut = serializers.FloatField()
    stepover = serializers.FloatField()
    number_of_passes = serializers.IntegerField()
    estimated_time = serializers.FloatField()  # in minutes
    setup_required = serializers.IntegerField()
    priority = serializers.IntegerField()
    coolant = serializers.CharField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class FBMPatternSerializer(serializers.Serializer):
    """Serializer for FBM recognized patterns"""
    pattern_type = serializers.CharField()
    feature_ids = serializers.ListField(child=serializers.IntegerField())
    pattern_count = serializers.IntegerField()
    spacing = serializers.FloatField(allow_null=True, required=False)
    confidence = serializers.FloatField()
    center = serializers.ListField(child=serializers.FloatField(), required=False, allow_null=True)
    direction = serializers.ListField(child=serializers.FloatField(), required=False)
    radius = serializers.FloatField(required=False)
    angle_step = serializers.FloatField(required=False)


class FBMAnalysisSerializer(serializers.Serializer):
    """Serializer for complete FBM analysis data"""
    # Basic geometric data
    volume_cm3 = serializers.FloatField()
    bbox_mm = serializers.ListField(child=serializers.FloatField())
    surface_area_cm2 = serializers.FloatField()
    complexity_score = serializers.FloatField()
    analysis_engine = serializers.CharField()
    
    # FBM-specific data
    fbm_features = FBMFeatureSerializer(many=True, required=False)
    fbm_operations = FBMOperationSerializer(many=True, required=False)
    fbm_patterns = FBMPatternSerializer(many=True, required=False)
    fbm_geometry_analysis = serializers.DictField(required=False)
    
    # Manufacturing intelligence
    feature_types_detected = serializers.ListField(child=serializers.CharField(), required=False)
    has_advanced_features = serializers.BooleanField(required=False)
    manufacturing_risks = serializers.ListField(child=serializers.CharField(), required=False)
    manufacturing_intelligence = serializers.DictField(required=False)
    
    # Summary
    fbm_summary = serializers.DictField(required=False)
    machinability_assessment = serializers.DictField(required=False)
    optimization_opportunities = serializers.ListField(child=serializers.DictField(), required=False)
