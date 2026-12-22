#!/usr/bin/env python3
"""Warning-only topology checks for THERIAN draft polygon layers."""
from __future__ import annotations
import json
import sys
from pathlib import Path


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on_segment(p, a, b, eps=1e-7):
    return (abs(cross(a,b,p)) <= eps and
            min(a[0],b[0])-eps <= p[0] <= max(a[0],b[0])+eps and
            min(a[1],b[1])-eps <= p[1] <= max(a[1],b[1])+eps)


def point_relation(point, ring):
    inside = False
    for a,b in zip(ring,ring[1:]):
        if on_segment(point,a,b):
            return "boundary"
        if (a[1] > point[1]) != (b[1] > point[1]):
            x = (b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0]
            if point[0] < x:
                inside = not inside
    return "inside" if inside else "outside"


def proper_crossing(a,b,c,d,eps=1e-7):
    x1,x2=cross(a,b,c),cross(a,b,d)
    x3,x4=cross(c,d,a),cross(c,d,b)
    return x1*x2 < -eps and x3*x4 < -eps


def polygon_ring(feature):
    geom=feature.get("geometry") or {}
    if geom.get("type")!="Polygon":
        return None
    rings=geom.get("coordinates") or []
    return rings[0] if rings else None


def polygons_overlap(ring_a,ring_b):
    # Strict interior overlap only; shared borders are not counted as overlap.
    if any(point_relation(p,ring_b)=="inside" for p in ring_a[:-1]):
        return True
    if any(point_relation(p,ring_a)=="inside" for p in ring_b[:-1]):
        return True
    return any(proper_crossing(a,b,c,d)
               for a,b in zip(ring_a,ring_a[1:])
               for c,d in zip(ring_b,ring_b[1:]))


def audit_polygon_layers(outline_doc, atlas_doc):
    warnings=[]
    outline_geom=outline_doc.get("geometry",outline_doc)
    if outline_geom.get("type")!="Polygon":
        return ["outline: expected Polygon geometry"]
    outline_rings=outline_geom.get("coordinates") or []
    if not outline_rings:
        return ["outline: exterior ring is missing"]
    coast=outline_rings[0]
    features=atlas_doc.get("features",[])
    layers={}
    for feature in features:
        props=feature.get("properties") or {}
        kind=props.get("type")
        ring=polygon_ring(feature)
        if ring and kind in {"natural_region","political_region"}:
            layers.setdefault(kind,[]).append((props.get("id","<missing>"),ring))
            outside=[p for p in ring[:-1] if point_relation(p,coast)=="outside"]
            boundary=[p for p in ring[:-1] if point_relation(p,coast)=="boundary"]
            if outside:
                warnings.append(f"{props.get('id')}: {len(outside)} polygon vertex/vertices lie outside draft coastline")
            if boundary:
                warnings.append(f"{props.get('id')}: {len(boundary)} polygon vertex/vertices touch draft coastline")
    for kind,items in layers.items():
        for i,(id_a,ring_a) in enumerate(items):
            for id_b,ring_b in items[i+1:]:
                if polygons_overlap(ring_a,ring_b):
                    warnings.append(f"{kind}: {id_a} overlaps {id_b} in polygon interiors")
    return warnings


def main():
    if len(sys.argv)!=3:
        print("Usage: python validate_polygon_topology.py <outline.geojson> <atlas.geojson>")
        return 2
    try:
        outline=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        atlas=json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    except (OSError,UnicodeError,json.JSONDecodeError) as exc:
        print(f"Cannot read map data: {exc}")
        return 2
    warnings=audit_polygon_layers(outline,atlas)
    print(json.dumps({"warnings":warnings,"warning_count":len(warnings)},ensure_ascii=False,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
