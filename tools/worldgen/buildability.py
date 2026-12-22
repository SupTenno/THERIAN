#!/usr/bin/env python3
"""Footprint-based, non-destructive buildability analysis for THERIAN terrain rasters."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any

import numpy as np
from scipy.ndimage import distance_transform_edt


@dataclass(frozen=True)
class SiteSpec:
    width: int
    depth: int
    max_p95_slope: float
    max_slope: float
    max_relief: float
    max_roughness: float
    min_freshwater_distance: float = 0.0
    max_freshwater_distance: float = 10_000.0
    max_coast_distance: float = 10_000.0
    min_roughness: float = 0.0


SITE_SPECS: dict[str, SiteSpec] = {
    "capital": SiteSpec(64, 64, 0.075, 0.18, 14.0, 5.5, 4.0, 90.0),
    "city": SiteSpec(48, 48, 0.085, 0.20, 16.0, 6.5, 3.0, 100.0),
    "town": SiteSpec(36, 36, 0.105, 0.24, 20.0, 8.0, 2.0, 110.0),
    "village": SiteSpec(24, 24, 0.13, 0.30, 24.0, 10.0, 1.0, 120.0),
    "fortress": SiteSpec(32, 32, 0.16, 0.38, 30.0, 13.0, 0.0, 180.0),
    "port": SiteSpec(40, 32, 0.10, 0.25, 18.0, 8.0, 0.0, 10_000.0, 12.0),
    "farm": SiteSpec(32, 32, 0.055, 0.14, 8.0, 3.5, 2.0, 55.0),
    "outpost": SiteSpec(16, 16, 0.19, 0.42, 34.0, 16.0, 0.0, 220.0),
    "dungeon_entrance": SiteSpec(14, 14, 0.23, 0.48, 40.0, 20.0, 0.0, 260.0, min_roughness=1.5),
}


def _validate_layers(layers: dict[str, np.ndarray]) -> tuple[np.ndarray, ...]:
    required = ("height", "land", "river_mask", "lake_mask")
    missing = [key for key in required if key not in layers]
    if missing:
        raise ValueError(f"Missing natural-layer arrays: {', '.join(missing)}")
    height = np.asarray(layers["height"], dtype=np.float32)
    land = np.asarray(layers["land"], dtype=bool)
    river = np.asarray(layers["river_mask"], dtype=bool)
    lake = np.asarray(layers["lake_mask"], dtype=bool)
    if height.ndim != 2 or min(height.shape) < 2:
        raise ValueError("height must be a two-dimensional raster at least 2x2")
    if any(array.shape != height.shape for array in (land, river, lake)):
        raise ValueError("height, land, river_mask and lake_mask must have identical shapes")
    if not np.isfinite(height).all():
        raise ValueError("height contains non-finite values")
    if np.any((river | lake) & ~land):
        raise ValueError("river/lake masks must be contained by the land raster")
    return height, land, river, lake


def _stable_id(site_type: str, x: int, z: int) -> str:
    raw = f"therian-buildability-v1:{site_type}:{x}:{z}".encode("utf-8")
    return f"SITE-{site_type.upper()}-{hashlib.sha256(raw).hexdigest()[:12].upper()}"


def _footprint_metrics_with_reasons(
    height: np.ndarray,
    slope: np.ndarray,
    land: np.ndarray,
    freshwater_mask: np.ndarray,
    freshwater_distance: np.ndarray,
    coast_distance: np.ndarray,
    spec: SiteSpec,
    x: int,
    z: int,
) -> tuple[dict[str, float] | None, list[str]]:
    half_w, half_d = spec.width // 2, spec.depth // 2
    x0, x1 = x - half_w, x - half_w + spec.width
    z0, z1 = z - half_d, z - half_d + spec.depth
    if x0 < 0 or z0 < 0 or x1 > height.shape[1] or z1 > height.shape[0]:
        return None, ["footprint_outside_raster"]

    h = height[z0:z1, x0:x1]
    s = slope[z0:z1, x0:x1]
    l = land[z0:z1, x0:x1]
    wet = freshwater_mask[z0:z1, x0:x1]
    if h.size != spec.width * spec.depth:
        return None, ["incomplete_footprint"]

    reasons: list[str] = []
    if not np.all(l):
        reasons.append("contains_non_land")
    if np.any(wet):
        reasons.append("intersects_freshwater")
    if reasons:
        return None, reasons

    p05, median, p95 = (float(v) for v in np.percentile(h, [5, 50, 95]))
    relief = p95 - p05
    slope_p95 = float(np.percentile(s, 95))
    slope_max = float(np.max(s))
    roughness = float(np.std(h))
    freshwater = float(np.min(freshwater_distance[z0:z1, x0:x1]))
    coast = float(np.min(coast_distance[z0:z1, x0:x1]))

    checks = (
        (slope_p95 > spec.max_p95_slope, "p95_slope_exceeded"),
        (slope_max > spec.max_slope, "maximum_slope_exceeded"),
        (relief > spec.max_relief, "relief_exceeded"),
        (roughness > spec.max_roughness, "roughness_above_limit"),
        (roughness < spec.min_roughness, "roughness_below_minimum"),
        (freshwater < spec.min_freshwater_distance, "too_close_to_freshwater"),
        (freshwater > spec.max_freshwater_distance, "too_far_from_freshwater"),
        (coast > spec.max_coast_distance, "too_far_from_coast"),
    )
    reasons.extend(reason for failed, reason in checks if failed)
    if reasons:
        return None, reasons

    cut = np.maximum(h - median, 0.0)
    fill = np.maximum(median - h, 0.0)
    cell_area = 1.0  # One raster cell is one horizontal block; volume is in block^3.
    return {
        "land_ratio": float(np.mean(l)),
        "slope_p95": slope_p95,
        "slope_max": slope_max,
        "elevation_p05": p05,
        "elevation_median": median,
        "elevation_p95": p95,
        "elevation_relief_p90": relief,
        "roughness_stddev": roughness,
        "freshwater_distance_blocks": freshwater,
        "coast_distance_blocks": coast,
        "estimated_cut_blocks3": float(np.sum(cut) * cell_area),
        "estimated_fill_blocks3": float(np.sum(fill) * cell_area),
        "estimated_total_earthworks_blocks3": float((np.sum(cut) + np.sum(fill)) * cell_area),
        "grading_reference_elevation": median,
    }, []


def _footprint_metrics(
    height: np.ndarray,
    slope: np.ndarray,
    land: np.ndarray,
    freshwater_mask: np.ndarray,
    freshwater_distance: np.ndarray,
    coast_distance: np.ndarray,
    spec: SiteSpec,
    x: int,
    z: int,
) -> dict[str, float] | None:
    metrics, _ = _footprint_metrics_with_reasons(
        height, slope, land, freshwater_mask, freshwater_distance,
        coast_distance, spec, x, z
    )
    return metrics

def analyze_buildability(
    layers: dict[str, np.ndarray],
    *,
    origin_x: int | None = None,
    origin_z: int | None = None,
    max_per_type: int = 20,
    candidate_stride: int = 4,
    shortlist_per_type: int = 500,
) -> dict[str, Any]:
    """Return candidate-only footprint polygons; never approves or performs grading."""
    if (origin_x is None) != (origin_z is None):
        raise ValueError("origin_x and origin_z must be supplied together")
    if max_per_type < 1 or candidate_stride < 1 or shortlist_per_type < 1:
        raise ValueError("candidate limits and stride must be positive")

    height, land, river, lake = _validate_layers(layers)
    freshwater_mask = river | lake
    freshwater_distance = distance_transform_edt(~freshwater_mask)
    coast_distance = distance_transform_edt(land)
    gy, gx = np.gradient(height)
    slope = np.hypot(gx, gy) * 0.55

    features: list[dict[str, Any]] = []
    occupied_bounds: list[tuple[int, int, int, int]] = []
    rejected = {site_type: 0 for site_type in SITE_SPECS}
    rejected_reasons: dict[str, dict[str, int]] = {site_type: {} for site_type in SITE_SPECS}
    search_diagnostics: dict[str, dict[str, int | bool]] = {}
    for site_type, spec in SITE_SPECS.items():
        half_w, half_d = spec.width // 2, spec.depth // 2
        valid_centres = land.copy()
        valid_centres[:half_d, :] = False
        valid_centres[height.shape[0] - (spec.depth - half_d - 1):, :] = False
        valid_centres[:, :half_w] = False
        valid_centres[:, height.shape[1] - (spec.width - half_w - 1):] = False

        # A smooth centre score is only a shortlist heuristic. Full footprint
        # metrics below decide whether a candidate is retained.
        centre_score = 1.0 / (1.0 + slope * 5.0 + np.maximum(height - 45.0, 0.0) / 90.0)
        if site_type == "port":
            centre_score *= np.exp(-np.maximum(coast_distance - 4.0, 0.0) / 5.0)
        elif site_type == "farm":
            centre_score *= np.exp(-np.abs(height - 25.0) / 45.0)
        elif site_type == "dungeon_entrance":
            centre_score *= 1.0 + np.minimum(slope, 0.5)
        centre_score[~valid_centres] = -1.0

        sampled = np.zeros_like(valid_centres)
        sampled[::candidate_stride, ::candidate_stride] = True
        sampled &= valid_centres
        coords = np.argwhere(sampled)
        if coords.size == 0:
            search_diagnostics[site_type] = {
                "candidate_centres_total": 0,
                "shortlist_evaluated": 0,
                "shortlist_limit_reached": False,
                "candidate_limit": max_per_type,
                "stopped_at_candidate_limit": False,
                "accepted_count": 0,
            }
            continue
        scores = centre_score[coords[:, 0], coords[:, 1]]
        order = np.argsort(-scores, kind="stable")[:shortlist_per_type]
        accepted: list[tuple[int, int, float]] = []
        shortlist_evaluated = 0
        stopped_at_candidate_limit = False
        for index in order:
            shortlist_evaluated += 1
            z, x = (int(v) for v in coords[index])
            metrics, reasons = _footprint_metrics_with_reasons(
                height, slope, land, freshwater_mask, freshwater_distance,
                coast_distance, spec, x, z
            )
            if metrics is None:
                rejected[site_type] += 1
                for reason in reasons:
                    rejected_reasons[site_type][reason] = rejected_reasons[site_type].get(reason, 0) + 1
                continue
            x0, x1 = x - half_w - 4, x - half_w + spec.width + 4
            z0, z1 = z - half_d - 4, z - half_d + spec.depth + 4
            if any(x0 < ox1 and x1 > ox0 and z0 < oz1 and z1 > oz0
                   for ox0, oz0, ox1, oz1 in occupied_bounds):
                rejected[site_type] += 1
                reason = "overlaps_reserved_candidate_buffer"
                rejected_reasons[site_type][reason] = rejected_reasons[site_type].get(reason, 0) + 1
                continue

            slope_score = max(0.0, 1.0 - metrics["slope_p95"] / max(spec.max_p95_slope, 1e-6))
            relief_score = max(0.0, 1.0 - metrics["elevation_relief_p90"] / max(spec.max_relief, 1e-6))
            freshwater_score = 1.0 / (1.0 + metrics["freshwater_distance_blocks"] / 50.0)
            score = 0.45 * slope_score + 0.35 * relief_score + 0.20 * freshwater_score
            accepted.append((x, z, float(score)))
            occupied_bounds.append((x0, z0, x1, z1))
            if len(accepted) >= max_per_type:
                stopped_at_candidate_limit = True
                break

        search_diagnostics[site_type] = {
            "candidate_centres_total": int(coords.shape[0]),
            "shortlist_evaluated": shortlist_evaluated,
            "shortlist_limit_reached": bool(coords.shape[0] > len(order)),
            "candidate_limit": max_per_type,
            "stopped_at_candidate_limit": stopped_at_candidate_limit,
            "accepted_count": len(accepted),
        }

        for rank, (x, z, score) in enumerate(accepted, start=1):
            metrics = _footprint_metrics(
                height, slope, land, freshwater_mask, freshwater_distance,
                coast_distance, spec, x, z
            )
            assert metrics is not None
            x0, x1 = x - half_w, x - half_w + spec.width
            z0, z1 = z - half_d, z - half_d + spec.depth
            ring = [[x0, z0], [x1, z0], [x1, z1], [x0, z1], [x0, z0]]
            props: dict[str, Any] = {
                "id": _stable_id(site_type, x, z),
                "site_type": site_type,
                "rank_within_type": rank,
                "annotation": "buildability_footprint_candidate",
                "status": "candidate_only",
                "construction": False,
                "grading_approved": False,
                "footprint_width_blocks": spec.width,
                "footprint_depth_blocks": spec.depth,
                "center_local_xz": [x, z],
                "bounds_local_xz": [x0, z0, x1, z1],
                "suitability_score": round(score, 5),
                **{key: round(value, 3) for key, value in metrics.items()},
            }
            if origin_x is not None and origin_z is not None:
                props["center_world_xz"] = [origin_x + x, origin_z + z]
                props["bounds_world_xz"] = [
                    origin_x + x0, origin_z + z0, origin_x + x1, origin_z + z1
                ]
            features.append({
                "type": "Feature",
                "properties": props,
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            })

    return {
        "type": "FeatureCollection",
        "name": "THERIAN footprint buildability candidates v1",
        "metadata": {
            "schema_version": 1,
            "coordinate_system": "LOCAL_XZ",
            "raster_width": int(height.shape[1]),
            "raster_height": int(height.shape[0]),
            "cell_size_blocks": 1,
            "world_origin": (
                {"x": origin_x, "z": origin_z} if origin_x is not None else None
            ),
            "status": "planning_candidates_only",
            "no_structures_generated": True,
            "no_terrain_modified": True,
            "grading_model": "balanced_cut_fill_to_footprint_median_estimate_only",
            "site_type_limits": {key: max_per_type for key in SITE_SPECS},
            "rejected_candidate_counts": rejected,
            "rejected_candidate_reasons": rejected_reasons,
            "candidate_search_diagnostics": search_diagnostics,
        },
        "features": features,
    }
