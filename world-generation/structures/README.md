# THERIAN — архитектурная библиотека

Архитектурная библиотека хранит концепты, собственные постройки, схемы и правила размещения зданий.

Целевая платформа: Minecraft Java 1.21.11, Paper. Обязательные клиентские моды не требуются.

## Состав библиотеки

- `concepts/` — визуальные направления и требования к внешнему виду.
- `originals/` — собственные постройки THERIAN.
- `schematics/` — проверенные файлы размещения.
- `references/` — источники, авторство и лицензии.
- `catalog/buildings.json` — единый каталог зданий, размеров и типов поселений.
- `tools/` — генерация и проверка структур.
- `documentation/` — архитектурный стиль и стандарты.

## Единый каталог

`catalog/buildings.json` — единственный источник:

- стабильных building IDs;
- footprint dimensions в блоках по X/Z;
- размеров схем;
- допустимых типов поселений;
- категорий и региональных тегов;
- статуса проверки и лицензии.

Python-код загружает каталог через `tools/worldgen/structures/building_catalog.py`. Loader отклоняет повторяющиеся ID, некорректные размеры, неизвестные building IDs и пустые archetypes. Не добавляйте footprint или archetype как вторую константу в planner.

## Планировщик поселений

Канонический планировщик: `tools/worldgen/settlements/planner.py`.

Он:
1. Получает bounded TerrainCell window через адаптер WorldGen Core.
2. Проверяет, что окно покрывает радиус поселения и halo для поиска воды.
3. Оценивает каждую клетку footprint, уклон, воду, flood risk и биом.
4. Строит маршруты A* к общественной площади.
5. Проверяет пересечения зданий и дорог.
6. Выдаёт детерминированный JSON план с `schema_id: therian:settlement-plan`, `schema_version: 2`, `site_radius`, целочисленными координатами и SHA-256 источника terrain bundle.

Запуск:

```bash
python -m tools.worldgen.settlements.planner \
  --input world-generation/settlements/examples/riverside-village-site.json \
  --layers build/natural-layers/therian-natural-layers.npz \
  --terrain-bundle build/worldgen/terrain.bundle \
  --output build/settlements/riverside-village-plan.json \
  --origin-x 0 --origin-z 0 --sea-level 63
```

Старый `tools/worldgen/structures/plan_settlement.py` принимает разреженные sampled terrain points и сохранён только для миграции старых fixture. Его результат имеет `schema_id: therian:settlement-plan.sampled-legacy`, `schema_version: 1`. Это отдельный legacy-контракт; его нельзя передавать в runtime placement как canonical plan.

## Схемы и лицензии

- Основной обменный формат — Sponge `.schem`.
- `.nbt` может использоваться для совместимых ванильных загрузчиков.
- `.litematic` — вспомогательный формат проектирования, не серверный формат размещения.
- Не включайте чужие бинарные схемы без проверки права распространения.

Схемы не получают статус production-ready, пока не проверены на Paper 1.21.11: блоки, размеры, ориентация, точки входа, интерьер, навигация, освещение и посадка на рельеф.

## Размещение в Minecraft

Плагин `THERIANStructures` проверяет схемы через WorldEdit и выполняет
`/therianstructures build <world> <plan-file>`. Runtime принимает только
canonical schema v2 и сверяет SHA-256 плана с bundle, загруженным WorldGen.
Он повторно проверяет site radius, footprint/road geometry, размеры схем и
реальные блоки в мире; прогресс сохраняется в checkpoint для безопасного
resume. Bridges и terraforming пока не поддерживаются.

Для приёмки используется один canonical terrain bundle → один canonical
settlement plan → размещение зданий и дорог в том же Paper world → сохранение
→ остановка → проверка checkpoint/region files. Это воспроизводимая проверка,
но не заменяет человеческий визуальный review.

Текущие runtime acceptance результаты публикуются в GitHub Actions. Пока полный цикл не пройден на реальном Paper 1.21.11 staging, автоматическое размещение поселений не объявляется готовым.
