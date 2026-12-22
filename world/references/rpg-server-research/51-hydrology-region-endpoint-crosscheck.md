# Проверка концов hydrology candidates относительно регионов atlas v0.2

**Статус:** пространственная сверка двух черновых слоёв. Не утверждение границ или гидрологии.

Источники:
- `world/maps/hydrology-candidates-v0.1.geojson`;
- `world/maps/world-atlas-v0.2.geojson`.

Для каждой начальной и конечной координаты семи гидрологических кандидатов проверено попадание внутрь полигонов `natural_region` и `political_region` atlas v0.2.

## Результаты

| Кандидат | Конец | Natural region | Political region |
|---|---|---|---|
| CAND-01 | start | REG-NORTH-FORESTS | KINGDOM-01 |
| CAND-01 | end | REG-NORTH-FORESTS | KINGDOM-01 |
| CAND-02 | start | REG-WEST-VALLEYS; REG-CENTRAL-PLAINS | KINGDOM-01 |
| CAND-02 | end | REG-WEST-VALLEYS | KINGDOM-01 |
| CAND-03 | start | REG-CENTRAL-PLAINS; REG-SOUTH-COAST | KINGDOM-02 |
| CAND-03 | end | REG-EAST-HIGHLANDS | KINGDOM-03 |
| CAND-04 | start | REG-CENTRAL-PLAINS; REG-SOUTH-COAST | KINGDOM-03 |
| CAND-04 | end | вне natural region | вне political region |
| CAND-05 | start | REG-CENTRAL-PLAINS; REG-SOUTH-COAST | KINGDOM-03 |
| CAND-05 | end | REG-SOUTH-COAST | KINGDOM-03 |
| CAND-06 | start | REG-CENTRAL-PLAINS; REG-SOUTH-COAST | KINGDOM-03 |
| CAND-06 | end | REG-SOUTH-COAST | KINGDOM-03 |
| CAND-07 | start | REG-EAST-HIGHLANDS | KINGDOM-03 |
| CAND-07 | end | вне natural region | KINGDOM-03 |

## Что требует внимания

1. **CAND-04 end (889,890)** находится за пределами всех пяти natural region и трёх political region polygons. Это не доказывает, что точка находится в море: контур суши в этой проверке не использовался.
2. **CAND-07 end (1008,493)** находится внутри KINGDOM-03, но не попадает ни в один natural region. Нужно проверить согласованность природной и политической разбивки.
3. Концы CAND-02, CAND-03, CAND-04, CAND-05 и CAND-06 попадают одновременно в два natural region. Это согласуется с уже известными пересечениями/наложениями природных полигонов atlas v0.2 и не является признаком гидрологического junction.
4. Один endpoint может находиться внутри нескольких полигонов; это только результат point-in-polygon для предложенной геометрии.

## Ограничения

- Все полигоны имеют статус proposed; результат не назначает административную принадлежность.
- Проверяется только принадлежность конечных точек, а не весь путь линии.
- Не проверены границы суши/моря, высоты, водоразделы и бассейны.
- На точных границах полигонов алгоритм point-in-polygon может трактовать точку как внешнюю; отдельный boundary-distance audit нужен до утверждения границ.
- Ни одна геометрия и статус источников не изменены.
