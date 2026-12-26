import { CameraFocusTarget, FeatureMeshMap } from '../../types/types';
import {
  FBMFeature,
  FBMOperation,
  FeatureCategoryId,
  FeatureCategoryMeta,
  ParsedQuoteBreakdown,
} from './types';

export const FEATURE_CATEGORIES: FeatureCategoryMeta[] = [
  {
    id: 'holes',
    label: 'Holes & Bores',
    shortLabel: 'Holes',
    color: '#06b6d4',
    description: 'Through, blind, counterbore, countersink, and threaded holes',
  },
  {
    id: 'pockets',
    label: 'Pockets & Cavities',
    shortLabel: 'Pockets',
    color: '#a855f7',
    description: 'Circular, rectangular, multi-level, and contoured pockets',
  },
  {
    id: 'slots',
    label: 'Slots & Grooves',
    shortLabel: 'Slots',
    color: '#f97316',
    description: 'Slots, open flats, T-slots, keyways, dovetails, and O-ring grooves',
  },
  {
    id: 'bosses',
    label: 'Bosses & Turned',
    shortLabel: 'Bosses',
    color: '#10b981',
    description: 'Turned cylindrical diameters, circular/rectangular bosses, ribs, and studs',
  },
  {
    id: 'fillets',
    label: 'Fillets & Chamfers',
    shortLabel: 'Fillets',
    color: '#ec4899',
    description: 'Edge radii, blends, chamfers, and corner transitions',
  },
  {
    id: 'surfaces',
    label: 'Surfaces & Planar',
    shortLabel: 'Surfaces',
    color: '#6366f1',
    description: 'Large planar datum faces and 3D contoured freeform surfaces',
  },
];

export const CATEGORY_MAP: Record<FeatureCategoryId, FeatureCategoryMeta> =
  FEATURE_CATEGORIES.reduce((acc, c) => {
    acc[c.id] = c;
    return acc;
  }, {} as Record<FeatureCategoryId, FeatureCategoryMeta>);

export const classifyFeatureCategory = (featureType?: string | null): FeatureCategoryId => {
  const ft = String(featureType || '').toLowerCase();
  if (
    ft.includes('hole') ||
    ft.includes('bore') ||
    ft.includes('countersink') ||
    ft.includes('counterbore') ||
    ft.includes('thread') ||
    ft.includes('drill')
  ) {
    return 'holes';
  }
  if (
    ft.includes('t-slot') ||
    ft.includes('slot') ||
    ft.includes('groove') ||
    ft.includes('keyway') ||
    ft.includes('open flat') ||
    ft.includes('flat') ||
    ft.includes('dovetail') ||
    ft.includes('o-ring')
  ) {
    return 'slots';
  }
  if (ft.includes('pocket')) {
    return 'pockets';
  }
  if (
    ft.includes('boss') ||
    ft.includes('turn') ||
    ft.includes('stud') ||
    ft.includes('rib') ||
    ft.includes('shaft')
  ) {
    return 'bosses';
  }
  if (
    ft.includes('fillet') ||
    ft.includes('chamfer') ||
    ft.includes('blend') ||
    ft.includes('edge')
  ) {
    return 'fillets';
  }
  return 'surfaces';
};

export const formatOrientation = (
  orientation?: string | { x: number; y: number; z: number } | null
): string => {
  if (!orientation) return 'Top (+Z)';
  if (typeof orientation === 'string') {
    const trimmed = orientation.trim();
    if (!trimmed) return 'Top (+Z)';
    if (trimmed.startsWith('{')) {
      try {
        const parsed = JSON.parse(trimmed.replace(/'/g, '"'));
        return formatOrientation(parsed);
      } catch {
        return trimmed;
      }
    }
    return trimmed;
  }
  const x = Number(orientation.x || 0);
  const y = Number(orientation.y || 0);
  const z = Number(orientation.z || 0);
  const ax = Math.abs(x);
  const ay = Math.abs(y);
  const az = Math.abs(z);
  if (az > 0.9) return z >= 0 ? 'Top (+Z)' : 'Bottom (-Z)';
  if (ax > 0.9) return x >= 0 ? 'Side (+X)' : 'Side (-X)';
  if (ay > 0.9) return y >= 0 ? 'Side (+Y)' : 'Side (-Y)';
  return `Angled (${x.toFixed(1)}, ${y.toFixed(1)}, ${z.toFixed(1)})`;
};

export const formatLength = (mm: number, unit: 'mm' | 'in' = 'mm', decimals?: number): string => {
  if (!Number.isFinite(mm)) return '—';
  if (unit === 'in') {
    return `${(mm / 25.4).toFixed(decimals ?? 3)} in`;
  }
  return `${mm.toFixed(decimals ?? 1)} mm`;
};

export const formatArea = (mm2: number, unit: 'mm' | 'in' = 'mm'): string => {
  if (!Number.isFinite(mm2)) return '—';
  if (unit === 'in') {
    return `${(mm2 / 645.16).toFixed(3)} in²`;
  }
  return `${mm2.toFixed(1)} mm²`;
};

export const formatVolumeCm3 = (cm3: number, unit: 'mm' | 'in' = 'mm'): string => {
  if (!Number.isFinite(cm3)) return '—';
  if (unit === 'in') {
    return `${(cm3 / 16.387064).toFixed(2)} in³`;
  }
  return `${cm3.toFixed(2)} cm³`;
};

export const formatSurfaceAreaCm2 = (cm2: number, unit: 'mm' | 'in' = 'mm'): string => {
  if (!Number.isFinite(cm2)) return '—';
  if (unit === 'in') {
    return `${(cm2 / 6.4516).toFixed(2)} in²`;
  }
  return `${cm2.toFixed(2)} cm²`;
};

export const formatWeightG = (grams: number, unit: 'mm' | 'in' = 'mm'): string => {
  if (!Number.isFinite(grams)) return '—';
  if (unit === 'in') {
    const lb = grams / 453.59237;
    if (lb < 0.25) return `${(grams / 28.349523).toFixed(2)} oz`;
    return `${lb.toFixed(3)} lb`;
  }
  if (grams >= 1000) return `${(grams / 1000).toFixed(2)} kg`;
  return `${grams.toFixed(1)} g`;
};

export const formatPrimaryDimension = (f: FBMFeature, unit: 'mm' | 'in' = 'mm'): string => {
  if (f.thread_type) {
    if (typeof f.depth === 'number' && Number.isFinite(f.depth) && f.depth > 0) {
      return `${f.thread_type} · ${formatLength(f.depth, unit, unit === 'in' ? 2 : 1)}`;
    }
    return f.thread_type;
  }
  if (typeof f.diameter === 'number' && Number.isFinite(f.diameter) && f.diameter > 0) {
    const dStr = unit === 'in' ? `Ø${(f.diameter / 25.4).toFixed(3)}` : `Ø${f.diameter.toFixed(1)}`;
    if (typeof f.depth === 'number' && Number.isFinite(f.depth) && f.depth > 0) {
      const dpStr = unit === 'in' ? `${(f.depth / 25.4).toFixed(3)}in` : `${f.depth.toFixed(1)}mm`;
      return `${dStr} × ${dpStr}`;
    }
    return `${dStr}${unit === 'in' ? 'in' : 'mm'}`;
  }
  if (
    typeof f.width === 'number' &&
    Number.isFinite(f.width) &&
    f.width > 0 &&
    typeof f.length === 'number' &&
    Number.isFinite(f.length) &&
    f.length > 0
  ) {
    if (unit === 'in') {
      return `${(f.width / 25.4).toFixed(2)} × ${(f.length / 25.4).toFixed(2)}in`;
    }
    return `${f.width.toFixed(1)} × ${f.length.toFixed(1)}mm`;
  }
  if (typeof f.area === 'number' && Number.isFinite(f.area) && f.area > 0) {
    return formatArea(f.area, unit);
  }
  return '—';
};

export const getDifficultyColor = (score: number): string => {
  if (score < 3.0) return '#22c55e';
  if (score < 5.0) return '#3b82f6';
  if (score < 7.0) return '#f59e0b';
  return '#ef4444';
};

export const getDifficultyLabel = (score: number): string => {
  if (score < 3.0) return 'Easy';
  if (score < 5.0) return 'Moderate';
  if (score < 7.0) return 'Difficult';
  return 'Very Difficult';
};

export const humanizeEnum = (value?: string | null): string => {
  if (!value) return 'N/A';
  return String(value)
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
};

export const computeCombinedFocusTarget = (
  featureIds: number[],
  featureMap: FeatureMeshMap | null,
  key: number
): CameraFocusTarget | null => {
  if (!featureMap?.features || featureIds.length === 0) return null;

  let minX = Infinity, minY = Infinity, minZ = Infinity;
  let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  let found = false;

  for (const fid of featureIds) {
    const entry = featureMap.features[String(fid)];
    if (!entry?.bbox) continue;
    found = true;
    const [x0, y0, z0, x1, y1, z1] = entry.bbox;
    if (x0 < minX) minX = x0;
    if (y0 < minY) minY = y0;
    if (z0 < minZ) minZ = z0;
    if (x1 > maxX) maxX = x1;
    if (y1 > maxY) maxY = y1;
    if (z1 > maxZ) maxZ = z1;
  }

  if (!found) return null;
  const cx = (minX + maxX) * 0.5;
  const cy = (minY + maxY) * 0.5;
  const cz = (minZ + maxZ) * 0.5;
  const dx = maxX - minX;
  const dy = maxY - minY;
  const dz = maxZ - minZ;
  const radius = Math.max(Math.sqrt(dx * dx + dy * dy + dz * dz) * 0.5, 2.0);
  return { center: [cx, cy, cz], radius, key };
};

export const getOperationsForFeature = (
  featureId: number,
  operations: FBMOperation[]
): FBMOperation[] => {
  return operations.filter((op) => {
    if (Array.isArray(op.feature_ids) && op.feature_ids.includes(featureId)) {
      return true;
    }
    return op.feature_id === featureId;
  });
};

export const parseQuoteBreakdown = (notes?: string | null): ParsedQuoteBreakdown | null => {
  if (!notes) return null;
  const jsonStart = notes.indexOf('{');
  const jsonEnd = notes.lastIndexOf('}');
  const prefix = jsonStart > 0 ? notes.substring(0, jsonStart).trim() : '';

  const matchScoreM = prefix.match(/Match Score:\s*([0-9.]+\s*\/\s*100)/i);
  const procM = prefix.match(/Process:\s*([^.]+)/i);

  let data: Record<string, any> | null = null;
  if (jsonStart !== -1 && jsonEnd > jsonStart) {
    const rawStr = notes.substring(jsonStart, jsonEnd + 1);
    try {
      data = JSON.parse(rawStr);
    } catch {
      try {
        const normalized = rawStr
          .replace(/'/g, '"')
          .replace(/\bNone\b/g, 'null')
          .replace(/\bTrue\b/g, 'true')
          .replace(/\bFalse\b/g, 'false');
        data = JSON.parse(normalized);
      } catch {
        data = null;
      }
    }
  }

  if (!data && !prefix) return null;
  const result: ParsedQuoteBreakdown = {
    matchScore: matchScoreM ? matchScoreM[1] : null,
    recommendedProcess: procM ? procM[1].trim() : null,
    raw: data || undefined,
  };

  if (data) {
    result.machineSelected = data.machine_selected || null;
    result.hourlyRate = data.applied_hourly_rate || null;
    result.unitPrice = data.unit_price || null;
    result.finalPrice = data.final_price || null;
    result.termsValidity = data.terms_validity || null;
    result.termsPayment = data.terms_payment || null;
    result.material = data.material_cost_per_unit ?? data.material_cost ?? null;
    result.labor = data.labor_cost_per_unit ?? data.machining_cost ?? null;
    result.finishing = data.finishing_cost_per_unit ?? null;
    result.setup = data.setup_fee ?? data.setup_cost ?? null;
    result.packaging = data.packaging_fee ?? null;

    if (typeof data.breakdown === 'string') {
      const pairs = data.breakdown.split(',');
      for (const pair of pairs) {
        const [kRaw, vRaw] = pair.split(':');
        if (!kRaw || !vRaw) continue;
        const k = kRaw.trim().toLowerCase();
        const v = vRaw.trim();
        if (k.startsWith('mat')) result.material = v;
        else if (k.startsWith('lab')) result.labor = v;
        else if (k.startsWith('mach')) result.machining = v;
        else if (k.startsWith('setup')) result.setup = v;
        else if (k.startsWith('over')) result.overhead = v;
        else if (k.startsWith('pkg')) result.packaging = v;
        else if (k.startsWith('risk') || k.startsWith('marg')) result.margin = v;
        else if (k.startsWith('urg')) result.urgency = v;
      }
    }
  }
  return result;
};
