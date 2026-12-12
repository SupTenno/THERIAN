#!/usr/bin/env python3
"""Reopen and inspect an exported Java world with Amulet Core."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import amulet

DIMENSION="minecraft:overworld"
JAVA_VERSION=("java",(26,3,0))
SEA_LEVEL=63
HEIGHT_SCALE=0.55
SIZE=1200

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--world",type=Path,required=True)
    ap.add_argument("--heightmap",type=Path,required=True)
    ap.add_argument("--outline",type=Path,default=Path("world/maps/continent-outline-v0.3.geojson"))
    ap.add_argument("--annotations",type=Path)
    ap.add_argument("--natural-layers",type=Path,required=True)
    ap.add_argument("--output",type=Path,default=Path("build/java-world-qa.json"))
    args=ap.parse_args()
    if not (args.world/"level.dat").is_file():
        raise FileNotFoundError("Exported world has no level.dat")
    encoded=np.asarray(Image.open(args.heightmap))
    heights=-100.0+encoded.astype(np.float32)/65535.0*250.0
    natural=np.load(args.natural_layers)
    outline=json.loads(args.outline.read_text(encoding="utf-8"))
    mask=Image.new("L",(SIZE,SIZE),0)
    ImageDraw.Draw(mask).polygon([(int(x),int(z)) for x,z in outline["geometry"]["coordinates"][0]],fill=1)
    land=np.asarray(mask,dtype=np.uint8).astype(bool)
    if args.annotations and args.annotations.is_file():
        ann=json.loads(args.annotations.read_text(encoding="utf-8"))
        candidates=[f for f in ann["features"] if f["properties"].get("annotation")=="settlement_opportunity"]
        if candidates:
            x=z=None
            for candidate in candidates:
                tx,tz=map(int,candidate["geometry"]["coordinates"])
                if not natural["tree_mask"][max(0,tz-3):tz+4,max(0,tx-3):tx+4].any():
                    x,z=tx,tz
                    break
            if x is None:
                raise AssertionError("No clear settlement validation point found")
        else:
            z,x=np.argwhere(land)[len(np.argwhere(land))//2]
    else:
        z,x=np.argwhere(land)[len(np.argwhere(land))//2]
    y=SEA_LEVEL+int(round(float(heights[z,x])*HEIGHT_SCALE))
    level=amulet.load_level(str(args.world))
    try:
        if level.level_wrapper.platform!="java":
            raise AssertionError("Export is not a Java Edition world")
        if (26,3,0) not in level.translation_manager.version_numbers("java"):
            raise AssertionError("Java 26.3 translation is unavailable")
        chunks=level.all_chunk_coords(DIMENSION)
        if len(chunks)<9000:
            raise AssertionError(f"Expected full continent export; found only {len(chunks)} chunks")
        land_block,_=level.get_version_block(int(x),int(y),int(z),DIMENSION,JAVA_VERSION)
        ocean_block,_=level.get_version_block(10,SEA_LEVEL,600,DIMENSION,JAVA_VERSION)
        land_name=str(land_block)
        ocean_name=str(ocean_block)
        if "air" in land_name:
            raise AssertionError(f"Land surface is air at {(int(x),y,int(z))}")
        if float(heights[z,x]) < 58 and "grass_block" not in land_name and "sand" not in land_name:
            raise AssertionError(f"Unexpected lowland surface block at {(int(x),y,int(z))}: {land_name}")
        if "water" not in ocean_name:
            raise AssertionError(f"Ocean surface is not water at {(10,SEA_LEVEL,600)}: {ocean_name}")
        cx,cz=int(x)//16,int(z)//16
        chunk=level.get_chunk(cx,cz,DIMENSION)
        chunk.biomes.convert_to_3d()
        quart=chunk.biomes.get_section(y//16)
        qx,qz=(int(x)%16)//4,(int(z)%16)//4
        biome_id=int(quart[qx,(y%16)//4,qz])
        biome=chunk.biome_palette[biome_id]
        # Verify that derived rivers, lakes and vegetation became actual blocks.
        rz,rx=map(int,np.argwhere(natural["river_mask"] & ~natural["lake_mask"])[0])
        river_y=SEA_LEVEL+int(round(float(heights[rz,rx])*HEIGHT_SCALE))-1
        river_block,_=level.get_version_block(rx,river_y,rz,DIMENSION,JAVA_VERSION)
        if "water" not in str(river_block):
            raise AssertionError(f"Derived river did not export as water at {(rx,river_y,rz)}")
        lz,lx=map(int,np.argwhere(natural["lake_mask"])[0])
        lake_y=max(SEA_LEVEL+int(round(float(natural["filled_height"][lz,lx])*HEIGHT_SCALE)),
                   SEA_LEVEL+int(round(float(heights[lz,lx])*HEIGHT_SCALE))+1)
        lake_block,_=level.get_version_block(lx,lake_y,lz,DIMENSION,JAVA_VERSION)
        if "water" not in str(lake_block):
            raise AssertionError(f"Lake did not export as water at {(lx,lake_y,lz)}")
        tz,tx=map(int,np.argwhere(natural["tree_mask"])[0])
        tree_y=SEA_LEVEL+int(round(float(heights[tz,tx])*HEIGHT_SCALE))+1
        tree_block,_=level.get_version_block(tx,tree_y,tz,DIMENSION,JAVA_VERSION)
        if "_log" not in str(tree_block):
            raise AssertionError(f"Natural tree trunk missing at {(tx,tree_y,tz)}: {tree_block}")
        report={"status":"amulet_reopen_and_sample_checks_passed","platform":"java",
            "target_version":"26.3","chunk_count":len(chunks),"sample_land_xz":[int(x),int(z)],
            "sample_land_y":y,"sample_land_block":land_name,"sample_ocean_block":ocean_name,
            "sample_land_biome_universal":biome,
            "sample_river_block":str(river_block),"sample_lake_block":str(lake_block),
            "sample_tree_trunk_block":str(tree_block),"first_person_verified":False}
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:
        level.close()

if __name__=="__main__": main()
