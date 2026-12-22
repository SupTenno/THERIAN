import gzip, hashlib, json, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"tools"/"worldgen"/"structures"))
import build_library as lib

def read_name(data,offset):
 n=struct.unpack_from(">H",data,offset)[0]; offset+=2
 return data[offset:offset+n].decode(),offset+n

def read_payload(data,offset,kind):
 if kind==1:return data[offset],offset+1
 if kind==2:return struct.unpack_from(">h",data,offset)[0],offset+2
 if kind==3:return struct.unpack_from(">i",data,offset)[0],offset+4
 if kind==7:
  n=struct.unpack_from(">i",data,offset)[0];offset+=4
  return data[offset:offset+n],offset+n
 if kind==8:return read_name(data,offset)
 if kind==9:
  child=data[offset];n=struct.unpack_from(">i",data,offset+1)[0];offset+=5;items=[]
  for _ in range(n): v,offset=read_payload(data,offset,child);items.append(v)
  return items,offset
 if kind==10:
  out={}
  while data[offset]:
   child=data[offset];offset+=1;name,offset=read_name(data,offset)
   value,offset=read_payload(data,offset,child);out[name]=value
  return out,offset+1
 if kind==11:
  n=struct.unpack_from(">i",data,offset)[0];offset+=4
  return struct.unpack_from(">"+"i"*n,data,offset),offset+n*4
 raise AssertionError(kind)

def decode(payload):
 raw=gzip.decompress(payload); assert raw[0]==10
 name,off=read_name(raw,1); root,off=read_payload(raw,off,10)
 assert off==len(raw)
 return name,root

def varints(raw):
 out=[];v=shift=0
 for b in raw:
  v|=(b&127)<<shift
  if b&128:shift+=7
  else:out.append(v);v=shift=0
 if shift:raise AssertionError("truncated VarInt")
 return out

class SchematicTests(unittest.TestCase):
 def test_all_original_structures_encode_as_sponge_v2(self):
  self.assertGreaterEqual(len(lib.SPECS),15)
  for spec in lib.SPECS:
   with self.subTest(name=spec[0]):
    b=lib.make_build(spec);name,root=decode(lib.encode(b))
    self.assertEqual(name,"Schematic");self.assertEqual(root["Version"],2)
    self.assertEqual(root["DataVersion"],4671)
    self.assertEqual((root["Width"],root["Length"],root["Height"]),(b.width,b.length,b.height))
    palette=root["Palette"];self.assertIn("minecraft:air",palette)
    self.assertEqual(root["PaletteMax"],len(palette))
    values=varints(root["BlockData"])
    self.assertEqual(len(values),b.width*b.length*b.height)
    self.assertTrue(all(0<=v<len(palette) for v in values))
    self.assertEqual(sum(v != palette["minecraft:air"] for v in values),
                     sum(block != lib.AIR for block in b.blocks.values()))
    self.assertGreater(len(set(values)),6)
    self.assertEqual(root["BlockEntities"],[]);self.assertEqual(root["Entities"],[])

 def test_roof_stair_block_ids_are_known_vanilla_ids(self):
  allowed={"minecraft:spruce_stairs","minecraft:oak_stairs","minecraft:dark_oak_stairs",
   "minecraft:stone_brick_stairs","minecraft:deepslate_tile_stairs",
   "minecraft:deepslate_brick_stairs","minecraft:brick_stairs"}
  for spec in lib.SPECS:
   for block in lib.make_build(spec).blocks.values():
    if block.endswith("_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]") or block.endswith("_stairs[facing=west,half=bottom,shape=straight,waterlogged=false]"):
     self.assertIn(block.split("[")[0],allowed)
 def test_two_storey_buildings_have_an_unbroken_internal_stair_connection(self):
  for spec in lib.SPECS:
   if spec[1] in {"townhouse","townhall"}:
    blocks=lib.make_build(spec).blocks
    expected=lib.stair("oak","south")
    for x,y,z in ((3,2,2),(3,3,3),(3,4,4)):
     self.assertEqual(blocks.get((x,y,z)),expected,
                      f"{spec[0]} staircase missing at {(x,y,z)}")
     self.assertEqual(blocks.get((x,y+1,z),lib.AIR),lib.AIR,
                      f"{spec[0]} staircase lacks lower headroom at {(x,y+1,z)}")
     self.assertEqual(blocks.get((x,y+2,z),lib.AIR),lib.AIR,
                      f"{spec[0]} staircase lacks upper headroom at {(x,y+2,z)}")
    # The original fixture at the old stair start must remain intact.
    expected_fixture=(lib.AIR if spec[1]=="townhouse"
                      else "minecraft:bookshelf")
    self.assertEqual(blocks.get((2,2,2),lib.AIR),expected_fixture,spec[0])

 def test_generated_manifest_sha256_matches_schematic_files(self):
  with tempfile.TemporaryDirectory() as directory:
   output=Path(directory)
   subprocess.run([sys.executable,str(ROOT/"tools"/"worldgen"/"structures"/"build_library.py"),
                   "--output",str(output)],check=True,capture_output=True,text=True)
   manifest=json.loads((output/"manifest.json").read_text(encoding="utf-8"))
   self.assertEqual(len(manifest["assets"]),len(lib.SPECS))
   for asset in manifest["assets"]:
    payload=(output/asset["file"]).read_bytes()
    self.assertEqual(asset["sha256"],hashlib.sha256(payload).hexdigest(),asset["id"])

 def test_catalog_matches_all_generated_assets(self):
  catalog=json.loads((ROOT/"world-generation"/"structures"/"catalog"/"buildings.json").read_text(encoding="utf-8"))
  entries={entry["id"]:entry for entry in catalog["entries"]}
  self.assertEqual(set(entries),{spec[0] for spec in lib.SPECS})
  for spec in lib.SPECS:
   build=lib.make_build(spec); entry=entries[build.name]
   self.assertEqual(entry["dimensions"],[build.width,build.height,build.length],build.name)
   self.assertEqual(entry["footprint"],[build.width,build.length],build.name)
   expected_floors=3 if spec[1] in {"watchtower","mage_tower"} else (2 if spec[1] in {"keep","townhouse","townhall"} else 1)
   self.assertEqual(entry["floors"],expected_floors,build.name)

 def test_vertical_ladders_are_continuous_and_wall_supported(self):
  for spec in lib.SPECS:
   if spec[1] in {"watchtower","mage_tower","keep"}:
    build=lib.make_build(spec)
    center_x=build.width//2
    ladder_z=build.length-3
    wall_top=2+(3 if spec[1] in {"watchtower","mage_tower"} else 2)*3
    for y in range(2,wall_top-1):
     self.assertEqual(build.blocks.get((center_x,y,ladder_z)),
      "minecraft:ladder[facing=north,waterlogged=false]",spec[0])
     self.assertEqual(build.blocks.get((center_x,y,ladder_z+1)),spec[4],spec[0])

 def test_workshop_blocks_face_clear_interaction_space(self):
  blacksmith=next(spec for spec in lib.SPECS if spec[1]=="blacksmith")
  build=lib.make_build(blacksmith)
  furnace=(2,2,build.length-3)
  self.assertEqual(build.blocks.get(furnace),
   "minecraft:blast_furnace[facing=north,lit=false]")
  self.assertEqual(build.blocks.get((furnace[0],1,furnace[2])),
   "minecraft:spruce_planks","blacksmith blast furnace is unsupported")
  self.assertEqual(build.blocks.get((furnace[0],furnace[1],furnace[2]-1),lib.AIR),
   lib.AIR,"blacksmith blast furnace front is obstructed")

  for spec in lib.SPECS:
   if spec[1]=="tavern":
    build=lib.make_build(spec)
    smoker=(build.width-3,2,2)
    self.assertEqual(build.blocks.get(smoker),
     "minecraft:smoker[facing=west,lit=false]",spec[0])
    self.assertEqual(build.blocks.get((smoker[0],1,smoker[2])),
     "minecraft:spruce_planks",f"{spec[0]} smoker is unsupported")
    self.assertEqual(build.blocks.get((smoker[0]-1,smoker[1],smoker[2]),lib.AIR),
     lib.AIR,f"{spec[0]} smoker front is obstructed")

  mill=next(spec for spec in lib.SPECS if spec[1]=="mill")
  build=lib.make_build(mill)
  grindstone=(build.width-3,2,2)
  self.assertEqual(build.blocks.get(grindstone),
   "minecraft:grindstone[face=floor,facing=west]")
  self.assertEqual(build.blocks.get((grindstone[0],1,grindstone[2])),
   "minecraft:spruce_planks","mill grindstone is unsupported")
  self.assertEqual(build.blocks.get((grindstone[0]-1,grindstone[1],grindstone[2]),lib.AIR),
   lib.AIR,"mill grindstone front is obstructed")

  for spec in lib.SPECS:
   if spec[1] in {"watchtower","mage_tower","keep"}:
    build=lib.make_build(spec)
    chest=(2,2,2)
    self.assertEqual(build.blocks.get(chest),
     "minecraft:chest[facing=east,type=single]",spec[0])
    self.assertEqual(build.blocks.get((chest[0],1,chest[2])),
     "minecraft:spruce_planks",f"{spec[0]} chest is unsupported")
    self.assertEqual(build.blocks.get((chest[0]+1,chest[1],chest[2]),lib.AIR),
     lib.AIR,f"{spec[0]} chest front is obstructed")

 def test_every_structure_retains_a_supported_storage_barrel(self):
  for spec in lib.SPECS:
   build=lib.make_build(spec)
   position=(2,2,3)
   self.assertEqual(build.blocks.get(position),
    "minecraft:barrel[facing=up,open=false]",spec[0])
   self.assertEqual(build.blocks.get((position[0],1,position[2])),
    "minecraft:spruce_planks",spec[0])

 def test_every_structure_retains_a_supported_interior_lantern(self):
  for spec in lib.SPECS:
   build=lib.make_build(spec)
   position=(build.width-3,2,3)
   self.assertEqual(build.blocks.get(position),
    "minecraft:lantern[hanging=false]",spec[0])
   self.assertEqual(build.blocks.get((position[0],1,position[2])),
    "minecraft:spruce_planks",spec[0])

 def test_chapel_candle_is_not_overwritten_by_default_lighting(self):
  spec=next(spec for spec in lib.SPECS if spec[1]=="chapel")
  build=lib.make_build(spec)
  position=(build.width//2-2,2,3)
  self.assertEqual(build.blocks[position],
   "minecraft:candle[candles=3,lit=true,waterlogged=false]")

 def test_all_structures_keep_the_full_entrance_corridor_clear(self):
  for spec in lib.SPECS:
   build=lib.make_build(spec)
   center_x=build.width//2
   self.assertEqual(build.blocks.get((center_x,2,1)),
    "minecraft:spruce_door[facing=north,half=lower,hinge=left,open=false,powered=false]",spec[0])
   self.assertEqual(build.blocks.get((center_x,3,1)),
    "minecraft:spruce_door[facing=north,half=upper,hinge=left,open=false,powered=false]",spec[0])
   for z in (0,2):
    for y in (2,3):
     self.assertEqual(build.blocks.get((center_x,y,z),lib.AIR),lib.AIR,
      f"{spec[0]} blocks the entrance corridor at {(center_x,y,z)}")

 def test_chapel_bell_is_supported_by_the_interior_floor(self):
  spec=next(spec for spec in lib.SPECS if spec[1]=="chapel")
  build=lib.make_build(spec)
  position=(build.width//2,2,build.length//2)
  self.assertEqual(build.blocks[position],
   "minecraft:bell[attachment=floor,facing=north,powered=false]")
  self.assertEqual(build.blocks[(position[0],position[1]-1,position[2])],
   "minecraft:spruce_planks")

 def test_towers_and_keep_have_continuous_ladder_shafts(self):
  expected={"watchtower":8,"mage_tower":8,"keep":5}
  for spec in lib.SPECS:
   if spec[1] in expected:
    build=lib.make_build(spec)
    ladders=[pos for pos,block in build.blocks.items() if block.startswith("minecraft:ladder[")]
    self.assertEqual(len(ladders),expected[spec[1]],spec[0])
    ladder_z=build.length-3
    self.assertTrue(build.blocks[(build.width//2,4,ladder_z)].startswith("minecraft:ladder["),spec[0])

 def test_manifest_dimensions_match_build_specs(self):
  for spec in lib.SPECS:
   b=lib.make_build(spec)
   self.assertGreaterEqual(b.height,7)
   self.assertGreaterEqual(len(b.blocks),b.width*b.length)

if __name__=="__main__":unittest.main()
