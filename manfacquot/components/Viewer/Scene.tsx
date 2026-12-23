
import React, { useEffect, useRef, useState, useCallback } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { OrbitControls, Grid, Environment } from '@react-three/drei';
import * as THREE from 'three';
import Model from './Model';
import { ViewPreset, SupportedExtensions, FeatureMeshMap, ViewerColorMode, CameraFocusTarget } from '../../types/types';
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
}

const Scene: React.FC<SceneProps> = ({ 
  modelUrl, fileExtension, view, isViewLocked, onUserInteraction,
  viewportMode, material, lighting, animation, zoomLevel,
  showGrid, showAxes, resetKey, onLoadComplete,
  featureMap, highlightedFeatureIds, hoveredFeatureId,
  featureCategoryColors, featureDifficultyMap, colorMode,
  xrayMode, focusTarget, onFeatureClick, onFeatureHover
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
      />
      
      <OrbitControls
        ref={orbitRef}
        makeDefault
        enableDamping
        dampingFactor={0.08}
        minDistance={baseDistance / 25}
        maxDistance={baseDistance * 20}
      />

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
