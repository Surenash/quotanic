export type FeatureCategoryId =
  | 'holes'
  | 'pockets'
  | 'slots'
  | 'bosses'
  | 'fillets'
  | 'surfaces';

export interface FeatureCategoryMeta {
  id: FeatureCategoryId;
  label: string;
  shortLabel: string;
  color: string;
  description: string;
}

export interface FBMFeature {
  feature_id: number;
  feature_type: string;
  diameter?: number | null;
  depth?: number | null;
  width?: number | null;
  length?: number | null;
  area?: number | null;
  volume?: number | null;
  height?: number | null;
  shoulder_diameter?: number | null;
  shoulder_depth?: number | null;
  sink_angle?: number | null;
  thread_pitch?: number | null;
  thread_type?: string | null;
  orientation?: string | { x: number; y: number; z: number } | null;
  accessibility?: string | null;
  surface_finish_required?: string | null;
  tolerance?: string | null;
  confidence_score?: number | null;
  complexity_rating?: number | null;
  manufacturing_notes?: string[] | null;
  alternative_strategies?: string[] | null;
  risk_factors?: string[] | null;
  pattern_id?: number | null;
  radius?: number | null;
  slot_width?: number | null;
  slot_depth?: number | null;
  head_width?: number | null;
}

export interface FBMOperation {
  operation_id: number;
  operation_name: string;
  feature_id?: number | null;
  feature_ids?: number[];
  feature_type?: string | null;
  strategy?: string | null;
  tool_type?: string | null;
  tool_diameter?: number | null;
  cutting_speed?: number | null;
  feed_rate?: number | null;
  spindle_speed?: number | null;
  depth_of_cut?: number | null;
  stepover?: number | null;
  number_of_passes?: number | null;
  estimated_time?: number | null;
  setup_required?: number | null;
  priority?: number | null;
  coolant?: string | null;
  notes?: string | null;
}

export interface FBMPattern {
  pattern_type: string;
  feature_ids: number[];
  pattern_count: number;
  spacing?: number | null;
  confidence?: number | null;
  center?: number[] | null;
}

export interface FeatureDifficultyDetail {
  score: number;
  level: string;
  factors: string[];
}

export interface DFMWarning {
  id: string;
  code?: string;
  severity: 'high' | 'medium' | 'low' | string;
  category?: string;
  title: string;
  metric_label?: string | null;
  description: string;
  recommendation?: string;
  feature_ids: number[];
}

export interface SetupPlanItem {
  setup_id: string;
  setup_number: number;
  name: string;
  axis_label: string;
  direction: number[];
  feature_ids: number[];
  feature_count: number;
  operation_count: number;
  estimated_time_minutes: number;
  cut_volume_cm3: number;
}

export interface StockAnalysis {
  stock_type: string;
  stock_axis?: 'X' | 'Y' | 'Z' | null;
  stock_allowance_mm: number;
  part_bbox_mm: [number, number, number];
  stock_bbox_mm: [number, number, number];
  stock_diameter_mm?: number | null;
  stock_length_mm?: number | null;
  part_volume_cm3: number;
  stock_volume_cm3: number;
  total_cut_volume_cm3: number;
  surface_area_cm2: number;
  buy_to_fly_ratio: number;
  density_g_cm3: number;
  estimated_part_weight_g: number;
  estimated_stock_weight_g: number;
}

export interface QuoteSimulationRequest {
  material?: string;
  quantity?: number;
  tolerances?: string;
  surface_finish?: string;
  lead_time_tier?: 'standard' | 'expedited' | 'rush';
  manufacturer_id?: string | number;
}

export interface QuoteSimulationResponse {
  inputs: {
    material: string;
    quantity: number;
    tolerances: string;
    surface_finish: string;
    lead_time_tier: 'standard' | 'expedited' | 'rush';
  };
  manufacturer_name: string;
  unit_price_usd: number;
  total_price_usd: number;
  estimated_lead_time_days: number;
  baseline_quote_usd: number | null;
  delta_usd: number | null;
  delta_percent: number | null;
  breakdown_per_unit: Record<string, number>;
  breakdown_total: Record<string, number>;
  quantity_breaks: Array<{
    quantity: number;
    unit_price_usd: number;
    total_price_usd: number;
    estimated_lead_time_days: number;
    savings_percent: number;
  }>;
  available_materials: string[];
  available_tolerances: Array<{ value: string; label: string }>;
  available_finishes: Array<{ value: string; label: string }>;
  available_lead_times: Array<{ value: string; label: string }>;
}

export interface CriticalDimension {
  feature_id: number;
  feature_type: string;
  dimension_type: string;
  nominal_mm: number;
  tolerance_label: string;
  plus_tol_mm: number;
  minus_tol_mm: number;
  tolerance_type: string;
  inspection_method: string;
  surface_finish?: string;
}

export interface ManufacturingIntelligence {
  available?: boolean;
  difficulty_score?: number;
  setup_plan?: SetupPlanItem[];
  stock_analysis?: StockAnalysis;
  manufacturing_process_recommendation?: {
    primary_process?: string | null;
    alternative_processes?: string[];
    secondary_operations?: string[];
    machines_required?: string[];
    constraints?: string[];
    reasoning?: string[];
  };
  tool_analysis?: {
    required_tools?: Array<{
      tool_type: string;
      diameter_mm: number;
      operation_count: number;
      total_time_minutes: number;
      max_spindle_speed: number;
      max_feed_rate: number;
      feature_ids: number[];
      is_specialty?: boolean;
      specialty_reason?: string;
      estimated_tool_cost: number;
      catalog_match?: string | null;
    }>;
    total_tool_cost_estimate?: number;
    specialty_tools_needed?: string[];
    tool_change_count?: number;
    unique_tool_count?: number;
    recommendations?: string[];
  };
  material_analysis?: {
    material?: string;
    category?: string;
    density_g_cm3?: number | null;
    hardness?: string | null;
    tensile_strength_mpa?: number | null;
    machinability_rating?: number | null;
    chip_formation?: string | null;
    thermal_conductivity?: number | null;
    heat_affected?: boolean;
    recommended_coolant?: string | null;
    cutting_speed_m_min?: number | null;
    estimated_part_weight_g?: number | null;
    estimated_stock_cost_usd?: number | null;
    surface_finish_strategy?: string | null;
    notes?: string[];
  };
  manufacturing_difficulty?: {
    overall_score?: number;
    difficulty_score?: number;
    difficulty_rating?: string;
    average_feature_score?: number;
    peak_feature_score?: number;
    difficult_feature_count?: number;
    accessibility_score?: number;
    has_undercuts?: boolean;
    has_thin_walls?: boolean;
    min_wall_thickness?: number;
    drivers?: DFMWarning[];
    dfm_warnings?: DFMWarning[];
    per_feature_difficulty?: Record<string, FeatureDifficultyDetail>;
  };
  quality_planning?: {
    part_tolerance_spec?: string;
    baseline_tolerance_mm?: number;
    critical_dimensions?: CriticalDimension[];
    recommended_inspection_methods?: Array<{ method: string; count: number }>;
    estimated_inspection_time_minutes?: number;
    first_article_required?: boolean;
    gd_and_t_callouts?: Array<{ feature_id?: number; symbol: string; callout: string; applies_to: string }>;
  };
  optimization_suggestions?: {
    suggestions?: Array<{
      title: string;
      category: string;
      impact: string;
      estimated_time_savings_percent: number;
      description: string;
      feature_ids?: number[];
    }>;
    estimated_total_time_savings_percent?: number;
    pattern_savings_count?: number;
    tool_consolidation_count?: number;
  };
  cost_opportunities?: Array<{
    title: string;
    category: string;
    estimated_savings_percent: number;
    description: string;
  }>;
  advanced_insights?: {
    feature_breakdown?: {
      total_features: number;
      by_category?: Record<string, number>;
      by_type?: Record<string, number>;
    };
    time_by_strategy?: Record<string, number>;
    setup_summary?: Array<{
      setup: number;
      operation_count: number;
      estimated_time_minutes: number;
    }>;
    multi_axis_required?: boolean;
    orientations_detected?: string[];
  };
}

export interface SmartViewDesign {
  id: string;
  design_name: string;
  s3_file_key?: string;
  material?: string;
  quantity?: number | string;
  manufacturing_process?: string;
  surface_finish?: string;
  tolerances?: string;
  post_processing?: string[];
  inspection_requirements?: string | string[];
  additional_instructions?: string;
  supporting_files?: string[];
  status?: string;
  status_display?: string;
  is_internal?: boolean;
  view_url?: string | null;
  thumbnail_url?: string | null;
  feature_map_url?: string | null;
  geometric_data?: any;
  created_at?: string;
}

export interface ParsedQuoteBreakdown {
  matchScore?: string | null;
  recommendedProcess?: string | null;
  material?: string | null;
  labor?: string | null;
  machining?: string | null;
  setup?: string | null;
  finishing?: string | null;
  overhead?: string | null;
  packaging?: string | null;
  margin?: string | null;
  urgency?: string | null;
  machineSelected?: string | null;
  hourlyRate?: string | null;
  unitPrice?: string | null;
  finalPrice?: string | null;
  termsValidity?: string | null;
  termsPayment?: string | null;
  raw?: Record<string, any>;
}

export type ActiveSelection =
  | { kind: 'feature'; featureId: number }
  | { kind: 'category'; categoryId: FeatureCategoryId; featureIds: number[] }
  | { kind: 'operation'; operationId: number; featureIds: number[] }
  | { kind: 'pattern'; patternId: number; featureIds: number[] }
  | { kind: 'setup'; setup: SetupPlanItem; featureIds: number[] }
  | { kind: 'warning'; warningId: string; title: string; featureIds: number[] }
  | null;
