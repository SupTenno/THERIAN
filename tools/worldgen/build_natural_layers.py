#!/usr/bin/env python3
"""Build deterministic drainage, lakes, five-region biomes and QA layers.

Inputs are the approved-working 1200x1200 surface prototype and the existing
atlas v0.2. Region polygons are retained as draft geography; this script does
not silently alter their boundaries or the continent outline.
"""
from __future__ import annotations

import argparse
import heapq
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

try:
    from tools.worldgen.raster_contract import build_generation_manifest, canonical_metadata, metadata_json, sha256_file, validate_raster_array
except ModuleNotFoundError:  # direct script execution from tools/worldgen
    from raster_contract import build_generation_manifest, canonical_metadata, metadata_json, sha256_file, validate_raster_array

SIZE = 1200
REGIONS = (
    ("REG-NORTH-FORESTS", "Северные леса", "minecraft:taiga"),
    ("REG-EAST-HIGHLANDS", "Восточные нагорья", "minecraft:windswept_hills"),
    ("REG-WEST-VALLEYS", "Западные долины", "minecraft:forest"),
    ("REG-CENTRAL-PLAINS", "Центральные равнины", "minecraft:plains"),
    ("REG-SOUTH-COAST", "Южные прибрежные леса", "minecraft:birch_forest"),
)
NEIGHBOURS = ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1))


def read_heightmap(path: Path) -> np.ndarray:
    encoded = np.asarray(Image.open(path))
    if encoded.shape != (SIZE, SIZE) or encoded.dtype != np.uint16:
        raise ValueError("Heightmap must be 1200x1200 uint16 PNG")
    return -100.0 + encoded.astype(np.float32) / 65535.0 * 250.0


def raster_polygon(coords: list, size: int = SIZE) -> np.ndarray:
    im = Image.new("L", (size, size), 0)
    ImageDraw.Draw(im).polygon([(int(round(x)), int(round(z))) for x,z in coords], fill=1)
    return np.asarray(im, dtype=np.uint8).astype(bool)


def coastal_land_mask(land: np.ndarray) -> np.ndarray:
    """Return land cells touching ocean with no wraparound at raster edges."""
    adjacent_ocean = np.zeros_like(land, dtype=bool)
    adjacent_ocean[1:, :] |= ~land[:-1, :]
    adjacent_ocean[:-1, :] |= ~land[1:, :]
    adjacent_ocean[:, 1:] |= ~land[:, :-1]
    adjacent_ocean[:, :-1] |= ~land[:, 1:]
    return land & adjacent_ocean


def priority_flood(elevation: np.ndarray, land: np.ndarray):
    """Priority-Flood with parent pointers; every land cell drains to ocean."""
    h, w = elevation.shape
    seen = np.zeros((h,w), dtype=bool)
    filled = elevation.copy()
    parent = np.full((h,w), -1, dtype=np.int32)
    order = np.empty(int(land.sum()), dtype=np.int32)
    heap = []
    # Coast-adjacent land pixels are valid drainage outlets.
    coast = coastal_land_mask(land)
    seeds = np.flatnonzero(coast)
    if not len(seeds):
        raise ValueError("No coast-adjacent land cells found")
    for idx in seeds:
        z, x = divmod(int(idx), w)
        seen[z,x] = True
        heapq.heappush(heap, (float(elevation[z,x]), int(idx)))
    n = 0
    while heap:
        level, idx = heapq.heappop(heap)
        z, x = divmod(idx, w)
        order[n] = idx
        n += 1
        for dz, dx in NEIGHBOURS:
            nz, nx = z+dz, x+dx
            if nz < 0 or nx < 0 or nz >= h or nx >= w or not land[nz,nx] or seen[nz,nx]:
                continue
            seen[nz,nx] = True
            ni = nz*w+nx
            parent[nz,nx] = idx
            filled[nz,nx] = max(float(elevation[nz,nx]), level + 1e-4)
            heapq.heappush(heap, (float(filled[nz,nx]), ni))
    if n != int(land.sum()):
        raise ValueError(f"Land drainage disconnected: visited {n}/{int(land.sum())}")
    return filled, parent, order


def drainage_accumulation(parent: np.ndarray, order: np.ndarray, land: np.ndarray):
    h,w = parent.shape
    acc = np.zeros((h,w), dtype=np.uint32)
    acc[land] = 1
    for idx in order[::-1]:
        z,x = divmod(int(idx),w)
        p = int(parent[z,x])
        if p >= 0:
            pz,px = divmod(p,w)
            acc[pz,px] += acc[z,x]
    return acc



def normalize_region_weights(weights: np.ndarray, region_ids: np.ndarray,
                            land: np.ndarray) -> np.ndarray:
    """Normalize per-cell region weights and fall back to nearest region on underflow."""
    if weights.ndim != 3 or weights.shape[1:] != land.shape:
        raise ValueError("Region weights must have shape (regions, height, width)")
    if region_ids.shape != land.shape:
        raise ValueError("Region IDs and land mask must have identical shapes")
    if weights.shape[0] < 1:
        raise ValueError("At least one region weight layer is required")
    if not np.issubdtype(region_ids.dtype, np.integer):
        raise ValueError("Region IDs must use an integer dtype")
    if not np.all(np.isfinite(weights)) or np.any(weights < 0):
        raise ValueError("Region weights must be finite and non-negative")
    if np.any(land & ((region_ids < 0) | (region_ids >= weights.shape[0]))):
        raise ValueError("Land cells must reference an existing region ID")
    result = np.asarray(weights, dtype=np.float32).copy()
    result[:, ~land] = 0.0
    totals = result.sum(axis=0)
    valid = land & np.isfinite(totals) & (totals > 1e-6)
    result[:, valid] /= totals[valid]
    fallback = land & ~valid
    rows, cols = np.nonzero(fallback)
    result[:, fallback] = 0.0
    result[region_ids[rows, cols], rows, cols] = 1.0
    return result


def region_map(atlas: dict, land: np.ndarray):
    masks=[]
    for rid, name, biome in REGIONS:
        feature=next((f for f in atlas["features"] if f.get("properties",{}).get("id")==rid),None)
        if feature is None:
            raise ValueError(f"Missing atlas region {rid}")
        masks.append(raster_polygon(feature["geometry"]["coordinates"][0]))
    # Region interiors win; uncovered land is assigned to the nearest polygon.
    distances=np.stack([distance_transform_edt(~m) for m in masks],axis=0)
    ids=np.argmin(distances,axis=0).astype(np.uint8)
    covered=np.any(np.stack(masks,axis=0),axis=0)
    # Feather region borders over 28 blocks to avoid hard biome seams.
    weights=np.stack([gaussian_filter(m.astype(np.float32),sigma=18) for m in masks],axis=0)
    weights=normalize_region_weights(weights,ids,land)
    return ids, weights, covered





def build_settlement_suitability(height: np.ndarray, land: np.ndarray,
                                 slope: np.ndarray, river_mask: np.ndarray,
                                 lake_mask: np.ndarray, min_height: float = 8.0,
                                 max_height: float = 58.0, max_slope: float = 0.08,
                                 water_buffer: float = 6.0, min_patch_area: int = 16):
    """Return exploratory terrain suitability patches; thresholds are not approved gameplay rules."""
    shape = height.shape
    if height.ndim != 2 or any(array.shape != shape for array in
                               (land, slope, river_mask, lake_mask)):
        raise ValueError("Height, land, slope, river and lake arrays must share a 2D shape")
    if min_height >= max_height or max_slope < 0 or water_buffer < 0 or min_patch_area < 1:
        raise ValueError("Invalid settlement suitability thresholds")
    if not np.all(np.isfinite(height[land])) or not np.all(np.isfinite(slope[land])):
        raise ValueError("Land height and slope values must be finite")
    water_distance = distance_transform_edt(~(river_mask | lake_mask))
    suitable = land & ~river_mask & ~lake_mask
    suitable &= (height >= min_height) & (height <= max_height)
    suitable &= (slope <= max_slope) & (water_distance > water_buffer)
    labels, count = label(suitable, structure=np.ones((3, 3), dtype=np.uint8))
    patch_mask = np.zeros_like(land, dtype=bool)
    patches = []
    for component_id in range(1, count + 1):
        cells = labels == component_id
        area = int(cells.sum())
        if area < min_patch_area:
            continue
        patch_mask |= cells
        rows, cols = np.nonzero(cells)
        patches.append({
            "id": f"SETTLEMENT-SITE-CAND-{len(patches) + 1:03d}",
            "area_cells": area,
            "centroid_xz": [float(cols.mean()), float(rows.mean())],
            "bounds_xz": [int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())],
        })
    return patch_mask, patches, water_distance


def build_tree_layers(height: np.ndarray, land: np.ndarray, region_ids: np.ndarray,
                      river_mask: np.ndarray, lake_mask: np.ndarray,
                      seed: int = 20261212):
    """Build deterministic tree candidate/species masks; not individual tree placements."""
    shape = height.shape
    if height.ndim != 2 or any(mask.shape != shape for mask in
                               (land, region_ids, river_mask, lake_mask)):
        raise ValueError("Height, land, region, river and lake arrays must share a 2D shape")
    if np.any(land & ((region_ids < 0) | (region_ids >= 5))):
        raise ValueError("Land cells must reference one of the five region IDs")
    rng = np.random.default_rng(seed)
    tree_probability = np.array([0.022, 0.010, 0.020, 0.005, 0.024], dtype=np.float32)
    probabilities = tree_probability[region_ids]
    slope_x, slope_z = np.gradient(height)
    slope = np.hypot(slope_x, slope_z) * 0.55
    water_buffer = distance_transform_edt(~(river_mask | lake_mask))
    z, x = np.indices(shape)
    chunk_safe = ((x % 16 >= 3) & (x % 16 <= 12)
                  & (z % 16 >= 3) & (z % 16 <= 12))
    tree_mask = land.copy()
    tree_mask &= ~river_mask & ~lake_mask & (height > 8) & (height < 58) & (slope < 0.14)
    tree_mask &= water_buffer > 4
    tree_mask &= chunk_safe & (rng.random(shape) < probabilities)
    tree_species = np.zeros(shape, dtype=np.uint8)
    tree_species[tree_mask & np.isin(region_ids, [0, 1])] = 1
    tree_species[tree_mask & np.isin(region_ids, [2, 3])] = 2
    tree_species[tree_mask & (region_ids == 4)] = 3
    return tree_mask, tree_species, slope


def extract_lakes(filled: np.ndarray, elevation: np.ndarray, land: np.ndarray,
                  min_depth: float = 2.5, min_area: int = 24):
    """Return depression-based lake candidates and metadata; not confirmed lakes."""
    if filled.shape != elevation.shape or land.shape != elevation.shape:
        raise ValueError("Filled height, elevation and land mask must have identical shapes")
    if min_depth < 0 or min_area < 1:
        raise ValueError("Lake minimum depth must be non-negative and area must be positive")
    depression = np.maximum(filled - elevation, 0)
    candidates = land & (depression >= min_depth)
    labels, count = label(candidates, structure=np.ones((3, 3), dtype=np.uint8))
    lakes = np.zeros_like(land, dtype=bool)
    features = []
    for component_id in range(1, count + 1):
        cells = labels == component_id
        area = int(cells.sum())
        if area < min_area:
            continue
        lakes |= cells
        zz, xx = np.nonzero(cells)
        features.append({
            "id": f"LAKE-{len(features) + 1:02d}",
            "area_blocks": area,
            "centroid_xz": [float(xx.mean()), float(zz.mean())],
            "max_fill_depth": float(depression[cells].max()),
        })
    return lakes, features, depression


def trace_rivers(acc: np.ndarray, parent: np.ndarray, land: np.ndarray,
                 threshold: int, major_threshold: int):
    h,w=acc.shape
    stream=land & (acc>=threshold)
    # Heads are stream cells without a stream neighbour flowing into them.
    incoming=np.zeros((h,w),dtype=bool)
    for z,x in zip(*np.nonzero(stream)):
        p=int(parent[z,x])
        if p>=0:
            pz,px=divmod(p,w)
            if stream[pz,px]:
                incoming[pz,px]=True
    heads=np.argwhere(stream & ~incoming)
    features=[]
    for z0,x0 in heads:
        coords=[]
        z,x=int(z0),int(x0)
        steps=0
        while z>=0 and steps < h*w:
            coords.append([x,z])
            steps+=1
            p=int(parent[z,x])
            if p<0: break
            z,x=divmod(p,w)
            if not land[z,x]:
                coords.append([x,z])
                break
        if len(coords)>=8:
            peak=int(max(acc[cz,cx] for cx,cz in coords if 0<=cz<h and 0<=cx<w))
            features.append({"type":"Feature","properties":{
                "id":f"FLOW-{len(features)+1:03d}",
                "class":"major" if peak>=major_threshold else "tributary",
                "peak_accumulation_cells":peak,
                "confidence":"derived_from_surface"
            },"geometry":{"type":"LineString","coordinates":coords}})
    return stream, features


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--heightmap",type=Path,default=Path("build/surface-first/therian-surface-first-heightmap-16bit.png"))
    ap.add_argument("--outline",type=Path,default=Path("world/maps/continent-outline-v0.3.geojson"))
    ap.add_argument("--atlas",type=Path,default=Path("world/maps/world-atlas-v0.2.geojson"))
    ap.add_argument("--output",type=Path,default=Path("build/natural-layers"))
    ap.add_argument("--river-threshold",type=int,default=2600)
    ap.add_argument("--major-threshold",type=int,default=18000)
    ap.add_argument("--tree-seed",type=int,default=20261212)
    args=ap.parse_args()
    generation_parameters = {
        "river_threshold": args.river_threshold,
        "major_threshold": args.major_threshold,
        "drainage_algorithm": "priority_flood_D8",
        "rasterization": "python_round_nearest_integer",
        "tree_seed": args.tree_seed,
    }
    generation_manifest = build_generation_manifest(
        {"heightmap": args.heightmap, "outline": args.outline, "atlas": args.atlas,
         "generator": Path(__file__), "raster_contract": Path(__file__).with_name("raster_contract.py")},
        generation_parameters,
    )
    source_heightmap_sha256=generation_manifest["sources"]["heightmap"]
    height=read_heightmap(args.heightmap)
    outline=json.loads(args.outline.read_text(encoding="utf-8"))
    atlas=json.loads(args.atlas.read_text(encoding="utf-8"))
    land=raster_polygon(outline["geometry"]["coordinates"][0])
    if not np.any(land): raise ValueError("Empty continent mask")
    filled,parent,order=priority_flood(height,land)
    accumulation=drainage_accumulation(parent,order,land)
    stream,river_features=trace_rivers(accumulation,parent,land,args.river_threshold,args.major_threshold)
    # Convert centre lines to navigable-looking 1/3/5-block channels. Width is
    # controlled by upstream catchment area, not by arbitrary named polylines.
    stream_distance,nearest_stream=distance_transform_edt(~stream,return_indices=True)
    nearest_acc=accumulation[nearest_stream[0],nearest_stream[1]]
    river_radius=np.where(nearest_acc>=args.major_threshold,2.0,
                          np.where(nearest_acc>=8000,1.0,0.0))
    river_mask=land & (stream_distance<=river_radius)
    lakes,lake_features,depression=extract_lakes(filled,height,land)
    river_mask &= ~lakes
    region_ids,weights,covered=region_map(atlas,land)
    # Elevation/shore modifiers preserve regional identity while introducing
    # natural alpine and coastal sub-biomes rather than abrupt polygon bands.
    biome_codes=np.zeros((SIZE,SIZE),dtype=np.uint8)
    for rid,(_,_,base) in enumerate(REGIONS):
        m=land & (region_ids==rid)
        biome_codes[m]=rid+1
    high=land & (height>=75)
    biome_codes[high]=6  # windswept gravelly/high mountain transition
    near_coast=land & (distance_transform_edt(land)<=7)
    biome_codes[near_coast & (height<12)]=7  # beach/coastal fringe
    wet=river_mask | lakes
    biome_codes[wet & (height<38)]=8  # river/lake corridor
    # Deterministic natural tree cover, limited by region, slope and water buffers.
    tree_mask,tree_species,slope=build_tree_layers(height,land,region_ids,river_mask,lakes,seed=args.tree_seed)
    settlement_sites,settlement_site_features,water_distance=build_settlement_suitability(
        height,land,slope,river_mask,lakes
    )

    args.output.mkdir(parents=True,exist_ok=True)
    raster_arrays = {
        "height": height, "land": land, "filled_height": filled, "parent": parent,
        "flow_accumulation": accumulation, "river_mask": river_mask,
        "river_centerline": stream, "lake_mask": lakes, "depression_depth": depression,
        "region_id": region_ids, "region_weights": weights, "biome_code": biome_codes,
        "tree_mask": tree_mask, "tree_species": tree_species,
        "settlement_site_candidates": settlement_sites, "water_distance": water_distance,
    }
    for array_name, array in raster_arrays.items():
        errors = validate_raster_array(array, array_name)
        if errors:
            raise ValueError("; ".join(errors))
    np.savez_compressed(args.output/"therian-natural-layers.npz",
        raster_metadata=np.asarray(metadata_json(source_heightmap_sha256)),
        generation_manifest=np.asarray(json.dumps(generation_manifest,sort_keys=True,separators=(",",":"),ensure_ascii=False)),
        height=height,land=land,filled_height=filled,parent=parent,
        flow_accumulation=accumulation,river_mask=river_mask,river_centerline=stream,lake_mask=lakes,
        depression_depth=depression,region_id=region_ids,region_weights=weights,
        biome_code=biome_codes,tree_mask=tree_mask,tree_species=tree_species,
        settlement_site_candidates=settlement_sites,water_distance=water_distance)
    # Review rasters: flow accumulation, rivers/lakes, and five regions.
    flow=np.zeros((SIZE,SIZE),dtype=np.uint8)
    flow[land]=np.clip(np.log1p(accumulation[land])/np.log1p(accumulation[land].max())*255,0,255).astype(np.uint8)
    Image.fromarray(flow).save(args.output/"flow-accumulation.png")
    hyd=np.zeros((SIZE,SIZE,3),dtype=np.uint8)
    hyd[land]=(108,139,91); hyd[river_mask]=(35,105,180); hyd[lakes]=(45,135,205)
    Image.fromarray(hyd,"RGB").save(args.output/"hydrology-preview.png")
    palette=np.array([[0,0,0],[67,112,69],[142,127,91],[82,125,82],[166,169,111],[61,105,86],[130,130,130],[190,174,125],[52,115,178]],dtype=np.uint8)
    Image.fromarray(palette[biome_codes],"RGB").save(args.output/"biome-regions-preview.png")
    geo={"type":"FeatureCollection","name":"THERIAN derived drainage v0.1",
         "metadata":{"source_heightmap":str(args.heightmap),"river_threshold_cells":args.river_threshold,
                     "major_threshold_cells":args.major_threshold,"method":"priority_flood_D8",
                     "status":"derived_prototype_requires_visual_review",
                     "raster_grid":canonical_metadata(), "source_heightmap_sha256":source_heightmap_sha256, "generation_manifest":generation_manifest},
         "features":river_features}
    (args.output/"derived-rivers.geojson").write_text(json.dumps(geo,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    outlet_mask=land & (parent<0)
    outlet_cells=int(outlet_mask.sum())
    coast=coastal_land_mask(land)
    order_rank=np.full((SIZE,SIZE),-1,dtype=np.int32)
    order_rank.flat[order]=np.arange(order.size,dtype=np.int32)
    child_indices=np.flatnonzero(land & (parent>=0))
    parent_indices=parent.flat[child_indices]
    parent_order_valid=bool(np.all(order_rank.flat[parent_indices] < order_rank.flat[child_indices]))
    all_land_have_drainage=bool(
        order.size == int(land.sum())
        and np.all(coast[outlet_mask])
        and parent_order_valid
    )
    river_mouths_reach_coast=bool(river_features) and all(
        coast[int(round(feature["geometry"]["coordinates"][-1][1])),
              int(round(feature["geometry"]["coordinates"][-1][0]))]
        and parent[int(round(feature["geometry"]["coordinates"][-1][1])),
                   int(round(feature["geometry"]["coordinates"][-1][0]))] < 0
        for feature in river_features
    )
    uphill_violations=0
    for idx in order:
        z,x=divmod(int(idx),SIZE)
        pidx=int(parent[z,x])
        if pidx>=0:
            pz,px=divmod(pidx,SIZE)
            if filled[pz,px] > filled[z,x] + 1e-5:
                uphill_violations+=1
    report={"raster_grid":canonical_metadata(),"source_heightmap_sha256":source_heightmap_sha256,"generation_manifest":generation_manifest,"land_cells":int(land.sum()),"drained_cells":int((parent>=0).sum()+outlet_cells),
        "coastal_outlet_cells":outlet_cells,"uphill_flow_violations":uphill_violations,
        "river_cells":int(river_mask.sum()),"river_centerline_cells":int(stream.sum()),
        "river_segments":len(river_features),
        "tree_candidates":int(tree_mask.sum()),
        "settlement_site_candidate_cells":int(settlement_sites.sum()),
        "settlement_site_candidate_patches":len(settlement_site_features),
        "settlement_site_candidates":settlement_site_features,
        "lake_cells":int(lakes.sum()),"lake_candidates":int(count),
        "accepted_lakes":len(lake_features),"largest_accumulation":int(accumulation.max()),
        "region_coverage_share":float(covered[land].mean()),
        "river_mouths_reach_coast":river_mouths_reach_coast,
        "all_land_cells_have_drainage":all_land_have_drainage,
        "regions":[{"id":r[0],"name":r[1],"base_biome":r[2],
                    "land_share":float(np.mean(region_ids[land]==i))} for i,r in enumerate(REGIONS)],
        "lake_candidates_detail":lake_features,
        "notes":["Existing four atlas rivers and seven low-confidence candidate lines are references only; derived drainage follows terrain and may not coincide.",
                 "Depression fill depth is a lake-candidate signal, not automatic proof of a natural lake.",
                 "Biome codes are a draft regional layer; exporter integration and in-game visual QA remain pending.",
                 "Settlement-site masks are exploratory terrain candidates, not approved settlement locations or buildability guarantees."]}
    (args.output/"natural-layers-qa.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
