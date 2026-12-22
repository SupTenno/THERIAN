# World-generation input provenance contract

## Problem
The spatial-annotation consumer previously validated raster dimensions and dtypes but did not prove that the NPZ layers were generated from the same heightmap and atlas currently supplied to the consumer. A stale NPZ could therefore pass structural validation and produce annotations on a different world revision.

## Change
The natural-layer NPZ now embeds SHA-256 digests for its source heightmap, continent outline and atlas. Both stages read each source file into a byte snapshot, hash that snapshot, and parse those same bytes. The spatial-annotation stage checks the embedded heightmap and atlas digests against the snapshots it will consume before running raster calculations. This avoids a time-of-check/time-of-use gap where a source file changes after hashing but before parsing. Hashes are stored as scalar Unicode arrays, so the archive remains readable with `allow_pickle=False`.

## Compatibility
Existing NPZ archives without provenance metadata are rejected with an actionable message; regenerate natural layers before running spatial annotations. The outline digest is retained in the archive for auditability even though the spatial consumer does not directly receive the outline file.

## Verification
Four tests cover matching inputs, missing provenance, changed heightmap and changed atlas. The heightmap and GeoJSON inputs are small enough to snapshot in memory; hashes are computed over the exact bytes parsed by each stage.
