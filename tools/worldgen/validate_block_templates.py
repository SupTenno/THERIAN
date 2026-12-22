#!/usr/bin/env python3
"""Validate THERIAN one-symbol-per-block orthographic template library."""
import argparse,json
from pathlib import Path

def validate(data):
    errors=[]; ids=set()
    if data.get("schema_version")!="therian.block-template-library.v1": errors.append("unsupported schema")
    for t in data.get("templates",[]):
        tid=t.get("id","<missing>")
        if tid in ids: errors.append(f"{tid}: duplicate id")
        ids.add(tid); views=t.get("views",{}); dims=t.get("dimensions_blocks",{})
        if any(k not in views for k in ("top_plan","front_elevation","west_elevation")):
            errors.append(f"{tid}: missing view"); continue
        top,front,side=(views[k] for k in ("top_plan","front_elevation","west_elevation"))
        for name,grid in views.items():
            if not grid or not all(isinstance(r,str) for r in grid) or len({len(r) for r in grid})!=1:
                errors.append(f"{tid}/{name}: empty or non-rectangular grid")
        if not top or not front or not side: continue
        if len(front[0])!=len(top[0]): errors.append(f"{tid}: front width != top width")
        if len(side[0])!=len(top): errors.append(f"{tid}: side width != top depth")
        if t.get("category") not in ("road","bridge"):
            if len(front)!=dims.get("total_height") or len(side)!=dims.get("total_height"): errors.append(f"{tid}: elevation height mismatch")
            if len(top[0])!=dims.get("width") or len(top)!=dims.get("depth"): errors.append(f"{tid}: plan dimensions mismatch")
            if not any("D" in row for row in top): errors.append(f"{tid}: door marker missing")
        symbols=set("".join(sum(views.values(),[])))-{"."}
        missing=symbols-set(t.get("symbol_legend",{}))
        if missing: errors.append(f"{tid}: missing legend {sorted(missing)}")
        if any(len(ch)!=1 for ch in symbols): errors.append(f"{tid}: symbol is not one character")
        voxels=t.get("voxels")
        if t.get("category") not in ("road","bridge"):
            if not isinstance(voxels,list) or not voxels:
                errors.append(f"{tid}: missing voxel coordinate export")
            else:
                coords=set()
                for v in voxels:
                    try:
                        key=(int(v["x"]),int(v["y"]),int(v["z"]))
                        if key in coords: errors.append(f"{tid}: duplicate voxel coordinate {key}")
                        coords.add(key)
                        if v.get("symbol") not in t.get("symbol_legend",{}): errors.append(f"{tid}: unknown voxel symbol")
                        expected=t.get("symbol_legend",{}).get(v.get("symbol"),{}).get("block")
                        if v.get("block")!=expected: errors.append(f"{tid}: voxel block differs from legend at {key}")
                    except (KeyError,TypeError,ValueError):
                        errors.append(f"{tid}: malformed voxel record"); break
                if len(coords)!=t.get("voxel_count"): errors.append(f"{tid}: voxel_count differs from coordinate list")
                if any(y<0 for x,y,z in coords): errors.append(f"{tid}: voxel below ground origin")
                if not any(v.get("symbol")=="D" for v in voxels): errors.append(f"{tid}: door voxel missing")
    return errors

def main():
    p=argparse.ArgumentParser(); p.add_argument("input",nargs="?",default="build/therian-block-template-library-v1.json"); a=p.parse_args()
    d=json.loads(Path(a.input).read_text(encoding="utf-8")); e=validate(d)
    print(f"Templates: {len(d.get('templates',[]))}; errors: {len(e)}")
    for x in e: print("FAIL:",x)
    if e: raise SystemExit(1)
    print("PASS: ids, grid shape, view dimensions, symbol legend")
if __name__=="__main__": main()
