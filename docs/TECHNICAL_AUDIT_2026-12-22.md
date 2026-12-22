# THERIAN — технический аудит репозитория

**Дата среза:** 22.12.2026  
**Рабочая ветка аудита:** audit/technical-foundation  
**База рабочей ветки:** server/core-foundation-hardening — fe2ead95df38b48a892945b56378bfa101819977  
**Основная ветка:** main — adf4d6025d2d186e756f45a49cf11e46667850c0  
**Платформа:** Minecraft Java 1.21.11 / Paper 1.21.11 / Java 21

> Это снимок состояния GitHub и выборочный технический аудит исходников, конфигураций, CI и PR. Локальный checkout, Gradle/Python-команды и ручной запуск клиента в этой среде не выполнялись. Статусы сборок взяты из GitHub Actions. Отсутствие доступных логов не позволяет приписывать конкретную причину падения.

## 1. Вывод

THERIAN уже содержит реальные технические основы: Paper-плагин профилей, прототип обучения навыкам, read-only GUI, WorldGen-плагин с бинарным terrain bundle, генераторы природных слоёв и прототип планировщика поселений.

Однако репозиторий **ещё не собран в единую проверенную систему**:

- main содержит только .gitignore и README.md; рабочий код и основная документация находятся в незамерженных ветках.
- Все 15 открытых PR имеют Draft-статус. Ни один не объединён.
- Основные направления WorldGen и поселений расходятся по истории; часть интеграционных PR построена цепочками поверх других Draft PR.
- Core, WorldGen и Structures — отдельные Gradle-проекты, а не единая multi-project сборка.
- Skill integration и UI используют одну точку входа THERIAN Core и пересекаются в bootstrap, командах и plugin descriptor.
- План поселения пока не преобразуется автоматически в размещённые в Minecraft структуры.
- Последние CI для интеграционных веток содержат failure; доступные логи failed jobs не отдаются через GitHub API.

**Оценка:** проект имеет работающие прототипы и отдельные проверенные вертикальные срезы, но не готов к общей интеграции и не должен считаться релизной основой.

## 2. Состояние репозитория

### 2.1. Ветки

На момент снимка GitHub вернул 18 веток:

| Ветка | HEAD |
|---|---|
| main | adf4d6025d2d |
| docs/project-start-readiness | 02bb4fe64150 |
| server/paper-rpg-1.21.11 | e48e5d38fffb |
| server/core-foundation-hardening | fe2ead95df38 |
| server/skill-training-foundation | 5ab276306070 |
| server/rpg-interface-foundation | 31eebc078110 |
| integration/core-skills-foundation | e486d183e72e |
| world/foundation-and-templates | c9eb91fc1c40 |
| world/surface-first-rebuild | f5289bc4d04d |
| world/detailed-world-atlas | 3707a9d4e12b |
| world/generation-pipeline-hardening | aaf4fc46326e |
| world/minecraft-buildable-terrain | 058f041a457a |
| feature/settlements-generation | 389f6cba5cba |
| integration/worldgen-shared-architecture | cf0e407fd6dc |
| integration/worldgen-heightmap-fix | 73af89e7be5a |
| integration/settlement-planner | 289607803756 |
| research/ranobe-to-worldgen | 205651caae11 |
| research/rpg-server-systems | 969e74a96f6a |

Ветки без соответствующего открытого PR: research/ranobe-to-worldgen и world/minecraft-buildable-terrain. Их нельзя считать ненужными или удалять без отдельного анализа.

### 2.2. Открытые Pull Request

GitHub вернул 15 открытых PR; все они Draft и не объединены.

| PR | Head → base | Назначение | Состояние |
|---|---|---|---|
| #1 | world/foundation-and-templates → main | Базовая документация мира | Draft |
| #2 | world/surface-first-rebuild → world/foundation-and-templates | Surface-first terrain | Draft, mergeable=false |
| #3 | world/detailed-world-atlas → world/foundation-and-templates | Детальный атлас и архетипы | Draft |
| #4 | server/paper-rpg-1.21.11 → world/surface-first-rebuild | Paper и первоначальный Core | Draft |
| #5 | docs/project-start-readiness → server/paper-rpg-1.21.11 | Документация и CI | Draft |
| #6 | server/core-foundation-hardening → docs/project-start-readiness | Укрепление Core/Profile | Draft |
| #7 | world/generation-pipeline-hardening → docs/project-start-readiness | WorldGen и Structures | Draft |
| #8 | server/skill-training-foundation → server/paper-rpg-1.21.11 | Первичная система навыков | Draft |
| #9 | research/rpg-server-systems → docs/project-start-readiness | Исследование RPG-систем | Draft |
| #10 | feature/settlements-generation → world/generation-pipeline-hardening | Планировщик поселений | Draft |
| #11 | integration/core-skills-foundation → server/core-foundation-hardening | Навыки поверх нового Core | Draft |
| #12 | integration/worldgen-shared-architecture → feature/settlements-generation | Документ общего контракта | Draft |
| #13 | integration/worldgen-heightmap-fix → world/generation-pipeline-hardening | Исправления WorldGen и высот | Draft |
| #14 | integration/settlement-planner → integration/worldgen-heightmap-fix | Интеграция поселений с WorldGen | Draft |
| #15 | server/rpg-interface-foundation → server/core-foundation-hardening | GUI персонажа | Draft |

mergeable=true у PR означает только отсутствие обнаруженного Git-конфликта для конкретной пары refs на момент запроса. Это не означает успешную сборку, совместимость или готовность к принятию.

### 2.3. Сравнение base/head по всем PR

GitHub compare для refs на момент аудита:

| PR | Статус compare | Коммиты только в head | Коммиты только в base | Вывод |
|---|---|---:|---:|---|
| #1 | diverged | 148 | 2 | Ветка мира отстаёт от main на 2 коммита |
| #2 | diverged | 51 | 19 | Устаревшая база; mergeable=false |
| #3 | diverged | 26 | 19 | Устаревшая база и альтернативный генератор |
| #4 | ahead | 288 | 0 | Head основан на текущем base |
| #5 | ahead | 14 | 0 | Head основан на текущем base |
| #6 | diverged | 78 | 2 | Core branch не содержит два последних коммита docs base |
| #7 | diverged | 157 | 2 | WorldGen branch не содержит два последних коммита docs base |
| #8 | ahead | 30 | 0 | Технически основан на server base, но сам Core устарел относительно PR #6 |
| #9 | diverged | 5 | 101 | Сильно устаревшая исследовательская база |
| #10 | diverged | 51 | 59 | Существенное расхождение с WorldGen Core |
| #11 | ahead | 43 | 0 | Интеграция skills построена поверх PR #6 |
| #12 | diverged | 8 | 11 | Документальный контракт отстал от обеих сторон |
| #13 | ahead | 12 | 0 | Исправления поверх актуального PR #7 |
| #14 | ahead | 15 | 0 | Settlement integration поверх PR #13 |
| #15 | ahead | 15 | 0 | UI поверх PR #6; ещё не включает PR #11 |

Слова ahead/behind здесь описывают только историю коммитов, не качество кода. Даже PR со статусом ahead нуждается в тестах и review. Особенно важно не путать PR #8 (head не отстаёт от своего base) с актуальностью его Core-кода: base #8 — более старая серверная ветка, чем PR #6.



## 3. Структура и фактическая реализация

### 3.1. THERIAN Core

Ключевые файлы PR #6:
- plugins/therian-core/src/main/java/net/therian/core/TherianPlugin.java
- plugins/therian-core/src/main/java/net/therian/core/profile/PlayerProfile.java
- plugins/therian-core/src/main/java/net/therian/core/profile/ProfileService.java
- plugins/therian-core/src/main/java/net/therian/core/profile/ProfileRepository.java
- plugins/therian-core/src/main/java/net/therian/core/profile/ProfileStorage.java
- plugins/therian-core/src/main/java/net/therian/core/profile/ProfileListener.java
- plugins/therian-core/src/main/java/net/therian/core/command/TherianCommand.java

Реализовано в Core hardening:
- профиль по UUID;
- уровень, опыт и четыре базовые характеристики;
- файловое хранилище Properties;
- отдельный однопоточный executor для операций хранилища;
- состояния NOT_LOADED / LOADING / READY / FAILED;
- загрузка, snapshot, unload, финальное сохранение при остановке;
- атомарная замена файла, резервная копия и восстановление;
- тесты модели, сервиса и хранилища.

Это основа профиля, а не завершённая RPG-модель. Нет завершённой модели классов, рас, экипировки, предметов, экономики, NPC, диалогов и квестов.

### 3.2. Навыки

В PR #11 добавлены:
- core/skills/SkillDefinition.java;
- SkillRegistry.java;
- SkillLearningRules.java;
- MentorListener.java;
- SkillScrollFactory.java и SkillScrollListener.java;
- SkillCombatService.java;
- WeaponMasteryRules.java и WeaponMasteryListener.java.

PlayerProfile расширен полями learnedSkills и weaponMastery; ProfileStorage использует schema v2 и читает schema v1. Ветка содержит миграционные и доменные тесты.

Ограничения:
- каталог навыков пока зашит в Java;
- нет завершённой общей модели боевых ресурсов и эффектов;
- кулдауны хранятся в памяти;
- требуется дополнительная проверка транзакционности списания свитков/оплаты и обучения при аварии;
- наставник — прототип, а не полноценная система NPC.

### 3.2.1. Дополнительный code review Core + Skills

После первичного аудита выполнен отдельный статический просмотр исходников ветки `integration/core-skills-foundation` (HEAD `e486d183e72e`). Результаты и конкретные точки кода вынесены в [CORE_SKILLS_CODE_REVIEW_2026-12-22.md](CORE_SKILLS_CODE_REVIEW_2026-12-22.md).

Ключевые выводы:
- профиль и хранилище имеют разумную базовую изоляцию: immutable profile, один storage executor, schema version и backup;
- списание изумрудов/свитка и сохранение навыка не образуют crash-safe транзакцию; callback refund помогает при обычной ошибке, но не при аварии между шагами;
- боевой cast не резервирует запрос до завершения snapshot, поэтому спам может создавать лишние задачи в очереди хранилища;
- существующие тесты проверяют доменные правила и профиль, но не покрывают Bukkit listeners и реальные межсистемные сценарии;
- каталог и боевые эффекты пока остаются небольшим прототипом;
- ошибка/таймаут финального сохранения при выключении логируется, но не гарантирует сохранность всех профилей.

Это статический review кода конкретной ветки, а не подтверждение CI или Paper runtime. Причина failed CI PR #11 остаётся неизвестной: job logs по-прежнему недоступны через GitHub API.

### 3.3. Интерфейс

PR #15 добавляет:
- core/ui/ProfileMenuHolder.java;
- ProfileMenuListener.java;
- ProfileMenuService.java.

Это один read-only inventory GUI персонажа. Он показывает уровень, опыт и характеристики. Навигации по разделам, визуальной теме, GUI навыков и ручной визуальной приёмки на клиенте 1.21.11 пока нет.

### 3.4. WorldGen

Ключевые файлы:
- tools/worldgen/generate_surface_first_heightmap.py;
- tools/worldgen/build_natural_layers.py;
- tools/worldgen/build_spatial_annotations.py;
- tools/worldgen/export_terrain_bundle.py;
- plugins/therian-worldgen/src/main/java/net/therian/worldgen/TherianWorldGenPlugin.java;
- TherianChunkGenerator.java;
- WorldGenData.java;
- TherianBiomeProvider.java.

Поток данных:
1. исходные карты и параметры генерации;
2. высотная модель;
3. природные слои NPZ: рельеф, гидрология, биомы, деревья;
4. экспортёр формирует бинарный THERIAN1 bundle и JSON-манифест;
5. Paper WorldGen читает bundle и генерирует чанки через публичный ChunkGenerator.

В PR #13 исправлены семантика Paper HeightMap, проверки полей bundle и проверки переполнения координат. Эти изменения ещё требуют успешного CI на текущем head.

### 3.5. Поселения и структуры

Поселения:
- tools/worldgen/settlements/terrain_bundle_adapter.py;
- site_evaluator.py;
- road_router.py;
- planner.py;
- тесты в tools/worldgen/settlements/tests/.

Структуры:
- tools/worldgen/structures/build_library.py;
- tools/worldgen/structures/plan_settlement.py;
- world-generation/structures/catalog/buildings.json;
- plugins/therian-structures/.

Поселения получают природные данные и формируют JSON-план, оценивают площадки и маршруты. Они пока не создают готовое поселение в Minecraft. Structures-плагин отдельно вставляет .schem через WorldEdit по административной команде. Между settlement JSON plan и контролируемой вставкой нет законченного end-to-end адаптера.

В PR #14 flood-risk screening описан как эвристика, а не гидрологическая симуляция. Неизвестный риск нельзя трактовать как доказанную безопасность участка.

### 3.6. Дополнительный code review WorldGen + Settlements + Structures

Выполнен отдельный статический просмотр веток `integration/worldgen-heightmap-fix` и `integration/settlement-planner`. Подробные findings и затронутые компоненты вынесены в [WORLDGEN_SETTLEMENTS_CODE_REVIEW_2026-12-22.md](WORLDGEN_SETTLEMENTS_CODE_REVIEW_2026-12-22.md).

Ключевые выводы:
- THERIAN1 reader содержит содержательные проверки целостности данных; просмотренный WorldGen код использует публичный Paper API.
- `StructuresCommand` проверяет WorldBorder и высоту, но расчёт предполагает, что clipboard origin совпадает с минимальным углом region. Для произвольных .schem это условие не гарантировано; нужно проверять фактические bounds относительно origin.
- В репозитории остаются два settlement planner с разными JSON-структурами, но одинаковым `schema_version: 1`. Общий каталог архетипов вынесен не полностью, а новый planner импортирует его из старого.
- Flood-risk остаётся эвристическим screening, а не гидрологической гарантией.
- Schematic paste выполняется синхронно; это правильно для WorldEdit mutations, но требует измерения tick impact и ограничения административных операций.

## 4. Gradle, зависимости и совместимость

Целевые настройки в существующих сборках:
- Java toolchain 21;
- options.release = 21;
- Paper API 1.21.11-R0.1-SNAPSHOT;
- Gradle 8.14.3 в GitHub Actions;
- JUnit Jupiter 5.11.4.

Сейчас существуют отдельные Gradle builds:
- plugins/therian-core/build.gradle.kts;
- plugins/therian-worldgen/build.gradle.kts;
- plugins/therian-structures/build.gradle.kts.

У каждого собственный settings.gradle.kts. Единого корневого Gradle multi-project build и Gradle Wrapper в проверенных деревьях нет. Сборки запускаются отдельными командами/CI jobs. Это допустимо на этапе прототипов, но не является общей интеграционной сборкой.

Structures:
- WorldEdit Bukkit 7.3.19 — compileOnly;
- репозиторий EngineHub;
- plugin.yml указывает depend: [WorldEdit], то есть WorldEdit обязателен для включения THERIANStructures.
- Перед развёртыванием нужно установить и проверить совместимый WorldEdit на Paper 1.21.11.

В descriptor используется api-version: '1.21'. Это поле Bukkit plugin descriptor, а точная целевая версия Paper API фиксируется Gradle dependency. Не менять его на строку 1.21.11 без проверки формата Bukkit/Paper.

## 5. Дублирования и интеграционные пересечения

### 5.1. Core: PR #8, #11 и #15

PR #8 основан на старой ветке server/paper-rpg-1.21.11 и изменяет те же файлы профиля, что и PR #6: TherianPlugin.java, PlayerProfile.java, ProfileService.java, ProfileStorage.java, plugin.yml и тесты.

PR #11 — перенос навыков поверх PR #6 с schema v2 и сохранением усиленного жизненного цикла профиля. PR #8 не следует сливать как самостоятельную актуальную реализацию поверх PR #6.

PR #15 также основан на PR #6, а не на PR #11. Он изменяет TherianPlugin.java, TherianCommand.java и plugin.yml, которые изменены и в skill integration. Сравнение #11 и #15 показывает divergent history: 43 коммита отсутствуют в ветке UI и 15 коммитов UI отсутствуют в ветке skills. Итоговая Core-ветка должна быть собрана как последовательный перенос UI поверх проверенной skills-основы, с ручным согласованием bootstrap/commands/plugin.yml, а не слиянием двух веток как есть.

### 5.2. WorldGen и Settlements

PR #10 расходится с актуальной веткой PR #7: 51 коммит есть только в feature settlements, 59 — только в WorldGen Core. Есть пересечение по .github/workflows/world-generation-runtime.yml. Не сливать PR #10 напрямую без синхронизации и сравнения.

PR #13 построен поверх PR #7 и добавляет 12 коммитов без отставания от текущей базы. PR #14 построен поверх PR #13 и добавляет 15 коммитов без отставания от базы. Сравнение PR #14 с PR #10 показывает, что ветка #14 включает settlement planner, исправления WorldGen и Structures, а не просто копирует старый PR #10. Предпочтительный кандидат для дальнейшей интеграции — цепочка #7 → #13 → #14 после успешного CI и содержательного review. PR #10 сохранять до окончательного сравнения/переноса уникальных исправлений.

PR #12 содержит только документ контракта, но его ветка расходится с feature settlement branch: 8 коммитов в одну сторону и 11 в другую. Сам документ полезен, но его нужно сверить с кодом #13/#14 и актуализировать; не принимать его как автоматически действующий API.

### 5.3. География

PR #2 — единственный открытый PR с mergeable=false. PR #3 содержит полезные уникальные материалы детального атласа, но также альтернативную версию surface-first генератора. Нельзя копировать PR #3 целиком поверх PR #2/#4. Сохранять уникальные атласные материалы отдельно от конкурирующих генераторов.

PR #4 удаляет старый экспортёр Amulet для Java 26.3; он не должен возвращаться в ветку для Paper 1.21.11.

## 6. CI и тестирование

### 6.1. Подтверждённые успешные проверки

PR #6, head fe2ead95df38b48a892945b56378bfa101819977:
- run 51015812785, THERIAN Core build and Paper smoke test — success;
- Java 21 и Gradle setup — success;
- Build plugin — success;
- подготовка изолированного Paper 1.21.11 — success;
- установка JAR — success;
- запуск Paper, проверка загрузки плагина и команды — success;
- repository quality run 51015812816 — success.

Это подтверждает конкретный Core head PR #6, но не навыки PR #11, GUI PR #15 или весь проект.

### 6.2. Состояние CI по всем открытым PR

| PR | Workflow runs, найденные для текущего head | Результат |
|---|---|---|
| #1 | Не найдены | CI не подтверждён |
| #2 | Не найдены | CI не подтверждён; GitHub сообщает mergeable=false |
| #3 | Не найдены | CI не подтверждён |
| #4 | Core build/Paper smoke, Repository Quality, Surface-first terrain QA | Все success |
| #5 | Repository Quality | Success |
| #6 | Repository Quality, Core build/Paper smoke | Все success |
| #7 | Repository Quality, WorldGen runtime | Оба failure |
| #8 | Core build/Paper smoke | Success на старой ветке server/paper-rpg-1.21.11 |
| #9 | Repository Quality | Success |
| #10 | Repository Quality, WorldGen runtime, Settlement generation tests | Все failure |
| #11 | Repository Quality, Core build/Paper smoke | Оба failure |
| #12 | Repository Quality | Failure |
| #13 | Repository Quality, WorldGen runtime | Оба failure |
| #14 | Repository Quality, WorldGen runtime | Оба failure |
| #15 | Repository Quality, Core build/Paper smoke | Оба failure |

Успешный PR #8 не является подтверждением PR #11: #8 основан на более старом Core и не включает hardening из PR #6. Аналогично успешные runs PR #4/#5/#6 подтверждают только конкретные SHA этих веток.

### 6.3. Failed runs на интеграционных heads

| Направление | Run IDs | Итог |
|---|---|---|
| WorldGen PR #7 | 51020510414, 51020510463 | Repository Quality и WorldGen runtime — failure |
| Settlements PR #10 | 51019698713, 51019698510, 51019698789 | Quality, runtime и settlement tests — failure |
| Skills PR #11 | 51022088303, 51022088276 | Repository Quality и Core build/smoke — failure |
| WorldGen contract PR #12 | 51021701078 | Repository Quality — failure |
| Heightmap PR #13 | 51022237706, 51022237746 | Quality и runtime — failure |
| Settlement integration PR #14 | 51022318391, 51022318386 | Quality и runtime — failure |
| UI PR #15 | 51023871450, 51023882784 | Repository Quality и Core build/smoke — failure |

Для этих failed runs GitHub API вернул steps=null / logs_url=null; попытка загрузки job logs завершилась 404 BlobNotFound. Поэтому причина не установлена. Это не подтверждает успешность и не доказывает конкретный дефект исходников. Нужен новый CI run с доступными runner logs.

### 6.4. Что ещё не проверено

- единая сборка всех плагинов;
- полный набор Python-тестов на одном синхронизированном commit;
- совместный Paper runtime с Core + WorldGen + Structures + WorldEdit;
- перенос settlement JSON plan в реальные структуры;
- клиентская визуальная проверка GUI;
- нагрузка и MSPT при генерации/вставке;
- миграции и восстановление профилей под реальной нагрузкой;
- ручная визуальная приёмка постоянного Minecraft save.

## 7. Карта зависимостей и рекомендуемый порядок

Paper 1.21.11 / Java 21
- THERIAN Core: ProfileRepository/ProfileStorage → ProfileService/PlayerProfile → Skills domain → UI/Menu layer.
- THERIAN WorldGen: THERIAN1 terrain.bundle → ChunkGenerator/BiomeProvider.
- THERIAN Structures → WorldEdit 7.3.19.
- Offline WorldGen pipeline: natural layers NPZ → terrain bundle exporter → Paper WorldGen.
- Settlements adapter/planner consumes natural layers and produces settlement plan JSON.
- Между settlement plan JSON и Structures/Paper world пока отсутствует placement adapter.

Порядок интеграции:
1. Зафиксировать согласованную документационную базу и правила веток.
2. Проверить Core PR #6 как базовый слой; его CI на текущем head успешен.
3. Перезапустить CI и проверить PR #11; исправлять только после получения логов.
4. Перенести UI PR #15 поверх проверенной Core+Skills ветки, разрешив пересечения bootstrap/command/plugin.yml.
5. Проверить WorldGen PR #7; затем PR #13; затем PR #14. Не включать старую ветку #10 напрямую.
6. Сверить PR #12 contract с итоговой реализацией #13/#14.
7. Сохранить и перенести уникальные данные PR #3 без альтернативного генератора.
8. Подготовить единую сборку/CI, затем интеграционный Paper runtime и визуальную приёмку.
9. Только после этих этапов согласовывать последовательное слияние Draft PR. main не менять без отдельного разрешения владельца.

## 8. Риски и приоритеты

| ID | Приоритет | Проблема | Действие |
|---|---|---|---|
| AUD-001 | Blocker | main содержит только два файла | Не использовать main как рабочую интеграционную базу; сохранить Draft chain |
| AUD-002 | Blocker | 15 Draft PR, несколько цепочек зависимостей | Утвердить порядок интеграции и фиксировать базовые SHA |
| AUD-003 | High | CI failure на #7/#10/#11/#13/#14/#15 без доступных логов | Получить новый runner run и диагностировать по шагам |
| AUD-004 | High | PR #8 и #11 дублируют изменения Core, PR #15 пересекается с #11 | Не объединять напрямую; последовательный перенос |
| AUD-005 | High | PR #10 расходится с PR #7 | Использовать #13/#14 как интеграционную линию после проверки; сохранить уникальные изменения #10 |
| AUD-006 | High | Нет end-to-end placement от settlement plan к Minecraft | Спроектировать и протестировать versioned placement contract |
| AUD-007 | High | Нет общей сборки Core/WorldGen/Structures | Ввести root build/CI только после фиксации модульных границ |
| AUD-008 | Medium | Bundle v1 не несёт полноценного flood-risk поля; biome mapping числовой | Согласовать семантику unknown/biome и версионирование |
| AUD-009 | Medium | Каталог навыков зашит в Java, cooldown volatile | Вынести data registry и определить политику сохранения cooldown |
| AUD-010 | Medium | WorldEdit — обязательная зависимость THERIANStructures | Проверить и документировать установку/версию; оценить tick budget вставки |
| AUD-011 | Medium | PR #2 конфликтует, PR #3 содержит альтернативный генератор | Трёхсторонне сравнить исходные геоданные и сохранить уникальные atlas assets |
| AUD-012 | High | Оплата обучения/свиток и запись навыка не являются crash-safe транзакцией | Ввести журнал операций и восстановление незавершённых commit/refund; см. CORE-SKILL-001 |
| AUD-013 | High | Нет интеграционных тестов Bukkit listeners; часть shutdown failures только логируется | Добавить Paper integration tests и сценарии аварийного завершения; см. CORE-SKILL-003/005 |
| AUD-014 | Medium | SkillCombatService допускает очередь повторных snapshot до постановки cooldown | Ввести pending guard по игроку и навыку; см. CORE-SKILL-002 |
| AUD-015 | High | Проверка paste bounds не учитывает offset clipboard origin | Проверять реальные region min/max относительно origin; см. WORLD-STRUCT-001 |
| AUD-016 | High | Два settlement planner выдают разные JSON при schema_version=1 | Назначить canonical producer и единый versioned schema; см. WORLD-STRUCT-002 |
| AUD-017 | Medium | Flood-risk — эвристика, а не гидрологическая модель | Развести unknown/low risk и зафиксировать ограничения; см. WORLD-STRUCT-004 |
| AUD-018 | Medium | Синхронная вставка схем может задерживать tick loop | Измерить MSPT, ограничить частоту/объём; см. WORLD-STRUCT-003 |

## 9. Границы этого аудита

Просмотрены GitHub repository metadata, 18 branch refs и их recursive trees, 15 открытых PR и их base/head metadata, сравнения веток, ключевые Gradle-конфигурации, plugin descriptors, исходники Core/WorldGen/Structures, integration docs и GitHub Actions runs.

Не выполнялись локальный checkout, сборки Gradle, Python tests, генерация мира, запуск Paper, установка WorldEdit, подключение клиента и нагрузочные тесты. Причины CI failures не установлены из-за недоступных logs. Этот документ — проверяемая карта текущего состояния и план работ, не акт технической приёмки.
