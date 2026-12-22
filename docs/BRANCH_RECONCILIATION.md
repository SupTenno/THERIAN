# Согласование веток THERIAN

**Срез GitHub:** 2026-12-21. Этот документ фиксирует проверенную топологию веток и безопасный порядок интеграции. Он не выполняет merge и не меняет историю существующих веток.

## Состояние Pull Request

| PR | Base → head | Состояние GitHub | Содержание |
|---|---|---|---|
| #1 | `main` → `world/foundation-and-templates` | Open, Draft, clean | Базовая документация мира, исходные карты и инструменты; 148 коммитов |
| #2 | `world/foundation-and-templates` → `world/surface-first-rebuild` | Open, Draft, dirty | Surface-first генератор, природные слои, пространственные аннотации; 51 коммит, ветка отстаёт от текущего base на 19 коммитов |
| #3 | `world/foundation-and-templates` → `world/detailed-world-atlas` | Open, Draft, clean | Детальный атлас, блоковые архетипы и альтернативная версия surface-first генератора; 26 коммитов, ветка отстаёт от текущего base на 19 коммитов |
| #4 | `world/surface-first-rebuild` → `server/paper-rpg-1.21.11` | Open, Draft, clean | Paper 1.21.11, THERIAN Core, CI, resource-pack каркас и QA; 288 коммитов |
| #5 | `server/paper-rpg-1.21.11` → `docs/project-start-readiness` | Open, Draft, clean | Документация старта и расширение repository-quality workflow |

«Clean» означает, что GitHub не видит конфликтов для текущей пары base/head. Это не означает, что содержимое принято владельцем или что ветка не нуждается в содержательной проверке. «Dirty» у PR #2 — фактический конфликт интеграции.

## Найденные расхождения

### PR #2: конфликт с актуальной базовой географией

GitHub compare для текущих refs показывает:
- base `world/foundation-and-templates`: `c9eb91fc1c40ddf819b37e7f007b5043c1b0ee24`;
- merge base: `7f045046e64c476ef5b4eeace8e39b60c825993c`;
- head `world/surface-first-rebuild`: `f5289bc4d04dcd3250f98551c2509ceea9e8959b`;
- 51 коммит в head и 19 коммитов base, которых нет в head;
- GitHub сообщает `mergeable=false`, `mergeable_state=dirty`.

Изменённый `world/maps/hydrology-candidates-v0.1.geojson` одновременно входит в PR #1 и модифицируется PR #2. Его нельзя перезаписывать одной из версий без сравнения геометрии и свойств. Сначала нужно выполнить трёхстороннее сравнение именно этого файла, сохранить исходные объекты и документировать каждое изменение.

### PR #3: полезные уникальные материалы и альтернативный генератор

У PR #3 есть самостоятельные материалы, которых нет в PR #4:
- `generate_detailed_surface_atlas.py` и его валидатор;
- `surface-atlas-v0.1.json`;
- `world/architecture/block-grid-archetypes-v0.1.md` и SVG;
- документация подробного атласа, океана, маршрутов, рек и QA.

При этом PR #3 также добавляет собственные версии:
- `generate_surface_first_heightmap.py`;
- `validate_surface_first_heightmap.py`;
- `world/39-surface-first-world-rebuild-v0.1.md`;
- `world/40-surface-first-implementation-status.md`.

Это альтернативная реализация, а не набор файлов, который следует без проверки копировать поверх PR #4. В версии генератора PR #3 ниже амплитуда рельефа и другие параметры горных систем; в PR #4 используется более выраженный вариант рельефа. Географический выбор нельзя делать только по тому, какая ветка новее.

PR #3 в текущем состоянии GitHub имеет `mergeable=true`, однако он основан на старом merge base. После изменения base/head или интеграции PR #2 это состояние может измениться.

### PR #2 содержит устаревший экспортёр Java 26.3

В PR #2 были добавлены:
- `tools/worldgen/export_surface_to_java_world.py`;
- `tools/worldgen/validate_java_world.py`;
- зависимость `amulet-core==1.9.54`.

Сам экспортёр жёстко задаёт Java Edition `(26, 3, 0)`, а workflow PR #2 проверяет API Amulet для этого формата. Это несовместимо с зафиксированной целью THERIAN — Minecraft Java 1.21.11 + Paper 1.21.11.

PR #4 уже удаляет оба этих скрипта и удаляет зависимость Amulet из `requirements.txt`. Это правильное направление; старый экспортёр нельзя возвращать в итоговую ветку. Для 1.21.11 нужен отдельный проверенный экспортный путь, а не переименование старого скрипта.

## Рекомендуемый порядок интеграции

1. **Сохранить PR #1 как источник базовой географии.** Перед интеграцией ещё раз проверить исходные карты, индексы и статус черновых данных. PR #1 сейчас clean относительно `main`, но остаётся Draft.
2. **Сверить PR #2 с текущим PR #1.** Разрешить конфликт GeoJSON трёхсторонним сравнением. Переносить природные слои, пространственные аннотации и QA, но не переносить Amulet-экспортёр Java 26.3.
3. **Включить уникальные материалы PR #3.** Перенести детальный атлас и блоковые архетипы как отдельные компоненты. Совпадающие файлы генератора/валидатора/спецификаций свести вручную, сохранив историю альтернатив и тестируя итоговую версию.
4. **Интегрировать PR #4 поверх согласованной географии.** PR #4 содержит серверный каркас, тесты, CI и улучшения QA, но его текущая база — PR #2. При переносе на новую основу нужно отдельно проверить все изменения общих файлов и повторить три CI workflow.
5. **Перенести PR #5 на окончательную интеграционную ветку.** Сейчас он намеренно основан на head PR #4; после смены базовой ветки нужно обновить base PR #5 и повторить repository-quality workflow.
6. Только после успешного CI и ручной проверки владельцем решить, какие PR переводить из Draft и объединять в `main`.

## Запреты и критерии завершения

- Не объединять PR автоматически и не переписывать существующие ветки без отдельного решения владельца.
- Не удалять черновые или альтернативные географические материалы: помечать их статусом и сохранять происхождение.
- Не считать preview/heightmap полноценным Minecraft save.
- Не возвращать Fabric/Forge/NeoForge как обязательную клиентскую зависимость.
- Не возвращать экспортёр Java 26.3 и Amulet в активную зависимость проекта.
- После интеграции должны пройти repository quality, terrain QA, THERIAN Core build + Paper smoke test.
- Перед объявлением мира готовым требуется отдельное открытие сохранения в Minecraft Java 1.21.11 и визуальная приёмка.

## Интеграционная ветка settlement runtime v2 — 2026-12-22

Создана отдельная ветка integration/settlement-runtime-v2 от последовательной цепочки PR #40 → #61 → #62 → #64 → #65 → #67 → #70 → #73 → #79 → #81 → #84 → #87 → #90. Её исходная точка — commit cfa75d03b78869b7101f816befaf50a0c0ca4862 (head PR #90). Ветка не объединена в main и пока является кандидатом для интеграционных проверок, а не production-ready релизом.

### Порядок изменений

| PR | Base | Что добавлено в цепочку |
|---|---|---|
| #40 | feature/settlement-runtime-placement | Fail-closed checkpoint, безопасная атомарная запись и восстановление процесса размещения |
| #61 | #40 | Сверка полного Bukkit BlockData с WorldEdit состоянием на каждой позиции схемы; block-entity NBT не сравнивается |
| #62 | #61 | Защита проходов footprint от переполнения координат int |
| #64 | #62 | Повторное использование clipboard одной схемы в пределах одной сборки |
| #65 | #64 | Явный запрет копирования сущностей из схем в обоих paste-путях |
| #67 | #65 | Проверка Minecraft int-range для ручной вставки |
| #70 | #67 | Единая безопасная работа с файлами схем: canonical path, запрет symlink, no-follow open, проверка реального размера потока |
| #73 | #70 | Потоковый лимит распакованного GZIP/NBT: 8 MiB на файл и 32 MiB суммарно по уникальным схемам сборки |
| #79 | #73 | Дорожный контракт непосредственно в SettlementBuildService.parsePlan(): вход постройки, 4-соседняя связность, отсутствие циклов и финиш на периметре площади |
| #81 | #79 | /therianstructures list исключает symlink, каталоги, пустые файлы и файлы вне лимита размера |
| #84 | #81 | До 16 детерминированных входов к площади в актуальном planner schema v2; мосты выключены |
| #87 | #84 | Строгая проверка целочисленных координат и настроек, запрет bool/float/string и ограничение 1–40 построек |
| #90 | #87 | Исправления WorldGen-документации по WorldEdit 7.3.19, размерам и фактическому ручному запуску runtime |

### Переносы из соседних веток

- Контракт дорог из PR #53 перенесён в #79. Исходная sibling-ветка не должна повторно объединяться поверх нового стека без сверки.
- Проверки координат из #56 и числовых настроек из #60 перенесены в #87.
- Документационные изменения #58 перенесены в #90.
- PR #71 был основан на planner schema v1 и разрешал мосты по умолчанию. Эта ветка закрыта; её идея альтернативных входов перенесена в #84 на schema v2 с allow_bridges=False.
- PR #48 (общий координатный контракт WorldGen) и PR #51 (проверка legacy planner samples) в эту runtime-цепочку пока не включены. Их нужно сверять отдельно с общей архитектурой WorldGen; не смешивать LOCAL_XZ и Minecraft block coordinates и не переносить legacy planner как второй runtime-генератор.

### Проверка и блокирующие условия

Все перечисленные PR, кроме закрытого #71, оставлены Draft. GitHub считает текущие головы PR #73, #79, #81, #84 и #87 объединяемыми с их непосредственными base, но это не подтверждает корректность программы.

На 2026-12-22 GitHub Actions завершал jobs до первого шага: у соответствующих jobs steps=null. Для PR #87 повторная попытка (attempt 2) завершилась так же. Последние известные run IDs:

- PR #73: 51103409251, 51103409271;
- PR #79: 51104283864;
- PR #81: 51104793111, 51104792911;
- PR #84: 51105741364, 51105741484;
- PR #87: 51106871326, 51106871221 (attempt 2 также без шагов).

Эти статусы не являются провалом тестов: Python unittest, Gradle/JUnit и Paper runtime не запускались. Локально выполнены только изолированные проверки алгоритма выбора 16 точек площади и _require_int; они не заменяют запуск проектного тестового набора.

**Перед переводом PR из Draft обязательны:**
1. Успешный repository-quality workflow и полный Python test suite для tools/worldgen/settlements.
2. gradle --no-daemon -p plugins/therian-structures clean test build на Java 21 с Paper API 1.21.11 и WorldEdit Bukkit 7.3.19.
3. Smoke/integration test на отдельном Paper 1.21.11 мире: чтение всех 15 схем, размещение плана v2, сверка BlockData, остановка/перезапуск и восстановление checkpoint.
4. Визуальная проверка в Minecraft: двери, ступени, направления блоков, крыши, интерьеры, проходы и стыки дорог.

Текущие ограничения сохраняются: мосты, terraform, ротация схем, rollback частичной постройки и проверка block-entity NBT не реализованы. Entity records из схем не копируются. Не объединять интеграционную ветку в main до успешного выполнения этих ворот и ручного подтверждения владельцем.

## Последующие изменения settlement runtime — 2026-12-22

PR #96 перенаправлен непосредственно в `integration/settlement-runtime-v2`. GitHub compare подтвердил, что diff содержит только три файла planner v2; четыре уникальных документационных коммита integration сохраняются на base-стороне. PR остаётся Draft до запуска тестов.

| PR | Base → head | Состояние | Назначение |
|---|---|---|---|
| #96 | `integration/settlement-runtime-v2` → `fix/strict-settlement-site-metadata` | Open, Draft, mergeable | Site ID / allowed_biomes validation, проверка полного A* маршрута и запрет транзита через площадь в planner |
| #101 | #96 → `fix/runtime-reject-plaza-transit` | Open, Draft, mergeable | Независимый Paper-контракт: маршрут не пересекает внутреннюю область площади |
| #115 | #101 → `fix/runtime-enforce-settlement-radius` | Open, Draft, mergeable | Schema v3: обязательный `site_radius`; Paper независимо проверяет дороги и footprint; planner сверяет wet cells/bridge markers, buildability, сухой grade и bridge span |
| #102 | #115 → `fix/require-settlement-progress-marker` | Open, Draft, mergeable | Checkpoint требует явный boolean `building_in_progress`; malformed/legacy checkpoint блокирует авто-восстановление |
| #129 | #115 → `fix/empty-settlement-plan-qa-v3-rebased` | Open, Draft, mergeable | Повторно перенесён empty-plan QA на актуальный head #115; сохранены все router-contract проверки |
| #116 | #115 → `fix/empty-settlement-plan-qa-v3` | Closed, superseded | Устаревшая база после изменений planner в #115; перенесено в #129 |
| #103 | #96 → `fix/chapel-bell-support` | Open, Draft, mergeable | Колокол часовни стоит на внутреннем полу; свеча сохраняется; двухэтажные townhouse/townhall имеют три ступени и двухблочный проход через перекрытие; все 15 построек сохраняют внутренний фонарь и общий бочонок с опорой; коптильни таверн, доменная печь кузницы, жернов мельницы и сундуки башен обращены к свободным проходам и имеют опору на пол; входной коридор от крыльца через обе половины двери до интерьера проверяется во всех 15 постройках; центральные фасадные окна `tavern_village_a`, `watermill_riverside_a` и `watchtower_border_a` больше не перезаписывают верх двери; свеча часовни перенесена с оси входа; добавлены регрессионные проверки |
| #110 | #115 → `fix/empty-settlement-plan-qa` | Closed, superseded | Перенесено через #116 в #129; старую ветку не интегрировать |
| #106 | `integration/settlement-runtime-v2` → `docs/settlement-runtime-followup-map` | Open, Draft, mergeable | Эта карта зависимостей и статуса проверок |

### История и интеграция

Общий предок integration и ветки PR #96: `a71a71d2ce43ee2010288e01a7cb10711ca9b478`. PR #96 содержит 18 уникальных коммитов; integration содержит 4 уникальных документационных коммита: `ed2408d9` (`world-generation/STATUS.md`), `cfa75d03` (`world-generation/structures/README.md`), `b595574f` (`docs/BRANCH_RECONCILIATION.md`) и `03c204b4` (`docs/SETTLEMENT_RUNTIME_ACCEPTANCE.md`). Файловые наборы не пересекаются. После смены base PR #96 на integration compare показывает только три planner-файла и `mergeable=true`; это сохраняет обе стороны истории без ручного копирования файлов.

### Порядок последовательной интеграции

1. PR #96 — planner v2; не сливать до реального Python CI.
2. PR #101 — Paper plaza guard, поверх #96.
3. PR #115 — schema v3 / site radius, поверх #101.
4. После #115 можно переносить #102 (checkpoint) и #116 (empty QA) по одному; они не должны обходить #115, так как обе ветки теперь основаны на нём.
5. PR #129 (empty-plan QA) заменил #116 после обновления #115; интегрировать только после #115 и успешного Python CI.
6. PR #103 (генератор часовни) можно интегрировать отдельно после #96, с повторной проверкой diff.
7. После каждого шага обновлять эту карту и acceptance record. Никаких непроверенных слияний в `main`.

### CI для новых PR

- PR #96: `51117587067`, `51117587070`.
- PR #101: `51117796992`.
- PR #102: `51131516671`, `51131516761`.
- PR #103: `51141267077` (previous head; job `157937322222` завершился до первого шага). Head `924f5eea` added entrance-approach checks and moved the chapel candle; run `51142859500`, job `157942906627`, stopped before the first step. Head `ef1445cf` extended checks across porch, both door halves and interior approach. Head `a36529e0` prevents central facade windows in `tavern_village_a`, `watermill_riverside_a` and `watchtower_border_a` from overwriting the upper door half. Head `10f5fb25` moves the shared storage barrel to a fixture-free supported interior cell and adds a regression test for all 15 structures. Head `03d3ae5d` corrected smoker/blast-furnace orientation; run `51145211446`, job `157951019880`, stopped before the first step (`steps=null`). Head `8e4b0e38` turned the mill grindstone and tower chests toward clear interior cells. Current head `3aaf2087` extends fixture checks to verify floor support as well as orientation and clear interaction cells; run `51146211991`, job `157954491132`, stopped before the first step (`steps=null`). Current docs head `9e14b922` run `51143996624`, job `157946810051`, also stopped before the first step.
- PR #106: `51142980293` (current docs head; job `157943326966` завершился до первого шага).
- PR #115: `51137764067`, `51137764084` (schema v3 radius and full router-contract validation; both jobs stopped before the first step).
- PR #116: `51134653096`, `51134653135` (closed as superseded; do not integrate).
- PR #129: `51138217850`, `51138217893` (both jobs stopped before the first step).

У всех завершённых jobs, проверенных для этих runs, `steps=null`: выполнение завершалось до первого шага. Для job PR #102 `157903186459` endpoint логов вернул `404 BlobNotFound`. Это не результат проваленных unit tests — Python unittest, Gradle/JUnit и Paper runtime фактически не выполнялись. PR #110 закрыт как superseded и не входит в список проверок активной ветки.

## Вывод

Сейчас нельзя безопасно назвать `main` готовой рабочей основой: основной серверный PR #4 зависит от незавершённого PR #2, а детальный атлас PR #3 в него не включён. Подготовка репозитория завершится не косметическим объединением веток, а созданием одной проверенной интеграционной основы, в которой сохранены уникальные материалы всех трёх направлений и отсутствует код для Java 26.3.
