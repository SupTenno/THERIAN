#!/usr/bin/env python3
"""Generate candidate-only buildable site footprints from THERIAN natural layers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from buildability import analyze_buildability


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--layers", type=Path,
        default=Path("build/natural-layers/therian-natural-layers.npz"),
    )
    parser.add_argument(
        "--output", type=Path,
        default=Path("build/natural-layers/buildability-sites.geojson"),
    )
    parser.add_argument("--origin-x", type=int)
    parser.add_argument("--origin-z", type=int)
    parser.add_argument("--max-per-type", type=int, default=20)
    args = parser.parse_args()

    if (args.origin_x is None) != (args.origin_z is None):
        parser.error("--origin-x and --origin-z must be supplied together")
    with np.load(args.layers, allow_pickle=False) as archive:
        layers = {key: archive[key] for key in archive.files}
    result = analyze_buildability(
        layers,
        origin_x=args.origin_x,
        origin_z=args.origin_z,
        max_per_type=args.max_per_type,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    counts: dict[str, int] = {}
    for feature in result["features"]:
        kind = feature["properties"]["site_type"]
        counts[kind] = counts.get(kind, 0) + 1
    print(json.dumps({
        "output": str(args.output),
        "candidate_count": len(result["features"]),
        "counts_by_type": counts,
        "world_origin": result["metadata"]["world_origin"],
        "status": result["metadata"]["status"],
        "search_diagnostics": result["metadata"]["candidate_search_diagnostics"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
