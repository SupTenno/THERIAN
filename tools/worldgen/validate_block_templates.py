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
    return errors

def main():
    p=argparse.ArgumentParser(); p.add_argument("input",nargs="?",default="build/therian-block-template-library-v1.json"); a=p.parse_args()
    d=json.loads(Path(a.input).read_text(encoding="utf-8")); e=validate(d)
    print(f"Templates: {len(d.get('templates',[]))}; errors: {len(e)}")
    for x in e: print("FAIL:",x)
    if e: raise SystemExit(1)
    print("PASS: ids, grid shape, view dimensions, symbol legend")
if __name__=="__main__": main()
