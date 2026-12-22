import json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"tools"/"worldgen"/"structures"))
import plan_settlement as planner

class SettlementPlannerTests(unittest.TestCase):
 def site(self):
  return {"id":"test_village","type":"village","center":{"x":0,"z":0},"seed":17,
   "building_count":7,"radius":48,"max_slope":0.12,"min_water_clearance":5,
   "terrain_samples":[{"x":x,"z":z,"height":70,"slope":0.02,"water_distance":12,"biome":"plains"}
    for x in range(-80,81,8) for z in range(-80,81,8)]}
 def test_deterministic_and_non_overlapping(self):
  a=planner.plan(self.site()); b=planner.plan(self.site())
  self.assertEqual(a,b); self.assertEqual(a["qa"]["placed"],7)
  self.assertTrue(a["qa"]["all_non_overlapping"])
  self.assertTrue(a["qa"]["roads_avoid_other_buildings"])
  self.assertTrue(a["qa"]["roads_avoid_own_buildings"])
  self.assertTrue(a["qa"]["roads_avoid_unbuildable_terrain"])
  self.assertTrue(all(p["road_connection"] for p in a["placements"]))
  for placement in a["placements"]:
   self.assertEqual(placement["paste_origin"]["x"],placement["x"]-placement["width"]//2)
   self.assertEqual(placement["paste_origin"]["z"],placement["z"]-placement["length"]//2)
   self.assertEqual(placement["paste_origin"]["y"],placement["y"])
 def test_rejects_invalid_site_schema(self):
  invalid=[]
  s=self.site(); s["terrain_samples"]=[]; invalid.append(s)
  s=self.site(); s["type"]="unknown"; invalid.append(s)
  s=self.site(); s["type"]=[]; invalid.append(s)
  s=self.site(); s["terrain_samples"][0]["slope"]=-1; invalid.append(s)
  s=self.site(); s["building_count"]=0; invalid.append(s)
  s=self.site(); s["center"]["x"]=float("nan"); invalid.append(s)
  for site in invalid:
   with self.subTest(site=site):
    with self.assertRaises(ValueError): planner.plan(site)

 def test_rejects_steep_terrain(self):
  s=self.site()
  for p in s["terrain_samples"]: p["slope"]=0.9
  result=planner.plan(s)
  self.assertEqual(result["placements"],[])
  self.assertGreater(len(result["rejected_candidates"]),0)
 def test_watermill_requires_nearby_water(self):
  s=self.site(); s["building_count"]=len(planner.ARCHETYPES["village"])
  for sample in s["terrain_samples"]: sample["water_distance"]=100
  result=planner.plan(s)
  self.assertNotIn("watermill_riverside_a",[p["building_id"] for p in result["placements"]])
  self.assertIn("water_source_too_far",[p["reason"] for p in result["rejected_candidates"]])

 def test_roads_reject_steep_and_flooded_samples(self):
  building={"x":30,"z":0,"width":9,"length":11}
  samples=[{"x":x,"z":z,"height":70,"slope":0.9,"water_distance":0}
           for x in range(-80,81,8) for z in range(-80,81,8)]
  self.assertEqual(planner.route_to_square(building,0,0,9,set(),samples,0.18,2),[])
 def test_cli_writes_json(self):
  with tempfile.TemporaryDirectory() as d:
   src=Path(d)/"in.json"; dst=Path(d)/"out.json"
   src.write_text(json.dumps({"sites":[self.site()]}))
   subprocess.run([sys.executable,str(ROOT/"tools/worldgen/structures/plan_settlement.py"),
    "--input",str(src),"--output",str(dst)],check=True)
   self.assertEqual(json.loads(dst.read_text())["plans"][0]["qa"]["placed"],7)

if __name__=="__main__": unittest.main()
