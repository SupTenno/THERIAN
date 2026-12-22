#!/usr/bin/env python3
"""Audit draft river LineStrings against a draft land-outline Polygon."""
from __future__ import annotations
import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def point(value: Any):
    if (not isinstance(value, list) or len(value) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float))
                   or not math.isfinite(v) for v in value)):
        return None
    return float(value[0]), float(value[1])


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def on_segment(p, a, b, eps=1e-8):
    if abs((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])) > eps:
        return False
    return (min(a[0],b[0])-eps <= p[0] <= max(a[0],b[0])+eps
            and min(a[1],b[1])-eps <= p[1] <= max(a[1],b[1])+eps)


def point_in_ring(p, ring):
    inside = False
    for i in range(len(ring)-1):
        a, b = ring[i], ring[i+1]
        if on_segment(p, a, b):
            return "boundary"
        if ((a[1] > p[1]) != (b[1] > p[1])
                and p[0] < (b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]):
            inside = not inside
    return "inside" if inside else "outside"


def segment_intersection(a, b, c, d, eps=1e-9):
    rx, rz = b[0]-a[0], b[1]-a[1]
    sx, sz = d[0]-c[0], d[1]-c[1]
    den = rx*sz-rz*sx
    qx, qz = c[0]-a[0], c[1]-a[1]
    if abs(den) <= eps:
        if abs(qx*rz-qz*rx) > eps:
            return None
        hits = [p for p in (a,b,c,d) if on_segment(p,a,b) and on_segment(p,c,d)]
        return hits[0] if hits else None
    t = (qx*sz-qz*sx)/den
    u = (qx*rz-qz*rx)/den
    if -eps <= t <= 1+eps and -eps <= u <= 1+eps:
        return (a[0]+t*rx, a[1]+t*rz)
    return None


def analyze(rivers_data: Any, outline_data: Any):
    result = {"errors": [], "warnings": [], "evaluated": False,
              "summary": {"rivers": 0, "fully_inside": 0, "boundary_crossing": 0,
                          "outside_endpoints": 0, "outside_vertices": 0},
              "rivers": []}
    if not isinstance(rivers_data, dict) or rivers_data.get("type") != "FeatureCollection":
        result["errors"].append("rivers: expected FeatureCollection")
        return result
    geom = outline_data.get("geometry") if isinstance(outline_data, dict) else None
    if not isinstance(geom, dict) or geom.get("type") != "Polygon":
        result["errors"].append("outline.geometry: expected Polygon")
        return result
    rings = geom.get("coordinates")
    if not isinstance(rings, list) or not rings or not isinstance(rings[0], list):
        result["errors"].append("outline.geometry.coordinates: missing exterior ring")
        return result
    raw = rings[0]
    ring = [point(p) for p in raw]
    if len(ring) < 4 or any(p is None for p in ring) or ring[0] != ring[-1]:
        result["errors"].append("outline exterior ring: invalid or not closed")
        return result
    ring = list(ring)
    if any(distance(ring[i], ring[i+1]) <= 1e-9 for i in range(len(ring)-1)):
        result["errors"].append("outline exterior ring: zero-length edge")
        return result
    for i in range(len(ring)-1):
        for j in range(i+1, len(ring)-1):
            if j == i+1 or (i == 0 and j == len(ring)-2):
                continue
            if segment_intersection(ring[i], ring[i+1], ring[j], ring[j+1]) is not None:
                result["errors"].append(f"outline exterior ring: self-intersection between edges {i} and {j}")
                return result
    features = rivers_data.get("features")
    if not isinstance(features, list):
        result["errors"].append("rivers.features: expected array")
        return result
    seen = set()
    for index, feature in enumerate(features):
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            result["errors"].append(f"features[{index}]: invalid feature")
            continue
        props = feature["properties"]
        if props.get("type") not in ("river", "hydrology_candidate") and not str(props.get("id","")).startswith("RIVER-CAND-"):
            continue
        fid = props.get("id")
        if not isinstance(fid, str) or not fid:
            result["errors"].append(f"features[{index}]: missing river id")
            continue
        if fid in seen:
            result["errors"].append(f"duplicate river id {fid!r}")
            continue
        seen.add(fid)
        line = feature.get("geometry")
        if not isinstance(line, dict) or line.get("type") != "LineString" or not isinstance(line.get("coordinates"), list) or len(line["coordinates"]) < 2:
            result["errors"].append(f"river {fid}: expected LineString")
            continue
        coords = [point(p) for p in line["coordinates"]]
        if any(p is None for p in coords):
            result["errors"].append(f"river {fid}: invalid coordinate")
            continue
        if any(distance(coords[i],coords[i+1]) <= 1e-9 for i in range(len(coords)-1)):
            result["errors"].append(f"river {fid}: zero-length segment")
            continue
        states = [point_in_ring(p, ring) for p in coords]
        crossings = []
        for i in range(len(coords)-1):
            for j in range(len(ring)-1):
                hit = segment_intersection(coords[i],coords[i+1],ring[j],ring[j+1])
                if hit is not None and not any(distance(hit,x["point"]) <= 1e-7 for x in crossings):
                    crossings.append({"line_segment":i,"outline_edge":j,
                                      "point":[round(hit[0],6),round(hit[1],6)]})
        outside_segments = []
        for i in range(len(coords)-1):
            midpoint=((coords[i][0]+coords[i+1][0])/2,(coords[i][1]+coords[i+1][1])/2)
            if point_in_ring(midpoint,ring) == "outside":
                outside_segments.append(i)
        endpoints = [states[0],states[-1]]
        item = {"id":fid,"start_position":endpoints[0],"end_position":endpoints[1],
                "inside_vertices":sum(s=="inside" for s in states),
                "boundary_vertices":sum(s=="boundary" for s in states),
                "outside_vertices":sum(s=="outside" for s in states),
                "boundary_crossings":crossings,"outside_segment_indices":outside_segments,
                "classification":"boundary_crossing" if (any(s=="outside" for s in states) or outside_segments) else
                    "fully_inside"}
        result["rivers"].append(item)
    result["summary"]["rivers"] = len(result["rivers"])
    result["summary"]["fully_inside"] = sum(x["classification"]=="fully_inside" for x in result["rivers"])
    result["summary"]["boundary_crossing"] = sum(x["classification"]=="boundary_crossing" for x in result["rivers"])
    result["summary"]["outside_endpoints"] = sum(x["start_position"]=="outside" or x["end_position"]=="outside" for x in result["rivers"])
    result["summary"]["outside_vertices"] = sum(x["outside_vertices"] for x in result["rivers"])
    if outline_data.get("status") not in ("approved", "confirmed"):
        result["warnings"].append("land outline is not approved; shoreline classifications are draft-only")
    if any(x.get("status") != "approved" for x in (f.get("properties",{}) for f in features if isinstance(f,dict)) if x.get("type") in ("river","hydrology_candidate") or str(x.get("id","")).startswith("RIVER-CAND-")):
        result["warnings"].append("one or more river features are not approved")
    result["evaluated"] = True
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rivers_geojson")
    parser.add_argument("outline_geojson")
    args=parser.parse_args()
    try:
        rivers=json.loads(Path(args.rivers_geojson).read_text(encoding="utf-8"))
        outline=json.loads(Path(args.outline_geojson).read_text(encoding="utf-8"))
    except (OSError,UnicodeError,json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}",file=sys.stderr)
        return 2
    result=analyze(rivers,outline)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result["errors"] else 0


if __name__=="__main__":
    sys.exit(main())
