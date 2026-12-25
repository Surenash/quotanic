import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  DollarSign,
  FlaskConical,
  Gauge,
  ShieldCheck,
  Wrench,
  AlertTriangle,
} from 'lucide-react';
import { UnitSystem } from '../../types/types';
import {
  ActiveSelection,
  ManufacturingIntelligence,
  SmartViewDesign,
  StockAnalysis,
} from './types';
import {
  formatLength,
  formatSurfaceAreaCm2,
  formatVolumeCm3,
  formatWeightG,
  getDifficultyColor,
  humanizeEnum,
  parseQuoteBreakdown,
} from './featureUtils';
import { QuoteSimulatorPanel } from './QuoteSimulatorPanel';

type RightTab = 'difficulty' | 'qc' | 'specs' | 'tooling' | 'cost';

interface RightInsightsPanelProps {
  design: SmartViewDesign;
  fbmData: any;
  intelligence: ManufacturingIntelligence;
  quotes: any[];
  initialQuoteId?: string | null;
  unitSystem: UnitSystem;
  stockAnalysis?: StockAnalysis;
  formatPrice: (amount: number | string) => string;
  onSelect: (selection: ActiveSelection, shouldFocus?: boolean) => void;
}

export const RightInsightsPanel: React.FC<RightInsightsPanelProps> = ({
  design,
  fbmData,
  intelligence,
  quotes,
  initialQuoteId,
  unitSystem,
  stockAnalysis,
  formatPrice,
  onSelect,
}) => {
  const [activeTab, setActiveTab] = useState<RightTab>('difficulty');
  const [selectedQuoteId, setSelectedQuoteId] = useState<string>('');

  useEffect(() => {
    if (!quotes || quotes.length === 0) {
      setSelectedQuoteId('');
      return;
    }
    if (initialQuoteId && quotes.some((q) => String(q.id) === String(initialQuoteId))) {
      setSelectedQuoteId(String(initialQuoteId));
    } else {
      setSelectedQuoteId(String(quotes[0].id));
    }
  }, [quotes, initialQuoteId]);

  const activeQuote = quotes.find((q) => String(q.id) === selectedQuoteId) || quotes[0] || null;
  const parsedCost = parseQuoteBreakdown(activeQuote?.notes);

  const difficulty = intelligence?.manufacturing_difficulty || {};
  const qc = intelligence?.quality_planning || {};
  const mat = intelligence?.material_analysis || {};
  const tools = intelligence?.tool_analysis || {};
  const opt = intelligence?.optimization_suggestions || {};
  const procRec = intelligence?.manufacturing_process_recommendation || {};
  const machAssess = fbmData?.machinability_assessment || {};

  const diffScore = Number(difficulty.overall_score ?? (Number(fbmData?.complexity_score || 0.3) * 10));
  const diffColor = getDifficultyColor(diffScore);
  const accessScore = Number(difficulty.accessibility_score ?? machAssess.accessibility_score ?? 1);
  const bbox = fbmData?.bbox_mm || design?.geometric_data?.bbox_mm;
  const volume = fbmData?.volume_cm3 ?? design?.geometric_data?.volume_cm3;
  const surfArea = fbmData?.surface_area_cm2 ?? design?.geometric_data?.surface_area_cm2;

  return (
    <aside
      style={{
        width: '360px',
        flexShrink: 0,
        backgroundColor: '#0d0f17',
        borderLeft: '1px solid #242736',
        display: 'flex',
        flexDirection: 'column',
        minHeight: 0,
      }}
    >
      {/* Tab Bar */}
      <div style={{ display: 'flex', backgroundColor: '#131622', borderBottom: '1px solid #242736' }}>
        {[
          { id: 'difficulty' as RightTab, label: 'DFM', icon: Gauge },
          { id: 'qc' as RightTab, label: 'TOL / QC', icon: ShieldCheck },
          { id: 'specs' as RightTab, label: 'SPECS', icon: FlaskConical },
          { id: 'tooling' as RightTab, label: 'TOOLING', icon: Wrench },
          { id: 'cost' as RightTab, label: 'COST', icon: DollarSign },
        ].map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              style={{
                flex: 1,
                padding: '10px 2px',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: '3px',
                border: 'none',
                borderBottom: active ? '2px solid #06b6d4' : '2px solid transparent',
                backgroundColor: active ? '#0d0f17' : 'transparent',
                color: active ? '#f8fafc' : '#64748b',
                fontSize: '8.5px',
                fontWeight: 700,
                letterSpacing: '0.4px',
                cursor: 'pointer',
              }}
            >
              <tab.icon size={13} color={active ? '#06b6d4' : '#64748b'} />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Content */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '14px' }} className="sv-scrollbar">
        {/* --- DIFFICULTY & DFM TAB --- */}
        {activeTab === 'difficulty' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={boxStyle}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={microLabel}>MANUFACTURING DIFFICULTY</span>
                <span
                  style={{
                    fontSize: '10px',
                    fontWeight: 700,
                    padding: '2px 7px',
                    borderRadius: '99px',
                    color: diffColor,
                    backgroundColor: `${diffColor}20`,
                  }}
                >
                  {difficulty.difficulty_rating || 'Moderate'}
                </span>
              </div>
              <div style={{ fontSize: '28px', fontWeight: 800, color: diffColor, marginTop: '4px' }}>
                {diffScore.toFixed(1)}
                <span style={{ fontSize: '13px', color: '#64748b', fontWeight: 500 }}> / 10</span>
              </div>
              <div style={{ height: '6px', backgroundColor: '#1e2235', borderRadius: '99px', overflow: 'hidden', marginTop: '8px' }}>
                <div style={{ width: `${Math.min(diffScore * 10, 100)}%`, height: '100%', backgroundColor: diffColor }} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', marginTop: '10px' }}>
                <MiniStat label="Avg Feature" value={Number(difficulty.average_feature_score ?? diffScore).toFixed(1)} />
                <MiniStat label="Peak Feature" value={Number(difficulty.peak_feature_score ?? diffScore).toFixed(1)} />
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '8px' }}>
              <MiniStat label="Access" value={`${Math.round(accessScore * 100)}%`} color="#38bdf8" />
              <MiniStat
                label="Undercuts"
                value={difficulty.has_undercuts ?? machAssess.has_undercuts ? 'Yes' : 'No'}
                color={difficulty.has_undercuts ?? machAssess.has_undercuts ? '#ef4444' : '#22c55e'}
              />
              <MiniStat
                label="Thin Walls"
                value={difficulty.has_thin_walls ?? machAssess.has_thin_walls ? `${Number(difficulty.min_wall_thickness ?? machAssess.min_wall_thickness ?? 0).toFixed(1)}mm` : 'No'}
                color={difficulty.has_thin_walls ?? machAssess.has_thin_walls ? '#f59e0b' : '#22c55e'}
              />
            </div>

            {procRec.primary_process && (
              <div style={boxStyle}>
                <div style={microLabel}>RECOMMENDED PROCESS</div>
                <div style={{ fontSize: '13px', fontWeight: 700, color: '#f8fafc', marginTop: '4px' }}>
                  {humanizeEnum(procRec.primary_process)}
                </div>
                {procRec.machines_required && procRec.machines_required.length > 0 && (
                  <div style={{ fontSize: '10px', color: '#22d3ee', marginTop: '4px' }}>
                    Machine: {procRec.machines_required.join(', ')}
                  </div>
                )}
                {procRec.secondary_operations && procRec.secondary_operations.length > 0 && (
                  <div style={{ fontSize: '10px', color: '#94a3b8', marginTop: '4px' }}>
                    Secondary: {procRec.secondary_operations.map(humanizeEnum).join(', ')}
                  </div>
                )}
                {procRec.reasoning && procRec.reasoning.length > 0 && (
                  <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '3px', fontSize: '10px', color: '#cbd5e1' }}>
                    {procRec.reasoning.map((r, i) => (
                      <div key={i}>• {r}</div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div style={boxStyle}>
              <div style={microLabel}>DIFFICULTY DRIVERS</div>
              {difficulty.drivers && difficulty.drivers.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', marginTop: '8px' }}>
                  {difficulty.drivers.map((d) => {
                    const col = d.severity === 'high' ? '#ef4444' : d.severity === 'medium' ? '#f59e0b' : '#3b82f6';
                    return (
                      <div
                        key={d.id}
                        onClick={() =>
                          d.feature_ids?.length > 0 &&
                          onSelect({ kind: 'warning', warningId: d.id, title: d.title, featureIds: d.feature_ids }, true)
                        }
                        style={{
                          padding: '7px 8px',
                          borderRadius: '5px',
                          backgroundColor: `${col}12`,
                          borderLeft: `3px solid ${col}`,
                          cursor: d.feature_ids?.length > 0 ? 'pointer' : 'default',
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', fontWeight: 700, color: '#f1f5f9' }}>
                          <AlertTriangle size={11} color={col} />
                          {d.title}
                        </div>
                        <div style={{ fontSize: '10px', color: '#94a3b8', marginTop: '2px' }}>{d.description}</div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '8px', fontSize: '11px', color: '#22c55e' }}>
                  <CheckCircle2 size={14} /> No major difficulty drivers flagged.
                </div>
              )}
            </div>
          </div>
        )}

        {/* --- TOLERANCES & QC TAB --- */}
        {activeTab === 'qc' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={boxStyle}>
              <div style={microLabel}>TOLERANCE SPECIFICATION</div>
              <div style={{ fontSize: '14px', fontWeight: 700, color: '#c084fc', marginTop: '4px' }}>
                {qc.part_tolerance_spec || design.tolerances || 'Standard (±0.1mm)'}
              </div>
              <div style={{ display: 'flex', gap: '8px', marginTop: '8px', flexWrap: 'wrap' }}>
                <span style={tagStyle}>Est. Inspection: {qc.estimated_inspection_time_minutes ?? '—'} min</span>
                <span style={{ ...tagStyle, color: qc.first_article_required ? '#f59e0b' : '#22c55e' }}>
                  FAI: {qc.first_article_required ? 'Required' : 'Optional'}
                </span>
              </div>
            </div>

            {qc.recommended_inspection_methods && qc.recommended_inspection_methods.length > 0 && (
              <div style={boxStyle}>
                <div style={microLabel}>INSPECTION PLAN</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', marginTop: '8px' }}>
                  {qc.recommended_inspection_methods.map((m, idx) => (
                    <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: '#cbd5e1' }}>
                      <span>{m.method}</span>
                      <span style={{ color: '#22d3ee', fontWeight: 700 }}>{m.count} dims</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {qc.gd_and_t_callouts && qc.gd_and_t_callouts.length > 0 && (
              <div style={boxStyle}>
                <div style={microLabel}>RECOMMENDED GD&T CALLOUTS</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', marginTop: '8px' }}>
                  {qc.gd_and_t_callouts.map((g, idx) => (
                    <div
                      key={idx}
                      onClick={() => typeof g.feature_id === 'number' && onSelect({ kind: 'feature', featureId: g.feature_id }, true)}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        fontSize: '10px',
                        padding: '4px 6px',
                        borderRadius: '4px',
                        backgroundColor: 'rgba(255,255,255,0.03)',
                        cursor: typeof g.feature_id === 'number' ? 'pointer' : 'default',
                      }}
                    >
                      <span style={{ color: '#f8fafc', fontWeight: 700 }}>{g.symbol} {g.callout}</span>
                      <span style={{ color: '#64748b' }}>{g.applies_to}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div style={boxStyle}>
              <div style={microLabel}>CRITICAL DIMENSIONS ({qc.critical_dimensions?.length || 0})</div>
              {qc.critical_dimensions && qc.critical_dimensions.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', marginTop: '8px', maxHeight: '280px', overflowY: 'auto' }} className="sv-scrollbar">
                  {qc.critical_dimensions.map((cd, i) => (
                    <button
                      key={`${cd.feature_id}-${i}`}
                      type="button"
                      onClick={() => onSelect({ kind: 'feature', featureId: cd.feature_id }, true)}
                      style={{
                        display: 'grid',
                        gridTemplateColumns: '1fr auto',
                        gap: '4px',
                        padding: '6px 8px',
                        borderRadius: '5px',
                        backgroundColor: 'rgba(255,255,255,0.025)',
                        border: '1px solid #1e2235',
                        color: '#e2e8f0',
                        textAlign: 'left',
                        cursor: 'pointer',
                      }}
                    >
                      <div>
                        <div style={{ fontSize: '10px', fontWeight: 700 }}>
                          {cd.feature_type} #{cd.feature_id}
                        </div>
                        <div style={{ fontSize: '9px', color: '#64748b' }}>
                          {cd.dimension_type} • {cd.inspection_method}
                        </div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <div style={{ fontSize: '10px', fontWeight: 700, color: '#22d3ee' }}>
                          {cd.nominal_mm > 0 ? `${cd.nominal_mm.toFixed(2)}mm` : 'Profile'}
                        </div>
                        <div style={{ fontSize: '9px', color: '#c084fc' }}>±{cd.plus_tol_mm}mm</div>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: '11px', color: '#64748b', marginTop: '8px' }}>
                  No critical dimensions listed yet.
                </div>
              )}
            </div>
          </div>
        )}

        {/* --- SPECS & MATERIAL TAB --- */}
        {activeTab === 'specs' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={boxStyle}>
              <div style={microLabel}>PART SPECIFICATIONS</div>
              <div style={{ marginTop: '8px' }}>
                <Row label="Material" value={design.material || 'N/A'} bold />
                <Row label="Process" value={design.manufacturing_process || humanizeEnum(procRec.primary_process)} bold />
                <Row label="Surface Finish" value={design.surface_finish || 'As Machined'} />
                <Row label="Tolerances" value={design.tolerances || 'Standard'} />
                <Row label="Quantity" value={`${design.quantity || 1} units`} />
                <Row
                  label="Bounding Box"
                  value={
                    Array.isArray(bbox) && bbox.length === 3
                      ? `${formatLength(Number(bbox[0]), unitSystem)} × ${formatLength(Number(bbox[1]), unitSystem)} × ${formatLength(Number(bbox[2]), unitSystem)}`
                      : 'N/A'
                  }
                />
                <Row label="Volume" value={volume ? formatVolumeCm3(Number(volume), unitSystem) : 'N/A'} />
                <Row label="Surface Area" value={surfArea ? formatSurfaceAreaCm2(Number(surfArea), unitSystem) : 'N/A'} />
              </div>
            </div>

            {stockAnalysis && (
              <div style={{ ...boxStyle, borderColor: 'rgba(56,189,248,0.3)' }}>
                <div style={{ ...microLabel, color: '#38bdf8' }}>RAW STOCK & CUT VOLUME</div>
                <div style={{ marginTop: '8px' }}>
                  <Row label="Stock Type" value={stockAnalysis.stock_type} bold />
                  <Row
                    label="Raw Stock Size"
                    value={
                      stockAnalysis.stock_diameter_mm && stockAnalysis.stock_length_mm
                        ? `Ø${formatLength(stockAnalysis.stock_diameter_mm, unitSystem)} × ${formatLength(stockAnalysis.stock_length_mm, unitSystem)}`
                        : stockAnalysis.stock_bbox_mm
                          ? `${formatLength(stockAnalysis.stock_bbox_mm[0], unitSystem)} × ${formatLength(stockAnalysis.stock_bbox_mm[1], unitSystem)} × ${formatLength(stockAnalysis.stock_bbox_mm[2], unitSystem)}`
                          : 'N/A'
                    }
                  />
                  <Row label="Part Volume" value={formatVolumeCm3(stockAnalysis.part_volume_cm3, unitSystem)} />
                  <Row label="Cut Volume" value={formatVolumeCm3(stockAnalysis.total_cut_volume_cm3, unitSystem)} bold />
                  <Row label="Buy-to-Fly Ratio" value={`${stockAnalysis.buy_to_fly_ratio.toFixed(2)}×`} />
                  <Row label="Est. Part Mass" value={formatWeightG(stockAnalysis.estimated_part_weight_g, unitSystem)} />
                  <Row label="Est. Stock Mass" value={formatWeightG(stockAnalysis.estimated_stock_weight_g, unitSystem)} />
                </div>
              </div>
            )}

            <div style={boxStyle}>
              <div style={microLabel}>MATERIAL PROPERTIES</div>
              <div style={{ marginTop: '8px' }}>
                <Row label="Category" value={mat.category || 'Metal'} />
                <Row label="Machinability" value={mat.machinability_rating ? `${mat.machinability_rating}/10` : 'N/A'} bold />
                <Row label="Hardness" value={mat.hardness || 'Standard'} />
                <Row label="Density" value={mat.density_g_cm3 ? `${mat.density_g_cm3} g/cm³` : 'N/A'} />
                <Row label="Tensile Str." value={mat.tensile_strength_mpa ? `${mat.tensile_strength_mpa} MPa` : 'N/A'} />
                <Row label="Coolant" value={mat.recommended_coolant || 'Flood'} />
                <Row label="Est. Weight" value={mat.estimated_part_weight_g ? formatWeightG(Number(mat.estimated_part_weight_g), unitSystem) : 'N/A'} />
                <Row label="Est. Raw Mat." value={mat.estimated_stock_cost_usd ? formatPrice(mat.estimated_stock_cost_usd) : 'N/A'} />
              </div>
            </div>
          </div>
        )}

        {/* --- TOOLING & OPTIMIZATION TAB --- */}
        {activeTab === 'tooling' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
              <MiniStat label="Unique Tools" value={String(tools.unique_tool_count ?? tools.required_tools?.length ?? 0)} color="#06b6d4" />
              <MiniStat label="Est. Tool Wear" value={tools.total_tool_cost_estimate ? formatPrice(tools.total_tool_cost_estimate) : 'N/A'} color="#f59e0b" />
            </div>

            {tools.specialty_tools_needed && tools.specialty_tools_needed.length > 0 && (
              <div style={{ ...boxStyle, borderColor: 'rgba(245,158,11,0.35)' }}>
                <div style={{ ...microLabel, color: '#f59e0b' }}>SPECIALTY TOOLS REQUIRED</div>
                <div style={{ marginTop: '6px', display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '10px', color: '#fde68a' }}>
                  {tools.specialty_tools_needed.map((s, i) => (
                    <div key={i}>• {s}</div>
                  ))}
                </div>
              </div>
            )}

            <div style={boxStyle}>
              <div style={microLabel}>REQUIRED TOOL LIST</div>
              {tools.required_tools && tools.required_tools.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px', maxHeight: '220px', overflowY: 'auto' }} className="sv-scrollbar">
                  {tools.required_tools.map((t, idx) => (
                    <div
                      key={idx}
                      onClick={() =>
                        t.feature_ids?.length > 0 &&
                        onSelect({ kind: 'warning', warningId: `tool-${idx}`, title: `${t.tool_type} Ø${t.diameter_mm}mm`, featureIds: t.feature_ids }, true)
                      }
                      style={{
                        padding: '7px 8px',
                        borderRadius: '5px',
                        backgroundColor: 'rgba(255,255,255,0.03)',
                        border: '1px solid #1e2235',
                        cursor: t.feature_ids?.length > 0 ? 'pointer' : 'default',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', fontWeight: 700, color: '#f1f5f9' }}>
                        <span>{t.tool_type} Ø{formatLength(t.diameter_mm, unitSystem)}</span>
                        <span style={{ color: '#22d3ee' }}>{formatPrice(t.estimated_tool_cost)}</span>
                      </div>
                      <div style={{ fontSize: '9px', color: '#94a3b8', marginTop: '2px' }}>
                        {t.operation_count} ops • {t.total_time_minutes.toFixed(1)}m • S:{t.max_spindle_speed} RPM
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: '11px', color: '#64748b', marginTop: '8px' }}>No tooling data generated.</div>
              )}
            </div>

            {opt.suggestions && opt.suggestions.length > 0 && (
              <div style={boxStyle}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={microLabel}>OPTIMIZATIONS</span>
                  <span style={{ fontSize: '10px', fontWeight: 700, color: '#22c55e' }}>
                    Up to {opt.estimated_total_time_savings_percent}% faster
                  </span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px' }}>
                  {opt.suggestions.map((s, idx) => (
                    <div
                      key={idx}
                      onClick={() =>
                        s.feature_ids && s.feature_ids.length > 0 &&
                        onSelect({ kind: 'warning', warningId: `opt-${idx}`, title: s.title, featureIds: s.feature_ids }, true)
                      }
                      style={{
                        padding: '6px 8px',
                        borderRadius: '5px',
                        backgroundColor: 'rgba(34,197,94,0.06)',
                        border: '1px solid rgba(34,197,94,0.18)',
                        cursor: s.feature_ids && s.feature_ids.length > 0 ? 'pointer' : 'default',
                      }}
                    >
                      <div style={{ fontSize: '10px', fontWeight: 700, color: '#f1f5f9' }}>{s.title}</div>
                      <div style={{ fontSize: '9px', color: '#94a3b8', marginTop: '2px' }}>{s.description}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* --- COST & QUOTES TAB --- */}
        {activeTab === 'cost' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <QuoteSimulatorPanel design={design} formatPrice={formatPrice} />

            {quotes.length > 1 && (
              <div>
                <div style={microLabel}>SELECT QUOTE</div>
                <select
                  value={selectedQuoteId}
                  onChange={(e) => setSelectedQuoteId(e.target.value)}
                  style={{
                    width: '100%',
                    marginTop: '4px',
                    padding: '6px 8px',
                    borderRadius: '6px',
                    backgroundColor: '#131622',
                    border: '1px solid #242736',
                    color: '#f8fafc',
                    fontSize: '11px',
                  }}
                >
                  {quotes.map((q) => (
                    <option key={q.id} value={String(q.id)}>
                      {q.manufacturer_company || q.manufacturer_name} — {formatPrice(q.price_usd)} ({q.estimated_lead_time_days}d)
                    </option>
                  ))}
                </select>
              </div>
            )}

            {activeQuote ? (
              <div style={{ ...boxStyle, borderColor: 'rgba(6,182,212,0.45)', background: 'linear-gradient(135deg, rgba(6,182,212,0.1), rgba(15,23,42,0.8))' }}>
                <div style={{ fontSize: '10px', color: '#94a3b8', fontWeight: 700 }}>
                  {activeQuote.manufacturer_company || activeQuote.manufacturer_name || 'Quoted Price'}
                </div>
                <div style={{ fontSize: '26px', fontWeight: 800, color: '#ffffff', marginTop: '2px' }}>
                  {formatPrice(activeQuote.price_usd)}
                </div>
                <div style={{ fontSize: '10px', color: '#34d399', fontWeight: 600, marginTop: '4px' }}>
                  Lead time: {activeQuote.estimated_lead_time_days} days • Status: {humanizeEnum(activeQuote.status)}
                </div>
                {parsedCost?.matchScore && (
                  <div style={{ fontSize: '10px', color: '#38bdf8', marginTop: '3px' }}>
                    Match Score: {parsedCost.matchScore}
                  </div>
                )}
              </div>
            ) : (
              <div style={{ ...boxStyle, textAlign: 'center', color: '#94a3b8', fontSize: '11px' }}>
                No quotes generated for this design yet.
              </div>
            )}

            {parsedCost && (
              <div style={boxStyle}>
                <div style={microLabel}>COST BREAKDOWN</div>
                <div style={{ marginTop: '8px' }}>
                  {parsedCost.machineSelected && <Row label="Machine" value={parsedCost.machineSelected} />}
                  {parsedCost.hourlyRate && <Row label="Hourly Rate" value={parsedCost.hourlyRate} />}
                  {parsedCost.material && <Row label="Material" value={formatPrice(parsedCost.material)} />}
                  {parsedCost.labor && <Row label="Labor" value={formatPrice(parsedCost.labor)} />}
                  {parsedCost.machining && <Row label="Machining" value={formatPrice(parsedCost.machining)} />}
                  {parsedCost.setup && <Row label="Setup" value={formatPrice(parsedCost.setup)} />}
                  {parsedCost.finishing && <Row label="Finishing" value={formatPrice(parsedCost.finishing)} />}
                  {parsedCost.overhead && <Row label="Overhead" value={formatPrice(parsedCost.overhead)} />}
                  {parsedCost.packaging && <Row label="Pkg / Logistics" value={formatPrice(parsedCost.packaging)} />}
                  {parsedCost.margin && <Row label="Risk / Margin" value={formatPrice(parsedCost.margin)} />}
                  {parsedCost.unitPrice && <Row label="Unit Price" value={formatPrice(parsedCost.unitPrice)} bold />}
                </div>
              </div>
            )}

            {intelligence.cost_opportunities && intelligence.cost_opportunities.length > 0 && (
              <div style={boxStyle}>
                <div style={microLabel}>COST-SAVING OPPORTUNITIES</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px' }}>
                  {intelligence.cost_opportunities.map((c, idx) => (
                    <div key={idx} style={{ padding: '6px 8px', borderRadius: '5px', backgroundColor: 'rgba(16,185,129,0.06)', border: '1px solid rgba(16,185,129,0.2)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10px', fontWeight: 700, color: '#f1f5f9' }}>
                        <span>{c.title}</span>
                        <span style={{ color: '#34d399' }}>-{c.estimated_savings_percent}%</span>
                      </div>
                      <div style={{ fontSize: '9px', color: '#94a3b8', marginTop: '2px' }}>{c.description}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};

const boxStyle: React.CSSProperties = {
  backgroundColor: '#121521',
  border: '1px solid #1e2235',
  borderRadius: '8px',
  padding: '10px 12px',
};

const microLabel: React.CSSProperties = {
  fontSize: '9px',
  fontWeight: 800,
  color: '#64748b',
  letterSpacing: '0.7px',
};

const tagStyle: React.CSSProperties = {
  fontSize: '9px',
  fontWeight: 700,
  padding: '2px 7px',
  borderRadius: '4px',
  backgroundColor: '#181c2c',
  color: '#cbd5e1',
};

const MiniStat = ({ label, value, color = '#f1f5f9' }: { label: string; value: string; color?: string }) => (
  <div style={{ backgroundColor: '#121521', border: '1px solid #1e2235', borderRadius: '6px', padding: '7px 8px', textAlign: 'center' }}>
    <div style={{ fontSize: '13px', fontWeight: 800, color }}>{value}</div>
    <div style={{ fontSize: '8.5px', fontWeight: 700, color: '#64748b', textTransform: 'uppercase', marginTop: '2px' }}>{label}</div>
  </div>
);

const Row = ({ label, value, bold = false }: { label: string; value: string; bold?: boolean }) => (
  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '10.5px', marginBottom: '5px', gap: '8px' }}>
    <span style={{ color: '#64748b' }}>{label}</span>
    <span style={{ color: bold ? '#f8fafc' : '#cbd5e1', fontWeight: bold ? 700 : 500, textAlign: 'right' }}>{value}</span>
  </div>
);
