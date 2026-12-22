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
  self.assertTrue(all(p["road_connection"] for p in a["placements"]))
 def test_rejects_steep_terrain(self):
  s=self.site()
  for p in s["terrain_samples"]: p["slope"]=0.9
  result=planner.plan(s)
  self.assertEqual(result["placements"],[])
  self.assertGreater(len(result["rejected_candidates"]),0)
 def test_rejects_distant_terrain_samples(self):
  s=self.site()
  s["terrain_samples"]=[{"x":1000,"z":1000,"height":70,"slope":0.02,"water_distance":12}]
  result=planner.plan(s)
  self.assertEqual(result["placements"],[])
  self.assertTrue(all(r["reason"]=="terrain_sample_too_far" for r in result["rejected_candidates"]))
 def test_rejects_non_finite_terrain(self):
  s=self.site(); s["terrain_samples"][0]["height"]=float("nan")
  with self.assertRaisesRegex(ValueError,"invalid height"):
   planner.plan(s)
 def test_rejects_duplicate_samples(self):
  s=self.site(); s["terrain_samples"].append(dict(s["terrain_samples"][0]))
  with self.assertRaisesRegex(ValueError,"duplicate terrain sample"):
   planner.plan(s)
 def test_rejects_empty_samples(self):
  s=self.site(); s["terrain_samples"]=[]
  with self.assertRaisesRegex(ValueError,"non-empty list"):
   planner.plan(s)
 def test_watermill_exception_is_narrow(self):
  self.assertEqual(planner.FOOTPRINTS["watermill_riverside_a"],(13,15))
 def test_cli_writes_json(self):
  with tempfile.TemporaryDirectory() as d:
   src=Path(d)/"in.json"; dst=Path(d)/"out.json"
   src.write_text(json.dumps({"sites":[self.site()]}))
   subprocess.run([sys.executable,str(ROOT/"tools/worldgen/structures/plan_settlement.py"),
    "--input",str(src),"--output",str(dst)],check=True)
   self.assertEqual(json.loads(dst.read_text())["plans"][0]["qa"]["placed"],7)

if __name__=="__main__": unittest.main()
