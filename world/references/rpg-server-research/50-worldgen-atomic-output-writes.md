# Atomic output writes for world generation

## Scope
The natural-layer producer writes an NPZ, three PNG previews, derived river GeoJSON and QA JSON. The spatial-annotation producer writes GeoJSON. Direct writes could truncate an existing artifact if serialization is interrupted.

## Change
tools/worldgen/atomic_output.py writes a temporary file beside the destination, flushes and fsyncs it, then uses os.replace. Both producers use it. NumPy writes to an open binary stream (avoiding automatic .npz suffix behavior); Pillow receives an explicit PNG format.

## Guarantee and limitation
Replacement is atomic per file on the same filesystem. The collection is not a multi-file transaction: interruption between replacements can still leave artifacts from different runs. The QA report is written last, but this is not a generation manifest or transaction.

## Verification
Three regression tests cover successful replacement, writer failure, and os.replace failure. Failure tests verify the prior destination remains intact and no temporary file remains. Full 1200x1200 generation is not covered.
