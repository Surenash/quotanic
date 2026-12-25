import React, { useEffect, useRef, useState } from 'react';
import { Sliders, TrendingDown, TrendingUp } from 'lucide-react';
import { api } from '../../utils/api';
import { QuoteSimulationResponse, SmartViewDesign } from './types';

interface QuoteSimulatorPanelProps {
  design: SmartViewDesign;
  formatPrice: (amount: number | string) => string;
}

const DEFAULT_MATERIALS = [
  'Aluminum 6061',
  'Aluminum 7075',
  'Stainless Steel 304',
  'Stainless Steel 316',
  'Mild Steel 1018',
  'Titanium Ti-6Al-4V',
  'Brass C360',
  'Delrin (Acetal)',
  'ABS Plastic',
  'Nylon PA6',
];

const DEFAULT_TOLERANCES = [
  { value: '±0.125 mm', label: '±0.125' },
  { value: '±0.05 mm', label: '±0.05' },
  { value: '±0.025 mm', label: '±0.025' },
  { value: '±0.01 mm', label: '±0.01' },
];

const DEFAULT_FINISHES = [
  { value: 'As Machined', label: 'As Machined (Ra 3.2 µm)' },
  { value: 'Bead Blast', label: 'Bead Blast' },
  { value: 'Anodize Type II', label: 'Anodize Type II (Clear/Color)' },
  { value: 'Anodize Type III', label: 'Hard Anodize Type III' },
  { value: 'Powder Coat', label: 'Powder Coat' },
  { value: 'Passivation', label: 'Passivation (Stainless)' },
  { value: 'Electropolish', label: 'Electropolish' },
];

const DEFAULT_LEAD_TIMES: Array<{ value: 'standard' | 'expedited' | 'rush'; label: string }> = [
  { value: 'standard', label: 'Standard' },
  { value: 'expedited', label: 'Expedited' },
  { value: 'rush', label: 'Rush' },
];

const BREAKDOWN_META: Array<{ key: string; label: string; color: string }> = [
  { key: 'material', label: 'Material', color: '#06b6d4' },
  { key: 'machining', label: 'Machining', color: '#3b82f6' },
  { key: 'setup', label: 'Setup', color: '#8b5cf6' },
  { key: 'labor', label: 'Labor', color: '#10b981' },
  { key: 'finishing', label: 'Finishing', color: '#f59e0b' },
  { key: 'qc_tolerance', label: 'QC / Tol.', color: '#ec4899' },
  { key: 'overhead_logistics', label: 'Overhead & Ship', color: '#64748b' },
  { key: 'margin_risk', label: 'Margin & Risk', color: '#94a3b8' },
  { key: 'urgency', label: 'Expedite', color: '#ef4444' },
];

const QUICK_QTYS = [1, 5, 10, 25, 50, 100];

export const QuoteSimulatorPanel: React.FC<QuoteSimulatorPanelProps> = ({
  design,
  formatPrice,
}) => {
  const [material, setMaterial] = useState(design.material || 'Aluminum 6061');
  const [quantity, setQuantity] = useState<number>(Math.max(1, Number(design.quantity || 1) || 1));
  const [tolerances, setTolerances] = useState(design.tolerances || '±0.125 mm');
  const [surfaceFinish, setSurfaceFinish] = useState(design.surface_finish || 'As Machined');
  const [leadTimeTier, setLeadTimeTier] = useState<'standard' | 'expedited' | 'rush'>('standard');

  const [result, setResult] = useState<QuoteSimulationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const reqIdRef = useRef(0);

  // Sync defaults when switching designs
  useEffect(() => {
    setMaterial(design.material || 'Aluminum 6061');
    setQuantity(Math.max(1, Number(design.quantity || 1) || 1));
    setTolerances(design.tolerances || '±0.125 mm');
    setSurfaceFinish(design.surface_finish || 'As Machined');
    setLeadTimeTier('standard');
    setResult(null);
    setError('');
  }, [design.id, design.material, design.quantity, design.tolerances, design.surface_finish]);

  useEffect(() => {
    if (!design?.id) return;
    const myReq = ++reqIdRef.current;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError('');
      try {
        const res = await api.simulateDesignQuote(design.id, {
          material,
          quantity: Math.max(1, Math.min(100000, Math.round(quantity || 1))),
          tolerances,
          surface_finish: surfaceFinish,
          lead_time_tier: leadTimeTier,
        });
        if (myReq === reqIdRef.current) {
          setResult(res);
          setLoading(false);
        }
      } catch (err: any) {
        if (myReq === reqIdRef.current) {
          setError(err?.message || 'Unable to simulate quote right now.');
          setLoading(false);
        }
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [design.id, material, quantity, tolerances, surfaceFinish, leadTimeTier]);

  const materialOptions = result?.available_materials?.length ? result.available_materials : DEFAULT_MATERIALS;
  const finishOptions = result?.available_finishes?.length ? result.available_finishes : DEFAULT_FINISHES;
  const tolOptions = result?.available_tolerances?.length ? result.available_tolerances : DEFAULT_TOLERANCES;

  const breakdownRows = BREAKDOWN_META.map((m) => ({
    ...m,
    unit: Number(result?.breakdown_per_unit?.[m.key] || 0),
    total: Number(result?.breakdown_total?.[m.key] || 0),
  })).filter((r) => r.unit > 0.005 || r.total > 0.005);

  const barTotal = breakdownRows.reduce((s, r) => s + r.unit, 0) || 1;
  const deltaUsd = result?.delta_usd;
  const deltaPct = result?.delta_percent;

  return (
    <div
      style={{
        backgroundColor: '#121521',
        border: '1px solid rgba(6,182,212,0.35)',
        borderRadius: '8px',
        padding: '10px',
        display: 'flex',
        flexDirection: 'column',
        gap: '10px',
      }}
    >
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '9px', fontWeight: 800, color: '#22d3ee', letterSpacing: '0.6px' }}>
          <Sliders size={11} />
          WHAT-IF QUOTE SIMULATOR
        </div>
        {loading && <span style={{ fontSize: '9px', color: '#64748b' }}>Updating…</span>}
      </div>

      {/* Controls */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '7px' }}>
        {/* Material */}
        <div>
          <label style={labelStyle}>Material</label>
          <select
            value={materialOptions.includes(material) ? material : result?.inputs?.material || material}
            onChange={(e) => setMaterial(e.target.value)}
            style={selectStyle}
          >
            {!materialOptions.includes(material) && <option value={material}>{material}</option>}
            {materialOptions.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        {/* Quantity + Quick Chips */}
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <label style={labelStyle}>Quantity</label>
            <input
              type="number"
              min={1}
              max={100000}
              value={quantity}
              onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value || '1', 10) || 1))}
              style={{
                width: '68px',
                padding: '2px 6px',
                borderRadius: '4px',
                backgroundColor: '#0b0d14',
                border: '1px solid #2a2f45',
                color: '#f8fafc',
                fontSize: '11px',
                fontWeight: 700,
                textAlign: 'right',
              }}
            />
          </div>
          <div style={{ display: 'flex', gap: '3px', marginTop: '4px' }}>
            {QUICK_QTYS.map((q) => {
              const active = quantity === q;
              return (
                <button
                  key={q}
                  type="button"
                  onClick={() => setQuantity(q)}
                  style={{
                    flex: 1,
                    padding: '3px 0',
                    borderRadius: '4px',
                    fontSize: '9.5px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    border: active ? '1px solid #06b6d4' : '1px solid #242736',
                    backgroundColor: active ? 'rgba(6,182,212,0.18)' : '#0d101b',
                    color: active ? '#22d3ee' : '#94a3b8',
                  }}
                >
                  {q}
                </button>
              );
            })}
          </div>
        </div>

        {/* Tolerance Band Pills */}
        <div>
          <label style={labelStyle}>Tolerance Band</label>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: '3px', marginTop: '3px' }}>
            {tolOptions.map((t) => {
              const active = (result?.inputs?.tolerances || tolerances) === t.value || tolerances === t.value;
              const short = t.value.replace(' mm', '');
              return (
                <button
                  key={t.value}
                  type="button"
                  onClick={() => setTolerances(t.value)}
                  title={t.label}
                  style={{
                    padding: '4px 2px',
                    borderRadius: '4px',
                    fontSize: '9px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    border: active ? '1px solid #a855f7' : '1px solid #242736',
                    backgroundColor: active ? 'rgba(168,85,247,0.18)' : '#0d101b',
                    color: active ? '#e9d5ff' : '#94a3b8',
                  }}
                >
                  {short}
                </button>
              );
            })}
          </div>
        </div>

        {/* Surface Finish */}
        <div>
          <label style={labelStyle}>Surface Finish</label>
          <select
            value={surfaceFinish}
            onChange={(e) => setSurfaceFinish(e.target.value)}
            style={selectStyle}
          >
            {finishOptions.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </div>

        {/* Lead Time Tier */}
        <div>
          <label style={labelStyle}>Lead Time Tier</label>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '4px', marginTop: '3px' }}>
            {DEFAULT_LEAD_TIMES.map((lt) => {
              const active = leadTimeTier === lt.value;
              return (
                <button
                  key={lt.value}
                  type="button"
                  onClick={() => setLeadTimeTier(lt.value)}
                  style={{
                    padding: '4px 2px',
                    borderRadius: '4px',
                    fontSize: '9.5px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    border: active ? '1px solid #10b981' : '1px solid #242736',
                    backgroundColor: active ? 'rgba(16,185,129,0.18)' : '#0d101b',
                    color: active ? '#6ee7b7' : '#94a3b8',
                  }}
                >
                  {lt.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {error && (
        <div style={{ fontSize: '10px', color: '#f87171', padding: '5px 8px', backgroundColor: 'rgba(239,68,68,0.1)', borderRadius: '4px' }}>
          {error}
        </div>
      )}

      {/* Simulated Output */}
      {result && (
        <div style={{ borderTop: '1px solid #1e2235', paddingTop: '9px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', gap: '8px' }}>
            <div>
              <div style={{ fontSize: '9px', color: '#64748b', fontWeight: 700 }}>EST. TOTAL ({result.inputs.quantity} pcs)</div>
              <div style={{ fontSize: '20px', fontWeight: 800, color: '#f8fafc', lineHeight: 1.15 }}>
                {formatPrice(result.total_price_usd)}
              </div>
              <div style={{ fontSize: '10px', color: '#94a3b8', marginTop: '2px' }}>
                {formatPrice(result.unit_price_usd)} / unit • {result.estimated_lead_time_days}d lead
              </div>
            </div>
            {deltaUsd !== null && deltaUsd !== undefined && deltaPct !== null && deltaPct !== undefined && (
              <div
                title={`Compared against current quote (${formatPrice(result.baseline_quote_usd || 0)})`}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '3px',
                  fontSize: '9.5px',
                  fontWeight: 700,
                  padding: '3px 6px',
                  borderRadius: '5px',
                  color: deltaUsd <= 0 ? '#4ade80' : '#fbbf24',
                  backgroundColor: deltaUsd <= 0 ? 'rgba(34,197,94,0.12)' : 'rgba(245,158,11,0.12)',
                  border: `1px solid ${deltaUsd <= 0 ? 'rgba(34,197,94,0.35)' : 'rgba(245,158,11,0.35)'}`,
                }}
              >
                {deltaUsd <= 0 ? <TrendingDown size={11} /> : <TrendingUp size={11} />}
                <span>
                  {deltaUsd >= 0 ? '+' : ''}
                  {deltaPct.toFixed(1)}%
                </span>
              </div>
            )}
          </div>

          {/* Stacked Cost Bar */}
          {breakdownRows.length > 0 && (
            <div>
              <div style={{ display: 'flex', height: '7px', borderRadius: '99px', overflow: 'hidden', backgroundColor: '#1e2235' }}>
                {breakdownRows.map((row) => (
                  <div
                    key={row.key}
                    title={`${row.label}: ${formatPrice(row.unit)}/unit`}
                    style={{
                      width: `${Math.max((row.unit / barTotal) * 100, 1)}%`,
                      backgroundColor: row.color,
                    }}
                  />
                ))}
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '3px 10px', marginTop: '6px' }}>
                {breakdownRows.map((row) => (
                  <div key={row.key} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '9.5px' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: '#94a3b8' }}>
                      <span style={{ width: '6px', height: '6px', borderRadius: '50%', backgroundColor: row.color }} />
                      {row.label}
                    </span>
                    <span style={{ color: '#e2e8f0', fontWeight: 600 }}>{formatPrice(row.unit)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Quantity Price-Break Table */}
          {result.quantity_breaks?.length > 0 && (
            <div style={{ borderTop: '1px solid #1e2235', paddingTop: '6px' }}>
              <div style={{ fontSize: '8.5px', fontWeight: 700, color: '#64748b', letterSpacing: '0.5px', marginBottom: '4px' }}>
                PRICE BREAKS (CLICK TO APPLY)
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '38px 1fr 1fr 44px', fontSize: '8.5px', color: '#64748b', padding: '0 4px 2px', fontWeight: 700 }}>
                <span>QTY</span>
                <span style={{ textAlign: 'right' }}>UNIT</span>
                <span style={{ textAlign: 'right' }}>TOTAL</span>
                <span style={{ textAlign: 'right' }}>SAVE</span>
              </div>
              {result.quantity_breaks.map((qb) => {
                const isActive = qb.quantity === result.inputs.quantity;
                return (
                  <button
                    key={qb.quantity}
                    type="button"
                    onClick={() => setQuantity(qb.quantity)}
                    style={{
                      width: '100%',
                      display: 'grid',
                      gridTemplateColumns: '38px 1fr 1fr 44px',
                      alignItems: 'center',
                      padding: '4px',
                      borderRadius: '4px',
                      border: isActive ? '1px solid rgba(6,182,212,0.5)' : '1px solid transparent',
                      backgroundColor: isActive ? 'rgba(6,182,212,0.12)' : 'transparent',
                      color: isActive ? '#f8fafc' : '#cbd5e1',
                      fontSize: '9.5px',
                      cursor: 'pointer',
                    }}
                  >
                    <span style={{ textAlign: 'left', fontWeight: 700 }}>{qb.quantity}</span>
                    <span style={{ textAlign: 'right' }}>{formatPrice(qb.unit_price_usd)}</span>
                    <span style={{ textAlign: 'right', color: '#94a3b8' }}>{formatPrice(qb.total_price_usd)}</span>
                    <span style={{ textAlign: 'right', color: qb.savings_percent > 0 ? '#4ade80' : '#475569', fontWeight: 700 }}>
                      {qb.savings_percent > 0 ? `-${qb.savings_percent.toFixed(0)}%` : '—'}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          <div style={{ fontSize: '8.5px', color: '#475569', textAlign: 'center' }}>
            Estimate basis: {result.manufacturer_name} (read-only simulation)
          </div>
        </div>
      )}
    </div>
  );
};

const labelStyle: React.CSSProperties = {
  fontSize: '9px',
  fontWeight: 700,
  color: '#94a3b8',
  textTransform: 'uppercase',
  letterSpacing: '0.4px',
  display: 'block',
};

const selectStyle: React.CSSProperties = {
  width: '100%',
  marginTop: '3px',
  padding: '5px 7px',
  borderRadius: '5px',
  backgroundColor: '#0b0d14',
  border: '1px solid #242736',
  color: '#f8fafc',
  fontSize: '11px',
  outline: 'none',
};
