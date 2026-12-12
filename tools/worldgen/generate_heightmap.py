#!/usr/bin/env python3
"""Generate a deterministic 16-bit heightmap prototype for THERIAN.

Input:
  world/maps/continent-outline-v0.3.geojson
  world/maps/source-symbols-v0.1.geojson

Outputs:
  build/therian-heightmap-16bit.png
  build/therian-heightmap-preview.png
  build/therian-heightmap-metadata.json

The generated elevations are relative to a conceptual sea level of 0.
They are a prototype, not final Minecraft Y coordinates.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter

MIN_HEIGHT = -150.0
MAX_HEIGHT = 220.0
SIZE = 1200


def load_geojson(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def polygon_mask(outline: dict, size: int) -> tuple[np.ndarray, list[tuple[int, int]]]:
    ring = outline["geometry"]["coordinates"][0]
    points = [(int(round(x)), int(round(z))) for x, z in ring]
    image = Image.new("L", (size, size), 0)
    ImageDraw.Draw(image).polygon(points, fill=1)
    return np.asarray(image, dtype=np.uint8).astype(bool), points


def value_noise(size: int, scale: int, rng: np.random.Generator) -> np.ndarray:
    rows = max(2, int(np.ceil(size / scale)) + 2)
    cols = max(2, int(np.ceil(size / scale)) + 2)
    grid = rng.random((rows, cols), dtype=np.float32) * 2.0 - 1.0
    image = Image.fromarray(np.uint8(np.clip((grid + 1.0) * 127.5, 0, 255)))
    resized = image.resize((size, size), Image.Resampling.BICUBIC)
    return np.asarray(resized, dtype=np.float32) / 127.5 - 1.0


def generate(outline_path: Path, symbols_path: Path, output_dir: Path, seed: int) -> None:
    outline = load_geojson(outline_path)
    symbols = load_geojson(symbols_path)
    land, outline_points = polygon_mask(outline, SIZE)

    rng = np.random.default_rng(seed)
    noise = (
        value_noise(SIZE, 220, rng) * 18.0
        + value_noise(SIZE, 90, rng) * 9.0
        + value_noise(SIZE, 32, rng) * 3.5
    )

    inside_distance = distance_transform_edt(land)
    outside_distance = distance_transform_edt(~land)
    y, x = np.mgrid[0:SIZE, 0:SIZE]

    # Broad lowland-to-interior rise. This is intentionally not a detailed
    # terrain simulation; it creates a first test surface for map review.
    land_height = 10.0 + np.clip(inside_distance / 2.4, 0.0, 42.0) + noise

    # Only use explicitly tagged hachure candidates as possible upland seeds.
    # Their interpretation remains uncertain, so the influence is broad and mild.
    mountain_field = np.zeros((SIZE, SIZE), dtype=np.float32)
    candidate_centers = []
    for feature in symbols.get("features", []):
        props = feature.get("properties", {})
        if props.get("type") != "hachure_candidate":
            continue
        coords = feature.get("geometry", {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        cx, cz = float(coords[0]), float(coords[1])
        candidate_centers.append([round(cx), round(cz)])
        mountain_field += 85.0 * np.exp(
            -(((x - cx) / 85.0) ** 2 + ((y - cz) / 55.0) ** 2) / 2.0
        )
    mountain_field = np.clip(mountain_field, 0.0, 150.0)
    land_height += mountain_field
    land_height = gaussian_filter(land_height, sigma=2.2) + noise * 0.28

    # Ocean: a variable shelf, then a gradual deepening. A subtle basin and
    # ridge are included as test features, not as approved geography.
    ocean_depth = -(8.0 + np.clip(outside_distance / 4.0, 0.0, 90.0)
                    + np.maximum(0.0, noise) * 2.5)
    basin = 42.0 * np.exp(
        -(((x - 650.0) / 330.0) ** 2 + ((y - 1080.0) / 115.0) ** 2) / 2.0
    )
    ridge = 22.0 * np.exp(-((y - (0.45 * x + 260.0)) / 75.0) ** 2 / 2.0)
    ocean_depth = ocean_depth - basin + ridge

    heights = np.where(land, land_height, ocean_depth)
    heights = np.clip(heights, MIN_HEIGHT, MAX_HEIGHT)

    output_dir.mkdir(parents=True, exist_ok=True)
    encoded = np.uint16(np.round(
        (heights - MIN_HEIGHT) / (MAX_HEIGHT - MIN_HEIGHT) * 65535.0
    ))
    Image.fromarray(encoded).save(output_dir / "therian-heightmap-16bit.png")

    preview = np.zeros((SIZE, SIZE, 3), dtype=np.uint8)
    ocean_norm = np.clip((-heights) / 150.0, 0.0, 1.0)
    preview[~land, 0] = (30 + 40 * (1 - ocean_norm[~land])).astype(np.uint8)
    preview[~land, 1] = (85 + 90 * (1 - ocean_norm[~land])).astype(np.uint8)
    preview[~land, 2] = (125 + 90 * (1 - ocean_norm[~land])).astype(np.uint8)
    land_norm = np.clip(heights[land] / MAX_HEIGHT, 0.0, 1.0)
    preview[land, 0] = (110 + 100 * land_norm).astype(np.uint8)
    preview[land, 1] = (145 - 50 * land_norm).astype(np.uint8)
    preview[land, 2] = (95 - 55 * land_norm).astype(np.uint8)
    preview_image = Image.fromarray(preview, "RGB")
    draw = ImageDraw.Draw(preview_image)
    draw.line(outline_points, fill="#243b32", width=4)
    preview_image.save(output_dir / "therian-heightmap-preview.png")

    metadata = {
        "map_id": "THERIAN-HEIGHTMAP-PROTOTYPE",
        "version": "0.1",
        "status": "prototype_not_approved",
        "seed": seed,
        "resolution": [SIZE, SIZE],
        "source_outline": str(outline_path),
        "source_symbols": str(symbols_path),
        "height_encoding": {
            "file": "therian-heightmap-16bit.png",
            "bit_depth": 16,
            "gray_min": 0,
            "gray_max": 65535,
            "relative_height_min": MIN_HEIGHT,
            "relative_height_max": MAX_HEIGHT,
            "decode": "relative_height = -150 + gray/65535*370"
        },
        "assumptions": {
            "conceptual_sea_level_relative": 0,
            "candidate_upland_centers": candidate_centers,
            "land_height_is_procedural": True,
            "ocean_depth_is_procedural": True
        },
        "limitations": [
            "All heights are provisional and not approved by the user.",
            "The outline and symbol positions are approximate manual tracings.",
            "Relative heights are not Minecraft world Y coordinates.",
            "The PNG is an interchange heightmap, not a Minecraft save."
        ]
    }
    with (output_dir / "therian-heightmap-metadata.json").open("w", encoding="utf-8") as handle:
        json.dump(metadata, handle, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outline", type=Path, default=Path("world/maps/continent-outline-v0.3.geojson"))
    parser.add_argument("--symbols", type=Path, default=Path("world/maps/source-symbols-v0.1.geojson"))
    parser.add_argument("--output", type=Path, default=Path("build"))
    parser.add_argument("--seed", type=int, default=20261212)
    args = parser.parse_args()
    generate(args.outline, args.symbols, args.output, args.seed)


if __name__ == "__main__":
    main()
