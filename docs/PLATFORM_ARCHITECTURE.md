# THERIAN — единая архитектура платформы

**Статус:** целевая архитектура и интеграционные правила. Это не заявление, что все перечисленные подсистемы уже объединены или приняты.

## 1. Зафиксированная платформа

- Minecraft Java Edition 1.21.11.
- Paper 1.21.11.
- Java 21.
- Серверные плагины; обычный Minecraft Java-клиент без обязательных модов.
- Gradle 8.14.3 для сборки.
- Resource pack — только визуальные ресурсы и поддерживаемые vanilla-механизмы.

Версии нельзя обновлять независимо в отдельных модулях. Источник версий JVM-библиотек — `gradle/libs.versions.toml`.

## 2. Целевая схема модулей

```text
Paper 1.21.11
|
+-- THERIAN Core
|   +-- profile / persistence
|   +-- progression / attributes
|   +-- items / equipment
|   +-- skills / combat / mastery
|   +-- quests / NPC / economy (по мере реализации)
|   +-- player UI
|
+-- THERIAN WorldGen
|   +-- THERIAN1 bundle reader
|   +-- Paper ChunkGenerator
|   +-- biome provider
|   +-- world verification
|
+-- THERIAN Structures (опциональный серверный плагин)
|   +-- schematic catalogue reader
|   +-- controlled placement
|   +-- WorldEdit public API (soft dependency)
|
+-- WorldEdit Bukkit 7.3.19
    +-- только инфраструктура чтения/вставки schematics
```

Отдельные плагины выбраны по границам жизненного цикла и инфраструктуры, а не по каждой игровой функции. Игровые домены (профили, навыки, предметы, бой, интерфейсы) остаются пакетами и сервисами внутри одного THERIAN Core, пока не появится доказанная причина выделить их в отдельный плагин.

### Владение ответственностью

| Модуль | Единственный владелец |
|---|---|
| Игровой профиль, UUID, уровень, опыт, характеристики | THERIAN Core |
| Выученные навыки и мастерство оружия | THERIAN Core |
| Боевые правила, cooldown, skill registry и транзакции обучения | THERIAN Core |
| Terrain bundle, биомы и генерация чанков | THERIAN WorldGen |
| Каталог schematics и ручная административная вставка | THERIAN Structures |
| Исходные карты, NPZ и географическая генерация | `world/` + `tools/worldgen/` |
| Каталог архитектурных схем и их генератор | `world-generation/structures/` + `tools/worldgen/structures/` |
| Визуальные ассеты | `resource-pack/` |

Нельзя создавать вторую реализацию одного владельца в соседнем плагине. Например, уровни/опыт не должны независимо храниться в WorldGen или Structures.

## 3. Направление зависимостей

Разрешённое направление:

- Core зависит от Paper API и собственных доменных интерфейсов.
- WorldGen зависит от Paper API и формата THERIAN1.
- Structures зависит от Paper API и публичного API WorldEdit.
- Python pipeline создаёт и проверяет артефакты до запуска сервера.
- Resource pack не является источником серверного игрового состояния.

Запрещено:

- Core → WorldGen или Core → Structures как обязательная зависимость.
- WorldGen → Core или Structures → Core через прямой импорт классов.
- циклические зависимости между плагинами;
- повторная реализация terrain-cell encoding в settlement planner;
- использование display name предмета или навыка как постоянного ID;
- автоматическое размещение поселений через ручную команду paste.

Межплагинная интеграция в будущем должна идти через версионированные контракты, namespaced IDs, события/сервисы с явным владельцем или проверенные файлы данных. Не использовать случайные обращения к чужим YAML/Properties как скрытый API.

## 4. Генерация мира — один конвейер

```text
source maps + atlas
        |
heightmap + natural layers (NPZ)
        |
spatial annotations (GeoJSON)
        |
export_terrain_bundle.build_cells()
        |
terrain.bundle + manifest + SHA-256 sidecar
        |
THERIAN WorldGen -> Paper chunks
        |
settlement candidate/planner -> validated plan
        |
schematic catalogue -> future placement adapter
        |
THERIAN Structures / WorldEdit
```

`export_terrain_bundle.build_cells()` — единственная реализация кодирования природных слоёв в семантику ячеек THERIAN1. Settlement adapter уже импортирует её напрямую. Не создавать альтернативный encoder для планировщика.

WorldGen создаёт только terrain, water, biome и базовые деревья. Он не размещает города и не управляет RPG-профилями. Settlement planner оценивает площадки и маршруты, а Structures управляет схемами. Это разные этапы одного конвейера, а не конкурирующие генераторы.

## 5. Границы текущей реализации

- Ветка `integration/platform-unified-baseline` содержит одну сборку Core + WorldGen + Structures и общий Gradle entrypoint.
- В Core выборочно перенесены исходники из `ui/connected-rpg-screens`: профили, навыки, combat, mastery, training transactions и UI. Дополнительно включены fixes из PR #149 (lifecycle), #136 (storage locks) и #138 (callback error handling). Исходные ветки и PR остаются открытыми; массового merge их истории не выполнялось.
- В WorldGen включена hardening-цепочка от `integration/worldgen-overworld-only-guard`, включая sidecar integrity, path safety, bundle pin и dimension guard. PR #152 остаётся отдельным upstream PR.
- Coordinate contract находится в `world-generation/COORDINATE_CONTRACT.md`. Settlement runtime ещё не связан с Structures автоматически.
- PR #17 acceptance/runtime поток по-прежнему не считается полностью перенесённым; уникальные проверки нужно сопоставлять с актуальным WorldGen кодом по одной.
- Structures предоставляет контролируемую административную вставку .schem. Автоматическое потребление settlement plan не реализовано.

## 6. Сборка репозитория

В корне добавлены Gradle Wrapper 8.14.3 и агрегирующий Gradle entrypoint. Он запускает три независимые сборки через GradleBuild и не включает те же каталоги повторно как composite builds. Самостоятельные настройки и classpath модулей сохраняются.

Команды из корня:

```bash
./gradlew --no-daemon cleanAll
./gradlew --no-daemon testAll
./gradlew --no-daemon verifyAll
```

- `cleanAll` очищает все три first-party plugin builds.
- `testAll` запускает unit-тесты каждого плагина.
- `verifyAll` собирает каждый плагин; Gradle task `build` каждого модуля включает его `test`.

Сборка каждого модуля по отдельности по-прежнему поддерживается из его каталога.

## 7. Интеграционные правила

1. Изменение контракта начинается с документации и тестов producer/consumer.
2. Сначала обновляется владелец данных, затем его потребители.
3. Новое поле в persisted profile или bundle требует schema/format version и migration/compatibility test.
4. Нельзя менять координатное пространство без явного origin и обратимого преобразования.
5. Плагин не должен выполнять файловый/сетевой I/O на main thread.
6. Bukkit/Paper world mutation выполняется на корректном серверном потоке; не переносить WorldEdit операции в async без подтверждённой поддержки.
7. Все фоновые задачи и executors закрываются в onDisable; callbacks не должны изменять состояние после reconnect/reload.
8. Любая операция размещения должна иметь защиту от повторного выполнения, проверку границ и журнал результата.
9. Зависимости фиксируются точными версиями и проверяются на Paper 1.21.11 / Java 21.
10. Не вводить NMS, обязательные клиентские моды или второй формат terrain без отдельного ADR.

## 8. Критерии готовности архитектуры

Архитектура считается принятой только когда:

- все first-party модули входят в один проверяемый build entrypoint;
- версии JVM-зависимостей берутся из одного каталога;
- producer/consumer форматы описаны и проверяются автоматическими тестами;
- нет циклических зависимостей;
- один владелец отвечает за каждую модель и каждое преобразование;
- каждый plugin JAR собирается и проходит unit tests;
- интеграционные smoke tests запускают совместимый Paper 1.21.11;
- данные переживают restart и schema migration;
- объединённый тестовый сервер загружается без конфликтов плагинов;
- визуальная приёмка мира выполнена отдельно от компиляции.

См. также [контракты данных](DATA_CONTRACTS.md), [матрицу интеграции веток](BRANCH_INTEGRATION_MATRIX.md) и [порядок реализации](IMPLEMENTATION_ORDER.md).
