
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
}

export type ViewerColorMode = 'standard' | 'category' | 'difficulty';

export interface CameraFocusTarget {
  center: [number, number, number];
  radius: number;
  key: number;
}

