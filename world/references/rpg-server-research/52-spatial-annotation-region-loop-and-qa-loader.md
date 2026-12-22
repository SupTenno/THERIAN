# Spatial annotation region loop and QA loader audit

## Defects
The spatial annotation generator iterated `regions` while never assigning that variable. It would raise `NameError` after route processing when it reached dungeon/exploration candidate generation.
The CI spatial QA validator loaded NPZ with NumPy's default pickle setting and silently coerced the land mask using `astype(bool)`. That could accept malformed layer data instead of reporting a failed precondition.

## Changes
- Added `ordered_region_features()`, which materializes region features using the shared `REGION_IDS` order; the generator now defines the collection before the candidate loop.
- Added a regression test with deliberately reversed input mapping to ensure the stable region order is restored.
- The CI validator now opens NPZ with `allow_pickle=False`, checks required arrays, exact 1200x1200 shape, boolean land dtype, integer region ID dtype and the allowed region code range. It no longer coerces land values.

## Verification
The generator, test module and CI validator were reread after the changes. The test module contains 32 test methods. The full worldgen unittest suite, real spatial annotation pipeline and GitHub Actions result have not yet been confirmed.
