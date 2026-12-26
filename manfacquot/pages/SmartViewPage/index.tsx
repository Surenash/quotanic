import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Box,
  Crosshair,
  Eye,
  Package,
  PenTool,
  Ruler,
  Scissors,
  Trash2,
  X,
} from 'lucide-react';
import { api, resolveMediaUrl } from '../../utils/api';
import { useAuth } from '../../contexts/AuthContext';
import { useCurrency } from '../../utils/currency';
import Viewer, { ErrorBoundary } from '../../components/Viewer';
import CtaButton from '../../components/CtaButton';
import {
  CameraFocusTarget,
  FeatureMeshMap,
  MeasurementItem,
  MeasurementPoint,
  SectionPlaneState,
  SupportedExtensions,
  UnitSystem,
  ViewPreset,
  ViewerColorMode,
} from '../../types/types';
import {
  ActiveSelection,
  FBMFeature,
  FBMOperation,
  FBMPattern,
  ManufacturingIntelligence,
  SmartViewDesign,
} from './types';
import {
  CATEGORY_MAP,
  classifyFeatureCategory,
  computeCombinedFocusTarget,
  formatArea,
  formatLength,
  formatPrimaryDimension,
  formatSurfaceAreaCm2,
  formatVolumeCm3,
  formatWeightG,
  getDifficultyColor,
} from './featureUtils';
import { LeftFeaturePanel } from './LeftFeaturePanel';
import { FeatureDetailDrawer } from './FeatureDetailDrawer';
import { RightInsightsPanel } from './RightInsightsPanel';

const SmartViewPage: React.FC = () => {
  const { designId = '' } = useParams<{ designId: string }>();
  const [searchParams] = useSearchParams();
  const initialQuoteId = searchParams.get('quoteId');
  const navigate = useNavigate();
  const { user } = useAuth();
  const { formatPrice } = useCurrency();

  // --- DATA STATE ---
  const [activeDesignId, setActiveDesignId] = useState(designId);
  const [design, setDesign] = useState<SmartViewDesign | null>(null);
  const [fbmData, setFbmData] = useState<any>(null);
  const [intelligence, setIntelligence] = useState<ManufacturingIntelligence>({});
  const [quotes, setQuotes] = useState<any[]>([]);
  const [featureMap, setFeatureMap] = useState<FeatureMeshMap | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Explorer lists
  const [quoteRequests, setQuoteRequests] = useState<any[]>([]);
  const [internalDesigns, setInternalDesigns] = useState<any[]>([]);
  const [customerDesigns, setCustomerDesigns] = useState<any[]>([]);

  // --- INTERACTION STATE ---
  const [activeSelection, setActiveSelection] = useState<ActiveSelection>(null);
  const [hoveredFeatureId, setHoveredFeatureId] = useState<number | null>(null);
  const [colorMode, setColorMode] = useState<ViewerColorMode>('standard');
  const [xrayMode, setXrayMode] = useState(false);
  const [drawerExpanded, setDrawerExpanded] = useState(true);
  const [view, setView] = useState<ViewPreset>(ViewPreset.ISO);
  const [isViewLocked, setIsViewLocked] = useState(false);
  const [focusTarget, setFocusTarget] = useState<CameraFocusTarget | null>(null);
  // Tier 1 CAD tool state
  const [unitSystem, setUnitSystem] = useState<UnitSystem>('mm');
  const [showEdges, setShowEdges] = useState(true);
  const [showStockBox, setShowStockBox] = useState(false);
  const [sectionPlane, setSectionPlane] = useState<SectionPlaneState>({
    enabled: false,
    axis: 'z',
    position: 0.5,
    flipped: false,
  });
  const [measureMode, setMeasureMode] = useState(false);
  const [measurements, setMeasurements] = useState<MeasurementItem[]>([]);
  const [pendingMeasurePoint, setPendingMeasurePoint] = useState<MeasurementPoint | null>(null);
  const [checkedFeatureIds, setCheckedFeatureIds] = useState<Set<number>>(new Set());
  const focusKeyRef = useRef(0);
  const latestRequestRef = useRef(0);

  useEffect(() => {
    setActiveDesignId(designId);
  }, [designId]);

  // Role-aware file explorer list
  useEffect(() => {
    let active = true;
    const loadLists = async () => {
      try {
        if (user?.role === 'manufacturer') {
          const [reqs, internals] = await Promise.all([
            api.getQuoteRequests().catch(() => []),
            api.getDesigns().catch(() => []),
          ]);
          if (active) {
            setQuoteRequests(Array.isArray(reqs) ? reqs : []);
            setInternalDesigns(Array.isArray(internals) ? internals : []);
          }
        } else {
          const designsList = await api.getDesigns().catch(() => []);
          if (active) setCustomerDesigns(Array.isArray(designsList) ? designsList : []);
        }
      } catch {
        // Non-blocking explorer list
      }
    };
    loadLists();
    return () => {
      active = false;
    };
  }, [user?.role]);

  // Load design + FBM analysis + intelligence + quotes + feature mesh JSON sidecar
  const fetchDesignBundle = useCallback(async (id: string) => {
    if (!id) return;
    const reqId = ++latestRequestRef.current;
    setLoading(true);
    setError('');
    setActiveSelection(null);
    setHoveredFeatureId(null);
    setFocusTarget(null);
    setFeatureMap(null);
    setMeasureMode(false);
    setMeasurements([]);
    setPendingMeasurePoint(null);
    setCheckedFeatureIds(new Set());
    setSectionPlane((prev) => ({ ...prev, enabled: false }));

    try {
      const [designRes, fbmRes, intelRes, quotesRes] = await Promise.all([
        api.getDesignById(id),
        api.getFBMAnalysis(id).catch(() => null),
        api.getFBMIntelligence(id).catch(() => null),
        api.getDesignQuotes(id).catch(() => []),
      ]);

      if (reqId !== latestRequestRef.current) return;

      const resolvedFbm =
        fbmRes?.fbm_analysis || fbmRes?.geometric_data || designRes?.geometric_data || null;
      const resolvedIntel: ManufacturingIntelligence =
        intelRes?.intelligence_report ||
        resolvedFbm?.manufacturing_intelligence ||
        designRes?.geometric_data?.manufacturing_intelligence ||
        {};

      setDesign(designRes);
      setFbmData(resolvedFbm);
      setIntelligence(resolvedIntel || {});
      setQuotes(Array.isArray(quotesRes) ? quotesRes : []);
      setLoading(false);

      // Load optional triangle-to-feature JSON sidecar asynchronously
      const mapUrl = resolveMediaUrl(designRes?.feature_map_url);
      if (mapUrl) {
        fetch(mapUrl)
          .then((r) => (r.ok ? r.json() : null))
          .then((json: FeatureMeshMap | null) => {
            if (reqId === latestRequestRef.current && json?.features) {
              setFeatureMap(json);
            }
          })
          .catch(() => {
            // Keep viewer functional without feature map
          });
      }
    } catch (err: any) {
      if (reqId !== latestRequestRef.current) return;
      setError(err?.message || 'Failed to load Smart View engineering data.');
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeDesignId) {
      fetchDesignBundle(activeDesignId);
    }
  }, [activeDesignId, fetchDesignBundle]);

  // --- DERIVED DATA ---
  const features: FBMFeature[] = useMemo(
    () => (Array.isArray(fbmData?.fbm_features) ? fbmData.fbm_features : []),
    [fbmData]
  );
  const operations: FBMOperation[] = useMemo(
    () => (Array.isArray(fbmData?.fbm_operations) ? fbmData.fbm_operations : []),
    [fbmData]
  );
  const patterns: FBMPattern[] = useMemo(
    () => (Array.isArray(fbmData?.fbm_patterns) ? fbmData.fbm_patterns : []),
    [fbmData]
  );
  const difficultyByFeature = useMemo(
    () => intelligence?.manufacturing_difficulty?.per_feature_difficulty || {},
    [intelligence]
  );
  const warnings = useMemo(
    () => intelligence?.manufacturing_difficulty?.dfm_warnings || [],
    [intelligence]
  );
  const criticalDimensions = useMemo(
    () => intelligence?.quality_planning?.critical_dimensions || [],
    [intelligence]
  );
  const setupPlan = useMemo(
    () => (Array.isArray(intelligence?.setup_plan) ? intelligence.setup_plan : []),
    [intelligence]
  );
  const stockAnalysis = intelligence?.stock_analysis;

  const mappedFeatureIds = useMemo(() => {
    const s = new Set<number>();
    if (featureMap?.features) {
      Object.keys(featureMap.features).forEach((k) => {
        const n = parseInt(k, 10);
        if (Number.isFinite(n)) s.add(n);
      });
    }
    return s;
  }, [featureMap]);

  const featureCategoryColors = useMemo(() => {
    const map: Record<number, string> = {};
    features.forEach((f) => {
      map[f.feature_id] = CATEGORY_MAP[classifyFeatureCategory(f.feature_type)].color;
    });
    return map;
  }, [features]);

  const featureDifficultyMap = useMemo(() => {
    const map: Record<number, number> = {};
    features.forEach((f) => {
      map[f.feature_id] = difficultyByFeature[String(f.feature_id)]?.score ?? f.complexity_rating ?? 3;
    });
    return map;
  }, [features, difficultyByFeature]);

  const highlightedFeatureIds = useMemo(() => {
    if (checkedFeatureIds.size > 0) {
      return Array.from(checkedFeatureIds);
    }
    if (!activeSelection) return [];
    if (activeSelection.kind === 'feature') return [activeSelection.featureId];
    return activeSelection.featureIds || [];
  }, [activeSelection, checkedFeatureIds]);

  const activeSingleFeature = useMemo(() => {
    if (activeSelection?.kind !== 'feature') return null;
    return features.find((f) => f.feature_id === activeSelection.featureId) || null;
  }, [activeSelection, features]);

  const hoveredFeature = useMemo(
    () => (hoveredFeatureId !== null ? features.find((f) => f.feature_id === hoveredFeatureId) || null : null),
    [hoveredFeatureId, features]
  );

  const handleToggleFeatureCheck = useCallback((fid: number) => {
    setCheckedFeatureIds((prev) => {
      const next = new Set(prev);
      if (next.has(fid)) next.delete(fid);
      else next.add(fid);
      return next;
    });
  }, []);

  const handleToggleFeatureSetCheck = useCallback((fids: number[]) => {
    if (!fids.length) return;
    setCheckedFeatureIds((prev) => {
      const next = new Set(prev);
      const allIn = fids.every((id) => next.has(id));
      if (allIn) fids.forEach((id) => next.delete(id));
      else fids.forEach((id) => next.add(id));
      return next;
    });
  }, []);

  const handleClearChecked = useCallback(() => {
    setCheckedFeatureIds(new Set());
  }, []);

  const handleFocusChecked = useCallback(() => {
    const ids = Array.from(checkedFeatureIds);
    const target = computeCombinedFocusTarget(ids, featureMap, ++focusKeyRef.current);
    if (target) {
      setIsViewLocked(false);
      setFocusTarget(target);
    }
  }, [checkedFeatureIds, featureMap]);

  const handleMeasurePointClick = useCallback((pt: MeasurementPoint) => {
    setPendingMeasurePoint((prev) => {
      if (!prev) return pt;
      const dx = pt[0] - prev[0];
      const dy = pt[1] - prev[1];
      const dz = pt[2] - prev[2];
      const distanceMm = Math.sqrt(dx * dx + dy * dy + dz * dz);
      const item: MeasurementItem = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        p1: prev,
        p2: pt,
        distanceMm,
        dx: Math.abs(dx),
        dy: Math.abs(dy),
        dz: Math.abs(dz),
      };
      setMeasurements((curr) => [...curr, item]);
      return null;
    });
  }, []);

  const handleRemoveMeasurement = useCallback((id: string) => {
    setMeasurements((prev) => prev.filter((m) => m.id !== id));
  }, []);

  const handleSelect = useCallback(
    (selection: ActiveSelection, shouldFocus = false) => {
      setActiveSelection(selection);
      if (selection) setDrawerExpanded(true);
      if (shouldFocus && selection) {
        const ids = selection.kind === 'feature' ? [selection.featureId] : selection.featureIds;
        const target = computeCombinedFocusTarget(ids, featureMap, ++focusKeyRef.current);
        if (target) {
          setIsViewLocked(false);
          setFocusTarget(target);
        }
      }
    },
    [featureMap]
  );

  const handleViewerClick = useCallback((featureId: number | null) => {
    if (featureId === null) {
      setActiveSelection(null);
      return;
    }
    setActiveSelection({ kind: 'feature', featureId });
    setDrawerExpanded(true);
  }, []);

  const handleSwitchDesign = useCallback(
    (newId: string) => {
      if (!newId || newId === activeDesignId) return;
      navigate(`/smart-view/${newId}`);
    },
    [activeDesignId, navigate]
  );

  const modelUrl = useMemo(() => {
    const rawExt = design?.s3_file_key?.split('.').pop()?.toLowerCase() || '';
    const fallback = ['stl', 'obj', 'gltf', 'glb'].includes(rawExt) ? design?.s3_file_key : null;
    return resolveMediaUrl(design?.view_url || fallback);
  }, [design]);

  const fileExtension: SupportedExtensions = useMemo(() => {
    if (!modelUrl) return 'stl';
    const clean = modelUrl.split('?')[0].split('#')[0].split('.').pop()?.toLowerCase();
    if (clean === 'obj' || clean === 'gltf' || clean === 'glb' || clean === 'stl') {
      return clean;
    }
    return 'stl';
  }, [modelUrl]);

  const overallDifficultyScore = Number(
    intelligence?.manufacturing_difficulty?.overall_score ??
      Number(fbmData?.complexity_score || 0.3) * 10
  );
  const estimatedMachiningHours = Number(fbmData?.fbm_summary?.estimated_machining_time_hours || 0);
  const setupCount = Number(setupPlan.length || fbmData?.fbm_summary?.number_of_setups || 1);

  const stockBoxMm: [number, number, number] | null = useMemo(() => {
    const sb = stockAnalysis?.stock_bbox_mm;
    if (Array.isArray(sb) && sb.length === 3 && sb[0] > 0 && sb[1] > 0 && sb[2] > 0) {
      return [sb[0], sb[1], sb[2]];
    }
    return null;
  }, [stockAnalysis]);

  const partVolumeCm3 = Number(stockAnalysis?.part_volume_cm3 ?? fbmData?.volume_cm3 ?? design?.geometric_data?.volume_cm3 ?? 0);
  const partAreaCm2 = Number(stockAnalysis?.surface_area_cm2 ?? fbmData?.surface_area_cm2 ?? design?.geometric_data?.surface_area_cm2 ?? 0);
  const partWeightG = Number(stockAnalysis?.estimated_part_weight_g ?? intelligence?.material_analysis?.estimated_part_weight_g ?? 0);

  if (loading && !design) {
    return (
      <div style={{ width: '100vw', height: '100vh', display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', backgroundColor: '#05060b', gap: '14px' }}>
        <div style={{ width: '38px', height: '38px', border: '3px solid #06b6d4', borderTopColor: 'transparent', borderRadius: '50%', animation: 'svSpin 0.9s linear infinite' }} />
        <div style={{ color: '#22d3ee', fontSize: '12px', fontWeight: 700, letterSpacing: '1.2px' }}>
          INITIALIZING SMART VIEW WORKSPACE...
        </div>
        <style>{`@keyframes svSpin { to { transform: rotate(360deg); } }`}</style>
      </div>
    );
  }

  if (error && !design) {
    return (
      <div style={{ width: '100vw', height: '100vh', display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', backgroundColor: '#05060b', color: '#f8fafc', padding: '24px', textAlign: 'center' }}>
        <AlertTriangle size={44} color="#ef4444" style={{ marginBottom: '14px' }} />
        <h2 style={{ margin: '0 0 8px', color: '#ef4444' }}>Unable to Load Smart View</h2>
        <p style={{ color: '#94a3b8', fontSize: '13px', maxWidth: '420px', marginBottom: '20px' }}>{error}</p>
        <CtaButton text="Back to Dashboard" primary onClick={() => navigate('/dashboard')} />
      </div>
    );
  }

  return (
    <div
      style={{
        width: '100vw',
        height: '100vh',
        display: 'flex',
        flexDirection: 'column',
        backgroundColor: '#07080f',
        color: '#e2e8f0',
        overflow: 'hidden',
        fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
      }}
    >
      {/* --- TOP HEADER --- */}
      <header
        style={{
          height: '48px',
          flexShrink: 0,
          backgroundColor: '#111420',
          borderBottom: '1px solid #242736',
          padding: '0 14px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          zIndex: 50,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', minWidth: 0 }}>
          <button
            type="button"
            onClick={() => navigate('/dashboard')}
            style={{
              backgroundColor: '#1b2033',
              border: '1px solid #2d3246',
              color: '#f8fafc',
              borderRadius: '6px',
              padding: '5px 10px',
              fontSize: '11px',
              fontWeight: 600,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '5px',
              flexShrink: 0,
            }}
          >
            <ArrowLeft size={13} /> Dashboard
          </button>
          <div style={{ width: '1px', height: '22px', backgroundColor: '#242736' }} />
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: '9px', color: '#06b6d4', fontWeight: 800, letterSpacing: '0.8px', textTransform: 'uppercase' }}>
              Smart View Engineering Workspace
            </div>
            <div style={{ fontSize: '13px', fontWeight: 700, color: '#f8fafc', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {design?.design_name || 'Design'}
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexShrink: 0 }}>
          <div style={{ display: 'flex', gap: '10px', fontSize: '11px', color: '#94a3b8' }}>
            <span>{design?.material || '—'}</span>
            <span>•</span>
            <span>Qty {design?.quantity || 1}</span>
            <span>•</span>
            <span style={{ color: '#22d3ee', fontWeight: 700 }}>{(design?.status_display || design?.status || 'Unknown').toUpperCase()}</span>
          </div>
          <div style={{ width: '1px', height: '20px', backgroundColor: '#242736' }} />
          {/* mm / in Unit Toggle Pill */}
          <div
            style={{
              display: 'inline-flex',
              backgroundColor: '#0b0d14',
              border: '1px solid #242736',
              borderRadius: '6px',
              padding: '2px',
            }}
            title="Switch display units"
          >
            {(['mm', 'in'] as UnitSystem[]).map((u) => {
              const active = unitSystem === u;
              return (
                <button
                  key={u}
                  type="button"
                  onClick={() => setUnitSystem(u)}
                  style={{
                    padding: '2px 7px',
                    borderRadius: '4px',
                    border: 'none',
                    backgroundColor: active ? '#06b6d4' : 'transparent',
                    color: active ? '#04070e' : '#94a3b8',
                    fontSize: '10px',
                    fontWeight: 800,
                    cursor: 'pointer',
                  }}
                >
                  {u}
                </button>
              );
            })}
          </div>
          <div style={{ width: '1px', height: '20px', backgroundColor: '#242736' }} />
          <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '10px', color: '#94a3b8', fontWeight: 600 }}>
            <Activity size={13} color={featureMap ? '#22c55e' : '#f59e0b'} />
            <span>{featureMap ? `${mappedFeatureIds.size}/${features.length} 3D Mapped` : 'Mesh Only'}</span>
          </div>
        </div>
      </header>

      {/* --- MAIN 3-COLUMN WORKSPACE --- */}
      <div style={{ flex: 1, display: 'flex', minHeight: 0, overflow: 'hidden' }}>
        {design && (
          <LeftFeaturePanel
            features={features}
            operations={operations}
            warnings={warnings}
            difficultyByFeature={difficultyByFeature}
            mappedFeatureIds={mappedFeatureIds}
            activeSelection={activeSelection}
            highlightedFeatureIds={highlightedFeatureIds}
            onSelect={handleSelect}
            onHoverFeature={setHoveredFeatureId}
            userRole={user?.role}
            activeDesignId={activeDesignId}
            onSwitchDesign={handleSwitchDesign}
            quoteRequests={quoteRequests}
            internalDesigns={internalDesigns}
            customerDesigns={customerDesigns}
            unitSystem={unitSystem}
            setupPlan={setupPlan}
            stockAnalysis={stockAnalysis}
            checkedFeatureIds={checkedFeatureIds}
            onToggleFeatureCheck={handleToggleFeatureCheck}
            onToggleFeatureSetCheck={handleToggleFeatureSetCheck}
            onClearChecked={handleClearChecked}
            onFocusChecked={handleFocusChecked}
          />
        )}

        {/* CENTER 3D VIEWPORT + BOTTOM DRAWER */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0, minHeight: 0 }}>
          <div style={{ flex: 1, position: 'relative', minHeight: 0, backgroundColor: '#07080f' }}>
            {loading ? (
              <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <div style={{ width: '32px', height: '32px', border: '2px solid #06b6d4', borderTopColor: 'transparent', borderRadius: '50%', animation: 'svSpin 0.9s linear infinite' }} />
              </div>
            ) : modelUrl ? (
              <ErrorBoundary
                resetKey={modelUrl}
                fallback={(err) => (
                  <div style={{ height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', color: '#ef4444', padding: '24px', textAlign: 'center' }}>
                    <AlertTriangle size={40} style={{ marginBottom: '10px' }} />
                    <div style={{ fontSize: '14px', fontWeight: 700 }}>Failed to render 3D geometry</div>
                    <div style={{ fontSize: '12px', color: '#94a3b8', marginTop: '4px' }}>{err.message}</div>
                  </div>
                )}
              >
                <Viewer
                  modelUrl={modelUrl}
                  fileExtension={fileExtension}
                  view={view}
                  isViewLocked={isViewLocked}
                  onUserInteraction={() => setIsViewLocked(false)}
                  design={design}
                  featureMap={featureMap}
                  highlightedFeatureIds={highlightedFeatureIds}
                  hoveredFeatureId={hoveredFeatureId}
                  featureCategoryColors={featureCategoryColors}
                  featureDifficultyMap={featureDifficultyMap}
                  colorMode={colorMode}
                  xrayMode={xrayMode}
                  focusTarget={focusTarget}
                  onFeatureClick={handleViewerClick}
                  onFeatureHover={setHoveredFeatureId}
                  showEdges={showEdges}
                  showViewCube={true}
                  showStockBox={showStockBox}
                  stockBoxMm={stockBoxMm}
                  stockType={stockAnalysis?.stock_type}
                  stockAxis={stockAnalysis?.stock_axis}
                  stockDiameterMm={stockAnalysis?.stock_diameter_mm}
                  stockLengthMm={stockAnalysis?.stock_length_mm}
                  sectionPlane={sectionPlane}
                  measureMode={measureMode}
                  measurements={measurements}
                  pendingMeasurePoint={pendingMeasurePoint}
                  onMeasurePointClick={handleMeasurePointClick}
                  onRemoveMeasurement={handleRemoveMeasurement}
                  unitSystem={unitSystem}
                >
                  {/* Top-Center Live Hover Badge */}
                  {hoveredFeature && !measureMode && (
                    <div
                      style={{
                        position: 'absolute',
                        top: '58px',
                        left: '50%',
                        transform: 'translateX(-50%)',
                        backgroundColor: 'rgba(13, 15, 23, 0.92)',
                        border: '1px solid rgba(34, 211, 238, 0.5)',
                        borderRadius: '99px',
                        padding: '5px 12px',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '8px',
                        fontSize: '11px',
                        zIndex: 25,
                        pointerEvents: 'none',
                        boxShadow: '0 4px 16px rgba(0,0,0,0.45)',
                      }}
                    >
                      <span
                        style={{
                          width: '8px',
                          height: '8px',
                          borderRadius: '50%',
                          backgroundColor: CATEGORY_MAP[classifyFeatureCategory(hoveredFeature.feature_type)].color,
                        }}
                      />
                      <span style={{ fontWeight: 700, color: '#f8fafc' }}>
                        {hoveredFeature.feature_type} #{hoveredFeature.feature_id}
                      </span>
                      <span style={{ color: '#94a3b8' }}>• {hoveredFeature.tolerance || 'Standard'}</span>
                      <span
                        style={{
                          color: getDifficultyColor(featureDifficultyMap[hoveredFeature.feature_id] ?? 3),
                          fontWeight: 700,
                        }}
                      >
                        {(featureDifficultyMap[hoveredFeature.feature_id] ?? 3).toFixed(1)}/10
                      </span>
                    </div>
                  )}

                  {/* Measure Mode Top Banner */}
                  {measureMode && (
                    <div
                      style={{
                        position: 'absolute',
                        top: '58px',
                        left: '50%',
                        transform: 'translateX(-50%)',
                        backgroundColor: 'rgba(6, 78, 59, 0.92)',
                        border: '1px solid rgba(16, 185, 129, 0.6)',
                        borderRadius: '99px',
                        padding: '5px 12px',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '8px',
                        fontSize: '11px',
                        color: '#d1fae5',
                        fontWeight: 600,
                        zIndex: 26,
                      }}
                    >
                      <Ruler size={12} color="#34d399" />
                      <span>
                        {pendingMeasurePoint
                          ? 'Click second point on the 3D model to finish measurement'
                          : 'Click first point on the 3D model to measure'}
                      </span>
                      {measurements.length > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            setMeasurements([]);
                            setPendingMeasurePoint(null);
                          }}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '3px',
                            background: 'rgba(0,0,0,0.28)',
                            border: '1px solid rgba(110,231,183,0.4)',
                            color: '#a7f3d0',
                            borderRadius: '99px',
                            padding: '1px 7px',
                            fontSize: '9.5px',
                            fontWeight: 700,
                            cursor: 'pointer',
                          }}
                        >
                          <Trash2 size={9} /> Clear ({measurements.length})
                        </button>
                      )}
                    </div>
                  )}

                  {/* Missing Feature Map Info Banner */}
                  {!featureMap && !loading && (
                    <div
                      style={{
                        position: 'absolute',
                        top: '58px',
                        left: '14px',
                        backgroundColor: 'rgba(17, 20, 32, 0.88)',
                        border: '1px solid rgba(245,158,11,0.35)',
                        borderRadius: '6px',
                        padding: '5px 10px',
                        fontSize: '10px',
                        color: '#fde68a',
                        zIndex: 20,
                      }}
                    >
                      Interactive feature picking unavailable (upload a STEP/IGES file for face-mapped analysis).
                    </div>
                  )}

                  {/* Section Plane Floating Popover */}
                  {sectionPlane.enabled && (
                    <div
                      style={{
                        position: 'absolute',
                        bottom: '60px',
                        left: '50%',
                        transform: 'translateX(-50%)',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '8px',
                        backgroundColor: 'rgba(13, 15, 23, 0.94)',
                        backdropFilter: 'blur(10px)',
                        border: '1px solid rgba(34,211,238,0.45)',
                        borderRadius: '8px',
                        padding: '6px 10px',
                        zIndex: 26,
                        fontSize: '10px',
                        color: '#e2e8f0',
                      }}
                    >
                      <span style={{ fontWeight: 800, color: '#22d3ee', fontSize: '9px' }}>SECTION</span>
                      <div style={{ display: 'flex', gap: '2px' }}>
                        {(['x', 'y', 'z'] as Array<'x' | 'y' | 'z'>).map((ax) => (
                          <button
                            key={ax}
                            type="button"
                            onClick={() => setSectionPlane((prev) => ({ ...prev, axis: ax }))}
                            style={{
                              padding: '2px 7px',
                              borderRadius: '4px',
                              border: 'none',
                              backgroundColor: sectionPlane.axis === ax ? '#06b6d4' : '#1e2235',
                              color: sectionPlane.axis === ax ? '#04070e' : '#94a3b8',
                              fontSize: '9.5px',
                              fontWeight: 800,
                              cursor: 'pointer',
                              textTransform: 'uppercase',
                            }}
                          >
                            {ax}
                          </button>
                        ))}
                      </div>
                      <input
                        type="range"
                        min={0.02}
                        max={0.98}
                        step={0.01}
                        value={sectionPlane.position}
                        onChange={(e) =>
                          setSectionPlane((prev) => ({ ...prev, position: parseFloat(e.target.value) }))
                        }
                        style={{ width: '120px', accentColor: '#06b6d4' }}
                      />
                      <span style={{ width: '30px', textAlign: 'right', color: '#94a3b8', fontWeight: 700 }}>
                        {Math.round(sectionPlane.position * 100)}%
                      </span>
                      <button
                        type="button"
                        onClick={() => setSectionPlane((prev) => ({ ...prev, flipped: !prev.flipped }))}
                        style={{
                          padding: '2px 7px',
                          borderRadius: '4px',
                          border: '1px solid #334155',
                          backgroundColor: sectionPlane.flipped ? 'rgba(34,211,238,0.18)' : '#1e2235',
                          color: sectionPlane.flipped ? '#22d3ee' : '#cbd5e1',
                          fontSize: '9.5px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        Flip
                      </button>
                      <button
                        type="button"
                        onClick={() => setSectionPlane((prev) => ({ ...prev, enabled: false }))}
                        style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', display: 'flex', padding: '2px' }}
                        title="Close section plane"
                      >
                        <X size={12} />
                      </button>
                    </div>
                  )}

                  {/* Top-Right Canvas Live HUD (below ViewCube — never collides with bottom toolbar) */}
                  <div
                    style={{
                      position: 'absolute',
                      top: '132px',
                      right: '14px',
                      width: '188px',
                      backgroundColor: 'rgba(13, 15, 23, 0.84)',
                      backdropFilter: 'blur(8px)',
                      border: '1px solid #242736',
                      borderRadius: '8px',
                      padding: '8px 10px',
                      fontSize: '9.5px',
                      color: '#cbd5e1',
                      zIndex: 18,
                      pointerEvents: 'none',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '6px',
                    }}
                  >
                    {(activeSingleFeature || checkedFeatureIds.size > 0) && (
                      <div style={{ borderBottom: '1px solid #1e2235', paddingBottom: '5px' }}>
                        <div style={{ fontSize: '8px', fontWeight: 800, color: '#facc15', letterSpacing: '0.6px', marginBottom: '2px' }}>
                          SELECTION DATA
                        </div>
                        {checkedFeatureIds.size > 0 ? (
                          <div style={{ color: '#f8fafc', fontWeight: 700 }}>
                            {checkedFeatureIds.size} feature{checkedFeatureIds.size === 1 ? '' : 's'} checked
                          </div>
                        ) : activeSingleFeature ? (
                          <>
                            <div style={{ color: '#f8fafc', fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {activeSingleFeature.feature_type} #{activeSingleFeature.feature_id}
                            </div>
                            <div style={{ color: '#94a3b8' }}>
                              {formatPrimaryDimension(activeSingleFeature, unitSystem)}
                            </div>
                            {typeof activeSingleFeature.area === 'number' && activeSingleFeature.area > 0 && (
                              <div style={{ color: '#94a3b8' }}>Area: {formatArea(activeSingleFeature.area, unitSystem)}</div>
                            )}
                          </>
                        ) : null}
                      </div>
                    )}
                    <div>
                      <div style={{ fontSize: '8px', fontWeight: 800, color: '#38bdf8', letterSpacing: '0.6px', marginBottom: '2px' }}>
                        PART PROPERTIES
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span style={{ color: '#64748b' }}>Vol</span>
                        <span style={{ fontWeight: 600 }}>{partVolumeCm3 > 0 ? formatVolumeCm3(partVolumeCm3, unitSystem) : '—'}</span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span style={{ color: '#64748b' }}>Area</span>
                        <span style={{ fontWeight: 600 }}>{partAreaCm2 > 0 ? formatSurfaceAreaCm2(partAreaCm2, unitSystem) : '—'}</span>
                      </div>
                      {partWeightG > 0 && (
                        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                          <span style={{ color: '#64748b' }}>Mass</span>
                          <span style={{ fontWeight: 600 }}>{formatWeightG(partWeightG, unitSystem)}</span>
                        </div>
                      )}
                      {stockAnalysis && (
                        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                          <span style={{ color: '#64748b' }}>Buy/Fly</span>
                          <span style={{ fontWeight: 700, color: '#7dd3fc' }}>{stockAnalysis.buy_to_fly_ratio.toFixed(2)}×</span>
                        </div>
                      )}
                    </div>
                    {colorMode === 'difficulty' && (
                      <div style={{ borderTop: '1px solid #1e2235', paddingTop: '5px' }}>
                        <div style={{ fontSize: '8px', fontWeight: 700, marginBottom: '3px', color: '#94a3b8' }}>DIFFICULTY HEATMAP</div>
                        <div style={{ width: '100%', height: '6px', borderRadius: '99px', background: 'linear-gradient(to right, #22c55e, #eab308, #f97316, #ef4444)' }} />
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '2px', color: '#64748b', fontSize: '8px' }}>
                          <span>Easy (1)</span>
                          <span>Hard (10)</span>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Bottom Floating HUD: View Presets + Color Mode + Tier 1 CAD Tools */}
                  <div
                    style={{
                      position: 'absolute',
                      bottom: '14px',
                      left: '50%',
                      transform: 'translateX(-50%)',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '5px',
                      backgroundColor: 'rgba(13, 15, 23, 0.92)',
                      backdropFilter: 'blur(10px)',
                      padding: '5px 8px',
                      borderRadius: '10px',
                      border: '1px solid #2d3246',
                      zIndex: 25,
                      flexWrap: 'wrap',
                      justifyContent: 'center',
                      maxWidth: '96%',
                    }}
                  >
                    {[
                      { id: ViewPreset.ISO, label: 'ISO' },
                      { id: ViewPreset.TOP, label: 'Top' },
                      { id: ViewPreset.FRONT, label: 'Front' },
                      { id: ViewPreset.RIGHT, label: 'Right' },
                      { id: ViewPreset.LEFT, label: 'Left' },
                    ].map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => {
                          setView(p.id);
                          setIsViewLocked(true);
                        }}
                        style={{
                          padding: '4px 7px',
                          borderRadius: '6px',
                          border: 'none',
                          backgroundColor: view === p.id && isViewLocked ? '#06b6d4' : 'transparent',
                          color: view === p.id && isViewLocked ? '#04070e' : '#cbd5e1',
                          fontSize: '10px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {p.label}
                      </button>
                    ))}

                    <div style={{ width: '1px', height: '16px', backgroundColor: '#2d3246', margin: '0 2px' }} />

                    {([
                      { id: 'standard', label: 'Std' },
                      { id: 'category', label: 'Category' },
                      { id: 'difficulty', label: 'Difficulty' },
                    ] as Array<{ id: ViewerColorMode; label: string }>).map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setColorMode(m.id)}
                        style={{
                          padding: '4px 7px',
                          borderRadius: '6px',
                          border: colorMode === m.id ? '1px solid #22d3ee' : '1px solid transparent',
                          backgroundColor: colorMode === m.id ? 'rgba(6,182,212,0.18)' : 'transparent',
                          color: colorMode === m.id ? '#22d3ee' : '#94a3b8',
                          fontSize: '10px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {m.label}
                      </button>
                    ))}

                    <div style={{ width: '1px', height: '16px', backgroundColor: '#2d3246', margin: '0 2px' }} />

                    <button
                      type="button"
                      onClick={() => setShowEdges((v) => !v)}
                      title="Toggle crisp B-Rep edge overlay"
                      style={{
                        padding: '4px 7px',
                        borderRadius: '6px',
                        border: showEdges ? '1px solid #64748b' : '1px solid transparent',
                        backgroundColor: showEdges ? 'rgba(148,163,184,0.2)' : 'transparent',
                        color: showEdges ? '#f8fafc' : '#94a3b8',
                        fontSize: '10px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '3px',
                      }}
                    >
                      <PenTool size={11} /> Edges
                    </button>

                    <button
                      type="button"
                      onClick={() => setXrayMode((v) => !v)}
                      title="Toggle X-Ray mode to see internal features through solid walls"
                      style={{
                        padding: '4px 7px',
                        borderRadius: '6px',
                        border: xrayMode ? '1px solid #a855f7' : '1px solid transparent',
                        backgroundColor: xrayMode ? 'rgba(168,85,247,0.22)' : 'transparent',
                        color: xrayMode ? '#d8b4fe' : '#cbd5e1',
                        fontSize: '10px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '3px',
                      }}
                    >
                      <Eye size={11} /> X-Ray
                    </button>

                    <button
                      type="button"
                      onClick={() => setSectionPlane((prev) => ({ ...prev, enabled: !prev.enabled }))}
                      title="Toggle X/Y/Z section clipping plane"
                      style={{
                        padding: '4px 7px',
                        borderRadius: '6px',
                        border: sectionPlane.enabled ? '1px solid #22d3ee' : '1px solid transparent',
                        backgroundColor: sectionPlane.enabled ? 'rgba(34,211,238,0.2)' : 'transparent',
                        color: sectionPlane.enabled ? '#67e8f9' : '#cbd5e1',
                        fontSize: '10px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '3px',
                      }}
                    >
                      <Scissors size={11} /> Section
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setMeasureMode((v) => !v);
                        setPendingMeasurePoint(null);
                      }}
                      title="2-point 3D measurement tool"
                      style={{
                        padding: '4px 7px',
                        borderRadius: '6px',
                        border: measureMode ? '1px solid #10b981' : '1px solid transparent',
                        backgroundColor: measureMode ? 'rgba(16,185,129,0.2)' : 'transparent',
                        color: measureMode ? '#6ee7b7' : '#cbd5e1',
                        fontSize: '10px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '3px',
                      }}
                    >
                      <Ruler size={11} /> Measure
                    </button>

                    <button
                      type="button"
                      onClick={() => setShowStockBox((v) => !v)}
                      title="Show recommended raw stock bounding box"
                      style={{
                        padding: '4px 7px',
                        borderRadius: '6px',
                        border: showStockBox ? '1px solid #38bdf8' : '1px solid transparent',
                        backgroundColor: showStockBox ? 'rgba(56,189,248,0.2)' : 'transparent',
                        color: showStockBox ? '#7dd3fc' : '#cbd5e1',
                        fontSize: '10px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '3px',
                      }}
                    >
                      <Package size={11} /> Stock
                    </button>

                    {highlightedFeatureIds.length > 0 && (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            const target = computeCombinedFocusTarget(
                              highlightedFeatureIds,
                              featureMap,
                              ++focusKeyRef.current
                            );
                            if (target) {
                              setIsViewLocked(false);
                              setFocusTarget(target);
                            }
                          }}
                          style={{
                            padding: '4px 7px',
                            borderRadius: '6px',
                            border: 'none',
                            backgroundColor: 'rgba(250,204,21,0.18)',
                            color: '#facc15',
                            fontSize: '10px',
                            fontWeight: 700,
                            cursor: 'pointer',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '3px',
                          }}
                        >
                          <Crosshair size={11} /> Focus
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setActiveSelection(null);
                            setCheckedFeatureIds(new Set());
                          }}
                          style={{
                            padding: '4px 6px',
                            borderRadius: '6px',
                            border: 'none',
                            backgroundColor: 'rgba(255,255,255,0.06)',
                            color: '#94a3b8',
                            cursor: 'pointer',
                            display: 'inline-flex',
                            alignItems: 'center',
                          }}
                          title="Clear highlight"
                        >
                          <X size={11} />
                        </button>
                      </>
                    )}
                  </div>
                </Viewer>
              </ErrorBoundary>
            ) : (
              <div style={{ height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', color: '#64748b', gap: '10px' }}>
                <Box size={48} style={{ opacity: 0.3 }} />
                <div style={{ fontSize: '13px', fontWeight: 600 }}>3D preview not available for this file yet.</div>
              </div>
            )}
          </div>

          <FeatureDetailDrawer
            expanded={drawerExpanded}
            onToggleExpand={() => setDrawerExpanded((v) => !v)}
            activeSelection={activeSelection}
            features={features}
            operations={operations}
            patterns={patterns}
            difficultyByFeature={difficultyByFeature}
            criticalDimensions={criticalDimensions}
            partToleranceSpec={intelligence?.quality_planning?.part_tolerance_spec || design?.tolerances || 'Standard (±0.1mm)'}
            overallDifficultyScore={overallDifficultyScore}
            estimatedMachiningHours={estimatedMachiningHours}
            setupCount={setupCount}
            unitSystem={unitSystem}
            onSelect={handleSelect}
          />
        </div>

        {design && (
          <RightInsightsPanel
            design={design}
            fbmData={fbmData}
            intelligence={intelligence}
            quotes={quotes}
            initialQuoteId={initialQuoteId}
            unitSystem={unitSystem}
            stockAnalysis={stockAnalysis}
            formatPrice={formatPrice}
            onSelect={handleSelect}
          />
        )}
      </div>

      <style>{`
        .sv-scrollbar::-webkit-scrollbar { width: 5px; height: 5px; }
        .sv-scrollbar::-webkit-scrollbar-track { background: transparent; }
        .sv-scrollbar::-webkit-scrollbar-thumb { background: #2d3246; border-radius: 99px; }
        .sv-scrollbar::-webkit-scrollbar-thumb:hover { background: #06b6d4; }
        @keyframes svSpin { to { transform: rotate(360deg); } }
      `}</style>
    </div>
  );
};

export default SmartViewPage;
