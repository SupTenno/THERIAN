#!/usr/bin/env python3
"""Deterministic settlement layout planner. Outputs placement plans, not live block edits."""
from __future__ import annotations
import argparse, json, math, random
from collections import deque
from pathlib import Path

ARCHETYPES = {
 "hamlet": ["house_rural_small_a","house_rural_small_b","farmstead_outbuilding_a","granary_village_a"],
 "village": ["house_rural_small_a","house_rural_small_b","house_rural_small_c","tavern_village_a","blacksmith_town_a","chapel_village_a","watermill_riverside_a","granary_village_a"],
 "town": ["house_town_medium_a","tavern_village_b","blacksmith_town_a","townhall_regional_a","chapel_village_a","watermill_riverside_a"],
 "fort": ["house_rural_small_c","blacksmith_town_a","watchtower_border_a","castle_regional_keep_a","granary_village_a"],
}
FOOTPRINTS = {
 "house_rural_small_a":(9,11),"house_rural_small_b":(9,13),"house_rural_small_c":(11,11),
 "house_town_medium_a":(11,13),"tavern_village_a":(13,15),"tavern_village_b":(15,15),
 "blacksmith_town_a":(11,13),"watermill_riverside_a":(13,15),"granary_village_a":(9,11),
 "farmstead_outbuilding_a":(9,13),"chapel_village_a":(11,15),"townhall_regional_a":(15,17),
 "watchtower_border_a":(7,7),"mage_tower_academy_a":(9,9),"castle_regional_keep_a":(17,19),
}

def intersects(a,b,margin=2):
    return not (a["x"]+a["width"]//2+margin < b["x"]-b["width"]//2 or
      b["x"]+b["width"]//2+margin < a["x"]-a["width"]//2 or
      a["z"]+a["length"]//2+margin < b["z"]-b["length"]//2 or
      b["z"]+b["length"]//2+margin < a["z"]-a["length"]//2)

def point_in_footprint(point,building):
    x,z=point
    return (building["x"]-building["width"]//2 <= x <= building["x"]+building["width"]//2 and
            building["z"]-building["length"]//2 <= z <= building["z"]+building["length"]//2)

def nearest_sample(samples,x,z):
    return min(samples,key=lambda p:(p["x"]-x)**2+(p["z"]-z)**2)

def route_to_square(building,cx,cz,half,obstacles,terrain_samples,max_slope,min_water_clearance):
    # Roads start just outside the building's front door and stop at the public-square edge.
    sx=building["x"]; sz=building["z"]-building["length"]//2-1
    tx=max(cx-half,min(cx+half,sx))
    tz=max(cz-half,min(cz+half,sz))
    if cx-half <= sx <= cx+half and cz-half <= sz <= cz+half:
        tx,tz=sx,cz-half
    start=(sx,sz); target=(tx,tz)
    blocked=set(obstacles)
    blocked.discard(start); blocked.discard(target)
    for point in (start,target):
        sample=nearest_sample(terrain_samples,point[0],point[1])
        if sample.get("slope",999)>max_slope or sample.get("water_distance",999)<min_water_clearance:
            return []
    queue=deque([start]); previous={start:None}
    directions=((0,-1),(-1,0),(1,0),(0,1))
    limit=half+80
    while queue:
        point=queue.popleft()
        if point==target: break
        for dx,dz in directions:
            nxt=(point[0]+dx,point[1]+dz)
            if nxt in previous or nxt in blocked: continue
            if abs(nxt[0]-cx)>limit or abs(nxt[1]-cz)>limit: continue
            terrain=nearest_sample(terrain_samples,nxt[0],nxt[1])
            if terrain.get("slope",999)>max_slope: continue
            if terrain.get("water_distance",999)<min_water_clearance: continue
            previous[nxt]=point; queue.append(nxt)
    if target not in previous: return []
    path=[]; point=target
    while point is not None:
        path.append([point[0],point[1]])
        point=previous[point]
    return list(reversed(path))

def validate_site(site):
    if not isinstance(site,dict):
        raise ValueError("settlement site must be a JSON object")
    if not isinstance(site.get("id"),str) or not site["id"].strip():
        raise ValueError("settlement site requires a non-empty id")
    kind=site.get("type")
    if not isinstance(kind,str) or kind not in ARCHETYPES:
        raise ValueError(f"unsupported settlement type: {kind!r}")
    center=site.get("center")
    if not isinstance(center,dict) or not all(
        isinstance(center.get(axis),(int,float)) and math.isfinite(center[axis])
        for axis in ("x","z")
    ):
        raise ValueError("center must contain finite numeric x and z")
    samples=site.get("terrain_samples")
    if not isinstance(samples,list) or not samples:
        raise ValueError("terrain_samples must be a non-empty array")
    for index,sample in enumerate(samples):
        if not isinstance(sample,dict) or not all(
            isinstance(sample.get(key),(int,float)) and math.isfinite(sample[key])
            for key in ("x","z","height","slope")
        ):
            raise ValueError(f"terrain_samples[{index}] lacks finite x/z/height/slope values")
        if sample["slope"]<0:
            raise ValueError(f"terrain_samples[{index}].slope must be non-negative")
        water=sample.get("water_distance",999)
        if not isinstance(water,(int,float)) or isinstance(water,bool) or not math.isfinite(water) or water<0:
            raise ValueError(f"terrain_samples[{index}].water_distance must be finite and non-negative")
    count=site.get("building_count",len(ARCHETYPES[kind]))
    if not isinstance(count,int) or isinstance(count,bool) or not 1<=count<=40:
        raise ValueError("building_count must be an integer from 1 to 40")
    radius=site.get("radius",42)
    if not isinstance(radius,(int,float)) or isinstance(radius,bool) or not math.isfinite(radius) or radius<=0:
        raise ValueError("radius must be a positive finite number")
    for key,default in (("max_slope",0.12),("max_road_slope",0.18),
                        ("min_water_clearance",5),("min_road_water_clearance",2),
                        ("max_mill_water_distance",20)):
        value=site.get(key,default)
        if not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
            raise ValueError(f"{key} must be a finite non-negative number")

def plan(site):
    validate_site(site)
    kind=site["type"]; cx=site["center"]["x"]; cz=site["center"]["z"]
    samples=site["terrain_samples"]; rng=random.Random(site.get("seed",0))
    ids=list(ARCHETYPES[kind]); rng.shuffle(ids)
    count=site.get("building_count",len(ids))
    radius=site.get("radius",42)
    # Deterministic concentric candidate anchors; central square remains clear.
    candidates=[]
    for ring in (18,28,38,48,58):
        for dx,dz in ((ring,0),(-ring,0),(0,ring),(0,-ring),
                      (ring,ring),(-ring,ring),(ring,-ring),(-ring,-ring)):
            candidates.append((cx+dx,cz+dz))
    rng.shuffle(candidates)
    placements=[]; rejected=[]; road_cells=set()
    for idx,building in enumerate((ids*math.ceil(count/max(1,len(ids))))[:count]):
        w,l=FOOTPRINTS[building]; chosen=None
        for x,z in candidates:
            if math.hypot(x-cx,z-cz)>radius: continue
            sample=nearest_sample(samples,x,z)
            if sample.get("slope",999)>site.get("max_slope",0.12):
                rejected.append({"building":building,"x":x,"z":z,"reason":"slope"}); continue
            water_distance=sample.get("water_distance",999)
            if water_distance<site.get("min_water_clearance",5) and building!="watermill_riverside_a":
                rejected.append({"building":building,"x":x,"z":z,"reason":"water_clearance"}); continue
            if building=="watermill_riverside_a" and water_distance>site.get("max_mill_water_distance",20):
                rejected.append({"building":building,"x":x,"z":z,"reason":"water_source_too_far"}); continue
            candidate={"id":f"{building}_{idx+1:02d}","building_id":building,"x":x,"z":z,
                       "y":round(sample["height"]),"width":w,"length":l,"rotation":0,
                       "paste_origin":{"x":x-w//2,"y":round(sample["height"]),"z":z-l//2},
                       "biome":sample.get("biome","unknown")}
            if any(intersects(candidate,other) for other in placements):
                rejected.append({"building":building,"x":x,"z":z,"reason":"overlap"}); continue
            footprint_cells={(px,pz) for px in range(x-w//2,x+w//2+1) for pz in range(z-l//2,z+l//2+1)}
            if footprint_cells & road_cells:
                rejected.append({"building":building,"x":x,"z":z,"reason":"road_reservation"}); continue
            obstacles={(px,pz) for px in range(x-w//2,x+w//2+1)
                       for pz in range(z-l//2,z+l//2+1)}
            for other in placements:
                for ox in range(other["x"]-other["width"]//2-1,other["x"]+other["width"]//2+2):
                    for oz in range(other["z"]-other["length"]//2-1,other["z"]+other["length"]//2+2):
                        obstacles.add((ox,oz))
            road=route_to_square(candidate,cx,cz,9,obstacles,samples,
                site.get("max_road_slope",0.18),site.get("min_road_water_clearance",2))
            if not road:
                rejected.append({"building":building,"x":x,"z":z,"reason":"road_blocked"}); continue
            candidate["road_connection"]=road
            road_cells.update((point[0],point[1]) for point in road)
            chosen=candidate; break
        if chosen:
            placements.append(chosen)
    return {"schema_version":1,"site_id":site["id"],"type":kind,"center":{"x":cx,"z":cz},
      "public_square":{"x":cx,"z":cz,"clear_radius":9},
      "placements":placements,"rejected_candidates":rejected,
      "roads":{"method":"deterministic_bfs_paths_to_public_square_avoiding_building_footprints","connections":len(placements)},
      "qa":{"requested":count,"placed":len(placements),"all_non_overlapping":not any(
       intersects(a,b,margin=2) for i,a in enumerate(placements) for b in placements[i+1:]),
       "roads_avoid_other_buildings":all(not any(point_in_footprint(point,other)
       for other in placements if other["id"]!=building["id"]
       for point in building["road_connection"]) for building in placements),
       "roads_avoid_own_buildings":all(not any(point_in_footprint(point,building)
       for point in building["road_connection"]) for building in placements),
       "roads_avoid_unbuildable_terrain":all(
       nearest_sample(samples,point[0],point[1]).get("slope",999)<=site.get("max_road_slope",0.18)
       and nearest_sample(samples,point[0],point[1]).get("water_distance",999)>=site.get("min_road_water_clearance",2)
       for building in placements for point in building["road_connection"]),
       "terrain_samples_used":len(samples),"needs_world_runtime_validation":True}}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args(); source=json.loads(a.input.read_text(encoding="utf-8"))
    plans=[plan(site) for site in source["sites"]]
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps({"generator":"tools/worldgen/structures/plan_settlement.py",
      "plans":plans},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Planned {sum(len(p['placements']) for p in plans)} buildings across {len(plans)} settlements")

if __name__=="__main__": main()
