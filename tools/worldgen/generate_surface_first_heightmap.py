#!/usr/bin/env python3
"""Generate THERIAN's surface-first 16-bit terrain prototype.

This generator deliberately does not interpret low-confidence sketch hachures
as mountain coordinates. It creates broad buildable lowlands first, rolling
terrain second, and only two restrained, spatially limited mountain systems.
No caves, hollow volumes, underground rooms or structures are generated.

Dependencies: numpy, Pillow, scipy.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter

SIZE = 1200
MIN_HEIGHT = -100.0
MAX_HEIGHT = 150.0
SEA_LEVEL = 0.0

# Provisional local X/Z ridge axes, not compass bearings or approved landmarks.
# They are intentionally few and narrow; most of the continent remains lowland
# or rolling terrain. Coordinates can be revised after reviewing the preview.
MOUNTAIN_AXES = (
    ((350.0, 350.0), (535.0, 425.0), 42.0, 88.0),
    ((790.0, 445.0), (905.0, 555.0), 37.0, 80.0),
)


def load_outline(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def polygon_mask(outline: dict) -> tuple[np.ndarray, list[tuple[int, int]]]:
    ring = outline["geometry"]["coordinates"][0]
    points = [(int(round(x)), int(round(z))) for x, z in ring]
    image = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(image).polygon(points, fill=1)
    return np.asarray(image, dtype=np.uint8).astype(bool), points


def smooth_noise(rng: np.random.Generator, sigma: float) -> np.ndarray:
    field = rng.standard_normal((SIZE, SIZE), dtype=np.float32)
    field = gaussian_filter(field, sigma=sigma, mode="reflect")
    field -= field.mean()
    scale = float(field.std())
    if scale > 0:
        field /= scale
    return field


def distance_to_segment(x: np.ndarray, z: np.ndarray,
                        a: tuple[float, float],
                        b: tuple[float, float]) -> np.ndarray:
    ax, az = a
    bx, bz = b
    dx, dz = bx - ax, bz - az
    denom = dx * dx + dz * dz
    t = np.clip(((x - ax) * dx + (z - az) * dz) / denom, 0.0, 1.0)
    px = ax + t * dx
    pz = az + t * dz
    return np.hypot(x - px, z - pz)


def ridge_field(x: np.ndarray, z: np.ndarray,
                axis: tuple[tuple[float, float], tuple[float, float], float, float]
                ) -> np.ndarray:
    a, b, width, amplitude = axis
    distance = distance_to_segment(x, z, a, b)
    # A soft shoulder plus a narrower irregular crest; this avoids a row of
    # identical cone-shaped peaks and produces a connected mountain mass.
    shoulder = np.exp(-0.5 * (distance / (width * 2.15)) ** 2)
    crest = np.exp(-0.5 * (distance / width) ** 2)
    return amplitude * (0.42 * shoulder + 0.58 * crest)


def generate(outline_path: Path, output_dir: Path, seed: int) -> dict:
    outline = load_outline(outline_path)
    land, outline_points = polygon_mask(outline)
    rng = np.random.default_rng(seed)

    inside_distance = distance_transform_edt(land)
    outside_distance = distance_transform_edt(~land)
    z, x = np.mgrid[0:SIZE, 0:SIZE]

    macro = smooth_noise(rng, 115.0)
    regional = smooth_noise(rng, 48.0)
    local = smooth_noise(rng, 13.0)

    # Coast-to-interior rise is deliberately shallow. Broad and regional
    # noise adds connected rolling relief to the plains instead of leaving
    # almost the entire continent as one flat coastal-colour band.
    coast_rise = 5.0 + 17.0 * (1.0 - np.exp(-inside_distance / 95.0))
    lowland_surface = coast_rise + macro * 8.0 + regional * 5.0 + local * 1.35

    # Two geographically limited systems. Their influence is clipped and
    # faded before reaching the coast so settlement plains remain connected.
    mountains = np.zeros((SIZE, SIZE), dtype=np.float32)
    for axis in MOUNTAIN_AXES:
        mountains += ridge_field(x, z, axis)
    mountains = np.minimum(mountains, 128.0)

    # Break up the ridge crest with deterministic ridged noise, while keeping
    # the underlying mountain mass coherent and traversable at its margins.
    crest_variation = np.clip(1.0 + regional * 0.13 + local * 0.045, 0.74, 1.22)
    mountain_height = mountains * crest_variation

    # A gentle valley corridor through the central/eastern lowlands prevents
    # the two systems from merging into one continuous wall.
    valley_axis = ((570.0, 430.0), (755.0, 610.0))
    valley_distance = distance_to_segment(x, z, *valley_axis)
    valley_cut = 13.0 * np.exp(-0.5 * (valley_distance / 52.0) ** 2)

    land_height = lowland_surface + mountain_height - valley_cut
    land_height = gaussian_filter(land_height, sigma=2.0, mode="reflect")
    land_height = np.clip(land_height, 2.0, 145.0)

    # Underwater terrain is a solid seabed: shallow shelf near the coast,
    # progressively deeper ocean, and broad smooth bathymetry. No voids.
    ocean_noise = smooth_noise(rng, 72.0)
    shelf = 7.0 + np.minimum(outside_distance * 0.62, 72.0)
    basin = 18.0 * np.exp(-0.5 * (((x - 680.0) / 300.0) ** 2
                                  + ((z - 1080.0) / 180.0) ** 2))
    ocean_depth = -(shelf + basin + ocean_noise * 2.2)
    ocean_depth = np.clip(ocean_depth, -98.0, -2.0)

    heights = np.where(land, land_height, ocean_depth).astype(np.float32)
    encoded = np.uint16(np.round(
        (heights - MIN_HEIGHT) / (MAX_HEIGHT - MIN_HEIGHT) * 65535.0
    ))

    output_dir.mkdir(parents=True, exist_ok=True)
    heightmap_path = output_dir / "therian-surface-first-heightmap-16bit.png"
    preview_path = output_dir / "therian-surface-first-preview.png"
    metadata_path = output_dir / "therian-surface-first-metadata.json"
    Image.fromarray(encoded).save(heightmap_path)

    # Neutral, readable hypsometric preview. Water and terrain are separated
    # by elevation bands; the image is a review aid, not a texture export.
    preview = np.zeros((SIZE, SIZE, 3), dtype=np.uint8)
    depth = np.clip((-heights[~land]) / 100.0, 0.0, 1.0)
    preview[~land, 0] = (35 + 20 * (1.0 - depth)).astype(np.uint8)
    preview[~land, 1] = (82 + 48 * (1.0 - depth)).astype(np.uint8)
    preview[~land, 2] = (112 + 55 * (1.0 - depth)).astype(np.uint8)

    h = heights[land]
    land_rgb = np.zeros((h.size, 3), dtype=np.uint8)
    land_rgb[h < 18] = (174, 166, 126)       # coastal flats
    land_rgb[(h >= 18) & (h < 38)] = (132, 157, 105)  # plains
    land_rgb[(h >= 38) & (h < 62)] = (111, 143, 91)   # rolling hills
    land_rgb[(h >= 62) & (h < 92)] = (126, 119, 91)   # foothills
    land_rgb[h >= 92] = (151, 145, 137)      # mountain core
    preview[land] = land_rgb

    preview_image = Image.fromarray(preview, mode="RGB")
    ImageDraw.Draw(preview_image).line(outline_points, fill=(40, 49, 43), width=3)
    preview_image.save(preview_path)

    land_heights = heights[land]
    metadata = {
        "map_id": "THERIAN-SURFACE-FIRST",
        "version": "0.2",
        "status": "prototype_not_approved",
        "seed": seed,
        "resolution": [SIZE, SIZE],
        "source_outline": str(outline_path),
        "sea_level_relative": SEA_LEVEL,
        "height_encoding": {
            "file": heightmap_path.name,
            "bit_depth": 16,
            "relative_min": MIN_HEIGHT,
            "relative_max": MAX_HEIGHT,
            "decode": f"{MIN_HEIGHT} + gray/65535*{MAX_HEIGHT - MIN_HEIGHT}"
        },
        "surface_statistics": {
            "land_pixel_count": int(land.sum()),
            "land_height_min": float(land_heights.min()),
            "land_height_median": float(np.median(land_heights)),
            "land_height_p90": float(np.percentile(land_heights, 90)),
            "land_height_max": float(land_heights.max()),
            "land_share_below_38": float(np.mean(land_heights < 38.0)),
            "land_share_below_62": float(np.mean(land_heights < 62.0)),
            "land_share_above_92": float(np.mean(land_heights >= 92.0))
        },
        "mountain_axes_local_xz": [
            {"start": list(axis[0]), "end": list(axis[1]),
             "width": axis[2], "amplitude": axis[3]}
            for axis in MOUNTAIN_AXES
        ],
        "design_constraints": {
            "lowlands_first": True,
            "limited_mountain_systems": 2,
            "rolling_relief_strengthened": True,
            "ambiguous_sketch_hachures_used_as_mountain_centres": False,
            "continuous_solid_land_and_seabed": True,
            "underground_voids_or_structures_generated": False,
            "rivers_generated": False,
            "biomes_generated": False,
            "minecraft_save_generated": False
        },
        "outputs": {
            "heightmap": heightmap_path.name,
            "preview": preview_path.name,
            "metadata": metadata_path.name
        },
        "limitations": [
            "The ridge axes are provisional design choices, not approved map landmarks.",
            "Rolling-relief amplitudes were increased after preview inspection; verify against the source geography.",
            "This is a heightmap prototype, not a Minecraft save.",
            "Rivers, biome painting, vegetation and settlement grading are not included.",
            "Inspect the preview and settlement buildability before treating this terrain as accepted."
        ]
    }
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--outline", type=Path,
        default=Path("world/maps/continent-outline-v0.3.geojson")
    )
    parser.add_argument("--output", type=Path, default=Path("build/surface-first"))
    parser.add_argument("--seed", type=int, default=20261212)
    args = parser.parse_args()
    result = generate(args.outline, args.output, args.seed)
    print(json.dumps(result["surface_statistics"], ensure_ascii=False, indent=2))
    print(f"Heightmap: {args.output / result['outputs']['heightmap']}")
    print(f"Preview:   {args.output / result['outputs']['preview']}")
    print("Status: prototype only; inspect before Minecraft import.")


if __name__ == "__main__":
    main()
