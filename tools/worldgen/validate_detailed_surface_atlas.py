#!/usr/bin/env python3
"""Static QA for THERIAN's detailed surface atlas export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import label, maximum_filter, minimum_filter

SIZE = 1200


def land_mask(path: Path) -> np.ndarray:
    data = json.loads(path.read_text(encoding="utf-8"))
    ring = data["geometry"]["coordinates"][0]
    points = [(int(round(p[0])), int(round(p[1]))) for p in ring]
    im = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(im).polygon(points, fill=1)
    mask = np.asarray(im, dtype=np.uint8).astype(bool)
    labels, count = label(mask)
    if count > 1:
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        mask = labels == int(np.argmax(sizes))
    return mask


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("heightmap", type=Path)
    ap.add_argument("--outline", type=Path, default=Path("world/maps/continent-outline-v0.3.geojson"))
    ap.add_argument("--atlas", type=Path, default=Path("world/maps/surface-atlas-v0.1.json"))
    args = ap.parse_args()

    im = Image.open(args.heightmap)
    encoded = np.asarray(im)
    errors = []
    if encoded.shape != (SIZE, SIZE):
        errors.append(f"Expected {SIZE}x{SIZE}; got {encoded.shape}")
    if encoded.dtype != np.uint16:
        errors.append(f"Expected 16-bit PNG; got {encoded.dtype}")
    if errors:
        raise SystemExit("\n".join(errors))

    height = -100.0 + encoded.astype(np.float32) / 65535.0 * 250.0
    land = land_mask(args.outline)
    atlas = json.loads(args.atlas.read_text(encoding="utf-8"))
    labels, components = label(land)
    lh = height[land]
    sea = height[~land]

    checks = {
        "one_land_component": components == 1,
        "all_land_above_sea": bool(np.all(lh > 0)),
        "all_ocean_below_sea": bool(np.all(sea < 0)),
        "lowland_share_at_least_30pct": float(np.mean(lh < 38)) >= 0.30,
        "highland_share_at_most_20pct": float(np.mean(lh >= 92)) <= 0.20,
        "land_area_blocks": int(land.sum()),
        "land_height_min_median_max": [round(float(lh.min()), 2), round(float(np.median(lh)), 2), round(float(lh.max()), 2)],
        "lowland_share": round(float(np.mean(lh < 38)), 4),
        "highland_share": round(float(np.mean(lh >= 92)), 4)
    }

    # A simple local-relief screen identifies candidate buildable plains.
    # It is a screening metric, not a final town-site approval.
    local_relief = maximum_filter(height, size=17) - minimum_filter(height, size=17)
    buildable = land & (local_relief <= 5.0) & (height >= 2.0) & (height <= 42.0)
    checks["candidate_buildable_share_of_land"] = round(float(buildable.sum() / land.sum()), 4)

    river_results = []
    for river in atlas["layers"]["hydrology"]:
        if river["type"] not in ("major_river", "secondary_river"):
            continue
        samples = []
        path = river["path"]
        for a, b in zip(path[:-1], path[1:]):
            length = max(2, int(np.hypot(b[0]-a[0], b[1]-a[1])) + 1)
            for t in np.linspace(0, 1, length, endpoint=False):
                x = int(round(a[0] + (b[0]-a[0])*t))
                z = int(round(a[1] + (b[1]-a[1])*t))
                if 0 <= x < SIZE and 0 <= z < SIZE:
                    samples.append(float(height[z, x]))
        x, z = path[-1]
        if 0 <= x < SIZE and 0 <= z < SIZE:
            samples.append(float(height[z, x]))
        diffs = np.diff(samples)
        uphill = float(max(0.0, np.max(diffs))) if len(diffs) else 0.0
        result = {"id": river["id"], "max_sampled_uphill_step": round(uphill, 3), "downhill": uphill <= 0.15}
        river_results.append(result)
        if not result["downhill"]:
            errors.append(f"{river['id']} has sampled uphill section {uphill:.3f}")

    checks["river_checks"] = river_results
    for key, value in checks.items():
        print(f"{key}: {value}")
    if errors:
        for error in errors:
            print("FAIL:", error)
        raise SystemExit(1)
    print("PASS: static detailed-surface checks. This does not certify a Minecraft save.")


if __name__ == "__main__":
    main()
