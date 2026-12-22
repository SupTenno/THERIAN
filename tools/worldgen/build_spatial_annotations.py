#!/usr/bin/env python3
"""Create non-structural kingdom, settlement, route and exploration annotations."""
from __future__ import annotations
import argparse, json, heapq
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter

try:
    from tools.worldgen.raster_contract import canonical_metadata, sha256_file, validate_heightmap_array, validate_npz_archive, validate_source_fingerprint, generation_manifest_from_archive, validate_generation_manifest
except ModuleNotFoundError:  # direct script execution from tools/worldgen
    from raster_contract import canonical_metadata, sha256_file, validate_heightmap_array, validate_npz_archive, validate_source_fingerprint, generation_manifest_from_archive, validate_generation_manifest
from scipy.special import expit

SIZE=1200
REGION_IDS=(
    "REG-NORTH-FORESTS",
    "REG-EAST-HIGHLANDS",
    "REG-WEST-VALLEYS",
    "REG-CENTRAL-PLAINS",
    "REG-SOUTH-COAST",
)

def polygon_centroid(ring):
    pts=ring[:-1] if ring[0]==ring[-1] else ring
    a=cx=cz=0.0
    for i,(x1,z1) in enumerate(pts):
        x2,z2=pts[(i+1)%len(pts)]
        cross=x1*z2-x2*z1
        a+=cross; cx+=(x1+x2)*cross; cz+=(z1+z2)*cross
    if abs(a)<1e-8:
        return [float(np.mean([p[0] for p in pts])),float(np.mean([p[1] for p in pts]))]
    return [cx/(3*a),cz/(3*a)]

def sample_line(coords, step=8.0):
    out=[]
    for a,b in zip(coords[:-1],coords[1:]):
        dx=b[0]-a[0]; dz=b[1]-a[1]
        n=max(1,int(np.ceil(np.hypot(dx,dz)/step)))
        for i in range(n):
            t=i/n; out.append((int(round(a[0]+dx*t)),int(round(a[1]+dz*t))))
    out.append((int(round(coords[-1][0])),int(round(coords[-1][1]))))
    return out

def astar_land(start, goal, land, slope):
    """Slope-aware A* path over land only; returns X/Z coordinates."""
    h,w=land.shape
    sx,sz=start; gx,gz=goal
    if not (0<=sx<w and 0<=sz<h and 0<=gx<w and 0<=gz<h):
        return []
    if not land[sz,sx] or not land[gz,gx]:
        return []
    gscore=np.full((h,w),np.inf,dtype=np.float32)
    parent=np.full((h,w),-1,dtype=np.int32)
    gscore[sz,sx]=0.0
    heap=[(float(np.hypot(gx-sx,gz-sz)),0.0,sz*w+sx)]
    moves=((-1,-1,1.4142135623730951),(-1,0,1.0),(-1,1,1.4142135623730951),(0,-1,1.0),
           (0,1,1.0),(1,-1,1.4142135623730951),(1,0,1.0),(1,1,1.4142135623730951))
    while heap:
        _,cost,idx=heapq.heappop(heap)
        z,x=divmod(idx,w)
        if cost>float(gscore[z,x])+1e-5: continue
        if (x,z)==(gx,gz): break
        for dz,dx,step in moves:
            nz,nx=z+dz,x+dx
            if nz<0 or nx<0 or nz>=h or nx>=w or not land[nz,nx]: continue
            # Do not allow a diagonal path to squeeze between two blocked cells.
            if dz != 0 and dx != 0 and (not land[z,nx] or not land[nz,x]): continue
            grade=max(float(slope[z,x]),float(slope[nz,nx]))
            next_cost=cost+step*(1.0+grade*28.0)
            if next_cost+1e-5<float(gscore[nz,nx]):
                gscore[nz,nx]=next_cost
                parent[nz,nx]=idx
                heuristic=float(np.hypot(gx-nx,gz-nz))
                heapq.heappush(heap,(next_cost+heuristic,next_cost,nz*w+nx))
    if not np.isfinite(gscore[gz,gx]): return []
    path=[]; idx=gz*w+gx
    while idx>=0:
        z,x=divmod(int(idx),w); path.append([x,z])
        if (x,z)==(sx,sz): break
        idx=int(parent[z,x])
    if not path or path[-1]!=[sx,sz]: return []
    path.reverse()
    return path


def assess_site_access(candidate_sites, settlements, walkable, slope):
    """Connect each candidate site to the nearest reachable existing settlement; no endpoint snapping."""
    if walkable.ndim != 2 or slope.shape != walkable.shape:
        raise ValueError("Walkable and slope rasters must share a 2D shape")
    h, w = walkable.shape
    results = []
    for candidate in candidate_sites:
        cx, cz = candidate["coordinates"]
        if not (isinstance(cx, (int, float)) and isinstance(cz, (int, float))
                and np.isfinite(cx) and np.isfinite(cz)):
            raise ValueError("Candidate coordinates must be finite numbers")
        sx, sz = int(round(cx)), int(round(cz))
        if not (0 <= sx < w and 0 <= sz < h) or not walkable[sz, sx]:
            results.append({
                "candidate_id": candidate["id"],
                "status": "candidate_endpoint_not_walkable",
                "reachable_settlement_id": None,
                "path_length_cells": None,
            })
            continue
        ordered = sorted(
            settlements,
            key=lambda item: float(np.hypot(item["coordinates"][0] - sx,
                                            item["coordinates"][1] - sz))
        )
        connected = None
        for settlement in ordered:
            tx, tz = settlement["coordinates"]
            if not (isinstance(tx, (int, float)) and isinstance(tz, (int, float))
                    and np.isfinite(tx) and np.isfinite(tz)):
                raise ValueError("Settlement coordinates must be finite numbers")
            gx, gz = int(round(tx)), int(round(tz))
            if not (0 <= gx < w and 0 <= gz < h) or not walkable[gz, gx]:
                continue
            path = astar_land((sx, sz), (gx, gz), walkable, slope)
            if path:
                length = sum(
                    float(np.hypot(b[0] - a[0], b[1] - a[1]))
                    for a, b in zip(path, path[1:])
                )
                connected = {
                    "candidate_id": candidate["id"],
                    "status": "connected_to_existing_settlement",
                    "reachable_settlement_id": settlement["id"],
                    "path_length_cells": round(length, 2),
                    "path": path,
                }
                break
        if connected is None:
            connected = {
                "candidate_id": candidate["id"],
                "status": "no_land_only_path_to_existing_settlement",
                "reachable_settlement_id": None,
                "path_length_cells": None,
            }
        results.append(connected)
    return results


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--heightmap",type=Path,default=Path("build/surface-first/therian-surface-first-heightmap-16bit.png"))
    ap.add_argument("--layers",type=Path,default=Path("build/natural-layers/therian-natural-layers.npz"))
    ap.add_argument("--atlas",type=Path,default=Path("world/maps/world-atlas-v0.2.geojson"))
    ap.add_argument("--outline",type=Path,default=Path("world/maps/continent-outline-v0.3.geojson"))
    ap.add_argument("--output",type=Path,default=Path("build/natural-layers/spatial-annotations.geojson"))
    args=ap.parse_args()
    from PIL import Image
    encoded=np.asarray(Image.open(args.heightmap))
    heightmap_errors=validate_heightmap_array(encoded)
    if heightmap_errors:
        raise ValueError("Invalid source heightmap: "+"; ".join(heightmap_errors))
    height=-100.0+encoded.astype(np.float32)/65535.0*250.0
    source_heightmap_sha256=sha256_file(args.heightmap)
    with np.load(args.layers, allow_pickle=False) as data:
        raster_metadata, archive_errors=validate_npz_archive(data,("land","river_mask","lake_mask"))
        generation_manifest, manifest_errors=generation_manifest_from_archive(data)
        archive_errors.extend(manifest_errors)
        if generation_manifest is not None:
            archive_errors.extend(validate_generation_manifest(
                generation_manifest,
                {"heightmap": args.heightmap, "outline": args.outline, "atlas": args.atlas,
                 "generator": Path(__file__).with_name("build_natural_layers.py"),
                 "raster_contract": Path(__file__).with_name("raster_contract.py")},
            ))
        if archive_errors:
            raise ValueError("Invalid natural-layer NPZ: "+"; ".join(archive_errors))
        fingerprint_errors=validate_source_fingerprint(raster_metadata,source_heightmap_sha256)
        if fingerprint_errors:
            raise ValueError("Natural-layer source mismatch: "+"; ".join(fingerprint_errors))
        land=data["land"].astype(bool)
        river=data["river_mask"].astype(bool)
        lake=data["lake_mask"].astype(bool)
    atlas=json.loads(args.atlas.read_text(encoding="utf-8"))
    freshwater=river|lake
    route_walkable=land & ~freshwater
    water_dist=distance_transform_edt(~freshwater)
    coast_dist=distance_transform_edt(land)
    gx,gz=np.gradient(height)
    slope=np.hypot(gx,gz)*0.55
    rough=np.sqrt(np.maximum(gaussian_filter(height*height, sigma=9)-gaussian_filter(height,sigma=9)**2,0))
    habitable=land & ~freshwater & (height>7) & (height<58) & (slope<0.16)
    water_score=np.exp(-((water_dist-38)/34)**2)
    elevation_score=np.exp(-((height-28)/22)**2)
    settle_score=expit((0.07-slope)*65)*water_score*elevation_score
    settle_score[~habitable]=0
    features=[]
    settlement_site_options=[]
    regions=[f for f in atlas["features"] if f.get("properties",{}).get("type")=="natural_region"]
    region_index_by_id={rid:index for index,rid in enumerate(REGION_IDS)}
    atlas_region_ids={f.get("properties",{}).get("id") for f in regions}
    missing_regions=set(REGION_IDS)-atlas_region_ids
    extra_regions=atlas_region_ids-set(REGION_IDS)
    if missing_regions or extra_regions:
        raise ValueError(
            f"Natural region IDs do not match the generator schema; "
            f"missing={sorted(missing_regions)}, extra={sorted(extra_regions)}"
        )
    for reg in regions:
        rid=reg["properties"]["id"]
        # Reuse existing atlas polygons as natural-region boundaries.
        features.append({"type":"Feature","properties":{"id":rid,"annotation":"natural_boundary_reference","status":"proposed_source_geometry","buildings":False},"geometry":reg["geometry"]})
        mask=data["region_id"]==region_index_by_id[rid]
        # Greedy separated candidates, ranked by gentle relief and freshwater access.
        score=np.where(land & mask,settle_score,-1)
        chosen=[]
        for _ in range(2):
            flat=int(np.argmax(score)); z,x=divmod(flat,SIZE)
            if score[z,x] <= 0: break
            chosen.append((x,z,float(score[z,x])))
            yy,xx=np.ogrid[:SIZE,:SIZE]
            score[(xx-x)**2+(yy-z)**2<120**2]=-1
        for n,(x,z,sc) in enumerate(chosen,1):
            features.append({"type":"Feature","properties":{"id":f"{rid}-SETTLEMENT-OPTION-{n}","annotation":"settlement_opportunity","region_id":rid,"score":round(sc,4),"near_freshwater_blocks":round(float(water_dist[z,x]),1),"elevation_relative":round(float(height[z,x]),1),"slope":round(float(slope[z,x]),4),"status":"candidate_only","buildings":False},"geometry":{"type":"Point","coordinates":[x,z]}})
            settlement_site_options.append({"id":f"{rid}-SETTLEMENT-OPTION-{n}","coordinates":[x,z]})
    # Kingdom boundaries and centroid-based future centre candidates.
    kingdoms=[f for f in atlas["features"] if f.get("properties",{}).get("type")=="political_region"]
    for kingdom in kingdoms:
        features.append({"type":"Feature","properties":{"id":kingdom["properties"]["id"],"annotation":"future_kingdom_boundary_reference","status":"proposed_source_geometry","buildings":False},"geometry":kingdom["geometry"]})
        centre=polygon_centroid(kingdom["geometry"]["coordinates"][0])
        x0,z0=int(round(centre[0])),int(round(centre[1]))
        if 0<=x0<SIZE and 0<=z0<SIZE:
            # Snap the conceptual centre to a nearby buildable pixel.
            z1=max(0,z0-100); z2=min(SIZE,z0+101); x1=max(0,x0-100); x2=min(SIZE,x0+101)
            local=settle_score[z1:z2,x1:x2].copy()
            if local.size and local.max()>0:
                iz,ix=np.unravel_index(int(local.argmax()),local.shape); x=x1+ix; z=z1+iz
                features.append({"type":"Feature","properties":{"id":kingdom["properties"]["id"]+"-CENTRE-OPTION","annotation":"future_kingdom_centre","score":round(float(settle_score[z,x]),4),"status":"candidate_only","buildings":False},"geometry":{"type":"Point","coordinates":[x,z]}})
    # Preserve atlas trade routes as planning lines; measure land coverage and steep sections.
    routes=[f for f in atlas["features"] if f.get("properties",{}).get("type")=="trade_route"]
    route_report=[]
    for route in routes:
        coords=route["geometry"]["coordinates"]
        if len(coords)<2:
            raise ValueError(f"Trade route {route['properties'].get('id')} has fewer than two points")
        samples=sample_line(coords)
        valid=[(x,z) for x,z in samples if 0<=x<SIZE and 0<=z<SIZE]
        on_land=sum(bool(land[z,x]) for x,z in valid)
        in_bounds_share=len(valid)/max(1,len(samples))
        land_share=on_land/max(1,len(valid))
        max_slope=max((float(slope[z,x]) for x,z in valid),default=0)
        rid=route["properties"]["id"]
        features.append({"type":"Feature","properties":{"id":rid,"annotation":"conceptual_trade_route","status":"proposed_ungraded","in_bounds_sample_share":round(in_bounds_share,3),"land_sample_share":round(land_share,3),"max_sampled_slope":round(max_slope,4),"construction":False},"geometry":route["geometry"]})
        route_report.append({"id":rid,"sample_count":len(samples),"in_bounds_sample_share":in_bounds_share,"land_sample_share":land_share,"max_sampled_slope":max_slope})
        start=(int(round(coords[0][0])),int(round(coords[0][1])))
        goal=(int(round(coords[-1][0])),int(round(coords[-1][1])))
        revised=astar_land(start,goal,route_walkable,slope)
        if not revised:
            if not (0 <= start[0] < SIZE and 0 <= start[1] < SIZE
                    and 0 <= goal[0] < SIZE and 0 <= goal[1] < SIZE):
                failure_reason="source_endpoint_outside_map"
            elif not land[start[1],start[0]]:
                failure_reason="source_start_endpoint_not_on_land"
            elif freshwater[start[1],start[0]]:
                failure_reason="source_start_endpoint_on_freshwater"
            elif not land[goal[1],goal[0]]:
                failure_reason="source_goal_endpoint_not_on_land"
            elif freshwater[goal[1],goal[0]]:
                failure_reason="source_goal_endpoint_on_freshwater"
            else:
                failure_reason="no_contiguous_land_path_found"
            route_report[-1].update(status="failed", failure_reason=failure_reason)
        else:
            route_report[-1].update(status="success", failure_reason=None)
            revised_max=max(float(slope[z,x]) for x,z in revised)
            revised_length=sum(
                float(np.hypot(second[0]-first[0],second[1]-first[1]))
                for first,second in zip(revised,revised[1:])
            )
            features.append({"type":"Feature","properties":{
                "id":rid+"-REVISED-CANDIDATE","annotation":"slope_aware_trade_route_option",
                "status":"derived_land_path_candidate","max_sampled_slope":round(revised_max,4),
                "length_blocks":round(revised_length,1),"construction":False
            },"geometry":{"type":"LineString","coordinates":revised}})
            # Water is excluded from route search; bridge sites need an explicit span model.
            route_report[-1]["revised_length_blocks"]=round(revised_length,1)
            route_report[-1]["revised_max_sampled_slope"]=revised_max
    # One high-relief exploration zone and one dungeon candidate per region.
    for reg in regions:
        rid=reg["properties"]["id"]; idx=region_index_by_id[rid]
        mask=land & (data["region_id"]==idx) & ~freshwater
        if not np.any(mask):
            continue
        dungeon_score=np.where(mask,(height/145)*0.55+(rough/18)*0.25+(slope/0.25)*0.20,0)
        flat=int(np.argmax(dungeon_score)); z,x=divmod(flat,SIZE)
        if dungeon_score[z,x]>0:
            features.append({"type":"Feature","properties":{"id":rid+"-DUNGEON-CANDIDATE","annotation":"underground_dungeon_site_candidate","score":round(float(dungeon_score[z,x]),4),"elevation_relative":round(float(height[z,x]),1),"surface_slope":round(float(slope[z,x]),4),"status":"exploration_only_no_entrance_or_structure","buildings":False},"geometry":{"type":"Point","coordinates":[x,z]}})
        zone_score=np.where(mask,(rough/20)*0.55+(height/145)*0.45,0)
        flat=int(np.argmax(zone_score)); z,x=divmod(flat,SIZE)
        if zone_score[z,x]>0:
            features.append({"type":"Feature","properties":{"id":rid+"-EXPLORATION-ZONE","annotation":"exploration_zone_anchor","suggested_radius_blocks":90,"status":"candidate_only_no_structures","buildings":False},"geometry":{"type":"Point","coordinates":[x,z]}})
    settlement_types={"city","independent_city","town","village","port","warehouse"}
    existing_settlements=[
        {"id":feature["properties"]["id"],"coordinates":feature["geometry"]["coordinates"]}
        for feature in atlas["features"]
        if feature.get("properties",{}).get("type") in settlement_types
        and feature.get("geometry",{}).get("type")=="Point"
    ]
    access_results=assess_site_access(
        settlement_site_options,existing_settlements,land & ~freshwater,slope
    )
    for result in access_results:
        if result["status"]=="connected_to_existing_settlement":
            features.append({"type":"Feature","properties":{
                "id":result["candidate_id"]+"-ACCESS-OPTION",
                "annotation":"candidate_access_path",
                "status":"derived_land_path_candidate",
                "settlement_id":result["reachable_settlement_id"],
                "path_length_cells":result["path_length_cells"],
                "construction":False,
            },"geometry":{"type":"LineString","coordinates":result["path"]}})
        result.pop("path",None)
    output={"type":"FeatureCollection","name":"THERIAN spatial annotations v0.1","metadata":{"coordinate_system":"LOCAL_XZ_1200","raster_grid":canonical_metadata(),"source_heightmap_sha256":source_heightmap_sha256,"generation_manifest":generation_manifest,"source_atlas":"world/maps/world-atlas-v0.2.geojson","status":"planning_annotations_only","game_origin_not_set":True,"no_structures_generated":True,"route_checks":route_report,"settlement_site_access":access_results},"features":features}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2,default=lambda value: value.item() if isinstance(value,np.generic) else str(value))+"\n",encoding="utf-8")
    print(json.dumps({"feature_count":len(features),"settlement_options":sum(f["properties"].get("annotation")=="settlement_opportunity" for f in features),"kingdom_centre_options":sum(f["properties"].get("annotation")=="future_kingdom_centre" for f in features),"dungeon_candidates":sum(f["properties"].get("annotation")=="underground_dungeon_site_candidate" for f in features),"route_report":route_report},ensure_ascii=False,indent=2,default=lambda value: value.item() if isinstance(value,np.generic) else str(value)))

if __name__=="__main__": main()
