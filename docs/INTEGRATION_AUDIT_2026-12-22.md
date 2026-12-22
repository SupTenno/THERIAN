# Интеграционный аудит THERIAN — 22.12.2026

**Статус:** Draft staging report. Срез зафиксирован на дату аудита; он не означает, что все открытые PR проверены построчно или что staging готов к production.

## 1. Инвентаризация GitHub

Staging PR #173: latest code-tested HEAD `e2ecc49a0cdf06db4a904b99a282c936927fc9ca`, base `b34e2d69828e3066cf4f3cdad6fe048d34c3ab8e`, 48 changed files, Draft/mergeable. Combined workflow now includes Core build + `/therian`, WorldGen `/therianworldgen verify` and Structures validation.

На момент снимка GitHub API показывал:

- Последняя инвентаризация: 200 веток, 156 открытых PR и 44 ветки без открытого PR. Снимок динамический: параллельные ветки продолжают обновляться.
- основные префиксы веток: `fix` — 100, `integration` — 38, `build` — 8, `docs` — 7, `ops` — 7, `world` — 7, `server` — 6.

Ветки без открытого PR не удалялись: среди них есть рабочие интеграционные и альтернативные архитектурные линии. Большое количество веток и PR требует дальнейшей поэтапной сверки; полный построчный аудит всех 150 PR не следует считать завершённым.

Наши изменения не записывались в `main`. Во время аудита `main` независимо продвинулся с `3b3cca18e112a584de718260a1b6e021d31ce569` до `b70367e43ee4ba09a617ec3830945fe1e5e67fc8` (commit message: `Remove misplaced research report from default branch`).

## 2. Основные линии Core и WorldGen

Общий ранний фундамент — `server/paper-rpg-1.21.11`.

| Линия | Ветка / PR | Состояние |
|---|---|---|
| Core foundation | `server/core-foundation-hardening`, PR #6 | Базовый Core build + Paper smoke исторически прошёл; ветка Draft |
| Core skills | `integration/core-skills-foundation`, PR #11 | Профили, progression и skills; текущая ветка не получила полноценного CI из-за runner allocation |
| WorldGen pipeline | `world/generation-pipeline-hardening`, PR #13 | Развитие terrain pipeline |
| Settlements planner | `integration/settlement-planner`, PR #14 | Отдельная линия планирования поселений |
| WorldGen runtime | `world/worldgen-acceptance-and-runtime`, PR #17 | Paper runtime acceptance и structures integration |
| World pin/path | `fix/worldgen-sidecar-bounded-read`, PR #77 | Sidecar, pin, storage path и восстановление мира |
| Safe generator integration | `fix/worldgen-world-folder-helper-integration`, PR #164 | Подключает безопасное создание world folder и NORMAL-only guard; основан на #77 |
| Artifact quota | `fix/worldgen-artifact-quota-tolerant`, PR #153 | QA artifact uploads больше не прерывают тестовую job при исчерпании quota |
| Reproducible toolchain | `build/reproducible-gradle-and-paper-toolchain`, PR #156 | Wrapper, Java и Paper runtime inputs закреплены; основан на #153 |
| Plugin boundary | `docs/core-worldgen-plugin-boundary`, PR #159 | Документирует независимость Core и WorldGen |
| Combined staging | `integration/core-worldgen-staging`, PR #173 | Сводит Core skills, WorldGen hardening и pinned toolchain для совместной проверки |

Core skills и WorldGen runtime развивались параллельно: относительно друг друга линии расходятся на 588 commits ahead / 122 behind. Пересечение изменённых файлов ограничено главным образом документацией и CI; исходники `plugins/therian-core` и `plugins/therian-worldgen` не конфликтуют напрямую. Для проверки объединения создана текущая ветка `integration/core-worldgen-staging`.

## 3. Другие расходящиеся ветки

### Core progression и UI

- PR #19 (`server/character-progression-foundation`) расходится с актуальной Core skills base: 133 commits ahead / 1 behind.
- PR #21 (`ui/connected-rpg-screens`) является отдельным расширением от Core skills base: 331 commits ahead / 0 behind.
- PR #149 (`fix/startup-and-shutdown-guards-v1`) основан на устаревшем состоянии UI branch: 1 commit ahead / 10 behind относительно текущей ветки UI.

Эти PR не объединять автоматически. Сначала нужно сравнить общие изменения `TherianPlugin`, `ProfileService`, profile storage и UI lifecycle, затем определить последовательность интеграции.

### WorldGen pin hardening chain

PR #148–#152 образуют линейную цепочку на отдельной ветке. Вся цепочка расходится с основной WorldGen acceptance линией на 115 / 490 commits. Не объединять её целиком.

Полезные проверки уже перенесены или найдены в текущей линии:
- восстановление после оставшегося временного pin-файла;
- принятие опубликованного pin, если авария оставила его временное hard-link имя;
- запрет привязки legacy world с данными в `entities` или `poi`;
- запрет symlink и объекта неправильного типа для `region`, `entities`, `poi`;
- тест same-size bundle mutation уже есть в текущем `WorldGenDataTest`;
- NORMAL-only environment guard перенесён в staging.

### Альтернативные root build ветки

`integration/platform-architecture-baseline` и `integration/repository-stabilization` — две разные root-build архитектуры без открытого PR; они расходятся между собой и с текущей WorldGen линией. Не объединять их одновременно.

- `build/pinned-gradle-wrapper-v1` — дочерняя ветка platform architecture baseline.
- `build/reproducible-gradle-8-14-3` — отдельная ветка от repository-stabilization; в её `distributionUrl` обнаружено двойное экранирование обратной косой черты. Не использовать этот wrapper properties без исправления.

Текущий staging оставляет плагины отдельными Gradle builds и использует общий wrapper через `-p`. Решение о composite build или root multi-project build отложено до отдельного архитектурного review.

## 4. Что реально проверялось

### Исторические успешные проверки

| Проверка | Run | Commit | Что подтверждает |
|---|---:|---|---|
| Core build + Paper smoke | 50869235072 | `e48e5d38` | Core JAR собран, Paper 1.21.11 запущен, плагин включён, базовая команда отвечает |
| Core build + Paper smoke | 51015812785 | `fe2ead95` | Дополнительный Core foundation build/smoke |
| WorldGen bundle + Paper runtime acceptance | 51010122016 | `ffdc7a7b` | Исторический полный runtime acceptance WorldGen на Paper 1.21.11 |
| Surface-first terrain QA | 50869234658 | `e48e5d38` | Проверка исходного terrain pipeline; это не Paper runtime test |

Эти runs подтверждают соответствующие исторические baseline commits. Они не покрывают все последующие изменения и не доказывают готовность текущей объединённой staging-ветки.

### Какие CI workflows существуют

1. `.github/workflows/therian-core-build.yml` — Core compile/build, JUnit и Paper smoke test с проверкой загрузки плагина и базовой команды.
2. `.github/workflows/world-generation-runtime.yml` — Python pipeline/tests, генерация bundle, Gradle tests/build Core, WorldGen и Structures, совместный Paper 1.21.11 runtime acceptance и QA artifacts. Теперь он устанавливает оба JAR, проверяет загрузку Core и команду `/therian`, затем запускает structures validation и `/therianworldgen verify`.
3. `.github/workflows/surface-first-validation.yml` — исходные terrain generation/QA проверки; не заменяет runtime test плагина.
4. `.github/workflows/repository-quality.yml` — Markdown links, JSON и структурные проверки репозитория.

### Реальные сбои и исправления

- Run `51015812785` подтвердил отказ GitHub artifact upload: `Artifact storage quota has been hit`. В PR #153 загрузка schematics и test-world переведена в best-effort. `continue-on-error` применяется только к upload-artifact; compile, JUnit, terrain QA и Paper assertions остаются обязательными.
- Несколько последних jobs в независимых workflows завершаются до первого шага: `runner_id=0`, пустой `steps`, отсутствуют логи. Это не свидетельство ошибки кода. GitHub Status page на момент проверки показывала operational: https://www.githubstatus.com/. Точная причина назначения runner недоступна в job logs; владельцу репозитория нужно проверить Actions usage/billing limits и job annotations.
- Staging PR #173: текущий HEAD `9dccba1db5d3869c8fbbdb8bed9d0dec084a660d`. Последний полный набор runs — `51155269657` (Core smoke), `51155269701` (combined Core + WorldGen Paper runtime) и `51155270017` (repository quality). Все три jobs завершились до первого шага с `runner_id=0`, `steps=[]`, без логов. Это подтверждает, что на текущем HEAD CI всё ещё не дошёл до выполнения кода; Gradle/JUnit/Paper проверки не подтверждены.

## 5. Core и WorldGen: согласованная граница

- THERIAN Core (`plugin.yml: name: THERIAN`) владеет UUID профилями, progression, навыками, командами, сохранением и lifecycle игровых сервисов.
- WorldGen (`plugin.yml: name: THERIANWorldGen`) владеет terrain bundle, ChunkGenerator/BiomeProvider, биомами, world pin и QA генерации.
- В plugin descriptors нет обязательной зависимости Core ↔ WorldGen. Это правильная базовая архитектура: оба плагина должны запускаться независимо.
- Core не должен читать/менять terrain bundle или world pin. WorldGen не должен создавать/изменять player profiles, XP или навыки.
- Схема профиля и версия terrain bundle версионируются отдельно.
- Будущая интеграция допускается только через явно определённый публичный API/service contract; прямые импорты классов и reflection coupling запрещены.

## 6. Воспроизводимая сборка

В staging закреплены:

- Gradle Wrapper 8.14.3; wrapper JAR SHA-256: `7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172`.
- Gradle distribution SHA-256: `bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531`.
- Temurin Java 21.0.13 для Core/WorldGen CI.
- Paper 1.21.11 build 133; JAR SHA-256: `2b1e11c038d4ea44d7932c3bbd00c41b120f7e5b7824dd008fdc4dd18e5e8db1`.
- Core build workflow запускает root wrapper из корня репозитория; WorldGen/Structures также используют `./gradlew -p ...`.

**Полная byte-for-byte воспроизводимость пока не достигнута.** Gradle builds по-прежнему разрешают mutable `io.papermc.paper:paper-api:1.21.11-R0.1-SNAPSHOT`; dependency lockfiles и Gradle verification metadata ещё не созданы из реально успешного resolved build.

## 7. Проверки текущего staging

- `TerrainBundlePinTest`: 26 методов.
- `TerrainBundleIntegrityTest`: 9 методов.
- `TherianWorldGenPluginTest`: 10 методов (включая отказ от symlink world-folder с отсутствующей целью).
- `TherianChunkGeneratorTest`: 21 метод.
- Isolated Java 21 path-safety harness: 6/6 PASS, `javac -Xlint:all -Werror`.
- Isolated Java 21 world-storage harness: 4/4 PASS.
- Эти harnesses работают на копиях helper/path-resolution logic; они не являются Gradle/JUnit или Paper runtime acceptance.

## 8. Оставшиеся блокеры

1. Восстановить GitHub-hosted runner allocation и получить реальные CI jobs на текущем staging HEAD.
2. Создать dependency lockfiles и Gradle verification metadata после успешного wrapper build.
3. Получить успешный run нового combined Paper 1.21.11 workflow с обоими JAR: Core enable + `/therian`, structures validation и WorldGen `/therianworldgen verify`; затем отдельно проверить player profile load/save/restart.
4. Согласовать Core progression/UI PR #19/#21/#149 до их интеграции.
5. Разобрать WorldGen hardening PR #148–#152 выборочно, не сливая расходящуюся ветку целиком.
6. Выбрать одну root build architecture вместо двух альтернативных integration branches.
7. Выполнить Windows Paper acceptance script на реальном Windows host.
8. Закрыть или принять документированный TOCTOU-риск Java NIO между проверкой world container и созданием дочернего каталога.
9. Не заявлять поддержку Nether/End/custom dimensions: текущий terrain bundle предназначен только для `World.Environment.NORMAL`.

**Решение:** staging остаётся Draft. Не переводить его в production-ready и не объединять до прохождения текущих Gradle/JUnit/Paper checks и combined runtime acceptance.


## Последующие изменения после первичного снимка

- PR #175 добавил исправление фикстур WorldGen: mock `WorldInfo` и `World` теперь возвращают `World.Environment.NORMAL`, а generator callbacks не получают `null`. Эти две тестовые правки перенесены в staging commit `71551f05c6cde68e73b06f1f0b17371eeef4f8c4`; PR #175 оставлен открытым, чтобы исправление попало и в базовую WorldGen ветку.
- PR #176 (`build/gradle-locking-wrapper-checks`) — отдельная активная подготовка: проверка wrapper JAR/distribution SHA-256, `lockAllConfigurations()` во всех трёх Gradle builds и задачи генерации lock state. На последнем проверенном HEAD `d95de9dc` lockfiles и `gradle/verification-metadata.xml` ещё отсутствовали; PR отставал от текущего staging на 2 commits и опережал на 5. Его CI также завершался до первого шага с runner_id=0.
- В PR #176 обнаружен пропущенный фильтр: `gradle/**`, `gradlew`, `gradlew.bat` добавлены в `push.paths` combined WorldGen workflow, но не в `pull_request.paths`. Комментарий с замечанием оставлен в PR #176.
- PR #162 дублирует исправление вызова Core Wrapper из корня; соответствующий вызов уже используется в staging. PR #171 включает dependency locking, но основан на альтернативной platform-architecture ветке; не переносить его целиком.
- PR #168 содержит альтернативный all-plugin runtime smoke workflow на другой архитектурной базе; staging уже имеет собственный combined Paper workflow, поэтому автоматическое объединение не требуется.
- Python requirements в `tools/worldgen/requirements.txt` по-прежнему задают диапазоны `numpy>=1.26`, `Pillow>=10.0`, `scipy>=1.11`, а не точные версии и hashes. PR #174 проверяет соответствие импортов зависимостям, но не закрепляет версии; Python build environment тоже пока не воспроизводим.
