# Связность площадок поселений с существующими поселениями

**Статус:** добавлена проверка land-only connectivity для candidate settlement sites. Фактический полный прогон на 1200x1200 heightmap не выполнялся.

## Что добавлено

В `tools/worldgen/build_spatial_annotations.py` добавлена функция `assess_site_access`. Для каждой точки-кандидата она:
- рассматривает существующие точки поселений из atlas (city, independent_city, town, village, port, warehouse);
- сортирует их по прямому расстоянию только как порядок попыток;
- ищет A* путь по walkable mask;
- не переносит и не snap-ит конечные точки;
- возвращает connected / endpoint_not_walkable / no_land_only_path;
- считает длину найденного пути.

Основная сборка spatial annotations использует `land & ~freshwater` как walkable mask. Следовательно, существующие rivers/lakes являются препятствиями, а draft bridges автоматически не считаются готовыми переправами. Для найденных связей создаются только LineString annotations со статусом `derived_land_path_candidate`, `construction=false`.

В metadata GeoJSON записывается `settlement_site_access` с результатом для каждого settlement opportunity.

## Тесты

Добавлены четыре теста:
1. путь по связной суше до существующего поселения;
2. полный водный барьер не считается преодолимым без моста;
3. кандидат на непроходимой клетке не переносится автоматически;
4. пустой список существующих поселений возвращает no-path.

Файл `test_terrain_algorithms.py` содержит 39 уникальных методов.

## Исполнение и исправления

Четыре синтетических сценария выполнены локально с NumPy: connected path, river/water barrier, endpoint without snapping, no settlements. Все четыре вернули ожидаемые статусы; длина прямого диагонального пути 8x8 составила 11.31 клетки.

После изменений исходник, тесты и интеграция повторно считаны из GitHub. Проверены импорт helper, сбор settlement points, walkable mask, запись access metadata и добавление только planning annotations. Полный unittest suite и Actions run не подтверждены.

## Ограничения

- Проверка использует draft atlas и draft height-derived layers; результат остаётся planning annotation.
- Bridge features имеют proposed статус и не превращаются в проходимые клетки: геометрия/ширина/настил мостов не описаны.
- Проверка не учитывает реальную ширину дороги, уклоны как жёсткий запрет, высотные перепады, разрешения, стоимость строительства и транспортные ограничения.
- Прямое расстояние используется только для порядка A* попыток, не как доказательство доступности.
- Game origin по-прежнему не установлен; local X/Z нельзя интерпретировать как Minecraft coordinates.
