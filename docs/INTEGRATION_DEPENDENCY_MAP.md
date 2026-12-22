# THERIAN — карта зависимостей интеграции
| #93 | `integration/settlement-runtime-v2` → `docs/current-settlement-runtime-compatibility` | Документация отдельной runtime candidate ветки; runtime safeguards выборочно портированы в integration |


**Срез GitHub:** 22.12.2026, после последней сверки GitHub refs.  
**Интеграционная ветка:** `integration/repository-stabilization`.  
**База новой ветки:** `integration/settlement-planner` на commit `2620490038a6b901f6370f4d97f9955421fb6f30`.  
**Смысл стрелки:** `A → B` означает, что PR с веткой B направлен в A (A — базовая ветка, B — зависимый head). Сначала проверяется и интегрируется A, затем B.

## Снимок состояния

- 116 веток; все проверенные ранее refs имели `protected: false` (актуальное чтение branch protection по-прежнему ограничено правами API).
- 89 открытых Pull Request; все 89 находятся в Draft.
- Ни один из этих PR не считается принятым или готовым к merge.
- `main` содержит только минимальный корневой каркас; основная разработка находится в feature/integration ветках.
- Новая интеграционная ветка создана от наиболее полной на момент снимка ветки `integration/settlement-planner`, где уже присутствуют Core, WorldGen, Structures и terrain-aware planner. Это рабочая база для последовательной приёмки, а не утверждение, что все подсистемы уже согласованы.

## Карта PR и зависимостей

### 1. Базовая география и серверная основа

| Порядок | PR | Base → head | Назначение |
|---:|---:|---|---|
| 1 | #1 | `main` → `world/foundation-and-templates` | Базовая география, карты и шаблоны мира |
| 2 | #2 | `world/foundation-and-templates` → `world/surface-first-rebuild` | Surface-first terrain; требует трёхстороннего разрешения конфликта GeoJSON |
| 3 | #3 | `world/foundation-and-templates` → `world/detailed-world-atlas` | Детальный атлас и архитектурные архетипы; переносить уникальные данные, не второй генератор |
| 4 | #4 | `world/surface-first-rebuild` → `server/paper-rpg-1.21.11` | Первоначальная серверная основа и Paper 1.21.11 |
| 5 | #5 | `server/paper-rpg-1.21.11` → `docs/project-start-readiness` | Документация старта и CI |
| 6 | #6 | `docs/project-start-readiness` → `server/core-foundation-hardening` | Укрепление Core/Profile |
| 7 | #7 | `docs/project-start-readiness` → `world/generation-pipeline-hardening` | WorldGen и Structures |
| 8 | #83 | `main` → `docs/main-readme-accuracy` | README main соответствует реальному дереву файлов |

PR #2 и #3 — параллельные ветви от географической основы. Их нельзя сливать друг поверх друга без сравнения общих карт и генераторов. PR #4 зависит от PR #2. PR #6 и #7 развиваются от общей точки старта, но не заменяют друг друга.

### 2. WorldGen и поселения

| PR | Base → head | Назначение / условие приёмки |
|---:|---|---|
| #10 | `world/generation-pipeline-hardening` → `feature/settlements-generation` | Terrain-aware planner; сверить с Core terrain contract |
| #12 | `feature/settlements-generation` → `integration/worldgen-shared-architecture` | Общий контракт WorldGen/Settlements |
| #13 | `world/generation-pipeline-hardening` → `integration/worldgen-heightmap-fix` | Исправления высот и bundle; нужны совместные fixtures |
| #14 | `integration/worldgen-heightmap-fix` → `integration/settlement-planner` | Подключение планировщика к каноническому terrain |
| #17 | `integration/worldgen-heightmap-fix` → `world/worldgen-acceptance-and-runtime` | Paper runtime acceptance |
| #16 | `integration/settlement-planner` → `feature/settlement-placement-runtime` | Runtime размещение поселений |
| #22 | `integration/settlement-planner` → `feature/settlement-runtime-placement` | Выбранный runtime placement candidate, портирован в integration; исходный PR остаётся Draft |
| #69 | `feature/settlement-placement-runtime` → `fix/settlement-placement-ledger` | Дополнительный ledger для альтернативной реализации PR #16 |
| #80 | `fix/settlement-placement-ledger` → `fix/settlement-plaza-route-fallback-current` | Актуальный fallback входа дороги к площади |
| #60 | `fix/settlement-planner-integer-coordinates` → `fix/settlement-planner-scalar-validation` | Проверка числовых параметров планировщика |
| #40 | `feature/settlement-runtime-placement` → `fix/settlement-progress-validation-current` | Проверка checkpoint/resume |
| #43 | `integration/settlement-planner` → `perf/settlement-water-distance-index` | Оптимизация поля расстояния до воды |
| #48 | `integration/worldgen-shared-architecture` → `fix/worldgen-coordinate-contract` | Координатный контракт |
| #51 | `integration/worldgen-shared-architecture` → `fix/settlement-planner-sample-validation` | Проверка входных terrain samples |
| #53 | `fix/settlement-progress-validation-current` → `fix/settlement-runtime-road-endpoints` | Проверка соединения дорог со входами и площадью |
| #56 | `fix/settlement-progress-validation-current` → `fix/settlement-planner-integer-coordinates` | Запрет дробных/boolean координат |
| #61 | `fix/settlement-progress-validation-current` → `fix/settlement-block-state-verification` | Проверка block states после вставки схем |
| #62 | `fix/settlement-block-state-verification` → `fix/settlement-footprint-loop-overflow` | Защита циклов footprint от переполнения |
| #64 | `fix/settlement-footprint-loop-overflow` → `perf/settlement-schematic-cache` | Кэш clipboard в рамках одного build |
| #65 | `perf/settlement-schematic-cache` → `fix/disable-schematic-entity-paste` | Запрет копирования непроверенных entities |
| #67 | `fix/disable-schematic-entity-paste` → `fix/manual-paste-coordinate-overflow` | Защита координат ручной вставки |
| #70 | `fix/manual-paste-coordinate-overflow` → `fix/schematic-validator-file-safety` | Безопасность чтения/валидации файлов схем |
| #73 | `fix/schematic-validator-file-safety` → `fix/schematic-decompression-limits` | Ограничение распакованного объёма схем |
| #79 | `fix/schematic-decompression-limits` → `fix/settlement-road-contract-runtime-stack` | Восстановление проверки road endpoint в runtime placement |
| #81 | `fix/settlement-road-contract-runtime-stack` → `fix/schematic-list-valid-paths` | Выдавать только пригодные schematic assets |
| #84 | `fix/schematic-list-valid-paths` → `feat/settlement-alternate-plaza-entries-v2` | Альтернативные входы площади в v2 planner |
| #87 | `feat/settlement-alternate-plaza-entries-v2` → `fix/strict-settlement-planner-v2-inputs` | Строгая валидация входных данных planner v2; портировано в integration |
| #96 | `fix/strict-settlement-planner-v2-inputs` → `fix/strict-settlement-site-metadata` | Строгая валидация site metadata до planning; изменения planner портированы в integration |
| #101 | `fix/strict-settlement-site-metadata` → `fix/runtime-reject-plaza-transit` | Запрет транзита дороги через площадь на Paper runtime; такой контракт уже присутствует в integration, отдельный перенос не требуется |
| #94 | `fix/strict-settlement-planner-v2-inputs` → `fix/plaza-route-approach-v2` | Не пропускать дороги через внутреннюю площадь; портировано в integration |
| #90 | `fix/strict-settlement-planner-v2-inputs` → `docs/current-settlement-runtime-compatibility` | Документация синхронизации planner v2 с Paper runtime
| #77 | `world/worldgen-acceptance-and-runtime` → `fix/worldgen-sidecar-bounded-read` | Ограничение sidecar, атомарный pin digest мира; портировано в integration |
| #88 | `world/worldgen-acceptance-and-runtime` → `fix/worldgen-bundle-descriptor-size-check` | Проверять размер bundle по открытому file descriptor; портировано в integration |
| #86 | `world/worldgen-acceptance-and-runtime` → `fix/worldgen-generator-id-validation-order` | Отклонять неизвестный generator ID до чтения bundle; портировано в integration |

**Правило интеграции:** единственный владелец природных данных — WorldGen Core. Settlements потребляет bounded window через адаптер и не создаёт собственные heightmap, hydrology, biome map или terrain bundle. Канонический planner — `tools/worldgen/settlements/planner.py`; старый sampled planner — legacy-вход, не альтернативный источник runtime-планов. Общие archetypes и footprint dimensions читаются из `world-generation/structures/catalog/buildings.json`.

**Порядок приёмки:** #7 → #10/#12/#13 → #14 → #17 и единая координатная/входная валидация (#48/#51) → planner performance (#43) → placement runtime (#22 выбран как первый кандидат; #16 остаётся альтернативой) → checkpoint/road/coordinate fixes (#40/#53/#56). Нельзя одновременно принимать две реализации placement.

### 3. Core, RPG, NPC и интерфейсы

| PR | Base → head | Назначение / условие приёмки |
|---:|---|---|
| #8 | `server/paper-rpg-1.21.11` → `server/skill-training-foundation` | Первичная система обучения навыкам |
| #11 | `server/core-foundation-hardening` → `integration/core-skills-foundation` | Интеграция навыков в Core |
| #19 | `integration/core-skills-foundation` → `server/character-progression-foundation` | Характеристики и прогрессия |
| #29 | `integration/core-skills-foundation` → `fix/skill-registry-prerequisite-validation` | Валидация ссылок prerequisite |
| #30 | `integration/core-skills-foundation` → `perf/weapon-mastery-batched-persistence` | Пакетное сохранение мастерства |
| #32 | `integration/core-skills-foundation` → `audit/rpg-systems-implementation` | Аудит реализации RPG |
| #35 | `server/character-progression-foundation` → `fix/combat-hostile-target-policy` | Допустимые боевые цели |
| #37 | `server/character-progression-foundation` → `fix/profile-menu-stale-session` | Защита от stale session |
| #38 | `server/character-progression-foundation` → `server/npc-dialogue-foundation` | Каталог NPC и диалоги |
| #39 | `server/character-progression-foundation` → `fix/equipment-stat-overflow` | Переполнение характеристик экипировки |
| #41 | `fix/equipment-stat-overflow` → `fix/item-api-thread-safety` | Main-thread access для item/equipment API |
| #42 | `fix/combat-hostile-target-policy` → `fix/custom-weapon-mastery-family` | Связь custom items и weapon mastery |
| #44 | `fix/combat-hostile-target-policy` → `fix/skill-cast-request-deduplication` | Дедупликация запросов применения |
| #45 | `fix/combat-hostile-target-policy` → `fix/skill-interaction-cancellation` | Уважать отмену событий |
| #50 | `fix/skill-interaction-cancellation` → `fix/skill-prerequisite-graph-current-core` | Валидация графа навыков до старта профилей |
| #55 | `fix/skill-prerequisite-graph-current-core` → `fix/skill-resource-refund-on-disable` | Возврат зарезервированного ресурса |
| #57 | `fix/skill-resource-refund-on-disable` → `fix/skill-cast-dedup-on-resource-fix` | Дедупликация после resource refund |
| #68 | `fix/summon-persistence-and-expiry` → `fix/projectile-mastery-source-item` | Mastery из фактического projectile launch item |
| #72 | `fix/projectile-mastery-source-item` → `fix/skill-cooldown-after-accepted-damage` | Cooldown списывается только при принятом уроне |
| #75 | `fix/skill-cooldown-after-accepted-damage` → `fix/weapon-mastery-profile-ready-gate` | Дождаться READY профиля до начисления mastery |
| #78 | `fix/weapon-mastery-profile-ready-gate` → `fix/mentor-requirement-preview` | Показывать полные требования навыка в меню наставника |
| #82 | `fix/mentor-requirement-preview` → `fix/item-catalog-root-symlink-check` | Запрет symlink в корне item catalogue |
| #85 | `fix/item-catalog-root-symlink-check` → `fix/shared-path-symlink-policy` | Общая проверка symlink для storage paths |
| #89 | `fix/shared-path-symlink-policy` → `fix/skill-bukkit-thread-guards` | Запрет асинхронного доступа к Bukkit из skill handlers |
| #91 | `fix/skill-bukkit-thread-guards` → `fix/profile-menu-click-safety` | Защита действий в меню профиля от некорректных inventory clicks |
| #92 | `fix/profile-menu-click-safety` → `fix/mentor-menu-click-filter` | Запрет случайных покупок навыков от нестандартных кликов
| #97 | `fix/shared-bukkit-thread-guard` → `fix/mentor-menu-pagination` | Пагинация каталога навыков наставника без усечения |
| #98 | `fix/mentor-menu-pagination` → `fix/mentor-shutdown-thread-guard` | Проверка main-thread guard при shutdown наставника |
| #100 | `fix/mentor-shutdown-thread-guard` → `fix/profile-menu-stale-callback-guard` | Не применять устаревшие GUI callbacks после rejoin/смены окна; зависит от Core/UI цепочки |
| #95 | `fix/mentor-menu-click-filter` → `fix/shared-bukkit-thread-guard` | Единый main-thread guard для skill, scroll, mentor и profile UI API; отложено до интеграции Core цепочки |
| #66 | `fix/custom-weapon-family-integrated-chain` → `fix/summon-persistence-and-expiry` | Временные summons и cleanup при restart/scheduler failure |
| #63 | `fix/equipment-safety-on-skill-chain` → `fix/custom-weapon-family-integrated-chain` | Custom weapon families и equipment safety в боевой цепочке |
| #59 | `fix/skill-cast-dedup-on-resource-fix` → `fix/equipment-safety-on-skill-chain` | Та же head-ветка, что #63, но другая base; сравнить PR diffs и выбрать одну цепочку
| #15 | `server/core-foundation-hardening` → `server/rpg-interface-foundation` | Первый экран персонажа |
| #18 | `server/rpg-interface-foundation` → `ui/unified-interface-foundation` | Общая навигация меню |
| #21 | `integration/core-skills-foundation` → `ui/connected-rpg-screens` | Подключение экранов к RPG services |
| #36 | `server/character-progression-foundation` → `integration/core-progression-ui-current` | Меню на актуальном Core |
| #49 | `integration/core-progression-ui-current` → `fix/ui-stale-attribute-refresh` | Защита от устаревшего GUI refresh |
| #31 | `server/core-foundation-hardening` → `design/item-economy-domain-contract` | Контракт предметов и экономики |
| #34 | `server/core-foundation-hardening` → `design/world-location-integration-contract` | Контракт локаций и территорий |

**Правило интеграции:** сначала один актуальный Core/ProfileService, затем skills/progression, затем предметы/equipment/combat/NPC и только после этого GUI. Изменения `TherianPlugin`, `plugin.yml`, команд и bootstrap особенно конфликтны: их интегрирует один ответственный за Core.

### 4. Операции, сборка ресурсов и исследование
| #99 | `docs/project-start-readiness` → `research/rpg-server-systems-segment-deps` | Исследование зависимостей физических сегментов торговых маршрутов |


| PR | Base → head | Назначение / условие приёмки |
|---:|---|---|
| #9 | `docs/project-start-readiness` → `research/rpg-server-systems` | Исследовательский материал, не runtime-код |
| #20 | `world/lore-and-geography-tz2` → `content/worldbuilding-parallel-track` | Контент мира; отдельный трек без изменения WorldGen contracts |
| #26 | `ui/connected-rpg-screens` → `feature/resource-pack-build-pipeline` | Сборка Resource Pack |
| #28 | `server/paper-rpg-1.21.11` → `ops/server-operations-foundation` | Offline backup/diagnostics foundation |
| #33 | `server/paper-rpg-1.21.11` → `ops/deployment-and-rollback-runbook` | Развёртывание и rollback |
| #58 | `fix/settlement-progress-validation-current` → `docs/settlement-runtime-compatibility` | Документация совместимости runtime размещения |
## Ветки без отдельного открытого PR на момент снимка

Их нельзя удалять автоматически: они могут содержать незапрошенные изменения, актуальные фиксы или экспериментальные материалы. Перед закрытием/удалением требуется compare с интеграционной веткой и проверка уникальных файлов.

- `audit/technical-foundation`
- `fix/close-backup-zip-stream`
- `fix/close-backup-zip-stream-current`
- `fix/deployment-portable-paths`
- `fix/deployment-runbook-links`
- `fix/settlement-plan-bounded-read`
- `fix/settlement-plaza-route-fallback`
- `fix/settlement-progress-validation`
- `fix/settlement-progress-validation-v2`
- `fix/skill-menu-slot-layout`
- `fix/ui-close-invalidates-menu-load`
- `fix/worldgen-pin-atomic-publish`
- `fix/worldgen-pin-atomic-publish-current`
- `fix/worldgen-coordinate-contract-v2`
- `integration/core-progression-ui`
- `integration/repository-stabilization`
- `main`
- `ops/backup-stream-ownership-fix`
- `ops/backup-stream-ownership-fix-v2`
- `ops/backup-stream-ownership-fix-v3`
- `ops/deployment-artifact-tree-fix`
- `ops/restore-delay-parent-creation`
- `research/ranobe-to-worldgen`
- `tmp/schematic-decompression-rebase`
- `world/lore-and-geography-tz2`
- `world/minecraft-buildable-terrain`

## Очередь интеграции

1. Обновить карту SHA/PR по GitHub API; сверка 22.12.2026: 116 веток и 89 открытых Draft PR.
2. Интегрировать корневую сборку и quality gates в `integration/repository-stabilization`.
3. Принимать Core/WorldGen только через отдельные PR с привязкой к конкретному head SHA.
4. Для каждого PR выполнять compare, review diff, тесты и проверку файлов-владельцев.
5. После успешного CI переносить один PR/логически неделимую группу; после каждого merge повторно запускать все интеграционные проверки.
6. Не принимать следующий зависимый PR, пока его базовая ветка не принята и не проверена.
7. `main` обновлять только из проверенной интеграционной ветки после release acceptance.

## Условия допуска изменения

- Нет конфликтов форматов/координат и дублирующих владельцев данных.
- Gradle multi-project build проходит на Java 21 / Gradle 8.14.3.
- Python unit/contract tests проходят.
- Для Paper-кода проходит smoke test на Paper 1.21.11.
- Для WorldGen/Settlements проходит один end-to-end fixture и runtime acceptance в тестовом мире.
- Backup/restore проходит staging drill.
- Ручная визуальная проверка обязательна для результата генерации мира и размещённых построек.

Этот файл — карта зависимостей, а не разрешение на автоматическое объединение PR.



## Решение по runtime placement в интеграционной ветке

Для первой end-to-end проверки выбран кодовый вариант из PR #22 (`feature/settlement-runtime-placement`): `SettlementBuildService` + `therianstructures build`. Его parser теперь принимает только `schema_id=therian:settlement-plan`, `schema_version=2` и требует `road_elevations`. PR #16 остаётся альтернативой для сравнения и не копируется параллельно. Сам PR #22 остаётся Draft; его исходная ветка не изменялась.

В интеграционной ветке добавлена runtime acceptance последовательность:

1. один NPZ source используется для exporter и planner;
2. planner сохраняет SHA-256 NPZ и точного `terrain.bundle` в plan metadata;
3. Paper WorldGen логирует SHA-256 реально загруженного bundle;
4. workflow сравнивает эти SHA;
5. Paper загружает те же schematics и canonical plan;
6. Structures размещает здания/дороги в world `therian`, проверяет блоки и сохраняет checkpoint;
7. workflow после остановки Paper сверяет plan hash, число зданий/дорог, complete checkpoint и region files.

Workflow подготовлен, но GitHub Actions jobs пока завершаются до первого шага: API возвращает `runner_id: 0`, пустой `runner_name` и `steps: []`. Поэтому это **план проверки, а не доказанный успешный результат**.

## Дополнительные принятые изменения из свежих PR

- PR #77: bounded SHA-256 sidecar reader, безопасная публикация world bundle pin и запрет смешивания чанков от разных версий bundle — перенесено в integration.
- PR #88: размер и SHA проверяются по одному открытому `FileChannel`, чтобы проверка размера не переключалась на другой файл после открытия — перенесено.
- PR #86: неизвестный generator ID отклоняется до чтения terrain bundle — перенесено, добавлен unit test.
- PR #79: Paper runtime проверяет начало дороги у входа здания, непрерывность маршрута и конечную точку на периметре площади — перенесено, добавлены unit tests.
- PR #84: planner проверяет до 16 детерминированных входов площади вместо отказа после одной заблокированной стороны — перенесено, добавлены unit tests.
- PR #87: координаты, границы и числовые параметры принимаются только как реальные целые JSON-числа; лимит зданий согласован с Paper runtime — перенесено, добавлены негативные tests.

Исходные ветки PR не переписывались. Перенос означает кодовую интеграцию в эту ветку, а не принятие или закрытие исходных PR.

## Повторная сверка GitHub — 22.12.2026, 17:00 UTC

- Ветка содержит 116 refs; открытых PR — 89, из них 89 Draft.
- PR #96: site metadata validation и проверка структуры ответа A* перенесены в канонический planner; исходная ветка PR не изменялась.
- PR #101: runtime запрет транзита через внутренность площади уже присутствует в `SettlementRoadContract` интеграционной ветки; отдельный перенос не выполнялся.
- PR #100: stale callback guard для Profile GUI оставлен в исходной цепочке #98; он не переносился без всей зависимости Core/UI.
- Дополнительная проверка CI для текущего push: jobs завершаются с failure до первого шага (`steps=[]`); тесты и Paper runtime не исполнялись.

## Core/Profile — повторная сверка 22.12.2026, 18:10 UTC

Текущий HEAD интеграционной ветки подтверждён: `684f48a88b80ef7f9b13b2d902586082f481dcbd`. В её дереве `ProfileStorage` остаётся на schema v1; `ProfileMenuService` отсутствует. Следовательно, Core/Profile progression из PR #19 и GUI нельзя считать интегрированными.

### Проверенные refs и зависимости

| PR | Head | Base | Состояние |
|---:|---|---|---|
| #19 | `server/character-progression-foundation` @ `e251ee489f15cd5eff5cc28f0fd264fe4b7d4a4c` | `integration/core-skills-foundation` @ `e486d183e72ee5a3238a6666838247203db07616` | Draft; schema v3, progression, items/equipment и profile GUI |
| #98 | `fix/mentor-shutdown-thread-guard` @ `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4` | `fix/mentor-menu-pagination` | Draft; зависит от полной Core/skills цепочки |
| #100 | `fix/profile-menu-stale-callback-guard` @ `f475b9db2fae8d7600248020c794a33615fcec3b` | старый base PR #98 @ `c2440ff13ad01c3577d3c405927c10355bbe0353` | Draft; 4 commits уникальны для PR #100, текущий PR #98 содержит ещё 12 commits; требуется сверка/rebase |

PR #19 нельзя вливать обычным merge в текущую интеграционную ветку: compare текущего HEAD с PR #19 head показывает diverged history (254 commits head-side и 508 commits base-side). Аналогично PR #19 base-ветка и текущая integration branch diverged (122/508 по compare между их актуальными heads). Нужен отдельный перенос неделимого Core/Profile набора с анализом файловых конфликтов и зависимостей, а не cherry-pick всей истории.

### Найденные follow-up проверки

1. В PR #19 `ProfileStorage.validateDirectory()` проверяет конечный каталог, но не все его родительские компоненты. `TherianPlugin.onEnable()` отдельно проверяет путь от data directory до storage directory, однако сам storage-класс не обеспечивает эквивалентную защиту при самостоятельном использовании. В существующем `ProfileStorageTest` есть проверка symlink самого каталога, но нет теста symlink-родителя. До приёмки добавить проверку всей цепочки и тесты для primary/backup.
2. В PR #100 `open()` и `close()` используют проверку исходного Player и Inventory. В `allocateAttribute()` callback проверяет только Player session, затем обновляет любой открытый в этот момент ProfileMenu. Захватить исходный Inventory и не обновлять другое/повторно открытое окно; добавить тест на смену окна во время распределения очка.
3. PR #100 основан на старом base PR #98. Compare current PR #98 head → PR #100 head: diverged (4 commits PR #100, 12 commits current PR #98); уникальное изменение текущей ветки PR #98 затрагивает `MentorListener`. Сначала синхронизировать базу, затем повторно проверить combined diff.

### CI

Для PR #19 head и PR #100 head проверки `validate` и `build-and-smoke-test` завершились failure. У всех четырёх jobs `steps=[]`; Gradle/JUnit и Paper runtime не стартовали. Это инфраструктурный no-runner симптом, не доказательство ошибки компиляции и не успешное прохождение тестов.

**Решение:** не переносить PR #19/#98/#100 частями в текущую ветку. Сначала сформировать согласованный Core/Profile baseline, затем применить thread/session guards и GUI fixes поверх него. Исходные PR и ветки оставить нетронутыми.

### Уточнение по более поздней Core-цепочке PR #98

Последующая проверка ветки `fix/mentor-shutdown-thread-guard` @ `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4` показала, что ряд замечаний к standalone PR #19 уже исправлен в последующих зависимых изменениях:

- добавлен `net.therian.core.storage.PathSafety`, который проверяет каждый существующий компонент абсолютного пути;
- `ProfileStorage`, `ItemCatalogLoader` и bootstrap используют общий path guard;
- `PathSafetyTest` проверяет symlink в ancestor и на конечном пути;
- `TherianPlugin.onDisable()` дожидается завершения ProfileService, затем закрывает scroll/mentor escrow на основном потоке даже при ошибке сохранения профиля.

Следовательно, gap из предыдущего раздела относится к HEAD PR #19 отдельно и **не является открытым дефектом ветки PR #98**. Интегрировать нужно согласованный набор PR #19 → последующие Core/skills fixes → #98, не переносить старую реализацию поверх новой и не дублировать PathSafety.

Сравнение PR #19 head → PR #98 head: PR #98 находится на 168 коммитов впереди; изменён широкий набор Core, items, combat, skills, storage и GUI файлов. Это ещё раз подтверждает, что PR #98 — более поздний интеграционный кандидат, но его нельзя автоматически вливать в сильно разошедшуюся settlement integration branch.

### PR #108 — дополнительная защита Profile GUI callbacks

22.12.2026 создан отдельный Draft PR #108: `fix/profile-attribute-callback-view-guard` @ `8c441785f79393d189586e22d97b3cf0784a6b8d` → `fix/mentor-shutdown-thread-guard` (base PR #98 HEAD `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4`). Он не меняет PR #98 и не направлен напрямую в integration.

PR #108 переносит stale-session/view guard на текущую Core/skills базу и закрывает пропуск PR #100: `allocateAttribute()` теперь захватывает исходный Inventory и до любых GUI-эффектов проверяет identity Player, identity Inventory и то, что профильное меню всё ещё открыто. Принятая операция ProfileService не отменяется при смене окна; отбрасывается только устаревший UI callback. `open()` и `close()` также используют исходный session/view guard. Добавлены `ProfileMenuRequestGuard` и четыре unit tests на идентичность сессии/инвентаря.

PR #108 изменяет только четыре файла: ProfileMenuService, новый guard, его тест и Core README. Он пересекается с PR #100 по ProfileMenuService и guard; **не интегрировать #100 и #108 одновременно**. Для этой задачи предпочтителен #108 как более полный вариант, но только после проверки текущего PR #98 base и успешного CI. Оба PR остаются Draft, ни один не принят.

### PR #112 — защита асинхронных ответов административных команд

Создан отдельный Draft PR #112: `fix/command-callback-session-guard` → `fix/mentor-shutdown-thread-guard`, базовый Core PR #98 HEAD `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4`.

Причина: в `TherianCommand` результаты `/therian xp` и `/therian points give` возвращались через UUID lookup без проверки исходного Player object. Если игрок отключился и вошёл снова до завершения сохранения, callback мог отправить старому действию ответ новому сеансу и открыть GUI без запроса нового игрока.

Исправление:
- захватывается исходный Player для XP и target Player для начисления очков;
- GUI/сообщения доставляются только если `Bukkit.getPlayer(UUID)` — тот же объект Player;
- ответ отправителю-командодателю проверяет текущую сессию Player и `plugin.isEnabled()`;
- проверки Bukkit выполняются только внутри задачи scheduler на основном потоке;
- добавлен независимый от Bukkit `CommandCallbackGuard` и unit test на тот же/новый/null объект.

PR #112 меняет только `TherianCommand`, helper и его тест; не пересекается по файлам с PR #108. Это отдельные последовательные кандидаты на базе PR #98, а не самостоятельные интеграции в settlement branch. После записи файлы и список PR повторно прочитаны. PR Draft, mergeable на момент первой проверки. CI run `51133617944` (build-and-smoke-test) был queued без runner; выполнение Gradle/JUnit/Paper пока не подтверждено.



## Follow-up: изоляция callbacks обучения навыкам после reconnect — PR #118

Создан отдельный Draft PR #118: `fix/skill-callback-session-isolation` → `fix/mentor-shutdown-thread-guard`, base PR #98 HEAD `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4`.

При проверке `MentorListener` обнаружено, что успешный callback безусловно вызывал `closeInventory()` для текущего игрока по UUID. Если исходный игрок отключился и вошёл снова, callback старой сессии мог закрыть новое окно уже переподключившегося игрока. При ошибке сохранения mentor/scroll callbacks также отправляли новому подключению сообщение о возврате ресурса, хотя возврат происходил в исходную сессию или в исходную точку мира.

Исправление в PR #118:
- добавлен Bukkit-независимый `SkillCallbackSessionGuard`, сравнивающий object identity исходной и текущей Player session;
- MentorListener закрывает окно и отправляет результат только исходной сессии;
- MentorListener и SkillScrollListener не отправляют сообщения о возврате новой сессии; ресурс возвращается исходному Player либо в записанную исходную локацию;
- добавлены три unit tests: исходная сессия, reconnect с новым объектом и null cases.

PR #118 меняет ровно четыре файла (два listener, helper и тест), не пересекается по файлам с PR #108/#112 и не меняет PR #98, main или integration. Все четыре файла перечитаны после записи; список changed files сверён с ожидаемым. PR остаётся Draft. Первоначальный ответ create PR показывал mergeable=false, повторное чтение PR подтвердило mergeable=true. На commit `1b41141547a0b1a66944fd0aecb945cc8c509902` workflow runs не обнаружены: тесты не исполнялись, Paper runtime не проверен.



Дополнение к PR #118 после расширенной проверки GUI (22.12.2026): callback наставника теперь также захватывает исходный top Inventory. Закрытие окна разрешается только при совпадении исходной Player session и исходного Inventory object; если игрок в той же сессии успел заменить окно, новое окно не закрывается. Guard test расширен проверками исходного/заменённого Inventory и другой сессии. Текущий head PR #118: `034fa635070d5447ffdbb56dd0b3e3cf22362b5c`, 4 changed files, 88 additions / 9 deletions; PR остаётся Draft, mergeable=true. Изменённые helper, MentorListener и тест повторно перечитаны с GitHub; полный PR diff проверен.


CI уточнение после последнего изменения PR #118: workflow run `51135456938` завершился failure; job `build-and-smoke-test` не содержит выполненных steps (Jobs API вернул пустой список). Это снова отсутствие фактического запуска Gradle/JUnit/Paper, а не подтверждённая ошибка исходников. PR остаётся Draft и mergeable=true.
