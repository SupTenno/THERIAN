# World-generation input provenance contract

## Problem
The spatial-annotation consumer previously validated raster dimensions and dtypes but did not prove that the NPZ layers were generated from the same heightmap and atlas currently supplied to the consumer. A stale NPZ could therefore pass structural validation and produce annotations on a different world revision.

## Change
The natural-layer NPZ now embeds SHA-256 digests for its source heightmap, continent outline and atlas. The spatial-annotation stage checks the embedded heightmap and atlas digests against the exact files it is about to consume before running raster calculations. Hashes are stored as scalar Unicode arrays, so the archive remains readable with `allow_pickle=False`.

## Compatibility
Existing NPZ archives without provenance metadata are rejected with an actionable message; regenerate natural layers before running spatial annotations. The outline digest is retained in the archive for auditability even though the spatial consumer does not directly receive the outline file.

## Verification
Four tests cover matching inputs, missing provenance, changed heightmap and changed atlas. File hashing is streamed in fixed-size chunks to avoid loading source files into memory.
