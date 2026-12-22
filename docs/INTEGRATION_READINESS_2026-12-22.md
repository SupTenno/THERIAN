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
