# THERIAN — актуальный технический аудит

**Срез GitHub:** 22.12.2026.  
**Рабочая ветка стабилизации:** `integration/repository-stabilization`.  
**База интеграционной ветки:** `integration/settlement-planner` — `2620490038a6b901f6370f4d97f9955421fb6f30`.  
**Целевая платформа:** Minecraft Java 1.21.11 / Paper 1.21.11 / Java 21.

## Краткий вывод

Репозиторий содержит работающие прототипы Core, WorldGen, планировщика поселений, Structures, интерфейсов и операций. Основная проблема — изменения развиваются в большом количестве несогласованных веток, а `main` не является собранной основой продукта.

На срезе:
- 73 ветки;
- 53 открытых PR;
- все 53 открытых PR — Draft;
- все ветки возвращают `protected: false`;
- последние запуски WorldGen, Core и Operations содержат failures; причины нельзя объявлять установленными без логов конкретных jobs.

## Что уже есть

### Серверная часть
- THERIAN Core и ProfileService/ProfileStorage;
- уровни, опыт и четыре базовые характеристики;
- навыки, наставники, свитки и мастерство оружия;
- предметный каталог и экипировка;
- базовые NPC definitions/dialogue;
- начальные GUI экраны.

### Генерация мира
- heightmap и природные слои;
- гидрология, биомы и spatial annotations;
- экспортёр canonical terrain bundle и Paper WorldGen plugin;
- TerrainCell adapter, Site Evaluator и A* Road Router;
- settlement planner и отдельный Structures placement plugin.

### Операции
- offline backup, verify, restore и ротация в dry-run/apply режиме;
- diagnostics и инструкции staging/restore drill;
- отдельные тесты backup/restore.

Наличие кода не означает production-ready. Для многих компонентов нет полного end-to-end доказательства на Paper 1.21.11.

## Найденные архитектурные проблемы

1. `main` остаётся минимальным корнем, не содержащим интегрированную серверную систему.
2. До этой ветки у проекта не было корневой Gradle multi-project сборки: три Paper-плагина собирались отдельно. В текущей интеграционной ветке корневая сборка добавлена.
3. PR graph разветвлён: WorldGen, settlements, Core, UI и operations зависят друг от друга через Draft PR.
4. Два settlement planner ранее сериализовали несовместимые документы с одинаковым `schema_version: 1`.
5. Каталог построек уже существовал, но archetypes/footprints были продублированы в Python constants.
6. Workflow запускались на отдельных ветках, а не на одной интеграционной цели.
7. Backup умеет делать безопасный offline archive, но сам документирует, что live snapshot, расписание и remote storage не реализованы.
8. Monitoring TPS/MSPT, памяти и plugin errors не собран в единый production monitoring pipeline.
9. Защита main и обязательные checks не включены.

## Изменения, начатые в integration/repository-stabilization

- создана корневая Gradle multi-project сборка для `therian-core`, `therian-worldgen` и `therian-structures`;
- добавлен агрегирующий `buildAll` и `verifyAll`;
- добавлен workflow `THERIAN integration` с repository quality, Gradle и WorldGen Python jobs;
- добавлена карта зависимостей всех 50 открытых PR;
- добавлена инструкция для GitHub rulesets;
- archetypes и footprint dimensions вынесены в единый JSON building catalog;
- оба planner теперь читают общие определения из одного loader; генератор схем также получает размеры из каталога;
- канонический terrain-aware planner получил `schema_id: therian:settlement-plan`, `schema_version: 2`;
- старый sampled planner помечает документ `schema_id: therian:settlement-plan.sampled-legacy`, `schema_version: 1`;
- добавлен тест каталога и различимости форматов.

Эти изменения находятся в отдельной ветке и не меняют `main`.

## Что пока не подтверждено

- успешный запуск нового интеграционного workflow;
- полный Paper 1.21.11 smoke test из корневой Gradle сборки;
- совместная генерация terrain → settlement plan → structure placement в одном настоящем тестовом мире;
- визуальная приёмка размещённых зданий;
- live backup через snapshot работающей системы хранения;
- remote backup storage и автоматическая ротация;
- автоматический restore drill на выделенном Paper staging;
- мониторинг TPS/MSPT/heap/plugin errors и уведомления;
- фактическая защита веток через GitHub rulesets.

## Ограничения доступа

Доступная GitHub-интеграция в этой сессии разрешает чтение branch protection/rulesets, но не предоставляет административную запись этих настроек. Поэтому защита описана в `docs/GITHUB_BRANCH_PROTECTION.md`, но не объявляется включённой.

Для live backup необходимо знать ОС, тип файловой системы/хостинга и доступный snapshot механизм. Без этого нельзя честно гарантировать консистентную копию работающего мира Paper. Команда `save-all flush` сама по себе не является атомарным файловым snapshot.

## Приоритет следующего цикла

1. Получить успешный результат трёх новых integration CI jobs и устранить реальные ошибки по логам.
2. Расширить runtime workflow так, чтобы один и тот же сгенерированный terrain bundle и settlement plan проходили Paper generation и Structures placement.
3. Сравнить две runtime placement ветки и выбрать одну.
4. Интегрировать Core fixes в установленном порядке зависимостей.
5. Реализовать operations только с выбранным snapshot/remote storage backend и проверить восстановление на изолированном staging.
6. Включить GitHub rulesets административным владельцем репозитория.



## Новая end-to-end проверка WorldGen → Settlements → Paper

В интеграционной ветке добавлен runtime путь для одного и того же набора данных:
- NPZ → canonical exporter → THERIAN1 bundle;
- тот же NPZ → canonical terrain adapter → settlement planner;
- plan хранит SHA-256 исходных NPZ и exact bundle;
- Paper WorldGen логирует SHA-256 загруженного файла;
- Structures принимает только canonical schema ID/version и проверяет размеры schematics, terrain heights, roads, world border и каждый вставленный блок;
- после размещения workflow проверяет checkpoint SHA, количество зданий/дорог и сохранённые region files.

Это делает проверку воспроизводимой и привязывает план к бинарному bundle. Фактический результат ещё не подтверждён: последние workflow runs не дали доступного runner/step log, поэтому реальный Paper запуск и визуальная проверка остаются pending.
