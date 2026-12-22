# THERIAN

THERIAN — проект RPG-сервера Minecraft Java Edition.

## Целевая платформа

- Minecraft Java Edition **1.21.11**.
- Серверное ядро **Paper 1.21.11**.
- Обычный клиент Minecraft Java; обязательные Fabric/Forge/NeoForge-моды не требуются.
- Игровая логика реализуется Paper-плагинами и совместимыми серверными инструментами.
- Resource pack отвечает за визуальные ресурсы, а не за произвольный исполняемый клиентский код.

## Главное задание Codex

[CODEX_TASK.md](CODEX_TASK.md) — основное техническое задание по всему репозиторию: аудит и исправление основы, THERIAN Core, RPG-системы, генерация мира, resource pack и тестирование.

Специализированное задание по созданию Minecraft-сохранения: [world-generation/CODEX_BRIEF.md](world-generation/CODEX_BRIEF.md).

## С чего начать

### Разработка и качество
- [Технический аудит репозитория](docs/CODEX_AUDIT.md)
- [Автоматическая проверка Markdown-ссылок и JSON](tools/ci/validate_repository.py)
- [Инструкции для ИИ-агентов](AGENTS.md)
- [Правила разработки с использованием ИИ](AI_DEVELOPMENT_RULES.md)
- [Критерии готовности функций](QUALITY_GATES.md)
- [Стратегия тестирования](TESTING_STRATEGY.md)
- [Матрица совместимости](COMPATIBILITY.md)
- [Журнал технических решений](DECISIONS.md)
- [Правила участия в разработке](CONTRIBUTING.md)
- [История изменений](CHANGELOG.md)

### Сервер и контент
- [Архитектура сервера](server/README.md)
- [План реализации RPG-систем](server/ROADMAP.md)
- [Собственный плагин THERIAN](plugins/therian-core/README.md)
- [Документация игрового мира](world/README.md)
- [Текстуры, модели и интерфейсы](resource-pack/README.md)
- [Рабочая область генерации мира](world-generation/README.md)

## Разделение проекта

- `server/` и `plugins/` — серверная архитектура и Paper-плагин.
- `world/` и `world/maps/` — исходная документация, карты и геоданные.
- `tools/worldgen/` — существующие генераторы и валидаторы.
- `world-generation/` — рабочая область создания полноценного Minecraft-сохранения.
- `resource-pack/` — клиентские визуальные ресурсы.

Исходные карты и генераторы не удалять и не дублировать без аудита. Результаты генерации хранить отдельно от источников.

## Сборка THERIAN Core

Требуется Java 21 и Gradle 8.14.3 или совместимая проверенная версия:

```bash
cd plugins/therian-core
gradle --no-daemon clean build
```

Результат появится в `plugins/therian-core/build/libs/`.

Успешная сборка подтверждает компиляцию, но не заменяет запуск на Paper 1.21.11 и игровые тесты. Не устанавливать непроверенные сборки на основной сервер.


## Дополнение: freshness gate пространственных annotations
- Добавлен `53-spatial-annotations-output-freshness-gate.md`: результат связан SHA-256 с точными snapshots heightmap, atlas и NPZ; CI проверяет metadata результата и provenance NPZ.
- Добавлены synthetic tests на изменение каждого источника и отсутствие fingerprints.


## Дополнение: запуск surface-first CI для PR #9
- Добавлен `54-surface-first-workflow-pr-target-gate.md`: workflow раньше фильтровал только PR в `world/surface-first-rebuild`, поэтому PR в `docs/project-start-readiness` не запускал проверки worldgen. Целевая ветка добавлена без удаления прежней.


## Дополнение: граничные случаи surface-first heightmap QA
- Добавлен `55-surface-first-heightmap-validator-edge-cases.md`: ранний отказ на неверном bit depth, пустой маске суши и отсутствии океана; добавлены три synthetic tests.


## Дополнение: устойчивость валидаторов
- `56-adventurers-quarter-validator-malformed-inputs.md` — защита валидатора квартала от некорректных структур и координат; пять synthetic tests.

- `57-world-atlas-validator-malformed-inputs.md` — проверка типов GeoJSON features/properties/geometry, конечности координат и безопасного SVG preview; четыре synthetic tests.

- `58-spatial-annotation-finite-coordinate-validation.md` — проверка конечности X/Z координат и типов массивов маршрутов; три synthetic tests.

- `59-natural-layer-river-threshold-validation.md` — проверка положительных и упорядоченных порогов накопления рек; четыре synthetic tests.

- `60-priority-flood-drainage-accumulation-contracts.md` — контракты входных растров Priority-Flood и целостности parent/order при накоплении стока; десять synthetic tests.
