"""
Crash-proof OpenCASCADE face-to-triangle mesh exporter.

Exports a STEP/IGES TopoDS_Shape directly to a standard binary STL alongside a
compact JSON sidecar (`_features.json`) mapping each FBM feature_id to its exact
triangle ranges, bounding box, centroid, face count, and triangle count.

Uses only BRepMesh_IncrementalMesh + BRep_Tool.Triangulation + TopTools maps
(avoids XCAF / RWGltf_CafWriter C++ SIGABRT crashes completely).
"""
import json
import logging
import math
import os
import struct
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _merge_ranges(ranges: List[Tuple[int, int]]) -> List[List[int]]:
    """Sort and merge contiguous or overlapping half-open [start, end) ranges."""
    if not ranges:
        return []
    sorted_r = sorted(ranges, key=lambda r: (r[0], r[1]))
    merged: List[List[int]] = [[sorted_r[0][0], sorted_r[0][1]]]
    for start, end in sorted_r[1:]:
        if start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1][1] = end
        else:
            merged.append([start, end])
    return merged


def _iter_occ_shape_list(shape_list):
    """Iterate a TopTools_ListOfShape across pythonocc versions."""
    try:
        for item in shape_list:
            yield item
        return
    except TypeError:
        pass
    from OCC.Core.TopTools import TopTools_ListIteratorOfListOfShape
    it = TopTools_ListIteratorOfListOfShape(shape_list)
    while it.More():
        yield it.Value()
        it.Next()


def _resolve_feature_face_indices(feature, face_map, edge_face_map, topabs_face, topabs_edge) -> set:
    """Resolve all 1-based face_map indices belonging to a single FBM feature."""
    indices = set()

    def _add_shape(obj):
        if obj is None or not hasattr(obj, "ShapeType"):
            return
        try:
            stype = obj.ShapeType()
        except Exception:
            return
        if stype == topabs_face:
            idx = face_map.FindIndex(obj)
            if idx > 0:
                indices.add(idx)
        elif stype == topabs_edge:
            if edge_face_map.Contains(obj):
                adj_faces = edge_face_map.FindFromKey(obj)
                for adj in _iter_occ_shape_list(adj_faces):
                    idx = face_map.FindIndex(adj)
                    if idx > 0:
                        indices.add(idx)

    for f in getattr(feature, "faces", None) or []:
        _add_shape(f)
    if not indices:
        for e in getattr(feature, "edges", None) or []:
            _add_shape(e)

    # Fallback: inspect feature.geometry dict values for TopoDS_Shape references
    if not indices:
        geom = getattr(feature, "geometry", None)
        if isinstance(geom, dict):
            for val in geom.values():
                if isinstance(val, dict):
                    for inner in val.values():
                        _add_shape(inner)
                else:
                    _add_shape(val)

    return indices


def _extract_brep_edge_segments(
    edge_face_map,
    face_map,
    BRep_Tool,
    TopLoc_Location,
    topods,
    max_segments: int = 25000,
) -> List[float]:
    """
    Extract crisp B-Rep edge polylines as flat [x0,y0,z0,x1,y1,z1,...] segments.
    Skips degenerated and closed seam edges so cylindrical surfaces look clean.
    """
    segments: List[float] = []
    max_floats = max_segments * 6

    try:
        num_edges = edge_face_map.Extent()
        for edge_idx in range(1, num_edges + 1):
            if len(segments) >= max_floats:
                break
            edge = topods.Edge(edge_face_map.FindKey(edge_idx))
            try:
                if BRep_Tool.Degenerated(edge):
                    continue
            except Exception:
                continue

            unique_faces = []
            seen_face_ids = set()
            for adj in _iter_occ_shape_list(edge_face_map.FindFromIndex(edge_idx)):
                f_id = face_map.FindIndex(adj)
                if f_id > 0 and f_id not in seen_face_ids:
                    seen_face_ids.add(f_id)
                    unique_faces.append(topods.Face(adj))

            if not unique_faces:
                continue

            # Skip closed cylindrical/toroidal seam edges (1 unique adjacent face)
            if len(unique_faces) == 1:
                try:
                    if BRep_Tool.IsClosed(edge, unique_faces[0]):
                        continue
                except Exception:
                    pass

            pts: List[Tuple[float, float, float]] = []
            adj_face = unique_faces[0]
            try:
                loc = TopLoc_Location()
                tri = BRep_Tool.Triangulation(adj_face, loc)
                if tri is not None:
                    poly = BRep_Tool.PolygonOnTriangulation(edge, tri, loc)
                    if poly is not None and poly.NbNodes() >= 2:
                        has_trsf = not loc.IsIdentity()
                        trsf = loc.Transformation() if has_trsf else None
                        nodes = poly.Nodes()
                        for i in range(nodes.Lower(), nodes.Upper() + 1):
                            node_id = nodes.Value(i)
                            p = tri.Node(node_id)
                            if has_trsf:
                                p = p.Transformed(trsf)
                            pts.append((p.X(), p.Y(), p.Z()))
            except Exception:
                pts = []

            if len(pts) < 2:
                try:
                    loc3 = TopLoc_Location()
                    poly3d = BRep_Tool.Polygon3D(edge, loc3)
                    if poly3d is not None and poly3d.NbNodes() >= 2:
                        has_trsf = not loc3.IsIdentity()
                        trsf = loc3.Transformation() if has_trsf else None
                        nodes = poly3d.Nodes()
                        for i in range(nodes.Lower(), nodes.Upper() + 1):
                            p = nodes.Value(i)
                            if has_trsf:
                                p = p.Transformed(trsf)
                            pts.append((p.X(), p.Y(), p.Z()))
                except Exception:
                    pts = []

            if len(pts) < 2:
                continue

            for i in range(len(pts) - 1):
                if len(segments) >= max_floats:
                    break
                x0, y0, z0 = pts[i]
                x1, y1, z1 = pts[i + 1]
                dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
                if dx * dx + dy * dy + dz * dz < 1e-8:
                    continue
                segments.extend((
                    round(x0, 3), round(y0, 3), round(z0, 3),
                    round(x1, 3), round(y1, 3), round(z1, 3),
                ))
    except Exception as exc:
        logger.warning(f"B-Rep edge extraction failed (continuing without edges): {exc}")
        return []

    return segments


def export_feature_mapped_stl(
    shape,
    raw_features: Optional[List],
    stl_output_path: str,
    feature_map_output_path: str,
    linear_deflection: float = 0.1,
    angular_deflection: float = 0.5,
) -> Optional[Dict]:
    """
    Tessellate `shape` face-by-face into binary STL and write a JSON feature map.

    Returns {"total_triangles": int, "mapped_features": int, "edge_segments": int}
    on success, or None if pythonocc-core is unavailable or tessellation produced
    zero triangles.
    """
    try:
        from OCC.Core.BRep import BRep_Tool
        from OCC.Core.BRepMesh import BRepMesh_IncrementalMesh
        from OCC.Core.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED
        from OCC.Core.TopExp import topexp
        from OCC.Core.TopLoc import TopLoc_Location
        from OCC.Core.TopoDS import topods
        from OCC.Core.TopTools import (
            TopTools_IndexedDataMapOfShapeListOfShape,
            TopTools_IndexedMapOfShape,
        )
    except ImportError as exc:
        logger.warning(f"Feature mesh exporter skipped (pythonocc unavailable): {exc}")
        return None

    if shape is None or (hasattr(shape, "IsNull") and shape.IsNull()):
        logger.warning("Feature mesh exporter received null shape.")
        return None

    try:
        # 1. Tessellate the solid shape once
        BRepMesh_IncrementalMesh(shape, linear_deflection, False, angular_deflection, True)

        # 2. Build deterministic face & edge->face topology maps
        face_map = TopTools_IndexedMapOfShape()
        topexp.MapShapes(shape, TopAbs_FACE, face_map)

        edge_face_map = TopTools_IndexedDataMapOfShapeListOfShape()
        topexp.MapShapesAndAncestors(shape, TopAbs_EDGE, TopAbs_FACE, edge_face_map)

        num_faces = face_map.Extent()
        if num_faces == 0:
            logger.warning("Feature mesh exporter found 0 faces in shape.")
            return None

        # 3. Walk faces deterministically and accumulate binary STL triangle records
        stl_records: List[bytes] = []
        face_tri_ranges: Dict[int, Tuple[int, int]] = {}
        face_bbox: Dict[int, List[float]] = {}
        face_centroid_sum: Dict[int, Tuple[float, float, float, int]] = {}

        part_min = [math.inf, math.inf, math.inf]
        part_max = [-math.inf, -math.inf, -math.inf]

        for face_idx in range(1, num_faces + 1):
            face = topods.Face(face_map.FindKey(face_idx))
            loc = TopLoc_Location()
            tri = BRep_Tool.Triangulation(face, loc)
            if tri is None:
                continue

            nb_tris = tri.NbTriangles()
            if nb_tris <= 0:
                continue

            has_transform = not loc.IsIdentity()
            trsf = loc.Transformation() if has_transform else None
            is_reversed = (face.Orientation() == TopAbs_REVERSED)

            tri_start = len(stl_records)
            fmin = [math.inf, math.inf, math.inf]
            fmax = [-math.inf, -math.inf, -math.inf]
            sx = sy = sz = 0.0
            vcount = 0

            for t in range(1, nb_tris + 1):
                n1, n2, n3 = tri.Triangle(t).Get()
                if is_reversed:
                    n2, n3 = n3, n2

                p1 = tri.Node(n1)
                p2 = tri.Node(n2)
                p3 = tri.Node(n3)
                if has_transform:
                    p1 = p1.Transformed(trsf)
                    p2 = p2.Transformed(trsf)
                    p3 = p3.Transformed(trsf)

                x1, y1, z1 = p1.X(), p1.Y(), p1.Z()
                x2, y2, z2 = p2.X(), p2.Y(), p2.Z()
                x3, y3, z3 = p3.X(), p3.Y(), p3.Z()

                # Outward normal via cross product (p2 - p1) x (p3 - p1)
                ux, uy, uz = x2 - x1, y2 - y1, z2 - z1
                vx, vy, vz = x3 - x1, y3 - y1, z3 - z1
                nx = uy * vz - uz * vy
                ny = uz * vx - ux * vz
                nz = ux * vy - uy * vx
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
                if nlen > 1e-12:
                    inv = 1.0 / nlen
                    nx *= inv
                    ny *= inv
                    nz *= inv
                else:
                    nx = ny = nz = 0.0

                stl_records.append(
                    struct.pack("<12fH", nx, ny, nz, x1, y1, z1, x2, y2, z2, x3, y3, z3, 0)
                )

                for px, py, pz in ((x1, y1, z1), (x2, y2, z2), (x3, y3, z3)):
                    if px < fmin[0]: fmin[0] = px
                    if py < fmin[1]: fmin[1] = py
                    if pz < fmin[2]: fmin[2] = pz
                    if px > fmax[0]: fmax[0] = px
                    if py > fmax[1]: fmax[1] = py
                    if pz > fmax[2]: fmax[2] = pz
                    sx += px
                    sy += py
                    sz += pz
                    vcount += 1

            tri_end = len(stl_records)
            if tri_end > tri_start:
                face_tri_ranges[face_idx] = (tri_start, tri_end)
                face_bbox[face_idx] = [fmin[0], fmin[1], fmin[2], fmax[0], fmax[1], fmax[2]]
                face_centroid_sum[face_idx] = (sx, sy, sz, vcount)
                for axis in range(3):
                    if fmin[axis] < part_min[axis]:
                        part_min[axis] = fmin[axis]
                    if fmax[axis] > part_max[axis]:
                        part_max[axis] = fmax[axis]

        total_tris = len(stl_records)
        if total_tris == 0:
            logger.warning("Feature mesh exporter produced 0 triangles.")
            return None

        # 4. Write standard binary STL
        os.makedirs(os.path.dirname(os.path.abspath(stl_output_path)), exist_ok=True)
        header = b"Quotanic Feature-Mapped STL".ljust(80, b"\x00")
        with open(stl_output_path, "wb") as stl_file:
            stl_file.write(header)
            stl_file.write(struct.pack("<I", total_tris))
            stl_file.write(b"".join(stl_records))

        # 5. Build compact per-feature JSON sidecar
        features_map: Dict[str, Dict] = {}
        for feat in raw_features or []:
            fid = getattr(feat, "feature_id", None)
            if fid is None:
                continue
            f_indices = _resolve_feature_face_indices(
                feat, face_map, edge_face_map, TopAbs_FACE, TopAbs_EDGE
            )
            ranges: List[Tuple[int, int]] = []
            bmin = [math.inf, math.inf, math.inf]
            bmax = [-math.inf, -math.inf, -math.inf]
            csx = csy = csz = 0.0
            cvcount = 0
            mapped_face_count = 0

            for f_idx in f_indices:
                tr = face_tri_ranges.get(f_idx)
                if not tr:
                    continue
                ranges.append(tr)
                mapped_face_count += 1
                fb = face_bbox[f_idx]
                if fb[0] < bmin[0]: bmin[0] = fb[0]
                if fb[1] < bmin[1]: bmin[1] = fb[1]
                if fb[2] < bmin[2]: bmin[2] = fb[2]
                if fb[3] > bmax[0]: bmax[0] = fb[3]
                if fb[4] > bmax[1]: bmax[1] = fb[4]
                if fb[5] > bmax[2]: bmax[2] = fb[5]
                sx, sy, sz, vc = face_centroid_sum[f_idx]
                csx += sx
                csy += sy
                csz += sz
                cvcount += vc

            if not ranges or cvcount == 0:
                continue

            merged_ranges = _merge_ranges(ranges)
            tri_count = sum(end - start for start, end in merged_ranges)
            features_map[str(fid)] = {
                "tri_ranges": merged_ranges,
                "bbox": [round(bmin[0], 3), round(bmin[1], 3), round(bmin[2], 3),
                         round(bmax[0], 3), round(bmax[1], 3), round(bmax[2], 3)],
                "centroid": [round(csx / cvcount, 3), round(csy / cvcount, 3), round(csz / cvcount, 3)],
                "face_count": mapped_face_count,
                "tri_count": tri_count,
            }

        edge_segments = _extract_brep_edge_segments(
            edge_face_map, face_map, BRep_Tool, TopLoc_Location, topods
        )
        edge_segment_count = len(edge_segments) // 6

        part_bbox = [
            round(part_min[0], 3), round(part_min[1], 3), round(part_min[2], 3),
            round(part_max[0], 3), round(part_max[1], 3), round(part_max[2], 3),
        ]
        payload = {
            "version": 2,
            "total_triangles": total_tris,
            "part_bbox": part_bbox,
            "features": features_map,
            "edges": edge_segments,
            "edge_segment_count": edge_segment_count,
        }

        os.makedirs(os.path.dirname(os.path.abspath(feature_map_output_path)), exist_ok=True)
        with open(feature_map_output_path, "w", encoding="utf-8") as mf:
            json.dump(payload, mf, separators=(",", ":"))

        logger.info(
            f"Feature-mapped STL exported: {total_tris} triangles, "
            f"{len(features_map)}/{len(raw_features or [])} features mapped, "
            f"{edge_segment_count} edge segments."
        )
        return {
            "total_triangles": total_tris,
            "mapped_features": len(features_map),
            "edge_segments": edge_segment_count,
        }

    except Exception as exc:
        logger.error(f"Feature-mapped STL export failed: {exc}", exc_info=True)
        return None
