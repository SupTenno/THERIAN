#!/usr/bin/env python3
"""Build the THERIAN reusable block-template library and orthographic plans."""
import argparse, json
from pathlib import Path

P = {
    ".": ("воздух", "minecraft:air"),
    "F": ("каменный фундамент", "minecraft:stone_bricks"),
    "W": ("деревянная стена", "minecraft:spruce_planks"),
    "L": ("стойка каркаса", "minecraft:stripped_spruce_log"),
    "G": ("стеклянное окно", "minecraft:glass_pane"),
    "D": ("дверь", "minecraft:spruce_door"),
    "R": ("кровельная лестница", "minecraft:spruce_stairs"),
    "C": ("конёк/кровельный блок", "minecraft:spruce_slab"),
    "P": ("мощение", "minecraft:gravel"),
    "S": ("краевая/опорная кладка", "minecraft:cobblestone"),
    "B": ("настил", "minecraft:oak_planks"),
    "H": ("перила", "minecraft:spruce_fence"),
    "T": ("балка", "minecraft:oak_log"),
    "X": ("торговая стойка/рабочий блок", "minecraft:barrel"),
}

def building(tid, name, category, w, d, wall, roof="gable", service=False):
    v = {}
    def put(x,y,z,c):
        if y >= 0: v[(x,y,z)] = c
    for z in range(d):
        for x in range(w): put(x,0,z,"F")
    cx = w//2
    for y in range(1,wall+1):
        for x in range(w):
            for z in (0,d-1):
                if not (z == d-1 and x == cx and y <= 2): put(x,y,z,"W")
        for z in range(1,d-1):
            put(0,y,z,"W"); put(w-1,y,z,"W")
    for x in (0,cx,w-1):
        for z in (0,d-1):
            for y in range(1,wall+2): put(x,y,z,"L")
    for y in (1,2): put(cx,y,d-1,"D")
    for x in (1,w-2):
        for y in (2,3):
            put(x,y,d-1,"G"); put(x,y,0,"G")
    for z in (2,d-3):
        for y in (2,3):
            put(0,y,z,"G"); put(w-1,y,z,"G")
    if roof == "gable":
        for step in range((w+1)//2):
            y=wall+1+step
            for z in range(-1,d+1):
                put(step,y,z,"R"); put(w-1-step,y,z,"R")
        for z in range(-1,d+1): put(cx,wall+(w+1)//2,z,"C")
    else:
        for z in range(-1,d+1):
            for x in range(-1,w+1):
                dist=min(x+1,w-x,z+1,d-z)
                put(x,wall+max(1,dist),z,"R")
    if service:
        for x in (1,w-2): put(x,1,1,"X")
    xs=[a for a,b,c in v]; zs=[c for a,b,c in v]; ys=[b for a,b,c in v]
    x0,x1,z0,z1,y1=min(xs),max(xs),min(zs),max(zs),max(ys)
    plan=[]
    for z in range(z0,z1+1):
        row=""
        for x in range(x0,x1+1):
            ch=v.get((x,1,z),".")
            if ch=="." and v.get((x,0,z))=="F": ch="F"
            row+=ch
        plan.append(row)
    front=[]
    for y in range(y1,-1,-1):
        row=""
        for x in range(x0,x1+1):
            ch=v.get((x,y,z1),v.get((x,y,z1-1),"."))
            row+=ch
        front.append(row)
    side=[]
    for y in range(y1,-1,-1):
        row=""
        for z in range(z0,z1+1):
            ch=v.get((x0,y,z),".")
            if ch==".":
                for x in range(x0+1,x1+1):
                    if v.get((x,y,z),".")!=".": ch=v[(x,y,z)]; break
            row+=ch
        side.append(row)
    symbols=set("".join(plan+front+side))-{ "." }
    return {
        "id":tid,"name":name,"category":category,
        "dimensions_blocks":{"width":x1-x0+1,"depth":z1-z0+1,"footprint_width":w,"footprint_depth":d,"wall_height":wall,"total_height":y1+1},
        "origin":"south_west_ground_corner","front":"south",
        "voxel_coordinates":"local x/y/z; +X east, +Z south; coordinates are relative to south-west ground corner",
        "voxels":[{"x":x,"y":y,"z":z,"symbol":ch,"block":P[ch][1]} for (x,y,z),ch in sorted(v.items(),key=lambda item:(item[0][1],item[0][2],item[0][0]))],
        "block_state_requirements":{"D":"Door must be emitted as lower+upper halves with matching facing, hinge and open state.","R":"Stair facing/half/shape must be computed from roof slope.","C":"Slab type must match ridge design."},
        "entrance":{"side":"south","center_x":cx,"clear_width":1,"clear_height":2,"door_block":"minecraft:spruce_door"},
        "roof":{"type":roof,"eaves_y":wall+1,"ridge_axis":"depth","overhang_blocks":1,"block":"minecraft:spruce_stairs"},
        "palette":{s:P[s][1] for s in sorted(symbols)},
        "symbol_legend":{s:{"name":P[s][0],"block":P[s][1]} for s in sorted(symbols)},
        "views":{"top_plan":plan,"front_elevation":front,"west_elevation":side},
        "voxel_count":sum(c!="." for c in v.values()),
        "note":"Три ортогональные проекции одной блочной модели; символ = одна ячейка. Runtime QA Minecraft ещё не выполнен."
    }

def road(tid,name,width):
    length=9; plan=[]
    for _ in range(length):
        plan.append("S"+"P"*(width-2)+"S")
    return {
        "id":tid,"name":name,"category":"road",
        "dimensions_blocks":{"width":width,"length":length,"thickness":1},
        "origin":"south_west_ground_corner","front":"south",
        "palette":{"P":P["P"][1],"S":P["S"][1]},
        "symbol_legend":{"P":{"name":P["P"][0],"block":P["P"][1]},"S":{"name":P["S"][0],"block":P["S"][1]}},
        "views":{"top_plan":plan,"front_elevation":[plan[0]],"west_elevation":["P"*length]},
        "voxel_count":width*length,
        "note":"Прямой модуль; поворот/продление выполняются по трассе."
    }

def bridge():
    w,n=7,11
    plan=["H"+"B"*(n-2)+"H" for _ in range(n)]
    return {
        "id":"R-09","name":"Переход через реку — деревянный мост","category":"bridge",
        "dimensions_blocks":{"width":w,"length":n,"deck_height":2,"total_height":5},
        "origin":"south_west_bank_ground_corner","front":"south",
        "entrance":{"side":"both_ends","clear_width":5,"clear_height":2},
        "palette":{s:P[s][1] for s in "BHST"},
        "symbol_legend":{s:{"name":P[s][0],"block":P[s][1]} for s in "BHST"},
        "views":{"top_plan":plan,"front_elevation":[".......","..TTT..","..BBB..","..BBB..","SSSSSSS"],"west_elevation":["S"*n,"."*n,"."*n,"H"+"B"*(n-2)+"H","."*n]},
        "voxel_count":w*n,
        "note":"Модуль для русла шириной до 5 блоков; высота опор и уровень настила требуют привязки к берегам."
    }

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",default="build/therian-block-template-library-v1.json")
    a=p.parse_args()
    items=[
        building("H-01","Маленький жилой дом","residential",7,9,3),
        building("H-02","Обычный жилой дом","residential",9,11,4),
        building("H-03","Крупный жилой дом","residential",11,13,4,"hip"),
        building("B-01","Торговая постройка","commercial",9,9,4,service=True),
        building("B-02","Склад","logistics",11,9,4,service=True),
        building("B-03","Мастерская","craft",11,13,4,service=True),
        building("C-01","Небольшое общественное здание","public",9,11,4,service=True),
        road("R-02","Обычная городская дорога",5),road("R-03","Главная торговая дорога",7),bridge()
    ]
    data={"schema_version":"therian.block-template-library.v1","project":"THERIAN","status":"prototype_for_static_validation","coordinate_convention":"Minecraft Java: +X east, +Z south, -Z north; front/south is z=max; y=0 ground; dimensions inclusive","symbol_rule":"one printable symbol = one block cell in every orthographic view","templates":items}
    out=Path(a.output); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Wrote {out}: {len(items)} templates")

if __name__=="__main__": main()
