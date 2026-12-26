import logging
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import List, Dict

from accounts.models import Manufacturer
from designs.models import Design

logger = logging.getLogger(__name__)

@dataclass
class PricingDetails:
    price_usd: Decimal = None
    estimated_lead_time_days: int = 14
    errors: List[str] = field(default_factory=list)
    calculation_details: Dict[str, str] = field(default_factory=dict)

from designs.fbm_manufacturing_intelligence import fbm_manufacturing_intelligence, ManufacturingProcess


def calculate_quote_price(design: Design, manufacturer: Manufacturer) -> PricingDetails:
    """
    Comprehensive 14-Point Pricing Engine
    Fully integrated with dynamic Manufacturer Settings and FBM Analysis.
    """
    details = PricingDetails()
    capabilities = manufacturer.capabilities or {}
    pf = capabilities.get('pricing_factors', {})
    geometric_data = design.geometric_data or {}

    # --- 1. Inputs & Validation ---
    volume_cm3 = geometric_data.get('volume_cm3')
    surface_area_cm2 = geometric_data.get('surface_area_cm2', 100.0)
    dfm_risks = geometric_data.get('dfm_risks', [])
    
    if not volume_cm3 or volume_cm3 <= 0:
        details.errors.append("Design volume is missing or invalid.")
        return details
    
    try:
        quantity = int(design.quantity)
        if quantity <= 0: raise ValueError()
        details.calculation_details['quantity'] = str(quantity)
    except (ValueError, TypeError):
        details.errors.append("Invalid quantity.")
        return details

    # --- 2. Material Validation & Costing ---
    design_material = design.material
    selected_materials = capabilities.get('selected_materials') or capabilities.get('materials_supported', [])
    material_properties = pf.get('material_properties', {})

    # Check if manufacturer supports this material
    supported = False
    matched_mat_key = None
    for m in selected_materials:
        if m and (design_material.lower() in m.lower() or m.lower() in design_material.lower()):
            supported = True
            matched_mat_key = m
            break
    
    if not supported or matched_mat_key not in material_properties:
        details.errors.append(f"Manufacturer does not support material: {design_material}")
        return details

    mat_props = material_properties[matched_mat_key]
    
    # Material Calculation
    stock_vol = Decimal(str(geometric_data.get('optimal_stock_volume_cm3', volume_cm3 * 1.5)))
    density = Decimal(str(mat_props.get('density_g_cm3', 2.7)))
    cost_per_kg = Decimal(str(mat_props.get('cost_usd_kg', 5.0)))
    
    mass_kg = (Decimal(str(stock_vol)) * density) / Decimal("1000")
    
    mat_factors = pf.get('material_factors', {})
    scrap = Decimal(str(mat_factors.get('scrap_rate_percent', 0.05)))
    yield_rate = Decimal(str(mat_factors.get('yield_rate_percent', 0.95)))
    if yield_rate <= 0:
        yield_rate = Decimal("0.95")
    
    gross_mass_kg = (mass_kg / yield_rate) * (1 + scrap)
    material_cost_unit = gross_mass_kg * cost_per_kg
    details.calculation_details['material_cost_per_unit'] = f"{material_cost_unit:.2f}"

    # --- 3. Machining & FBM Integration ---
    requirements = fbm_manufacturing_intelligence.determine_manufacturing_requirements(
        geometric_data, design_material, quantity
    )
    primary_process = requirements.get('primary_process')
    primary_process_str = primary_process.value if hasattr(primary_process, 'value') else str(primary_process)
    details.calculation_details['ai_process_selected'] = primary_process_str

    # Match Primary Process to Specific Machine Rate
    machining_cfg = pf.get('machining', {})
    machine_rates = machining_cfg.get('rates', {})
    default_min_rate = machining_cfg.get('machining_rate_usd_min')
    hourly_rate = Decimal(str(default_min_rate)) * Decimal("60") if default_min_rate is not None else Decimal("90.00")
    found_machine = "Standard CNC"

    def _normalize_label(text):
        return "".join(ch for ch in str(text).lower() if ch.isalnum())

    process_tokens = [tok for tok in primary_process_str.lower().replace('-', '_').split('_') if tok]
    norm_process = _normalize_label(primary_process_str)
    for m_name, m_rate in machine_rates.items():
        norm_name = _normalize_label(m_name)
        if norm_process and (norm_process in norm_name or norm_name in norm_process or (process_tokens and all(tok in norm_name for tok in process_tokens))):
            hourly_rate = Decimal(str(m_rate)) * Decimal("60")
            found_machine = m_name
            break
    
    details.calculation_details['machine_selected'] = found_machine
    details.calculation_details['applied_hourly_rate'] = f"${hourly_rate:.2f}/hr"

    # Process Flow Generation
    fbm_ops = geometric_data.get('fbm_operations') or geometric_data.get('operations', [])
    fbm_feats = geometric_data.get('fbm_features') or geometric_data.get('features', [])
    
    run_cost_per_unit = Decimal("0.0")
    total_estimated_min = Decimal("0.0")
    process_steps = []
    feature_sequences = {}

    if fbm_ops:
        total_machining_cost = Decimal("0.0")
        ops_by_feat = {}
        for op in fbm_ops:
            t_min = Decimal(str(op.get('estimated_time', 1.0)))
            total_estimated_min += t_min
            op_cost = (t_min / Decimal("60")) * hourly_rate
            
            op_label = str(op.get('operation_name') or op.get('name') or 'Step')
            f_type = str(op.get('feature_type') or op_label)
            raw_fid = op.get('feature_id')
            f_id = str(raw_fid) if raw_fid is not None else 'general'

            if 'Thread' in f_type or 'Tap' in f_type or 'Thread' in op_label:
                op_cost += Decimal("2.0")
            
            total_machining_cost += op_cost
            process_steps.append({
                'step': op_label,
                'tool': op.get('tool_type', 'Tool') + (f" Ø{op.get('tool_diameter')}mm" if op.get('tool_diameter') else ""),
                'time': f"{t_min:.1f} min",
                'cost': f"${op_cost:.2f}"
            })
            if f_id not in ops_by_feat: ops_by_feat[f_id] = []
            ops_by_feat[f_id].append(op_label)

        for fid, ops in ops_by_feat.items():
            if fid == 'general':
                feature_sequences["Setup & Parting"] = " -> ".join(ops)
                continue
            fname = "Feature"
            for f in fbm_feats:
                if str(f.get('feature_id')) == fid:
                    fname = f.get('feature_type', 'Feature')
                    break
            feature_sequences[f"{fname} #{fid}"] = " -> ".join(ops)

        run_cost_per_unit = total_machining_cost
        details.calculation_details['process_flow'] = json.dumps(process_steps)
        details.calculation_details['feature_sequences'] = json.dumps(feature_sequences)
    else:
        # Fallback to MRR
        mrr = Decimal(str(machining_cfg.get('material_removal_rate_cm3_min', 20.0)))
        if mrr <= 0:
            mrr = Decimal("20.0")
        removed_vol = max(Decimal("0.1"), stock_vol - Decimal(str(volume_cm3)))
        total_estimated_min = removed_vol / mrr
        run_cost_per_unit = (total_estimated_min / Decimal("60")) * hourly_rate

    # --- 4. Labor Costing ---
    labor_factors = pf.get('labor', {})
    skilled_rate = Decimal(str(labor_factors.get('skilled_rate_hourly', 35.0)))
    efficiency = Decimal(str(labor_factors.get('efficiency_factor', 0.85)))
    if efficiency <= 0:
        efficiency = Decimal("0.85")
    
    # Labor hours = (Machine Time * Ratio) + amortized Setup/Handling per unit
    labor_hours = ((total_estimated_min / Decimal("60")) * Decimal("0.5")) + (Decimal("0.5") / Decimal(quantity))
    effective_labor_hours = labor_hours / efficiency
    labor_cost_per_unit = effective_labor_hours * skilled_rate
    details.calculation_details['labor_cost_per_unit'] = f"{labor_cost_per_unit:.2f} ({effective_labor_hours:.2f} hrs)"

    # --- 5. Secondary Operations & Finishing ---
    finishing_prices = pf.get('finishing', {})
    total_finishing_cost = Decimal("0.0")
    fin_details = []
    
    selected_finishes = requirements.get('secondary_operations', [])
    for finish in selected_finishes:
        finish_key = finish.value if hasattr(finish, 'value') else str(finish)
        rate_card = finishing_prices.get(finish_key) or finishing_prices.get(finish)
        if rate_card:
            min_lot = Decimal(str(rate_card.get('min_lot_usd', 100.0)))
            sq_cm_rate = Decimal(str(rate_card.get('cost_sq_cm', 0.05)))
            
            area_cost = Decimal(str(surface_area_cm2)) * sq_cm_rate
            op_cost = (min_lot / Decimal(quantity)) + area_cost
            total_finishing_cost += op_cost
            fin_details.append(f"{finish}: ${op_cost:.2f}")
    
    details.calculation_details['finishing_cost_per_unit'] = f"{total_finishing_cost:.2f}"
    details.calculation_details['finishing_details'] = ", ".join(fin_details)

    # --- 6. Overheads, Margins & QC ---
    setup_fee = Decimal(str(pf.get('machining', {}).get('setup_fee_usd', 100.0)))
    setup_cost_unit = setup_fee / Decimal(quantity)
    
    # QC
    qc_factors = pf.get('qc', {})
    inspection_costs = qc_factors.get('inspection_costs', {})
    qc_cost_unit = sum(Decimal(str(inspection_costs.get(req, 0))) for req in getattr(design, 'inspection_requirements', []))
    # Add custom QC services
    custom_qc = qc_factors.get('custom_sections', {})
    qc_cost_unit += sum(Decimal(str(v)) for v in custom_qc.values())

    # Logistics & Packaging
    log_factors = pf.get('logistics', {})
    pkg_factors = pf.get('packaging', {})
    pkg_cost_unit = Decimal(str(pkg_factors.get('standard_cost_unit', 2.0)))
    pkg_cost_unit += sum(Decimal(str(v)) for v in pkg_factors.get('custom_sections', {}).values())
    
    logistics_cost_unit = (Decimal(str(log_factors.get('base_fee_usd', 0))) / Decimal(quantity)) + (mass_kg * Decimal(str(log_factors.get('cost_per_kg', 5.0))))

    # Total Direct Cost
    direct_cost = material_cost_unit + labor_cost_per_unit + run_cost_per_unit + setup_cost_unit + total_finishing_cost
    
    # Overhead
    overhead_factors = pf.get('overheads', {})
    overhead_rate = Decimal(str(overhead_factors.get('rate_percent', 0.20)))
    overhead_rate += sum(Decimal(str(v)) for v in overhead_factors.get('custom_sections', {}).values())
    overhead_cost_unit = direct_cost * overhead_rate

    # Subtotal
    subtotal = direct_cost + overhead_cost_unit + qc_cost_unit + pkg_cost_unit + logistics_cost_unit
    
    # Margin & Risk
    margin_rate = Decimal(str(pf.get('profit_margin', {}).get('rate_percent', 0.25)))
    profit_margin = subtotal * margin_rate
    
    risk_rate = Decimal(str(pf.get('risk_contingency', {}).get('rate_percent', 0.05))) + (Decimal("0.05") * len(dfm_risks))
    risk_cost = subtotal * risk_rate
    
    # Urgency
    urgency_prem = (subtotal * Decimal("0.20")) if getattr(design, 'urgency', 'standard') == 'urgent' else Decimal("0")

    # --- Final Price ---
    final_unit_price = subtotal + profit_margin + risk_cost + urgency_prem
    details.price_usd = (final_unit_price * Decimal(quantity)).quantize(Decimal("0.01"))
    
    # Terms
    terms_factors = pf.get('terms', {})
    validity = f"{terms_factors.get('validity_days', 30)} Days"
    payment = terms_factors.get('payment_terms', 'Standard')
    custom_terms = terms_factors.get('custom_sections', {})
    if custom_terms:
        payment += " (" + ", ".join(f"{k}: {v}" for k, v in custom_terms.items()) + ")"

    details.calculation_details.update({
        'final_price': f"{details.price_usd:.2f}",
        'unit_price': f"{final_unit_price:.2f}",
        'terms_validity': validity,
        'terms_payment': payment,
        'breakdown': f"Mat: {material_cost_unit:.2f}, Lab: {labor_cost_per_unit:.2f}, Mach: {run_cost_per_unit:.2f}, Setup: {setup_cost_unit:.2f}, Overhead: {overhead_cost_unit:.2f}, Pkg/Log: {(pkg_cost_unit+logistics_cost_unit):.2f}, Risk/Margin: {(risk_cost+profit_margin):.2f}, Urgency: {urgency_prem:.2f}"
    })

    details.estimated_lead_time_days = int(pf.get('estimated_lead_time_base_days', 7) // (2 if getattr(design, 'urgency', 'standard') == 'urgent' else 1))
    
    return details


# ==============================================================================
# Interactive What-If Quote Simulator (Read-Only, Zero DB Mutation)
# ==============================================================================

SIMULATOR_MATERIALS = [
    {"name": "Aluminum 6061", "density_g_cm3": 2.70, "cost_usd_kg": 7.50, "machinability_mult": 1.00},
    {"name": "Aluminum 7075", "density_g_cm3": 2.81, "cost_usd_kg": 13.50, "machinability_mult": 1.15},
    {"name": "Stainless Steel 304", "density_g_cm3": 7.93, "cost_usd_kg": 9.80, "machinability_mult": 1.65},
    {"name": "Stainless Steel 316", "density_g_cm3": 8.00, "cost_usd_kg": 12.20, "machinability_mult": 1.75},
    {"name": "Mild Steel 1018", "density_g_cm3": 7.87, "cost_usd_kg": 4.20, "machinability_mult": 1.35},
    {"name": "Titanium Ti-6Al-4V", "density_g_cm3": 4.43, "cost_usd_kg": 68.00, "machinability_mult": 2.40},
    {"name": "Brass C360", "density_g_cm3": 8.50, "cost_usd_kg": 14.00, "machinability_mult": 0.90},
    {"name": "Delrin (Acetal)", "density_g_cm3": 1.41, "cost_usd_kg": 11.00, "machinability_mult": 0.78},
    {"name": "ABS Plastic", "density_g_cm3": 1.04, "cost_usd_kg": 6.50, "machinability_mult": 0.72},
    {"name": "Nylon PA6", "density_g_cm3": 1.15, "cost_usd_kg": 9.50, "machinability_mult": 0.82},
]

SIMULATOR_TOLERANCES = [
    {"value": "±0.125 mm", "label": "Standard (±0.125 mm)", "mult": 1.00, "qc_usd": 0.0, "extra_days": 0},
    {"value": "±0.05 mm", "label": "Tight (±0.05 mm)", "mult": 1.15, "qc_usd": 12.0, "extra_days": 1},
    {"value": "±0.025 mm", "label": "Precision (±0.025 mm)", "mult": 1.35, "qc_usd": 28.0, "extra_days": 2},
    {"value": "±0.01 mm", "label": "Ultra (±0.01 mm)", "mult": 1.70, "qc_usd": 55.0, "extra_days": 4},
]

SIMULATOR_FINISHES = [
    {"value": "As Machined", "label": "As Machined (Ra 3.2 µm)", "min_lot_usd": 0.0, "cost_sq_cm": 0.0, "extra_days": 0},
    {"value": "Bead Blast", "label": "Bead Blast", "min_lot_usd": 35.0, "cost_sq_cm": 0.025, "extra_days": 1},
    {"value": "Anodize Type II", "label": "Anodize Type II (Clear/Color)", "min_lot_usd": 85.0, "cost_sq_cm": 0.045, "extra_days": 2},
    {"value": "Anodize Type III", "label": "Hard Anodize Type III", "min_lot_usd": 125.0, "cost_sq_cm": 0.075, "extra_days": 3},
    {"value": "Powder Coat", "label": "Powder Coat", "min_lot_usd": 95.0, "cost_sq_cm": 0.055, "extra_days": 3},
    {"value": "Passivation", "label": "Passivation (Stainless)", "min_lot_usd": 65.0, "cost_sq_cm": 0.02, "extra_days": 1},
    {"value": "Electropolish", "label": "Electropolish", "min_lot_usd": 110.0, "cost_sq_cm": 0.065, "extra_days": 2},
]

SIMULATOR_LEAD_TIMES = [
    {"value": "standard", "label": "Standard", "mult": 1.00, "day_factor": 1.00},
    {"value": "expedited", "label": "Expedited", "mult": 1.25, "day_factor": 0.65},
    {"value": "rush", "label": "Rush", "mult": 1.50, "day_factor": 0.40},
]


def _resolve_simulator_material(material_name: str, pf: Dict) -> Dict:
    name_l = str(material_name or 'Aluminum 6061').lower()
    mat_props = (pf or {}).get('material_properties', {}) or {}
    for catalog in SIMULATOR_MATERIALS:
        if catalog['name'].lower() in name_l or name_l in catalog['name'].lower():
            resolved = dict(catalog)
            for k, v in mat_props.items():
                if k and (k.lower() in name_l or name_l in k.lower()) and isinstance(v, dict):
                    if v.get('density_g_cm3'):
                        resolved['density_g_cm3'] = float(v['density_g_cm3'])
                    if v.get('cost_usd_kg'):
                        resolved['cost_usd_kg'] = float(v['cost_usd_kg'])
                    break
            return resolved
    # Fallback matching by broad alloy keyword
    for keyword, fallback_name in (
        ('titanium', 'Titanium Ti-6Al-4V'),
        ('7075', 'Aluminum 7075'),
        ('aluminum', 'Aluminum 6061'),
        ('aluminium', 'Aluminum 6061'),
        ('316', 'Stainless Steel 316'),
        ('stainless', 'Stainless Steel 304'),
        ('steel', 'Mild Steel 1018'),
        ('brass', 'Brass C360'),
        ('delrin', 'Delrin (Acetal)'),
        ('acetal', 'Delrin (Acetal)'),
        ('abs', 'ABS Plastic'),
        ('nylon', 'Nylon PA6'),
    ):
        if keyword in name_l:
            return next(dict(c) for c in SIMULATOR_MATERIALS if c['name'] == fallback_name)
    return {"name": material_name or "Aluminum 6061", "density_g_cm3": 2.70, "cost_usd_kg": 7.50, "machinability_mult": 1.00}


def _resolve_simulator_tolerance(tol_str: str) -> Dict:
    s = str(tol_str or '').strip().lower()
    if not s:
        return SIMULATOR_TOLERANCES[0]
    for item in SIMULATOR_TOLERANCES:
        if s == item['value'].lower() or s == item['label'].lower():
            return item
    band = fbm_manufacturing_intelligence._parse_tolerance_band_mm(s)
    if band <= 0.015:
        return SIMULATOR_TOLERANCES[3]
    if band <= 0.03:
        return SIMULATOR_TOLERANCES[2]
    if band <= 0.06:
        return SIMULATOR_TOLERANCES[1]
    return SIMULATOR_TOLERANCES[0]


def _resolve_simulator_finish(finish_str: str) -> Dict:
    s = str(finish_str or '').strip().lower()
    if not s or 'as machined' in s or 'none' in s:
        return SIMULATOR_FINISHES[0]
    for item in SIMULATOR_FINISHES:
        if s == item['value'].lower() or item['value'].lower() in s or s in item['label'].lower():
            return item
    return SIMULATOR_FINISHES[0]


def _resolve_simulator_lead_time(tier: str) -> Dict:
    t = str(tier or 'standard').strip().lower()
    for item in SIMULATOR_LEAD_TIMES:
        if item['value'] == t:
            return item
    return SIMULATOR_LEAD_TIMES[0]


def _compute_simulated_point(
    *,
    geom: Dict,
    pf: Dict,
    mat: Dict,
    tol: Dict,
    fin: Dict,
    lead: Dict,
    quantity: int,
    base_machinability_mult: float = 1.0,
) -> Dict:
    qty = max(1, int(quantity))
    volume_cm3 = float(geom.get('volume_cm3') or 1.0)
    surface_area_cm2 = float(geom.get('surface_area_cm2') or 100.0)
    stock_info = (geom.get('manufacturing_intelligence') or {}).get('stock_analysis') or {}
    stock_vol_cm3 = float(
        stock_info.get('stock_volume_cm3')
        or geom.get('optimal_stock_volume_cm3')
        or (volume_cm3 * 1.5)
    )
    if stock_vol_cm3 < volume_cm3:
        stock_vol_cm3 = volume_cm3 * 1.25

    mach_cfg = pf.get('machining', {}) or {}
    default_min_rate = mach_cfg.get('machining_rate_usd_min')
    hourly_rate = float(default_min_rate) * 60.0 if default_min_rate is not None else 95.0
    setup_fee = float(mach_cfg.get('setup_fee_usd', 100.0) or 100.0)

    labor_cfg = pf.get('labor', {}) or {}
    skilled_rate = float(labor_cfg.get('skilled_rate_hourly', 40.0) or 40.0)
    efficiency = float(labor_cfg.get('efficiency_factor', 0.85) or 0.85)
    if efficiency <= 0:
        efficiency = 0.85

    mat_factors = pf.get('material_factors', {}) or {}
    scrap = float(mat_factors.get('scrap_rate_percent', 0.05) or 0.05)
    yield_rate = float(mat_factors.get('yield_rate_percent', 0.95) or 0.95)
    if yield_rate <= 0:
        yield_rate = 0.95

    overhead_rate = float((pf.get('overheads') or {}).get('rate_percent', 0.20) or 0.20)
    margin_rate = float((pf.get('profit_margin') or {}).get('rate_percent', 0.25) or 0.25)
    dfm_risks = geom.get('dfm_risks') or geom.get('manufacturing_risks') or []
    risk_rate = float((pf.get('risk_contingency') or {}).get('rate_percent', 0.05) or 0.05) + 0.02 * min(len(dfm_risks), 5)

    # Material cost per unit
    mass_kg = (stock_vol_cm3 * mat['density_g_cm3']) / 1000.0
    gross_mass_kg = (mass_kg / yield_rate) * (1.0 + scrap)
    material_cost_unit = gross_mass_kg * mat['cost_usd_kg']

    # Machining cycle time per unit
    fbm_ops = geom.get('fbm_operations') or geom.get('operations') or []
    if fbm_ops:
        base_min = sum(float(op.get('estimated_time') or 1.0) for op in fbm_ops)
        thread_surcharge = sum(
            2.0 for op in fbm_ops
            if 'thread' in str(op.get('feature_type') or op.get('operation_name') or '').lower()
            or 'tap' in str(op.get('feature_type') or op.get('operation_name') or '').lower()
        )
        rel_mat_mult = mat['machinability_mult'] / max(float(base_machinability_mult or 1.0), 0.1)
    else:
        mrr = float(mach_cfg.get('material_removal_rate_cm3_min', 20.0) or 20.0)
        if mrr <= 0:
            mrr = 20.0
        base_min = max(0.5, (stock_vol_cm3 - volume_cm3) / mrr)
        thread_surcharge = 0.0
        rel_mat_mult = mat['machinability_mult']

    # Apply relative material machinability and tolerance speed penalty
    eff_min = base_min * rel_mat_mult * (1.0 + (tol['mult'] - 1.0) * 0.6)
    machining_cost_unit = (eff_min / 60.0) * hourly_rate + thread_surcharge

    # Setup amortized across quantity (extra setup multiplier for multi-setup parts)
    setup_plan = (geom.get('manufacturing_intelligence') or {}).get('setup_plan') or []
    num_setups = max(1, len(setup_plan) or int((geom.get('fbm_summary') or {}).get('number_of_setups') or 1))
    total_setup_fee = setup_fee * (1.0 + 0.35 * (num_setups - 1))
    setup_cost_unit = total_setup_fee / qty

    # Labor
    labor_hours = ((eff_min / 60.0) * 0.45) + ((0.5 * num_setups) / qty)
    labor_cost_unit = (labor_hours / efficiency) * skilled_rate

    # Finishing
    finishing_cost_unit = 0.0
    if fin['min_lot_usd'] > 0 or fin['cost_sq_cm'] > 0:
        finishing_cost_unit = (fin['min_lot_usd'] / qty) + (surface_area_cm2 * fin['cost_sq_cm'])

    # QC / Tolerance surcharge
    qc_cost_unit = (tol['qc_usd'] / max(1, min(qty, 5))) if tol['qc_usd'] > 0 else 0.0

    # Packaging & logistics
    pkg_cost_unit = float((pf.get('packaging') or {}).get('standard_cost_unit', 2.0) or 2.0)
    log_cfg = pf.get('logistics') or {}
    logistics_cost_unit = (float(log_cfg.get('base_fee_usd', 0.0) or 0.0) / qty) + mass_kg * float(log_cfg.get('cost_per_kg', 5.0) or 5.0)

    # Direct, Overhead, Margin, Risk & Lead-Time Tier
    direct_cost = material_cost_unit + machining_cost_unit + setup_cost_unit + labor_cost_unit + finishing_cost_unit
    overhead_cost_unit = direct_cost * overhead_rate
    subtotal = direct_cost + overhead_cost_unit + qc_cost_unit + pkg_cost_unit + logistics_cost_unit

    margin_risk_unit = subtotal * (margin_rate + risk_rate)
    before_urgency = subtotal + margin_risk_unit
    urgency_cost_unit = before_urgency * (lead['mult'] - 1.0)
    unit_price = max(0.01, before_urgency + urgency_cost_unit)
    total_price = round(unit_price * qty, 2)

    base_days = int(pf.get('estimated_lead_time_base_days', 7) or 7)
    raw_days = (base_days + tol['extra_days'] + fin['extra_days'] + max(0, num_setups - 1)) * lead['day_factor']
    # Larger runs add slight schedule buffer
    if qty >= 50:
        raw_days += 2
    elif qty >= 25:
        raw_days += 1
    est_days = max(2, int(round(raw_days)))

    return {
        "quantity": qty,
        "unit_price_usd": round(unit_price, 2),
        "total_price_usd": total_price,
        "estimated_lead_time_days": est_days,
        "breakdown_per_unit": {
            "material": round(material_cost_unit, 2),
            "machining": round(machining_cost_unit, 2),
            "setup": round(setup_cost_unit, 2),
            "labor": round(labor_cost_unit, 2),
            "finishing": round(finishing_cost_unit, 2),
            "qc_tolerance": round(qc_cost_unit, 2),
            "overhead_logistics": round(overhead_cost_unit + pkg_cost_unit + logistics_cost_unit, 2),
            "margin_risk": round(margin_risk_unit, 2),
            "urgency": round(urgency_cost_unit, 2),
        },
        "breakdown_total": {
            "material": round(material_cost_unit * qty, 2),
            "machining": round(machining_cost_unit * qty, 2),
            "setup": round(setup_cost_unit * qty, 2),
            "labor": round(labor_cost_unit * qty, 2),
            "finishing": round(finishing_cost_unit * qty, 2),
            "qc_tolerance": round(qc_cost_unit * qty, 2),
            "overhead_logistics": round((overhead_cost_unit + pkg_cost_unit + logistics_cost_unit) * qty, 2),
            "margin_risk": round(margin_risk_unit * qty, 2),
            "urgency": round(urgency_cost_unit * qty, 2),
        },
    }


def simulate_quote_what_if(
    design: Design,
    manufacturer: Manufacturer = None,
    *,
    material: str = None,
    quantity: int = None,
    tolerances: str = None,
    surface_finish: str = None,
    lead_time_tier: str = 'standard',
    baseline_quote_usd: float = None,
) -> Dict:
    """
    Read-only interactive What-If quote simulator for Smart View.
    Never mutates Design or Quote rows.
    """
    geom = design.geometric_data or {}
    mfg_profile = manufacturer
    if mfg_profile is not None and not hasattr(mfg_profile, 'capabilities'):
        mfg_profile = getattr(mfg_profile, 'manufacturer_profile', None)
    caps = (getattr(mfg_profile, 'capabilities', None) or {}) if mfg_profile is not None else {}
    pf = caps.get('pricing_factors', {}) or {}
    mfg_name = (
        getattr(mfg_profile, 'company_name', None)
        or (getattr(getattr(mfg_profile, 'user', None), 'email', None))
        or getattr(manufacturer, 'email', None)
        or "Standard CNC Shop Estimate"
    )

    eff_material = material or getattr(design, 'material', None) or "Aluminum 6061"
    eff_qty = max(1, int(quantity if quantity is not None else (getattr(design, 'quantity', 1) or 1)))
    eff_tol = tolerances if tolerances is not None else (getattr(design, 'tolerances', None) or "±0.125 mm")
    eff_finish = surface_finish if surface_finish is not None else (getattr(design, 'surface_finish', None) or "As Machined")
    eff_lead = str(lead_time_tier or 'standard').lower()

    design_mat = _resolve_simulator_material(getattr(design, 'material', None) or "Aluminum 6061", pf)
    mat = _resolve_simulator_material(eff_material, pf)
    tol = _resolve_simulator_tolerance(eff_tol)
    fin = _resolve_simulator_finish(eff_finish)
    lead = _resolve_simulator_lead_time(eff_lead)

    current = _compute_simulated_point(
        geom=geom, pf=pf, mat=mat, tol=tol, fin=fin, lead=lead, quantity=eff_qty,
        base_machinability_mult=design_mat['machinability_mult'],
    )

    # Quantity price-break curve
    break_qtys = sorted({1, 5, 10, 25, 50, 100, eff_qty})
    single_unit_price = _compute_simulated_point(
        geom=geom, pf=pf, mat=mat, tol=tol, fin=fin, lead=lead, quantity=1,
        base_machinability_mult=design_mat['machinability_mult'],
    )["unit_price_usd"]
    quantity_breaks = []
    for bq in break_qtys:
        pt = _compute_simulated_point(
            geom=geom, pf=pf, mat=mat, tol=tol, fin=fin, lead=lead, quantity=bq,
            base_machinability_mult=design_mat['machinability_mult'],
        )
        savings_pct = round(max(0.0, (1.0 - (pt["unit_price_usd"] / single_unit_price)) * 100.0), 1) if single_unit_price > 0 else 0.0
        quantity_breaks.append({
            "quantity": bq,
            "unit_price_usd": pt["unit_price_usd"],
            "total_price_usd": pt["total_price_usd"],
            "estimated_lead_time_days": pt["estimated_lead_time_days"],
            "savings_percent": savings_pct,
        })

    delta_usd = None
    delta_percent = None
    baseline_val = None
    if baseline_quote_usd is not None:
        try:
            baseline_val = round(float(baseline_quote_usd), 2)
            if baseline_val > 0:
                delta_usd = round(current["total_price_usd"] - baseline_val, 2)
                delta_percent = round((delta_usd / baseline_val) * 100.0, 1)
        except (TypeError, ValueError):
            baseline_val = None

    return {
        "inputs": {
            "material": mat["name"],
            "quantity": eff_qty,
            "tolerances": tol["value"],
            "surface_finish": fin["value"],
            "lead_time_tier": lead["value"],
        },
        "manufacturer_name": mfg_name,
        "unit_price_usd": current["unit_price_usd"],
        "total_price_usd": current["total_price_usd"],
        "estimated_lead_time_days": current["estimated_lead_time_days"],
        "baseline_quote_usd": baseline_val,
        "delta_usd": delta_usd,
        "delta_percent": delta_percent,
        "breakdown_per_unit": current["breakdown_per_unit"],
        "breakdown_total": current["breakdown_total"],
        "quantity_breaks": quantity_breaks,
        "available_materials": [m["name"] for m in SIMULATOR_MATERIALS],
        "available_tolerances": [{"value": t["value"], "label": t["label"]} for t in SIMULATOR_TOLERANCES],
        "available_finishes": [{"value": f["value"], "label": f["label"]} for f in SIMULATOR_FINISHES],
        "available_lead_times": [{"value": lt["value"], "label": lt["label"]} for lt in SIMULATOR_LEAD_TIMES],
    }

