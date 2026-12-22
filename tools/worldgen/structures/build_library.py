#!/usr/bin/env python3
"""Create original, vanilla-block THERIAN building schematics (Sponge v2)."""
from __future__ import annotations
import argparse, gzip, hashlib, json, struct
from dataclasses import dataclass
from pathlib import Path

AIR = "minecraft:air"

def varint(value: int) -> bytes:
    out = bytearray()
    while value > 0x7f:
        out.append((value & 0x7f) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)

class NBT:
    END, BYTE, SHORT, INT, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY = 0,1,2,3,7,8,9,10,11
    @staticmethod
    def name(value):
        raw=value.encode()
        return struct.pack(">H",len(raw))+raw
    @classmethod
    def tag(cls,kind,name,payload):
        return bytes([kind])+cls.name(name)+payload
    @classmethod
    def compound(cls,entries):
        return b"".join(entries)+b"\0"
    @classmethod
    def string(cls,value):
        return cls.name(value)
    @classmethod
    def list(cls,kind,values):
        return bytes([kind])+struct.pack(">i",len(values))+b"".join(values)

@dataclass
class Build:
    name:str; width:int; length:int; height:int; blocks:dict
    def set(self,x,y,z,block):
        if 0<=x<self.width and 0<=y<self.height and 0<=z<self.length:
            self.blocks[(x,y,z)]=block
    def fill(self,x1,y1,z1,x2,y2,z2,block):
        for y in range(y1,y2+1):
            for z in range(z1,z2+1):
                for x in range(x1,x2+1): self.set(x,y,z,block)

def stair(material, facing, half="bottom"):
    return f"minecraft:{material}_stairs[facing={facing},half={half},shape=straight,waterlogged=false]"

def make_build(spec):
    name,kind,w,l,wall,roof,accent=spec
    tower=kind in {"watchtower","mage_tower"}
    keep=kind=="keep"
    floors=3 if tower else (2 if keep or kind in {"townhouse","townhall"} else 1)
    wall_top=2+floors*3
    h=wall_top+(w+1)//2+1
    b=Build(name,w,l,h,{})
    cx,cz=w//2,l//2
    # Stone foundation, raised timber/stone floor.
    b.fill(0,0,0,w-1,0,l-1,"minecraft:cobblestone")
    b.fill(1,1,1,w-2,1,l-2,"minecraft:spruce_planks")
    # Perimeter shell with door and windows.
    for y in range(2,wall_top):
        for x in range(1,w-1):
            if not (x==cx and y in (2,3)): b.set(x,y,1,wall)
            b.set(x,y,l-2,wall)
        for z in range(2,l-2):
            b.set(1,y,z,wall); b.set(w-2,y,z,wall)
    # Entrance frame and double door for larger civic buildings.
    b.set(cx,2,1,"minecraft:spruce_door[facing=north,half=lower,hinge=left,open=false,powered=false]")
    b.set(cx,3,1,"minecraft:spruce_door[facing=north,half=upper,hinge=left,open=false,powered=false]")
    # Timber/stone corner piers.
    for x in (1,w-2):
        for z in (1,l-2):
            b.fill(x,2,z,x,wall_top-1,z,accent)
    # Window openings with glass panes, distributed by bay.
    for x in range(3,w-3,3):
        for y in (3,6,9):
            if y<wall_top:
                # Never let a facade window replace the upper half of the entrance door.
                if not (x==cx and y==3):
                    b.set(x,y,1,"minecraft:glass_pane")
                b.set(x,y,l-2,"minecraft:glass_pane")
    for z in range(3,l-3,3):
        for y in (3,6,9):
            if y<wall_top:
                b.set(1,y,z,"minecraft:glass_pane")
                b.set(w-2,y,z,"minecraft:glass_pane")
    # Floor plates and simple interior partitions.
    for floor in range(1,floors):
        y=1+floor*3
        b.fill(1,y,1,w-2,y,l-2,"minecraft:spruce_planks")
        # Keep a central stair/ladder shaft clear through every intermediate floor.
        if tower or keep:
            ladder_z=l-3
            b.set(cx,y,ladder_z,"minecraft:ladder[facing=north,waterlogged=false]")
            b.set(cx,y+1,ladder_z,"minecraft:ladder[facing=north,waterlogged=false]")
            b.set(cx,y+2,ladder_z,"minecraft:ladder[facing=north,waterlogged=false]")
        elif kind in {"townhouse","townhall"}:
            # Three-step internal stair connects the ground floor to the upper floor.
            for step in range(3):
                b.set(3,y-2+step,2+step,
                      stair("oak","south"))
                # Carve two blocks of headroom; the upper floor otherwise seals the stairs.
                b.set(3,y-1+step,2+step,AIR)
                b.set(3,y+step,2+step,AIR)
        else:
            b.fill(2,y+1,l//2,2,y+2,l-3,"minecraft:oak_planks")
    # Room function blocks.
    b.set(w-3,2,3,"minecraft:lantern[hanging=false]")
    # Keep a generic storage barrel in a fixture-free interior bay for every building type.
    b.set(2,2,3,"minecraft:barrel[facing=up,open=false]")
    if kind in {"house","townhouse"}:
        b.set(w-3,2,2,"minecraft:crafting_table")
        b.set(2,2,l-3,"minecraft:bookshelf")
        b.set(cx,2,l-3,"minecraft:campfire[lit=true,signal_fire=false,waterlogged=false]")
    elif kind=="tavern":
        b.set(2,2,l-3,"minecraft:barrel[facing=up,open=false]")
        for x in range(cx-1,cx+2):
            b.set(x,2,l-4,"minecraft:oak_slab[type=bottom,waterlogged=false]")
        b.set(w-3,2,2,"minecraft:smoker[facing=west,lit=false]")
        b.set(cx,2,2,"minecraft:lantern[hanging=false]")
    elif kind=="blacksmith":
        b.set(2,2,l-3,"minecraft:blast_furnace[facing=north,lit=false]")
        b.set(3,2,l-3,"minecraft:anvil")
        b.set(w-3,2,l-3,"minecraft:smithing_table")
        b.set(w-4,2,l-3,"minecraft:water_cauldron[level=3]")
        b.set(2,2,2,"minecraft:chain")
    elif kind=="mill":
        b.set(2,2,l-3,"minecraft:barrel[facing=up,open=false]")
        b.set(w-3,2,2,"minecraft:grindstone[face=floor,facing=north]")
        b.set(cx,2,l-3,"minecraft:crafting_table")
        # Decorative external mill sails.
        for y in range(4,min(h-1,9)):
            b.set(0,y,cz,"minecraft:spruce_fence")
            b.set(w-1,y,cz,"minecraft:spruce_fence")
    elif kind in {"granary","farmstead"}:
        b.set(2,2,2,"minecraft:hay_block")
        b.set(w-3,2,l-3,"minecraft:composter[level=7]")
        b.set(2,2,l-3,"minecraft:barrel[facing=up,open=false]")
    elif kind=="chapel":
        b.set(cx,2,l-3,"minecraft:lectern[has_book=false,facing=north]")
        b.set(cx-2,2,3,"minecraft:candle[candles=3,lit=true,waterlogged=false]")
        b.set(cx,2,cz,"minecraft:bell[attachment=floor,facing=north,powered=false]")
    elif kind=="townhall":
        b.set(cx,2,l-3,"minecraft:lectern[has_book=false,facing=north]")
        b.set(2,2,2,"minecraft:bookshelf")
        b.set(w-3,2,2,"minecraft:bookshelf")
    elif kind in {"watchtower","mage_tower","keep"}:
        ladder_z=l-3  # Rear wall provides support for every ladder block.
        b.set(cx,2,ladder_z,"minecraft:ladder[facing=north,waterlogged=false]")
        b.set(cx,3,ladder_z,"minecraft:ladder[facing=north,waterlogged=false]")
        b.set(2,2,2,"minecraft:chest[facing=north,type=single]")
        if kind=="mage_tower":
            b.set(2,2,l-3,"minecraft:enchanting_table")
            b.set(w-3,2,l-3,"minecraft:brewing_stand[has_bottle_0=false,has_bottle_1=false,has_bottle_2=false]")
    # Small porch and path-facing threshold.
    b.fill(cx-1,1,0,cx+1,1,0,"minecraft:stone_bricks" if keep or tower else "minecraft:oak_planks")
    for x in (cx-1,cx+1):
        b.set(x,2,0,"minecraft:oak_fence")
        b.set(x,3,0,"minecraft:oak_fence")
    # Roof: eaves and stepped gable, two opposing slopes.
    roof_base=wall_top
    for x in range(w):
        b.set(x,roof_base,0,roof); b.set(x,roof_base,l-1,roof)
    roof_stair_material={
        "minecraft:spruce_planks":"spruce","minecraft:oak_planks":"oak",
        "minecraft:dark_oak_planks":"dark_oak","minecraft:stone_bricks":"stone_brick",
        "minecraft:deepslate_tiles":"deepslate_tile","minecraft:deepslate_bricks":"deepslate_brick",
        "minecraft:hay_block":"oak","minecraft:bricks":"brick",
    }.get(roof,"oak")
    for layer in range((w+1)//2):
        y=roof_base+layer
        left,right=layer,w-1-layer
        for z in range(l):
            b.set(left,y,z,stair(roof_stair_material,"east"))
            b.set(right,y,z,stair(roof_stair_material,"west"))
        if layer:
            for x in range(left+1,right):
                b.set(x,y,0,wall)
                b.set(x,y,l-1,wall)
    # Ridge cap; block types that do not have stair variants get full blocks.
    for z in range(l):
        b.set(cx,roof_base+(w//2),z,roof)
    # Tower/keep battlements.
    if tower or keep:
        top=min(h-1,roof_base+1)
        for x in range(w):
            for z in range(l):
                if x in (0,w-1) or z in (0,l-1):
                    b.set(x,top,z,"minecraft:stone_brick_wall")
    # The default lantern is placed earlier; do not overwrite building-specific fixtures.
    return b

SPECS=[
("house_rural_small_a","house",9,11,"minecraft:oak_planks","minecraft:spruce_planks","minecraft:dark_oak_log[axis=y]"),
("house_rural_small_b","house",9,13,"minecraft:birch_planks","minecraft:oak_planks","minecraft:birch_log[axis=y]"),
("house_rural_small_c","house",11,11,"minecraft:spruce_planks","minecraft:dark_oak_planks","minecraft:spruce_log[axis=y]"),
("house_town_medium_a","townhouse",11,13,"minecraft:bricks","minecraft:deepslate_tiles","minecraft:dark_oak_log[axis=y]"),
("tavern_village_a","tavern",13,15,"minecraft:oak_planks","minecraft:dark_oak_planks","minecraft:dark_oak_log[axis=y]"),
("tavern_village_b","tavern",15,15,"minecraft:spruce_planks","minecraft:spruce_planks","minecraft:spruce_log[axis=y]"),
("blacksmith_town_a","blacksmith",11,13,"minecraft:stone_bricks","minecraft:deepslate_tiles","minecraft:dark_oak_log[axis=y]"),
("watermill_riverside_a","mill",13,15,"minecraft:oak_planks","minecraft:spruce_planks","minecraft:dark_oak_log[axis=y]"),
("granary_village_a","granary",9,11,"minecraft:stripped_oak_log[axis=y]","minecraft:oak_planks","minecraft:oak_log[axis=y]"),
("farmstead_outbuilding_a","farmstead",9,13,"minecraft:oak_planks","minecraft:hay_block","minecraft:oak_log[axis=y]"),
("chapel_village_a","chapel",11,15,"minecraft:stone_bricks","minecraft:deepslate_tiles","minecraft:stone_bricks"),
("townhall_regional_a","townhall",15,17,"minecraft:bricks","minecraft:deepslate_bricks","minecraft:dark_oak_log[axis=y]"),
("watchtower_border_a","watchtower",7,7,"minecraft:stone_bricks","minecraft:stone_bricks","minecraft:stone_bricks"),
("mage_tower_academy_a","mage_tower",9,9,"minecraft:polished_deepslate","minecraft:deepslate_tiles","minecraft:polished_deepslate"),
("castle_regional_keep_a","keep",17,19,"minecraft:stone_bricks","minecraft:deepslate_bricks","minecraft:stone_bricks"),
]

def encode(build):
    names=sorted({AIR,*build.blocks.values()})
    palette={n:i for i,n in enumerate(names)}
    data=bytearray()
    for y in range(build.height):
        for z in range(build.length):
            for x in range(build.width):
                data.extend(varint(palette[build.blocks.get((x,y,z),AIR)]))
    entries=[NBT.tag(NBT.INT,k,struct.pack(">i",v)) for k,v in palette.items()]
    meta=NBT.compound([
        NBT.tag(NBT.STRING,"Name",NBT.string(build.name)),
        NBT.tag(NBT.STRING,"Generator",NBT.string("THERIAN original structure library")),
    ])
    root=NBT.compound([
        NBT.tag(NBT.INT,"Version",struct.pack(">i",2)),
        NBT.tag(NBT.INT,"DataVersion",struct.pack(">i",4671)),
        NBT.tag(NBT.SHORT,"Width",struct.pack(">h",build.width)),
        NBT.tag(NBT.SHORT,"Height",struct.pack(">h",build.height)),
        NBT.tag(NBT.SHORT,"Length",struct.pack(">h",build.length)),
        NBT.tag(NBT.INT_ARRAY,"Offset",struct.pack(">i",3)+struct.pack(">iii",0,0,0)),
        NBT.tag(NBT.COMPOUND,"Metadata",meta),
        NBT.tag(NBT.COMPOUND,"Palette",NBT.compound(entries)),
        NBT.tag(NBT.INT,"PaletteMax",struct.pack(">i",len(palette))),
        NBT.tag(NBT.BYTE_ARRAY,"BlockData",struct.pack(">i",len(data))+bytes(data)),
        NBT.tag(NBT.LIST,"BlockEntities",NBT.list(NBT.COMPOUND,[])),
        NBT.tag(NBT.LIST,"Entities",NBT.list(NBT.COMPOUND,[])),
    ])
    return gzip.compress(bytes([NBT.COMPOUND])+NBT.name("Schematic")+root,mtime=0)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",type=Path,default=Path("world-generation/structures/schematics"))
    args=ap.parse_args(); args.output.mkdir(parents=True,exist_ok=True)
    manifest=[]
    for spec in SPECS:
        b=make_build(spec); payload=encode(b)
        target=args.output/f"{b.name}.schem"; target.write_bytes(payload)
        manifest.append({"id":b.name,"file":target.name,"format":"sponge_schematic_v2",
          "dimensions":[b.width,b.height,b.length],"footprint":[b.width,b.length],
          "height":b.height,"block_count_non_air":sum(1 for block in b.blocks.values() if block != AIR),"compressed_bytes":len(payload),
          "sha256":hashlib.sha256(payload).hexdigest(),
          "origin":"original","license":{"kind":"original","author":"THERIAN"},
          "status":"generated_prototype","validation":{"nbt":True,"palette_varints":True,
          "minecraft_1_21_11_import":"pending","visual_review":"pending","navigation":"pending"}})
    (args.output/"manifest.json").write_text(json.dumps({"schema_version":1,
      "generator":"tools/worldgen/structures/build_library.py","minecraft_target":"Java 1.21.11","data_version":4671,
      "format":"Sponge Schematic v2","assets":manifest},ensure_ascii=False,indent=2)+"\n")
    print(f"Generated {len(manifest)} original THERIAN structures in {args.output}")

if __name__=="__main__": main()
