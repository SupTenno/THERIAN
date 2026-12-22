# THERIAN — план интеграции репозитория

**Срез:** 22 декабря 2026 года  
**Целевая платформа:** Minecraft Java 1.21.11, Paper 1.21.11, Java 21.  
**Правило:** исходные Draft PR не объединять автоматически. Все исправления выполнять в отдельных integration-ветках. `main` не использовать как рабочую ветку до завершения проверки интеграционной сборки.

## 1. Очерёдность интеграции

| Этап | Основа | Интеграционная ветка / PR | Что должно быть подтверждено |
|---|---|---|---|
| Серверное ядро | PR #6 | `integration/core-skills-foundation`, PR #11 | ProfileService/ProfileStorage, schema v1 → v2, навыки, мастерство, отсутствие дублирования свитков, Paper smoke |
| Генератор мира | PR #7 | `integration/worldgen-heightmap-fix`, PR #13 | HeightMap semantics, terrain bundle validation, Paper runtime verification, Structures build |
| Поселения | PR #13 | `integration/settlement-planner`, PR #14 | Core natural layers adapter, flood-risk screening, A* roads/bridges, planner CLI, Python tests |
| Исследовательские материалы | PR #9 | отдельная интеграция после согласования структуры | Источники, отсутствие выдуманных игровых механик, ссылки на решения THERIAN |
| Общая сборка | результаты этапов выше | отдельная итоговая integration-ветка | Совместимость плагинов, единый Gradle/CI pipeline, документация и отсутствие конфликтующих реализаций |

PR #11 построен поверх ветки PR #6. PR #13 построен поверх ветки PR #7. PR #14 построен поверх PR #13. Эти зависимости намеренные: они позволяют проверять каждый слой отдельно и не копировать одну и ту же основу в несколько PR.

## 2. Исходная цепочка документации и мира

Текущая цепочка исходных PR:

- PR #1 — базовая документация мира и стандарты.
- PR #2 и PR #3 — независимые направления географии и атласа после PR #1.
- PR #4 — Paper 1.21.11 и серверная основа поверх PR #2.
- PR #5 — подготовка репозитория поверх PR #4.
- PR #6 и PR #7 — Core и WorldGen поверх документационной основы PR #5.
- PR #8 — исходная система навыков поверх серверной основы PR #4; её безопасные профильные изменения переносятся выборочно в PR #11.
- PR #9 — исследование RPG-систем.
- PR #10 — исходный прототип поселений; его код переносится выборочно в PR #14.

Эта схема фиксирует фактические base/head отношения на дату среза, а не предполагаемую последовательность объединения.

## 3. Критерии приёмки

### Core и профили
- Существующие профили schema v1 читаются без потери базовых характеристик.
- schema v2 сохраняет навыки и мастерство.
- Повреждённый primary восстанавливается из корректного backup.
- Неизвестная будущая схема не перезаписывается.
- Все изменения профиля сериализованы; shutdown не теряет уже принятые операции.
- Предметы обучения резервируются до асинхронного сохранения и возвращаются при ошибке.
- Асинхронные callbacks не восстанавливают состояние старой сессии после выхода игрока.

### WorldGen и Structures
- Высотные запросы соответствуют всем шести Paper HeightMap.
- Bundle parser проверяет взаимосвязи land/water/river/lake/tree и границы координат.
- Paper 1.21.11 запускает генератор на тестовом сервере.
- Проверены образцы океана, суши, рек, озёр и безопасной точки появления.
- WorldEdit используется только в совместимой с Java 21 версии; вставка схем ограничена по объёму и размеру файла.

### Поселения
- Адаптер использует канонический Core exporter, не вводит второй terrain format.
- Отсутствующие данные не интерполируются как безопасные.
- Flood-risk screening документирован как эвристика, а не гидрологическая симуляция.
- Дороги не пересекают footprints и непроходимые клетки.
- Длина мостового участка ограничена; высотные скачки на суше отклоняются.
- Planner выдаёт JSON-план и QA, но не объявляется готовым к размещению в Minecraft без отдельной runtime-проверки.

## 4. Обязательные проверки перед общей интеграцией

1. Gradle clean test build каждого плагина на Java 21.
2. Python compileall и все unit tests WorldGen, Structures и Settlements.
3. Paper 1.21.11 smoke/runtime проверки.
4. Проверка схем хранения и миграции профилей.
5. Проверка diff и повторного использования общих файлов: `COMPATIBILITY.md`, `docs/PROJECT_START.md`, workflow-файлы и bootstrap Core.
6. Сверка всех base/head зависимостей; не оставлять итоговую ветку за спиной от её базовой ветки.
7. Обновление документации по фактически проверенным возможностям. Не отмечать планируемую или только скомпилированную функциональность как runtime-проверенную.


## 6. Дополнительные условия приёмки Skills / Combat

Статический аудит актуального skill prototype находится в `server/RPG_SYSTEMS_IMPLEMENTATION_AUDIT.md`, §8. До расширения каталога навыков интеграционная ветка должна учитывать следующие блокирующие решения:

- **Target policy:** явно определить, какие цели разрешены для каждого типа умения: hostile mobs, neutral mobs, players, NPC, pets, summons, protected entities и safe zones. Текущий общий ray trace по `LivingEntity` недостаточен как игровая политика.
- **Summon lifecycle:** определить максимум активных спутников на владельца, поведение при повторном призыве, смерти владельца, logout, смене мира, смерти существа и plugin disable.
- **Training transaction:** списание физической валюты и сохранение навыка должны иметь crash-recovery semantics. Компенсация только через последующий Bukkit callback не покрывает остановку процесса.
- **Async shutdown:** незавершённые операции должны оставлять восстанавливаемое состояние. Нельзя делать слепой refund при неизвестном результате записи и нельзя терять списание при неуспешном сохранении.
- **Cooldown:** согласовать, должен ли cooldown переживать рестарт. Для внутриигрового интервала не использовать wall-clock без необходимости; если состояние persistent, определить схему и миграцию.
- **Prerequisite graph:** при регистрации всего каталога проверять missing references и cycles, а не только формат ID и self-reference.
- **Weapon mastery:** определить допустимые источники прогресса и защиту от повторного/контролируемого фарма.

Эти требования не означают, что прототип нужно целиком переписать. Они задают минимальные игровые контракты до добавления PvP, экономики, лута и большого каталога способностей.

## 7. Разделение подтверждений

- Статическое чтение исходников подтверждает наличие методов и проверок, но не корректность их поведения на Paper.
- Unit tests подтверждают только покрытые доменные сценарии.
- Paper integration tests должны покрыть target policy, summon lifecycle, scheduler shutdown, player quit/rejoin и inventory transactions.
- Crash-recovery проверяется отдельным тестом с искусственным прерыванием между списанием и сохранением, а не обычным успешным сценарием.
- Никакой результат PR #8 не переносится автоматически на PR #11: тесты должны выполняться на итоговом интеграционном commit с актуальным ProfileService.

## 5. Текущие ограничения

На дату среза PR #11, #13 и #14 остаются Draft. GitHub Actions для интеграционных веток создал jobs, которые завершились до выполнения шагов; API возвращал `steps=null`, `logs_url=null`, а журналы были недоступны. Поэтому успешные тесты и runtime-проверки этих новых head пока не подтверждены.

До появления доступных логов нельзя считать красный статус доказательством ошибки исходников или зелёным статусом — успешной сборкой. Требуется повторный запуск и разбор фактических логов.

Ни один из интеграционных PR не объединён. Финальное объединение в `main` выполняется только после прохождения критериев приёмки и отдельного согласования.


## Координационный срез — 22.12.2026

### Общая линия интеграции

Общий исходный фундамент — `server/paper-rpg-1.21.11`. От него развивались две основные линии:

- Core: `integration/core-skills-foundation`, PR #11. Включает profile/progression base и skills foundation.
- WorldGen: `world/worldgen-acceptance-and-runtime`, PR #17. Включает генерацию terrain bundle, Paper runtime acceptance и structures integration.

Линии развивались параллельно и разошлись на 588 commits ahead / 122 behind. При этом пересечение изменённых файлов ограничено в основном README, compatibility/startup/roadmap и CI/docs; исходники `plugins/therian-core` и `plugins/therian-worldgen` не конфликтуют напрямую. Для проверки совместимости создана отдельная draft-ветка `integration/core-worldgen-staging`; существующие рабочие ветки не перезаписывались.

Staging включает:
- Core skills foundation;
- WorldGen acceptance branch и последующие pin/path hardening изменения;
- safe world-folder integration и NORMAL-only environment guard;
- Gradle Wrapper 8.14.3, Java 21.0.13 и Paper 1.21.11 build 133 с SHA-256 pin;
- optional QA artifact uploads после подтверждённого отказа GitHub из-за исчерпанной artifact storage quota;
- документированный контракт независимости Core и WorldGen.

### Ветки, которые нельзя сливать напрямую

- PR #19 (character progression) и PR #21 (connected RPG UI) — параллельные расширения от Core skills foundation. #19 отстаёт от актуальной базы на один commit и имеет 133 собственных commits; #21 — отдельная ветка с 331 commit. Перед объединением нужно сравнить изменения общих profile/plugin файлов и выбрать последовательность интеграции.
- PR #149 (startup/shutdown guards) основан на устаревшем состоянии UI branch: head имеет 1 собственный commit и отстаёт от актуальной UI базы на 10 commits. Нужен rebase/reconciliation после стабилизации #21.
- PR #148–#152 — линейная hardening-цепочка на отдельной WorldGen ветке, но она расходится с текущей WorldGen acceptance линией на 115 / 490 commits. Не объединять цепочку целиком. Полезные изменения нужно переносить выборочно: interrupted-pin recovery и entities/poi storage проверки уже перенесены; same-size bundle mutation test уже присутствует в текущем WorldGen test suite; NORMAL-only guard перенесён в staging.
- `integration/platform-architecture-baseline` и `integration/repository-stabilization` — две альтернативные root-build архитектуры, обе без PR и с существенным расхождением от текущей WorldGen линии. Не объединять их одновременно. Текущий staging использует общий checksum-pinned Gradle Wrapper и независимые module builds; root multi-project/composite build остаётся отдельным решением.
- `build/reproducible-gradle-8-14-3` — отдельная ветка без PR; в её `distributionUrl` обнаружено двойное экранирование обратной косой черты. Не использовать её wrapper properties без исправления.

### Что CI действительно подтвердил

- Core build + Paper 1.21.11 smoke: run #50869235072 на `e48e5d38` и run #51015812785 на `fe2ead95` завершились успешно. Они подтверждают базовую загрузку плагина и команду, но не все новые progression/skills сценарии.
- WorldGen terrain bundle + Paper runtime acceptance: run #51010122016 на `ffdc7a7b` завершился успешно. Последующие изменения WorldGen и объединённый staging этим run не покрыты.
- Surface-first terrain QA: run #50869234658 успешен, но это не Paper runtime test.
- В run #51015812785 artifact upload получил явную ошибку исчерпания GitHub Actions artifact storage quota. PR #153 делает только artifact uploads best-effort; compile, unit tests, terrain QA и Paper assertions остаются обязательными.
- Последние jobs в нескольких независимых workflows завершаются до первого шага: `runner_id=0`, пустые `steps`, нет логов. Это не ошибка компиляции или тестов. Глобальная GitHub Status page на момент аудита показывала operational; точная причина runner allocation не доступна через job logs. Нужно проверить Actions billing/usage limits и детали job annotation в настройках владельца репозитория.

### Воспроизводимость сборки

Закреплены:
- Gradle Wrapper 8.14.3 и SHA-256 дистрибутива;
- официальный wrapper JAR с проверенным SHA-256;
- Temurin Java 21.0.13 в Core и WorldGen workflows;
- Paper 1.21.11 build 133 и SHA-256 скачанного JAR;
- optional artifact upload behavior при исчерпанной quota.

Не закреплён весь dependency graph: `paper-api:1.21.11-R0.1-SNAPSHOT` остаётся изменяемой Maven snapshot-зависимостью; dependency lockfiles и Gradle verification metadata ещё не сгенерированы из успешного реального build. Поэтому сборка пока не является полностью byte-for-byte reproducible.

### Блокеры допуска

1. Восстановить GitHub-hosted runner allocation и получить реальные Gradle/JUnit/Paper runs на текущем staging HEAD.
2. Сгенерировать и закоммитить dependency locks и verification metadata после успешного wrapper build.
3. Выполнить один combined Paper 1.21.11 acceptance с обоими JAR, проверкой Core profile persistence и WorldGen `/therianworldgen verify`.
4. Разобрать Core progression/UI ветки #19/#21/#149 до merge.
5. Разобрать отдельную WorldGen hardening цепочку #148–#152; не сливать её целиком.
6. Выбрать один root build strategy вместо двух расходящихся integration branches.
7. Устранить или принять документированный TOCTOU-риск portable Java NIO при замене world container между проверкой родителя и созданием каталога.
8. Выполнить Windows local Paper acceptance script; он пока не запускался на Windows host.

Текущий staging остаётся draft. Ни успешные исторические runs, ни локальные isolated harnesses не заменяют проверки текущего объединённого HEAD.


## 8. Дополнение: общий Core + WorldGen staging и оставшиеся блокеры

- Текущая staging-основа: `integration/core-worldgen-staging`. Core, WorldGen и Structures остаются тремя независимыми Gradle builds. Core не зависит от WorldGen; WorldGen не зависит от Core; только Structures использует WorldEdit 7.3.19. Не вводить межмодульные compile/runtime dependencies.
- В `.github/workflows/world-generation-runtime.yml` уже предусмотрен combined Paper 1.21.11 smoke: сборка трёх JAR, установка Core + WorldGen + Structures + WorldEdit, проверка запуска Core и команды `/therian`, валидация 15 schematics и команда WorldGen verify. Workflow также сохраняет отдельный Core smoke в `therian-core-build.yml`.
- Wrapper 8.14.3, Java 21.0.13 и Paper build 133 закреплены. Добавлена отдельная CI-проверка SHA-256 wrapper JAR, checksum distribution, URL и наличия Unix/Windows scripts.
- Dependency locking включён в каждом plugin build, но lockfiles ещё не созданы: текущие GitHub Actions runners не получают назначение. Не создавать lockfiles вручную. После восстановления CI выполнить команды из `docs/build/gradle-dependency-locking.md` и закоммитить полученные lock state.
- Полная воспроизводимость пока не подтверждена: `paper-api:1.21.11-R0.1-SNAPSHOT` остаётся changing dependency; `verification-metadata.xml` для артефактов и hash-locked Python requirements ещё не сформированы.
- Runtime smoke проверяет запуск и команды, но не заменяет вход реального игрока и проверку сохранения/загрузки профиля после рестарта. Отдельно остаётся сценарий повреждённого terrain bundle: отказ WorldGen не должен отключать Core или повреждать уже существующий мир.
- Инвентаризация репозитория на момент аудита: 194 ветки, все без branch protection; 151 открытый PR, все Draft, 93 разных base-ветки; 43 ветки без открытого PR. Нужна одна утверждённая интеграционная очередь и правила защиты веток. Не объединять альтернативные integration baselines автоматически.
