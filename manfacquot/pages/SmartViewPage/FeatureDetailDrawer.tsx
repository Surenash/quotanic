import React from 'react';
import {
  ChevronDown,
  ChevronUp,
  Cpu,
  Gauge,
  Ruler,
  ShieldCheck,
  Wrench,
} from 'lucide-react';
import { UnitSystem } from '../../types/types';
import {
  ActiveSelection,
  CriticalDimension,
  FBMFeature,
  FBMOperation,
  FBMPattern,
  FeatureDifficultyDetail,
} from './types';
import {
  CATEGORY_MAP,
  classifyFeatureCategory,
  formatArea,
  formatLength,
  formatOrientation,
  formatPrimaryDimension,
  getDifficultyColor,
  getOperationsForFeature,
} from './featureUtils';

interface FeatureDetailDrawerProps {
  expanded: boolean;
  onToggleExpand: () => void;
  activeSelection: ActiveSelection;
  features: FBMFeature[];
  operations: FBMOperation[];
  patterns: FBMPattern[];
  difficultyByFeature: Record<string, FeatureDifficultyDetail>;
  criticalDimensions: CriticalDimension[];
  partToleranceSpec: string;
  overallDifficultyScore: number;
  estimatedMachiningHours: number;
  setupCount: number;
  unitSystem: UnitSystem;
  onSelect: (selection: ActiveSelection, shouldFocus?: boolean) => void;
}

export const FeatureDetailDrawer: React.FC<FeatureDetailDrawerProps> = ({
  expanded,
  onToggleExpand,
  activeSelection,
  features,
  operations,
  patterns,
  difficultyByFeature,
  criticalDimensions,
  partToleranceSpec,
  overallDifficultyScore,
  estimatedMachiningHours,
  setupCount,
  unitSystem,
  onSelect,
}) => {
  const featureById = React.useMemo(() => {
    const m = new Map<number, FBMFeature>();
    features.forEach((f) => m.set(f.feature_id, f));
    return m;
  }, [features]);

  const critDimByFid = React.useMemo(() => {
    const m = new Map<number, CriticalDimension>();
    criticalDimensions.forEach((cd) => m.set(cd.feature_id, cd));
    return m;
  }, [criticalDimensions]);

  const selectedFeature =
    activeSelection?.kind === 'feature' ? featureById.get(activeSelection.featureId) || null : null;

  const headerTitle = (() => {
    if (!activeSelection) return 'Part Overview & Feature Intelligence';
    if (activeSelection.kind === 'feature' && selectedFeature) {
      return `${selectedFeature.feature_type} #${selectedFeature.feature_id}`;
    }
    if (activeSelection.kind === 'category') {
      return `${CATEGORY_MAP[activeSelection.categoryId].label} (${activeSelection.featureIds.length} features)`;
    }
    if (activeSelection.kind === 'operation') {
      const op = operations.find((o) => o.operation_id === activeSelection.operationId);
      return `Operation: ${op?.operation_name || `#${activeSelection.operationId}`}`;
    }
    if (activeSelection.kind === 'pattern') {
      return `Pattern #${activeSelection.patternId + 1} (${activeSelection.featureIds.length} features)`;
    }
    if (activeSelection.kind === 'setup') {
      return `Setup ${activeSelection.setup.setup_number}: ${activeSelection.setup.name} (${activeSelection.featureIds.length} features)`;
    }
    if (activeSelection.kind === 'warning') {
      return `DFM Warning: ${activeSelection.title}`;
    }
    return 'Feature Details';
  })();

  return (
    <div
      style={{
        height: expanded ? '258px' : '38px',
        flexShrink: 0,
        backgroundColor: '#0d0f17',
        borderTop: '1px solid #242736',
        display: 'flex',
        flexDirection: 'column',
        transition: 'height 0.2s ease',
        overflow: 'hidden',
      }}
    >
      {/* Header Strip */}
      <div
        onClick={onToggleExpand}
        style={{
          height: '38px',
          flexShrink: 0,
          backgroundColor: '#131622',
          borderBottom: expanded ? '1px solid #242736' : 'none',
          padding: '0 14px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          cursor: 'pointer',
          userSelect: 'none',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
          <Cpu size={14} color="#06b6d4" />
          <span style={{ fontSize: '11px', fontWeight: 700, color: '#f8fafc', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {headerTitle}
          </span>
          {selectedFeature && (
            <span
              style={{
                fontSize: '9px',
                fontWeight: 700,
                padding: '2px 7px',
                borderRadius: '99px',
                backgroundColor: `${CATEGORY_MAP[classifyFeatureCategory(selectedFeature.feature_type)].color}22`,
                color: CATEGORY_MAP[classifyFeatureCategory(selectedFeature.feature_type)].color,
              }}
            >
              {CATEGORY_MAP[classifyFeatureCategory(selectedFeature.feature_type)].shortLabel}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#94a3b8', fontSize: '10px', fontWeight: 600 }}>
          {activeSelection && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onSelect(null, false);
              }}
              style={{
                background: 'rgba(255,255,255,0.06)',
                border: '1px solid #2d3246',
                color: '#cbd5e1',
                fontSize: '10px',
                padding: '2px 8px',
                borderRadius: '4px',
                cursor: 'pointer',
              }}
            >
              Clear Selection
            </button>
          )}
          {expanded ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
        </div>
      </div>

      {/* Body */}
      {expanded && (
        <div style={{ flex: 1, overflowY: 'auto', padding: '14px 16px' }} className="sv-scrollbar">
          {/* SINGLE FEATURE VIEW (4 real data columns) */}
          {selectedFeature ? (
            (() => {
              const fid = selectedFeature.feature_id;
              const diff = difficultyByFeature[String(fid)];
              const diffScore = diff?.score ?? selectedFeature.complexity_rating ?? 3;
              const diffColor = getDifficultyColor(diffScore);
              const linkedOps = getOperationsForFeature(fid, operations);
              const crit = critDimByFid.get(fid);
              const pat =
                typeof selectedFeature.pattern_id === 'number'
                  ? patterns[selectedFeature.pattern_id]
                  : null;

              return (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: '14px', height: '100%' }}>
                  {/* Col 1: Geometry */}
                  <div style={cardStyle}>
                    <div style={colHeaderStyle}>
                      <Ruler size={12} color="#06b6d4" /> GEOMETRY & ORIENTATION
                    </div>
                    <MetricRow label="Dimension" value={formatPrimaryDimension(selectedFeature, unitSystem)} />
                    <MetricRow
                      label="Area / Vol"
                      value={
                        typeof selectedFeature.area === 'number'
                          ? formatArea(selectedFeature.area, unitSystem)
                          : 'N/A'
                      }
                    />
                    <MetricRow label="Orientation" value={formatOrientation(selectedFeature.orientation)} />
                    <MetricRow label="Access" value={selectedFeature.accessibility || 'Top'} />
                    {typeof selectedFeature.shoulder_diameter === 'number' && selectedFeature.shoulder_diameter > 0 && (
                      <MetricRow label="Shoulder Ø" value={`Ø${formatLength(selectedFeature.shoulder_diameter, unitSystem)}`} />
                    )}
                    {typeof selectedFeature.sink_angle === 'number' && selectedFeature.sink_angle > 0 && (
                      <MetricRow label="Sink Angle" value={`${selectedFeature.sink_angle.toFixed(0)}°`} />
                    )}
                    {selectedFeature.thread_type && (
                      <MetricRow label="Thread" value={selectedFeature.thread_type} />
                    )}
                  </div>

                  {/* Col 2: Tolerances & Inspection */}
                  <div style={cardStyle}>
                    <div style={colHeaderStyle}>
                      <ShieldCheck size={12} color="#a855f7" /> TOLERANCES & QC
                    </div>
                    <MetricRow
                      label="Feature Tol."
                      value={selectedFeature.tolerance || 'Standard'}
                      valueColor={String(selectedFeature.tolerance || '').toLowerCase() !== 'standard' ? '#c084fc' : '#e2e8f0'}
                    />
                    <MetricRow
                      label="Band"
                      value={crit ? `±${crit.plus_tol_mm} mm` : partToleranceSpec}
                    />
                    <MetricRow label="Finish" value={selectedFeature.surface_finish_required || 'As Machined'} />
                    <MetricRow label="Inspection" value={crit?.inspection_method || 'Standard Caliper/Gauge'} />
                    <MetricRow
                      label="Confidence"
                      value={
                        typeof selectedFeature.confidence_score === 'number'
                          ? `${Math.round(selectedFeature.confidence_score * 100)}%`
                          : 'N/A'
                      }
                    />
                  </div>

                  {/* Col 3: Difficulty & DFM */}
                  <div style={cardStyle}>
                    <div style={colHeaderStyle}>
                      <Gauge size={12} color={diffColor} /> DIFFICULTY & DFM
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                      <span style={{ fontSize: '18px', fontWeight: 800, color: diffColor }}>{diffScore.toFixed(1)}<span style={{ fontSize: '11px', color: '#64748b' }}> / 10</span></span>
                      <span style={{ fontSize: '10px', fontWeight: 700, padding: '2px 6px', borderRadius: '4px', backgroundColor: `${diffColor}20`, color: diffColor }}>
                        {diff?.level || 'Moderate'}
                      </span>
                    </div>
                    <div style={{ height: '5px', backgroundColor: '#1e2235', borderRadius: '99px', overflow: 'hidden', marginBottom: '8px' }}>
                      <div style={{ width: `${Math.min(diffScore * 10, 100)}%`, height: '100%', backgroundColor: diffColor }} />
                    </div>
                    <div style={{ fontSize: '10px', color: '#94a3b8', display: 'flex', flexDirection: 'column', gap: '3px' }}>
                      {(diff?.factors || selectedFeature.risk_factors || selectedFeature.manufacturing_notes || ['Standard geometry']).slice(0, 4).map((txt, idx) => (
                        <div key={idx} style={{ lineHeight: 1.3 }}>• {txt}</div>
                      ))}
                    </div>
                    {pat && (
                      <button
                        type="button"
                        onClick={() =>
                          onSelect(
                            {
                              kind: 'pattern',
                              patternId: selectedFeature.pattern_id as number,
                              featureIds: pat.feature_ids || [],
                            },
                            true
                          )
                        }
                        style={{
                          marginTop: '8px',
                          background: 'rgba(6,182,212,0.12)',
                          border: '1px solid rgba(6,182,212,0.35)',
                          color: '#22d3ee',
                          fontSize: '10px',
                          fontWeight: 600,
                          padding: '3px 7px',
                          borderRadius: '4px',
                          cursor: 'pointer',
                          width: 'fit-content',
                        }}
                      >
                        Part of {pat.pattern_type} ({pat.pattern_count}x)
                      </button>
                    )}
                  </div>

                  {/* Col 4: Linked CAM Operations */}
                  <div style={cardStyle}>
                    <div style={colHeaderStyle}>
                      <Wrench size={12} color="#f59e0b" /> LINKED CAM OPS ({linkedOps.length})
                    </div>
                    {linkedOps.length === 0 ? (
                      <div style={{ fontSize: '10px', color: '#64748b', fontStyle: 'italic' }}>
                        No dedicated CAM operation mapped to this feature.
                      </div>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', maxHeight: '150px', overflowY: 'auto' }} className="sv-scrollbar">
                        {linkedOps.map((op) => (
                          <div
                            key={op.operation_id}
                            onClick={() =>
                              onSelect(
                                {
                                  kind: 'operation',
                                  operationId: op.operation_id,
                                  featureIds: op.feature_ids || (typeof op.feature_id === 'number' ? [op.feature_id] : []),
                                },
                                true
                              )
                            }
                            style={{
                              padding: '6px 8px',
                              borderRadius: '5px',
                              backgroundColor: 'rgba(255,255,255,0.03)',
                              border: '1px solid #242736',
                              cursor: 'pointer',
                            }}
                          >
                            <div style={{ fontSize: '10px', fontWeight: 700, color: '#f1f5f9' }}>{op.operation_name}</div>
                            <div style={{ fontSize: '9px', color: '#94a3b8', marginTop: '2px' }}>
                              Ø{Number(op.tool_diameter || 0).toFixed(1)}mm {op.tool_type} • {op.strategy} • {Number(op.estimated_time || 0).toFixed(1)}m
                            </div>
                            <div style={{ fontSize: '9px', color: '#64748b', marginTop: '1px' }}>
                              S: {op.spindle_speed || 0} RPM | F: {op.feed_rate || 0} | Setup {op.setup_required || 1}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })()
          ) : activeSelection && activeSelection.kind !== 'feature' ? (
            /* MULTI-FEATURE AGGREGATE VIEW (Category / Operation / Pattern / Warning) */
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <div style={{ fontSize: '11px', color: '#cbd5e1' }}>
                Highlighting <strong style={{ color: '#facc15' }}>{activeSelection.featureIds.length}</strong> associated feature{activeSelection.featureIds.length === 1 ? '' : 's'} in the 3D viewport. Click any chip below to drill down:
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {activeSelection.featureIds.slice(0, 80).map((fid) => {
                  const feat = featureById.get(fid);
                  if (!feat) return null;
                  const diffScore = difficultyByFeature[String(fid)]?.score ?? feat.complexity_rating ?? 3;
                  const dc = getDifficultyColor(diffScore);
                  return (
                    <button
                      key={fid}
                      type="button"
                      onClick={() => onSelect({ kind: 'feature', featureId: fid }, true)}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '5px',
                        padding: '4px 9px',
                        borderRadius: '99px',
                        backgroundColor: '#131622',
                        border: `1px solid ${dc}55`,
                        color: '#e2e8f0',
                        fontSize: '10px',
                        cursor: 'pointer',
                      }}
                    >
                      <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: dc }} />
                      {feat.feature_type} #{fid}
                    </button>
                  );
                })}
                {activeSelection.featureIds.length > 80 && (
                  <span style={{ fontSize: '10px', color: '#64748b', alignSelf: 'center' }}>
                    +{activeSelection.featureIds.length - 80} more
                  </span>
                )}
              </div>
            </div>
          ) : (
            /* EMPTY STATE KPI STRIP */
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', justifyContent: 'center', height: '100%' }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, minmax(0, 1fr))', gap: '12px' }}>
                <KpiCard label="TOTAL FEATURES" value={String(features.length)} color="#06b6d4" />
                <KpiCard
                  label="DIFFICULTY"
                  value={`${overallDifficultyScore.toFixed(1)} / 10`}
                  color={getDifficultyColor(overallDifficultyScore)}
                />
                <KpiCard label="EST. TIME" value={`${estimatedMachiningHours.toFixed(2)} hrs`} color="#a855f7" />
                <KpiCard label="SETUPS" value={String(setupCount)} color="#3b82f6" />
                <KpiCard label="CRITICAL DIMS" value={String(criticalDimensions.length)} color="#f59e0b" />
              </div>
              <div style={{ fontSize: '11px', color: '#64748b', textAlign: 'center' }}>
                Click any feature in the 3D model, select a category or feature from the left panel, or switch 3D color modes (<strong style={{ color: '#94a3b8' }}>Category</strong> / <strong style={{ color: '#94a3b8' }}>Difficulty</strong> / <strong style={{ color: '#94a3b8' }}>X-Ray</strong>) above.
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const cardStyle: React.CSSProperties = {
  backgroundColor: '#121521',
  border: '1px solid #1e2235',
  borderRadius: '8px',
  padding: '10px 12px',
  display: 'flex',
  flexDirection: 'column',
  overflow: 'hidden',
};

const colHeaderStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: '6px',
  fontSize: '9px',
  fontWeight: 800,
  color: '#64748b',
  letterSpacing: '0.7px',
  marginBottom: '8px',
};

const MetricRow = ({ label, value, valueColor = '#f1f5f9' }: { label: string; value: string; valueColor?: string }) => (
  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', marginBottom: '4px', gap: '8px' }}>
    <span style={{ color: '#64748b' }}>{label}</span>
    <span style={{ color: valueColor, fontWeight: 600, textAlign: 'right', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{value}</span>
  </div>
);

const KpiCard = ({ label, value, color }: { label: string; value: string; color: string }) => (
  <div style={{ backgroundColor: '#121521', border: '1px solid #1e2235', borderRadius: '8px', padding: '12px', textAlign: 'center' }}>
    <div style={{ fontSize: '20px', fontWeight: 800, color }}>{value}</div>
    <div style={{ fontSize: '9px', fontWeight: 700, color: '#64748b', letterSpacing: '0.6px', marginTop: '4px' }}>{label}</div>
  </div>
);
