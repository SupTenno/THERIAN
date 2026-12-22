from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from export_terrain_bundle import (
    CELL, FLAG_LAND, FLAG_LAKE, FLAG_RIVER, FLAG_TREE, FLAG_WATER,
    HEADER, build_cells, choose_spawn, export_bundle,
    validate_lake_surface_levels, validate_river_mask_support,
)


def sample_layers(size=32):
    y, x = np.indices((size, size))
    land = np.ones((size, size), dtype=bool)
    land[0, :] = False
    land[-1, :] = False
    land[:, 0] = False
    land[:, -1] = False
    height = (18.0 + x * 0.15 + y * 0.1).astype(np.float32)
    filled = height.copy()
    centerline = np.zeros_like(land)
    centerline[16, 4:28] = True
    river = np.zeros_like(land)
    river[15:18, 4:28] = True
    lake = np.zeros_like(land)
    lake[8:11, 8:11] = True
    filled[lake] = float(np.max(height[lake]) + 3.5)
    accumulation = np.zeros((size, size), dtype=np.uint32)
    accumulation[centerline] = 5000
    tree = np.zeros_like(land)
    tree[20, 20] = True
    biome = np.ones((size, size), dtype=np.uint8)
    biome[~land] = 0
    species = np.zeros((size, size), dtype=np.uint8)
    species[tree] = 1

    # Keep the baseline fixture physically consistent: dry bank tops must not
    # sit below adjacent ocean, river or lake water surfaces.
    from scipy.ndimage import distance_transform_edt
    nearest = distance_transform_edt(
        ~centerline, return_distances=False, return_indices=True
    )
    river_water = np.rint(filled[nearest[0], nearest[1]]).astype(np.int32)
    water_levels = np.full(land.shape, np.iinfo(np.int32).min, dtype=np.int32)
    water_levels[~land] = 0
    water_levels[river] = river_water[river]
    water_levels[lake] = np.rint(filled[lake]).astype(np.int32)
    dry = land & ~river & ~lake
    bank_floor = np.full(land.shape, np.iinfo(np.int32).min, dtype=np.int32)
    for dry_slice, wet_slice in (
        ((slice(None, -1), slice(None)), (slice(1, None), slice(None))),
        ((slice(1, None), slice(None)), (slice(None, -1), slice(None))),
        ((slice(None), slice(None, -1)), (slice(None), slice(1, None))),
        ((slice(None), slice(1, None)), (slice(None), slice(None, -1))),
    ):
        pairs = dry[dry_slice] & (~land | river | lake)[wet_slice]
        target = bank_floor[dry_slice]
        target[pairs] = np.maximum(target[pairs], water_levels[wet_slice][pairs])
    has_water_neighbor = bank_floor != np.iinfo(np.int32).min
    height[has_water_neighbor] = np.maximum(
        height[has_water_neighbor], bank_floor[has_water_neighbor].astype(np.float32)
    )
    filled[dry] = np.maximum(filled[dry], height[dry])

    return {
        "land": land, "height": height, "filled_height": filled,
        "depression_depth": np.maximum(filled - height, 0.0).astype(np.float32),
        "river_mask": river, "lake_mask": lake, "river_centerline": centerline,
        "flow_accumulation": accumulation, "biome_code": biome,
        "tree_mask": tree, "tree_species": species,
    }


def sync_depression_depth(layers):
    layers["depression_depth"] = np.maximum(
        layers["filled_height"] - layers["height"], 0.0
    ).astype(np.float32)

class TerrainBundleTests(unittest.TestCase):
    def test_binary_cell_layout_is_eight_bytes(self):
        self.assertEqual(CELL.itemsize, 8)
        self.assertEqual(HEADER.size, 44)

    def test_river_lake_boundary_requires_shared_water_block(self):
        layers = sample_layers()
        lake_z, lake_x = 14, 10
        layers["lake_mask"][lake_z, lake_x] = True
        layers["height"][lake_z, lake_x] = layers["filled_height"][16, lake_x] - 3.5
        layers["filled_height"][lake_z, lake_x] = layers["filled_height"][16, lake_x]

        sync_depression_depth(layers)
        cells, masks = build_cells(layers)

        qa = masks["river_lake_transition_qa"]
        self.assertGreater(qa["river_lake_boundary_pairs"], 0)
        self.assertEqual(qa["river_lake_disconnected_pairs"], 0)
        self.assertTrue(qa["river_lake_water_columns_connected"])
        self.assertGreater(
            min(cells["water"][15, lake_x], cells["water"][lake_z, lake_x])
            - max(cells["ground"][15, lake_x], cells["ground"][lake_z, lake_x]),
            0,
        )

    def test_river_lake_boundary_rejects_waterfall_without_shared_water_block(self):
        layers = sample_layers()
        lake_z, lake_x = 14, 10
        layers["lake_mask"][lake_z, lake_x] = True
        layers["height"][lake_z, lake_x] = 13.5
        layers["filled_height"][lake_z, lake_x] = 17.0

        with self.assertRaisesRegex(ValueError, "no shared water block"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_river_lake_transition_qa_allows_unconnected_features(self):
        layers = sample_layers()
        sync_depression_depth(layers)
        _, masks = build_cells(layers)
        qa = masks["river_lake_transition_qa"]
        self.assertEqual(qa["river_lake_boundary_pairs"], 0)
        self.assertTrue(qa["river_lake_water_columns_connected"])

    def test_river_mask_cells_must_be_near_centerline(self):
        layers = sample_layers()
        layers["river_mask"][5, 5] = True

        with self.assertRaisesRegex(ValueError, "more than two blocks"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_river_mask_support_reports_channel_width(self):
        layers = sample_layers()
        sync_depression_depth(layers)
        _, masks = build_cells(layers)

        qa = masks["river_mask_support_qa"]
        self.assertTrue(qa["river_mask_supported_by_centerline"])
        self.assertEqual(qa["river_mask_unsupported_cells"], 0)
        self.assertLessEqual(qa["river_mask_max_centerline_distance"], 2.0)

    def test_connected_lake_component_requires_one_water_surface_level(self):
        layers = sample_layers()
        layers["filled_height"][9, 9] += 1.0

        with self.assertRaisesRegex(ValueError, "multiple water surface levels"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_separate_lakes_may_have_different_water_surface_levels(self):
        lake = np.zeros((8, 8), dtype=bool)
        lake[1:3, 1:3] = True
        lake[5:7, 5:7] = True
        water = np.zeros((8, 8), dtype=np.int32)
        water[1:3, 1:3] = 12
        water[5:7, 5:7] = 18

        qa = validate_lake_surface_levels(lake, water)

        self.assertTrue(qa["lake_surfaces_level"])
        self.assertEqual(qa["lake_surface_components"], 2)
        self.assertEqual(qa["lake_surface_nonflat_components"], 0)
        self.assertEqual(qa["lake_surface_max_internal_step"], 0)

    def test_depression_depth_is_required(self):
        layers = sample_layers()
        del layers["depression_depth"]

        with self.assertRaisesRegex(ValueError, "Missing natural-layer array: depression_depth"):
            build_cells(layers)

    def test_depression_depth_must_match_filled_minus_terrain(self):
        layers = sample_layers()
        layers["depression_depth"][9, 9] += 1.0

        with self.assertRaisesRegex(ValueError, "does not match filled_height"):
            build_cells(layers)

    def test_depression_depth_must_not_be_negative(self):
        layers = sample_layers()
        layers["depression_depth"][9, 9] = -0.5

        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            build_cells(layers)

    def test_dry_land_shoreline_must_be_above_ocean_water(self):
        layers = sample_layers()
        layers["height"][1, 1] = -1.0
        layers["filled_height"][1, 1] = -1.0

        with self.assertRaisesRegex(ValueError, "shoreline is below"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_dry_land_shoreline_must_be_above_river_water(self):
        layers = sample_layers()
        layers["height"][14, 10] = 18.0
        layers["filled_height"][14, 10] = 18.0
        layers["filled_height"][16, 10] = 22.0

        with self.assertRaisesRegex(ValueError, "shoreline is below"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_dry_land_shoreline_must_be_above_lake_water(self):
        layers = sample_layers()
        layers["height"][7, 9] = 18.0
        layers["filled_height"][7, 9] = 18.0
        layers["filled_height"][8:11, 8:11] = 23.0

        with self.assertRaisesRegex(ValueError, "shoreline is below"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_dry_land_shoreline_accepts_bank_at_water_surface(self):
        layers = sample_layers()
        layers["height"][1, 1] = 0.0
        layers["filled_height"][1, 1] = 0.0
        sync_depression_depth(layers)
        cells, masks = build_cells(layers)

        qa = masks["shoreline_qa"]
        self.assertTrue(qa["shoreline_dry_land_above_water"])
        self.assertEqual(qa["shoreline_ocean_submerged_banks"], 0)
        self.assertGreater(qa["shoreline_ocean_boundary_pairs"], 0)

    def test_river_water_surface_follows_nearest_centerline_profile(self):
        layers = sample_layers()
        sync_depression_depth(layers)
        cells, _ = build_cells(layers)
        expected_water = np.rint(layers["filled_height"][16, 4:28]).astype(np.int16)
        expected_bed = np.floor(layers["filled_height"][16, 4:28] - 2.0).astype(np.int16)

        np.testing.assert_array_equal(
            cells["water"][15:18, 4:28],
            np.broadcast_to(expected_water, (3, 24)),
        )
        np.testing.assert_array_equal(
            cells["ground"][15:18, 4:28],
            np.broadcast_to(expected_bed, (3, 24)),
        )

    def test_major_river_channel_uses_three_block_carved_bed(self):
        layers = sample_layers()
        layers["flow_accumulation"][layers["river_centerline"]] = 18000
        sync_depression_depth(layers)
        cells, _ = build_cells(layers)
        expected_bed = np.floor(layers["filled_height"][16, 4:28] - 3.0).astype(np.int16)

        np.testing.assert_array_equal(
            cells["ground"][15:18, 4:28],
            np.broadcast_to(expected_bed, (3, 24)),
        )
        self.assertTrue(np.all(
            cells["water"][15:18, 4:28] > cells["ground"][15:18, 4:28]
        ))

    def test_water_and_terrain_flags_are_consistent(self):
        cells, _ = build_cells(sample_layers())
        self.assertTrue(np.all((cells["flags"][:, 0] & FLAG_WATER) != 0))
        self.assertTrue(np.all((cells["flags"][1:-1, 1:-1] & FLAG_LAND) != 0))
        self.assertTrue(np.all((cells["flags"][15:18, 4:28] & FLAG_RIVER) != 0))
        self.assertTrue(np.all((cells["flags"][8:11, 8:11] & FLAG_LAKE) != 0))
        self.assertTrue((cells["flags"][20, 20] & FLAG_TREE) != 0)
        self.assertTrue(np.all(cells["ground"][15:18, 4:28] < cells["water"][15:18, 4:28]))
        self.assertTrue(np.all(cells["ground"][8:11, 8:11] < cells["water"][8:11, 8:11]))

    def test_spawn_is_dry_flat_and_reproducible(self):
        layers = sample_layers()
        x1, z1, slope1, distance1 = choose_spawn(
            layers["height"], layers["land"], layers["river_mask"],
            layers["lake_mask"], layers["tree_mask"],
        )
        x2, z2, _, _ = choose_spawn(
            layers["height"], layers["land"], layers["river_mask"],
            layers["lake_mask"], layers["tree_mask"],
        )
        self.assertEqual((x1, z1), (x2, z2))
        self.assertTrue(layers["land"][z1, x1])
        self.assertFalse(layers["river_mask"][z1, x1])
        self.assertFalse(layers["lake_mask"][z1, x1])
        self.assertFalse(layers["tree_mask"][z1, x1])
        self.assertLessEqual(slope1, 0.12)
        self.assertGreaterEqual(distance1, 8.0)

    def test_export_bundle_rejects_missing_lake_sample(self):
        layers = sample_layers()
        layers["lake_mask"][:] = False
        with self.assertRaisesRegex(ValueError, "at least one lake"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_water_outside_land_masks(self):
        layers = sample_layers()
        layers["river_mask"][0, 3] = True
        with self.assertRaisesRegex(ValueError, "contained by land"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_non_binary_land_mask(self):
        layers = sample_layers()
        layers["land"] = layers["land"].astype(np.uint8)
        layers["land"][10, 10] = 2
        with self.assertRaisesRegex(ValueError, "land mask.*binary"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_non_binary_river_mask(self):
        layers = sample_layers()
        layers["river_mask"] = layers["river_mask"].astype(np.uint8)
        layers["river_mask"][12, 12] = 2
        with self.assertRaisesRegex(ValueError, "river_mask.*binary"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_non_binary_lake_mask(self):
        layers = sample_layers()
        layers["lake_mask"] = layers["lake_mask"].astype(np.uint8)
        layers["lake_mask"][12, 12] = 2
        with self.assertRaisesRegex(ValueError, "lake_mask.*binary"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_non_binary_tree_mask(self):
        layers = sample_layers()
        layers["tree_mask"] = layers["tree_mask"].astype(np.uint8)
        layers["tree_mask"][12, 12] = 2
        with self.assertRaisesRegex(ValueError, "tree_mask.*binary"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_non_binary_river_centerline(self):
        layers = sample_layers()
        layers["river_centerline"] = layers["river_centerline"].astype(np.uint8)
        layers["river_centerline"][12, 12] = 2
        with self.assertRaisesRegex(ValueError, "river_centerline.*binary"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_river_centerline_outside_land(self):
        layers = sample_layers()
        layers["river_centerline"][0, 3] = True
        layers["flow_accumulation"][0, 3] = 100
        with self.assertRaisesRegex(ValueError, "River centreline.*contained by land"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_river_centerline_outside_river_mask(self):
        layers = sample_layers()
        layers["river_centerline"][10, 10] = True
        layers["flow_accumulation"][10, 10] = 100
        with self.assertRaisesRegex(ValueError, "River centreline.*river mask"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_tree_without_species(self):
        layers = sample_layers()
        layers["tree_species"][20, 20] = 0
        with self.assertRaisesRegex(ValueError, "tree candidate.*species"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_species_outside_tree_candidates(self):
        layers = sample_layers()
        layers["tree_species"][21, 21] = 2
        with self.assertRaisesRegex(ValueError, "zero outside tree candidates"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_biome_code_before_uint8_wraparound(self):
        layers = sample_layers()
        layers["biome_code"] = layers["biome_code"].astype(np.uint16)
        layers["biome_code"][10, 10] = 256
        with self.assertRaisesRegex(ValueError, "Unknown biome code"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_tree_species_before_uint8_wraparound(self):
        layers = sample_layers()
        layers["tree_species"] = layers["tree_species"].astype(np.uint16)
        layers["tree_species"][20, 20] = 256
        with self.assertRaisesRegex(ValueError, "Unknown tree species"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_negative_flow_accumulation(self):
        layers = sample_layers()
        layers["flow_accumulation"] = layers["flow_accumulation"].astype(np.int64)
        layers["flow_accumulation"][16, 10] = -1
        with self.assertRaisesRegex(ValueError, "Flow accumulation.*uint32"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_flow_accumulation_above_uint32(self):
        layers = sample_layers()
        layers["flow_accumulation"] = layers["flow_accumulation"].astype(np.uint64)
        layers["flow_accumulation"][16, 10] = np.iinfo(np.uint32).max + 1
        with self.assertRaisesRegex(ValueError, "Flow accumulation.*uint32"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_world_height_range_incompatible_with_loader(self):
        layers = sample_layers()
        with self.assertRaisesRegex(ValueError, "Invalid world vertical range"):
            sync_depression_depth(layers)
            build_cells(layers, sea_level=0, min_y=-600, max_y=500)

    def test_export_bundle_rejects_vertical_range_too_short_for_bedrock_and_water(self):
        layers = sample_layers()
        with self.assertRaisesRegex(ValueError, "at least eight blocks"):
            sync_depression_depth(layers)
            build_cells(layers, sea_level=-62, min_y=-64, max_y=-57)

    def test_export_bundle_rejects_ground_inside_bedrock_foundation_band(self):
        layers = sample_layers()
        layers["height"][0, 1] = -63.0
        layers["filled_height"][0, 1] = -63.0
        with self.assertRaisesRegex(ValueError, "five-block bedrock foundation"):
            sync_depression_depth(layers)
            build_cells(layers, sea_level=0, min_y=-64, max_y=320)

    def test_export_bundle_rejects_world_height_outside_int32(self):
        layers = sample_layers()
        with self.assertRaisesRegex(ValueError, "signed int32"):
            sync_depression_depth(layers)
            build_cells(layers, sea_level=2**31, min_y=-64, max_y=320)

    def test_export_bundle_rejects_origin_outside_signed_int32(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "signed int32 bundle range"):
                export_bundle(layers_path, Path(temp) / "terrain.bundle", origin_x=2**31)
            with self.assertRaisesRegex(ValueError, "signed int32 bundle range"):
                export_bundle(layers_path, Path(temp) / "terrain.bundle", origin_z=-(2**31) - 1)

    def test_export_bundle_rejects_raster_end_coordinate_overflow(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "signed int32 bundle range"):
                export_bundle(layers_path, Path(temp) / "terrain.bundle", origin_x=2**31 - 16)

    def test_export_bundle_rejects_biome_code_below_zero(self):
        layers = sample_layers()
        layers["biome_code"] = layers["biome_code"].astype(np.int16)
        layers["biome_code"][10, 10] = -1
        with self.assertRaisesRegex(ValueError, "Unknown biome code"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_ocean_biome_on_land(self):
        layers = sample_layers()
        layers["biome_code"][10, 10] = 0
        with self.assertRaisesRegex(ValueError, "non-ocean on land"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_land_biome_in_ocean(self):
        layers = sample_layers()
        layers["biome_code"][0, 10] = 1
        with self.assertRaisesRegex(ValueError, "ocean on ocean cells"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_unrepresentable_terrain_elevation(self):
        layers = sample_layers()
        layers["height"] = layers["height"].astype(np.float64)
        layers["height"][10, 10] = 1_000_000_000_000.0
        with self.assertRaisesRegex(ValueError, "Terrain elevations.*int16"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_lake_below_minimum_depression_depth(self):
        layers = sample_layers()
        layers["filled_height"][layers["lake_mask"]] = layers["height"][layers["lake_mask"]] + 2.49
        with self.assertRaisesRegex(ValueError, "2.5-block minimum depression depth"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_filled_elevation_below_original_terrain(self):
        layers = sample_layers()
        layers["filled_height"][10, 10] = layers["height"][10, 10] - 0.5
        with self.assertRaisesRegex(ValueError, "cannot be below terrain height"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_unrepresentable_filled_elevation(self):
        layers = sample_layers()
        layers["filled_height"] = layers["filled_height"].astype(np.float64)
        layers["filled_height"][16, 10] = -32768.0
        with self.assertRaisesRegex(ValueError, "Terrain elevations.*int16"):
            sync_depression_depth(layers)
            build_cells(layers)

    def test_export_bundle_rejects_raster_larger_than_java_loader_limit(self):
        oversized_land = np.broadcast_to(np.array(False), (4001, 4000))
        with self.assertRaisesRegex(ValueError, "exceeds the 16000000-cell"):
            build_cells({"land": oversized_land})

    def test_export_bundle_rejects_spawn_without_two_block_clearance(self):
        layers = sample_layers()
        layers["height"] = np.full(layers["land"].shape, 318.0, dtype=np.float32)
        layers["filled_height"] = layers["height"].copy()
        layers["height"][layers["lake_mask"]] = 315.0
        layers["filled_height"][layers["lake_mask"]] = 317.5
        layers["tree_mask"] = np.zeros_like(layers["land"])
        layers["tree_species"] = np.zeros_like(layers["land"], dtype=np.uint8)
        sync_depression_depth(layers)
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "Spawn candidate.*two blocks"):
                export_bundle(layers_path, output_path, sea_level=0, min_y=-64, max_y=320)
            self.assertFalse(output_path.exists())

    def test_export_bundle_rejects_missing_runtime_tree_candidate(self):
        layers = sample_layers()
        layers["tree_mask"] = np.zeros_like(layers["land"])
        layers["tree_species"] = np.zeros_like(layers["land"], dtype=np.uint8)
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "requires at least one runtime-safe tree"):
                export_bundle(layers_path, output_path)
            self.assertFalse(output_path.exists())

    def test_export_bundle_reports_depression_depth_qa(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)

            metadata = export_bundle(layers_path, output_path)

        self.assertTrue(metadata["depression_depth_consistent"])
        self.assertGreater(metadata["depression_depth_cells"], 0)
        self.assertGreater(metadata["depression_depth_max_blocks"], 0.0)

    def test_export_bundle_reports_runtime_safe_tree_candidate_count(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)
            metadata = export_bundle(layers_path, output_path)
            self.assertEqual(metadata["tree_candidates"], 1)
            self.assertEqual(metadata["runtime_safe_tree_candidates"], 1)
            self.assertTrue(output_path.is_file())
            checksum_path = output_path.with_suffix(output_path.suffix + ".sha256")
            self.assertTrue(checksum_path.is_file())
            digest, filename = checksum_path.read_text(encoding="ascii").strip().split("  ", 1)
            self.assertEqual(metadata["sha256"], digest)
            self.assertEqual(output_path.name, filename)
            self.assertEqual(hashlib.sha256(output_path.read_bytes()).hexdigest(), digest)

    def test_export_bundle_rejects_tree_candidates_outside_world_chunk_bounds(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "No tree candidate fits Paper chunk-local"):
                export_bundle(layers_path, output_path, origin_x=10, origin_z=10)
            self.assertFalse(output_path.exists())

    def test_export_bundle_uses_floor_mod_for_negative_tree_coordinates(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "No tree candidate fits Paper chunk-local"):
                export_bundle(layers_path, output_path, origin_x=-6, origin_z=-6)
            self.assertFalse(output_path.exists())

    def test_export_bundle_rejects_tree_candidates_too_close_to_world_ceiling(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            layers_path = Path(temp) / "layers.npz"
            output_path = Path(temp) / "terrain.bundle"
            np.savez_compressed(layers_path, **layers)
            with self.assertRaisesRegex(ValueError, "No tree candidate fits Paper chunk-local"):
                export_bundle(layers_path, output_path, max_y=94)
            self.assertFalse(output_path.exists())


    def test_export_bundle_rejects_symlink_output_path(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            layers_path = root / "layers.npz"
            output_path = root / "terrain.bundle"
            protected = root / "protected.bin"
            np.savez_compressed(layers_path, **layers)
            protected.write_bytes(b"do not overwrite")
            self.create_symlink_or_skip(output_path, protected)

            with self.assertRaisesRegex(ValueError, "symbolic link"):
                export_bundle(layers_path, output_path)

            self.assertEqual(b"do not overwrite", protected.read_bytes())
            self.assertTrue(output_path.is_symlink())

    def test_export_bundle_rejects_symlink_checksum_path(self):
        layers = sample_layers()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            layers_path = root / "layers.npz"
            output_path = root / "terrain.bundle"
            protected = root / "protected.bin"
            checksum_path = output_path.with_suffix(output_path.suffix + ".sha256")
            np.savez_compressed(layers_path, **layers)
            protected.write_bytes(b"do not overwrite")
            self.create_symlink_or_skip(checksum_path, protected)

            with self.assertRaisesRegex(ValueError, "sidecar outputs"):
                export_bundle(layers_path, output_path)

            self.assertFalse(output_path.exists())
            self.assertEqual(b"do not overwrite", protected.read_bytes())
            self.assertTrue(checksum_path.is_symlink())


    def create_symlink_or_skip(self, link, target):
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exception:
            self.skipTest(f"Symbolic links are unavailable: {exception}")


if __name__ == "__main__":
    unittest.main()
