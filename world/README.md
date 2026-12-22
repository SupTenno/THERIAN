# THERIAN — документация мира

Эта папка содержит единый комплект проектной документации мира THERIAN: исходные решения, географию, природные регионы, политическую карту, поселения, экономику, торговлю, строительные стандарты и порядок реализации в Minecraft.

**Текущая серверная платформа:** Paper 1.21.11; игроки подключаются обычным клиентом без обязательных модов. Архитектура сервера и план RPG-разработки находятся в [server/README.md](../server/README.md) и [server/ROADMAP.md](../server/ROADMAP.md). Исторические документы, где упоминается Fabric, не определяют текущую платформу.

## Быстрый вход

- [00 — Основа мира](00-world-foundation.md)
- [07 — Дорожная карта](07-worldbuilding-roadmap.md)
- [20 — Словарь и реестр решений](20-glossary-and-decision-register.md)
- [21 — Сводный индекс и критерии завершения](21-world-documentation-master-index.md)
- [24 — Принципы проектирования с фокусом на игрока](24-player-first-world-design-principles.md)
- [27 — Интегрированная композиция мира v0.1](27-integrated-world-layout-v0.1.md)
- [28 — Игровой каркас регионов, поселений и путешествий v0.2](28-gameplay-world-framework-v0.2.md)
- [29 — Путь игрока и темп контента v0.1](29-player-journey-and-content-pacing-v0.1.md)
- [30 — Мастер-план Города авантюристов v0.1](30-adventurers-city-masterplan-v0.1.md)
- [31 — Спецификация тестовой сборки города v0.2](31-adventurers-city-test-build-spec-v0.2.md)
- [32 — Эталонный квартал: блочная спецификация v0.1](32-adventurers-quarter-block-spec-v0.1.md)
- [33 — Генерация и контроль качества эталонного квартала v0.1](33-adventurers-quarter-generation-and-qa-v0.1.md)
- [34 — Северный квартал подготовки экспедиций v0.2](34-northern-expedition-quarter-v0.2.md)
- [35 — Связь северного квартала с городом v0.1](35-northern-quarter-city-connection-v0.1.md)
- [36 — Стандарт блочного строительства Minecraft v0.1](36-minecraft-block-construction-standard-v0.1.md)
- [37 — Единый атлас мира v0.2](37-world-atlas-v0.2-completion.md)
- [50 — Система проектирования контента и лора v0.1](50-content-design-framework-v0.1.md)
- [51 — Контентный пакет Города авантюристов v0.1](51-adventurers-city-content-package-v0.1.md)
- [52 — Сравнительная матрица четырёх ранобэ и выводы для THERIAN](52-four-ranobe-content-synthesis-v0.1.md)
- [53 — Сеть NPC и стартовая сюжетная структура Города авантюристов](53-adventurers-city-npc-and-story-network-v0.1.md)
- [Единый GeoJSON-атлас v0.2](maps/world-atlas-v0.2.geojson)
- [Визуализация атласа v0.2](maps/world-atlas-v0.2.svg)
- [Рендерер атласа](../tools/worldgen/render_world_atlas.py)
- [Планировка города JSON](maps/adventurers-city-layout-v0.1.json)
- [Геометрия и точки взаимодействия эталонного квартала v0.2](maps/adventurers-quarter-v0.1.json)
- [Схема квартала по блочной сетке v0.2](maps/adventurers-quarter-v0.2.svg)
- [Генератор тестового каркаса Minecraft](../tools/worldgen/build_adventurers_city.py)
- [Генератор зданий эталонного квартала](../tools/worldgen/build_adventurers_quarter.py)
- [Валидатор эталонного квартала](../tools/worldgen/validate_adventurers_quarter.py)
- [Упаковщик каркаса в datapack](../tools/worldgen/package_adventurers_city_datapack.py)
- [Валидатор атласа и SVG-экспорт](../tools/worldgen/validate_world_atlas.py)
- [Концептуальный атлас мира v0.1](maps/world-atlas-v0.1.geojson)
- [22 — Геометрическая проверка контура](22-contour-geometry-audit.md)
- [23 — Прототип карты высот](23-heightmap-prototype.md)
- [24 — Числовая модель высот](24-elevation-model-prototype.md)
- [25 — Батиметрическая карта](25-bathymetry-prototype.md)
- [26 — Кандидаты речной сети](26-hydrology-candidates.md)
- [22 — Перенос условных знаков](22-source-symbols-transcription.md)
- [23 — Прототип карты высот](23-heightmap-prototype.md)

## Документы по разделам

### Исходная концепция и география
- [01 — Каркас континента](01-continent-skeleton.md)
- [06 — Координатная сетка](06-coordinate-grid-draft.md)
- [08 — Географический каркас](08-terrain-skeleton-draft.md)
- [09 — Разбор исходного эскиза](09-source-sketch-analysis.md)
- [10 — Методика карты высот](10-elevation-map-method.md)
- [11 — Первый проход географии](11-first-pass-geography.md)
- [12 — Подводный рельеф](12-underwater-relief-plan.md)
- [13 — Гидрография](13-hydrology-design.md)
- [14 — Природные регионы](14-natural-regions.md)
- [18 — Стандарт карт и координат](18-map-data-and-coordinate-standard.md)

### Политика, поселения и экономика
- [02 — Система городов и поселений](02-settlement-system.md)
- [05 — Город авантюристов](05-adventurers-city-skeleton.md)
- [15 — Три королевства и политическая география](15-kingdoms-and-political-geography.md)
- [16 — Реестр поселений и ключевых объектов](16-settlements-and-landmarks.md)
- [17 — Торговля и экономика](17-trade-and-economy.md)

### Строительство и реализация
- [03 — Типовые дома](03-house-templates.md)
- [04 — Типовые дороги и улицы](04-road-templates.md)
- [19 — Реализация в Minecraft и контроль качества](19-minecraft-implementation-and-qa.md)

### Карты
- [Координатная подложка 1200 × 1200](maps/coordinate-grid-1200.svg)
- [Контур континента v0.2](maps/continent-outline-v0.2.svg)
- [Контур континента v0.3 — трассировка по верхнему эскизу](maps/continent-outline-v0.3.svg)
- [Условные знаки исходного эскиза](maps/source-symbols-v0.1.svg)
- [GeoJSON условных знаков](maps/source-symbols-v0.1.geojson)
- [GeoJSON контура v0.3](maps/continent-outline-v0.3.geojson)
- [Параметры карты высот](maps/heightmap-prototype-v0.1.json)
- [Генератор карты высот](../tools/worldgen/generate_heightmap.py)
- [Каркас высот суши v0.1](maps/elevation-skeleton-v0.1.svg)
- [Подводный рельеф v0.1](maps/underwater-relief-v0.1.svg)


### Исследовательская база и принципы мира
- [Исследовательская база четырёх ранобэ](references/README.md)
- [Сводные принципы построения мира THERIAN](references/THERIAN-generation-principles.md)
- [Географические принципы по четырём произведениям](40-reference-novels-geography.md)

## Принципы чтения документации

- **Утверждено** — прямо подтверждено пользователем.
- **Черновик** — рабочая модель, которая может измениться.
- **Гипотеза** — осторожное прочтение неполного исходного материала.
- **Открытый вопрос** — данных недостаточно.
- **Реализовано** — создано и проверено в целевой среде. Наличие SVG или Markdown не означает, что Minecraft-мир уже построен.

## Неизменяемые ограничения

1. Мир состоит из семи континентов.
2. Старые карты с габаритом около 1200 × 1200 блоков относятся к локальному эскизу, а не ко всему миру; место этого эскиза в общей географии требует отдельного подтверждения.
3. На одном из исходных чертежей указаны три королевства; это не доказывает, что во всём мире существует только три государства.
4. Город авантюристов — самостоятельный город, не столица по умолчанию.
5. Города самостоятельны и связаны торговлей.
6. Детальная застройка не подменяет этап проектирования каркаса.
7. Неразборчивые подписи и условные обозначения не превращаются в придуманные факты.

## Текущее состояние

Документационный комплект подготовлен. Географические SVG-карты остаются черновыми и нуждаются в геометрической проверке. Фактическое Minecraft-сохранение, генератор и тесты в игре ещё не созданы.

- [38 — Первый этап рельефа континента для Minecraft v0.1](38-minecraft-continent-terrain-stage-01-v0.1.md)
- [Параметры экспорта рельефа континента v0.1](maps/continent-terrain-stage-01-v0.1.json)
