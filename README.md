# THERIAN

THERIAN — проект RPG-сервера Minecraft Java Edition.

## Целевая платформа

- Minecraft Java Edition **1.21.11**.
- Серверное ядро **Paper 1.21.11**.
- Java **21**; Gradle **8.14.3** запускается через checked-in Wrapper с проверкой SHA-256.
- Обычный клиент Minecraft Java; обязательные Fabric/Forge/NeoForge-моды не требуются.
- Игровая логика реализуется Paper-плагинами и серверными инструментами.

## С чего начать

- [Старт разработчика](docs/PROJECT_START.md)
- [Текущий технический аудит](docs/TECHNICAL_AUDIT_2026-12-22.md)
- [Карта зависимостей веток и PR](docs/INTEGRATION_DEPENDENCY_MAP.md)
- [Правила интеграции](docs/BRANCH_RECONCILIATION.md)
- [GitHub branch protection](docs/GITHUB_BRANCH_PROTECTION.md)

Перед изменениями изучите [AGENTS.md](AGENTS.md), [AI_DEVELOPMENT_RULES.md](AI_DEVELOPMENT_RULES.md), [QUALITY_GATES.md](QUALITY_GATES.md) и [COMPATIBILITY.md](COMPATIBILITY.md). Не объединяйте Draft PR только по признаку mergeable.

## Структура

- `plugins/therian-core/` — текущая основа профилей и прогрессии (ProfileService/ProfileStorage); предметы, навыки, NPC и GUI из отдельных PR пока не перенесены в эту интеграционную ветку.
- `plugins/therian-worldgen/` — Paper ChunkGenerator, BiomeProvider и runtime terrain bundle.
- `plugins/therian-structures/` — административная проверка и размещение структур.
- `tools/worldgen/` — генерация природных данных, экспортёр и settlement planner.
- `world-generation/structures/` — каталог зданий, схемы, архитектурные стандарты.
- `world/` — география, карты и лор.
- `resource-pack/` — текстуры, модели и визуальные интерфейсы.
- `ops/` — offline/live backup, remote storage, restore drill, мониторинг и оповещения; кодовая основа интегрирована, приёмка на целевом сервере ещё не выполнена.

Пути выше относятся к интеграционной рабочей ветке. `main` не считается собранной версией, пока интеграционная ветка не прошла приёмку и не была объединена через PR.

## Единая сборка Paper-плагинов

Требуется Java 21. Wrapper сам загружает Gradle 8.14.3 и проверяет контрольную сумму дистрибутива. Из корня репозитория:

```bash
./gradlew --no-daemon clean buildAll
```

Только проверки и тесты:

```bash
./gradlew --no-daemon verifyAll
```

Модули входят в корневую multi-project сборку:

- `:plugins:therian-core`
- `:plugins:therian-worldgen`
- `:plugins:therian-structures`

Сборка не заменяет запуск на Paper 1.21.11. Интеграционный workflow дополнительно запускает Python-тесты WorldGen/Settlements; runtime acceptance проверяет Paper-сервер отдельно.
