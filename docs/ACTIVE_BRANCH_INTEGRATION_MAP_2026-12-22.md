# Актуальная карта активных веток THERIAN

**Срез GitHub:** 22 декабря 2026, 16:30–16:35 (+03:00).  
**Назначение:** быстро понять, какие Draft PR образуют цепочки, где пересекаются файлы и какие проверки ещё не дают считать результат готовым. Это снимок, а не команда на merge.

## Общие правила

- Все перечисленные PR остаются открытыми Draft; ни один из них не считается интегрированным в `main`.
- `mergeable=true` — только отсутствие обнаруженного GitHub конфликта в текущей паре base/head. Это не подтверждение совместимости архитектуры, успешных тестов или правильного порядка интеграции.
- Состояние PR, HEAD SHA и CI нужно перепроверять перед каждым переносом: ветки продолжают изменяться.
- Не объединять PR автоматически. Работать через отдельные integration-ветки и проверять итоговый единый commit.
- Цель проекта остаётся неизменной: Minecraft Java 1.21.11, Paper 1.21.11, Java 21, без обязательных клиентских модов.

## Карта текущих PR

| PR | Base → head | Коммиты / файлы | Назначение и зависимость |
|---|---|---:|---|
| #5 | `server/paper-rpg-1.21.11` → `docs/project-start-readiness` | 14 / 8 | Стартовая документация и repository readiness; база для PR #7 и #9 |
| #6 | `docs/project-start-readiness` → `server/core-foundation-hardening` | 78 / 16 | Усиленное Core и профили; база для PR #11 и #15 |
| #7 | `docs/project-start-readiness` → `world/generation-pipeline-hardening` | 157 / 37 | WorldGen runtime и terrain pipeline; база для PR #10 и #13 |
| #8 | `server/paper-rpg-1.21.11` → `server/skill-training-foundation` | 30 / 22 | Исходная реализация обучения; её доменную логику переносить на PR #6, не заменять усиленный ProfileService |
| #9 | `docs/project-start-readiness` → `research/rpg-server-systems` | 64 / 27 | Исследование RPG-систем; GitHub сообщает mergeable=false, требует отдельного разбора конфликтов |
| #10 | `world/generation-pipeline-hardening` → `feature/settlements-generation` | 51 / 11 | Исходный terrain-aware planner поселений; база для PR #12 |
| #11 | `server/core-foundation-hardening` → `integration/core-skills-foundation` | 43 / 27 | Перенос навыков на усиленный Core; интеграционная ветка поверх PR #6 |
| #12 | `feature/settlements-generation` → `integration/worldgen-shared-architecture` | 8 / 1 | Общий контракт WorldGen ↔ Settlements; зависит от PR #10 |
| #13 | `world/generation-pipeline-hardening` → `integration/worldgen-heightmap-fix` | 12 / 8 | Исправления семантики Paper HeightMap и terrain bundle |
| #14 | `integration/worldgen-heightmap-fix` → `integration/settlement-planner` | 16 / 12 | Интеграция planner с canonical WorldGen; зависит от PR #13 |
| #15 | `server/core-foundation-hardening` → `server/rpg-interface-foundation` | 15 / 9 | Первый интерфейс профиля; зависит от API и lifecycle PR #6 |
| #16 | `integration/settlement-planner` → `feature/settlement-placement-runtime` | 59 / 23 | Runtime размещения планов; зависит от PR #14 |
| #20 | `world/lore-and-geography-tz2` → `content/worldbuilding-parallel-track` | 15 / 6 | Контентный дизайн, NPC и сюжетная сеть; независимая Markdown-ветка |
| #28 | `server/paper-rpg-1.21.11` → `ops/server-operations-foundation` | 94 / 10 | Offline backup, restore, диагностика и эксплуатационные процедуры |

Числа отражают момент среза и могут измениться после новых коммитов.

## Критические пересечения и безопасный порядок

### 1. Core, профили, навыки и UI

Фактический список файлов показывает следующие пересечения:

- PR #6 ↔ PR #8: `TherianPlugin.java`, `ProfileService.java`, `ProfileStorage.java`, `ProfileStorageTest.java`.
- PR #6 ↔ PR #11: общие bootstrap/profile файлы; PR #11 намеренно строится поверх PR #6.
- PR #8 ↔ PR #11: пересекаются все основные файлы навыков, `PlayerProfile.java`, bootstrap и plugin descriptor. Это ожидаемое портирование, но не повод сливать две ветки поверх друг друга.
- PR #6 ↔ PR #15: `TherianPlugin.java`, `TherianCommand.java`, README; интерфейс должен использовать lifecycle и сервисы усиленного Core.
- PR #11 ↔ PR #15: общие bootstrap/command/plugin descriptor/README. Нужно согласовать регистрацию команд и listeners в одном итоговом bootstrap.

Рекомендуемый порядок:
1. Зафиксировать PR #6 как источник истины для ProfileService, ProfileStorage, очереди операций и восстановления.
2. Проверить PR #11 поверх актуального PR #6: сохранить навыки, мастерство, schema migration и операции обучения, не откатывая усиление профилей.
3. Перенести UI из PR #15 поверх того же интегрированного Core; не дублировать регистрацию команд, listeners и меню.
4. Выполнить миграционные тесты schema v1 → v2, persistence навыков, восстановление backup, player quit/rejoin, shutdown и Paper smoke на одном commit.

PR #8 остаётся источником исходной доменной реализации и тестов, а не веткой для прямого merge поверх PR #6.

### 2. WorldGen, поселения и runtime размещения

Цепочка зависимостей:
`#7 → #13 → #14 → #16`.

Параллельная ветка #10 — исходная реализация planner поверх #7. PR #12 добавляет контракт WorldGen/Settlements поверх #10. Перед интеграцией необходимо сопоставить контракт PR #12 с canonical terrain bundle, который использует цепочка #13/#14/#16. Нельзя принимать два разных формата terrain snapshot.

Точки контроля:
- WorldGen владеет высотами, водой, биомами и природными слоями.
- Settlements читает canonical bundle и не создаёт собственную высотную карту или гидрологию.
- PR #14 должен использовать результаты PR #13, а PR #16 — план и схемы PR #14.
- PR #16 пока не имеет подтверждённого Paper/WorldEdit runtime acceptance; наличие preflight и unit-тестов геометрии не доказывает корректную вставку в тестовом мире.
- Roads/bridges в planner не означают, что блоковые дороги и мосты уже строятся.

Безопасный порядок: сначала сверить контракт #12 с фактическими полями canonical bundle; затем проверить #13; после — #14; и только затем runtime #16. PR #10 сохранять как исходный источник и сравнивать по логике, не копировать целиком поверх интеграционной цепочки.

### 3. Контент и исследование

- PR #20 отделён от технической цепочки и не должен менять API, WorldGen или форматы данных.
- PR #9 содержит исследовательские материалы, но текущий GitHub статус — `mergeable=false`; перед переносом нужно разобрать конфликтующие файлы и проверить источники/выводы.
- Контентные документы должны оставаться проектными спецификациями до согласования регионального профиля и игровых контрактов. Не превращать временные ID NPC/квестов в глобальную схему без отдельного решения.

### 4. Эксплуатация

- PR #28 отделён от игровых подсистем и меняет только `ops/` и собственный workflow.
- Offline backup требует штатной остановки Paper; `--server-stopped` — подтверждение оператора, а не автоматическая проверка процесса.
- Наличие процедуры restore drill не означает, что реальное восстановление уже проверено.
- Последний доступный workflow PR #28 на момент предыдущей проверки завершился до доступных steps; тесты не подтверждены.
- Не подключать автоматическое расписание или live snapshot до согласования целевого хоста и корректного механизма snapshot.

## Проверки, которые должны относиться к итоговой интеграции

Нельзя переносить успешный CI одного исходного PR на объединённую ветку. Для общего интеграционного commit нужны:

1. Java 21 и Gradle clean test build всех затронутых плагинов.
2. Python compile/tests WorldGen, Settlements и связанных адаптеров.
3. Paper 1.21.11 smoke/runtime tests с реальными плагинами.
4. Проверка schema migration и восстановления профиля на данных предыдущей схемы.
5. Проверка команд, меню, listeners и plugin lifecycle после объединения Core/skills/UI.
6. Генерация canonical terrain bundle, planner fixed-center и auto-center, затем проверка placement preflight.
7. Отдельная визуальная проверка вставленных schematics в тестовом мире.
8. Restore drill на отдельной копии Paper для эксплуатационной ветки.
9. Проверка документации, локальных ссылок, JSON и отсутствия секретов.

Если GitHub Actions не назначает runner или не предоставляет steps/logs, результат помечать как **непроверенный**, а не как ошибку исходников и не как успешный тест.

## Что не следует делать сейчас

- Не пытаться объединить все Draft PR одним merge.
- Не переписывать базовые ветки ради уменьшения числа PR.
- Не переносить старый ProfileService из PR #8 поверх PR #6.
- Не создавать параллельный terrain format для Settlements.
- Не считать schematic placement готовым по одному compile или геометрическим unit-тестам.
- Не назначать глобальные координаты, климат, государства и имена NPC только ради ускорения контентной работы.
- Не включать production backup, live snapshot или расписание без проверенной процедуры и согласованного окружения.

## Итог

Сейчас проект развивается несколькими последовательными цепочками, а не одной линейной веткой. Самые рискованные точки интеграции — Core/profile/skills/UI и WorldGen/Settlements/placement. Контент и эксплуатация могут развиваться параллельно, если не вмешиваются в чужие контракты. Следующий технический шаг — не массовый merge, а доведение каждой цепочки до проверяемого интеграционного commit и только затем общая сборка.
