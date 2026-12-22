#!/usr/bin/env python3
"""Build deterministic drainage, lakes, five-region biomes and QA layers.

Inputs are the approved-working 1200x1200 surface prototype and the existing
atlas v0.2. Region polygons are retained as draft geography; this script does
not silently alter their boundaries or the continent outline.
"""
from __future__ import annotations

import argparse
import heapq
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

from region_contract import REGION_SPECS, region_features_by_id
from atomic_output import atomic_write, atomic_write_text
from provenance import sha256_bytes

SIZE = 1200
REGIONS = REGION_SPECS
NEIGHBOURS = ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1))


def validate_thresholds(threshold: int, major_threshold: int) -> None:
    """Require positive, ordered catchment thresholds for river classification."""
    if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold <= 0:
        raise ValueError("river threshold must be a positive integer")
    if (isinstance(major_threshold, bool) or not isinstance(major_threshold, int)
            or major_threshold < threshold):
        raise ValueError("major threshold must be an integer greater than or equal to river threshold")


def read_heightmap_bytes(content: bytes) -> np.ndarray:
    encoded = np.asarray(Image.open(io.BytesIO(content)))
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
    if not isinstance(elevation, np.ndarray) or elevation.ndim != 2:
        raise ValueError("Elevation must be a two-dimensional NumPy array")
    if not isinstance(land, np.ndarray) or land.ndim != 2:
        raise ValueError("Land mask must be a two-dimensional NumPy array")
    if elevation.shape != land.shape:
        raise ValueError("Elevation and land mask must have identical shapes")
    if elevation.size == 0:
        raise ValueError("Elevation and land mask must not be empty")
    if not np.issubdtype(elevation.dtype, np.number) or not np.all(np.isfinite(elevation)):
        raise ValueError("Elevation must contain only finite numeric values")
    if land.dtype != np.bool_:
        raise ValueError("Land mask must use boolean dtype")
    if not np.any(land):
        raise ValueError("Land mask must contain at least one land cell")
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
    if not isinstance(parent, np.ndarray) or parent.ndim != 2:
        raise ValueError("Parent pointers must be a two-dimensional NumPy array")
    if not isinstance(land, np.ndarray) or land.ndim != 2 or land.dtype != np.bool_:
        raise ValueError("Land mask must be a two-dimensional boolean array")
    if parent.shape != land.shape:
        raise ValueError("Parent pointers and land mask must have identical shapes")
    if not isinstance(order, np.ndarray) or order.ndim != 1 or not np.issubdtype(order.dtype, np.integer):
        raise ValueError("Drainage order must be a one-dimensional integer array")
    h,w = parent.shape
    land_indices = np.flatnonzero(land)
    if order.size != land_indices.size or np.any(order < 0) or np.any(order >= h*w):
        raise ValueError("Drainage order must contain every land cell exactly once")
    if np.unique(order).size != order.size or not np.all(land.flat[order]):
        raise ValueError("Drainage order must contain every land cell exactly once")
    positions = np.full(h*w, -1, dtype=np.int64)
    positions[order] = np.arange(order.size, dtype=np.int64)
    for idx in land_indices:
        z,x = divmod(int(idx),w)
        p = int(parent[z,x])
        if p < -1 or p >= h*w or (p >= 0 and not land.flat[p]):
            raise ValueError("Parent pointers must reference land cells or -1 outlets")
        if p >= 0 and positions[p] >= positions[idx]:
            raise ValueError("Parent cells must precede children in drainage order")
    acc = np.zeros((h,w), dtype=np.uint32)
    acc[land] = 1
    for idx in order[::-1]:
        z,x = divmod(int(idx),w)
        p = int(parent[z,x])
        if p >= 0:
            pz,px = divmod(p,w)
            acc[pz,px] += acc[z,x]
    return acc


def region_mask_metrics(masks: list[np.ndarray], land: np.ndarray) -> dict[str, int]:
    if not masks:
        raise ValueError("At least one natural-region mask is required")
    stack = np.stack(masks, axis=0)
    if stack.shape[1:] != land.shape:
        raise ValueError("Natural-region masks must match the land raster shape")
    membership = stack.sum(axis=0)
    return {
        "overlap_land_cells": int(np.count_nonzero((membership > 1) & land)),
        "uncovered_land_cells": int(np.count_nonzero((membership == 0) & land)),
        "polygon_cells_outside_land": int(np.count_nonzero(stack & ~land[None, :, :])),
    }


def region_map(atlas: dict, land: np.ndarray):
    region_features = region_features_by_id(atlas)
    masks=[]
    for rid, name, biome in REGIONS:
        feature = region_features[rid]
        masks.append(raster_polygon(feature["geometry"]["coordinates"][0]))
    mask_stack = np.stack(masks, axis=0)
    distances=np.stack([distance_transform_edt(~m) for m in masks],axis=0)
    ids=np.argmin(distances,axis=0).astype(np.uint8)
    covered=np.any(mask_stack,axis=0)
    topology_metrics = region_mask_metrics(masks, land)
    # Feather region borders over 28 blocks to avoid hard biome seams.
    weights=np.stack([gaussian_filter(m.astype(np.float32),sigma=18) for m in masks],axis=0)
    weights[:,~land]=0
    weights_sum=weights.sum(axis=0)
    weights[:,land] /= np.maximum(weights_sum[land],1e-6)
    return ids, weights, covered, topology_metrics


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


def write_natural_layers_archive(path: Path, **arrays) -> None:
    """Atomically serialize named layer arrays into a compressed NPZ archive."""
    atomic_write(
        path,
        lambda output_stream: np.savez_compressed(output_stream, **arrays),
    )


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--heightmap",type=Path,default=Path("build/surface-first/therian-surface-first-heightmap-16bit.png"))
    ap.add_argument("--outline",type=Path,default=Path("world/maps/continent-outline-v0.3.geojson"))
    ap.add_argument("--atlas",type=Path,default=Path("world/maps/world-atlas-v0.2.geojson"))
    ap.add_argument("--output",type=Path,default=Path("build/natural-layers"))
    ap.add_argument("--river-threshold",type=int,default=2600)
    ap.add_argument("--major-threshold",type=int,default=18000)
    args=ap.parse_args()
    try:
        validate_thresholds(args.river_threshold, args.major_threshold)
    except ValueError as exc:
        ap.error(str(exc))
    heightmap_bytes=args.heightmap.read_bytes()
    outline_bytes=args.outline.read_bytes()
    atlas_bytes=args.atlas.read_bytes()
    source_heightmap_hash=sha256_bytes(heightmap_bytes)
    source_outline_hash=sha256_bytes(outline_bytes)
    source_atlas_hash=sha256_bytes(atlas_bytes)
    height=read_heightmap_bytes(heightmap_bytes)
    outline=json.loads(outline_bytes)
    atlas=json.loads(atlas_bytes)
    region_features_by_id(atlas)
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
    depression=np.maximum(filled-height,0)
    lake_candidates=land & (depression>=2.5)
    lake_labels,count=label(lake_candidates,structure=np.ones((3,3),dtype=np.uint8))
    lakes=np.zeros_like(land)
    lake_features=[]
    for k in range(1,count+1):
        cells=lake_labels==k
        area=int(cells.sum())
        if area<24: continue
        lakes|=cells
        zz,xx=np.nonzero(cells)
        lake_features.append({"id":f"LAKE-{len(lake_features)+1:02d}","area_blocks":area,
                              "centroid_xz":[float(xx.mean()),float(zz.mean())],
                              "max_fill_depth":float(depression[cells].max())})
    river_mask &= ~lakes
    region_ids,weights,covered,region_topology=region_map(atlas,land)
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
    rng=np.random.default_rng(20261212)
    tree_probability=np.array([0.0,0.022,0.010,0.020,0.005,0.024],dtype=np.float32)
    probabilities=tree_probability[region_ids+1]
    slope_x,slope_z=np.gradient(height)
    slope=np.hypot(slope_x,slope_z)*0.55
    water_buffer=distance_transform_edt(~(river_mask|lakes))
    chunk_safe=((np.indices((SIZE,SIZE))[1]%16>=3)&(np.indices((SIZE,SIZE))[1]%16<=12)
                &(np.indices((SIZE,SIZE))[0]%16>=3)&(np.indices((SIZE,SIZE))[0]%16<=12))
    tree_mask=land.copy()
    tree_mask &= ~river_mask & ~lakes & (height>8) & (height<58) & (slope<0.14)
    tree_mask &= water_buffer>4
    tree_mask &= chunk_safe & (rng.random((SIZE,SIZE))<probabilities)
    tree_species=np.zeros((SIZE,SIZE),dtype=np.uint8)
    tree_species[tree_mask & np.isin(region_ids,[0,1])]=1
    tree_species[tree_mask & np.isin(region_ids,[2,3])]=2
    tree_species[tree_mask & (region_ids==4)]=3

    args.output.mkdir(parents=True,exist_ok=True)
    write_natural_layers_archive(
        args.output/"therian-natural-layers.npz",
        height=height,land=land,filled_height=filled,parent=parent,
        flow_accumulation=accumulation,river_mask=river_mask,river_centerline=stream,lake_mask=lakes,
        depression_depth=depression,region_id=region_ids,region_weights=weights,
        biome_code=biome_codes,tree_mask=tree_mask,tree_species=tree_species,
        source_heightmap_sha256=np.asarray(source_heightmap_hash),
        source_outline_sha256=np.asarray(source_outline_hash),
        source_atlas_sha256=np.asarray(source_atlas_hash))
    # Review rasters: flow accumulation, rivers/lakes, and five regions.
    flow=np.zeros((SIZE,SIZE),dtype=np.uint8)
    flow[land]=np.clip(np.log1p(accumulation[land])/np.log1p(accumulation[land].max())*255,0,255).astype(np.uint8)
    atomic_write(args.output/"flow-accumulation.png", lambda stream: Image.fromarray(flow).save(stream, format="PNG"))
    hyd=np.zeros((SIZE,SIZE,3),dtype=np.uint8)
    hyd[land]=(108,139,91); hyd[river_mask]=(35,105,180); hyd[lakes]=(45,135,205)
    atomic_write(args.output/"hydrology-preview.png", lambda stream: Image.fromarray(hyd,"RGB").save(stream, format="PNG"))
    palette=np.array([[0,0,0],[67,112,69],[142,127,91],[82,125,82],[166,169,111],[61,105,86],[130,130,130],[190,174,125],[52,115,178]],dtype=np.uint8)
    atomic_write(args.output/"biome-regions-preview.png", lambda stream: Image.fromarray(palette[biome_codes],"RGB").save(stream, format="PNG"))
    geo={"type":"FeatureCollection","name":"THERIAN derived drainage v0.1",
         "metadata":{"source_heightmap":str(args.heightmap),"river_threshold_cells":args.river_threshold,
                     "major_threshold_cells":args.major_threshold,"method":"priority_flood_D8",
                     "status":"derived_prototype_requires_visual_review"},
         "features":river_features}
    atomic_write_text(args.output/"derived-rivers.geojson", json.dumps(geo,ensure_ascii=False,indent=2)+"\n")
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
    report={"land_cells":int(land.sum()),"drained_cells":int((parent>=0).sum()+outlet_cells),
        "coastal_outlet_cells":outlet_cells,"uphill_flow_violations":uphill_violations,
        "river_cells":int(river_mask.sum()),"river_centerline_cells":int(stream.sum()),
        "river_segments":len(river_features),
        "tree_candidates":int(tree_mask.sum()),
        "lake_cells":int(lakes.sum()),"lake_candidates":int(count),
        "accepted_lakes":len(lake_features),"largest_accumulation":int(accumulation.max()),
        "region_coverage_share":float(covered[land].mean()),
        "region_overlap_land_cells":region_topology["overlap_land_cells"],
        "region_uncovered_land_cells":region_topology["uncovered_land_cells"],
        "region_polygon_cells_outside_continent":region_topology["polygon_cells_outside_land"],
        "river_mouths_reach_coast":river_mouths_reach_coast,
        "all_land_cells_have_drainage":all_land_have_drainage,
        "regions":[{"id":r[0],"name":r[1],"base_biome":r[2],
                    "land_share":float(np.mean(region_ids[land]==i))} for i,r in enumerate(REGIONS)],
        "lake_candidates_detail":lake_features,
        "notes":["Existing four atlas rivers and seven low-confidence candidate lines are references only; derived drainage follows terrain and may not coincide.",
                 "Depression fill depth is a lake-candidate signal, not automatic proof of a natural lake.",
                 "Biome codes are a draft regional layer; exporter integration and in-game visual QA remain pending.",
                 "Region overlap and out-of-continent raster cells are reported separately; current atlas requires manual boundary review."]}
    atomic_write_text(args.output/"natural-layers-qa.json", json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
