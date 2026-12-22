# THERIAN — состояние интеграции и оставшиеся блокеры

**Срез:** 22.12.2026, после обновления PR #165.  
**Рабочая интеграционная ветка:** `integration/repository-stabilization`.  
**Проверяемая платформа:** Minecraft Java 1.21.11 / Paper 1.21.11 / Java 21.  
**Статус:** аудит и план интеграции; это не подтверждение готовности к релизу.

## 1. Инвентаризация Git

- GitHub Branch Search вернул **186 веток**; следующая страница пуста.
- Поиск открытых PR вернул верхние **100 результатов** (лимит запроса). Все 100 находятся в Draft, поэтому общее число открытых PR — не менее 100, а не обязательно ровно 100.
- Среди проверенных PR `#75`, `#86` и `#99` GitHub возвращает `mergeable=false`. Их нельзя считать готовыми к интеграции.
- `main` остаётся минимальным каркасом. Основная разработка распределена по feature/integration веткам.
- Текущая защита веток и rulesets не подтверждена: ранее проверенные refs возвращали `protected=false`, а чтение подробных rulesets через API недоступно. Нужна проверка владельцем в GitHub Settings → Rules → Rulesets.

### Основные линии разработки

| Область | Ветки / PR | Состояние и зависимость |
|---|---|---|
| Общая интеграция | `integration/repository-stabilization` | Содержит корневую Gradle multi-project сборку, Core, WorldGen, Structures, settlement runtime и operations. Выбрана как рабочая база, но ещё не прошла полную приёмку. |
| Core UI / RPG | `server/paper-rpg-1.21.11` → `ui/connected-rpg-screens`; PR #149, #138, #136 | Полная линия профилей, навыков и GUI развивается отдельно от общей интеграционной ветки. |
| Core progression | `integration/core-skills-foundation`, `integration/core-progression-ui`, `integration/core-progression-ui-current`; PR #160 и зависимые fixes | Несколько разошедшихся вариантов Core. Не переносить целиком поверх интеграционной версии. |
| WorldGen | `world/worldgen-acceptance-and-runtime`, `integration/worldgen-shared-architecture` и цепочка loader/pin/QA | Отдельная линия генератора, terrain bundle и world pin. |
| Platform baseline | `integration/platform-architecture-baseline`; PR #154, #157, #161 | Альтернативная интеграционная основа с version catalog и проверкой build graph. |
| Settlement runtime | `integration/settlement-runtime-v2`; PR #96 → #101 → #115 → #102/#129; отдельно #103 | Runtime-контракты и генератор построек. Зависимые PR проверять в порядке цепочки. |
| Core/WorldGen boundary | PR #159 | Предлагает контракт владения и независимой загрузки плагинов; пока Draft и находится на отдельной WorldGen-ветке. |

Ветки `integration/repository-stabilization`, `integration/platform-architecture-baseline`, `ui/connected-rpg-screens` и WorldGen integration line имеют расходящуюся историю. Слияние этих линий одним merge-коммитом без портирования и проверки пересечений файлов небезопасно.

## 2. Согласованная граница Core и WorldGen

Предлагаемый контракт PR #159 верен как направление и должен быть перенесён в каноническую интеграцию:

- **THERIAN Core** владеет UUID игрока, профилем, XP/уровнем/атрибутами, навыками, командами, сериализацией, миграциями и lifecycle игровых сервисов.
- **WorldGen** владеет природными слоями, экспортом и форматом `THERIAN1`, terrain bundle, `ChunkGenerator`, `BiomeProvider`, world pin и проверками мира.
- **Settlements / Structures** потребляют канонические terrain/plan contracts, оценивают площадки и выполняют контролируемое размещение. Они не создают вторую heightmap и не меняют формат terrain bundle самостоятельно.
- Core и WorldGen должны загружаться независимо. В текущих `plugin.yml` у них нет обязательной зависимости друг от друга; Structures зависит от WorldEdit.
- Версия профиля игрока и версия terrain bundle независимы. Изменение одной схемы не должно мигрировать или сбрасывать другую.

### Обнаруженный риск при переносе Core

В `integration/repository-stabilization` в `ProfileService` есть serialized backup barrier: он блокирует новые profile operations, дожидается очереди storage executor и обеспечивает согласованный snapshot для live backup.

В более развитых Core ветках (`ui/connected-rpg-screens` и `integration/core-progression-ui-current`) этого barrier в `ProfileService` нет. При этом в них есть расширенные UI/skills/progression и training transaction работы.

**Следствие:** нельзя заменять интеграционный Core целиком содержимым UI/progression ветки. Нужно объединить расширенные сервисы с backup barrier, сохранить единственный ProfileService как владельца состояния и добавить тесты, доказывающие, что все новые операции соблюдают barrier и shutdown semantics.

## 3. Что реально запускается в CI

Активны workflow Core build, WorldGen runtime и integration gate. Наличие workflow не означает, что тесты выполнились.

### Текущий сбой runner allocation

В свежих Core, WorldGen и repository-quality runs Jobs API возвращает:

- `runner_id: 0`;
- пустой `runner_name`;
- `steps: []`;
- job завершается через несколько секунд, до первого шага;
- логи job недоступны (404), потому что исполнявшиеся шаги отсутствуют.

Примеры: Core run `51149112813`, WorldGen run `51149112834`, repository-quality run `51149113001`; также та же картина в run `51149607019` и Core wrapper-fix run `51150000325`.

Это **не падение unit test, Gradle или Paper**: runner не был назначен. Точная причина на уровне аккаунта GitHub не раскрывается доступным API. Владелец репозитория должен проверить:
1. включены ли GitHub Actions для private repository;
2. доступность GitHub-hosted runners и разрешённые runner labels;
3. лимит Actions minutes / billing spending limit;
4. нет ли repository/organization policy, запрещающей запуск workflow.

Не менять `runs-on: ubuntu-latest` вслепую: это стандартная GitHub-hosted метка, а текущий job вообще не получает runner.

### Отдельная историческая проблема с artifact quota

Run `51013025076` имел назначенный runner и выполнил Python compile/tests. Он упал на шаге публикации `therian-original-structure-schematics` с `Artifact storage quota has been hit`; все последующие генерация, Gradle и Paper шаги были пропущены.

- PR #153 делает обе artifact публикации best-effort и позволяет проверкам продолжаться.
- PR #158 исправляет только одну публикацию и является альтернативной, менее полной веткой.
- Предпочтительнее проверять цепочку #153 → #156, а не принимать обе альтернативы одновременно.

### Другие CI исправления

- PR #154 снимает чрезмерно узкий branch filter у surface-first QA, чтобы релевантные PR не пропускали terrain validation.
- PR #157 исправляет подпись WorldEdit в workflow: фактическая версия — 7.3.19, а не 7.4.6; сама зависимость не меняется.
- PR #163 добавляет Wrapper и фиксирует Gradle/Paper inputs для общей интеграционной ветки.
- В PR #163 найден пустой `with:` у шага Gradle; stacked PR #165 удаляет этот null-valued ключ.
- В PR #156 Core wrapper запускался из `plugins/therian-core` по пути `./gradlew`, где wrapper отсутствует. Stacked PR #162 убирает неверный `working-directory` и запускает wrapper из корня.

## 4. Paper 1.21.11: что подтверждено

### Подтверждённая базовая проверка Core

Run `51015812785` завершился успешно. Jobs API показывает назначенный runner и успешные шаги:
- Gradle build Core;
- подготовка изолированного Paper 1.21.11;
- установка Core JAR;
- запуск сервера;
- проверка включения плагина и команды `/therian`;
- штатная остановка сервера.

Этот результат относится к более раннему Core foundation commit `fe2ead95`, а не к текущей UI/skills ветке и не ко всем последним PR. Он доказывает работоспособность базового Core на Paper 1.21.11, но не заменяет повторную проверку текущего Core.

### Текущая конфигурация плагинов

- Core: `api-version: 1.21`, main `net.therian.core.TherianPlugin`, команда `/therian`.
- WorldGen: `api-version: 1.21`, `load: STARTUP`, команда `/therianworldgen`.
- Structures: `api-version: 1.21`, `load: POSTWORLD`, обязательная зависимость только от WorldEdit.
- Ни Core, ни WorldGen не требуют другой плагин для загрузки.

Текущий Paper runtime для WorldGen и combined Core + WorldGen + Structures acceptance ещё не подтверждён. Нужен отдельный изолированный сервер Paper 1.21.11 с обоими JAR и проверкой обычного клиента Minecraft Java без Fabric/Forge/NeoForge.

## 5. Воспроизводимая сборка

### Уже подготовлено в кандидатных PR

- Gradle Wrapper 8.14.3.
- SHA-256 Gradle distribution: `bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531`.
- SHA-256 Wrapper JAR: `7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172`.
- Temurin Java 21.0.13.
- Paper 1.21.11 build 133, SHA-256 `2b1e11c038d4ea44d7932c3bbd00c41b120f7e5b7824dd008fdc4dd18e5e8db1`.

Основной кандидат для общей интеграционной ветки — PR #163, поскольку он направлен непосредственно в `integration/repository-stabilization`. PR #161 содержит отдельную Wrapper/build-graph линию на `integration/platform-architecture-baseline`; PR #156 — похожий toolchain на WorldGen branch chain. Не следует независимо принимать три копии Wrapper в один итоговый граф. Сначала выбрать целевую интеграционную ветку, затем перенести нужные отличия.

### Что ещё не делает сборку полностью воспроизводимой

Модули по-прежнему используют `io.papermc.paper:paper-api:1.21.11-R0.1-SNAPSHOT`. Snapshot координата изменяема. В общей интеграционной ветке ещё нет сгенерированных Gradle dependency lockfiles и `gradle/verification-metadata.xml` с проверкой SHA-256 транзитивных артефактов.

Следовательно, Wrapper, Java и сервер Paper можно зафиксировать, но **полный dependency graph пока не byte-for-byte reproducible**. Lockfiles и verification metadata следует генерировать только после успешного разрешения зависимостей на доступном runner, затем сохранять в Git и проверять в CI.

## 6. Оставшиеся блокеры

| Приоритет | Блокер | Что требуется |
|---|---|---|
| P0 | GitHub Actions не назначает runner | Проверка Actions/billing/runner policy владельцем репозитория |
| P0 | Нет единой проверенной линии Core + WorldGen | Выбрать integration base и согласовать портирование без потери существующих изменений |
| P0 | Backup barrier отсутствует в развитых Core ветках | Перенести barrier в полный Core и покрыть все новые profile operations |
| P1 | Полная воспроизводимость зависимостей не достигнута | Сгенерировать и закоммитить lockfiles + SHA-256 verification metadata |
| P1 | Текущие Core/WorldGen изменения не прошли CI | Восстановить runner и выполнить Gradle/JUnit/Python tests |
| P1 | Нет свежего combined Paper acceptance | Запустить Core + WorldGen + Structures на Paper 1.21.11 |
| P1 | Есть разветвлённые toolchain PR | Свести #163/#165, #156/#162 и #161 к одной выбранной интеграционной линии |
| P2 | Artifact storage quota | Проверить и принять полный best-effort fix #153 |
| P2 | PR #75/#86/#99 не mergeable | Разобрать конфликты/отставание отдельно, не закрывать автоматически |
| P2 | Branch protection не подтверждена | Включить и проверить rulesets/required checks после восстановления CI |

## 7. Рекомендуемый порядок дальнейшей работы

1. Владелец устраняет runner allocation blocker в GitHub Settings/Billing.
2. Проверяется PR #163 и его зависимый YAML fix #165; перед merge обновить base SHA.
3. Выбрать один Wrapper/toolchain track и не дублировать его из #156/#161.
4. Перенести Core/WorldGen boundary contract из PR #159 в выбранную интеграционную линию.
5. Интегрировать RPG Core, сохранив backup barrier и добавив tests для profile operations, transaction journal и shutdown.
6. После успешного Gradle build создать dependency locks и verification metadata.
7. Выполнить отдельные Core и WorldGen smoke tests, затем combined Paper 1.21.11 acceptance.
8. Только после реальных успешных логов снимать Draft и обсуждать merge.

До выполнения этих пунктов THERIAN остаётся в состоянии активной разработки, а не release-ready.


## 8. Повторная сверка — 22.12.2026, 22:50 МСК

### 8.1. Обновлённая инвентаризация

- Branch Search: **196 веток** (100 + 96, следующая страница пуста).
- REST API открытых PR: **154 PR** (100 + 54, третья страница пуста); все возвращённые открытые PR имеют статус Draft.
- Следовательно, прежняя цифра 186 веток устарела. Инвентаризацию следует обновлять перед каждым новым интеграционным решением.

### 8.2. Новые линии сборки и интеграции

| PR | Ветка / base | Что добавляет | Вывод |
|---|---|---|---|
| #172 | `integration/platform-unified-baseline` / `integration/worldgen-overworld-only-guard` | Composite Gradle build Core, WorldGen и Structures, общий version catalog, platform workflow | Кандидат на общий build graph |
| #170 | `build/platform-unified-wrapper-v3` / `integration/platform-unified-baseline` | Wrapper 8.14.3 с SHA-256 distribution pin, Temurin 21.0.13, Paper build 133 с SHA-256 pin, запуск `./gradlew verifyAll`, combined Core + WorldGen smoke | Хорошее продолжение #172; остаётся Draft до реального запуска |
| #171 | `build/enable-gradle-dependency-locking-v1` / `integration/platform-architecture-baseline` | Включает dependency locking в трёх самостоятельных Gradle builds и добавляет задачу разрешения конфигураций | Lock-файлы ещё не сгенерированы. Ветка основана на другой платформенной линии |
| #173 | `integration/core-worldgen-staging` / `fix/worldgen-world-folder-helper-integration` | Совместный Paper smoke Core + WorldGen + Structures, Wrapper и отдельная сборка каждого модуля | Полезная runtime-интеграция, но на этой линии нет корневых `settings.gradle.kts` и `build.gradle.kts`; единого Gradle graph она не заменяет |
| #174 | `build/audit-worldgen-python-dependencies-v1` / `integration/platform-architecture-baseline` | Проверяет соответствие Python imports файлу requirements.txt | Дополнительный quality gate; результат пока не подтверждён запуском CI |

### 8.3. Нельзя механически объединить платформенные линии

GitHub compare показал:
- `integration/platform-architecture-baseline` и `integration/platform-unified-baseline` разошлись: 69 commits ahead / 29 behind в сравнении направлений.
- `integration/core-worldgen-staging` и `integration/platform-unified-baseline` также разошлись: 737 ahead / 124 behind.
- PR #171 поэтому нельзя просто поставить следующим PR поверх #170. Его locking changes нужно переносить в выбранную платформенную базу отдельным проверяемым изменением; не переносить всю расходящуюся историю.
- Аналогично, из #173 следует отдельно проверить и перенести нужные WorldGen world-folder safety/runtime изменения, а не сливать всю ветку целиком.

### 8.4. Повторно подтверждённый CI blocker

Для PR #170 run `51152753285` Jobs API вернул:
- job завершился за 6 секунд;
- `runner_id=0`, `runner_name=""`;
- `steps=[]`;
- логов выполнения шагов нет.

Та же картина наблюдается у Core, WorldGen и repository-quality runs этого SHA, а также у четырёх jobs PR #165 (run `51150778655`). Следовательно, пустой `with:` в #163 действительно исправлен в #165, но он не объясняет текущие общие отказы. Код сборки и тесты не стартовали. Переключение `runs-on` или дальнейшие правки Gradle не устранят подтверждённый runner allocation blocker.

### 8.5. Решение по архитектуре и сборке

Целевая граница остаётся следующей:
- Core — профиль игрока, прогрессия, навыки, транзакции и lifecycle.
- WorldGen — terrain bundle, его проверка/закрепление за миром, ChunkGenerator и BiomeProvider.
- Structures/Settlements — потребители terrain/plan contracts; не создают второй источник рельефа и не меняют формат bundle самостоятельно.

В качестве **кандидата** для единого build graph предпочтительна линия #172 → #170: она содержит корневой composite build и общий version catalog. Это пока не окончательный выбор runtime-базы: нужно сравнить WorldGen world-folder safety и актуальные Core transaction/lifecycle fixes с #173 и соответствующими feature-ветками до переноса.

Воспроизводимость остаётся частичной:
- Wrapper distribution, Java и Paper server build закреплены.
- Paper API всё ещё задан mutable координатой `1.21.11-R0.1-SNAPSHOT`.
- В #171 есть только механизм locking; фактические lock-файлы и verification metadata отсутствуют.
- Python requirements пока не представлены полным hash-locked транзитивным lock-файлом; #174 проверяет только соответствие импортов декларациям.

### 8.6. Следующие действия

1. Владелец репозитория проверяет GitHub Actions runner availability, billing limits и repository/organization Actions policy. До этого CI нельзя использовать как источник результатов.
2. Продолжить статическую сверку #172/#170 против #173: проверить, какие конкретные WorldGen и Core исправления отсутствуют в платформенной базе.
3. Перенести только необходимые изменения world-folder safety, Core lifecycle/transaction и dependency locking в одну выбранную интеграционную линию.
4. После восстановления runner выполнить общий Wrapper build, Python tests, отдельные и combined Paper 1.21.11 smoke tests.
5. Только после успешных разрешений зависимостей сгенерировать и проверить Gradle lockfiles и dependency verification metadata; отдельно закрепить Python transitive dependencies и hashes.

Ни один из перечисленных PR не объединён этим обновлением. `main` и чужие ветки не изменялись.

## 9. Core и WorldGen: проверка переносимости — 22.12.2026

### 9.1. Core: PR #173 нельзя переносить целиком

Сравнение фактических файлов `build/platform-unified-wrapper-v3` и `integration/core-worldgen-staging` показало, что это не две одинаковые реализации Core.

| Область | Unified platform (#170) | Core/WorldGen staging (#173) | Решение |
|---|---|---|---|
| ProfileService | Содержит `readPersisted`, `saveAndReconcile`, обработку отказа постановки задач и более полный shutdown path | Есть load/snapshot/learnSkill/unload, но отсутствуют `readPersisted` и reconciliation helper | Сохранить unified ProfileService; переносить только нужные новые доменные изменения |
| Training transactions | Есть `TrainingTransactionService`, `TrainingTransactionJournal`, `TrainingTransactionCoordinator`, ownership/recovery flow | Эти классы отсутствуют в изменённых файлах и не подключены в `TherianPlugin` | Не принимать scroll/mentor flow без durable transaction journal |
| Skill scroll | Резервирование инвентаря, durable PREPARED/RESERVED состояния, reconciliation через чтение persisted profile, recovery-required блокировка | In-memory pending set, удаление предмета, затем `learnSkill`; при ошибке — возврат предмета | Старый flow не переносить: неоднозначный результат записи может вернуть расходник при уже сохранённом навыке; после рестарта нет журнала для разрешения такого исхода |
| ProfileStorage | Schema v2, backup handling, path validation, NOFOLLOW checks и `StoragePathLocks` | Schema v2 и backup handling есть, но в файле нет `StoragePathLocks` и проверок `NOFOLLOW_LINKS` | Сохранить безопасную реализацию unified; отдельно сравнить тесты миграции/backup |
| Plugin lifecycle | Проверяет command/config paths до регистрации, поднимает profile и transaction services, корректно завершает оба executor | Создаёт только ProfileService; transaction service отсутствует | Сохранять unified lifecycle и порядок shutdown |

Ключевой источник риска — старый `SkillScrollListener` в #173: он удаляет свиток до асинхронного сохранения навыка и при ошибке возвращает свиток. Если запись профиля фактически успела попасть на диск, но операция сообщила об ошибке, компенсация может создать одновременно сохранённый навык и возвращённый свиток. В unified линии этот класс операций проходит через durable journal и сверку фактически сохранённого профиля.

В #173 есть полезные изменения ProfileService и тесты его lifecycle, но их нельзя считать заменой транзакционного протокола. Перед интеграцией нужно перенести только отсутствующие доменные функции в unified Core, сохранив journal/coordinator и добавить regression tests для всех источников обучения: mentor, scroll и иные будущие расходники.

### 9.2. WorldGen: совместить создание каталога и повторную проверку pin

В WorldGen найдены две взаимодополняющие реализации:

- PR #164, являющийся base для #173, добавляет `TerrainBundlePathSafety.createDirectChildDirectory`. Helper проверяет символические ссылки, проверяет identity родительского каталога до и после создания и вызывается в `getDefaultWorldGenerator`. Для него есть unit tests.
- Unified platform (#170) переносит проверку пути в `TerrainBundlePin.resolveWorldFolder` и выполняет `pinWorld` из генератора. `TherianChunkGenerator` перепроверяет identity каталога мира при генерации, чтобы обнаружить замену папки после первоначального pin.

При этом unified `getDefaultWorldGenerator` вызывает `resolveWorldFolder`, но не вызывает явное создание каталога; сам `TerrainBundlePin.verifyOrCreate` требует уже существующую папку. Вызов pin происходит позже из генератора. Это не доказывает runtime-дефект: Paper может создать каталог до первого вызова генерации. Но это отличие от #164, и его нельзя оставлять без проверки на реальном Paper 1.21.11.

Решение для переноса:
1. Сохранить unified per-world pin и повторную проверку identity при генерации.
2. Проверить жизненный цикл каталога в реальном Paper: момент вызова `getDefaultWorldGenerator`, создание world folder и первый `generateNoise`.
3. Если Paper не гарантирует каталог к первому вызову генератора, перенести проверенный direct-child helper из #164 в unified `TerrainBundlePathSafety`, не ослабляя текущие traversal/symlink проверки.
4. Добавить runtime acceptance для нового мира, существующего unpinned мира с region data, замены каталога между генерацией чанков и повторного запуска сервера.

### 9.3. Итог переносимости

- **Core:** основой оставить unified platform; из #173 не переносить ProfileService/ProfileStorage/scroll listener целиком. Изменения должны быть точечными и проходить через транзакционный coordinator.
- **WorldGen:** основой оставить unified pin replacement guard; из #164/#173 перенести и согласовать безопасное создание прямого дочернего каталога после проверки runtime lifecycle.
- **Текущий статус:** это статический аудит кода и тестовых сценариев. Никакие unit tests или Paper runtime acceptance для этих новых сравнений не запускались из-за runner allocation blocker.

### 9.4. Покрытие тестами и недостающие acceptance-сценарии

По файлам тестов в unified platform branch найдены следующие проверки (это подсчёт объявленных `@Test`, не результат их выполнения):

| Набор | Тестов | Что покрыто |
|---|---:|---|
| `ProfileServiceTest` | 22 | shutdown, сериализация операций, неудачные и неоднозначные записи, reconciliation persisted state |
| `TrainingTransactionJournalTest` | 15 | переходы состояний, восстановление журнала, валидация записей и symlink rejection |
| `TrainingTransactionServiceTest` | 4 | последовательность операций, shutdown и отказ задач |
| `TerrainBundlePinTest` | 13 | atomic pin, параллельный первый запуск, повреждённые pin, legacy chunk storage и замена world folder |
| `TherianWorldGenPluginTest` | 6 | generator ID, traversal, symlink container/world folder и spawn clearance |

**Недостающие проверки:**

1. В дереве тестов unified Core нет `TrainingTransactionCoordinatorTest`. Журнал, сервис и ProfileService тестируются по отдельности, но orchestration-переходы между PREPARED → RESERVED → LEARNED/REFUNDED/RECOVERY_REQUIRED не имеют отдельного unit-level набора.
2. Нет отдельной проверки полного scroll flow на повторном входе после аварийного завершения между резервированием предмета, сохранением навыка и финализацией journal record.
3. Для WorldGen unit tests проверяют pin на уже существующем каталоге. Нет Paper runtime acceptance, который подтверждает порядок создания world folder относительно `getDefaultWorldGenerator` и первого `generateNoise`.
4. Нет combined acceptance, который одновременно проверяет Core training transaction, перезапуск Paper, восстановление unresolved journal и WorldGen pin.

**Следующий тестовый пакет после восстановления runner:** добавить тесты coordinator через контролируемые fake ProfileService/Journal и inventory reservation; проверить все исходы записи (до commit, после commit с ошибкой ответа, недоступность persisted read, сбой journal update), затем добавить Paper acceptance с новым миром и повторным запуском. Тесты должны подтверждать отсутствие дублирования навыка/расходника и блокировку повторной операции при RECOVERY_REQUIRED.