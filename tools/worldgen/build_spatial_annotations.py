#!/usr/bin/env python3
"""Create non-structural kingdom, settlement, route and exploration annotations."""
from __future__ import annotations
import argparse, io, json, heapq
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.special import expit

from region_contract import REGION_IDS, region_features_by_id
from atomic_output import atomic_write_text
from provenance import sha256_bytes

SIZE=1200

def validate_spatial_inputs(heightmap: np.ndarray, layers: dict, size: int = SIZE) -> dict[str, np.ndarray]:
    if not isinstance(heightmap, np.ndarray) or heightmap.shape != (size, size):
        raise ValueError(f"Heightmap must have shape {size}x{size}")
    if heightmap.dtype != np.uint16:
        raise ValueError("Heightmap must use uint16 encoding")
    if not isinstance(layers, dict):
        raise ValueError("Natural layers must be provided as an array mapping")
    required = ("land", "river_mask", "lake_mask", "region_id")
    missing = [key for key in required if key not in layers]
    if missing:
        raise ValueError(f"Natural layers are missing arrays: {missing}")
    validated = {}
    for key in required:
        array = layers[key]
        if not isinstance(array, np.ndarray) or array.shape != (size, size):
            raise ValueError(f"Natural layer {key} must have shape {size}x{size}")
        if key == "region_id":
            if not np.issubdtype(array.dtype, np.integer):
                raise ValueError("Natural layer region_id must use an integer dtype")
            if np.any(array < 0) or np.any(array >= len(REGION_IDS)):
                raise ValueError("Natural layer region_id contains an unknown code")
        elif array.dtype != np.bool_:
            raise ValueError(f"Natural layer {key} must use boolean dtype")
        validated[key] = array
    land = validated["land"]
    if np.any(validated["river_mask"] & ~land):
        raise ValueError("Natural layer river_mask contains cells outside land")
    if np.any(validated["lake_mask"] & ~land):
        raise ValueError("Natural layer lake_mask contains cells outside land")
    return {
        "height": -100.0 + heightmap.astype(np.float32) / 65535.0 * 250.0,
        **validated,
    }


def validate_spatial_provenance(layers: dict, heightmap_sha256: str, atlas_sha256: str) -> None:
    """Reject natural layers produced from different heightmap or atlas inputs."""
    required = ("source_heightmap_sha256", "source_atlas_sha256")
    missing = [key for key in required if key not in layers]
    if missing:
        raise ValueError(
            f"Natural layers lack source provenance {missing}; regenerate natural layers"
        )
    expected = {
        "source_heightmap_sha256": heightmap_sha256,
        "source_atlas_sha256": atlas_sha256,
    }
    for key, actual in expected.items():
        value = layers[key]
        if not isinstance(value, np.ndarray) or value.shape != ():
            raise ValueError(f"Natural layer provenance {key} must be a scalar string")
        if value.dtype.kind != "U" or str(value.item()) != actual:
            raise ValueError(f"Natural layers do not match current input: {key}")


def ordered_region_features(region_features: dict) -> list[dict]:
    """Return the five natural-region features in the shared stable ID order."""
    return [region_features[rid] for rid in REGION_IDS]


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

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--heightmap",type=Path,default=Path("build/surface-first/therian-surface-first-heightmap-16bit.png"))
    ap.add_argument("--layers",type=Path,default=Path("build/natural-layers/therian-natural-layers.npz"))
    ap.add_argument("--atlas",type=Path,default=Path("world/maps/world-atlas-v0.2.geojson"))
    ap.add_argument("--output",type=Path,default=Path("build/natural-layers/spatial-annotations.geojson"))
    args=ap.parse_args()
    from PIL import Image
    heightmap_bytes=args.heightmap.read_bytes()
    atlas_bytes=args.atlas.read_bytes()
    encoded=np.asarray(Image.open(io.BytesIO(heightmap_bytes)))
    layers_bytes = args.layers.read_bytes()
    with np.load(io.BytesIO(layers_bytes), allow_pickle=False) as archive:
        data = {key: archive[key] for key in archive.files}
    heightmap_sha256 = sha256_bytes(heightmap_bytes)
    atlas_sha256 = sha256_bytes(atlas_bytes)
    layers_sha256 = sha256_bytes(layers_bytes)
    validate_spatial_provenance(data, heightmap_sha256, atlas_sha256)
    validated = validate_spatial_inputs(encoded, data)
    height = validated["height"]
    land = validated["land"]
    river = validated["river_mask"]
    lake = validated["lake_mask"]
    region_id = validated["region_id"]
    atlas=json.loads(atlas_bytes)
    region_features_by_id(atlas)
    freshwater=river|lake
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
    region_features = region_features_by_id(atlas)
    regions = ordered_region_features(region_features)
    region_index_by_id={rid:index for index,rid in enumerate(REGION_IDS)}
    for rid in REGION_IDS:
        reg = region_features[rid]
        # Reuse existing atlas polygons as natural-region boundaries.
        features.append({"type":"Feature","properties":{"id":rid,"annotation":"natural_boundary_reference","status":"proposed_source_geometry","buildings":False},"geometry":reg["geometry"]})
        mask=region_id==region_index_by_id[rid]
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
        revised=astar_land(start,goal,land,slope)
        if not revised:
            if not (0 <= start[0] < SIZE and 0 <= start[1] < SIZE
                    and 0 <= goal[0] < SIZE and 0 <= goal[1] < SIZE):
                failure_reason="source_endpoint_outside_map"
            elif not land[start[1],start[0]]:
                failure_reason="source_start_endpoint_not_on_land"
            elif not land[goal[1],goal[0]]:
                failure_reason="source_goal_endpoint_not_on_land"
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
            crossings=[(x,z) for x,z in revised if river[z,x]]
            for n,(x,z) in enumerate(crossings[::max(1,len(crossings)//8 or 1)],1):
                features.append({"type":"Feature","properties":{
                    "id":rid+f"-RIVER-CROSSING-{n}","annotation":"bridge_or_ford_site_candidate",
                    "status":"crossing_annotation_only","construction":False
                },"geometry":{"type":"Point","coordinates":[int(x),int(z)]}})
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
    output={"type":"FeatureCollection","name":"THERIAN spatial annotations v0.1","metadata":{"coordinate_system":"LOCAL_XZ_1200","source_atlas":"world/maps/world-atlas-v0.2.geojson","source_heightmap_sha256":heightmap_sha256,"source_atlas_sha256":atlas_sha256,"source_layers_sha256":layers_sha256,"status":"planning_annotations_only","game_origin_not_set":True,"no_structures_generated":True,"route_checks":route_report},"features":features}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    atomic_write_text(args.output, json.dumps(output,ensure_ascii=False,indent=2,default=lambda value: value.item() if isinstance(value,np.generic) else str(value))+"\n")
    print(json.dumps({"feature_count":len(features),"settlement_options":sum(f["properties"].get("annotation")=="settlement_opportunity" for f in features),"kingdom_centre_options":sum(f["properties"].get("annotation")=="future_kingdom_centre" for f in features),"dungeon_candidates":sum(f["properties"].get("annotation")=="underground_dungeon_site_candidate" for f in features),"route_report":route_report},ensure_ascii=False,indent=2,default=lambda value: value.item() if isinstance(value,np.generic) else str(value)))

if __name__=="__main__": main()
