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
from scipy.ndimage import distance_transform_edt, find_objects, gaussian_filter, label
from scipy.special import ndtr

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


def raster_polygon(coords: list, size: int | tuple[int, int] = SIZE) -> np.ndarray:
    """Rasterize polygon coordinates into a square or (width, height) mask."""
    image_size = (size, size) if isinstance(size, int) else size
    im = Image.new("L", image_size, 0)
    ImageDraw.Draw(im).polygon([(int(round(x)), int(round(z))) for x,z in coords], fill=1)
    return np.asarray(im, dtype=np.uint8).astype(bool)


def coastal_land_mask(land: np.ndarray) -> np.ndarray:
    """Return land cells touching ocean with no wraparound at raster edges."""
    if land.ndim != 2 or not land.size:
        raise ValueError("Land mask must be a non-empty two-dimensional raster")
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    adjacent_ocean = np.zeros_like(land, dtype=bool)
    adjacent_ocean[1:, :] |= ~land[:-1, :]
    adjacent_ocean[:-1, :] |= ~land[1:, :]
    adjacent_ocean[:, 1:] |= ~land[:, :-1]
    adjacent_ocean[:, :-1] |= ~land[:, 1:]
    return land & adjacent_ocean


def priority_flood(elevation: np.ndarray, land: np.ndarray):
    """Priority-Flood with parent pointers; every land cell drains to ocean."""
    if elevation.ndim != 2 or land.ndim != 2 or elevation.shape != land.shape or not land.size:
        raise ValueError("Elevation and land mask must be matching non-empty 2D arrays")
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    if not np.isfinite(elevation).all():
        raise ValueError("Elevation contains NaN or infinite values")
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
            # The parent tree already guarantees acyclic flow; adding an
            # epsilon here would invent a slope across flat lake surfaces.
            filled[nz,nx] = max(float(elevation[nz,nx]), level)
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


def validate_drainage_accumulation(accumulation: np.ndarray,
                                    parent: np.ndarray,
                                    land: np.ndarray) -> dict:
    """Report conservation and downstream monotonicity of the flow accumulation."""
    if (accumulation.ndim != 2 or parent.ndim != 2 or land.ndim != 2
            or accumulation.shape != parent.shape or accumulation.shape != land.shape
            or not land.size):
        raise ValueError("Accumulation, parent map and land mask must be matching non-empty 2D arrays")
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    if accumulation.dtype.kind not in "iu" or parent.dtype.kind not in "iu":
        raise ValueError("Accumulation and parent map must use integer dtypes")

    flat_land = land.ravel()
    flat_accumulation = accumulation.ravel()
    flat_parent = parent.ravel()
    children = np.flatnonzero(flat_land & (flat_parent >= 0))
    parent_indices = flat_parent[children].astype(np.int64, copy=False)
    parent_links_valid = bool(
        np.all((parent_indices >= 0) & (parent_indices < flat_land.size))
        and np.all(flat_land[parent_indices])
        and np.all(flat_parent[~flat_land] == -1)
        and np.all(flat_parent[flat_land] >= -1)
    )
    if parent_links_valid:
        parent_accumulation_violations = int(
            np.count_nonzero(flat_accumulation[parent_indices] < flat_accumulation[children])
        )
    else:
        parent_accumulation_violations = -1

    outlets = land & (parent == -1)
    outlet_accumulation_cells = int(accumulation[outlets].sum(dtype=np.uint64))
    land_accumulation_valid = bool(
        np.all(accumulation[land] >= 1) and np.all(accumulation[~land] == 0)
    )
    return {
        "flow_parent_links_valid": parent_links_valid,
        "flow_parent_accumulation_violations": parent_accumulation_violations,
        "flow_outlet_accumulation_cells": outlet_accumulation_cells,
        "flow_accumulation_conserved": outlet_accumulation_cells == int(land.sum()),
        "flow_accumulation_cells_valid": land_accumulation_valid,
    }


def normalize_region_weights(weights: np.ndarray, nearest_ids: np.ndarray,
                           land: np.ndarray) -> np.ndarray:
    """Normalize regional weights and fill distant land with its nearest region."""
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    if weights.ndim != 3 or weights.shape[1:] != land.shape:
        raise ValueError("Region weights must have shape (regions, height, width)")
    if nearest_ids.shape != land.shape:
        raise ValueError("Nearest-region map and land mask shapes must match")
    if weights.shape[0] < 1:
        raise ValueError("At least one region weight layer is required")
    if not np.isfinite(weights).all() or np.any(weights < 0):
        raise ValueError("Region weights must be finite and nonnegative")
    if nearest_ids.dtype.kind not in "iu":
        raise ValueError("Nearest-region IDs must use an integer dtype")
    if np.any((nearest_ids < 0) | (nearest_ids >= weights.shape[0])):
        raise ValueError("Nearest-region IDs are outside the available region range")

    result = weights.astype(np.float32, copy=True)
    result[:, ~land] = 0.0
    totals = result.sum(axis=0)
    valid = land & (totals > 1e-6)
    result[:, valid] /= totals[valid]
    fallback = land & ~valid
    if np.any(fallback):
        zz, xx = np.nonzero(fallback)
        result[:, zz, xx] = 0.0
        result[nearest_ids[zz, xx], zz, xx] = 1.0
    return result


def blend_region_ids(weights: np.ndarray, land: np.ndarray,
                     seed: int = 20261212, noise_sigma: float = 12.0) -> np.ndarray:
    """Dither weighted region borders with a deterministic, spatially smooth field."""
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    if weights.ndim != 3 or weights.shape[1:] != land.shape:
        raise ValueError("Region weights must have shape (regions, height, width)")
    if not np.isfinite(weights).all() or np.any(weights < 0):
        raise ValueError("Region weights must be finite and nonnegative")
    if not np.isfinite(noise_sigma) or noise_sigma <= 0:
        raise ValueError("Region transition noise sigma must be finite and positive")
    totals = weights.sum(axis=0)
    if np.any(land & (totals <= 0)):
        raise ValueError("Every land cell must have at least one region weight")
    normalized = np.zeros_like(weights, dtype=np.float32)
    normalized[:, land] = weights[:, land] / totals[land]

    rng = np.random.default_rng(seed)
    noise = gaussian_filter(rng.standard_normal(land.shape).astype(np.float32),
                            sigma=noise_sigma)
    deviation = float(noise.std())
    if deviation > 0:
        noise = (noise - float(noise.mean())) / deviation
    sample = ndtr(noise)
    cumulative = np.cumsum(normalized, axis=0)
    ids = np.sum(sample[None, :, :] >= cumulative, axis=0).astype(np.uint8)
    ids = np.minimum(ids, weights.shape[0] - 1)
    ids[~land] = 0
    return ids


def region_map(atlas: dict, land: np.ndarray, feather_sigma: float = 18.0,
               transition_seed: int = 20261212,
               transition_noise_sigma: float = 12.0):
    if land.ndim != 2 or not land.size:
        raise ValueError("Land mask must be a non-empty two-dimensional raster")
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    if not np.isfinite(feather_sigma) or feather_sigma <= 0:
        raise ValueError("Region feather sigma must be finite and positive")
    masks=[]
    for rid, name, biome in REGIONS:
        feature=next((f for f in atlas["features"] if f.get("properties",{}).get("id")==rid),None)
        if feature is None:
            raise ValueError(f"Missing atlas region {rid}")
        masks.append(raster_polygon(
            feature["geometry"]["coordinates"][0],
            size=(land.shape[1], land.shape[0]),
        ))
        if not np.any(masks[-1] & land):
            raise ValueError(f"Atlas region {rid} does not cover any land cells in the raster")
    # Region interiors win; uncovered land is assigned to the nearest polygon.
    distances=np.stack([distance_transform_edt(~m) for m in masks],axis=0)
    ids=np.argmin(distances,axis=0).astype(np.uint8)
    covered=np.any(np.stack(masks,axis=0),axis=0)
    # Feather region boundaries with a Gaussian sigma to avoid hard biome seams.
    weights=np.stack([
        gaussian_filter(m.astype(np.float32), sigma=feather_sigma)
        for m in masks
    ], axis=0)
    weights[:,~land]=0
    weights = normalize_region_weights(weights, ids, land)
    # A smooth, deterministic dither turns the weighted border band into
    # coherent biome patches instead of a hard categorical polygon seam.
    ids = blend_region_ids(
        weights, land, seed=transition_seed, noise_sigma=transition_noise_sigma
    )
    return ids, weights, covered



def extract_lakes(depression: np.ndarray, land: np.ndarray,
                  min_depth: float = 2.5, min_area: int = 24):
    """Extract four-connected inland depression components above depth/area limits."""
    if (depression.ndim != 2 or land.ndim != 2
            or depression.shape != land.shape or not land.size):
        raise ValueError("Depression depth and land mask must be matching non-empty 2D arrays")
    if land.dtype.kind != "b":
        raise ValueError("Land mask must use a boolean dtype")
    if depression.dtype.kind not in "fiu":
        raise ValueError("Depression depth must use a numeric dtype")
    if (isinstance(min_depth, (bool, np.bool_))
            or not isinstance(min_depth, (int, float, np.integer, np.floating))
            or not np.isfinite(min_depth) or min_depth <= 0):
        raise ValueError("Lake minimum depth must be a finite positive number")
    if isinstance(min_area, (bool, np.bool_)) or not isinstance(min_area, (int, np.integer)) or min_area < 1:
        raise ValueError("Lake minimum area must be a positive integer")
    if not np.isfinite(depression).all():
        raise ValueError("Depression depth contains NaN or infinite values")
    candidates = land & (depression >= min_depth)
    structure = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=np.uint8)
    labels, count = label(candidates, structure=structure)
    lakes = np.zeros_like(land, dtype=bool)
    features = []
    # Restrict each component scan to its bounding box. A full-raster comparison
    # for every tiny candidate would scale as O(component_count * raster_size).
    for component_id, region in enumerate(find_objects(labels), start=1):
        if region is None:
            continue
        component = labels[region] == component_id
        area = int(component.sum())
        if area < min_area:
            continue
        lakes[region] |= component
        zz, xx = np.nonzero(component)
        z0, x0 = region[0].start, region[1].start
        features.append({
            "id": f"LAKE-{len(features) + 1:02d}",
            "area_blocks": area,
            "centroid_xz": [float(xx.mean() + x0), float(zz.mean() + z0)],
            "max_fill_depth": float(depression[region][component].max()),
        })
    return lakes, features, int(count)


def trace_rivers(acc: np.ndarray, parent: np.ndarray, land: np.ndarray,
                 threshold: int, major_threshold: int):
    """Return stream mask and non-overlapping segments between heads, confluences and outlets."""
    h, w = acc.shape
    stream = land & (acc >= threshold)
    incoming_count = np.zeros((h, w), dtype=np.uint32)

    for z, x in zip(*np.nonzero(stream)):
        p = int(parent[z, x])
        if p >= 0:
            pz, px = divmod(p, w)
            if stream[pz, px]:
                incoming_count[pz, px] += 1

    # A segment begins at a head (zero incoming stream cells) or a confluence
    # (more than one incoming stream cell). It stops at the next confluence
    # or coastal outlet, so downstream edges are not duplicated per tributary.
    starts = np.argwhere(stream & (incoming_count != 1))
    features = []
    for z0, x0 in starts:
        z, x = int(z0), int(x0)
        coords = [[x, z]]
        steps = 0
        termination = "coast_outlet" if parent[z, x] < 0 else "confluence"
        while steps < h * w:
            steps += 1
            p = int(parent[z, x])
            if p < 0:
                termination = "coast_outlet"
                break
            pz, px = divmod(p, w)
            if not stream[pz, px]:
                termination = "stream_threshold_boundary"
                break
            coords.append([px, pz])
            z, x = pz, px
            if incoming_count[z, x] != 1:
                termination = "coast_outlet" if parent[z, x] < 0 else "confluence"
                break

        if len(coords) < 2:
            continue
        peak = int(max(acc[cz, cx] for cx, cz in coords))
        head_accumulation = int(acc[int(z0), int(x0)])
        features.append({
            "type": "Feature",
            "properties": {
                "id": f"FLOW-{len(features) + 1:03d}",
                "class": "major" if head_accumulation >= major_threshold else "tributary",
                "head_accumulation_cells": head_accumulation,
                "peak_accumulation_cells": peak,
                "termination": termination,
                "confidence": "derived_from_surface",
            },
            "geometry": {"type": "LineString", "coordinates": coords},
        })
    return stream, features


def diagonal_flow_connectors(stream: np.ndarray, parent: np.ndarray,
                             land: np.ndarray, elevation: np.ndarray):
    """Add one land cell where a D8 stream edge would otherwise touch only diagonally."""
    h, w = stream.shape
    connectors = np.zeros((h, w), dtype=bool)
    for z, x in zip(*np.nonzero(stream)):
        p = int(parent[z, x])
        if p < 0:
            continue
        pz, px = divmod(p, w)
        if not stream[pz, px]:
            continue
        dx, dz = px - x, pz - z
        if abs(dx) != 1 or abs(dz) != 1:
            continue
        # An existing orthogonal stream cell already provides block-face continuity.
        if stream[z, px] or stream[pz, x]:
            continue
        options = [(x, pz), (px, z)]
        valid = [(cx, cz) for cx, cz in options if land[cz, cx]]
        if not valid:
            continue
        cx, cz = min(valid, key=lambda point: (float(elevation[point[1], point[0]]), point[1], point[0]))
        connectors[cz, cx] = True
    return connectors


def validate_river_channel_connectivity(stream: np.ndarray,
                                          parent: np.ndarray,
                                          river_mask: np.ndarray,
                                          lakes: np.ndarray,
                                          land: np.ndarray) -> dict:
    """Check that every non-lake D8 flow edge is connected by block faces."""
    arrays = (stream, parent, river_mask, lakes, land)
    if any(array.ndim != 2 for array in arrays) or any(
        array.shape != stream.shape for array in arrays
    ) or not stream.size:
        raise ValueError("River connectivity inputs must be matching non-empty 2D arrays")
    if any(array.dtype.kind != "b" for array in (stream, river_mask, lakes, land)):
        raise ValueError("River masks and land mask must use boolean dtypes")
    if parent.dtype.kind not in "iu":
        raise ValueError("River parent map must use an integer dtype")

    h, w = stream.shape
    masks_valid = bool(
        np.all(stream <= land)
        and np.all(river_mask <= land)
        and not np.any(river_mask & lakes)
        and np.all(stream <= (river_mask | lakes))
    )
    parent_links_valid = True
    edge_violations = 0
    checked_edges = 0
    diagonal_edges = 0
    lake_transitions = 0
    for z, x in zip(*np.nonzero(stream)):
        parent_index = int(parent[z, x])
        if parent_index < 0:
            if parent_index != -1:
                parent_links_valid = False
            continue
        if parent_index >= h * w:
            parent_links_valid = False
            continue
        pz, px = divmod(parent_index, w)
        if not land[pz, px] or not stream[pz, px]:
            parent_links_valid = False
            continue
        dx, dz = px - x, pz - z
        if max(abs(dx), abs(dz)) != 1:
            parent_links_valid = False
            continue
        if lakes[z, x] or lakes[pz, px]:
            lake_transitions += 1
            continue
        checked_edges += 1
        if not river_mask[z, x] or not river_mask[pz, px]:
            edge_violations += 1
        elif abs(dx) == 1 and abs(dz) == 1:
            diagonal_edges += 1
            if not (river_mask[z, px] or river_mask[pz, x]):
                edge_violations += 1

    return {
        "river_channel_masks_valid": masks_valid,
        "river_parent_links_valid": parent_links_valid,
        "river_channel_edges_face_connected": masks_valid and parent_links_valid and edge_violations == 0,
        "river_channel_edges_checked": checked_edges,
        "river_diagonal_edges_checked": diagonal_edges,
        "river_lake_transition_edges": lake_transitions,
        "river_channel_edge_violations": edge_violations,
    }


def validate_river_surface_flow(
    stream: np.ndarray,
    parent: np.ndarray,
    filled_height: np.ndarray,
) -> dict:
    """Check that exported block-level river surfaces never rise downstream."""
    arrays = (stream, parent, filled_height)
    if any(array.ndim != 2 for array in arrays) or any(
        array.shape != stream.shape for array in arrays
    ) or not stream.size:
        raise ValueError("River surface inputs must be matching non-empty 2D arrays")
    if stream.dtype.kind != "b":
        raise ValueError("River centreline mask must use a boolean dtype")
    if parent.dtype.kind not in "iu":
        raise ValueError("River parent map must use an integer dtype")
    if filled_height.dtype.kind not in "fiu" or not np.isfinite(filled_height).all():
        raise ValueError("Filled drainage elevations must be finite numeric values")

    h, w = stream.shape
    links_valid = True
    checked_links = 0
    uphill_violations = 0
    maximum_drop = 0
    block_levels = np.rint(filled_height).astype(np.int64)
    for z, x in zip(*np.nonzero(stream)):
        parent_index = int(parent[z, x])
        if parent_index == -1:
            continue
        if parent_index < 0 or parent_index >= h * w:
            links_valid = False
            continue
        pz, px = divmod(parent_index, w)
        if not stream[pz, px] or max(abs(px - x), abs(pz - z)) != 1:
            links_valid = False
            continue
        checked_links += 1
        drop = int(block_levels[z, x] - block_levels[pz, px])
        if drop < 0:
            uphill_violations += 1
        else:
            maximum_drop = max(maximum_drop, drop)

    return {
        "river_surface_parent_links_valid": links_valid,
        "river_surface_flow_links_checked": checked_links,
        "river_surface_flow_uphill_violations": uphill_violations,
        "river_surface_flow_max_block_drop": maximum_drop,
        "river_surface_flow_nonincreasing": links_valid and uphill_violations == 0,
    }


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--heightmap",type=Path,default=Path("build/surface-first/therian-surface-first-heightmap-16bit.png"))
    ap.add_argument("--outline",type=Path,default=Path("world/maps/continent-outline-v0.3.geojson"))
    ap.add_argument("--atlas",type=Path,default=Path("world/maps/world-atlas-v0.2.geojson"))
    ap.add_argument("--output",type=Path,default=Path("build/natural-layers"))
    ap.add_argument("--river-threshold",type=int,default=2600)
    ap.add_argument("--major-threshold",type=int,default=18000)
    args=ap.parse_args()
    if args.river_threshold < 1:
        ap.error("--river-threshold must be at least 1")
    if args.major_threshold < args.river_threshold:
        ap.error("--major-threshold must be greater than or equal to --river-threshold")
    height=read_heightmap(args.heightmap)
    outline=json.loads(args.outline.read_text(encoding="utf-8"))
    atlas=json.loads(args.atlas.read_text(encoding="utf-8"))
    land=raster_polygon(outline["geometry"]["coordinates"][0])
    if not np.any(land): raise ValueError("Empty continent mask")
    filled,parent,order=priority_flood(height,land)
    accumulation=drainage_accumulation(parent,order,land)
    accumulation_qa=validate_drainage_accumulation(accumulation,parent,land)
    stream,river_features=trace_rivers(accumulation,parent,land,args.river_threshold,args.major_threshold)
    if not np.any(stream):
        raise ValueError(
            f"No river centerline cells meet threshold {args.river_threshold}; "
            "lower --river-threshold or review the terrain accumulation."
        )
    # Convert centre lines to navigable-looking 1/3/5-block channels. Width is
    # controlled by upstream catchment area, not by arbitrary named polylines.
    stream_distance,nearest_stream=distance_transform_edt(~stream,return_indices=True)
    nearest_acc=accumulation[nearest_stream[0],nearest_stream[1]]
    river_radius=np.where(nearest_acc>=args.major_threshold,2.0,
                          np.where(nearest_acc>=8000,1.0,0.0))
    river_mask=land & (stream_distance<=river_radius)
    depression=np.maximum(filled-height,0)
    lakes,lake_features,lake_candidate_components=extract_lakes(depression,land)
    river_connectors=diagonal_flow_connectors(stream,parent,land & ~lakes,height)
    river_mask |= river_connectors
    river_mask &= ~lakes
    river_channel_qa=validate_river_channel_connectivity(
        stream,parent,river_mask,lakes,land
    )
    river_surface_qa=validate_river_surface_flow(stream,parent,filled)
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
    np.savez_compressed(args.output/"therian-natural-layers.npz",
        height=height,land=land,filled_height=filled,parent=parent,
        flow_accumulation=accumulation,river_mask=river_mask,river_centerline=stream,lake_mask=lakes,
        depression_depth=depression,region_id=region_ids,region_weights=weights,
        biome_code=biome_codes,tree_mask=tree_mask,tree_species=tree_species)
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
                     "status":"derived_prototype_requires_visual_review"},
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
    outlet_features=[
        feature for feature in river_features
        if feature["properties"].get("termination") == "coast_outlet"
    ]
    confluence_features=[
        feature for feature in river_features
        if feature["properties"].get("termination") == "confluence"
    ]
    river_segments_well_formed=bool(river_features) and all(
        len(feature["geometry"]["coordinates"]) >= 2
        and feature["properties"].get("termination") in {"confluence", "coast_outlet"}
        for feature in river_features
    )
    river_mouths_reach_coast=bool(outlet_features) and all(
        coast[int(feature["geometry"]["coordinates"][-1][1]),
              int(feature["geometry"]["coordinates"][-1][0])]
        and parent[int(feature["geometry"]["coordinates"][-1][1]),
                   int(feature["geometry"]["coordinates"][-1][0])] < 0
        for feature in outlet_features
    )
    uphill_violations=0
    for idx in order:
        z,x=divmod(int(idx),SIZE)
        pidx=int(parent[z,x])
        if pidx>=0:
            pz,px=divmod(pidx,SIZE)
            if filled[pz,px] > filled[z,x] + 1e-5:
                uphill_violations+=1
    region_weight_sums=weights[:,land].sum(axis=0)
    region_weights_valid=bool(
        np.all(np.isfinite(weights))
        and np.all(weights >= 0)
        and np.allclose(region_weight_sums, 1.0, rtol=0.0, atol=1e-5)
        and not np.any(weights[:,~land])
        and np.all((region_ids >= 0) & (region_ids < len(REGIONS)))
    )
    report={"land_cells":int(land.sum()),"drained_cells":int((parent>=0).sum()+outlet_cells),
        "coastal_outlet_cells":outlet_cells,"uphill_flow_violations":uphill_violations,
        **accumulation_qa,
        "river_cells":int(river_mask.sum()),"river_centerline_cells":int(stream.sum()),
        **river_channel_qa,
        **river_surface_qa,
        "diagonal_river_connectors":int(river_connectors.sum()),
        "river_segments":len(river_features),
        "river_outlet_segments":len(outlet_features),
        "river_confluence_segments":len(confluence_features),
        "river_segments_well_formed":river_segments_well_formed,
        "tree_candidates":int(tree_mask.sum()),
        "lake_cells":int(lakes.sum()),"lake_candidate_components":lake_candidate_components,
        "accepted_lakes":len(lake_features),"largest_accumulation":int(accumulation.max()),
        "region_coverage_share":float(covered[land].mean()),
        "region_weights_valid":region_weights_valid,
        "river_mouths_reach_coast":river_mouths_reach_coast,
        "all_land_cells_have_drainage":all_land_have_drainage,
        "regions":[{"id":r[0],"name":r[1],"base_biome":r[2],
                    "land_share":float(np.mean(region_ids[land]==i))} for i,r in enumerate(REGIONS)],
        "lake_candidates_detail":lake_features,
        "notes":["Existing four atlas rivers and seven low-confidence candidate lines are references only; derived drainage follows terrain and may not coincide.",
                 "Depression fill depth is a lake-candidate signal, not automatic proof of a natural lake.",
                 "Regional weights and biome codes are derived from the draft atlas; in-game visual QA remains pending."]}
    (args.output/"natural-layers-qa.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
