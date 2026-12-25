import React, { useEffect, useMemo, useRef } from 'react';
import { useLoader, useFrame } from '@react-three/fiber';
import { Center, useGLTF, Html, Line } from '@react-three/drei';
import * as THREE from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader';
import {
  FeatureMeshMap,
  SupportedExtensions,
  ViewerColorMode,
  UnitSystem,
  MeasurementItem,
  MeasurementPoint,
} from '../../types/types';

interface ModelComponentProps {
  url: string;
  viewportMode: 'solid' | 'wireframe';
  materialOverride: { color: string, isOverride: boolean };
  featureMap?: FeatureMeshMap | null;
  highlightedFeatureIds?: number[];
  hoveredFeatureId?: number | null;
  featureCategoryColors?: Record<number, string>;
  featureDifficultyMap?: Record<number, number>;
  colorMode?: ViewerColorMode;
  xrayMode?: boolean;
  onFeatureClick?: (featureId: number | null) => void;
  onFeatureHover?: (featureId: number | null) => void;
  showEdges?: boolean;
  clippingPlanes?: THREE.Plane[];
  measureMode?: boolean;
  measurements?: MeasurementItem[];
  pendingMeasurePoint?: MeasurementPoint | null;
  onMeasurePointClick?: (point: MeasurementPoint) => void;
  onRemoveMeasurement?: (id: string) => void;
  unitSystem?: UnitSystem;
}

const disposeObject3D = (root: THREE.Object3D | null | undefined) => {
  if (!root) return;
  root.traverse((child: any) => {
    if (child.geometry) {
      child.geometry.dispose();
    }
    const materials = Array.isArray(child.material) ? child.material : [child.material];
    materials.forEach((mat: any) => {
      if (!mat) return;
      Object.values(mat).forEach((val: any) => {
        if (val && typeof val.dispose === 'function' && val.isTexture) {
          val.dispose();
        }
      });
      if (typeof mat.dispose === 'function') {
        mat.dispose();
      }
    });
  });
};

const applyMaterialSettings = (obj: any, mode: string, override: any) => {
  obj.traverse((child: any) => {
    if (child.isMesh) {
      child.castShadow = true;
      child.receiveShadow = true;
      if (child.material) {
        child.material.wireframe = mode === 'wireframe';
        if (override.isOverride) {
          child.material.color.set(override.color);
        }
      }
    }
  });
};

const difficultyToColor = (score: number, out: THREE.Color) => {
  // Smooth heatmap: 1 (green) -> 4 (yellow-lime) -> 6.5 (orange) -> 10 (red)
  const clamped = Math.max(1, Math.min(10, score));
  if (clamped < 4) {
    const t = (clamped - 1) / 3;
    out.set('#22c55e').lerp(new THREE.Color('#eab308'), t);
  } else if (clamped < 7) {
    const t = (clamped - 4) / 3;
    out.set('#eab308').lerp(new THREE.Color('#f97316'), t);
  } else {
    const t = (clamped - 7) / 3;
    out.set('#f97316').lerp(new THREE.Color('#ef4444'), t);
  }
  return out;
};

const buildOverlayGeometry = (
  source: THREE.BufferGeometry,
  featureMap: FeatureMeshMap | null | undefined,
  featureIds: number[]
): THREE.BufferGeometry | null => {
  if (!featureMap || featureIds.length === 0) return null;
  const posAttr = source.getAttribute('position');
  const normAttr = source.getAttribute('normal');
  if (!posAttr) return null;
  const totalTris = Math.floor(posAttr.count / 3);

  const uniqueRanges: [number, number][] = [];
  featureIds.forEach((fid) => {
    const entry = featureMap.features?.[String(fid)];
    if (!entry?.tri_ranges) return;
    entry.tri_ranges.forEach(([s, e]) => {
      const start = Math.max(0, Math.min(totalTris, s));
      const end = Math.max(start, Math.min(totalTris, e));
      if (end > start) uniqueRanges.push([start, end]);
    });
  });
  if (uniqueRanges.length === 0) return null;

  // Deduplicate/merge overlapping triangle ranges so shared faces are never drawn twice
  uniqueRanges.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const merged: [number, number][] = [uniqueRanges[0]];
  for (let i = 1; i < uniqueRanges.length; i++) {
    const [s, e] = uniqueRanges[i];
    const last = merged[merged.length - 1];
    if (s <= last[1]) {
      if (e > last[1]) last[1] = e;
    } else {
      merged.push([s, e]);
    }
  }

  let triCount = 0;
  for (const [s, e] of merged) triCount += e - s;
  if (triCount === 0) return null;

  const positions = new Float32Array(triCount * 9);
  const normals = normAttr ? new Float32Array(triCount * 9) : null;
  const posArr = posAttr.array as Float32Array;
  const normArr = normAttr ? (normAttr.array as Float32Array) : null;

  let writeOffset = 0;
  for (const [s, e] of merged) {
    const srcStart = s * 9;
    const srcEnd = e * 9;
    positions.set(posArr.subarray(srcStart, srcEnd), writeOffset);
    if (normals && normArr) {
      normals.set(normArr.subarray(srcStart, srcEnd), writeOffset);
    }
    writeOffset += srcEnd - srcStart;
  }

  const overlay = new THREE.BufferGeometry();
  overlay.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  if (normals) {
    overlay.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
  } else {
    overlay.computeVertexNormals();
  }
  return overlay;
};

// STL Loader Component
const STLModel: React.FC<ModelComponentProps> = ({
  url,
  viewportMode,
  materialOverride,
  featureMap = null,
  highlightedFeatureIds = [],
  hoveredFeatureId = null,
  featureCategoryColors = {},
  featureDifficultyMap = {},
  colorMode = 'standard',
  xrayMode = false,
  onFeatureClick,
  onFeatureHover,
  showEdges = false,
  clippingPlanes = [],
  measureMode = false,
  measurements = [],
  pendingMeasurePoint = null,
  onMeasurePointClick,
  onRemoveMeasurement,
  unitSystem = 'mm',
}) => {
  const loadedGeometry = useLoader(STLLoader, url, (loader) => {
    loader.setCrossOrigin('anonymous');
  });

  // Clone cached geometry so attaching color attributes / disposing never corrupts useLoader's cache
  const baseGeometry = useMemo(() => {
    const cloned = loadedGeometry.clone();
    if (!cloned.getAttribute('normal')) {
      cloned.computeVertexNormals();
    }
    cloned.computeBoundingBox();
    return cloned;
  }, [loadedGeometry]);

  const pinRadius = useMemo(() => {
    const box = baseGeometry.boundingBox;
    if (!box) return 0.7;
    const sz = new THREE.Vector3();
    box.getSize(sz);
    const diag = sz.length();
    return Math.min(Math.max(diag * 0.0085, 0.35), 2.5);
  }, [baseGeometry]);

  const materialRef = useRef<THREE.MeshStandardMaterial>(null);
  const pointerDownPos = useRef<{ x: number; y: number } | null>(null);
  const lastHoveredRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      baseGeometry.dispose();
      materialRef.current?.dispose();
    };
  }, [baseGeometry]);

  // Build triangle -> feature_id picking table (smallest feature wins when faces overlap)
  const triToFeatureId = useMemo(() => {
    const posAttr = baseGeometry.getAttribute('position');
    const totalTris = posAttr ? Math.floor(posAttr.count / 3) : 0;
    const table = new Int32Array(totalTris).fill(-1);
    if (!featureMap?.features || totalTris === 0) return table;

    const entries = Object.entries(featureMap.features)
      .map(([k, v]) => ({ fid: parseInt(k, 10), entry: v }))
      .filter((x) => Number.isFinite(x.fid) && Array.isArray(x.entry?.tri_ranges))
      // Paint largest features first so smaller holes/fillets override them on click/hover
      .sort((a, b) => (b.entry.tri_count || 0) - (a.entry.tri_count || 0));

    for (const { fid, entry } of entries) {
      for (const [s, e] of entry.tri_ranges) {
        const start = Math.max(0, Math.min(totalTris, s));
        const end = Math.max(start, Math.min(totalTris, e));
        for (let t = start; t < end; t++) {
          table[t] = fid;
        }
      }
    }
    return table;
  }, [baseGeometry, featureMap]);

  const hasVertexColors = Boolean(featureMap && !materialOverride.isOverride);
  const hasHighlight = highlightedFeatureIds.length > 0;

  // Update vertex colors only when colorMode / map / selection changes (never inside useFrame)
  useEffect(() => {
    if (!hasVertexColors) {
      if (baseGeometry.getAttribute('color')) {
        baseGeometry.deleteAttribute('color');
      }
      return;
    }

    const posAttr = baseGeometry.getAttribute('position');
    const totalTris = posAttr ? Math.floor(posAttr.count / 3) : 0;
    if (totalTris === 0) return;

    let colorAttr = baseGeometry.getAttribute('color') as THREE.BufferAttribute | undefined;
    if (!colorAttr || colorAttr.count !== posAttr.count) {
      colorAttr = new THREE.BufferAttribute(new Float32Array(posAttr.count * 3), 3);
      baseGeometry.setAttribute('color', colorAttr);
    }

    const colors = colorAttr.array as Float32Array;
    const baseColor = new THREE.Color(hasHighlight && colorMode === 'standard' ? '#334155' : '#4b7bec');
    const unmappedColor = new THREE.Color(hasHighlight ? '#334155' : '#475569');
    const tmp = new THREE.Color();

    // Pre-fill all vertices with base/unmapped color
    const fillColor = colorMode === 'standard' ? baseColor : unmappedColor;
    for (let v = 0; v < posAttr.count; v++) {
      const o = v * 3;
      colors[o] = fillColor.r;
      colors[o + 1] = fillColor.g;
      colors[o + 2] = fillColor.b;
    }

    if (colorMode === 'category' || colorMode === 'difficulty') {
      for (let t = 0; t < totalTris; t++) {
        const fid = triToFeatureId[t];
        if (fid < 0) continue;
        if (colorMode === 'category') {
          const hex = featureCategoryColors[fid];
          if (!hex) continue;
          tmp.set(hex);
        } else {
          const score = featureDifficultyMap[fid];
          if (typeof score !== 'number' || !Number.isFinite(score)) continue;
          difficultyToColor(score, tmp);
        }
        const o = t * 9;
        colors[o] = colors[o + 3] = colors[o + 6] = tmp.r;
        colors[o + 1] = colors[o + 4] = colors[o + 7] = tmp.g;
        colors[o + 2] = colors[o + 5] = colors[o + 8] = tmp.b;
      }
    }

    colorAttr.needsUpdate = true;
    if (materialRef.current) {
      materialRef.current.needsUpdate = true;
    }
  }, [
    baseGeometry,
    hasVertexColors,
    hasHighlight,
    colorMode,
    triToFeatureId,
    featureCategoryColors,
    featureDifficultyMap,
  ]);

  // Selected feature overlay geometry (always opaque with polygonOffset to avoid z-fighting)
  const highlightGeometry = useMemo(
    () => buildOverlayGeometry(baseGeometry, featureMap, highlightedFeatureIds),
    [baseGeometry, featureMap, highlightedFeatureIds]
  );

  // Hovered feature overlay geometry (skip if already in selected set)
  const hoverIds = useMemo(() => {
    if (hoveredFeatureId === null || hoveredFeatureId === undefined) return [];
    if (highlightedFeatureIds.includes(hoveredFeatureId)) return [];
    return [hoveredFeatureId];
  }, [hoveredFeatureId, highlightedFeatureIds]);

  const hoverGeometry = useMemo(
    () => buildOverlayGeometry(baseGeometry, featureMap, hoverIds),
    [baseGeometry, featureMap, hoverIds]
  );

  useEffect(() => {
    return () => {
      highlightGeometry?.dispose();
    };
  }, [highlightGeometry]);

  useEffect(() => {
    return () => {
      hoverGeometry?.dispose();
    };
  }, [hoverGeometry]);

  // Crisp B-Rep edge overlay geometry (prefer exact OCC edges from v2 sidecar, fallback to EdgesGeometry)
  const edgeGeometry = useMemo(() => {
    if (!showEdges) return null;
    if (featureMap?.edges && featureMap.edges.length >= 6) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(featureMap.edges, 3));
      return geo;
    }
    return new THREE.EdgesGeometry(baseGeometry, 24);
  }, [showEdges, featureMap, baseGeometry]);

  useEffect(() => {
    return () => {
      edgeGeometry?.dispose();
    };
  }, [edgeGeometry]);

  const hasClipping = clippingPlanes.length > 0;

  useEffect(() => {
    if (materialRef.current) {
      materialRef.current.wireframe = viewportMode === 'wireframe';
      materialRef.current.transparent = xrayMode;
      materialRef.current.opacity = xrayMode ? 0.22 : 1.0;
      materialRef.current.depthWrite = !xrayMode;
      materialRef.current.vertexColors = hasVertexColors;
      materialRef.current.clippingPlanes = clippingPlanes;
      materialRef.current.side = xrayMode || hasClipping ? THREE.DoubleSide : THREE.FrontSide;
      materialRef.current.color.set(
        materialOverride.isOverride
          ? materialOverride.color
          : hasVertexColors
            ? '#ffffff'
            : '#3b82f6'
      );
      materialRef.current.needsUpdate = true;
    }
  }, [viewportMode, xrayMode, hasVertexColors, materialOverride.isOverride, materialOverride.color, clippingPlanes, hasClipping]);

  const handlePointerDown = (e: any) => {
    pointerDownPos.current = { x: e.clientX, y: e.clientY };
  };

  const handleClick = (e: any) => {
    if (pointerDownPos.current) {
      const dx = e.clientX - pointerDownPos.current.x;
      const dy = e.clientY - pointerDownPos.current.y;
      if (Math.hypot(dx, dy) > 5) return; // Ignore orbit drags
    }

    if (measureMode && onMeasurePointClick) {
      e.stopPropagation();
      const localPt = e.object.worldToLocal(e.point.clone());
      onMeasurePointClick([localPt.x, localPt.y, localPt.z]);
      return;
    }

    if (!onFeatureClick || !featureMap) return;
    e.stopPropagation();
    const faceIdx = e.faceIndex;
    if (typeof faceIdx === 'number' && faceIdx >= 0 && faceIdx < triToFeatureId.length) {
      const fid = triToFeatureId[faceIdx];
      onFeatureClick(fid >= 0 ? fid : null);
    } else {
      onFeatureClick(null);
    }
  };

  const handlePointerMove = (e: any) => {
    if (measureMode) {
      document.body.style.cursor = 'crosshair';
      return;
    }
    if (!onFeatureHover || !featureMap) return;
    e.stopPropagation();
    const faceIdx = e.faceIndex;
    const fid =
      typeof faceIdx === 'number' && faceIdx >= 0 && faceIdx < triToFeatureId.length
        ? triToFeatureId[faceIdx]
        : -1;
    const nextHover = fid >= 0 ? fid : null;
    if (lastHoveredRef.current !== nextHover) {
      lastHoveredRef.current = nextHover;
      onFeatureHover(nextHover);
      document.body.style.cursor = nextHover !== null ? 'pointer' : 'auto';
    }
  };

  const handlePointerOut = () => {
    if (lastHoveredRef.current !== null) {
      lastHoveredRef.current = null;
      onFeatureHover?.(null);
    }
    document.body.style.cursor = 'auto';
  };

  const formatDist = (mm: number) =>
    unitSystem === 'in' ? `${(mm / 25.4).toFixed(3)} in` : `${mm.toFixed(2)} mm`;

  return (
    <group>
      <mesh
        geometry={baseGeometry}
        castShadow={!xrayMode}
        receiveShadow={!xrayMode}
        onPointerDown={handlePointerDown}
        onClick={handleClick}
        onPointerMove={handlePointerMove}
        onPointerOut={handlePointerOut}
      >
        <meshStandardMaterial
          ref={materialRef}
          color={materialOverride.isOverride ? materialOverride.color : hasVertexColors ? '#ffffff' : '#3b82f6'}
          vertexColors={hasVertexColors}
          metalness={0.45}
          roughness={0.42}
          transparent={xrayMode}
          opacity={xrayMode ? 0.22 : 1.0}
          depthWrite={!xrayMode}
          clippingPlanes={clippingPlanes}
          side={xrayMode || hasClipping ? THREE.DoubleSide : THREE.FrontSide}
        />
      </mesh>

      {/* Crisp B-Rep edge / silhouette overlay */}
      {showEdges && edgeGeometry && (
        <lineSegments geometry={edgeGeometry} raycast={() => null} renderOrder={1}>
          <lineBasicMaterial
            color={xrayMode ? '#cbd5e1' : '#0f172a'}
            transparent
            opacity={xrayMode ? 0.65 : 0.52}
            clippingPlanes={clippingPlanes}
          />
        </lineSegments>
      )}

      {hoverGeometry && (
        <mesh geometry={hoverGeometry} renderOrder={2} raycast={() => null}>
          <meshStandardMaterial
            color="#22d3ee"
            emissive="#083344"
            emissiveIntensity={0.65}
            metalness={0.3}
            roughness={0.35}
            polygonOffset
            polygonOffsetFactor={-1}
            polygonOffsetUnits={-1}
            clippingPlanes={clippingPlanes}
            side={THREE.DoubleSide}
          />
        </mesh>
      )}

      {highlightGeometry && (
        <mesh geometry={highlightGeometry} renderOrder={3} raycast={() => null}>
          <meshStandardMaterial
            color="#facc15"
            emissive="#713f12"
            emissiveIntensity={0.75}
            metalness={0.35}
            roughness={0.3}
            polygonOffset
            polygonOffsetFactor={-2}
            polygonOffsetUnits={-2}
            clippingPlanes={clippingPlanes}
            side={THREE.DoubleSide}
          />
        </mesh>
      )}

      {/* Pending 3D Measurement Endpoint */}
      {pendingMeasurePoint && (
        <mesh position={pendingMeasurePoint} raycast={() => null} renderOrder={10}>
          <sphereGeometry args={[pinRadius * 1.15, 16, 16]} />
          <meshBasicMaterial color="#10b981" depthTest={false} />
        </mesh>
      )}

      {/* Completed 3D Measurements */}
      {measurements.map((m) => {
        const mid: [number, number, number] = [
          (m.p1[0] + m.p2[0]) * 0.5,
          (m.p1[1] + m.p2[1]) * 0.5,
          (m.p1[2] + m.p2[2]) * 0.5,
        ];
        return (
          <group key={m.id}>
            <mesh position={m.p1} raycast={() => null} renderOrder={10}>
              <sphereGeometry args={[pinRadius, 14, 14]} />
              <meshBasicMaterial color="#10b981" depthTest={false} />
            </mesh>
            <mesh position={m.p2} raycast={() => null} renderOrder={10}>
              <sphereGeometry args={[pinRadius, 14, 14]} />
              <meshBasicMaterial color="#10b981" depthTest={false} />
            </mesh>
            <Line
              points={[m.p1, m.p2]}
              color="#10b981"
              lineWidth={2}
              depthTest={false}
              renderOrder={11}
            />
            <Html position={mid} center>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '4px',
                  background: 'rgba(6, 78, 59, 0.92)',
                  border: '1px solid rgba(16, 185, 129, 0.6)',
                  borderRadius: '999px',
                  padding: '2px 7px',
                  color: '#d1fae5',
                  fontSize: '10px',
                  fontWeight: 700,
                  whiteSpace: 'nowrap',
                  fontFamily: 'Inter, system-ui, sans-serif',
                  boxShadow: '0 2px 8px rgba(0,0,0,0.45)',
                }}
              >
                <span>{formatDist(m.distanceMm)}</span>
                {onRemoveMeasurement && (
                  <button
                    onClick={(ev) => {
                      ev.stopPropagation();
                      onRemoveMeasurement(m.id);
                    }}
                    title="Remove measurement"
                    style={{
                      background: 'transparent',
                      border: 'none',
                      color: '#6ee7b7',
                      cursor: 'pointer',
                      padding: 0,
                      lineHeight: 1,
                      fontSize: '12px',
                      fontWeight: 700,
                    }}
                  >
                    ×
                  </button>
                )}
              </div>
            </Html>
          </group>
        );
      })}
    </group>
  );
};

// OBJ Loader Component
const OBJModel: React.FC<ModelComponentProps> = ({ url, viewportMode, materialOverride }) => {
  const model = useLoader(OBJLoader, url, (loader) => {
    loader.setCrossOrigin('anonymous');
  });
  useEffect(() => {
    return () => {
      disposeObject3D(model);
    };
  }, [model]);
  useFrame(() => applyMaterialSettings(model, viewportMode, materialOverride));
  return <primitive object={model} />;
};

// GLTF/GLB Loader Component
const GLTFModel: React.FC<ModelComponentProps> = ({ url, viewportMode, materialOverride }) => {
  const { scene } = useGLTF(url, undefined, undefined, (loader: any) => {
    loader.setCrossOrigin('anonymous');
  });
  useEffect(() => {
    return () => {
      disposeObject3D(scene);
      useGLTF.clear(url);
    };
  }, [scene, url]);
  useFrame(() => applyMaterialSettings(scene, viewportMode, materialOverride));
  return <primitive object={scene} />;
};

interface ModelProps {
  modelUrl: string;
  fileExtension: SupportedExtensions;
  onLoad: (payload: { boundingBox: THREE.Box3; center?: THREE.Vector3 }) => void;
  viewportMode: 'solid' | 'wireframe';
  materialOverride: { color: string, isOverride: boolean };
  animation: any;
  featureMap?: FeatureMeshMap | null;
  highlightedFeatureIds?: number[];
  hoveredFeatureId?: number | null;
  featureCategoryColors?: Record<number, string>;
  featureDifficultyMap?: Record<number, number>;
  colorMode?: ViewerColorMode;
  xrayMode?: boolean;
  onFeatureClick?: (featureId: number | null) => void;
  onFeatureHover?: (featureId: number | null) => void;
  showEdges?: boolean;
  clippingPlanes?: THREE.Plane[];
  measureMode?: boolean;
  measurements?: MeasurementItem[];
  pendingMeasurePoint?: MeasurementPoint | null;
  onMeasurePointClick?: (point: MeasurementPoint) => void;
  onRemoveMeasurement?: (id: string) => void;
  unitSystem?: UnitSystem;
}

const Model: React.FC<ModelProps> = ({
  modelUrl,
  fileExtension,
  onLoad,
  viewportMode,
  materialOverride,
  animation,
  featureMap,
  highlightedFeatureIds,
  hoveredFeatureId,
  featureCategoryColors,
  featureDifficultyMap,
  colorMode,
  xrayMode,
  onFeatureClick,
  onFeatureHover,
  showEdges,
  clippingPlanes,
  measureMode,
  measurements,
  pendingMeasurePoint,
  onMeasurePointClick,
  onRemoveMeasurement,
  unitSystem,
}) => {
  const groupRef = useRef<THREE.Group>(null);

  useFrame((state) => {
    if (!groupRef.current) return;
    const t = state.clock.getElapsedTime();
    const group = groupRef.current;

    // Reset base transforms to Manual Orientation
    group.position.set(0, 0, 0);
    group.rotation.set(animation.orientation[0], animation.orientation[1], animation.orientation[2]);

    const speedFactor = (6 - animation.length); // length 1 -> 5 speed, length 5 -> 1 speed
    const ampFactor = animation.height === 'high' || animation.radius === 'high' || animation.angle === 'high' ? 2 : 1;

    // Procedural Animations
    switch (animation.type) {
      case 'rotate':
        group.rotation.x += t * animation.speed[0];
        group.rotation.y += t * animation.speed[1];
        group.rotation.z += t * animation.speed[2];
        break;
      case 'bounce':
        group.position.y = Math.sin(t * speedFactor) * ampFactor;
        break;
      case 'figure-eight':
        group.position.x = Math.sin(t * speedFactor) * ampFactor * 2;
        group.position.y = Math.sin(t * speedFactor * 2) * ampFactor;
        break;
      case 'hover':
        group.position.y = Math.sin(t * speedFactor) * 0.5 * ampFactor;
        break;
      case 'orbit':
        group.position.x = Math.sin(t * speedFactor) * 3 * ampFactor;
        group.position.z = Math.cos(t * speedFactor) * 3 * ampFactor;
        group.rotation.y = -t * speedFactor;
        break;
      case 'wobble':
        group.rotation.z = Math.sin(t * speedFactor) * 0.2 * ampFactor;
        group.rotation.x = Math.cos(t * speedFactor * 0.7) * 0.1 * ampFactor;
        break;
    }
  });

  const renderLoader = () => {
    const props = {
      url: modelUrl,
      viewportMode,
      materialOverride,
      featureMap,
      highlightedFeatureIds,
      hoveredFeatureId,
      featureCategoryColors,
      featureDifficultyMap,
      colorMode,
      xrayMode,
      onFeatureClick,
      onFeatureHover,
      showEdges,
      clippingPlanes,
      measureMode,
      measurements,
      pendingMeasurePoint,
      onMeasurePointClick,
      onRemoveMeasurement,
      unitSystem,
    };
    const cleanExt = String(fileExtension || '').split('?')[0].split('#')[0].toLowerCase();
    switch (cleanExt) {
      case 'stl': return <STLModel {...props} />;
      case 'obj': return <OBJModel {...props} />;
      case 'gltf':
      case 'glb': return <GLTFModel {...props} />;
      default: return null;
    }
  };

  return (
    <Center onCentered={onLoad}>
      <group ref={groupRef}>
        {renderLoader()}
      </group>
    </Center>
  );
};

export default Model;
