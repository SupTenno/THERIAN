# THERIAN — матрица интеграции веток

**Снимок GitHub:** 2026-12-22. Состояния и SHA необходимо обновлять перед каждым merge. Документ не объединяет исходные ветки.

## Текущий интеграционный срез

В `integration/platform-unified-baseline` выборочно сведены:
- Core RPG исходники из `ui/connected-rpg-screens` и lifecycle guard из PR #149;
- storage/journal изменения и тесты из PR #136;
- callback error-handling изменения из PR #138;
- актуальная WorldGen hardening цепочка с base `integration/worldgen-overworld-only-guard`;
- единый Gradle composite build и общий version catalog.

Это интеграционный срез в отдельной ветке, а не merge исходных PR. Ни один исходный PR не закрыт и не объединён. Корневой build и полный runtime ещё ожидают CI.

## 1. Почему нельзя делать общий merge сейчас

У репозитория есть несколько самостоятельных потоков, которые разошлись по истории. GitHub compare на текущих refs показал:

| Base | Head | Ahead | Behind | Статус |
|---|---|---:|---:|---|
| `integration/worldgen-shared-architecture` | `ui/connected-rpg-screens` | 453 | 153 | diverged |
| `integration/worldgen-shared-architecture` | `world/worldgen-acceptance-and-runtime` | 490 | 55 | diverged |
| `integration/worldgen-shared-architecture` | `integration/worldgen-loader-hardening` | 1 | 0 | ahead |
| `integration/worldgen-shared-architecture` | `integration/settlement-runtime-v2` | 244 | 55 | diverged |
| `feature/settlements-generation` | `integration/worldgen-shared-architecture` | 15 | 11 | diverged |

Ahead/behind — это разница истории коммитов, а не количество файлов и не оценка готовности. `mergeable=true` не подтверждает совместимость схем данных или поведения runtime.

## 2. Поток THERIAN Core / RPG

| Ветка / PR | Роль | Текущий вывод |
|---|---|---|
| `ui/connected-rpg-screens` | Наиболее развитая из проверенных веток Core: профили, навыки, mastery, боевые сервисы, training transactions, UI | Отдельная база RPG Core; содержит единственный Core plugin, не набор самостоятельных RPG-плагинов |
| PR #149 `fix/startup-and-shutdown-guards-v1` | Lifecycle guard для Core | 1 коммит поверх `ui/connected-rpg-screens`; Draft, не слит |
| PR #138 `fix/persistence-callback-error-logging-v2` | Логирование ошибок persistence callbacks | Основан на RPG Core цепочке; проверять в той же линии |
| PR #136 `fix/storage-path-instance-locks-v2` | Изоляция экземпляров storage/journal | Отдельный Core fix; не переносить без проверки текущего ProfileStorage |

Правило интеграции: сохранять Core как одного владельца профиля и RPG-доменов. Переносить исправления в актуальную Core base небольшими PR. Не заменять целиком Core из `integration/worldgen-shared-architecture` ранним вариантом или наоборот. Обязательны schema v1→v2 tests и reconnect/shutdown regression tests.

## 3. Поток WorldGen

| Ветка / PR | Роль | Текущий вывод |
|---|---|---|
| PR #12 `integration/worldgen-shared-architecture` | Контракт интеграции WorldGen и поселений | Изменяет документ `world-generation/INTEGRATION_CONTRACT.md`; сам по себе не объединяет runtime |
| PR #48 `fix/worldgen-coordinate-contract` | Первичная спецификация LOCAL_XZ и MINECRAFT_BLOCK_XZ | Документальный контракт |
| PR #113 `integration/worldgen-loader-hardening` | Перенос coordinate contract и hardening цепочки loader | 1 коммит поверх shared architecture; Draft |
| PR #117–#152 | Последовательные исправления WorldGen: generator ID, file safety, sidecar, pin, bundle validation, spawn, height limits, environment guard | Идут цепочкой интеграционных веток; проверять в порядке base → head, а не cherry-pick произвольных верхних PR |
| PR #17 `world/worldgen-acceptance-and-runtime` | Acceptance/runtime проверки WorldGen | Основан на `integration/worldgen-heightmap-fix`; история разошлась с shared architecture (490 ahead / 55 behind). Не переносить ветку целиком |

Правило интеграции: один exporter `build_cells()`, один Java loader, один Paper ChunkGenerator. Исправления из PR #17 переносить выборочно после сравнения с более поздней loader-hardening цепочкой. Не создавать второй формат bundle или второй runtime generator.

## 4. Поток поселений и размещения

| Ветка / PR | Роль | Текущий вывод |
|---|---|---|
| `feature/settlements-generation` | Исходная ветка settlement generation | Имеет историю, отличную от shared architecture |
| `integration/settlement-runtime-v2` / PR #93 | Runtime v2 и карта интеграции | Diverged относительно shared architecture; не считать автоматически включённым в текущую WorldGen base |
| PR #96, #101, #102, #115 | Проверка metadata, plaza transit, checkpoint, radius | Нужны в согласованной runtime chain; не переносить по одному без проверки общих контрактов |
| PR #69 и последующие settlement fixes | Placement ledger, footprint, road endpoints, progress validation | Проверять, что ledger key, plan schema и retry/recovery согласованы |
| PR #106 | Карта follow-up веток | Документация, не реализация runtime |

Site planner и structure planner — разные уровни: первый оценивает площадку и маршрут, второй раскладывает здания внутри площадки. Не удалять один как «дубликат» другого. Однако каталоги archetypes/IDs должны иметь единственный источник.

## 5. Безопасный порядок интеграции

1. Принять и проверить root build orchestration + shared version catalog из текущей ветки.
2. Выбрать одну Core base. Рекомендуемая кандидатура — `ui/connected-rpg-screens`, но только после сборки, unit tests, Paper smoke test и переноса актуальных Core fixes.
3. Выбрать одну WorldGen base. Использовать `integration/worldgen-shared-architecture` как основу контрактов; последовательно включать PR #113 и downstream hardening chain.
4. Переносить acceptance tests из PR #17 выборочно в актуальную WorldGen base, сохраняя уникальные проверки и не возвращая устаревшие реализации.
5. Свести settlement runtime к согласованным coordinate/fingerprint/placement-ledger contracts.
6. Выполнить общий build и единый Paper 1.21.11 runtime smoke test с Core + WorldGen + Structures + точным WorldEdit.
7. Только после этого менять integration base и рассматривать объединение в `main`.

## 6. Запреты

- Не выполнять массовый merge всех веток или PR «потому что mergeable».
- Не force-push в чужие ветки.
- Не заменять файлы с чужой ответственностью без согласования.
- Не переносить целую ветку при расхождении истории в сотни коммитов.
- Не считать документационный PR доказательством runtime-интеграции.
- Не объявлять единый сервер готовым, пока все три плагина не проверены вместе на Paper 1.21.11.
