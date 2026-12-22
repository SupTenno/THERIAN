# Статус подготовки генерации мира

## Текущая стадия

Рабочая область и специализированное задание генерации подготовлены. Готовое Minecraft-сохранение для Paper 1.21.11 пока не создано и не прошло визуальную проверку.

## Реальный Paper worldgen — новый этап

Добавлен отдельный модуль `plugins/therian-worldgen/`, который использует публичные Paper 1.21.11 API `ChunkGenerator` и `BiomeProvider`. Он читает версионированный бинарный bundle, строит реальные блоки чанков, водные колонки, биомы и простые деревья. Vanilla noise, surface, caves, decorations и structures для этого мира отключены, чтобы не перезаписывать результат.

Добавлен `tools/worldgen/export_terrain_bundle.py`: он проверяет слои, формирует русла рек с неглубоким ложем, уровни воды, выбирает сухую и свободную от деревьев точку спавна и экспортирует bundle с SHA-256 и JSON-манифестом. Края растровой карты обязаны оставаться океаном; за пределами карты генератор продолжает морское дно по граничной глубине.

Добавлен отдельный workflow `.github/workflows/world-generation-runtime.yml`. Он должен:
- запустить генерацию heightmap, гидрологии, биомов и пространственных аннотаций;
- собрать bundle и проверить его метаданные;
- собрать и протестировать Paper-плагин на Java 21;
- создать временный Paper 1.21.11 мир с генератором из `bukkit.yml`;
- проверить спавн, океан, реку и озеро командой `/therianworldgen verify`.

Это первый этап настоящей генерации чанков, а не финальная приёмка всего мира. Результат пока относится к одному локальному континентальному прототипу 1200×1200, а не к глобальной карте семи континентов.

## Что уже есть в репозитории

- Документация географии, регионов, поселений и маршрутов — `world/`.
- Концепция мира включает семь континентов; прежняя документация одного континента требует согласования и не должна приниматься за глобальную карту.
- Геометрия континента и тематические карты — `world/maps/`.
- Генератор карты высот, валидаторы, природные слои, пространственные аннотации, анализатор footprint-based buildability и прототипы построек — `tools/worldgen/`.
- Серверная архитектура Paper 1.21.11 — `server/`.
- Общее задание Codex по всему репозиторию — `CODEX_TASK.md`.
- Специализированное задание по генерации — `world-generation/CODEX_BRIEF.md`.

## Последние инженерные проверки

- Усилен Priority-Flood QA: проверяются parent-order и реальные прибрежные outlets рек.
- A* маршруты запрещают диагональное срезание непроходимых углов.
- Сопоставление регионов выполняется по постоянным ID, а не по порядку объектов GeoJSON.
- Добавлены unit tests для гидрологии и pathfinding, а также проверка settlement/route annotations в CI.
- Для каждого обязательного исходного trade route генератор записывает явный результат A*: success или failed с причиной отказа.
- Парсер terrain bundle дополнительно защищён от переполнения при clamp крайних координат и проверке вертикального диапазона; добавлены соответствующие Java-тесты.
- Пространственный валидатор сверяет ID исходных маршрутов с отчётом генератора и производными линиями; обнаруживает пропущенные/лишние результаты, повторные ID, неуспешный поиск и дубли производных путей.
- Для успешного A* проверяются также начальная и конечная координаты: производная линия обязана соединять те же точки, что и исходный маршрут.
- Добавлены unit tests на отсутствующий результат, неуспешный маршрут, успешный маршрут, несовпадение конечных точек, отсутствие пути для отдельного исходного маршрута и дублированную производную линию.
- **CI подтверждён:** на commit `e48e5d38fffb3e07fceafc92afc2bb8cccfb492a` успешно завершился workflow `THERIAN surface-first terrain QA`, включая unit tests, генерацию heightmap, природных слоёв, пространственных аннотаций и все QA-инварианты.
- Подробности и ограничения зафиксированы в [техническом аудите](../docs/CODEX_AUDIT.md).

## Анализ строительных площадок — новый этап

Добавлен отдельный анализатор `tools/worldgen/buildability.py` и CLI `tools/worldgen/analyze_buildability.py`. Он строит прямоугольные footprint-кандидаты для столицы, города, посёлка, деревни, крепости, порта, фермы, аванпоста и входа в подземелье.

Для каждого кандидата проверяются вся площадка, границы растра, полное покрытие сушей, отсутствие рек и озёр внутри footprint, уклон, перепад высот, шероховатость, доступность пресной воды и близость побережья для порта. Рассчитываются ориентировочные объёмы срезки и подсыпки относительно медианной отметки площадки. Кандидаты имеют стабильные ID, прямоугольную геометрию и не должны пересекаться.

Это только оценка пригодности. Анализатор не меняет высоты, не создаёт постройки, не утверждает площадки и не подключён к Paper bundle. Если начало мировых координат не задано явно, выход остаётся в локальной системе X/Z. Результат записывается отдельно в `buildability-sites.geojson`.

В workflow добавлены запуск анализатора и отдельный валидатор `tools/ci/validate_buildability.py`. На commit `9bd74d2` Python tests, генерация GeoJSON и валидатор прошли. Найдено 15 площадок пяти типов: city, town, village, fortress и outpost (по три каждого). Capital, port, farm и dungeon_entrance не найдены; это остаётся незакрытым результатом, а не скрывается за тем, что спецификации типов существуют в коде.

## Что не готово

- Нет принятого итогового Minecraft-сохранения для Paper 1.21.11. Базовый runtime smoke test на Paper 1.21.11 прошёл на контрольных точках спавна, океана, реки и озера, но полный мир не принят.
- Старый экспериментальный экспортёр Java 26.3 удалён из активного кода. Новый bundle-exporter и Paper ChunkGenerator реализованы; их окончательная совместимость подтверждается отдельным runtime CI.
- Не подтверждена визуальная проверка итогового мира в клиенте Minecraft 1.21.11. Runtime smoke test в CI не заменяет ручной осмотр.
- Buildability footprints пока являются отдельным GeoJSON-артефактом и не интегрированы в bundle, терраформацию или строительный генератор.
- Некоторые карты и линии рек остаются концептуальными и требуют сверки с высотной моделью.
- Существующие карты одного континента и сетка 1200 × 1200 не описывают весь мир из семи континентов и не должны использоваться как глобальная география.
- Генераторы тестового города/квартала являются прототипами, а не законченным городом.

## Следующий исполнитель

При полной переработке репозитория Codex начинает с `CODEX_TASK.md`: аудит всех подсистем, исправление инженерной основы, затем последовательная реализация. К генерации мира он переходит в установленном основном заданием порядке и выполняет специализированный `CODEX_BRIEF.md`.

Не начинать массовую генерацию или перестройку проекта до проверки исходных данных и совместимости инструментов с Minecraft 1.21.11.


## Единый контракт географических артефактов — ТЗ №1

На ветке `world/minecraft-buildable-terrain` добавлен первый вертикальный срез общего контракта:

- `world-generation/schema/world-manifest-1.0.0.schema.json` описывает версионированный manifest;
- `tools/worldgen/build_world_manifest.py` связывает текущие результаты генерации, сохраняет seed, world/continent/region IDs, преобразование LOCAL_XZ → Minecraft X/Z, вертикальную систему и SHA-256 артефактов;
- `tools/worldgen/validate_world_manifest.py` проверяет обязательные поля, безопасные пути, наличие файлов и контрольные суммы;
- `tools/worldgen/tests/test_world_manifest.py` проверяет детерминированность manifest и обнаружение изменённых артефактов;
- workflow `world-generation-runtime.yml` включает сборку и проверку manifest после экспорта bundle.

Текущий origin `(0, 0)` и `continent-01` остаются **предварительными**. Manifest не утверждает глобальное положение континента и не превращает candidate-only площадки в одобренные места строительства.

**Статус текущего вертикального среза:** Verified by CI/runtime (2026-12-22, GitHub Actions run #145, commit `1448c0c575cb6beb7fa7c73d1a150072ba2e0860`).

Подтверждено:
- 31 Python unit test пройден;
- полный конвейер surface-first → natural layers → spatial annotations → buildability → terrain bundle выполнен;
- общий world manifest сформирован и проверен вместе с SHA-256 всех девяти артефактов;
- Paper 1.21.11 плагин собран и тесты Java пройдены;
- отдельный Paper 1.21.11 запущен; команда `therianworldgen verify` подтвердила спавн, океан, реку и озеро;
- для текущего seed получено 6 114 речных ячеек, 23 551 озёрная ячейка и 1 529 кандидатов деревьев.

Это подтверждает только воспроизводимость текущего прототипного конвейера и runtime smoke test. **Визуальная приёмка мира в клиенте Minecraft не выполнялась**, глобальная система семи континентов и полный набор критериев buildability/маршрутов ещё не реализованы.


## Buildability diagnostics and geography schema — 2026-12-22

Implemented on the same work branch, but **not yet verified by a successful CI run**:

- the buildability analyzer now records rejection reasons per site type;
- the search report records sampled centres, shortlist size, candidate cap and whether the search stopped at that cap;
- the default maximum is 20 candidates per type. It is a ceiling, not a target count; the generator does not fabricate sites;
- the manifest validator now applies the published Draft 2020-12 JSON Schema in addition to cross-field, path-safety and SHA-256 checks;
- `world-geography-1.0.0.schema.json` defines the target package structures for continents, regions, water features, site candidates, route candidates and object-placement annotations. Existing pipeline artifacts do not yet form a complete document conforming to this schema.

The latest workflow attempts (#178 and #180) ended before a runner was assigned (`runner_id=0`, no executed steps). This is an infrastructure failure, not evidence that the tests passed or failed. The last complete successful run remains #145 at commit `1448c0c`; it predates these additional changes. Re-run CI before marking the new diagnostics and geography schema Verified.
