# Atomic output writes for world generation

## Scope
The natural-layer producer writes an NPZ, three PNG previews, derived river GeoJSON and QA JSON. The spatial-annotation producer writes GeoJSON. Direct writes could truncate an existing artifact if serialization is interrupted.

## Change
tools/worldgen/atomic_output.py writes a temporary file beside the destination, preserves the existing destination's permission bits (new files use 0644), flushes and fsyncs it, then uses os.replace. Both producers use it. NumPy writes to an open binary stream (avoiding automatic .npz suffix behavior); Pillow receives an explicit PNG format.

## Guarantee and limitation
Replacement is atomic per file on the same filesystem. The collection is not a multi-file transaction: interruption between replacements can still leave artifacts from different runs. The QA report is written last, but this is not a generation manifest or transaction.

## Verification
Four regression tests cover successful replacement, writer failure, os.replace failure, and preservation of existing file permissions. Failure tests verify the prior destination remains intact and no temporary file remains. Full 1200x1200 generation is not covered.


## Follow-up defect found during consumer review

The first NPZ call used the name `stream` both for the river-centreline array and the atomic writer's file handle. Python's lambda parameter shadowed the outer array, so the archive could serialize the handle as `river_centerline`. The producer now delegates to `write_natural_layers_archive()`, whose stream parameter is named `output_stream`. A round-trip regression test loads the generated NPZ with `allow_pickle=False` and checks that `river_centerline` remains a boolean ndarray.
