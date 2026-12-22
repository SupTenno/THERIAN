# Согласование веток THERIAN

**Актуальная карта:** [INTEGRATION_DEPENDENCY_MAP.md](INTEGRATION_DEPENDENCY_MAP.md).  
**Технический аудит:** [TECHNICAL_AUDIT_2026-12-22.md](TECHNICAL_AUDIT_2026-12-22.md).  
**Интеграционная ветка:** `integration/repository-stabilization`.

## Текущее положение

Срез GitHub 22.12.2026, 20:00 UTC содержит 116 веток и 89 открытых Pull Request. Все 89 PR находятся в Draft. Все ветки, возвращённые GitHub, имеют `protected: false`. Следовательно, ни один из этих PR не следует считать принятым.

Ветка `integration/repository-stabilization` создана отдельно от `main`, на базе `integration/settlement-planner` (commit `2620490038a6b901f6370f4d97f9955421fb6f30`). Выбор базы сохраняет существующие WorldGen, Core и settlement planner на время стабилизации. Это не означает, что содержимое базы уже прошло полную приёмку.

## Порядок согласования

1. Сначала сверять текущие SHA base/head и PR: карта зависимостей фиксирует снимок, который может устареть при новых push.
2. Проверять общий diff и пересечения файлов, особенно `TherianPlugin`, `plugin.yml`, Gradle scripts, WorldGen exporter, catalog и runtime placement.
3. Интегрировать только логически неделимый набор изменений с успешными unit/contract tests.
4. Запускать интеграционные проверки после каждого принятого PR.
5. Зависимый PR не принимать до проверки его base-ветки.
6. Не переносить альтернативные генераторы, форматы координат и планов без сравнения семантики и миграционного теста.
7. Не удалять ветки без compare, проверки уникальных файлов и согласования владельца.
8. Не менять `main` напрямую. Переносить проверенную интеграционную основу через отдельный PR после release acceptance.

## Владение данными

- WorldGen Core — единственный владелец heightmap, hydrology, biome data, coordinate mapping и terrain bundle.
- Settlements — потребитель bounded TerrainCell window; он не создаёт альтернативные природные слои.
- Building Catalog — единый источник archetypes и footprint dimensions.
- `tools/worldgen/settlements/planner.py` — канонический terrain-aware planner.
- `tools/worldgen/structures/plan_settlement.py` — legacy sampled planner. Его документ имеет отдельный `schema_id` и не является входом для runtime placement.
- Core/ProfileService — единственный владелец сериализованного профиля игрока.
- UI только отображает snapshot и передаёт действия в Core services.
- Operations backup/restore должен оставаться независимым от игровых данных и не получать секреты в репозиторий.

## Критерии приёмки

- Корневая Gradle-сборка компилирует и тестирует все три Paper-модуля на Java 21.
- Python unit/contract tests проходят.
- Paper smoke test выполняется на Paper 1.21.11.
- Для WorldGen/Settlements один и тот же bundle и plan проходят генерацию чанков и размещение в изолированном тестовом мире.
- Для backup выполнен реальный restore drill на отдельном staging.
- Для визуально значимых изменений проведена проверка обычным клиентом Minecraft Java 1.21.11.

## GitHub branch protection

Точные требуемые правила описаны в [GITHUB_BRANCH_PROTECTION.md](GITHUB_BRANCH_PROTECTION.md). GitHub branches API возвращает `protected: false`; endpoint чтения подробной branch protection/rulesets в этой сессии отвечает 403, а инструмента записи rulesets нет; поэтому включение защиты нужно подтвердить владельцу репозитория в Settings → Rules → Rulesets.


## WorldGen / Structures runtime acceptance

Для первой интеграционной проверки выбран runtime placement implementation из PR #22; PR #16 не объединяется параллельно. Ветка стабилизации содержит портированную копию runtime service и command, parser принимает только canonical settlement schema v2. Canonical planner теперь включает road elevations, а TerrainCell adapter исключает деревья и clearance вокруг них из buildable area.

Workflow связывает plan с точным terrain bundle SHA, проверяет SHA в логе Paper, размещает plan в мире `therian`, проверяет каждый schematic block и после shutdown сверяет progress checkpoint и сохранённые region files. Это ожидаемое доказательство; пока workflow не завершился успешно, нельзя заявлять, что runtime placement проверен.


## Последнее расширение интеграции

В `integration/repository-stabilization` портированы WorldGen integrity/pin changes (#77/#86/#88), road endpoint contract (#79), alternate plaza entrances (#84) и strict planner input validation (#87). Исходные ветки и PR не изменялись. Портирование подтверждено чтением содержимого GitHub и commit SHA; запуск unit tests/Paper ещё ожидает доступного Actions runner.


## Portирование settlement runtime v2 в общую интеграционную ветку — 2026-12-22

Отдельная ветка `integration/settlement-runtime-v2` и её Draft PR #93 оставлены нетронутыми. Их runtime-цепочка PR #40 → #61 → #62 → #64 → #65 → #67 → #70 → #73 → #79 → #81 → #84 → #87 → #90 изучена и последовательно перенесена в `integration/repository-stabilization`.

Перенесены:
- bounded no-follow schematic reader `SchematicFiles` с лимитом 32 MiB compressed, 8 MiB decompressed на схему и 32 MiB cumulative per build;
- безопасная фильтрация списка схем, проверка корневых директорий и запрет symlink для schematic/plan paths;
- fail-closed checkpoint classes `SettlementCheckpointFile` и `SettlementProgressRecord`, bounded no-follow чтение плана/checkpoint и atomic checkpoint replacement;
- reuse clipboard per unique schematic, полный Bukkit BlockData verification, запрет entity paste и bounded scheduled placement;
- road contract, strict planner integer validation, альтернативные входы площади и запрет мостов;
- PR #94: резервирование всего внутреннего квадрата площади, чтобы дороги подходили только снаружи и завершались в выбранной perimeter cell.

В общей ветке сохранены дополнительные проверки, которых не было в исходной runtime-ветке: `schema_id`, `site_radius` 12–512, независимая проверка радиуса каждого footprint/road cell и запрет пересечения дорог с footprints на стороне Paper runtime.

WorldGen-файлы из этой runtime-ветки не копировались поверх уже интегрированной более строгой реализации. В общей ветке оставлены bounded bundle reader, checksum sidecar и per-world bundle pin из PR #77/#86/#88; это предотвращает смешивание чанков разных версий terrain bundle.

PR #95 (общий Bukkit thread guard) пока не переносился: его diff зависит от более широкой Core/skills/profile UI цепочки, которой в текущей интеграционной ветке ещё нет. Частичный перенос helper без всей цепочки создал бы несовместимые ссылки и не дал бы полного доказательства. Сначала нужно интегрировать Core progression chain и затем перенести единый guard целиком.

Ни один исходный PR или чужая ветка не переписывались. Перенос кода не равен прохождению тестов: GitHub Actions по-прежнему не назначает runner, а Paper runtime и визуальная приёмка остаются pending.


## Дополнительное обновление runtime-кандидата

В `integration/repository-stabilization` перенесены bounded schematic reader, no-follow plan/checkpoint reads, atomic checkpoint helper, fail-closed progress validation, per-build clipboard cache, decompressed-size limits и полная Bukkit BlockData verification из цепочки settlement runtime v2. Planner дополнен резервированием внутренней площади: дороги идут снаружи и заканчиваются только в выбранной точке периметра. Paper runtime независимо перепроверяет `schema_id`, `site_radius`, footprint и road geometry.

Исходная ветка `integration/settlement-runtime-v2` и PR #93 не переписывались. PR #95 (общий Bukkit thread guard) отложен до переноса полной Core/skills/profile UI цепочки. Автоматическая и Paper runtime-проверка всё ещё pending из-за отсутствия GitHub Actions runner.

## Сверка веток и PR — 22.12.2026, 20:00 UTC

- GitHub branch search: 116 веток (100 в первой странице и 16 во второй; третья страница пуста).
- GitHub PR search: 89 открытых PR; все 89 имеют `draft=true`.
- PR #96 (`fix/strict-settlement-site-metadata`) не объединялся. Его независимые исправления перенесены в канонический planner: runtime-совместимый `site.id`, строгий список `allowed_biomes`, проверка метаданных до загрузки terrain, валидация ответа A* по endpoint/terrain/непрерывности/повторам/blocked cells/bridge policy.
- PR #101 (`fix/runtime-reject-plaza-transit`) не объединялся и не переносился: `SettlementRoadContract` интеграционной ветки уже отвергает промежуточные точки внутри квадрата площади и требует завершение на perimeter.
- PR #100 (`fix/profile-menu-stale-callback-guard`) оставлен в цепочке после #98. Не переносить guard отдельно от полного Core/Profile GUI dependency chain.
- Новый commit после исправления symlink-ancestor path создал workflow runs `51117858031` и `51117857986`; у всех пяти jobs `steps=[]`. CI не исполнил Gradle, Python tests или Paper runtime.
