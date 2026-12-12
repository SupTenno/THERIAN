#!/usr/bin/env python3
"""Render the integrated THERIAN atlas GeoJSON layers into a standalone SVG."""
import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

SIZE = 1200
COLORS = {
    "REG-NORTH-FORESTS": "#667d55",
    "REG-EAST-HIGHLANDS": "#8c887c",
    "REG-WEST-VALLEYS": "#9ba978",
    "REG-CENTRAL-PLAINS": "#c6b77e",
    "REG-SOUTH-COAST": "#527e70",
}
KINGDOM_COLORS = {"KINGDOM-01":"#9c705d","KINGDOM-02":"#8a7ca1","KINGDOM-03":"#6e879e"}
WATER = "#a9c8d0"
INK = "#26343a"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def xy(pt):
    return f"{pt[0]:.1f},{pt[1]:.1f}"


def path_data(coords):
    return " ".join(("M" if i == 0 else "L") + xy(p) for i, p in enumerate(coords))


def polygon_path(ring):
    return path_data(ring) + " Z"


def render(atlas, outline, output):
    ring = outline["geometry"]["coordinates"][0]
    features = atlas["features"]
    parts = []
    parts.append(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1600" viewBox="-80 -100 1360 1360">
<title>THERIAN — единый атлас мира v0.2</title>
<desc>Координатная карта 1200 на 1200: контур, природные области, три королевства, реки, торговые пути, поселения и ориентиры. Проектная геометрия.</desc>
<defs>
 <pattern id="minor" width="100" height="100" patternUnits="userSpaceOnUse"><path d="M100 0H0V100" fill="none" stroke="#71838a" stroke-width="1" opacity=".32"/></pattern>
 <clipPath id="land"><path d="{polygon_path(ring)}"/></clipPath>
 <filter id="soft"><feGaussianBlur stdDeviation="1.8"/></filter>
</defs>
<rect x="-80" y="-100" width="1360" height="1360" fill="{WATER}"/>
<rect x="0" y="0" width="1200" height="1200" fill="url(#minor)"/>
<path d="M600 0V1200M0 600H1200" stroke="#586d74" stroke-width="2.5" opacity=".65"/>
<path d="{polygon_path(ring)}" fill="#d5d2b8" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>
<g clip-path="url(#land)">''')
    # Natural regions as translucent, clipped areas.
    for f in features:
        p, g = f["properties"], f["geometry"]
        if p["type"] == "natural_region":
            coords = g["coordinates"][0]
            color = COLORS.get(p["id"], "#8c9a7b")
            parts.append(f'<path d="{polygon_path(coords)}" fill="{color}" fill-opacity=".34" stroke="{color}" stroke-width="3" stroke-opacity=".8"/>')
    # Political regions, clipped to the continent.
    for f in features:
        p, g = f["properties"], f["geometry"]
        if p["type"] == "political_region":
            color = KINGDOM_COLORS.get(p["id"], "#777")
            parts.append(f'<path d="{polygon_path(g["coordinates"][0])}" fill="{color}" fill-opacity=".09" stroke="{color}" stroke-width="5" stroke-dasharray="13 10"/>')
    # River network.
    for f in features:
        p, g = f["properties"], f["geometry"]
        if p["type"] == "river":
            parts.append(f'<path d="{path_data(g["coordinates"])}" fill="none" stroke="#edf7f8" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>')
            parts.append(f'<path d="{path_data(g["coordinates"])}" fill="none" stroke="#4b9bb5" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>')
    # Trade roads.
    for f in features:
        p, g = f["properties"], f["geometry"]
        if p["type"] == "trade_route":
            parts.append(f'<path d="{path_data(g["coordinates"])}" fill="none" stroke="#fff3d1" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>')
            parts.append(f'<path d="{path_data(g["coordinates"])}" fill="none" stroke="#8c6244" stroke-width="3.5" stroke-dasharray="11 8" stroke-linecap="round"/>')
    parts.append('</g>')
    # Labels for natural regions.
    region_labels = {
      "REG-NORTH-FORESTS":(385,445),"REG-EAST-HIGHLANDS":(825,405),
      "REG-WEST-VALLEYS":(335,690),"REG-CENTRAL-PLAINS":(625,690),
      "REG-SOUTH-COAST":(865,785)
    }
    for f in features:
        p=f["properties"]
        if p["type"]=="natural_region":
            x,y=region_labels.get(p["id"],(600,600))
            parts.append(f'<text x="{x}" y="{y}" text-anchor="middle" class="region">{escape(p["name"])}</text>')
    # Settlements and landmarks with label.
    offsets={
      "SET-ADV":(16,28),"SET-CITY-WEST":(-12,-18),"SET-CITY-CENTRAL":(16,-18),
      "SET-PORT-EAST":(16,-18),"SET-VILLAGE-01":(-12,28),
      "LAND-TOWER-01":(16,-14),"LAND-TEMPLE-01":(16,27),
      "BRIDGE-01":(14,-10),"BRIDGE-02":(14,18),"BRIDGE-03":(14,-10),"BRIDGE-04":(14,18)
    }
    for f in features:
        p,g=f["properties"],f["geometry"]
        if g["type"]!="Point": continue
        x,y=g["coordinates"]
        typ=p["type"]
        if typ in ("city","port","independent_city","village"):
            radius=13 if typ in ("city","port","independent_city") else 9
            parts.append(f'<circle cx="{x}" cy="{y}" r="{radius+4}" fill="#f6f0dc" stroke="{INK}" stroke-width="3"/>')
            parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="#9c563e" stroke="#fff7e8" stroke-width="2"/>')
        elif typ in ("tower","temple"):
            parts.append(f'<path d="M{x} {y-12} l12 12 -12 12 -12 -12 Z" fill="#d9c18c" stroke="{INK}" stroke-width="3"/>')
        elif typ == "bridge":
            parts.append(f'<path d="M{x-12} {y-5} L{x+12} {y+5} M{x-12} {y+5} L{x+12} {y-5}" stroke="#6f4c32" stroke-width="5" stroke-linecap="round"/>')
        else: continue
        dx,dy=offsets.get(p["id"],(14,-12))
        parts.append(f'<text x="{x+dx}" y="{y+dy}" class="place">{escape(p["name"])}</text>')
    # Grid labels.
    for v in range(0,1201,100):
        parts.append(f'<text x="{v+4}" y="-12" class="gridlabel">{v}</text>')
        parts.append(f'<text x="-18" y="{v+5}" text-anchor="end" class="gridlabel">{v}</text>')
    parts.append(f'<path d="{polygon_path(ring)}" fill="none" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>')
    parts.append('''<g transform="translate(18 1010)">
<rect x="0" y="0" width="450" height="170" rx="12" fill="#f5f1e5" fill-opacity=".94" stroke="#53636a" stroke-width="2"/>
<text x="20" y="30" class="legendtitle">УСЛОВНЫЕ ОБОЗНАЧЕНИЯ</text>
<path d="M22 55H78" stroke="#4b9bb5" stroke-width="5"/><text x="92" y="60" class="legend">Реки</text>
<path d="M22 82H78" stroke="#8c6244" stroke-width="4" stroke-dasharray="10 6"/><text x="92" y="87" class="legend">Торговые пути</text>
<path d="M22 109H78" stroke="#9c705d" stroke-width="4" stroke-dasharray="10 7"/><text x="92" y="114" class="legend">Границы королевств</text>
<circle cx="34" cy="140" r="8" fill="#9c563e" stroke="#26343a" stroke-width="2"/><text x="92" y="145" class="legend">Поселения</text>
<path d="M250 50H430" stroke="#283d35" stroke-width="6"/><text x="250" y="75" class="legend">Контур суши</text>
<text x="250" y="105" class="legend">Сетка: 100 блоков</text>
<text x="250" y="135" class="legend">Масштаб: 1:1 (X/Z)</text>
</g>
<text x="600" y="-62" text-anchor="middle" class="title">THERIAN — АТЛАС МИРА v0.2</text>
<text x="600" y="-36" text-anchor="middle" class="subtitle">Единая проектная карта • координаты X/Z • континент около 1200 × 1200 блоков</text>
<style>
.title{font: bold 30px sans-serif;fill:#23343a;letter-spacing:2px}
.subtitle{font: 15px sans-serif;fill:#45585e}
.region{font:bold 21px sans-serif;fill:#34443b;opacity:.78;paint-order:stroke;stroke:#eee9d7;stroke-width:4px;stroke-linejoin:round}
.place{font:bold 18px sans-serif;fill:#24343a;paint-order:stroke;stroke:#f5f0df;stroke-width:5px;stroke-linejoin:round}
.gridlabel{font:12px sans-serif;fill:#52666d}
.legendtitle{font:bold 17px sans-serif;fill:#27383e}
.legend{font:15px sans-serif;fill:#27383e}
</style>
</svg>''')
    Path(output).write_text("\n".join(parts), encoding="utf-8")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--atlas",default="world/maps/world-atlas-v0.2.geojson")
    parser.add_argument("--outline",default="world/maps/continent-outline-v0.3.geojson")
    parser.add_argument("--output",default="world/maps/world-atlas-v0.2.svg")
    args=parser.parse_args()
    render(load(args.atlas),load(args.outline),args.output)
    print(f"Rendered {args.output}")


if __name__=="__main__":
    main()
