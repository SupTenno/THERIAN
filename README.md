# THERIAN

THERIAN — проект RPG-сервера Minecraft Java Edition.

## Целевая платформа

- Minecraft Java Edition **1.21.11**.
- Серверное ядро **Paper 1.21.11**.
- Обычный клиент Minecraft Java; обязательные Fabric/Forge/NeoForge-моды не требуются.
- Игровая логика реализуется Paper-плагинами и совместимыми серверными инструментами.
- Resource pack отвечает за визуальные ресурсы, а не за произвольный исполняемый клиентский код.

## С чего начать

Новая точка входа для разработчика: [docs/PROJECT_START.md](docs/PROJECT_START.md). В ней собраны порядок чтения документов, команды проверок и фактические статусы готовности. Перед интеграцией веток смотри [план согласования](docs/BRANCH_RECONCILIATION.md) и [актуальную матрицу интеграции](docs/BRANCH_INTEGRATION_MATRIX.md).

## Главное задание Codex

[CODEX_TASK.md](CODEX_TASK.md) — основное техническое задание по всему репозиторию: аудит и исправление основы, THERIAN Core, RPG-системы, генерация мира, resource pack и тестирование.

Специализированное задание по созданию Minecraft-сохранения: [world-generation/CODEX_BRIEF.md](world-generation/CODEX_BRIEF.md).

## Документация и инструменты

### Разработка и качество
- [Технический аудит репозитория](docs/CODEX_AUDIT.md)
- [План согласования веток](docs/BRANCH_RECONCILIATION.md)
- [Единая архитектура платформы](docs/PLATFORM_ARCHITECTURE.md)
- [Контракты данных](docs/DATA_CONTRACTS.md)
- [Матрица интеграции активных веток](docs/BRANCH_INTEGRATION_MATRIX.md)
- [Порядок реализации](docs/IMPLEMENTATION_ORDER.md)
- [Воспроизводимость сборки](BUILD_REPRODUCIBILITY.md)
- [Gradle dependency locking](docs/build/gradle-dependency-locking.md)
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
- [Генератор чанков Paper 1.21.11](plugins/therian-worldgen/README.md)
- [Библиотека и планировщик построек](world-generation/structures/README.md)
- [Плагин ручного размещения схем](plugins/therian-structures/README.md)
- [Документация игрового мира](world/README.md)
- [Текстуры, модели и интерфейсы](resource-pack/README.md)
- [Рабочая область генерации мира](world-generation/README.md)
- [Архитектурная библиотека построек THERIAN](world-generation/structures/README.md)

## Структура проекта

- `server/` и `plugins/` — серверная архитектура и Paper-плагины, включая WorldGen и структуры.
- `world/` и `world/maps/` — исходная документация, карты и геоданные.
- `tools/worldgen/` — существующие генераторы и валидаторы.
- `world-generation/` — рабочая область создания полноценного Minecraft-сохранения.
- `resource-pack/` — клиентские визуальные ресурсы.

Исходные карты и генераторы не удалять и не дублировать без аудита. Результаты генерации хранить отдельно от источников.

## Общая сборка плагинов

Требуется Java 21. Gradle Wrapper 8.14.3 уже находится в репозитории. Из корня:

```bash
./gradlew --no-daemon verifyAll
```

Gradle Wrapper автоматически использует проверенную версию 8.14.3. Команда очищает и собирает THERIAN Core, WorldGen и Structures; сборка каждого модуля запускает его unit-тесты. Самостоятельные команды модулей сохранены ниже.

## Сборка THERIAN Core

Требуется Java 21. Из корня репозитория:

```bash
./gradlew --no-daemon -p plugins/therian-core clean test build
```

Результат появится в `plugins/therian-core/build/libs/`. Сборка и unit-тесты не заменяют запуск на Paper 1.21.11. Для него в GitHub Actions предусмотрен отдельный smoke test. Не устанавливать непроверенные сборки на основной сервер.
