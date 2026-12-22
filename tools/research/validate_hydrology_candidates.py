#!/usr/bin/env python3
"""Warning-only geometry audit for algorithmic hydrology candidates."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
from typing import Any


def _line_parts(geometry: dict[str, Any]) -> list[list[list[float]]]:
    kind, coordinates = geometry.get("type"), geometry.get("coordinates", [])
    if kind == "LineString":
        return [coordinates]
    if kind == "MultiLineString":
        return coordinates
    return []


def _orientation(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(p, a, b, eps=1e-9):
    return (abs(_orientation(a, b, p)) <= eps and
            min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps and
            min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps)


def _segment_relation(a, b, c, d):
    """Return proper intersection, touch, overlap, or None."""
    o1, o2 = _orientation(a, b, c), _orientation(a, b, d)
    o3, o4 = _orientation(c, d, a), _orientation(c, d, b)
    if o1 * o2 < 0 and o3 * o4 < 0:
        return "proper"
    touches = [p for p, x, y in ((a, c, d), (b, c, d), (c, a, b), (d, a, b))
               if _on_segment(p, x, y)]
    if not touches:
        return None
    if abs(o1) <= 1e-9 and abs(o2) <= 1e-9:
        axis = 0 if abs(a[0] - b[0]) >= abs(a[1] - b[1]) else 1
        lo = max(min(a[axis], b[axis]), min(c[axis], d[axis]))
        hi = min(max(a[axis], b[axis]), max(c[axis], d[axis]))
        return "overlap" if hi - lo > 1e-9 else "touch"
    return "touch"


def _segments(parts):
    result = []
    for part_index, part in enumerate(parts):
        for segment_index, (a, b) in enumerate(zip(part, part[1:])):
            if (isinstance(a, list) and isinstance(b, list) and len(a) >= 2 and len(b) >= 2
                    and all(type(v) in (int, float) and math.isfinite(v) for v in a[:2] + b[:2])):
                result.append((part_index, segment_index, a[:2], b[:2]))
    return result


def _valid_line(feature):
    geometry = feature.get("geometry") or {}
    parts = _line_parts(geometry)
    errors = []
    if geometry.get("type") not in {"LineString", "MultiLineString"} or not parts:
        return parts, ["geometry must be a non-empty LineString or MultiLineString"]
    for pi, part in enumerate(parts):
        if len(part) < 2:
            errors.append(f"part {pi} has fewer than two vertices")
        for vi, point in enumerate(part):
            if (not isinstance(point, list) or len(point) < 2 or
                    any(type(value) not in (int, float) or not math.isfinite(value) for value in point[:2])):
                errors.append(f"part {pi} vertex {vi} is not a finite numeric coordinate pair")
                continue
            if not (0 <= point[0] <= 1200 and 0 <= point[1] <= 1200):
                errors.append(f"part {pi} vertex {vi} is outside LOCAL_XZ_1200")
        for si, (a, b) in enumerate(zip(part, part[1:])):
            valid_a = isinstance(a, list) and len(a) >= 2 and all(type(v) in (int, float) and math.isfinite(v) for v in a[:2])
            valid_b = isinstance(b, list) and len(b) >= 2 and all(type(v) in (int, float) and math.isfinite(v) for v in b[:2])
            if valid_a and valid_b and a[:2] == b[:2]:
                errors.append(f"part {pi} segment {si} has zero length")
    return parts, errors




def _point_relation(point, ring):
    inside = False
    for a, b in zip(ring, ring[1:]):
        if _on_segment(point, a, b):
            return "boundary"
        if (a[1] > point[1]) != (b[1] > point[1]):
            crossing_x = (b[0] - a[0]) * (point[1] - a[1]) / (b[1] - a[1]) + a[0]
            if point[0] < crossing_x:
                inside = not inside
    return "inside" if inside else "outside"


def _outline_ring(outline):
    if not isinstance(outline, dict):
        raise ValueError("outline must be a GeoJSON Feature or geometry")
    geometry = outline.get("geometry", outline)
    if geometry.get("type") != "Polygon":
        raise ValueError("outline geometry must be Polygon")
    rings = geometry.get("coordinates") or []
    if not rings or not isinstance(rings[0], list) or len(rings[0]) < 4 or rings[0][0] != rings[0][-1]:
        raise ValueError("outline exterior ring must be closed and contain at least four positions")
    for index, point in enumerate(rings[0]):
        if (not isinstance(point, list) or len(point) < 2 or
                any(type(value) not in (int, float) or not math.isfinite(value) for value in point[:2])):
            raise ValueError(f"outline exterior ring position {index} is not a finite numeric coordinate pair")
    return rings[0]


def _coastline_audit(parts, ring):
    endpoints, crossings = [], []
    for part_index, part in enumerate(parts):
        if len(part) < 2:
            continue
        for endpoint_name, point in (("start", part[0]), ("end", part[-1])):
            if isinstance(point, list) and len(point) >= 2 and all(type(v) in (int, float) and math.isfinite(v) for v in point[:2]):
                endpoints.append({"part": part_index, "endpoint": endpoint_name, "relation": _point_relation(point[:2], ring)})
        for segment_index, (a, b) in enumerate(zip(part, part[1:])):
            if not (isinstance(a, list) and isinstance(b, list) and len(a) >= 2 and len(b) >= 2):
                continue
            if not all(type(v) in (int, float) and math.isfinite(v) for v in a[:2] + b[:2]):
                continue
            for coast_index, (coast_a, coast_b) in enumerate(zip(ring, ring[1:])):
                relation = _segment_relation(a[:2], b[:2], coast_a, coast_b)
                if relation:
                    crossings.append({"part": part_index, "segment": segment_index, "coast_segment": coast_index, "relation": relation})
    return {"endpoints": endpoints, "coastline_relations": crossings}

def audit_hydrology_candidates(candidates: Any, atlas: Any, outline: Any = None) -> dict[str, Any]:
    if not isinstance(candidates, dict) or candidates.get("type") != "FeatureCollection":
        raise ValueError("candidates must be a GeoJSON FeatureCollection")
    if not isinstance(atlas, dict) or atlas.get("type") != "FeatureCollection":
        raise ValueError("atlas must be a GeoJSON FeatureCollection")
    candidate_features = [f for f in candidates.get("features", [])
                          if isinstance(f, dict) and isinstance((f.get("properties") or {}).get("id"), str)
                          and (f.get("properties") or {}).get("id", "").startswith("RIVER-CAND-")]
    atlas_features = [f for f in atlas.get("features", []) if isinstance(f, dict)]
    atlas_rivers = [f for f in atlas_features if (f.get("properties") or {}).get("type") == "river"]
    trade_routes = [f for f in atlas_features
                    if (f.get("properties") or {}).get("type") in {"trade_route", "route"}]
    reports, warnings = [], []
    coast_ring = _outline_ring(outline) if outline is not None else None
    valid_parts = {}
    for feature in candidate_features:
        props = feature.get("properties") or {}
        fid = props.get("id", "<missing>")
        parts, errors = _valid_line(feature)
        valid_parts[fid] = parts
        if props.get("status") != "proposed_algorithmic":
            warnings.append(f"{fid}: expected proposed_algorithmic status, found {props.get('status')!r}")
        if props.get("confidence") != "low":
            warnings.append(f"{fid}: confidence is not explicitly low")
        self_hits = []
        segments = _segments(parts)
        for i, (pi, si, a, b) in enumerate(segments):
            for pj, sj, c, d in segments[i + 1:]:
                if pi == pj and abs(si - sj) <= 1:
                    continue
                relation = _segment_relation(a, b, c, d)
                if relation:
                    self_hits.append({"part_a": pi, "segment_a": si, "part_b": pj,
                                      "segment_b": sj, "relation": relation})
        def compare(other_features):
            hits = []
            for other in other_features:
                oparts = _line_parts((other.get("geometry") or {}))
                for pi, si, a, b in segments:
                    for pj, sj, c, d in _segments(oparts):
                        relation = _segment_relation(a, b, c, d)
                        if relation:
                            hits.append({"feature_id": (other.get("properties") or {}).get("id", "<missing>"),
                                         "candidate_part": pi, "candidate_segment": si,
                                         "other_part": pj, "other_segment": sj, "relation": relation})
            return hits
        report_item = {"id": fid, "status": props.get("status"), "confidence": props.get("confidence"),
                       "vertex_count": sum(len(p) for p in parts), "errors": errors,
                       "self_intersections": self_hits,
                       "atlas_river_relations": compare(atlas_rivers),
                       "trade_route_relations": compare(trade_routes)}
        if coast_ring is not None:
            report_item["coastline"] = _coastline_audit(parts, coast_ring)
        reports.append(report_item)
        warnings.extend(f"{fid}: {error}" for error in errors)
        if self_hits:
            warnings.append(f"{fid}: self-intersection/touch/overlap detected")
    pairwise, shared_endpoints = [], []
    for i, first in enumerate(candidate_features):
        aid = (first.get("properties") or {}).get("id", "<missing>")
        for second in candidate_features[i + 1:]:
            bid = (second.get("properties") or {}).get("id", "<missing>")
            hits = []
            for pi, si, a, b in _segments(valid_parts.get(aid, [])):
                for pj, sj, c, d in _segments(valid_parts.get(bid, [])):
                    relation = _segment_relation(a, b, c, d)
                    if relation:
                        hits.append({"part_a": pi, "segment_a": si, "part_b": pj,
                                     "segment_b": sj, "relation": relation})
            if hits:
                pairwise.append({"candidate_a": aid, "candidate_b": bid, "relations": hits})
                if any(hit["relation"] == "touch" for hit in hits):
                    shared_endpoints.append({"candidate_a": aid, "candidate_b": bid,
                                             "note": "touching geometry; possible confluence, not proof of flow"})
    summary = {"candidate_count": len(candidate_features), "atlas_river_count": len(atlas_rivers),
               "trade_route_count": len(trade_routes),
               "invalid_candidate_count": sum(bool(item["errors"]) for item in reports),
               "self_intersection_count": sum(len(item["self_intersections"]) for item in reports),
               "candidate_pair_relation_count": len(pairwise),
               "candidate_atlas_river_relation_count": sum(len(item["atlas_river_relations"]) for item in reports),
               "candidate_trade_route_relation_count": sum(len(item["trade_route_relations"]) for item in reports)}
    if not candidates.get("status"):
        warnings.append("candidate FeatureCollection has no root status metadata")
    if not candidates.get("coordinate_system") and not (candidates.get("crs") or {}).get("properties", {}).get("name"):
        warnings.append("candidate FeatureCollection has no explicit coordinate-system metadata")
    return {"summary": summary, "candidates": reports, "pairwise_candidate_relations": pairwise,
            "shared_endpoint_candidates": shared_endpoints, "warnings": warnings,
            "limitations": ["No elevation, terrain, drainage basin, source, mouth, or flow direction is inferred.",
                            "Geometric contact does not prove hydrological connection or navigability.",
                            "No candidate is merged into the atlas or promoted from proposed_algorithmic."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates")
    parser.add_argument("atlas")
    parser.add_argument("--outline", help="optional draft coastline Polygon GeoJSON")
    args = parser.parse_args()
    try:
        candidates = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
        atlas = json.loads(Path(args.atlas).read_text(encoding="utf-8"))
        outline = json.loads(Path(args.outline).read_text(encoding="utf-8")) if args.outline else None
        report = audit_hydrology_candidates(candidates, atlas, outline)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"Cannot audit hydrology candidates: {exc}")
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
