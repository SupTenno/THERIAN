# THERIAN — технический аудит и состояние интеграции

**Срез GitHub:** 22.12.2026, 17:00 UTC.  
**Рабочая ветка:** integration/repository-stabilization.  
**База ветки:** integration/settlement-planner — 2620490038a6b901f6370f4d97f9955421fb6f30.  
**Целевая платформа:** Minecraft Java 1.21.11 / Paper 1.21.11 / Java 21.

## Краткий вывод

В THERIAN уже есть содержательные прототипы Core, WorldGen, settlements, Structures, GUI, resource pack и operations. Создана отдельная интеграционная ветка, добавлены единая карта зависимостей, корневая Gradle-сборка, канонический settlement plan schema, Paper runtime acceptance workflow и расширенный operations слой.

Репозиторий всё ещё **не готов к релизу**. Основные блокеры — GitHub Actions не получает runner, branch protection не включена, а end-to-end Paper runtime и operations acceptance ещё не выполнялись на реальном целевом хосте.

## Состояние GitHub

- 116 веток.
- 89 открытых PR; все 89 находятся в Draft.
- Branch search подтвердил 116 refs; ранее проверенные refs имели `protected: false`, но текущий search endpoint не возвращает статус защиты. Отдельное чтение rulesets по-прежнему закрыто правами API.
- main остаётся минимальным каркасом: .gitignore, README.md, ops/STAGING_RUNBOOK.md, ops/TEST_ENVIRONMENT.md.
- Документационный PR #83 предлагает привести README в main к фактическому дереву. Он открыт как Draft и не объединён.
- Полная карта всех открытых PR на момент снимка находится в INTEGRATION_DEPENDENCY_MAP.md.

## Что добавлено в integration/repository-stabilization

### Репозиторий и сборка

- Создана корневая Gradle multi-project сборка для:
  - :plugins:therian-core;
  - :plugins:therian-worldgen;
  - :plugins:therian-structures.
- Добавлены агрегирующие задачи buildAll и verifyAll.
- Корневой README перечисляет каталоги интеграционной ветки и прямо сообщает, что они ещё не входят в main.
- Добавлены integration, operations и Paper runtime workflows.
- Созданы карта зависимостей, reconciliation guide и инструкция по branch protection.

### WorldGen и поселения

- Выбран один канонический planner: tools/worldgen/settlements/planner.py.
- Старый sampled planner оставлен как legacy и получил отдельный schema_id; он не используется runtime acceptance workflow.
- Archetypes, footprints и размеры зданий вынесены в единый JSON building catalog.
- Генератор .schem использует те же размеры из каталога.
- Settlement plan имеет schema_id=therian:settlement-plan, schema_version=2.
- План содержит road elevations и SHA-256 исходного NPZ и точного THERIAN1 bundle.
- Terrain adapter исключает деревья и clearance вокруг них из buildable cells.
- В Paper WorldGen добавлено логирование SHA-256 реально загруженного bundle.
- В Structures портирован runtime placement candidate из PR #22. Parser требует canonical schema ID/version.
- Runtime workflow подготовлен для последовательности NPZ → bundle → planner → Paper chunk generation → Structures placement → saved progress/region verification.

**Важно:** workflow подготовлен, но успешного запуска и реального Paper evidence пока нет.

### Core / live backup barrier

- В ProfileService добавлен serialized backup barrier: он временно запрещает новые profile operations, дожидается очереди storage executor, сохраняет cache и возвращает AutoCloseable token.
- Добавлены команды /therian backup begin|status|end для RCON orchestrator.
- Добавлен unit test для flush barrier и блокировки изменений во время snapshot.

Это изменение находится в интеграционной ветке; его необходимо повторно включить и проверить при интеграции более новых Core/RPG веток, чтобы все будущие операции профиля также соблюдали barrier.

### Operations

Добавлены кодовые компоненты:

- live backup orchestrator: RCON save-off / save-all flush, Core profile barrier, filesystem snapshot, архивирование и проверка ZIP/manifest;
- проверка read-only snapshot через настроенную provider-команду (в примере — Btrfs ro=true);
- remote upload и обратное скачивание архива через rclone с SHA-256 comparison;
- локальная и удалённая ротация;
- ежедневный systemd timer;
- restore drill: восстановление последнего проверенного архива в staging, запуск Paper jar, проверка startup и обязательных плагинов;
- ежемесячный systemd restore-drill timer;
- monitoring TPS/MSPT через RCON, RSS процесса, новые plugin/server error lines;
- webhook alerts и systemd OnFailure notifier.

Btrfs и systemd — пример Linux deployment. Реальный snapshot backend зависит от ОС и файловой системы сервера. Скрипты и unit templates не равны доказанной production эксплуатации.

## CI: фактическое состояние

Workflow THERIAN integration содержит jobs:
- repository-quality;
- worldgen-python;
- gradle-build;
- operations-tests.

Последние запуски завершились failure до выполнения шагов. GitHub Jobs API возвращает для каждого job:
- runner_id: 0;
- пустой runner_name;
- steps: [].

Следовательно, тесты не стартовали. Это не позволяет утверждать ни что код прошёл CI, ни что конкретный тест упал. Причина отсутствия runner не установлена. Нужен рабочий GitHub-hosted/self-hosted runner; после этого следует получить реальные логи и исправлять уже обнаруженные ошибки.

## Что пока не подтверждено

- Корневая Gradle сборка и Java tests не прошли фактический CI run.
- Python unit/contract tests не прошли фактический CI run.
- Paper 1.21.11 runtime acceptance не завершился.
- Не доказано, что settlement plan успешно разместит все запланированные здания и дороги на одном реальном мире.
- Не выполнена визуальная приёмка мира обычным Minecraft Java 1.21.11 клиентом.
- Live backup не запускался на целевом работающем сервере.
- Btrfs snapshot, RCON и Core barrier не проверялись на реальном host.
- Remote storage не настроено; rclone upload/download verification и rotation не выполнялись на настоящем remote.
- Restore drill не запускался на выделенном Paper staging.
- Monitoring и webhook alert не проверялись на реальных TPS/MSPT/RSS/log событиях.
- GitHub branch protection/rulesets не включены.

## Доступы и ограничения

GitHub branches API возвращает `protected: false` для всех refs; отдельный endpoint branch protection/rulesets в этой сессии отвечает 403, а доступного инструмента записи rulesets нет. Поэтому main и integration branch остаются unprotected. Требуется действие владельца с admin permission в GitHub Settings → Rules → Rulesets. Рекомендуемые обязательные checks перечислены в GITHUB_BRANCH_PROTECTION.md.

Для live backup необходимо выбрать ОС, filesystem и snapshot provider. Без этого нельзя гарантировать консистентный snapshot работающего Paper. save-all flush сам по себе не заменяет атомарный filesystem snapshot.

## Приоритет следующего цикла

1. Восстановить назначение GitHub Actions runner и получить фактические логи всех четырёх integration jobs.
2. Исправить ошибки сборки/тестов по логам, не по предположениям.
3. Успешно выполнить Paper 1.21.11 workflow с bundle SHA match, settlement placement и saved progress evidence.
4. Повторно интегрировать новые Core/RPG fixes так, чтобы все profile mutations соблюдали backup barrier.
5. Выбрать snapshot backend под реальный server host, настроить rclone remote и выполнить live backup.
6. Выполнить изолированный restore drill и подтвердить загрузку Paper/плагинов.
7. Включить branch protection/rulesets административным владельцем репозитория.

---

## End-to-end доказательство WorldGen → Settlements → Paper

Acceptance workflow теперь проверяет:

1. один NPZ используется canonical exporter и settlement planner;
2. plan содержит SHA-256 NPZ и точного bundle;
3. Paper WorldGen логирует SHA-256 загруженного bundle;
4. workflow сравнивает hash из plan и runtime log;
5. Structures получает canonical plan и schematics, проверяет footprint, terrain, roads и вставленные блоки;
6. после остановки Paper проверяются plan hash, progress checkpoint, количество зданий/дорог и region files.

Это воспроизводимый тестовый сценарий. До успешного workflow run и артефакта с Paper log он остаётся **критерием приёмки, а не доказанным успешным результатом**.


## Дополнительные изменения после последней ревизии

- WorldGen теперь требует `terrain.bundle.sha256`, проверяет checksum при потоковом чтении и фиксирует digest конкретного мира атомарным pin-файлом. При смене bundle для существующего мира генератор отказывает.
- Экспортёр создаёт sidecar; Paper runtime workflow копирует sidecar и проверяет совпадение digest плана, загруженного bundle и world pin.
- Размер bundle, его содержимое и SHA-256 теперь проверяются через один открытый `FileChannel`, а не через повторное открытие пути.
- Неизвестный generator ID отклоняется до чтения bundle.
- Settlement planner проверяет целочисленные JSON-поля без преобразования float/bool/string, ограничивает число построек диапазоном 1–40 и не разрешает неподдерживаемые мосты.
- Planner пробует до 16 входов к площади; runtime отдельно проверяет точку старта дороги, непрерывность маршрута, отсутствие повторов и выход на периметр площади.

Эти изменения интегрированы в код и unit tests. Фактическое прохождение тестов и Paper runtime по-прежнему не подтверждено: GitHub Actions jobs не получают runner (`runner_id: 0`, `steps: []`).


## Дополнительное обновление runtime-кандидата

В `integration/repository-stabilization` перенесены bounded schematic reader, no-follow plan/checkpoint reads, atomic checkpoint helper, fail-closed progress validation, per-build clipboard cache, decompressed-size limits и полная Bukkit BlockData verification из цепочки settlement runtime v2. Planner дополнен резервированием внутренней площади: дороги идут снаружи и заканчиваются только в выбранной точке периметра. Paper runtime независимо перепроверяет `schema_id`, `site_radius`, footprint и road geometry.

Исходная ветка `integration/settlement-runtime-v2` и PR #93 не переписывались. PR #95 (общий Bukkit thread guard) отложен до переноса полной Core/skills/profile UI цепочки. Автоматическая и Paper runtime-проверка всё ещё pending из-за отсутствия GitHub Actions runner.

## Дополнительный аудит — 22.12.2026, 17:00 UTC

### Schematic path safety

- Повторная проверка показала, что прежний `SchematicFiles` запрещал symlink на самом каталоге/файле, но не проверял каждый родительский компонент абсолютного пути.
- `canonicalDirectory()` и `open()` теперь проходят абсолютную цепочку пути и отклоняют symlink на любом уровне. `resolve()` дополнительно требует, чтобы файл был прямым дочерним элементом канонического каталога.
- Добавлен регрессионный тест для symlink-parent через `resolve()` и `open()`. Изменённые файлы перечитаны с GitHub; наличие helper и теста подтверждено.

### Settlement planner contract

- В канонический `planner.py` портирована строгая проверка `site.id` по runtime-правилу `[a-z0-9_]{3,80}`.
- `allowed_biomes` теперь принимает только list/tuple непустых строк; проверка выполняется и в `validate_site_bounds()`, и при прямом вызове `plan_settlement()`.
- Ответ A* проверяется независимо от router: endpoint, наличие клеток в terrain, blocked cells, 4-neighbour continuity, отсутствие повторов и bridge policy.
- Добавлены регрессионные тесты для неверного site metadata, некорректных biome values и fallback после некорректного ответа router. README обновлён.
- PR #96 не объединялся; перенесены только проверенные по diff изменения, исходная ветка не менялась.
- PR #101 не переносился: запрет промежуточных точек дороги внутри public square уже реализован в Paper `SettlementRoadContract` интеграционной ветки.
- PR #100 оставлен в Core/UI цепочке после #98; отдельно guard не переносился.

### CI после изменений

- Planner push: runs `51118245318` и `51118245236` завершились `failure`; все четыре integration jobs и Paper `generate-and-run` имеют `steps=[]`.
- Последний documentation push: run `51118624860` завершился `failure`; jobs `worldgen-python`, `operations-tests`, `repository-quality` и `gradle-build` также имеют `steps=[]`.
- Gradle, Python tests и Paper 1.21.11 runtime не исполнялись. Нельзя считать эти изменения протестированными до появления runner и реальных логов.

## Core/Profile и GUI — дополнительная проверка 22.12.2026, 18:10 UTC

### Текущее состояние integration

Повторно прочитан HEAD `integration/repository-stabilization`: `684f48a88b80ef7f9b13b2d902586082f481dcbd`. В интеграционной ветке `ProfileStorage` использует schema v1; файл `ProfileMenuService` отсутствует. Новая progression chain из PR #19 не интегрирована.

### PR #19 — schema v3 / ProfileStorage

Проверены исходники `ProfileStorage`, `TherianPlugin`, `ProfileService`, `ItemCatalogLoader` и тесты `ProfileStorageTest`.

- Миграция v1/v2 → v3 читает старые профили, сохраняя навыки и mastery; новые attribute points для старых схем инициализируются нулём.
- Сериализация storage operations и bounded shutdown присутствуют в PR #19; это следует сохранить при переносе.
- `TherianPlugin.onEnable()` проверяет каждый компонент настроенного пути от plugin data directory до storage directory, нормализует его и сравнивает real path.
- Дополнительный gap в самом `ProfileStorage`: `validateDirectory()` проверяет только `Files.isSymbolicLink(directory)`, не проходя цепочку родителей. Это defense-in-depth недостаток публичного storage-класса. Существующий тест проверяет ссылку на конечный storage directory, но не symlink в родительском компоненте. Исправить в source/integration copy и добавить regression tests для цепочки родителей; проверить отдельно primary и backup.
- `ItemCatalogLoader` проверяет нормализованный путь, каждый компонент относительно allowed root, no-follow открытие файла и real-path containment. Не заменять эту проверку упрощённой проверкой только конечного файла.

### PR #100 — stale GUI callbacks

Проверены полный `ProfileMenuService` и `ProfileMenuRequestGuardTest`.

- `open()`: сохраняет исходный верхний Inventory и проверяет identity Player + Inventory перед открытием.
- `close()`: закрывает только исходный Inventory в исходной Player session.
- `allocateAttribute()`: проверяет Player identity, но не захватывает исходный Inventory. Если игрок успевает закрыть/заменить профильное окно и открыть другое профильное окно до завершения операции, callback всё ещё может заменить его содержимое результатом старого запроса. Добавить захват Inventory и проверку `isSameSessionAndView` перед UI refresh; отдельно решить, какие chat notifications допустимы после смены окна.
- Тесты guard проверяют identity той же сессии, rejoin, смену Inventory и null. Они не проверяют, что `allocateAttribute()` действительно применяет guard; нужен service-level regression test или извлечённый чистый decision helper.

### Состояние веток

- PR #19 head: `e251ee489f15cd5eff5cc28f0fd264fe4b7d4a4c`; base: `integration/core-skills-foundation` @ `e486d183e72ee5a3238a6666838247203db07616`.
- PR #98 head: `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4`.
- PR #100 head: `f475b9db2fae8d7600248020c794a33615fcec3b`; его base указывает на более старый PR #98 commit `c2440ff13ad01c3577d3c405927c10355bbe0353`.
- Compare integration HEAD ↔ PR #19 head: diverged (254/508); автоматический merge или массовый cherry-pick запрещён до отдельной карты файлов/контрактов.
- Compare current PR #98 head ↔ PR #100 head: diverged (4/12); PR #100 требуется синхронизировать с текущей базой до интеграции.

### CI evidence

На PR #19 head check runs `51083073842` / `51083073836`; на PR #100 head — `51114532763` / `51114532628`. Проверка job steps для всех четырёх check-run IDs вернула пустые массивы. Следовательно, сборка и runtime не запускались; статус failure нельзя трактовать как исходниковый failure или как успешную проверку.

### Уточнение по PR #98 — исправления уже присутствуют в более поздней ветке

Проверена ветка `fix/mentor-shutdown-thread-guard` @ `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4`, которая на 168 коммитов опережает PR #19 head.

- Новый `PathSafety.rejectSymbolicLinks(Path)` проходит от корня файловой системы по всем существующим компонентам абсолютного нормализованного пути.
- `ProfileStorage.validateDirectory()` и `validateProfileFile()` вызывают общий helper; `ItemCatalogLoader` также использует его.
- `PathSafetyTest.rejectsSymbolicLinkInAncestorOfTarget` и `rejectsSymbolicLinkAtFinalPath` покрывают родительскую и конечную ссылки.
- `TherianPlugin.onDisable()` в PR #98 хранит ссылки на scroll/mentor listeners, дожидается завершения ProfileService, затем вызывает оба cleanup-метода даже при ошибке drain/save. Cleanup остаётся на server thread.

Таким образом, замечания о проверке только конечного каталога и отсутствии escrow cleanup относятся к более раннему HEAD PR #19; в PR #98 они уже закрыты. Не переносить эти исправления повторно. При дальнейшем переносе сохранить `PathSafety`, его тесты и обновлённый shutdown lifecycle как обязательную часть Core baseline.

Остаётся отдельный дефект проверки GUI из PR #100: `allocateAttribute()` не фиксирует исходный Inventory и не использует `isSameSessionAndView` перед refresh. Исправление должно быть сделано поверх актуального PR #98, после синхронизации его базы.

## Follow-up: защита устаревших callbacks распределения характеристик — 22.12.2026

Создан отдельный Draft PR #108 на актуальном HEAD PR #98: `fix/profile-attribute-callback-view-guard` @ `8c441785f79393d189586e22d97b3cf0784a6b8d` (последний commit также добавляет проверки null для expected/current Player и Inventory).

Изменение в `ProfileMenuService.allocateAttribute()`:
- отклоняет вызов, если исходное окно не является ProfileMenu;
- фиксирует исходный top Inventory перед отправкой асинхронной операции;
- callback проверяет тот же объект Player, тот же Inventory и наличие ProfileMenu до сообщений и обновления GUI;
- принятая операция сохранения характеристики остаётся в ProfileService и завершается независимо от того, сменил ли игрок окно; устаревший callback не меняет новое окно и не отправляет вводящее в заблуждение сообщение;
- `open()` и `close()` также используют проверки исходной сессии/Inventory.

Добавлены чистый helper `ProfileMenuRequestGuard` и четыре unit tests на прежнюю/текущую сессию, смену Inventory и null. После записи все четыре изменённых файла перечитаны с GitHub. PR #108 содержит ровно 4 файла (97 additions, 7 deletions), основан на текущем PR #98 head, не изменяет PR #98 и не затрагивает main.

PR #100 и #108 оба меняют `ProfileMenuService`; их нельзя переносить параллельно. #108 включает исходную защиту open/close/session из #100 и дополнительно защищает attribute allocation от смены Inventory. Для интеграции выбирать один согласованный вариант, предпочтительно #108 после CI.

CI первой ревизии #108 завершился failure без runner (`runner_id=0`, `steps=[]`) на обоих jobs. После последнего test-only commit `8c441785` созданы новые runs `51133091208` (validate) и `51133091049` (build-and-smoke-test); оба пока queued, runner не назначен и steps отсутствуют. Gradle/JUnit/Paper runtime не подтверждены. PR остаётся Draft.

## Follow-up: устаревшие callbacks административных команд — PR #112

Проверены `TherianCommand.grantExperience`, `grantAttributePoints`, `runForSender` и `runForOnlinePlayer`. До исправления два async пути разрешали получателя только по UUID. При disconnect/rejoin delayed callback мог обратиться к новой сессии того же UUID и показать сообщение/открыть профиль без её запроса.

PR #112 `fix/command-callback-session-guard`:
- передаёт исходный Player в callback XP и начисления очков;
- проверяет identity исходного и текущего Player перед UI-эффектами;
- проверяет, что плагин ещё включён, перед отложенным ответом;
- защищает delayed response отправителю-командодателю, если им был Player, который успел отключиться;
- добавляет `CommandCallbackGuard` и unit test на identity/null cases.

Проверка после записи: все три файла PR перечитаны с GitHub; PR file list содержит ровно три ожидаемых пути, 51 additions / 8 deletions. PR #112 не изменяет PR #108 и не пересекается с его четырьмя файлами. PR #112 Draft, GitHub mergeable=true при первой проверке. CI run `51133617944` оставался queued; job `build-and-smoke-test` без назначенного runner и без шагов. Успех сборки и runtime не заявляется.

## Контроль внешнего движения main — 22.12.2026

При финальной сверке обнаружено, что `main` продвинулся с ранее зафиксированного `bffe4418c07c370115ae8421fc09afacd37a9d55` до `feeae49e8c3ca3a61bf4cc4d448a5aa2d1bfe5a4`. Новый commit затрагивает `tools/research/tests/test_validate_route_hydrology_crossings.py`; интеграционная ветка и Draft PR #108/#112 его не содержат. Изменение main не выполнялось этой работой. Перед любым будущим продвижением integration необходимо отдельно оценить этот новый тестовый коммит и актуализировать точку сравнения; автоматически перебазировать ветки нельзя.



## Дополнительная проверка skill callback session — 22.12.2026

### Найденный дефект

В ветке `fix/mentor-shutdown-thread-guard` @ `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4` повторно прочитаны `MentorListener`, `SkillScrollListener`, `SkillResourceReservation`, `ProfileService` и shutdown порядок в `TherianPlugin`.

В mentor completion callback проверка Player identity применялась к сообщению об успехе, но после неё всё равно выполнялся безусловный `current.closeInventory()`. При disconnect/rejoin это могло закрыть инвентарь новой сессии. В ветках ошибок оба listener проверяли только `current != null` перед сообщением о возврате, хотя фактический refund направлялся старому Player либо в исходную location. Это создавало неверное уведомление для нового подключения.

### Исправление — PR #118

В отдельной ветке `fix/skill-callback-session-isolation` создан helper `SkillCallbackSessionGuard.isCurrentSession(expected, current)`. Он требует ненулевую исходную сессию и сравнивает объекты по identity, не обращаясь к Bukkit.

- `MentorListener`: сообщения об успехе/ошибке и `closeInventory()` разрешены только для исходного Player object.
- `SkillScrollListener`: сообщения об успехе/ошибке отправляются только исходной сессии; возврат свитка остаётся привязан к исходному Player или исходной Location.
- Refund/escrow semantics не менялись: сначала определяется результат persistence, а неопределённый результат не возвращается во избежание дублирования изученного навыка.
- Добавлен `SkillCallbackSessionGuardTest`: тот же объект, новый объект после reconnect, null cases.

Draft PR #118: https://github.com/SupTenno/THERIAN/pull/118. Base — PR #98 HEAD `5b824439ac0ecf0900fc6d2cd6523b86c609bfd4`. В PR ровно четыре ожидаемых файла; после изменений все четыре файла перечитаны с GitHub, changed-file list проверен. PR #118 не затрагивает main и integration и не пересекается по файлам с #108/#112. PR остаётся Draft.

### Проверка выполнения

Для head `1b41141547a0b1a66944fd0aecb945cc8c509902` поиск workflow runs вернул пустой список. Следовательно, JUnit, Gradle и Paper runtime не запускались. Результат исходниковой проверки подтверждён повторным чтением; результат исполнения пока неизвестен.

### Следующий участок аудита

Продолжить проверку границ жизненного цикла ProfileService и обработчиков async callbacks, уделив внимание обработке scheduler rejection и гарантированному снятию pending/reservation. Не менять семантику escrow при неизвестном результате сохранения. Отдельно проверить тесты и CI после появления runner.



### Дополнение: защита от замены Inventory в той же сессии

После первичного исправления выявлен соседний сценарий: игрок остаётся в той же Player session, но закрывает меню наставника и открывает другое окно до завершения обучения. Одной проверки Player identity недостаточно — callback мог закрыть новое окно.

В PR #118 расширен guard методом `isCurrentSessionAndView`; MentorListener захватывает исходный `event.getView().getTopInventory()` и закрывает окно только при совпадении Player object и Inventory object. Unit tests покрывают тот же view, заменённый view, другую сессию и null. После обновления перечитаны helper, MentorListener и тест; полный PR diff и список четырёх файлов сверены. Head PR #118 — `034fa635070d5447ffdbb56dd0b3e3cf22362b5c`, Draft, mergeable=true. Workflow runs для нового head ещё не подтверждены; исполняемая проверка отсутствует.



CI уточнение после последнего изменения PR #118: workflow run `51135456938` завершился failure; job `build-and-smoke-test` не содержит выполненных steps (Jobs API вернул пустой список). Это снова отсутствие фактического запуска Gradle/JUnit/Paper, а не подтверждённая ошибка исходников. PR остаётся Draft и mergeable=true.

## Продолжение проверки Core combat и Profile lifecycle

После PR #118 повторно просмотрены `SkillCombatService`, `WeaponMasteryListener`, `ProfileListener`, `SkillCastGate`, `SkillDamageContext`, `TemporaryEntityLifecycle` и полный `ProfileServiceTest` на базе PR #98.

- Skill cast token очищается через compare-by-token; старый callback не может удалить новый запрос после quit/rejoin.
- Skill damage context привязан к вызывающему потоку, закрывается через try-with-resources и сопоставляет start/monitor events по target и event identity.
- Временный summon удаляется, если scheduler не смог принять cleanup task; обычное отключение очищает активные summons на основном потоке.
- Weapon mastery callbacks используют собственный session sequence token, а ProfileListener callbacks не обращаются к Bukkit из storage executor.
- ProfileService tests уже покрывают сериализацию обновлений, unload/reload ordering, неудачный save/unload, сохранение при shutdown, отказ новых операций после начала shutdown и конкурентный close.

В этих просмотренных участках отдельный воспроизводимый дефект, требующий нового изменения, не подтверждён. Это не заменяет выполнение тестов: CI на PR #118 не стартовал ни на одном шаге. Следующий приоритет — получить реальные runner logs и выполнить Java/Paper acceptance, а не добавлять изменения без подтверждённого дефекта.


## Повторный интеграционный срез — 22.12.2026, 19:20 UTC

### Масштаб текущего состояния

- Получены обе страницы открытых PR: 134 PR; все возвращённые открытые PR находятся в Draft.
- Получено 170 названий веток в двух выборках; поиск возвращает cursor для продолжения, поэтому число веток не фиксируется как окончательное.
- main на проверенном SHA 3b3cca18e112a584de718260a1b6e021d31ce569 содержит только минимальные файлы и не содержит .github/workflows/. Рабочие workflow находятся в feature/integration ветках.
- Большое количество Draft PR не означает, что все они должны попасть в интеграционную основу. Приоритет — цепочки, от которых зависят рабочие вертикальные сценарии.

### CI: повторно проверенные актуальные запуски

Проверены workflow runs на head commits:
- Core #149: run 51145359294, job build-and-smoke-test;
- Core/UI #21: run 51145299127;
- Repository Quality #21: run 51145299137;
- Surface-first QA #21: run 51145299087;
- WorldGen #152: run 51145050098;
- WorldGen #13 head: run 51140261398.

Все перечисленные runs завершились failure. Jobs API для каждого доступного job возвращает steps: null (в ранее проверенных raw job snapshots — runner_id: 0, пустые steps); логи jobs недоступны. Run metadata показывает короткий промежуток между созданием и завершением, но не содержит причины отказа. Следовательно:
- Gradle/JUnit не подтверждены как запущенные;
- Python QA не подтверждён как запущенный;
- Paper smoke/runtime не подтверждён как запущенный;
- текущий CI failure нельзя классифицировать как исходниковый failure;
- переписывать тесты или workflow по предположению о причине нельзя.

Следующее действие по CI — владелец репозитория должен проверить Actions availability/billing/runner provisioning в Settings и предоставить работающий GitHub-hosted либо self-hosted runner. После этого нужно повторно запустить существующие workflow на неизменённых commit и только по фактическим логам исправлять код или YAML. Доступный API в этой сессии не позволяет прочитать repository Actions permissions/runners settings.

### Core: уточнение единого baseline

Проверка compare:
- PR #11 — 44 коммита поверх Core #6; ожидаемо меняет TherianPlugin, TherianCommand, PlayerProfile, ProfileService, ProfileStorage и добавляет skills.
- PR #19 — 133 коммита поверх #11, но compare показывает diverged и 1 commit behind. Он добавляет schema v3, progression, item catalog/equipment и профильный GUI, повторно меняя те же Core profile/command/service файлы.
- PR #21 — 331 коммит поверх #11 и тоже меняет эти общие Core-файлы, а также добавляет меню и transaction journal.
- PR #36 — более новая попытка UI-интеграции, основанная уже на #19. Её назначение — сохранить свежие изменения #19, не накладывая старую UI-версию поверх Core. Она остаётся Draft; Gradle/JUnit и Paper runtime не подтверждены.

Решение для интеграции: #21 не использовать как конечную UI-основу поверх #19; сравнивать #36 с текущим head #19 и выбирать согласованную UI-версию. Не переносить ProfileService/ProfileStorage/TherianCommand целыми файлами из одной ветки в другую. Требуется единый Core baseline с одним владельцем профиля, одной schema migration chain, одной очередью persistence и одним lifecycle owner.

### Обнаруженный незакрытый транзакционный путь обучения

В актуальном описании #36 зафиксировано, что в #21 появились TrainingTransactionJournal, TrainingTransactionService и модели состояний, но MentorListener и SkillScrollListener не подключены к transaction engine и продолжают использовать старый callback-based flow. Join recovery также не завершён.

Это означает, что наличие durable journal в исходниках не доказывает защиту реальных списаний. До production-использования обучения необходимо:
1. подключить оба listener к общему transaction coordinator;
2. добавить recovery gate при входе игрока;
3. связать operation ID с сохранением изучения навыка и возвратом ресурса;
4. проверить повторную доставку callback и повторное выполнение операции;
5. добавить crash-point tests для резервирования, записи журнала, persistence профиля, списания/возврата и восстановления;
6. сохранить Bukkit/Paper операции с ItemStack и Inventory на основном потоке.

До этого стоимость обучения и текущий refund flow остаются прототипом, не production-safe экономикой.

### WorldGen / Settlements: карта цепочки

Проверенные последовательные изменения:
- #7 — исходная интеграция WorldGen в Paper;
- #13 — исправление Paper height semantics и bundle validation;
- #14 — canonical settlement planner adapter и Python tests;
- #17 — отдельная крупная ветка runtime acceptance (419 commits ahead от #13);
- #22 — runtime settlement placement, но compare с #14 показывает diverged (94 ahead / 2 behind);
- #148–#152 — последовательная цепочка pin recovery, directory replacement, same-size bundle mutation и ограничение только NORMAL environment.

Решение для интеграции: #148–#152 рассматривать как одну последовательную цепочку и проверять cumulative diff от общей базы, не как пять независимых PR. #17 не подменять автоматически ветку #14: его 419-коммитный diff нужно разбирать по компонентам и уникальным файлам. #22 не переносить без трёхстороннего reconciliation с текущим planner; сначала сверить runtime placement contract, schema ID/version, footprint, road geometry, progress/checkpoint ownership и фактические зависимости Structures.

### Текущий рекомендуемый интеграционный порядок

1. Зафиксировать runner availability как внешний blocker; не объявлять CI исправленным до реального job execution.
2. Использовать integration/repository-stabilization как кандидат на reconciliation workspace, а не как автоматически принятый baseline: сверить его HEAD и дерево с текущими Core/WorldGen heads и сохранить уже реализованные settlement/backup improvements.
3. Для Core собрать одну цепочку: #6 → #11 → актуальная progression #19 → UI #36; отдельно выбрать более поздние fixes по lifecycle/session/path safety, проверяя cumulative diff и не перетирая файлы.
4. Для WorldGen собрать одну цепочку #7 → #13 → #14, затем переносить уникальные acceptance/security improvements из #17 и #148–#152 с тестами.
5. Только после этих двух vertical slices подключать Structures runtime placement и проводить общий Paper acceptance.
6. Выполнить корневой воспроизводимый Gradle build + Python QA на одном integration commit, затем Paper 1.21.11 runtime с hash evidence.
7. После фактического успешного результата сформировать отдельные небольшие PR в main; исходные Draft PR и ветки не удалять до подтверждения переноса.

### Ограничения текущего среза

- В этой итерации GitHub API использовался для чтения веток, PR, compare, workflow runs/jobs и файлов. Код, workflow, refs и PR не изменялись.
- Не выполнены локальные Gradle/Python команды и не запускался Paper сервер.
- Не подтверждён доступ к Actions settings/runners.
- Никакой PR не был объединён и main не изменялся.


## Follow-up: rejected scheduler callbacks in skill learning — 22.12.2026, 19:25 UTC

На cumulative Core baseline PR #118 (ветка fix/skill-callback-session-isolation) повторно проверены MentorListener и SkillScrollListener.

### Finding

Оба listener отправляли async completion через BukkitScheduler.runTask() и только логировали RuntimeException при отказе постановки задачи.

- Если отклонён callback чтения профиля, ресурс ещё не списан, но pending оставался установленным до выключения плагина.
- Если отклонён callback после списания ресурса, reservation уже содержит завершённый outcome, но её нельзя безопасно разрешить из async потока: возврат Inventory/World ресурса требует основного потока. Reservation должна остаться доступной для штатного shutdown reconciliation; неизвестный PENDING outcome нельзя возвращать.

### Fix — Draft PR #155

Создана ветка fix/skill-callback-scheduler-rejection поверх точного HEAD PR #118 и Draft PR #155:
https://github.com/SupTenno/THERIAN/pull/155

Изменения ограничены двумя listener:
- callback чтения профиля передаёт rejection hook, который потокобезопасно снимает pending, поскольку ресурс ещё не резервировался;
- callback после резервирования оставляет reservation в реестре и явно логирует необходимость shutdown recovery; Bukkit API из async потока не вызывается;
- общая обёртка защищает сам rejection hook от RuntimeException;
- session/view guards из #118 сохранены.

### Проверка

- Compare fix/skill-callback-session-isolation → fix/skill-callback-scheduler-rejection: 2 commits ahead, 0 behind, ровно 2 изменённых файла.
- PR #155 повторно прочитан; GitHub подтвердил mergeable=true, Draft, 2 files, 24 additions / 6 deletions.
- После создания PR workflow runs для head commit пока не обнаружены.
- Баланс фигурных скобок обоих файлов совпадает; изменённые блоки и rejection hooks повторно прочитаны с GitHub.
- Gradle/JUnit/Paper runtime не запускались. Это статическая проверка исходников, не подтверждение компиляции.

### Оставшийся риск

Резервирования emerald/scroll остаются in-memory. Новый код безопасно оставляет завершённый reservation для shutdown reconciliation при отказе scheduler, но не переживает аварийное завершение процесса до shutdown hook. Durable transaction journal из отдельной Core/UI ветки не подключён к реальным listener. Это остаётся отдельным обязательным этапом до production использования обучения.


## Follow-up: transaction journal integration compatibility review — 22.12.2026, 19:35 UTC

Проверен фактический код transaction engine в PR #21 (`ui/connected-rpg-screens`), а не только описание PR. Проверены `TrainingTransactionJournal`, `TrainingTransactionService`, `TrainingTransactionCoordinator`, `TrainingInventoryReservation`, `TrainingTransactionOwnership`, `TrainingTransactionRecord`, оба listener, `TherianPlugin` и тесты journal/service/ownership.

### Подтверждённая интеграция внутри PR #21

- Оба listener действительно вызывают `transactions.claim()` и `transactions.begin()`; в отличие от старого callback-flow, предметы/изумруды резервируются только после durable PREPARED journal record.
- Coordinator подтверждает RESERVED, сохраняет результат изучения, проверяет persisted profile, затем пишет PROFILE_COMMITTED/SETTLED либо REFUND_PENDING и восстанавливает только точные before/after inventory snapshots.
- Join recovery блокирует новые транзакции до разрешения unresolved records; RECOVERY_REQUIRED остаётся блокирующим.
- Plugin wiring создаёт journal/service/coordinator, регистрирует recovery listener, запускает recovery для уже подключённых игроков и закрывает ProfileService до TrainingTransactionService.
- Имеются unit tests для journal, service, ownership, inventory snapshots и state transitions. Отдельного теста самого Coordinator/сквозных crash points в списке PR #21 нет.

### Критическая несовместимость с выбранной Core-линией

PR #21 не является безопасным источником для прямого cherry-pick поверх PR #19/#36:
- compare PR #19 base (`server/character-progression-foundation`) → PR #21 head (`ui/connected-rpg-screens`) имеет статус `diverged`, 332 commits ahead и 133 behind;
- compare показывает одновременные изменения `TherianPlugin`, `ProfileService`, `ProfileStorage`, `MentorListener`, `SkillScrollListener`, `TherianCommand` и другие общие файлы;
- transaction coordinator требует `ProfileService.readPersisted(UUID, String)`, присутствующий в PR #21, но отсутствующий в актуальном PR #19 ProfileService;
- ProfileService PR #19 использует `ProfileRepository` как storage abstraction и имеет другой cumulative lifecycle/serialization контекст; в PR #21 эта реализация изменена.

Следовательно, копирование только coordinator без адаптации не скомпилируется; перенос всего PR #21 поверх #19/#36 рискует затереть progression, schema migration и профильные изменения. Транзакционный слой нужно переносить как отдельный vertical slice с адаптацией к актуальному ProfileService, а не как merge/cherry-pick всего UI PR.

### Выявленные проверки до production

1. Добавить Coordinator-level tests: PREPARED write failure; crash/stop после PREPARED, после inventory reserve, после RESERVED, после profile persistence, после REFUND_PENDING и после inventory restore; scheduler rejection; disconnect/reconnect replacement Player; повторный recovery; повреждённый журнал.
2. Проверить startup/reload ordering: recovery должен блокировать training до чтения unresolved journal и profile readiness; проверить, что listener не может начать обучение до готовности профиля.
3. Проверить `notifyOnServer` callback rejection и completion callback exceptions: durable transaction outcome остаётся корректным, ownership не освобождается ошибочно.
4. Убедиться, что административное разрешение RECOVERY_REQUIRED имеет явный, журналируемый и аудируемый путь; в текущем коде record остаётся блокирующим, но автоматической admin resolution операции не видно.
5. Провести тесты на Paper 1.21.11 с реальным inventory API: snapshot serialization, storage slot semantics, PDC scroll identity, inventory mutation между capture и reserve, overflow и reconnect.

### Решение по текущему этапу

Не создавать кодовый PR-перенос поверх #36 до подготовки compatibility adapter и согласованного API ProfileService. Это предотвращает потерю уже внесённых изменений #19/#36. PR #155 остаётся независимым scheduler-hardening изменением на линии #118; он не считается реализацией durable journal.

Проверки были статическими по GitHub source и compare metadata. Gradle/JUnit/Paper runtime не запускались; Actions runner остаётся неподтверждённым.


## Follow-up: ProfileService persisted-read compatibility seam — 22.12.2026, 19:27 UTC

На точном HEAD PR #36 (`fe6ead2d93997b4270d90e534885ee81077a6dde`) выполнен узкий совместимый шаг для будущего переноса training coordinator.

Создан Draft PR #160: https://github.com/SupTenno/THERIAN/pull/160
Ветка `fix/profile-persisted-read-api` основана непосредственно на HEAD PR #36; base PR #160 — `integration/core-progression-ui-current`.

Изменения только в двух файлах:
- `ProfileService.readPersisted(UUID, String)` читает через существующий `ProfileRepository.load`, обходя cache;
- операция использует тот же сериализованный executor и lifecycle lock, что и остальные profile operations, поэтому чтение не должно обогнать ранее принятый save;
- результат не заменяет live cache, чтобы recovery не перезаписал актуальное состояние устаревшим disk snapshot;
- `ProfileServiceTest.readPersistedBypassesCacheWithoutReplacingCachedProfile` проверяет различие disk/cache и сохранение READY state.

Проверка GitHub после создания PR: 2 commits ahead, 0 behind, 2 файла (24 additions в ProfileService, 32 additions в тесте), `mergeable=true`, Draft. Для head SHA `9610ae9523f595d85fe770df7c1497591a722a4c` workflow runs пока отсутствуют. Gradle/JUnit не исполнялись.

Это совместимый API seam, а не перенос transaction coordinator. Следующий безопасный шаг после проверки CI — перенести Bukkit-free record/state/journal/service и тесты как отдельную часть; затем адаптировать coordinator к ProfileService API и только после этого менять listener wiring и plugin lifecycle. Не переносить `ProfileStorage`, `ProfileService` или `TherianPlugin` из PR #21 целиком.


## Follow-up: Bukkit-free transaction persistence slice — Draft PR #160 — 22.12.2026, 19:28 UTC

Следующим шагом поверх точного HEAD PR #36 создан отдельный slice PR #160:
https://github.com/SupTenno/THERIAN/pull/160

В PR включены 13 файлов, 1,521 additions, 0 deletions:
- совместимый `ProfileService.readPersisted(UUID, String)` и тест, подтверждающий обход cache без подмены live cache;
- Bukkit-free `TrainingTransactionState`, `TrainingTransactionRecord`, `TrainingInventorySnapshot`, `TrainingTransactionJournal`, `TrainingTransactionService`, `TrainingTransactionOwnership`;
- unit tests state, journal, service, ownership и snapshot codec, перенесённые из transaction prototype PR #21.

PR #160 основан на `integration/core-progression-ui-current` (точный base SHA `fe6ead2d93997b4270d90e534885ee81077a6dde`), compare показывает 13 commits ahead / 0 behind, 13 файлов, `mergeable=true`, Draft. Ни `ProfileStorage`, ни `TherianPlugin`, ни progression schema не заменялись. Paper inventory adapter, coordinator, listener wiring и plugin lifecycle пока не перенесены.

### CI результат

Для head `e8d11641921b452efffff3a5bdf69d50e46bf730` появился Core build/Paper smoke run `51148971345`. Job `157964096335` завершился `failure`, но `steps=null`; попытка получить лог вернула `BlobNotFound`. Следовательно, Gradle/JUnit/Paper smoke не подтверждены как реально запущенные, а причина отказа не установлена. Не исправлять исходники по такому результату и не объявлять тесты прошедшими.

### Следующий технический шаг

Перед переносом coordinator требуется проверить/перенести `PaperInventorySnapshotAdapter` отдельно с Paper 1.21.11 API, добавить adapter tests, затем добавить coordinator с тестируемой абстракцией server-thread bridge. Listener wiring делать только после тестов coordinator и проверки profile readiness/recovery gate. Не переносить `TherianPlugin` из PR #21 целиком.


## Follow-up: Paper transaction coordinator and mentor/scroll wiring — 22.12.2026, 19:34 UTC

Продолжен PR #160 на отдельной ветке `fix/profile-persisted-read-api`, по-прежнему основанной на точном PR #36 HEAD `fe6ead2d93997b4270d90e534885ee81077a6dde`.

Добавлены Paper-зависимые части и wiring:
- `PaperInventorySnapshotAdapter` использует `ItemStack.serializeItemsAsBytes` / `deserializeItemsFromBytes` и применяет выбранные storage slots через `PlayerInventory`;
- `TrainingInventoryReservation` строит before/after snapshots для изумрудов и свитков, идентифицируемых через PDC;
- `TrainingTransactionCoordinator` связывает journal, `ProfileService.learnSkill`, `readPersisted`, server-thread inventory operations и join recovery;
- `MentorListener` и `SkillScrollListener` используют общий coordinator вместо прямого списания/ручного возврата;
- `TherianPlugin` создаёт transaction service, регистрирует coordinator, инициирует recovery для уже онлайн игроков и закрывает ProfileService перед transaction journal service.

Проверка Paper API: официальные Javadocs Paper 1.21.11 подтверждают обе используемые сериализационные функции `ItemStack`. Это проверка наличия API, не runtime-проверка CraftItemStack/NBT.

После изменений повторно прочитаны ключевые файлы. Статически проверены баланс фигурных скобок (0 delta), отсутствие повторяющихся imports, отсутствие старых прямых emerald/scroll remove/refund helper paths в listeners, и наличие всех constructor call sites в `TherianPlugin`. Compare PR #36 → PR #160: 26 commits ahead, 0 behind, 19 files, 2,495 additions, 124 deletions; GitHub сообщает `mergeable=true`; PR остаётся Draft.

Не выполнены: Gradle/JUnit, Paper runtime, MockBukkit/integration harness, crash-injection и reconnect acceptance tests. Для предыдущего HEAD CI завершился до первого шага без доступных логов; для текущего HEAD workflow run пока не найден. Поэтому compile/runtime correctness не заявляется.

Оставшиеся риски/работы перед production:
1. Проверить фактическую компиляцию и тесты на Java 21.
2. Проверить Paper inventory serialization/apply на работающем Paper 1.21.11, включая PDC, пустые слоты, предметы с нестандартными компонентами и сохранение слотов вне snapshot.
3. Добавить сквозные coordinator tests для crash windows, scheduler rejection, disconnect/reconnect и повторного recovery.
4. Проверить порядок shutdown при параллельных незавершённых транзакциях и два последовательных timeout ожидания (ProfileService и journal service).
5. Добавить read-only команду просмотра unresolved records и отдельный аудируемый admin resolution workflow для `RECOVERY_REQUIRED`.
6. Повторно проверить полный diff PR #160 перед review; PR нельзя объединять в `main` до выполнения перечисленных тестов.


### CI rerun for wired coordinator HEAD — 22.12.2026, 19:33 UTC

Для PR #160 HEAD `f99d4677d61c303ed6a6ea29c99b27fbb13725bd` обнаружен Core workflow run `51149969570`. Job `157967595432` завершился `failure`, поле steps равно null; получение job logs снова вернуло `BlobNotFound`. CI не даёт сведений о компиляции или тестах. Текущий PR metadata: `mergeable=true`, Draft, 19 файлов, 2,495 additions и 124 deletions. Статические проверки ключевых файлов повторены после wiring: brace delta 0, повторяющихся imports нет, прежние прямые ручные remove/refund методы из mentor/scroll listeners отсутствуют.


## Follow-up: read-only recovery inspection command — 22.12.2026, 19:34 UTC

В PR #160 добавлен `TrainingTransactionCoordinator.inspect(UUID)`, возвращающий unresolved journal records без изменения состояния. В `TherianCommand` подключена административная команда `/therian recovery <player-uuid>`: проверяет `therian.admin`, валидирует UUID, асинхронно читает журнал и выводит transaction ID, state, source, skill, timestamp и last reason. Это только диагностика; force-refund/state transition не реализованы и не должны добавляться без отдельного audit trail и процедур подтверждения.

Последний PR #160 HEAD: `e6b3030793a1a7ca7952e529063d182811e116fd`. Compare с PR #36 base: 29 commits ahead, 0 behind; 20 файлов, 2,555 additions, 127 deletions. GitHub metadata: mergeable=true, Draft. Для текущего HEAD workflow run `51150293548` завершился failure; job `157968710112` вернул `steps=null`, logs снова недоступны (`BlobNotFound`). Это не доказывает ошибку компиляции и не подтверждает запуск Gradle/JUnit.


## Follow-up: recovery command pagination and CI recheck — 22.12.2026, 19:46 UTC

Проверен актуальный PR #160 после изменений recovery command. Текущий HEAD: `93bb9d58d57cb8a9d49070114d4941b54cec0ab2`; base остаётся `fe6ead2d93997b4270d90e534885ee81077a6dde`. Compare: 33 commits ahead, 0 behind, 21 files, 2,588 additions, 131 deletions. PR открыт, Draft, GitHub сообщает mergeable=true.

В команде реализована пагинация unresolved records по 10 записей, проверка номера страницы и подсказка следующей страницы. Автодополнение предлагает номера страниц 1, 2, 3, 4, 5, 10, 20, 50 и 100. В `plugin.yml` синхронизированы usage и описание `therian.admin`; последний отдельный commit этого изменения — `93bb9d58d57cb8a9d49070114d4941b54cec0ab2`.

Повторно проверены текущие версии `TrainingTransactionCoordinator`, `TrainingTransactionOwnership`, `TrainingTransactionService`, `TherianCommand`, `TherianPlugin`, `SkillScrollListener` и `plugin.yml`. Баланс фигурных скобок равен нулю в coordinator, command и plugin. В ownership tests уже есть сценарии взаимного исключения live transaction/recovery, блокировки при unresolved recovery и повторного запуска после смены сессии.

### Актуальный CI

Для HEAD `93bb9d58d57cb8a9d49070114d4941b54cec0ab2` обнаружен workflow run `51151923442` (run 824), conclusion `failure`. Job `157974428238` также завершился failure с `steps=null`; получение логов вернуло `BlobNotFound`. Предыдущий run `51151719597` дал тот же результат. Причина отказа не установлена; нет доказательства, что runner дошёл до Gradle, компиляции или тестов. Не менять исходники или workflow наугад по этому сигналу.

### Следующий технический этап и ограничения

1. Добавить тестируемую Bukkit-free модель/политику переходов coordinator и покрыть окна PREPARED → inventory reserve → RESERVED → profile save → PROFILE_COMMITTED → SETTLED, а также REFUND_PENDING → restore → ABORTED.
2. Добавить тесты на отказ scheduler, исключение callback, disconnect/reconnect replacement Player, повторный recovery и ошибку записи журнала. Не добавлять MockBukkit/Mockito, пока не подтверждена необходимость и совместимость.
3. Отдельно проверить startup readiness: игрок не должен начать обучение до того, как завершено чтение unresolved journal.
4. Проверить Paper 1.21.11 runtime semantics inventory snapshots, PDC, empty slots, сложные ItemStack и restore.
5. Исправить/эскалировать CI runner provisioning только после получения диагностического события уровня workflow/job initialization; текущие job logs не содержат шагов.
6. PR #160 остаётся Draft и не объединяется в main. Compile, JUnit и Paper runtime по-прежнему не подтверждены.


## Follow-up: ProfileService disk-only reconciliation state fix — 22.12.2026, 22:46 UTC

При повторной проверке recovery path обнаружена ошибка состояния профиля в `ProfileService.readPersisted(UUID, String)`. Метод выполняет disk-only чтение и намеренно не помещает результат в cache, однако ранее в `finally` всегда вызывал `completeOperation(playerId, ProfileState.FAILED)`. Если у игрока не было cached profile, успешное чтение с диска ошибочно оставляло публичное состояние `FAILED`.

Исправлено в PR #160:
- при успешном чтении вызывается `completeOperation(playerId, ProfileState.NOT_LOADED)`: cached profile, если он есть, остаётся READY; при отсутствии cache состояние очищается до NOT_LOADED;
- при IOException/RuntimeException по-прежнему публикуется FAILED;
- результат чтения не записывается в cache и не меняет профиль.

Добавлены два теста в `ProfileServiceTest`: успешное чтение без cache не выставляет FAILED; неуспешное чтение без cache выставляет FAILED. Существующий тест подтверждает, что при наличии cache disk snapshot не подменяет live cache.

Последний commit feature branch: `675653683c0dda6143a77d0c4f193b085c8bd207`. Повторная статическая проверка подтвердила, что оба новых теста присутствуют, баланс фигурных скобок тестового файла равен нулю. PR остаётся Draft/open и mergeable=true; compare к базовому SHA PR #36: 35 commits ahead, 0 behind, 21 файл, 2,639 additions и 131 deletion.

Для этого HEAD workflow run пока не появился. Gradle/JUnit не запускались; исправление проверено по коду и тестовым сценариям, но не считается выполненным тестом до запуска CI или локальной сборки.
