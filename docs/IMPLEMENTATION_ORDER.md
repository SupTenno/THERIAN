# THERIAN — порядок интеграции и реализации

Этот порядок рассчитан на текущие наработки. Он не предполагает переписывать готовые модули или объединять все ветки одним merge.

## Этап 0. Общая инженерная основа

- [x] Зафиксировать Paper 1.21.11 и Java 21.
- [x] Создать единый корневой Gradle aggregator для трёх независимых first-party plugin builds и закрепить запуск через Gradle Wrapper 8.14.3.
- [x] Вынести версии Paper API, JUnit, WorldEdit, Java и версии плагинов в общий version catalog.
- [ ] Подтвердить wrapper integrity и root aggregator build на GitHub Actions.
- [ ] Проверить, что standalone сборки каждого модуля по-прежнему работают.
- [ ] Добавить общий Paper 1.21.11 runtime smoke test для Core + WorldGen + Structures.

## Этап 1. Согласование контрактов данных

1. Зафиксировать THERIAN1 v1 header/cell layout; менять только с явной новой версией.
2. Settlement adapter должен передавать UNKNOWN flood status для bundle v1; неизвестное не равно безопасному.
3. Settlement plan schema v3 должен хранить SHA-256 исходного NPZ, contract version, origin, dimensions, requested bounds и пару LOCAL_XZ/world coordinates.
4. Не разрешать автоматическую вставку plan до target-world binding и runtime fingerprint check.
5. Довести coordinate contract: LOCAL_XZ ↔ MINECRAFT_BLOCK_XZ, origin, dimensions, fingerprint, overflow.
6. Добавить coordinate metadata/fingerprint к spatial annotations и settlement plans.
7. Обеспечить, чтобы planner и exporter использовали одну функцию `build_cells()`.
8. Зафиксировать stable IDs для регионов, площадок, зданий, предметов и навыков.
9. Добавить consumer tests на несовпадение версии, origin, dimensions, fingerprint и координатные границы.

**Gate:** WorldGen, settlement planner и Structures должны читать один и тот же источник координат/terrain identity; ни один consumer не может угадывать origin.

## Этап 2. Объединение runtime без дублирования

1. Сохранить THERIAN Core единым владельцем профиля, progression, skills, combat, items и UI.
2. В интеграционной ветке уже выборочно перенесены Core RPG исходники и fixes PR #149, #136, #138; следующий шаг — проверить общий build/runtime и согласовать перенос в основную integration base.
3. Сохранить WorldGen отдельным startup plugin; он не должен зависеть от Core.
4. Сохранить Structures отдельным optional plugin с мягкой зависимостью WorldEdit.
5. Запретить циклические plugin dependencies; межплагинные контракты описывать явно.

**Gate:** один чистый Paper server instance загружает Core, WorldGen и Structures одновременно; все команды и lifecycle корректны; выключение не оставляет фоновые задачи.

## Этап 3. Доведение settlement pipeline

1. Разделить macro site selection, terrain/road routing и micro building placement.
2. Свести каталоги archetypes к одному owner; не поддерживать второй JSON/YAML каталог с теми же ID и размерами.
3. Обеспечить flood risk как `unknown / screened / rejected`, а не bool, где `false` ошибочно трактуется как «без риска».
4. Проверять полный perimeter footprint и все required terrain samples.
5. Сохранять несколько кандидатов площадки и переходить к следующему, если маршрут/размещение невозможно.
6. Внедрить persistent placement ledger по `world_id + site_id + plan_fingerprint` и безопасное восстановление после прерывания.
7. Добавить планировщик bounded placement batches; не выполнять крупную вставку синхронно одним вызовом.

**Gate:** повторная команда не дублирует здания; прерванное размещение восстанавливается; все блоки/границы/дороги проходят проверку.

## Этап 4. Интеграция Core RPG

Порядок внутри Core:

1. Profile lifecycle + schema migration + backup recovery.
2. Attribute/progression model and transactional persistence.
3. Item catalog + stable namespaced IDs + equipment validation.
4. Skill registry + prerequisites + learning transactions.
5. Combat resolution + damage acceptance + cooldowns + target policy.
6. Weapon mastery, summons and lifecycle expiry.
7. UI read-models that consume Core services without owning duplicate state.
8. NPC/quest/economy domains after the above contracts stabilize.

**Gate:** повторные события не дают дубли наград; reconnect не применяет stale callbacks; ошибки storage не теряют подтверждённые действия; отключение корректно закрывает executors и journals.

## Этап 5. Общий acceptance и эксплуатация

- Python repository/terrain/structure tests.
- Gradle unit tests всех трёх модулей.
- Paper 1.21.11 clean startup с точными версиями плагинов.
- WorldGen verification на representative grid, chunk boundaries и высотных границах.
- Structures import and placement tests на disposable world.
- Core profile save/load/restart/recovery tests.
- Integration tests между settlement plan, fingerprint и placement ledger.
- Нагрузочные тесты main-thread budget и storage queue.
- Визуальная проверка Minecraft 1.21.11 обычным клиентом.
- Сохранить артефакты и логи; статус Verified присваивать только тем уровням, которые реально выполнены.

## Условие выпуска

Не переводить подсистему в Verified по одному успешному compile/build. Нужны автоматические тесты, Paper runtime и ручная проверка там, где результат визуален или зависит от мира.
