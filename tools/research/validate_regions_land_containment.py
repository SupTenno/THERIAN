#!/usr/bin/env python3
"""Compare atlas region Polygon exterior rings with a draft continent outline."""
from __future__ import annotations
import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def point(value: Any):
    if (not isinstance(value,list) or len(value)!=2
            or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in value)):
        return None
    return float(value[0]),float(value[1])


def distance(a,b):
    return math.hypot(a[0]-b[0],a[1]-b[1])


def on_segment(p,a,b,eps=1e-8):
    return (abs((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))<=eps
            and min(a[0],b[0])-eps<=p[0]<=max(a[0],b[0])+eps
            and min(a[1],b[1])-eps<=p[1]<=max(a[1],b[1])+eps)


def point_in_ring(p,ring):
    inside=False
    for i in range(len(ring)-1):
        a,b=ring[i],ring[i+1]
        if on_segment(p,a,b):
            return "boundary"
        if ((a[1]>p[1])!=(b[1]>p[1])
                and p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]):
            inside=not inside
    return "inside" if inside else "outside"


def intersection(a,b,c,d,eps=1e-9):
    rx,rz=b[0]-a[0],b[1]-a[1]
    sx,sz=d[0]-c[0],d[1]-c[1]
    den=rx*sz-rz*sx
    qx,qz=c[0]-a[0],c[1]-a[1]
    if abs(den)<=eps:
        if abs(qx*rz-qz*rx)>eps:
            return None
        return next((p for p in (a,b,c,d) if on_segment(p,a,b) and on_segment(p,c,d)),None)
    t=(qx*sz-qz*sx)/den
    u=(qx*rz-qz*rx)/den
    if -eps<=t<=1+eps and -eps<=u<=1+eps:
        return a[0]+t*rx,a[1]+t*rz
    return None


def analyze(atlas: Any,outline: Any):
    result={"errors":[],"warnings":[],"evaluated":False,
            "summary":{"polygons":0,"within_outline":0,"crosses_outline":0,
                       "outside_or_disjoint":0,"outside_vertices":0,"boundary_intersections":0},
            "polygons":[]}
    if not isinstance(atlas,dict) or atlas.get("type")!="FeatureCollection" or not isinstance(atlas.get("features"),list):
        result["errors"].append("atlas: expected FeatureCollection")
        return result
    geom=outline.get("geometry") if isinstance(outline,dict) else None
    if not isinstance(geom,dict) or geom.get("type")!="Polygon":
        result["errors"].append("outline.geometry: expected Polygon")
        return result
    rings=geom.get("coordinates")
    if not isinstance(rings,list) or not rings or not isinstance(rings[0],list):
        result["errors"].append("outline: missing exterior ring")
        return result
    land=[point(p) for p in rings[0]]
    if len(land)<4 or any(p is None for p in land) or land[0]!=land[-1]:
        result["errors"].append("outline exterior ring: invalid or not closed")
        return result
    if any(distance(land[i],land[i+1])<=1e-9 for i in range(len(land)-1)):
        result["errors"].append("outline exterior ring: zero-length edge")
        return result
    for i in range(len(land)-1):
        for j in range(i+1,len(land)-1):
            if j==i+1 or (i==0 and j==len(land)-2):
                continue
            if intersection(land[i],land[i+1],land[j],land[j+1]) is not None:
                result["errors"].append(f"outline exterior ring: self-intersection edges {i},{j}")
                return result

    seen=set()
    for index,feature in enumerate(atlas["features"]):
        if not isinstance(feature,dict) or not isinstance(feature.get("properties"),dict):
            continue
        props=feature["properties"]
        if props.get("type") not in ("natural_region","political_region"):
            continue
        fid=props.get("id")
        if not isinstance(fid,str) or not fid:
            result["errors"].append(f"atlas.features[{index}]: region requires id")
            continue
        if fid in seen:
            result["errors"].append(f"duplicate region id {fid!r}")
            continue
        seen.add(fid)
        polygon=feature.get("geometry")
        coords=polygon.get("coordinates") if isinstance(polygon,dict) and polygon.get("type")=="Polygon" else None
        if not isinstance(coords,list) or not coords or not isinstance(coords[0],list):
            result["errors"].append(f"region {fid}: expected Polygon exterior ring")
            continue
        raw=coords[0]
        points=[point(p) for p in raw]
        if len(points)<4 or any(p is None for p in points) or points[0]!=points[-1]:
            result["errors"].append(f"region {fid}: invalid or open exterior ring")
            continue
        if any(distance(points[i],points[i+1])<=1e-9 for i in range(len(points)-1)):
            result["errors"].append(f"region {fid}: zero-length edge")
            continue
        invalid_ring=False
        for i in range(len(points)-1):
            for j in range(i+1,len(points)-1):
                if j==i+1 or (i==0 and j==len(points)-2):
                    continue
                if intersection(points[i],points[i+1],points[j],points[j+1]) is not None:
                    result["errors"].append(f"region {fid}: self-intersection between edges {i} and {j}")
                    invalid_ring=True
                    break
            if invalid_ring:
                break
        if invalid_ring:
            continue
        states=[point_in_ring(p,land) for p in points[:-1]]
        outside=sum(s=="outside" for s in states)
        hits=[]
        for i in range(len(points)-1):
            for j in range(len(land)-1):
                p=intersection(points[i],points[i+1],land[j],land[j+1])
                if p is not None and not any(distance(p,q)<=1e-7 for q in hits):
                    hits.append(p)
        if hits or outside:
            classification="crosses_outline"
        elif all(s=="outside" for s in states):
            classification="outside_or_disjoint"
        else:
            classification="within_outline"
        result["polygons"].append({
            "id":fid,"type":props["type"],"status":props.get("status"),
            "vertices":len(points)-1,"outside_vertices":outside,
            "boundary_intersections":[[round(p[0],6),round(p[1],6)] for p in hits],
            "classification":classification,
        })
    result["summary"]["polygons"]=len(result["polygons"])
    for key in ("within_outline","crosses_outline","outside_or_disjoint"):
        result["summary"][key]=sum(x["classification"]==key for x in result["polygons"])
    result["summary"]["outside_vertices"]=sum(x["outside_vertices"] for x in result["polygons"])
    result["summary"]["boundary_intersections"]=sum(len(x["boundary_intersections"]) for x in result["polygons"])
    if outline.get("status") not in ("approved","confirmed"):
        result["warnings"].append("land outline is not approved; containment results are draft-only")
    if any(x["status"]!="approved" for x in result["polygons"]):
        result["warnings"].append("one or more region polygons are not approved")
    if any(len(f.get("geometry",{}).get("coordinates",[]))>1 for f in atlas["features"]
           if isinstance(f,dict) and f.get("properties",{}).get("type") in ("natural_region","political_region")
           and isinstance(f.get("geometry"),dict) and f["geometry"].get("type")=="Polygon"):
        result["warnings"].append("polygon holes are not included in this exterior-ring containment audit")
    result["evaluated"]=True
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atlas_geojson")
    parser.add_argument("outline_geojson")
    args=parser.parse_args()
    try:
        atlas=json.loads(Path(args.atlas_geojson).read_text(encoding="utf-8"))
        outline=json.loads(Path(args.outline_geojson).read_text(encoding="utf-8"))
    except (OSError,UnicodeError,json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}",file=sys.stderr)
        return 2
    result=analyze(atlas,outline)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result["errors"] else 0


if __name__=="__main__":
    sys.exit(main())
