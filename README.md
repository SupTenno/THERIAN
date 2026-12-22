# THERIAN

THERIAN — проект фэнтезийного RPG-сервера для Minecraft Java Edition.

## Целевая платформа

- Minecraft Java Edition 1.21.11
- Paper 1.21.11
- Java 21
- Серверные плагины; обязательные клиентские моды не используются
- Resource pack предназначен для визуальных ресурсов и поддерживаемых vanilla-механизмов

## Состояние ветки main

На текущем commit в `main` находятся только:
- `.gitignore`
- `README.md`
- `ops/STAGING_RUNBOOK.md`
- `ops/TEST_ENVIRONMENT.md`

Каталоги `plugins/`, `tools/worldgen/`, `world/`, `world-generation/`, `resource-pack/` и основная документация пока не входят в `main`. Их наличие в других ветках не означает, что они уже включены в стабильную версию.

## Интеграционная разработка

Текущая сборка и согласование подсистем ведутся в отдельной ветке:

[Открыть integration/repository-stabilization](https://github.com/SupTenno/THERIAN/tree/integration/repository-stabilization)

В ней находятся:
- корневая Gradle multi-project сборка для THERIAN Core, WorldGen и Structures;
- карта зависимостей веток и Pull Request;
- единые контракты WorldGen и settlement plan;
- Paper runtime acceptance workflow;
- эксплуатационные инструменты backup, restore, monitoring и alerts.

Эта ветка является рабочей интеграционной основой, а не уже принятой релизной версией. Перед включением в `main` требуются успешные CI checks, review и фактическая проверка на Paper 1.21.11.

## Правила разработки

- Не менять целевую платформу без решения владельца проекта.
- Не добавлять обязательные клиентские моды.
- Использовать публичный Paper API; избегать NMS без обоснованной необходимости.
- Не вызывать Bukkit/Paper API из асинхронных потоков.
- Не перезаписывать исходную географию и альтернативные версии генераторов без сохранения происхождения.
- Не объявлять функции готовыми только по наличию документации или успешной компиляции.
- Не объединять Draft PR только по признаку mergeable.
