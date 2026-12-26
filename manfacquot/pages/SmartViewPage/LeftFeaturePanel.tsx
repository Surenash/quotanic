import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Crosshair,
  FileText,
  Folder,
  Layers,
  Search,
  Wrench,
} from 'lucide-react';
import { resolveMediaUrl } from '../../utils/api';
import { UnitSystem } from '../../types/types';
import {
  ActiveSelection,
  DFMWarning,
  FBMFeature,
  FBMOperation,
  FeatureCategoryId,
  FeatureDifficultyDetail,
  SetupPlanItem,
  StockAnalysis,
} from './types';
import {
  FEATURE_CATEGORIES,
  classifyFeatureCategory,
  formatPrimaryDimension,
  formatVolumeCm3,
  getDifficultyColor,
} from './featureUtils';

type LeftTab = 'features' | 'ops' | 'dfm' | 'files';
type FilterMode = 'all' | 'difficult' | 'tight' | 'risks';

interface LeftFeaturePanelProps {
  features: FBMFeature[];
  operations: FBMOperation[];
  warnings: DFMWarning[];
  difficultyByFeature: Record<string, FeatureDifficultyDetail>;
  mappedFeatureIds: Set<number>;
  activeSelection: ActiveSelection;
  highlightedFeatureIds: number[];
  onSelect: (selection: ActiveSelection, shouldFocus?: boolean) => void;
  onHoverFeature: (featureId: number | null) => void;
  userRole?: string;
  activeDesignId: string;
  onSwitchDesign: (designId: string) => void;
  quoteRequests: any[];
  internalDesigns: any[];
  customerDesigns: any[];
  unitSystem: UnitSystem;
  setupPlan: SetupPlanItem[];
  stockAnalysis?: StockAnalysis;
  checkedFeatureIds: Set<number>;
  onToggleFeatureCheck: (fid: number) => void;
  onToggleFeatureSetCheck: (fids: number[]) => void;
  onClearChecked: () => void;
  onFocusChecked: () => void;
}

export const LeftFeaturePanel: React.FC<LeftFeaturePanelProps> = ({
  features,
  operations,
  warnings,
  difficultyByFeature,
  mappedFeatureIds,
  activeSelection,
  highlightedFeatureIds,
  onSelect,
  onHoverFeature,
  userRole,
  activeDesignId,
  onSwitchDesign,
  quoteRequests,
  internalDesigns,
  customerDesigns,
  unitSystem,
  setupPlan,
  stockAnalysis,
  checkedFeatureIds,
  onToggleFeatureCheck,
  onToggleFeatureSetCheck,
  onClearChecked,
  onFocusChecked,
}) => {
  const [activeTab, setActiveTab] = useState<LeftTab>('features');
  const [searchQuery, setSearchQuery] = useState('');
  const [filterMode, setFilterMode] = useState<FilterMode>('all');
  const [setupsSectionOpen, setSetupsSectionOpen] = useState(true);
  const [expandedCategories, setExpandedCategories] = useState<Record<string, boolean>>({
    holes: true,
    pockets: true,
    slots: true,
    bosses: true,
    fillets: false,
    surfaces: true,
  });
  const [expandedSetups, setExpandedSetups] = useState<Record<number, boolean>>({ 1: true });
  const [expandedFolders, setExpandedFolders] = useState<Record<string, boolean>>({
    requests: true,
    internal: true,
    mydesigns: true,
  });

  const warningFeatureIdSet = useMemo(() => {
    const s = new Set<number>();
    warnings.forEach((w) => w.feature_ids?.forEach((id) => s.add(id)));
    return s;
  }, [warnings]);

  const filteredFeatures = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return features.filter((f) => {
      const fid = f.feature_id;
      const diff = difficultyByFeature[String(fid)];
      const score = diff?.score ?? f.complexity_rating ?? 3;
      const tol = String(f.tolerance || 'Standard').toLowerCase();
      const hasRisk = (f.risk_factors?.length || 0) > 0 || warningFeatureIdSet.has(fid);

      if (filterMode === 'difficult' && score < 5.0) return false;
      if (filterMode === 'tight' && tol === 'standard') return false;
      if (filterMode === 'risks' && !hasRisk) return false;

      if (q) {
        const hay = `${f.feature_type} #${fid} ${formatPrimaryDimension(f)} ${tol}`.toLowerCase();
        return hay.includes(q);
      }
      return true;
    });
  }, [features, searchQuery, filterMode, difficultyByFeature, warningFeatureIdSet]);

  const groupedByCategory = useMemo(() => {
    const map: Record<FeatureCategoryId, FBMFeature[]> = {
      holes: [],
      pockets: [],
      slots: [],
      bosses: [],
      fillets: [],
      surfaces: [],
    };
    for (const f of filteredFeatures) {
      map[classifyFeatureCategory(f.feature_type)].push(f);
    }
    return map;
  }, [filteredFeatures]);

  const operationsBySetup = useMemo(() => {
    const groups: Record<number, FBMOperation[]> = {};
    const q = searchQuery.trim().toLowerCase();
    for (const op of operations) {
      if (q) {
        const hay = `${op.operation_name} ${op.tool_type || ''} ${op.strategy || ''}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }
      const s = Number(op.setup_required || 1);
      if (!groups[s]) groups[s] = [];
      groups[s].push(op);
    }
    return Object.entries(groups)
      .map(([setup, ops]) => ({ setup: Number(setup), ops }))
      .sort((a, b) => a.setup - b.setup);
  }, [operations, searchQuery]);

  const toggleCategory = (id: string) => {
    setExpandedCategories((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const toggleSetup = (setup: number) => {
    setExpandedSetups((prev) => ({ ...prev, [setup]: !prev[setup] }));
  };

  const toggleFolder = (key: string) => {
    setExpandedFolders((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const renderSupportingLinks = (files?: string[]) => {
    if (!files || files.length === 0) return null;
    return (
      <div style={{ paddingLeft: '18px', display: 'flex', flexDirection: 'column', gap: '2px', marginTop: '2px' }}>
        {files.map((fileUrl, idx) => {
          const name = fileUrl.split('/').pop()?.split('?')[0] || `Attachment ${idx + 1}`;
          return (
            <button
              key={idx}
              type="button"
              onClick={() => {
                const resolved = resolveMediaUrl(fileUrl);
                if (resolved) window.open(resolved, '_blank');
              }}
              style={{
                background: 'none',
                border: 'none',
                color: '#94a3b8',
                fontSize: '10px',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                padding: '3px 6px',
                cursor: 'pointer',
                textAlign: 'left',
              }}
            >
              <FileText size={11} color="#38bdf8" />
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{name}</span>
            </button>
          );
        })}
      </div>
    );
  };

  return (
    <aside
      style={{
        width: '328px',
        flexShrink: 0,
        backgroundColor: '#0d0f17',
        borderRight: '1px solid #242736',
        display: 'flex',
        flexDirection: 'column',
        minHeight: 0,
      }}
    >
      {/* Tab Bar */}
      <div style={{ display: 'flex', backgroundColor: '#131622', borderBottom: '1px solid #242736' }}>
        {[
          { id: 'features' as LeftTab, label: 'FEATURES', icon: Layers, count: features.length },
          { id: 'ops' as LeftTab, label: 'CAM OPS', icon: Wrench, count: operations.length },
          { id: 'dfm' as LeftTab, label: 'DFM', icon: AlertTriangle, count: warnings.length, danger: warnings.some((w) => w.severity === 'high') },
          { id: 'files' as LeftTab, label: 'FILES', icon: Folder },
        ].map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              style={{
                flex: 1,
                padding: '10px 4px',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '3px',
                backgroundColor: active ? '#0d0f17' : 'transparent',
                border: 'none',
                borderBottom: active ? '2px solid #06b6d4' : '2px solid transparent',
                color: active ? '#f8fafc' : '#64748b',
                fontSize: '9px',
                fontWeight: 700,
                letterSpacing: '0.4px',
                cursor: 'pointer',
                position: 'relative',
              }}
            >
              <tab.icon size={13} color={active ? '#06b6d4' : tab.danger ? '#ef4444' : '#64748b'} />
              <span>{tab.label}</span>
              {typeof tab.count === 'number' && tab.count > 0 && (
                <span
                  style={{
                    position: 'absolute',
                    top: '4px',
                    right: '6px',
                    minWidth: '15px',
                    height: '15px',
                    padding: '0 4px',
                    borderRadius: '99px',
                    fontSize: '9px',
                    fontWeight: 700,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    backgroundColor: tab.danger ? '#ef4444' : active ? 'rgba(6,182,212,0.22)' : '#1e2235',
                    color: tab.danger ? '#fff' : active ? '#22d3ee' : '#94a3b8',
                  }}
                >
                  {tab.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Search & Quick Filters */}
      {(activeTab === 'features' || activeTab === 'ops') && (
        <div style={{ padding: '10px 10px 8px', borderBottom: '1px solid #1e2235', display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
            <Search size={12} color="#64748b" style={{ position: 'absolute', left: '9px', pointerEvents: 'none' }} />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={activeTab === 'features' ? 'Search feature, Ødim, #id...' : 'Search operation or tool...'}
              style={{
                width: '100%',
                backgroundColor: '#131622',
                border: '1px solid #242736',
                borderRadius: '6px',
                padding: '6px 8px 6px 28px',
                color: '#e2e8f0',
                fontSize: '11px',
                outline: 'none',
              }}
            />
          </div>
          {activeTab === 'features' && (
            <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
              {[
                { id: 'all' as FilterMode, label: 'All' },
                { id: 'difficult' as FilterMode, label: 'Difficult' },
                { id: 'tight' as FilterMode, label: 'Tight Tol.' },
                { id: 'risks' as FilterMode, label: 'With Risks' },
              ].map((pill) => {
                const active = filterMode === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    onClick={() => setFilterMode(pill.id)}
                    style={{
                      padding: '3px 8px',
                      borderRadius: '99px',
                      fontSize: '10px',
                      fontWeight: 600,
                      cursor: 'pointer',
                      border: active ? '1px solid #06b6d4' : '1px solid #242736',
                      backgroundColor: active ? 'rgba(6, 182, 212, 0.14)' : '#131622',
                      color: active ? '#22d3ee' : '#94a3b8',
                    }}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Multi-Select Action Bar */}
      {checkedFeatureIds.size > 0 && (
        <div
          style={{
            padding: '6px 10px',
            backgroundColor: 'rgba(250, 204, 21, 0.12)',
            borderBottom: '1px solid rgba(250, 204, 21, 0.3)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '6px',
            fontSize: '10px',
            color: '#fef08a',
            fontWeight: 700,
          }}
        >
          <span>{checkedFeatureIds.size} feature{checkedFeatureIds.size === 1 ? '' : 's'} checked</span>
          <div style={{ display: 'flex', gap: '4px' }}>
            <button
              type="button"
              onClick={onFocusChecked}
              style={{
                padding: '2px 7px',
                borderRadius: '4px',
                border: '1px solid rgba(250,204,21,0.5)',
                backgroundColor: 'rgba(250,204,21,0.2)',
                color: '#fef08a',
                fontSize: '9.5px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              Focus
            </button>
            <button
              type="button"
              onClick={onClearChecked}
              style={{
                padding: '2px 7px',
                borderRadius: '4px',
                border: '1px solid #334155',
                backgroundColor: '#131622',
                color: '#cbd5e1',
                fontSize: '9.5px',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Clear
            </button>
          </div>
        </div>
      )}

      {/* Scrollable Body */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '10px' }} className="sv-scrollbar">
        {/* --- FEATURES TAB (Setups + Categorized & Functional Tree) --- */}
        {activeTab === 'features' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {/* Collapsible Machining Setups Section */}
            {setupPlan.length > 0 && (
              <div
                style={{
                  border: '1px solid rgba(6,182,212,0.32)',
                  borderRadius: '8px',
                  backgroundColor: '#101624',
                  overflow: 'hidden',
                }}
              >
                <div
                  onClick={() => setSetupsSectionOpen((p) => !p)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    padding: '7px 9px',
                    cursor: 'pointer',
                    backgroundColor: 'rgba(6,182,212,0.08)',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '9.5px', fontWeight: 800, color: '#22d3ee', letterSpacing: '0.5px' }}>
                    {setupsSectionOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                    MACHINING SETUPS ({setupPlan.length})
                  </div>
                  {stockAnalysis && (
                    <span style={{ fontSize: '9px', fontWeight: 700, color: '#bae6fd' }}>
                      Cut: {formatVolumeCm3(stockAnalysis.total_cut_volume_cm3, unitSystem)}
                    </span>
                  )}
                </div>
                {setupsSectionOpen && (
                  <div style={{ borderTop: '1px solid rgba(6,182,212,0.18)', display: 'flex', flexDirection: 'column' }}>
                    {setupPlan.map((s) => {
                      const fids = s.feature_ids || [];
                      const allChecked = fids.length > 0 && fids.every((id) => checkedFeatureIds.has(id));
                      const someChecked = fids.some((id) => checkedFeatureIds.has(id));
                      const isActive =
                        activeSelection?.kind === 'setup' && activeSelection.setup.setup_id === s.setup_id;
                      return (
                        <div
                          key={s.setup_id}
                          onClick={() => onSelect({ kind: 'setup', setup: s, featureIds: fids }, fids.length > 0)}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '7px',
                            padding: '6px 9px',
                            borderBottom: '1px solid rgba(255,255,255,0.03)',
                            cursor: 'pointer',
                            backgroundColor: isActive ? 'rgba(6,182,212,0.14)' : 'transparent',
                            borderLeft: isActive ? '2px solid #22d3ee' : '2px solid transparent',
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={allChecked}
                            ref={(el) => {
                              if (el) el.indeterminate = !allChecked && someChecked;
                            }}
                            onChange={(e) => {
                              e.stopPropagation();
                              onToggleFeatureSetCheck(fids);
                            }}
                            onClick={(e) => e.stopPropagation()}
                            style={{ accentColor: '#facc15', cursor: 'pointer', margin: 0, flexShrink: 0 }}
                          />
                          <div style={{ minWidth: 0, flex: 1 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '10.5px', fontWeight: 700, color: '#f1f5f9', minWidth: 0 }}>
                              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                {s.name && s.name.startsWith('Setup') ? s.name : `Setup ${s.setup_number}`}
                              </span>
                              <span style={{ fontSize: '8.5px', fontWeight: 700, padding: '1px 5px', borderRadius: '4px', backgroundColor: 'rgba(56,189,248,0.15)', color: '#7dd3fc', flexShrink: 0 }}>
                                {s.axis_label}
                              </span>
                            </div>
                            <div style={{ fontSize: '9px', color: '#94a3b8', marginTop: '1px' }}>
                              {s.feature_count} feat · Cut {formatVolumeCm3(s.cut_volume_cm3, unitSystem)} · {s.estimated_time_minutes.toFixed(1)}m
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {features.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '32px 16px', color: '#64748b', fontSize: '12px' }}>
                No FBM features extracted for this geometry yet. Upload a STEP/IGES file for full feature recognition.
              </div>
            ) : filteredFeatures.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px 12px', color: '#64748b', fontSize: '11px' }}>
                No features match the active filter.
              </div>
            ) : (
              FEATURE_CATEGORIES.map((cat) => {
                const items = groupedByCategory[cat.id];
                if (items.length === 0) return null;
                const isExpanded = Boolean(expandedCategories[cat.id]);
                const fids = items.map((f) => f.feature_id);
                const allChecked = fids.length > 0 && fids.every((id) => checkedFeatureIds.has(id));
                const someChecked = fids.some((id) => checkedFeatureIds.has(id));
                const avgDiff =
                  items.reduce(
                    (sum, f) => sum + (difficultyByFeature[String(f.feature_id)]?.score ?? f.complexity_rating ?? 3),
                    0
                  ) / items.length;
                const isCatActive = activeSelection?.kind === 'category' && activeSelection.categoryId === cat.id;

                return (
                  <div
                    key={cat.id}
                    style={{
                      border: isCatActive ? `1px solid ${cat.color}` : '1px solid #1e2235',
                      borderRadius: '8px',
                      backgroundColor: '#111420',
                      overflow: 'hidden',
                    }}
                  >
                    {/* Category Header */}
                    <div
                      onClick={() => toggleCategory(cat.id)}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '8px 8px',
                        cursor: 'pointer',
                        backgroundColor: isCatActive ? 'rgba(255,255,255,0.04)' : 'rgba(255,255,255,0.015)',
                        gap: '6px',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px', minWidth: 0, flex: 1 }}>
                        <input
                          type="checkbox"
                          checked={allChecked}
                          ref={(el) => {
                            if (el) el.indeterminate = !allChecked && someChecked;
                          }}
                          onChange={(e) => {
                            e.stopPropagation();
                            onToggleFeatureSetCheck(fids);
                          }}
                          onClick={(e) => e.stopPropagation()}
                          style={{ accentColor: '#facc15', cursor: 'pointer', margin: 0, flexShrink: 0 }}
                        />
                        {isExpanded ? <ChevronDown size={13} color="#94a3b8" /> : <ChevronRight size={13} color="#94a3b8" />}
                        <span style={{ width: '8px', height: '8px', borderRadius: '50%', backgroundColor: cat.color, flexShrink: 0 }} />
                        <span style={{ fontSize: '11px', fontWeight: 700, color: '#f1f5f9', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {cat.label}
                        </span>
                        <span style={{ fontSize: '10px', color: '#64748b', fontWeight: 600 }}>({items.length})</span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexShrink: 0 }}>
                        <span
                          title={`Category average difficulty: ${avgDiff.toFixed(1)}/10`}
                          style={{
                            fontSize: '9px',
                            fontWeight: 700,
                            padding: '1px 5px',
                            borderRadius: '4px',
                            color: getDifficultyColor(avgDiff),
                            backgroundColor: 'rgba(255,255,255,0.05)',
                          }}
                        >
                          {avgDiff.toFixed(1)}
                        </span>
                        <button
                          type="button"
                          title={`Highlight all ${items.length} ${cat.shortLabel} in 3D`}
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelect({ kind: 'category', categoryId: cat.id, featureIds: fids }, true);
                          }}
                          style={{
                            background: isCatActive ? cat.color : 'rgba(255,255,255,0.06)',
                            color: isCatActive ? '#05070e' : '#cbd5e1',
                            border: 'none',
                            borderRadius: '4px',
                            padding: '3px 5px',
                            cursor: 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                          }}
                        >
                          <Crosshair size={11} />
                        </button>
                      </div>
                    </div>

                    {/* Category Feature Rows */}
                    {isExpanded && (
                      <div style={{ borderTop: '1px solid #1e2235', maxHeight: '260px', overflowY: 'auto' }} className="sv-scrollbar">
                        {items.map((f) => {
                          const fid = f.feature_id;
                          const diff = difficultyByFeature[String(fid)];
                          const diffScore = diff?.score ?? f.complexity_rating ?? 3;
                          const isChecked = checkedFeatureIds.has(fid);
                          const isSelected =
                            (activeSelection?.kind === 'feature' && activeSelection.featureId === fid) ||
                            highlightedFeatureIds.includes(fid);
                          const isPrimarySelected =
                            activeSelection?.kind === 'feature' && activeSelection.featureId === fid;
                          const isMapped = mappedFeatureIds.has(fid);
                          const tol = String(f.tolerance || 'Standard');
                          const isTight = tol.toLowerCase() !== 'standard';
                          const hasRisk = (f.risk_factors?.length || 0) > 0 || warningFeatureIdSet.has(fid);

                          return (
                            <div
                              key={fid}
                              onClick={() => onSelect({ kind: 'feature', featureId: fid }, true)}
                              onMouseEnter={() => isMapped && onHoverFeature(fid)}
                              onMouseLeave={() => onHoverFeature(null)}
                              style={{
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'space-between',
                                padding: '6px 9px',
                                cursor: 'pointer',
                                borderBottom: '1px solid rgba(255,255,255,0.025)',
                                backgroundColor: isPrimarySelected || isChecked
                                  ? 'rgba(250, 204, 21, 0.14)'
                                  : isSelected
                                    ? 'rgba(250, 204, 21, 0.06)'
                                    : 'transparent',
                                borderLeft: isPrimarySelected || isChecked ? '2px solid #facc15' : '2px solid transparent',
                                gap: '6px',
                              }}
                            >
                              <input
                                type="checkbox"
                                checked={isChecked}
                                onChange={(e) => {
                                  e.stopPropagation();
                                  onToggleFeatureCheck(fid);
                                }}
                                onClick={(e) => e.stopPropagation()}
                                style={{ accentColor: '#facc15', cursor: 'pointer', margin: 0, flexShrink: 0 }}
                              />
                              <div style={{ minWidth: 0, flex: 1 }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '11px', fontWeight: isPrimarySelected ? 700 : 500, color: isPrimarySelected ? '#fef08a' : '#e2e8f0' }}>
                                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                    {f.feature_type} #{fid}
                                  </span>
                                  {hasRisk && <AlertTriangle size={10} color="#f59e0b" style={{ flexShrink: 0 }} />}
                                </div>
                                <div style={{ fontSize: '10px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '6px', marginTop: '1px' }}>
                                  <span>{formatPrimaryDimension(f, unitSystem)}</span>
                                  {isTight && (
                                    <span style={{ color: '#c084fc', fontWeight: 700 }}>{tol}</span>
                                  )}
                                  {!isMapped && (
                                    <span title="No direct 3D face mapping" style={{ color: '#475569', fontSize: '9px' }}>• 2D only</span>
                                  )}
                                </div>
                              </div>
                              <span
                                title={`Difficulty ${diffScore.toFixed(1)}/10 (${diff?.level || 'Moderate'})`}
                                style={{
                                  fontSize: '10px',
                                  fontWeight: 700,
                                  padding: '1px 6px',
                                  borderRadius: '4px',
                                  color: getDifficultyColor(diffScore),
                                  border: `1px solid ${getDifficultyColor(diffScore)}33`,
                                  backgroundColor: `${getDifficultyColor(diffScore)}15`,
                                  flexShrink: 0,
                                }}
                              >
                                {diffScore.toFixed(1)}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* --- CAM OPS TAB (Grouped by Setup) --- */}
        {activeTab === 'ops' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {operationsBySetup.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '32px 16px', color: '#64748b', fontSize: '12px' }}>
                No machining operations generated.
              </div>
            ) : (
              operationsBySetup.map(({ setup, ops }) => {
                const isOpen = expandedSetups[setup] ?? true;
                const setupMins = ops.reduce((sum, op) => sum + Number(op.estimated_time || 0), 0);
                return (
                  <div key={setup} style={{ border: '1px solid #1e2235', borderRadius: '8px', backgroundColor: '#111420', overflow: 'hidden' }}>
                    <div
                      onClick={() => toggleSetup(setup)}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '8px 10px',
                        cursor: 'pointer',
                        backgroundColor: 'rgba(255,255,255,0.025)',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#f8fafc', fontSize: '11px', fontWeight: 700 }}>
                        {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                        SETUP {setup} ({ops.length} ops)
                      </div>
                      <span style={{ fontSize: '10px', color: '#22d3ee', fontWeight: 600 }}>{setupMins.toFixed(1)} min</span>
                    </div>
                    {isOpen && (
                      <div style={{ borderTop: '1px solid #1e2235' }}>
                        {ops.map((op) => {
                          const fids =
                            Array.isArray(op.feature_ids) && op.feature_ids.length > 0
                              ? op.feature_ids
                              : typeof op.feature_id === 'number'
                                ? [op.feature_id]
                                : [];
                          const allChecked = fids.length > 0 && fids.every((id) => checkedFeatureIds.has(id));
                          const someChecked = fids.some((id) => checkedFeatureIds.has(id));
                          const isSelected =
                            activeSelection?.kind === 'operation' && activeSelection.operationId === op.operation_id;
                          return (
                            <div
                              key={op.operation_id}
                              onClick={() => onSelect({ kind: 'operation', operationId: op.operation_id, featureIds: fids }, fids.length > 0)}
                              style={{
                                padding: '8px 10px',
                                borderBottom: '1px solid rgba(255,255,255,0.03)',
                                cursor: 'pointer',
                                backgroundColor: isSelected ? 'rgba(250, 204, 21, 0.12)' : 'transparent',
                                borderLeft: isSelected ? '2px solid #facc15' : '2px solid transparent',
                              }}
                            >
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', fontWeight: 600, color: isSelected ? '#fef08a' : '#e2e8f0' }}>
                                {fids.length > 0 && (
                                  <input
                                    type="checkbox"
                                    checked={allChecked}
                                    ref={(el) => {
                                      if (el) el.indeterminate = !allChecked && someChecked;
                                    }}
                                    onChange={(e) => {
                                      e.stopPropagation();
                                      onToggleFeatureSetCheck(fids);
                                    }}
                                    onClick={(e) => e.stopPropagation()}
                                    style={{ accentColor: '#facc15', cursor: 'pointer', margin: 0, flexShrink: 0 }}
                                  />
                                )}
                                <Wrench size={11} color="#a855f7" style={{ flexShrink: 0 }} />
                                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{op.operation_name}</span>
                              </div>
                              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '5px', marginTop: '4px', fontSize: '9px', color: '#94a3b8' }}>
                                <span style={{ background: '#181c2c', padding: '1px 5px', borderRadius: '3px' }}>
                                  Ø{Number(op.tool_diameter || 0).toFixed(1)}mm {op.tool_type}
                                </span>
                                {op.strategy && (
                                  <span style={{ background: '#181c2c', padding: '1px 5px', borderRadius: '3px', color: '#38bdf8' }}>
                                    {op.strategy}
                                  </span>
                                )}
                                <span style={{ background: '#181c2c', padding: '1px 5px', borderRadius: '3px', color: '#34d399' }}>
                                  {Number(op.estimated_time || 0).toFixed(1)}m
                                </span>
                                {fids.length > 0 && (
                                  <span style={{ background: 'rgba(250,204,21,0.1)', padding: '1px 5px', borderRadius: '3px', color: '#facc15' }}>
                                    {fids.length} feat.
                                  </span>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* --- DFM WARNINGS TAB --- */}
        {activeTab === 'dfm' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {warnings.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '36px 16px', backgroundColor: 'rgba(34,197,94,0.05)', borderRadius: '8px', border: '1px solid rgba(34,197,94,0.18)' }}>
                <CheckCircle2 size={28} color="#22c55e" style={{ marginBottom: '8px' }} />
                <div style={{ fontSize: '12px', fontWeight: 700, color: '#f1f5f9' }}>No Critical DFM Warnings</div>
                <div style={{ fontSize: '11px', color: '#94a3b8', marginTop: '4px' }}>Standard machining rules apply across analyzed geometry.</div>
              </div>
            ) : (
              warnings.map((w) => {
                const isHigh = w.severity === 'high';
                const color = isHigh ? '#ef4444' : w.severity === 'medium' ? '#f59e0b' : '#3b82f6';
                const isActive = activeSelection?.kind === 'warning' && activeSelection.warningId === w.id;
                const fids = w.feature_ids || [];
                const allChecked = fids.length > 0 && fids.every((id) => checkedFeatureIds.has(id));
                const someChecked = fids.some((id) => checkedFeatureIds.has(id));
                return (
                  <div
                    key={w.id}
                    onClick={() =>
                      fids.length > 0 &&
                      onSelect({ kind: 'warning', warningId: w.id, title: w.title, featureIds: fids }, true)
                    }
                    style={{
                      padding: '10px',
                      borderRadius: '6px',
                      backgroundColor: isActive ? `${color}22` : `${color}0f`,
                      border: `1px solid ${isActive ? color : `${color}33`}`,
                      borderLeft: `3px solid ${color}`,
                      cursor: fids.length > 0 ? 'pointer' : 'default',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '6px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0 }}>
                        {fids.length > 0 && (
                          <input
                            type="checkbox"
                            checked={allChecked}
                            ref={(el) => {
                              if (el) el.indeterminate = !allChecked && someChecked;
                            }}
                            onChange={(e) => {
                              e.stopPropagation();
                              onToggleFeatureSetCheck(fids);
                            }}
                            onClick={(e) => e.stopPropagation()}
                            style={{ accentColor: '#facc15', cursor: 'pointer', margin: 0, flexShrink: 0 }}
                          />
                        )}
                        <span style={{ fontSize: '11px', fontWeight: 700, color: '#f8fafc' }}>{w.title}</span>
                      </div>
                      <span style={{ fontSize: '9px', fontWeight: 700, textTransform: 'uppercase', color, padding: '1px 5px', borderRadius: '4px', backgroundColor: `${color}20`, flexShrink: 0 }}>
                        {w.severity}
                      </span>
                    </div>
                    {w.metric_label && (
                      <div style={{ marginTop: '4px' }}>
                        <span
                          style={{
                            fontSize: '9px',
                            fontWeight: 700,
                            padding: '2px 6px',
                            borderRadius: '4px',
                            color: '#e2e8f0',
                            backgroundColor: 'rgba(15, 23, 42, 0.75)',
                            border: `1px solid ${color}55`,
                          }}
                        >
                          {w.metric_label}
                        </span>
                      </div>
                    )}
                    <div style={{ fontSize: '10px', color: '#cbd5e1', marginTop: '4px', lineHeight: 1.4 }}>{w.description}</div>
                    {w.recommendation && (
                      <div style={{ fontSize: '10px', color: '#94a3b8', marginTop: '5px', fontStyle: 'italic' }}>
                        Tip: {w.recommendation}
                      </div>
                    )}
                    {fids.length > 0 && (
                      <div style={{ marginTop: '6px', display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '10px', fontWeight: 700, color }}>
                        <Crosshair size={10} /> Highlight {fids.length} feature{fids.length === 1 ? '' : 's'}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* --- FILES TAB (Role-aware Explorer) --- */}
        {activeTab === 'files' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {userRole === 'manufacturer' ? (
              <>
                <div>
                  <div
                    onClick={() => toggleFolder('requests')}
                    style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 4px', cursor: 'pointer', fontSize: '11px', fontWeight: 700, color: '#f8fafc' }}
                  >
                    {expandedFolders.requests ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                    <Folder size={13} color="#facc15" /> QUOTE REQUESTS ({quoteRequests.filter((q) => !q.is_internal).length})
                  </div>
                  {expandedFolders.requests && (
                    <div style={{ paddingLeft: '14px', display: 'flex', flexDirection: 'column', gap: '2px' }}>
                      {quoteRequests.filter((q) => !q.is_internal).map((q) => {
                        const active = q.design === activeDesignId;
                        return (
                          <button
                            key={q.id}
                            type="button"
                            onClick={() => onSwitchDesign(q.design)}
                            style={{
                              background: active ? 'rgba(6,182,212,0.14)' : 'transparent',
                              border: active ? '1px solid rgba(6,182,212,0.35)' : '1px solid transparent',
                              borderRadius: '5px',
                              padding: '5px 8px',
                              color: active ? '#22d3ee' : '#cbd5e1',
                              fontSize: '11px',
                              display: 'flex',
                              justifyContent: 'space-between',
                              alignItems: 'center',
                              cursor: 'pointer',
                              textAlign: 'left',
                            }}
                          >
                            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{q.design_name || 'Design'}</span>
                            <span style={{ fontSize: '9px', color: '#64748b' }}>{q.design_material || ''}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div>
                  <div
                    onClick={() => toggleFolder('internal')}
                    style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 4px', cursor: 'pointer', fontSize: '11px', fontWeight: 700, color: '#f8fafc' }}
                  >
                    {expandedFolders.internal ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                    <Folder size={13} color="#a855f7" /> INTERNAL PARTS ({internalDesigns.filter((d) => d.is_internal).length})
                  </div>
                  {expandedFolders.internal && (
                    <div style={{ paddingLeft: '14px', display: 'flex', flexDirection: 'column', gap: '2px' }}>
                      {internalDesigns.filter((d) => d.is_internal).map((d) => {
                        const active = d.id === activeDesignId;
                        return (
                          <div key={d.id}>
                            <button
                              type="button"
                              onClick={() => onSwitchDesign(d.id)}
                              style={{
                                width: '100%',
                                background: active ? 'rgba(6,182,212,0.14)' : 'transparent',
                                border: active ? '1px solid rgba(6,182,212,0.35)' : '1px solid transparent',
                                borderRadius: '5px',
                                padding: '5px 8px',
                                color: active ? '#22d3ee' : '#cbd5e1',
                                fontSize: '11px',
                                cursor: 'pointer',
                                textAlign: 'left',
                              }}
                            >
                              {d.design_name}
                            </button>
                            {renderSupportingLinks(d.supporting_files)}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div>
                <div
                  onClick={() => toggleFolder('mydesigns')}
                  style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '5px 4px', cursor: 'pointer', fontSize: '11px', fontWeight: 700, color: '#f8fafc' }}
                >
                  {expandedFolders.mydesigns ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                  <Folder size={13} color="#06b6d4" /> MY DESIGNS ({customerDesigns.length})
                </div>
                {expandedFolders.mydesigns && (
                  <div style={{ paddingLeft: '14px', display: 'flex', flexDirection: 'column', gap: '3px' }}>
                    {customerDesigns.map((d) => {
                      const active = d.id === activeDesignId;
                      return (
                        <div key={d.id}>
                          <button
                            type="button"
                            onClick={() => onSwitchDesign(d.id)}
                            style={{
                              width: '100%',
                              background: active ? 'rgba(6,182,212,0.14)' : 'transparent',
                              border: active ? '1px solid rgba(6,182,212,0.35)' : '1px solid transparent',
                              borderRadius: '5px',
                              padding: '5px 8px',
                              color: active ? '#22d3ee' : '#cbd5e1',
                              fontSize: '11px',
                              display: 'flex',
                              justifyContent: 'space-between',
                              alignItems: 'center',
                              cursor: 'pointer',
                              textAlign: 'left',
                            }}
                          >
                            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{d.design_name}</span>
                            <span style={{ fontSize: '9px', color: '#64748b' }}>{d.material || ''}</span>
                          </button>
                          {renderSupportingLinks(d.supporting_files)}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};
