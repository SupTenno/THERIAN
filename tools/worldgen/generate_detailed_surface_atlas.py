#!/usr/bin/env python3
"""Generate the detailed THERIAN surface heightmap from the layered atlas.

One pixel equals one horizontal Minecraft block. The source coastline remains
the hand-traced draft; tiny raster artefacts are removed. Rivers are explicit
proposed corridors and are carved into a monotonically descending channel
profile. This exports a heightmap and review atlas, not a Minecraft save.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

SIZE = 1200
HMIN, HMAX = -100.0, 150.0
SEED_DEFAULT = 20261212


def load_mask(outline_path: Path) -> tuple[np.ndarray, list[tuple[int, int]]]:
    source = json.loads(outline_path.read_text(encoding="utf-8"))
    ring = source["geometry"]["coordinates"][0]
    points = [(int(round(p[0])), int(round(p[1]))) for p in ring]
    canvas = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(canvas).polygon(points, fill=1)
    mask = np.asarray(canvas, dtype=np.uint8).astype(bool)
    labels, count = label(mask)
    if count > 1:
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        largest = int(np.argmax(sizes))
        mask = labels == largest
    return mask, points


def noise(rng: np.random.Generator, sigma: float) -> np.ndarray:
    a = rng.standard_normal((SIZE, SIZE), dtype=np.float32)
    a = gaussian_filter(a, sigma=sigma, mode="reflect")
    a -= a.mean()
    a /= max(float(a.std()), 1e-6)
    return a


def distance_to_segment(x: np.ndarray, z: np.ndarray,
                        a: tuple[float, float], b: tuple[float, float]) -> np.ndarray:
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = np.clip(((x - a[0]) * dx + (z - a[1]) * dz) /
                max(dx * dx + dz * dz, 1e-9), 0.0, 1.0)
    return np.hypot(x - (a[0] + t * dx), z - (a[1] + t * dz))


def interpolate_path(path: list[list[int]], spacing: float = 1.0) -> np.ndarray:
    samples = []
    for p0, p1 in zip(path[:-1], path[1:]):
        a, b = np.asarray(p0, dtype=float), np.asarray(p1, dtype=float)
        n = max(2, int(np.linalg.norm(b - a) / spacing) + 1)
        segment = np.linspace(a, b, n, endpoint=False)
        samples.extend(segment)
    samples.append(np.asarray(path[-1], dtype=float))
    return np.asarray(samples)


def carve_rivers(height: np.ndarray, land: np.ndarray,
                 atlas: dict) -> tuple[np.ndarray, list[dict]]:
    z, x = np.mgrid[0:SIZE, 0:SIZE]
    result = height.copy()
    verified = []
    for river in atlas["layers"]["hydrology"]:
        if river["type"] not in ("major_river", "secondary_river"):
            continue
        samples = interpolate_path(river["path"], spacing=1.0)
        cumulative = np.concatenate(([0.0], np.cumsum(
            np.linalg.norm(np.diff(samples, axis=0), axis=1))))
        total = max(float(cumulative[-1]), 1.0)
        source_level = min(55.0, float(np.max(result[land])) * 0.62)
        bed_profile = source_level - (source_level - 1.5) * (cumulative / total)
        width = 3.5 if river["type"] == "major_river" else 2.5
        for (px, pz), bed in zip(samples, bed_profile):
            if not (0 <= px < SIZE and 0 <= pz < SIZE):
                continue
            radius = width * 3.0
            x0, x1 = max(0, int(px - radius)), min(SIZE, int(px + radius + 1))
            z0, z1 = max(0, int(pz - radius)), min(SIZE, int(pz + radius + 1))
            xx, zz = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1))
            d = np.hypot(xx - px, zz - pz)
            influence = np.exp(-0.5 * (d / width) ** 2)
            local_land = land[z0:z1, x0:x1]
            local = result[z0:z1, x0:x1]
            target = bed + 2.2 + 1.8 * (d / max(width, 1.0))
            lowered = local - influence * np.maximum(local - target, 0.0)
            local[local_land] = np.minimum(local[local_land], lowered[local_land])
        # Enforce a monotonically descending thalweg at the nearest block
        # centre. This is a narrow channel cut, not a broad terrain flattening.
        previous = float("inf")
        for (px, pz), bed in zip(samples, bed_profile):
            ix, iz = int(round(px)), int(round(pz))
            if 0 <= ix < SIZE and 0 <= iz < SIZE and land[iz, ix]:
                target = min(float(bed) + 0.8, previous - 0.015)
                result[iz, ix] = min(result[iz, ix], target)
                previous = float(result[iz, ix])
        sampled = np.array([result[int(round(p[1])), int(round(p[0]))] for p in samples])
        # Report the actual sampled longitudinal profile after the final cut.
        verified.append({
            "id": river["id"],
            "name": river["name"],
            "length_blocks_approx": round(total, 1),
            "source_bed": round(float(sampled[0]), 2),
            "outlet_bed": round(float(sampled[-1]), 2),
            "sampled_nonincreasing": bool(np.all(np.diff(sampled) <= 0.15)),
            "sampled_max_uphill_step": round(float(max(0.0, np.max(np.diff(sampled)))), 3)
        })
    return result, verified


def render_preview(height: np.ndarray, land: np.ndarray, outline: list[tuple[int, int]],
                   atlas: dict, output: Path) -> None:
    # Elevation colour bands, intentionally subdued for map legibility.
    rgb = np.zeros((SIZE, SIZE, 3), dtype=np.uint8)
    water = ~land
    depth = np.clip(-height[water] / 100.0, 0, 1)
    rgb[water, 0] = (29 + 18 * (1 - depth)).astype(np.uint8)
    rgb[water, 1] = (65 + 35 * (1 - depth)).astype(np.uint8)
    rgb[water, 2] = (91 + 39 * (1 - depth)).astype(np.uint8)
    h = height[land]
    colors = np.zeros((h.size, 3), dtype=np.uint8)
    colors[h < 10] = (185, 174, 137)
    colors[(h >= 10) & (h < 24)] = (143, 157, 112)
    colors[(h >= 24) & (h < 42)] = (119, 143, 99)
    colors[(h >= 42) & (h < 65)] = (135, 128, 101)
    colors[(h >= 65) & (h < 95)] = (145, 139, 128)
    colors[h >= 95] = (177, 173, 165)
    rgb[land] = colors
    im = Image.fromarray(rgb, "RGB")
    draw = ImageDraw.Draw(im, "RGBA")
    draw.line(outline + [outline[0]], fill=(30, 35, 34, 230), width=3)

    # 100-block grid; major 600-block lines are heavier.
    for v in range(0, SIZE + 1, 100):
        major = v % 600 == 0
        c = (30, 38, 39, 105 if major else 48)
        w = 2 if major else 1
        draw.line((v, 0, v, SIZE), fill=c, width=w)
        draw.line((0, v, SIZE, v), fill=c, width=w)

    for river in atlas["layers"]["hydrology"]:
        if river["type"] not in ("major_river", "secondary_river"):
            continue
        pts = [tuple(p) for p in river["path"]]
        draw.line(pts, fill=(80, 192, 216, 235), width=5 if river["type"] == "major_river" else 3)
        for px, pz in pts[::2]:
            draw.ellipse((px-3,pz-3,px+3,pz+3), fill=(205,239,244,230))

    for region in atlas["layers"]["natural_regions"]:
        polygon = region.get("polygon")
        if polygon:
            pts = [tuple(p) for p in polygon]
            draw.polygon(pts, fill=(77, 115, 82, 32), outline=(188, 194, 160, 105))
            cx = int(sum(p[0] for p in polygon) / len(polygon))
            cz = int(sum(p[1] for p in polygon) / len(polygon))
            draw.text((cx, cz), region["name"], fill=(245, 242, 220, 225))
    for area in atlas["layers"]["settlement_search_areas"]:
        polygon = area.get("search_polygon")
        if polygon:
            pts = [tuple(p) for p in polygon]
            draw.line(pts + [pts[0]], fill=(239, 210, 143, 230), width=2)
            cx = int(sum(p[0] for p in polygon) / len(polygon))
            cz = int(sum(p[1] for p in polygon) / len(polygon))
            draw.text((cx, cz), area["name"], fill=(255, 242, 211, 255))
        else:
            x0,z0,x1,z1 = area["search_bbox"]
            draw.rectangle((x0,z0,x1,z1), outline=(239,210,143,230), width=2)
            draw.text((x0+4,z0+4), area["name"], fill=(255,242,211,255))

    for v in range(0, SIZE, 100):
        draw.text((v+3, 3), str(v), fill=(245,245,236,190))
        draw.text((3, v+3), str(v), fill=(245,245,236,190))
    im.save(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outline", type=Path, default=Path("world/maps/continent-outline-v0.3.geojson"))
    parser.add_argument("--atlas", type=Path, default=Path("world/maps/surface-atlas-v0.1.json"))
    parser.add_argument("--output", type=Path, default=Path("build/detailed-surface"))
    parser.add_argument("--seed", type=int, default=SEED_DEFAULT)
    args = parser.parse_args()

    atlas = json.loads(args.atlas.read_text(encoding="utf-8"))
    land, outline = load_mask(args.outline)
    rng = np.random.default_rng(args.seed)
    inside = distance_transform_edt(land)
    outside = distance_transform_edt(~land)
    z, x = np.mgrid[0:SIZE, 0:SIZE]
    macro, regional, local = noise(rng, 115), noise(rng, 48), noise(rng, 13)

    # Broad lowland foundation; most of the continent stays buildable.
    coast = 5.0 + 17.0 * (1.0 - np.exp(-inside / 95.0))
    terrain = coast + macro * 7.0 + regional * 4.0 + local * 1.0

    # Limited mountain systems, spatially restrained and separated by passes.
    mountain = np.zeros((SIZE, SIZE), dtype=np.float32)
    for a, b, width, amplitude in (
        ((350, 350), (535, 425), 42, 108),
        ((790, 445), (905, 555), 37, 96),
    ):
        d = distance_to_segment(x, z, a, b)
        mountain += amplitude * (
            0.42 * np.exp(-0.5 * (d / (width * 2.15)) ** 2) +
            0.58 * np.exp(-0.5 * (d / width) ** 2)
        )
    mountain *= np.clip(1.0 + regional * 0.13 + local * 0.04, 0.75, 1.22)
    terrain += np.minimum(mountain, 112.0)

    # A low corridor keeps the two highland groups from merging into a wall.
    valley = distance_to_segment(x, z, (570, 430), (755, 610))
    terrain -= 16.0 * np.exp(-0.5 * (valley / 55.0) ** 2)
    terrain = gaussian_filter(terrain, 2.0, mode="reflect")
    terrain = np.clip(terrain, 2.0, 145.0)

    seabed = -(7.0 + np.minimum(outside * 0.62, 72.0) + noise(rng, 72) * 2.2)
    seabed = np.clip(seabed, -98.0, -2.0)
    height = np.where(land, terrain, seabed).astype(np.float32)

    # Carve the river corridors into the land; keep watercourse paths as a
    # separate data layer so a later Minecraft importer can place water.
    height, river_checks = carve_rivers(height, land, atlas)

    args.output.mkdir(parents=True, exist_ok=True)
    heightmap = args.output / "therian-detailed-heightmap-16bit.png"
    preview = args.output / "therian-detailed-surface-atlas.png"
    metadata_file = args.output / "therian-detailed-surface-metadata.json"
    encoded = np.uint16(np.round((height - HMIN) / (HMAX - HMIN) * 65535))
    Image.fromarray(encoded, mode="I;16").save(heightmap)
    render_preview(height, land, outline, atlas, preview)

    lh = height[land]
    labels, component_count = label(land)
    metadata = {
        "map_id": "THERIAN-DETAILED-SURFACE",
        "version": "0.1",
        "status": "prototype_requires_visual_review",
        "seed": args.seed,
        "resolution_blocks": [SIZE, SIZE],
        "pixel_to_block": 1,
        "land_components_4_connected": int(component_count),
        "land_height_percentiles": {
            str(p): round(float(np.percentile(lh, p)), 2) for p in (0, 25, 50, 75, 90, 95, 99, 100)
        },
        "land_share_below_38": round(float(np.mean(lh < 38)), 4),
        "land_share_above_92": round(float(np.mean(lh >= 92)), 4),
        "river_checks": river_checks,
        "height_encoding": {"min": HMIN, "max": HMAX, "bit_depth": 16, "sea_level_relative": 0},
        "outputs": {"heightmap": heightmap.name, "preview": preview.name},
        "not_yet_generated": ["Minecraft save", "biome painting", "vegetation", "settlement roads", "buildings", "underground content"],
        "acceptance_note": "Review the preview and inspect river gradients/buildable terrain before importing to Minecraft."
    }
    metadata_file.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
