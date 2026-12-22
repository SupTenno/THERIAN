# Аудит кандидатов подземелий и зон исследования

**Статус:** статический анализ scoring/selection; spatial annotations не запускались.

## 1. Общая привязка к region_id

Dungeon и exploration candidates строятся внутри цикла natural_region features. Индекс берётся из порядка GeoJSON features, а `region_id` создавался producer по фиксированному REGIONS tuple. Это тот же скрытый order dependency, что описан в аудите 32.

## 2. Dungeon candidate

Маска:
`land & (region_id == idx) & ~freshwater`

Score:
`0.55*(height/145) + 0.25*(rough/18) + 0.20*(slope/0.25)`

Наблюдения:
- нет проверки finite/range входных height, rough и slope в этом consumer;
- нет минимального порога пригодности;
- всегда выбирается максимум, если он > 0;
- score растёт с высотой, roughness и slope, то есть может выбрать крутой склон/обрыв как входную точку подземелья;
- не проверяются геологическая полость, пещера, карст/пустоты, доступность входа, безопасный подход, вода/затопление подземелья, объём пригодной области;
- freshwater исключается на поверхности, но это не доказывает сухость подземного объёма.

Статус `exploration_only_no_entrance_or_structure` честно не обещает готовую локацию, но название dungeon candidate всё равно означает лишь surface anchor heuristic.

## 3. Exploration zone anchor

Score:
`0.55*(rough/20) + 0.45*(height/145)`

В отличие от dungeon candidate, результат добавляется без проверки `zone_score.max() > 0`. Если mask пустая или все значения score равны нулю, `argmax` вернёт первый элемент массива и anchor окажется в (0,0), вне land. Это конкретный fail-open path.

Даже при непустой маске нет:
- минимального порога качества;
- проверки радиуса зоны 90 против границы суши/маски;
- оценки доли суши, уклона и доступности внутри всего радиуса;
- привязки к dungeon/settlement/route nodes;
- проверки, что зона не накладывается на другие зоны и landmarks.

Поле `suggested_radius_blocks=90` использует единицу blocks, хотя metadata сообщает `game_origin_not_set=true`. Это не подтверждённый Minecraft масштаб; корректнее назвать local radius и явно указать LOCAL_XZ_1200.

## 4. Геологическая и игровая семантика

Высота и roughness — только сигналы рельефа. Они не обнаруживают пещеры, рудные жилы, руины, подземные реки, древние структуры или сюжетные точки. Нельзя использовать текущий score как подтверждение наличия dungeon.

Разделить сущности:
- `exploration_zone_anchor_candidate` — географический ориентир;
- `subsurface_interest_candidate` — гипотеза о подземном интересе, требует геологических данных;
- `dungeon_site_approved` — только после проверки объёма/входа/безопасности/контента.

## 5. Приёмочные synthetic tests

1. Пустая region mask не создаёт anchor в (0,0), а выдаёт explicit insufficient_region_area.
2. Score с NaN/Inf/negative values отклоняется до argmax.
3. Пустой/нулевой score не выдаёт candidate.
4. Max score на крутом cliff не считается безопасным entrance site.
5. Exploration radius не выходит за coastline и проверяется по footprint, а не одной точке.
6. Порядок atlas features не меняет region_id selection.
7. Radius metadata uses LOCAL_XZ_1200, пока game origin/scale не установлены.

## 6. Ограничения

Исходник не менялся, annotations не генерировались. Потенциальный (0,0) fallback описан как условный сценарий пустой mask/zero score; наличие такого сценария на текущем raster не утверждается. Реальные пещеры и dungeon sites не анализировались.
