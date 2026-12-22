# Hydrology × draft land outline audit

**Status:** geometric comparison only. The outline is draft and is not an approved coastline.

## Inputs

- `world/maps/continent-outline-v0.3.geojson`, SHA `1380173348002827c30a88c40aba992d0952ede4`; Polygon, 50 ring coordinates including closure, status `draft`.
- `world/maps/hydrology-candidates-v0.1.geojson`, SHA `8bb3a75e4fa53d4eb1891849f7e0f86bde98e2e2`.
- `world/maps/world-atlas-v0.2.geojson`, SHA `9cd3b31ac9a8010ad62fbee3e987a223e2ec9740`.

## Seven algorithmic candidates

| Candidate | Start | End | Draft-outline result |
|---|---|---|---|
| RIVER-CAND-01 | inside | outside | crosses boundary near (290.262,342.262) |
| RIVER-CAND-02 | inside | inside | fully inside |
| RIVER-CAND-03 | inside | inside | fully inside |
| RIVER-CAND-04 | inside | outside | crosses boundary near (889.418,889.582) |
| RIVER-CAND-05 | inside | outside | crosses boundary near (980.232,589) |
| RIVER-CAND-06 | inside | outside | crosses boundary near (980.340,588.560) |
| RIVER-CAND-07 | inside | outside | crosses boundary near (1007.256,492.256) |

Summary: 7 lines, 2 fully inside, 5 boundary-crossing, 5 outside endpoints, 5 outside vertices. All lines start inside the draft polygon. All source features remain `proposed_algorithmic`.

The CAND-05/CAND-06 endpoint junction at (981,589) lies just beyond the outline boundary. The two lines therefore share a draft geometric junction outside the draft land polygon; this is not evidence that they form a river mouth or coastal outlet.

## Existing atlas rivers

| River | Start | End | Result |
|---|---|---|---|
| RIVER-01 | inside | inside | no boundary crossing |
| RIVER-02 | inside | inside | no boundary crossing |
| RIVER-03 | inside | outside | crosses near (594,805) |
| RIVER-04 | inside | outside | crosses near (474.458,795.663) |

Two of four existing river features also extend beyond the draft outline. This is a consistency issue to resolve before shoreline/hydrology approval, not a reason to edit the lines automatically.

Всего добавлено 10 тестовых методов: 8 синтетических и 2 интеграционных (гидрологические кандидаты и реки атласа).

## Interpretation and limits

1. The boundary crossings show where a draft river line leaves the draft polygon. They do not prove a river mouth, because the land outline is not approved and flow direction is unknown.
2. A point outside this polygon is not automatically ocean; it may be a gap or error in the outline.
3. The validator checks the exterior ring only. Polygon holes, coastline confidence, terrain elevation, watershed, source/sink, waterbody width and seasonal changes are not modeled.
4. Boundary-touching endpoints that do not continue outside are classified as inside, not as an exit.
5. No coordinates, source GeoJSON features, statuses, or game-world origins were changed.

Дополнительно добавлен интеграционный тест по четырём river features atlas v0.2: RIVER-01/02 внутри, RIVER-03/04 пересекают границу и имеют внешние концы.

## Tooling

`tools/research/validate_hydrology_land_boundary.py` compares LineStrings with a Polygon exterior ring and reports endpoint positions, crossings and outside segments. It validates ring closure, zero-length edges and self-intersections; warns when the outline is not approved. It never snaps or rewrites geometry.
