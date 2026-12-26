
import React, { useEffect, useMemo, useRef, useState, useCallback } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { OrbitControls, Grid, Environment, GizmoHelper, GizmoViewcube, Html } from '@react-three/drei';
import * as THREE from 'three';
import Model from './Model';
import {
  ViewPreset,
  SupportedExtensions,
  FeatureMeshMap,
  ViewerColorMode,
  CameraFocusTarget,
  UnitSystem,
  SectionPlaneState,
  MeasurementItem,
  MeasurementPoint,
} from '../../types/types';
import { CAMERA_VIEW_DIRECTIONS } from '../constants';

interface SceneProps {
  modelUrl: string;
  fileExtension: SupportedExtensions;
  view: ViewPreset;
  isViewLocked: boolean;
  onUserInteraction?: () => void;
  viewportMode: 'solid' | 'wireframe';
  material: { color: string, isOverride: boolean };
  lighting: any;
  animation: any;
  zoomLevel: number;
  showGrid: boolean;
  showAxes: boolean;
  resetKey: number;
  onLoadComplete?: () => void;
  featureMap?: FeatureMeshMap | null;
  highlightedFeatureIds?: number[];
  hoveredFeatureId?: number | null;
  featureCategoryColors?: Record<number, string>;
  featureDifficultyMap?: Record<number, number>;
  colorMode?: ViewerColorMode;
  xrayMode?: boolean;
  focusTarget?: CameraFocusTarget | null;
  onFeatureClick?: (featureId: number | null) => void;
  onFeatureHover?: (featureId: number | null) => void;
  showEdges?: boolean;
  showViewCube?: boolean;
  showStockBox?: boolean;
  stockBoxMm?: [number, number, number] | null;
  stockType?: string | null;
  stockAxis?: 'X' | 'Y' | 'Z' | null;
  stockDiameterMm?: number | null;
  stockLengthMm?: number | null;
  sectionPlane?: SectionPlaneState;
  measureMode?: boolean;
  measurements?: MeasurementItem[];
  pendingMeasurePoint?: MeasurementPoint | null;
  onMeasurePointClick?: (point: MeasurementPoint) => void;
  onRemoveMeasurement?: (id: string) => void;
  unitSystem?: UnitSystem;
}

const fmtDim = (mm: number, unit: UnitSystem): string => {
  if (unit === 'in') return `${(mm / 25.4).toFixed(2)} in`;
  return `${mm.toFixed(1)} mm`;
};

const Scene: React.FC<SceneProps> = ({ 
  modelUrl, fileExtension, view, isViewLocked, onUserInteraction,
  viewportMode, material, lighting, animation, zoomLevel,
  showGrid, showAxes, resetKey, onLoadComplete,
  featureMap, highlightedFeatureIds, hoveredFeatureId,
  featureCategoryColors, featureDifficultyMap, colorMode,
  xrayMode, focusTarget, onFeatureClick, onFeatureHover,
  showEdges = false, showViewCube = false, showStockBox = false,
  stockBoxMm = null, stockType = null, stockAxis = null,
  stockDiameterMm = null, stockLengthMm = null,
  sectionPlane, measureMode = false,
  measurements = [], pendingMeasurePoint = null,
  onMeasurePointClick, onRemoveMeasurement, unitSystem = 'mm',
}) => {
  const { camera, size, gl } = useThree();
  const orbitRef = useRef<any>(null);
  const targetPosition = useRef(new THREE.Vector3(5, 5, 5));
  const modelCenterRef = useRef(new THREE.Vector3(0, 0, 0));
  const flyToRef = useRef<{ active: boolean; camPos: THREE.Vector3; target: THREE.Vector3 } | null>(null);
  const [modelBounds, setModelBounds] = useState<THREE.Box3 | null>(null);
  const [baseDistance, setBaseDistance] = useState(10);
  const loadTimerRef = useRef<number | null>(null);

  useEffect(() => {
    gl.localClippingEnabled = true;
  }, [gl]);

  useEffect(() => {
    return () => {
      if (loadTimerRef.current !== null) {
        window.clearTimeout(loadTimerRef.current);
      }
    };
  }, []);

  // Force camera update when size changes (e.g. sidebar or fullscreen)
  useEffect(() => {
    if (camera instanceof THREE.PerspectiveCamera) {
      camera.aspect = size.width / Math.max(size.height, 1);
      camera.updateProjectionMatrix();
    }
    gl.setSize(size.width, size.height);
  }, [size, camera, gl]);

  const handleModelLoad = useCallback((payload: { boundingBox: THREE.Box3; center?: THREE.Vector3 }) => {
    setModelBounds(payload.boundingBox);

    const computedCenter = payload.center
      ? payload.center.clone()
      : payload.boundingBox.getCenter(new THREE.Vector3());
    modelCenterRef.current.copy(computedCenter);

    if (!(camera instanceof THREE.PerspectiveCamera)) return;

    const boxSize = new THREE.Vector3();
    payload.boundingBox.getSize(boxSize);
    
    const maxDim = Math.max(boxSize.x, boxSize.y, boxSize.z, 1);
    const fov = camera.fov * (Math.PI / 180);
    const distance = (maxDim / (2 * Math.tan(fov / 2))) * 1.5;

    setBaseDistance(distance);
    camera.near = distance / 100;
    camera.far = distance * 100;
    camera.position.copy(CAMERA_VIEW_DIRECTIONS[ViewPreset.ISO]).multiplyScalar(distance);
    camera.updateProjectionMatrix();
    flyToRef.current = null;
    
    if (orbitRef.current) {
      orbitRef.current.target.set(0, 0, 0);
      orbitRef.current.update();
    }
    
    if (onLoadComplete) {
      if (loadTimerRef.current !== null) {
        window.clearTimeout(loadTimerRef.current);
      }
      loadTimerRef.current = window.setTimeout(() => {
        loadTimerRef.current = null;
        onLoadComplete();
      }, 200);
    }
  }, [camera, onLoadComplete]);

  // RESET LOGIC
  useEffect(() => {
    if (resetKey > 0) {
      flyToRef.current = null;
      const direction = CAMERA_VIEW_DIRECTIONS[ViewPreset.ISO];
      camera.position.copy(direction).multiplyScalar(baseDistance);
      if (orbitRef.current) {
        orbitRef.current.target.set(0, 0, 0);
        orbitRef.current.update();
      }
    }
  }, [resetKey, baseDistance, camera]);

  // Cancel preset tracking or fly-to whenever the user manually orbits/zooms
  useEffect(() => {
    const ctrl = orbitRef.current;
    if (!ctrl) return;
    const handleStart = () => {
      flyToRef.current = null;
      onUserInteraction?.();
    };
    ctrl.addEventListener('start', handleStart);
    return () => ctrl.removeEventListener('start', handleStart);
  }, [onUserInteraction]);

  // Trigger smooth camera fly-to when focusTarget updates (convert CAD coords -> centered world coords)
  useEffect(() => {
    if (!focusTarget || !orbitRef.current) return;
    const cadPoint = new THREE.Vector3(
      focusTarget.center[0],
      focusTarget.center[1],
      focusTarget.center[2]
    );
    const worldTarget = cadPoint.sub(modelCenterRef.current);
    const currentOffset = camera.position.clone().sub(orbitRef.current.target);
    const dir = currentOffset.lengthSq() > 1e-6
      ? currentOffset.normalize()
      : CAMERA_VIEW_DIRECTIONS[ViewPreset.ISO].clone();
    const desiredDist = Math.max(focusTarget.radius * 3.2, baseDistance * 0.25);
    const camPos = worldTarget.clone().add(dir.multiplyScalar(desiredDist));
    flyToRef.current = { active: true, camPos, target: worldTarget };
  }, [focusTarget, camera, baseDistance]);

  useEffect(() => {
    const distance = baseDistance / (zoomLevel || 1);
    const direction = CAMERA_VIEW_DIRECTIONS[view];
    
    if (isViewLocked) {
      flyToRef.current = null;
      targetPosition.current.copy(direction).multiplyScalar(distance);
    } else if (orbitRef.current && camera?.position && !flyToRef.current?.active) {
      const currentOffset = camera.position.clone().sub(orbitRef.current.target);
      const currentDir = currentOffset.lengthSq() > 1e-6
        ? currentOffset.normalize()
        : CAMERA_VIEW_DIRECTIONS[ViewPreset.ISO].clone();
      camera.position.copy(orbitRef.current.target).add(currentDir.multiplyScalar(distance));
      orbitRef.current.update();
    }
  }, [view, modelBounds, baseDistance, zoomLevel, isViewLocked, camera]);

  useFrame((state) => {
    if (flyToRef.current?.active && orbitRef.current) {
      state.camera.position.lerp(flyToRef.current.camPos, 0.14);
      orbitRef.current.target.lerp(flyToRef.current.target, 0.14);
      orbitRef.current.update();
      if (
        state.camera.position.distanceTo(flyToRef.current.camPos) < Math.max(baseDistance * 0.005, 0.05) &&
        orbitRef.current.target.distanceTo(flyToRef.current.target) < Math.max(baseDistance * 0.005, 0.05)
      ) {
        flyToRef.current.active = false;
      }
      return;
    }
    if (isViewLocked && !state.camera.position.equals(targetPosition.current)) {
      state.camera.position.lerp(targetPosition.current, 0.1);
      if (orbitRef.current) {
        orbitRef.current.target.lerp(new THREE.Vector3(0, 0, 0), 0.1);
        orbitRef.current.update();
      }
    }
  });

  // Compute clipping plane & visual guide quad in centered world space
  const modelSize = useMemo(() => {
    if (!modelBounds) return new THREE.Vector3(10, 10, 10);
    const sz = new THREE.Vector3();
    modelBounds.getSize(sz);
    return sz;
  }, [modelBounds]);

  const { clippingPlanes, sectionGuide } = useMemo(() => {
    if (!sectionPlane?.enabled || !modelBounds) {
      return { clippingPlanes: [] as THREE.Plane[], sectionGuide: null };
    }
    const axis = sectionPlane.axis;
    const halfExtent =
      (axis === 'x' ? modelSize.x : axis === 'y' ? modelSize.y : modelSize.z) * 0.5;
    const offset = (sectionPlane.position * 2 - 1) * (Math.max(halfExtent, 0.5) * 1.05);
    const normal = new THREE.Vector3(
      axis === 'x' ? -1 : 0,
      axis === 'y' ? -1 : 0,
      axis === 'z' ? -1 : 0
    );
    if (sectionPlane.flipped) normal.negate();
    const point = new THREE.Vector3(
      axis === 'x' ? offset : 0,
      axis === 'y' ? offset : 0,
      axis === 'z' ? offset : 0
    );
    const constant = -normal.dot(point);
    const plane = new THREE.Plane(normal, constant);

    const pad = 1.18;
    let width = modelSize.x * pad;
    let height = modelSize.y * pad;
    let rotation: [number, number, number] = [0, 0, 0];
    if (axis === 'x') {
      width = modelSize.z * pad;
      height = modelSize.y * pad;
      rotation = [0, Math.PI / 2, 0];
    } else if (axis === 'y') {
      width = modelSize.x * pad;
      height = modelSize.z * pad;
      rotation = [-Math.PI / 2, 0, 0];
    }

    return {
      clippingPlanes: [plane],
      sectionGuide: {
        position: [point.x, point.y, point.z] as [number, number, number],
        rotation,
        width: Math.max(width, 2),
        height: Math.max(height, 2),
      },
    };
  }, [sectionPlane, modelBounds, modelSize]);

  // Stock envelope geometry (outside <Center>, never alters part centering)
  const stockDims: [number, number, number] = useMemo(() => {
    if (stockBoxMm && stockBoxMm[0] > 0 && stockBoxMm[1] > 0 && stockBoxMm[2] > 0) {
      return stockBoxMm;
    }
    return [modelSize.x + 4, modelSize.y + 4, modelSize.z + 4];
  }, [stockBoxMm, modelSize]);

  const roundBarSpec = useMemo(() => {
    const isRound = Boolean((stockType || '').toLowerCase().includes('round bar'));
    if (!isRound) return null;

    let axis: 'X' | 'Y' | 'Z';
    if (stockAxis === 'X' || stockAxis === 'Y' || stockAxis === 'Z') {
      axis = stockAxis;
    } else {
      // Infer spindle axis from closest perpendicular stockDims pair (handles legacy DB rows)
      const [dx, dy, dz] = stockDims;
      const dX = Math.abs(dy - dz);
      const dY = Math.abs(dx - dz);
      const dZ = Math.abs(dx - dy);
      if (dX <= dY && dX <= dZ) axis = 'X';
      else if (dY <= dZ) axis = 'Y';
      else axis = 'Z';
    }

    const [dx, dy, dz] = stockDims;
    const inferredDia =
      axis === 'X' ? Math.max(dy, dz) : axis === 'Y' ? Math.max(dx, dz) : Math.max(dx, dy);
    const inferredLen = axis === 'X' ? dx : axis === 'Y' ? dy : dz;

    const diameter = stockDiameterMm && stockDiameterMm > 0 ? stockDiameterMm : inferredDia;
    const length = stockLengthMm && stockLengthMm > 0 ? stockLengthMm : inferredLen;
    if (diameter <= 0 || length <= 0) return null;

    const rotation: [number, number, number] =
      axis === 'X' ? [0, 0, Math.PI / 2] : axis === 'Z' ? [Math.PI / 2, 0, 0] : [0, 0, 0];

    return { axis, diameter, radius: diameter * 0.5, length, rotation };
  }, [stockType, stockAxis, stockDiameterMm, stockLengthMm, stockDims]);

  const stockEdgeGeo = useMemo(() => {
    if (roundBarSpec) return null;
    const box = new THREE.BoxGeometry(stockDims[0], stockDims[1], stockDims[2]);
    const edges = new THREE.EdgesGeometry(box);
    box.dispose();
    return edges;
  }, [stockDims, roundBarSpec]);

  const cylEdgeGeo = useMemo(() => {
    if (!roundBarSpec) return null;
    const cyl = new THREE.CylinderGeometry(
      roundBarSpec.radius,
      roundBarSpec.radius,
      roundBarSpec.length,
      48,
      1,
      false
    );
    const edges = new THREE.EdgesGeometry(cyl, 25);
    cyl.dispose();
    return edges;
  }, [roundBarSpec]);

  const cylGeneratorGeo = useMemo(() => {
    if (!roundBarSpec) return null;
    const r = roundBarSpec.radius;
    const h = roundBarSpec.length * 0.5;
    const positions = new Float32Array([
      r, -h, 0, r, h, 0,
      -r, -h, 0, -r, h, 0,
      0, -h, r, 0, h, r,
      0, -h, -r, 0, h, -r,
    ]);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    return geo;
  }, [roundBarSpec]);

  useEffect(() => {
    return () => {
      stockEdgeGeo?.dispose();
    };
  }, [stockEdgeGeo]);

  useEffect(() => {
    return () => {
      cylEdgeGeo?.dispose();
      cylGeneratorGeo?.dispose();
    };
  }, [cylEdgeGeo, cylGeneratorGeo]);

  const sectionGuideEdgeGeo = useMemo(() => {
    if (!sectionGuide) return null;
    const g = new THREE.PlaneGeometry(sectionGuide.width, sectionGuide.height);
    const e = new THREE.EdgesGeometry(g);
    g.dispose();
    return e;
  }, [sectionGuide]);

  useEffect(() => {
    return () => {
      sectionGuideEdgeGeo?.dispose();
    };
  }, [sectionGuideEdgeGeo]);

  const labelStyle: React.CSSProperties = {
    fontSize: '10px',
    fontWeight: 700,
    color: '#bae6fd',
    background: 'rgba(12, 74, 110, 0.85)',
    border: '1px solid rgba(56, 189, 248, 0.45)',
    borderRadius: '4px',
    padding: '1px 5px',
    whiteSpace: 'nowrap',
    pointerEvents: 'none',
    fontFamily: 'Inter, system-ui, sans-serif',
  };

  return (
    <>
      {/* Dynamic Lighting */}
      <ambientLight 
        intensity={lighting.ambient.intensity} 
        color={lighting.ambient.color} 
      />
      <directionalLight 
        position={[baseDistance, baseDistance, baseDistance / 2]} 
        intensity={lighting.directional.intensity}
        color={lighting.directional.color}
        castShadow
      />
      <directionalLight 
        position={[-baseDistance, -baseDistance, -baseDistance / 2]} 
        intensity={lighting.directional.intensity * 0.5} 
        color={lighting.directional.color}
      />
      
      <Environment preset="city" opacity={0.5} />

      {showAxes && <axesHelper args={[baseDistance]} />}

      <Model 
        modelUrl={modelUrl} 
        fileExtension={fileExtension} 
        onLoad={handleModelLoad} 
        viewportMode={viewportMode}
        materialOverride={material}
        animation={animation}
        featureMap={featureMap}
        highlightedFeatureIds={highlightedFeatureIds}
        hoveredFeatureId={hoveredFeatureId}
        featureCategoryColors={featureCategoryColors}
        featureDifficultyMap={featureDifficultyMap}
        colorMode={colorMode}
        xrayMode={xrayMode}
        onFeatureClick={onFeatureClick}
        onFeatureHover={onFeatureHover}
        showEdges={showEdges}
        clippingPlanes={clippingPlanes}
        measureMode={measureMode}
        measurements={measurements}
        pendingMeasurePoint={pendingMeasurePoint}
        onMeasurePointClick={onMeasurePointClick}
        onRemoveMeasurement={onRemoveMeasurement}
        unitSystem={unitSystem}
      />

      {/* Section / Clipping Plane Guide */}
      {sectionGuide && (
        <group position={sectionGuide.position} rotation={sectionGuide.rotation}>
          <mesh raycast={() => null} renderOrder={4}>
            <planeGeometry args={[sectionGuide.width, sectionGuide.height]} />
            <meshBasicMaterial
              color="#22d3ee"
              transparent
              opacity={0.08}
              depthWrite={false}
              side={THREE.DoubleSide}
            />
          </mesh>
          {sectionGuideEdgeGeo && (
            <lineSegments geometry={sectionGuideEdgeGeo} raycast={() => null} renderOrder={5}>
              <lineBasicMaterial color="#22d3ee" transparent opacity={0.75} />
            </lineSegments>
          )}
        </group>
      )}

      {/* 3D Raw Stock Envelope Overlay (outside <Center>) */}
      {showStockBox && modelBounds && roundBarSpec && (
        <group rotation={roundBarSpec.rotation}>
          <mesh raycast={() => null}>
            <cylinderGeometry args={[roundBarSpec.radius, roundBarSpec.radius, roundBarSpec.length, 48, 1, false]} />
            <meshBasicMaterial
              color="#38bdf8"
              transparent
              opacity={0.05}
              depthWrite={false}
              side={THREE.DoubleSide}
            />
          </mesh>
          {cylEdgeGeo && (
            <lineSegments geometry={cylEdgeGeo} raycast={() => null} renderOrder={4}>
              <lineBasicMaterial color="#38bdf8" transparent opacity={0.8} />
            </lineSegments>
          )}
          {cylGeneratorGeo && (
            <lineSegments geometry={cylGeneratorGeo} raycast={() => null} renderOrder={4}>
              <lineBasicMaterial color="#38bdf8" transparent opacity={0.42} />
            </lineSegments>
          )}
          <Html position={[0, roundBarSpec.length * 0.5 + 1.5, roundBarSpec.radius]} center style={{ pointerEvents: 'none' }}>
            <div style={labelStyle}>Ø {fmtDim(roundBarSpec.diameter, unitSystem)}</div>
          </Html>
          <Html position={[roundBarSpec.radius + 2.5, 0, 0]} center style={{ pointerEvents: 'none' }}>
            <div style={labelStyle}>L {fmtDim(roundBarSpec.length, unitSystem)}</div>
          </Html>
        </group>
      )}
      {showStockBox && modelBounds && !roundBarSpec && (
        <group>
          <mesh raycast={() => null}>
            <boxGeometry args={stockDims} />
            <meshBasicMaterial
              color="#38bdf8"
              transparent
              opacity={0.04}
              depthWrite={false}
              side={THREE.DoubleSide}
            />
          </mesh>
          {stockEdgeGeo && (
            <lineSegments geometry={stockEdgeGeo} raycast={() => null} renderOrder={4}>
              <lineBasicMaterial color="#38bdf8" transparent opacity={0.72} />
            </lineSegments>
          )}
          <Html position={[0, stockDims[1] * 0.5 + 0.5, stockDims[2] * 0.5]} center style={{ pointerEvents: 'none' }}>
            <div style={labelStyle}>L {fmtDim(stockDims[0], unitSystem)}</div>
          </Html>
          <Html position={[stockDims[0] * 0.5, 0, stockDims[2] * 0.5]} center style={{ pointerEvents: 'none' }}>
            <div style={labelStyle}>H {fmtDim(stockDims[1], unitSystem)}</div>
          </Html>
          <Html position={[stockDims[0] * 0.5, -stockDims[1] * 0.5, 0]} center style={{ pointerEvents: 'none' }}>
            <div style={labelStyle}>W {fmtDim(stockDims[2], unitSystem)}</div>
          </Html>
        </group>
      )}
      
      <OrbitControls
        ref={orbitRef}
        makeDefault
        enableDamping
        dampingFactor={0.08}
        minDistance={baseDistance / 25}
        maxDistance={baseDistance * 20}
      />

      {showViewCube && (
        <GizmoHelper alignment="top-right" margin={[62, 68]}>
          <GizmoViewcube
            color="#1e293b"
            strokeColor="#334155"
            textColor="#e2e8f0"
            hoverColor="#06b6d4"
            opacity={0.92}
          />
        </GizmoHelper>
      )}

      {showGrid && (
        <Grid
          infiniteGrid
          cellSize={baseDistance / 10}
          sectionSize={baseDistance}
          sectionColor={"#4f4f4f"}
          fadeDistance={baseDistance * 5}
          fadeStrength={1}
        />
      )}
    </>
  );
};

export default Scene;
