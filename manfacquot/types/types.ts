
export enum ViewPreset {
  ISO = 'Isometric',
  TOP = 'Top',
  FRONT = 'Front',
  RIGHT = 'Right',
  LEFT = 'Left',
}

export type SupportedExtensions = 'stl' | 'obj' | 'gltf' | 'glb';

export interface FeatureMeshEntry {
  tri_ranges: [number, number][];
  bbox: [number, number, number, number, number, number];
  centroid: [number, number, number];
  face_count: number;
  tri_count: number;
}

export interface FeatureMeshMap {
  version: number;
  total_triangles: number;
  part_bbox: [number, number, number, number, number, number];
  features: Record<string, FeatureMeshEntry>;
  edges?: number[];
  edge_segment_count?: number;
}

export type ViewerColorMode = 'standard' | 'category' | 'difficulty';

export type UnitSystem = 'mm' | 'in';

export interface SectionPlaneState {
  enabled: boolean;
  axis: 'x' | 'y' | 'z';
  position: number; // 0..1 along part extent
  flipped: boolean;
}

export type MeasurementPoint = [number, number, number];

export interface MeasurementItem {
  id: string;
  p1: MeasurementPoint;
  p2: MeasurementPoint;
  distanceMm: number;
  dx: number;
  dy: number;
  dz: number;
}

export interface CameraFocusTarget {
  center: [number, number, number];
  radius: number;
  key: number;
}

