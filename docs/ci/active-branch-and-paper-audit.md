# Аудит активных веток, PR, CI и Paper 1.21.11

Дата проверки: 2026-12-22.

## Состояние репозитория

- Default branch: `main`.
- Ветка `main` на момент аудита содержит 5 файлов и не содержит исходников Paper-плагинов.
- В первых двух страницах GitHub branch listing обнаружено 200 веток; это нижняя граница, так как список продолжается на следующей странице.
- В открытом PR listing: 156 открытых PR (100 на первой странице и 56 на второй).
- Почти все проверенные PR — Draft.
- Большое число PR использует цепочки вида feature/fix branch → integration branch → следующая integration branch. Это допустимо для последовательной разработки, но затрудняет определение готового к слиянию состояния.
- Нельзя массово удалять ветки или закрывать PR только по возрасту/названию: некоторые ветки являются базами для последующих PR.

## Ключевые интеграционные линии

| PR | Назначение | Head | Base | Состояние |
|---|---|---|---|---|
| #172 | Unified Paper platform baseline | integration/platform-unified-baseline | integration/worldgen-overworld-only-guard | Draft |
| #173 | Core + WorldGen staging | integration/core-worldgen-staging | fix/worldgen-world-folder-helper-integration | Draft |
| #176 | Gradle locking и wrapper checks | build/gradle-locking-wrapper-checks | integration/core-worldgen-staging | Draft |
| #168 | Smoke test всех плагинов на Paper 1.21.11 | test/paper-all-plugin-runtime-smoke-v1 | integration/platform-architecture-baseline | Draft |
| #177 | Natural-layer reproducibility | fix/natural-layers-reproducibility-v1 | integration/natural-layers-manifest-baseline | Draft |
| #178 | CI coverage improvements (этот PR) | fix/ci-paper-worldgen-coverage-v1 | integration/platform-architecture-baseline | Draft |

Дополнительные независимые линии: Core progression/UI, skill callbacks, settlement runtime, WorldGen loader/path safety, resource-pack pipeline, documentation/research. Их нельзя объединять одной операцией без проверки зависимостей.

## CI: подтверждённые проблемы

### Исправлено этим PR
1. `.github/workflows/repository-quality.yml` в platform baseline проверял документацию и resource pack, но не запускал worldgen Python tests. Добавлены dependency install, compileall и unittest discovery; worldgen source/requirements добавлены в push и pull_request path filters.
2. `.github/workflows/surface-first-validation.yml` ограничивал pull_request только base branch `world/surface-first-rebuild`. Ограничение снято; path filters оставлены, добавлен workflow_dispatch.
3. `.github/workflows/world-generation-runtime.yml` push filter не включал platform architecture baseline и Core + WorldGen staging. Обе ветки добавлены.

### Не исправляется изменением YAML
На HEAD PR #178 GitHub создал три запуска:
- run 51158657487 — terrain bundle and Paper runtime verification;
- run 51158657438 — surface-first terrain QA;
- run 51158657680 — repository quality.

Все три завершились failure. Для соответствующих jobs GitHub вернул пустые `steps: []`; это означает, что команды workflow не начали выполняться. Аналогичная картина у PR #168, #172 и #173. Следовательно, нельзя объявить Python tests, Gradle build или Paper smoke провалившимися: они не стартовали. Нужна доступность GitHub-hosted runners/Actions; причина назначения runner по доступным данным не установлена.

## Проверка Paper 1.21.11

### Статически подтверждено
- Core build использует Java toolchain 21 и `options.release = 21`.
- Core dependency: `io.papermc.paper:paper-api:1.21.11-R0.1-SNAPSHOT`.
- plugin descriptor указывает `main: net.therian.core.TherianPlugin`, имя `THERIAN`, команду `/therian`.
- `api-version: '1.21'` — корректный минимальный API version format для линии Minecraft 1.21.x; не нужно записывать patch version 1.21.11 в plugin.yml.
- На platform baseline присутствуют отдельные plugin builds Core, WorldGen и Structures.
- Есть Paper smoke workflow для Core и combined runtime workflow для WorldGen/Structures; PR #168 отдельно предназначен для smoke test всех плагинов.

### Не подтверждено runtime
- Ни один доступный запуск не дошёл до шагов checkout/setup/build/server start.
- Поэтому успешное включение плагинов на реальном Paper 1.21.11 не подтверждено.
- Для полной проверки нужно восстановить runner execution и получить логи фактического запуска Paper.

## Рекомендации по порядку интеграции

1. Сначала стабилизировать runner/Actions и получить зелёный repository-quality + platform-build.
2. Выбрать одну основную платформенную линию; не пытаться сливать все 156 PR одновременно.
3. Пройти Core smoke, затем WorldGen runtime, затем Structures/WorldEdit smoke.
4. После этого разрешать последовательное продвижение интеграционных PR по графу зависимостей.
5. Только после фиксации использованных веток закрывать дубли и удалять подтверждённо неиспользуемые refs.

## Ограничения аудита

Список веток проверен по первым двум страницам (200 веток), открытые PR — по двум страницам (156 PR). Это полный объём полученных страниц, но не доказательство отсутствия дополнительных refs за пределами этих страниц. Файлы плагинов проверены статически через GitHub. Компиляция и запуск Paper не выполнены из-за jobs без steps.

## Дополнительная проверка Gradle Wrapper и Core

На HEAD PR #176 (`d95de9dc6c285cf1fb732eab8542a2f464283e17`) проверено дерево Git:
- `gradlew` имеет режим `100755` (исполняемый);
- `gradlew.bat`, Wrapper JAR и `gradle-wrapper.properties` присутствуют;
- Wrapper JAR SHA-256 сверяется отдельным shell validator с закреплённым значением;
- Gradle 8.14.3 distribution URL и SHA-256 зафиксированы;
- `tools/ci/verify_gradle_wrapper.sh` запускается через `bash`, поэтому его собственный executable bit не обязателен.

Однако в трёх plugin builds пока отсутствуют `gradle.lockfile`, а в корне отсутствует `gradle/verification-metadata.xml`. Наличие dependencyLocking DSL и команды `--write-locks` не означает, что dependency locks уже созданы.

Core source review:
- plugin entry point регистрирует listeners и команду через Paper plugin lifecycle;
- profile storage операции сериализованы отдельным single-thread executor;
- callbacks возвращаются к серверному потоку через Bukkit scheduler перед обращением к Player;
- файловое хранилище использует временный файл, backup и восстановление последней корректной копии;
- plugin descriptor и command declaration согласованы.

Это статический просмотр исходников. Java compilation, JUnit, plugin enable и команда на Paper 1.21.11 не подтверждены, так как Actions jobs по-прежнему не получили runner.

## Последняя проверка PR #178

После добавления push triggers для `integration/core-worldgen-staging` и `integration/platform-architecture-baseline` повторно проверен HEAD `75d90299a33390e1fd41b02983fd7efe0a5bebed`.

GitHub создал:
- surface-first terrain QA: run `51161508230`;
- repository quality: run `51161508215`;
- WorldGen + Paper runtime: run `51161508307`.

Все три завершились `failure`; jobs вернули `steps: null`, а скачивание логов вернуло `BlobNotFound`. Это повторно подтверждает, что команды workflow не дали диагностического результата. Нельзя приписывать failure Python, Gradle или Paper.

Последняя проверка workflow-файлов после записи подтвердила:
- worldgen test command присутствует в repository-quality;
- push filters включают обе интеграционные ветки;
- surface-first PR больше не ограничен одним base branch и поддерживает workflow_dispatch;
- worldgen runtime имеет нужные push targets.

## Повторный обзор активных веток и PR (22.12.2026)

Через GitHub API просмотрены первые две страницы branches (200 веток) и первые две страницы открытых PR (157 PR). Это не полный список репозитория: выдача ограничена двумя страницами по 100 элементов.

В сборочной цепочке обнаружены пересекающиеся PR:
- #156 — закрепление Wrapper/Java/Paper runtime;
- #161 — отдельный PR на pin и verify Wrapper;
- #171 — включение dependency locking для всех plugin builds;
- #176 — dependency locking вместе с Wrapper integrity checks;
- #178 — CI path/branch coverage.

Эти PR не следует объединять или закрывать массово: они направлены на разные base branches и образуют зависимые цепочки. В частности, #171 и #176 имеют пересекающуюся область dependency locking; перед интеграцией нужно выбрать один актуальный источник изменений и сравнить их с текущим staging tree. PR #176 остаётся Draft, lockfiles отсутствуют.

Среди открытых PR #178 остаётся Draft и mergeable; #176 и #156 также Draft и mergeable. Mergeable означает отсутствие обнаруженного GitHub merge conflict, а не прохождение тестов или готовность к слиянию.
