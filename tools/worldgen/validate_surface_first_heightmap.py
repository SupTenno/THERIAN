#!/usr/bin/env python3
"""Validate the THERIAN surface-first heightmap against its source coastline.

Checks image dimensions, solid land/sea separation, land connectivity and
terrain-distribution guardrails. This is static data QA; it does not replace
opening an exported Minecraft world in the target game version.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import generate_binary_structure, label
from PIL import Image as PILImage, ImageDraw


def load_land_mask(outline_path: Path, size: int) -> np.ndarray:
    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    ring = outline["geometry"]["coordinates"][0]
    points = [(int(round(x)), int(round(z))) for x, z in ring]
    image = PILImage.new("L", (size, size), 0)
    ImageDraw.Draw(image).polygon(points, fill=1)
    return np.asarray(image, dtype=np.uint8).astype(bool)


def validate(heightmap_path: Path, outline_path: Path) -> list[str]:
    errors: list[str] = []
    try:
        with Image.open(heightmap_path) as image:
            values = np.asarray(image).copy()
    except (OSError, ValueError) as exc:
        return [f"Cannot read heightmap image: {exc}"]
    if values.shape != (1200, 1200):
        return [f"Expected 1200x1200 heightmap, got {values.shape}"]
    if values.dtype != np.uint16:
        errors.append(f"Expected 16-bit unsigned image, got {values.dtype}")

    try:
        land = load_land_mask(outline_path, 1200)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as exc:
        return [f"Cannot read source coastline: {exc}"]
    if not np.any(land):
        return ["Source coastline contains no land pixels"]
    if np.all(land):
        return ["Source coastline leaves no ocean pixels"]

    heights = -100.0 + values.astype(np.float32) / 65535.0 * 250.0
    land_heights = heights[land]
    sea_heights = heights[~land]

    if not np.all(land_heights > 0.0):
        errors.append("Some land pixels are at or below sea level")
    if not np.all(sea_heights < 0.0):
        errors.append("Some ocean pixels are at or above sea level")

    # Rasterized polygon cells that meet at a corner are part of the same
    # continuous geometric landmass. Use 8-neighbour connectivity here;
    # 4-neighbour connectivity can falsely split a diagonal coastline raster.
    components, count = label(land, structure=generate_binary_structure(2, 2))
    if count != 1:
        errors.append(f"Expected one connected landmass, found {count}")

    lowland_share = float(np.mean(land_heights < 38.0))
    highland_share = float(np.mean(land_heights >= 92.0))
    elevation_bands = {
        "coastal_flats_below_18": float(np.mean(land_heights < 18.0)),
        "plains_18_to_38": float(np.mean((land_heights >= 18.0) & (land_heights < 38.0))),
        "rolling_38_to_62": float(np.mean((land_heights >= 38.0) & (land_heights < 62.0))),
        "foothills_62_to_92": float(np.mean((land_heights >= 62.0) & (land_heights < 92.0))),
        "mountain_core_92_plus": highland_share,
    }
    dz_dz, dz_dx = np.gradient(heights)
    slope = np.hypot(dz_dx, dz_dz)[land]
    if lowland_share < 0.30:
        errors.append(f"Lowland share too small: {lowland_share:.1%} (minimum 30%)")
    if highland_share > 0.20:
        errors.append(f"Highland share too large: {highland_share:.1%} (maximum 20%)")
    if float(land_heights.max()) > 150.0:
        errors.append("Land elevation exceeds configured maximum")
    if float(sea_heights.min()) < -100.5:
        errors.append("Seabed exceeds configured minimum")

    print(f"Land pixels: {int(land.sum())}")
    print(f"Land lowlands (<38): {lowland_share:.1%}")
    print(f"Land highlands (>=92): {highland_share:.1%}")
    print(f"Land elevation min/median/max: "
          f"{land_heights.min():.1f}/{np.median(land_heights):.1f}/{land_heights.max():.1f}")
    print(f"Ocean elevation min/max: {sea_heights.min():.1f}/{sea_heights.max():.1f}")
    print("Land elevation bands: " + json.dumps(elevation_bands, ensure_ascii=False))
    print(f"Land slope median/p95/p99/max: "
          f"{np.median(slope):.2f}/{np.percentile(slope, 95):.2f}/"
          f"{np.percentile(slope, 99):.2f}/{slope.max():.2f} height-units per block")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("heightmap", type=Path)
    parser.add_argument(
        "--outline", type=Path,
        default=Path("world/maps/continent-outline-v0.3.geojson")
    )
    args = parser.parse_args()
    errors = validate(args.heightmap, args.outline)
    if errors:
        for error in errors:
            print("FAIL:", error)
        raise SystemExit(1)
    print("PASS: surface-first terrain data checks")


if __name__ == "__main__":
    main()
