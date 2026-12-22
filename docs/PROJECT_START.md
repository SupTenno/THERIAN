# Начало работы над THERIAN

Этот документ — короткая точка входа для разработчика. Он фиксирует, что уже подготовлено, что реально проверено и что нельзя считать готовым.

## Целевая конфигурация

- Minecraft Java Edition 1.21.11.
- Paper 1.21.11.
- Java 21.
- Обычный клиент Minecraft Java без обязательных Fabric/Forge/NeoForge-модов.
- Игровая логика — серверные плагины; resource pack — только визуальные ресурсы и поддерживаемые vanilla-механизмы.

Эти решения закреплены в `DECISIONS.md` и не меняются без решения владельца проекта.

## С чего начинать

1. Прочитать [AGENTS.md](../AGENTS.md) и [CODEX_TASK.md](../CODEX_TASK.md). Первый задаёт правила работы, второй — общий объём и порядок задач.
2. Сверить [DECISIONS.md](../DECISIONS.md), [COMPATIBILITY.md](../COMPATIBILITY.md) и [QUALITY_GATES.md](../QUALITY_GATES.md). При конфликте не выбирать вариант молча.
3. Посмотреть [технический аудит](CODEX_AUDIT.md), [план согласования веток](BRANCH_RECONCILIATION.md) и актуальные CI-проверки. Старые записи в аудите являются историческими снимками; более поздние результаты приведены в дополнениях.
4. Для серверной работы открыть [архитектуру](../server/README.md), [дорожную карту](../server/ROADMAP.md), [THERIAN Core](../plugins/therian-core/README.md) и [Paper WorldGen](../plugins/therian-worldgen/README.md).
5. Для географии начать с [индекса документации мира](../world/21-world-documentation-master-index.md) и [реестра решений](../world/20-glossary-and-decision-register.md). Затем изучить [задание генерации](../world-generation/CODEX_BRIEF.md) и [статус генерации](../world-generation/STATUS.md).
6. Для клиентских ресурсов использовать только [resource-pack/](../resource-pack/README.md).
7. Перед изменениями выполнить проверки из раздела ниже и сохранить исходный статус.

## Проверки перед началом

Из корня репозитория:

```bash
python tools/ci/validate_repository.py
python tools/ci/validate_resource_pack.py
python -m compileall -q tools
python -m unittest discover -s tools/worldgen/tests -v
```

Для серверного ядра:

```bash
cd plugins/therian-core
gradle --no-daemon clean test build
```

Для генератора чанков:

```bash
gradle --no-daemon -p plugins/therian-worldgen clean test build
```

Для вставки архитектурных схем:

```bash
gradle --no-daemon -p plugins/therian-structures clean test build
```

Полный процесс генерации и проверки Paper-мира описан в [инструкции WorldGen](../plugins/therian-worldgen/README.md).

CI дополнительно проверяет запуск собранного JAR на отдельном Paper 1.21.11. Локальная сборка сама по себе не заменяет этот runtime-тест. После изменений повторяйте проверки, относящиеся к затронутой подсистеме.

## Текущее состояние основы

| Область | Статус |
|---|---|
| Целевая платформа | Зафиксирована |
| THERIAN Core | Начальный каркас профиля, опыта и команды; не полноценная RPG |
| Сборка и unit-тесты плагина | Проверены в CI |
| Запуск THERIAN Core на Paper 1.21.11 | Smoke test CI пройден на commit `e48e5d3` |
| Генератор чанков Paper 1.21.11 | Runtime CI пройден на commit `ffdc7a7`: проверены спавн, океан, река и озеро |
| Библиотека построек | 15 оригинальных Sponge v2 схем генерируются скриптом; импорт в клиенте ещё требует визуальной приёмки |
| Планировщик поселений | Детерминированный план хуторов/деревень/городов/фортов; проверяет уклон, водный буфер и footprint. Пока не связан с автоматическим runtime-размещением |
| THERIAN Structures | Отдельный Paper-плагин с WorldEdit API для ручной вставки схем; сборка ожидает CI, WorldEdit Bukkit 7.3.19 (Java 21) требуется на сервере |
| Географическая документация | Есть, часть данных остаётся draft/proposed |
| Генераторы рельефа и природных слоёв | Проходят автоматический QA в CI; добавлен Paper ChunkGenerator и bundle-exporter |
| Полноценное Minecraft-сохранение | Временный мир генерируется в Paper CI; постоянный save ещё не принят |
| Resource pack | Структура и metadata есть; игровые ассеты и готовый ZIP отсутствуют |
| RPG-системы | Большая часть ещё не реализована |

Статус «проверено в CI» не означает визуальную приёмку мира, готовность игрового контента или готовность сервера к публикации.

## Важное состояние Git-веток

- PR #1: `world/foundation-and-templates` → `main`; clean, Draft.
- PR #2: `world/surface-first-rebuild` → `world/foundation-and-templates`; dirty, Draft, отставание от base на 19 коммитов.
- PR #3: `world/detailed-world-atlas` → `world/foundation-and-templates`; clean, Draft, отставание от base на 19 коммитов.
- PR #4: `server/paper-rpg-1.21.11` → `world/surface-first-rebuild`; clean, Draft.
- PR #5: `docs/project-start-readiness` → `server/paper-rpg-1.21.11`; clean, Draft, repository-quality CI пройден.

PR #2 и #3 основаны на более старом общем предке. PR #2 конфликтует с текущей базовой веткой; PR #3 пока не конфликтует на уровне Git, но содержит альтернативную версию генератора, пересекающуюся с реализацией PR #2/#4. PR #4 включает направление PR #2, но не содержит уникальные материалы детального атласа PR #3.

Подробная матрица, несовместимые файлы и безопасный порядок интеграции записаны в [BRANCH_RECONCILIATION.md](BRANCH_RECONCILIATION.md). Не объединять PR и не переписывать существующие ветки автоматически.

## Географические ограничения

- Концепция мира включает семь континентов.
- Карта 1200 × 1200 — локальный прототип одного участка, а не глобальная карта мира.
- Контур, часть рек, регионов, политических границ и координат имеют черновой или предложенный статус.
- Не превращать гипотезы и приблизительные координаты в окончательную географию.
- Не удалять и не перезаписывать исходные материалы в `world/`, `world/maps/` и `tools/worldgen/`.
- Результаты генерации держать отдельно в `world-generation/output/` или временных каталогах.

## Что не входит в стартовую готовность

Не требуется считать проект неготовым только из-за отсутствия NPC, экономики, классов, боевой системы, готового города или готового resource pack: это будущие этапы. Но нельзя объявлять их реализованными, пока нет кода и проверок.

Первый практический этап разработки после согласования веток — завершение географического аудита входных данных и подготовка воспроизводимого процесса создания и проверки Minecraft-сохранения под Paper 1.21.11. Параллельно можно развивать THERIAN Core небольшими вертикальными срезами.


## Состояние объединения THERIAN Core и WorldGen — 22.12.2026

Сейчас ведётся отдельная staging-ветка `integration/core-worldgen-staging`. Она объединяет Core skills foundation, WorldGen acceptance, защиту world pin/path, безопасную инициализацию генератора, Paper environment guard и закреплённый CI toolchain. Это интеграционная площадка, а не готовый production release.

### Что действительно запускалось

- **THERIAN Core baseline:** Paper 1.21.11 smoke test прошёл в run `50869235072` на commit `e48e5d38`; дополнительный build + smoke test прошёл в run `51015812785` на commit `fe2ead95`. Проверялись сборка, запуск Paper, загрузка плагина и базовая команда. Это не доказывает работу всех новых skills/progression функций.
- **WorldGen baseline:** полный terrain bundle + Paper runtime acceptance прошёл в run `51010122016` на commit `ffdc7a7b`. Последующие изменения в WorldGen, включая новые проверки pin/path, entities/poi storage, generator environment и staging merge, этим запуском не покрыты.
- **Surface-first QA:** отдельная проверка исходного terrain pipeline прошла в run `50869234658`; она не заменяет Paper runtime acceptance.
- **Текущие PR:** последние Core, WorldGen и repository-quality jobs завершаются до первого шага с `runner_id=0`, пустым списком steps и без логов. Поэтому новые изменения пока не имеют полного CI подтверждения.

### Интеграционные правила

THERIAN Core и THERIANWorldGen остаются независимыми Paper-плагинами. Core владеет профилями и игровым прогрессом; WorldGen — terrain bundle, генератором чанков, биомами и world pin. Ни один плагин не должен требовать обязательной загрузки другого. Подробная граница зафиксирована в [CORE_WORLDGEN_BOUNDARIES.md](architecture/CORE_WORLDGEN_BOUNDARIES.md).

### Оставшиеся условия допуска

1. Восстановить назначение GitHub-hosted runners и получить реальные Gradle/JUnit/Paper jobs на текущем staging HEAD.
2. Завершить dependency locking и Gradle verification metadata: `paper-api:1.21.11-R0.1-SNAPSHOT` пока остаётся изменяемой зависимостью.
3. Выполнить единый Paper 1.21.11 acceptance с обоими JAR, проверкой профиля после перезапуска и `/therianworldgen verify`.
4. Согласовать отдельно стоящие ветки Core progression/UI и альтернативные WorldGen hardening branches до их интеграции.
5. Закрыть остаточный TOCTOU-риск Java NIO при одновременной злонамеренной подмене world container между проверкой родителя и созданием каталога.

Подробная карта веток, PR, CI и блокеров: [INTEGRATION_AUDIT_2026-12-22.md](INTEGRATION_AUDIT_2026-12-22.md).
