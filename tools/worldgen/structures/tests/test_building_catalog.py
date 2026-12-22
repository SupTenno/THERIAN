import unittest

from tools.worldgen.structures.building_catalog import ARCHETYPES, DIMENSIONS, FOOTPRINTS
from tools.worldgen.structures.build_library import SPECS, make_build


class BuildingCatalogTest(unittest.TestCase):
    def test_all_archetypes_reference_known_buildings(self):
        self.assertEqual(set(ARCHETYPES), {"hamlet", "village", "town", "fort"})
        for building_ids in ARCHETYPES.values():
            self.assertTrue(building_ids)
            self.assertTrue(set(building_ids).issubset(FOOTPRINTS))

    def test_footprints_are_positive_block_dimensions(self):
        self.assertTrue(FOOTPRINTS)
        for building_id, footprint in FOOTPRINTS.items():
            with self.subTest(building_id=building_id):
                self.assertEqual(len(footprint), 2)
                self.assertTrue(all(type(value) is int and value > 0 for value in footprint))

    def test_schematic_generator_uses_catalog_dimensions(self):
        for spec in SPECS:
            with self.subTest(building_id=spec[0]):
                generated = make_build(spec)
                self.assertEqual(
                    (generated.width, generated.height, generated.length),
                    DIMENSIONS[generated.name],
                )

    def test_canonical_and_legacy_plan_schemas_are_distinguishable(self):
        from tools.worldgen.settlements.planner import plan_settlement as canonical_plan
        from tools.worldgen.settlements.site_evaluator import TerrainCell
        from tools.worldgen.structures.plan_settlement import plan as legacy_plan

        terrain = {
            (x, z): TerrainCell(x, z, 70, "code:1", buildable=True)
            for x in range(-80, 81)
            for z in range(-80, 81)
        }
        canonical = canonical_plan({
            "id": "catalog_schema_test",
            "type": "hamlet",
            "center": {"x": 0, "z": 0},
            "seed": 7,
            "building_count": 1,
            "radius": 40,
        }, terrain)
        samples = [
            {"x": x, "z": z, "height": 70, "slope": 0.0, "water_distance": 20}
            for x in range(-80, 81, 4)
            for z in range(-80, 81, 4)
        ]
        legacy = legacy_plan({
            "id": "catalog_schema_test",
            "type": "hamlet",
            "center": {"x": 0, "z": 0},
            "seed": 7,
            "building_count": 1,
            "radius": 40,
            "terrain_samples": samples,
        })
        self.assertEqual(canonical["schema_id"], "therian:settlement-plan")
        self.assertEqual(canonical["schema_version"], 2)
        self.assertEqual(legacy["schema_id"], "therian:settlement-plan.sampled-legacy")
        self.assertEqual(legacy["schema_version"], 1)


if __name__ == "__main__":
    unittest.main()
