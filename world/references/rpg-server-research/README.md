# Исследование ранобэ для RPG-сервера THERIAN

Цель — извлекать проверяемые принципы построения RPG-мира и игровых систем, а не пересказывать книги.

## Источники
- Grimgar of Fantasy and Ash — Ao Jyumonji.
- Mushoku Tensei: Jobless Reincarnation — Rifujin na Magonote.
- Re:Zero — Tappei Nagatsuki.
- That Time I Got Reincarnated as a Slime — Fuse.

## Приоритеты
1. География, климат, маршруты и транспорт.
2. Поселения, архитектура, инфраструктура и планировка.
3. Расы, существа, экология и отношения народов.
4. Боевая система, оружие, роли отряда и тактика.
5. Магия, навыки, обучение, ограничения и развитие.
6. Монстры, подземелья, боссы, добыча и риск экспедиций.
7. Гильдии, наставники, профессии, законы и репутация.
8. Экономика, торговля, производство, ресурсы и логистика.
9. Фракции, государства, дипломатия, войны и управление.
10. NPC как участники симуляции мира: цели, знания, распорядок и связи.
11. Игровые циклы, прогрессия и долгосрочная мотивация.

Диалоги не являются самостоятельным направлением. Они учитываются только если раскрывают правила мира, квестовую информацию, отношения фракций или экономические договорённости.

## Маркировка достоверности
- **ТЕКСТ** — подтверждено доступным текстом произведения.
- **ИЗДАТЕЛЬ** — подтверждено только официальным описанием тома/серии.
- **АНАЛИЗ** — вывод о функции или принципе.
- **THERIAN** — самостоятельное предложение по проектированию.
- **НЕИЗВЕСТНО** — данных недостаточно; догадки запрещены.

Изучаются общие принципы. Имена, сюжетные линии, узнаваемые символы, персонажи и тексты первоисточников не копируются.

## Текущий статус
- **Re:Zero:** том 1 — отдельный тематический комплект; тома 2–3 — обзор арки; тома 4, 5 и 9 — обзорные заметки. Томов 6–8 в доступном корпусе нет. Системный синтез доступных материалов добавлен отдельно. Глубина разборов неодинакова.
- **Grimgar:** подготовлено досье и корпусный реестр; есть предварительные наблюдения по издательским описаниям. Полные тексты томов не изучены.
- **Mushoku Tensei:** подготовлено досье и корпусный реестр; есть проверенные издательские карточки томов 1–2. Полные тексты томов не изучены.
- **Tensura:** подготовлено досье и корпусный реестр; есть проверенные издательские карточки томов 1–3 и предварительные наблюдения по аннотациям. Полные тексты томов не изучены.

Аннотации издателя и библиография не заменяют анализ самого текста. Полное изучение четырёх произведений не заявляется.

## Документы
- 00-work-plan-and-acceptance.md — рабочий план, порядок и критерии приёмки.
- 01-source-based-observations.md — наблюдения по доступным источникам.
- 02-rpg-system-analysis.md — анализ игровых систем.
- 03-paper-implementation-translation.md — технический перевод в архитектуру Paper.
- 04-research-gap-register.md — пробелы и шаблон анализа томов.
- 05-publisher-bibliography-and-reading-queue.md — издательские карточки и очередь чтения.
- 06-rezero-cross-volume-systems-synthesis.md — синтез уже доступных разборов Re:Zero.
- 07-cross-series-design-principles.md — межсерийный синтез с матрицей доказательств и проектными принципами THERIAN.

### Дополнительные извлечения по томам Re:Zero
- `../collections/REZERO-library/arc-02/volume-02-03-system-extraction.md` — системные выводы по существующим заметкам томов 2–3.
- `../collections/REZERO-library/arc-03/volume-04-05-09-system-extraction.md` — системные выводы по существующим заметкам томов 4, 5 и 9. Это вторичный анализ обзора, а не повторное чтение FB2.

Это исследовательский каркас с частично разобранным корпусом Re:Zero, а не завершённое исследование всех томов.
- 08-publisher-synopsis-research-queue.md — вопросы для чтения по официальным аннотациям ранних томов Grimgar, Mushoku Tensei и Tensura; не является анализом полных текстов.
- 09-settlement-model-spec.md — проектная спецификация поселения THERIAN: сущности, запасы, службы, производство, события, связи модулей, этапы MVP и критерии приёмки.
- 10-geography-settlement-economy-contract.md — контракт связи поселений с географией, ресурсами и торговыми маршрутами; сохраняет проектные статусы и границы ответственности подсистем.
- 11-trade-network-resilience-model.md — модель торговой сети: узлы, рёбра, контракты, поставки, отказоустойчивость, альтернативные маршруты, события и тестовые сценарии.
- 12-world-settlement-trade-consistency-audit.md — сверка реестра поселений, концептуального макета, географии и торговых требований; фиксирует расхождения и блокеры данных.
- `schemas/trade-network-draft.schema.json` — JSON Schema чернового торгового графа с обязательной provenance и запретом смешения локальных и игровых координат.
- `tools/research/validate_trade_network.py` — стандартно-библиотечный валидатор ID, ссылок, статусов и gate для active-рёбер.
- `tools/research/fixtures/trade-network-valid.synthetic.json` и `trade-network-invalid.synthetic.json` — синтетические контрольные примеры; не данные мира.
- `tools/research/tests/test_validate_trade_network.py` — unit-тесты торгового графа.
- `tools/research/validate_geojson_layer.py` — статический валидатор GeoJSON: ID, типы/статусы, координаты LOCAL_XZ_1200, геометрия, provenance и запрет преждевременного утверждения.
- `tools/research/tests/test_validate_geojson_layer.py` — синтетические тесты географического слоя.


- `tools/research/validate_map_relationships.py` — межслойный аудит геометрии: положение поселений относительно контура суши, пересечения речных линий с берегом, привязка концов маршрутов к точечным объектам и сравнение версий атласа.
- `tools/research/tests/test_validate_map_relationships.py` — синтетические тесты геометрических отношений; предупреждения не повышают статус черновых объектов.

- `tools/research/validate_polygon_topology.py` — warning-only проверка пересечений природных/политических полигонов и вершин, выходящих за draft-контур суши.
- `tools/research/tests/test_validate_polygon_topology.py` — синтетические тесты пересечений, общих границ и выхода за контур.

- `tools/research/validate_cross_layer_ids.py` — сверка стабильных ID и типов между реестром поселений/ориентиров, атласом и подключёнными дополнительными слоями; не сравнивает природные регионы, реки и маршруты с реестром поселений, предупреждает о новых поселениях и блокирует approved/implemented без provenance.
- `tools/research/tests/test_validate_cross_layer_ids.py` — восемь синтетических тестов для отсутствующих ID, межслойных дублей, provenance, несовпадения типов, отсутствующего типа и необязательного слоя.

- `tools/research/validate_trade_geo_refs.py` — сверяет `atlas_feature_ref` торговых узлов с допустимыми типами объектов атласа, а `atlas_trade_route_ref` — только с картографическими `trade_route`; отдельно проверяет `travel_route_ref` по переданному реестру travel. Отсутствующие необязательные реестры дают предупреждения.
- `tools/research/tests/test_validate_trade_geo_refs.py` — восемь синтетических тестов связности торгового графа с атласом и реестром travel.

- `tools/research/validate_trade_water_crossings.py` — диагностирует пересечения торговых коридоров с реками, зависимости от мостов и геометрическую привязку концов маршрутов к поселениям; не изменяет геометрию и не повышает статусы.
- `tools/research/tests/test_validate_trade_water_crossings.py` — 11 синтетических тестов пересечений маршрутов и рек, близости/статуса мостов, общих мостов, привязки концов маршрутов и некорректного входного атласа.
- `tools/research/validate_hydrology_candidates.py` — warning-only аудит алгоритмических гидрологических кандидатов: проверяет координаты, нулевые сегменты, самопересечения, отношения между кандидатами, контакты с реками атласа и торговыми маршрутами; при передаче draft-контура дополнительно проверяет положение концов и пересечения береговой линии. Не выводит направление стока и не утверждает гидрологические связи.
- `tools/research/tests/test_validate_hydrology_candidates.py` — 13 синтетических тестов геометрии, береговых отношений и сохранения статуса кандидатов.

- `tools/research/validate_trade_connectivity.py` — анализирует активную связность торгового графа, изолированные узлы, терминальные узлы степени 1, критические рёбра (graph bridges), articulation points и последствия отказа узла. Не моделирует направленность, пропускную способность или поставки.
- `tools/research/tests/test_validate_trade_connectivity.py` — синтетические тесты связности, отключённых рёбер, критических узлов/рёбер, некорректных ссылок и необязательного входа.

Исследовательские Python-валидаторы подключены к `.github/workflows/repository-quality.yml`: изменения `tools/research/**/*.py` запускают workflow, а job выполняет весь набор `unittest` из `tools/research/tests`. До получения результата CI это изменение считается настройкой проверки, а не подтверждением прохождения тестов.
- `13-directed-trade-flow-contract.md` — отделяет топологическую достижимость транспорта от направленного потока товара, подтверждённого источника и возможности поставки; фиксирует будущие поля/проверки и открытые решения без преждевременного изменения draft-схемы.
- `tools/research/validate_directed_trade_flow.py` и `tools/research/tests/test_validate_directed_trade_flow.py` — отдельная draft-диагностика направленной достижимости `from_node_id → to_node_id`; не подтверждает наличие товара, договора или фактической доставки.

- Directed flow validator дополнительно оценивает число рёберно-независимых путей и минимальный directed edge cut; повторно используемые route refs в минимальном разрезе показываются отдельно. Это абстрактная диагностика trade edge IDs, не доказательство независимости физической инфраструктуры.

- `tools/research/validate_trade_water_crossings.py` дополнительно группирует найденные зависимости по bridge ID и показывает мосты, используемые несколькими торговыми коридорами; статус proposed не считается подтверждённой инфраструктурой.

- `tools/research/validate_trade_water_crossings.py` дополнительно сопоставляет концы картографических торговых линий с точками поселений и выдаёт `route_endpoint_dependencies`. Это геометрическая привязка draft-атласа, а не runtime travel graph; допуск переправ и допуск поселений задаются отдельно.

- `14-surface-first-hydrology-pipeline-audit.md` — статический аудит derived drainage, ложноположительных QA-флагов, озёр-кандидатов, полноты проверки Java save и несовпадения Minecraft 26.3/Java 25 с целевой Paper 1.21.11/Java 21. Не меняет чужую ветку.

- `15-surface-first-route-planner-audit.md` — статический аудит A* по суше: диагональное срезание водных углов, пробелы тестирования и ограничения выборочного route QA. Исправление оставлено владельцу surface-first ветки.

- `16-surface-first-export-and-ci-audit.md` — аудит экспорта: неверный pull_request base filter PR #2, тавтологичный QA-счётчик дренажа, необработанные пустые маски в validator, отсутствие асимметричного теста raster-to-chunk, проверка границ чанков для деревьев.

- `17-surface-heightmap-generator-validation-audit.md` — аудит preflight GeoJSON, пустых масок, молчаливого clipping, тривиальных границ кодирования и отсутствующих slope acceptance thresholds.

- `18-spatial-annotations-site-selection-audit.md` — аудит выбора поселений и центров политических регионов, пустых exploration anchors, входных растров, локальной пригодной площади и единиц измерения маршрутов.

- `19-natural-layers-drainage-region-audit.md` — аудит Priority-Flood: циклические края `np.roll`, береговые outlet seeds, семантика концов рек, неиспользуемые biome weights и нормировка региональных весов.

- `20-biome-layer-export-contract-audit.md` — сопоставление `biome_code`/`region_weights` с Amulet exporter: weights не экспортируются, 4×4 majority включает ocean cells в смешанных береговых quart patches.

- `21-vegetation-generation-export-audit.md` — согласованность tree mask/species, chunk-safe margin, проверки NPZ и диагностика фактически поставленных крон.

- `22-hydrology-export-invariants-audit.md` — аудит river/lake masks, filled height, речных/озёрных уровней воды и post-export контроля непрерывности.

- `23-exporter-vertical-indexing-and-recovery-audit.md` — аудит отрицательных Y, вертикальных секций, readback QA и восстановления после сбоя экспорта через staging.

- `24-world-metadata-spawn-and-readback-audit.md` — аудит spawn, level.dat, точного покрытия 10 000 чанков, пустых масок и полноты readback QA.

- `25-surface-first-ci-acceptance-audit.md` — аудит CI: ложноположительная drainage assertion, слабый preflight heightmap/NPZ, отсутствие unit tests и отличие Java 26.3 prototype от Paper 1.21.11/Java 21.

- `26-astar-route-metrics-and-corner-policy-audit.md` — аудит A*: диагональное срезание углов, неточная длина, выборочный max slope, river crossings и проверки входных массивов.

- `27-settlement-candidate-spatial-audit.md` — аудит глобального расстояния между поселениями, конфликтов с точками атласа, политической принадлежности, доступности пресной воды и footprint suitability.

- `28-settlement-route-network-integration-contract.md` — контракт стабильных Node IDs, связи settlement candidates с route candidates и разделения физической дороги, TradeEdge и SupplyContract.

- `29-political-boundaries-and-settlement-membership-audit.md` — проверка пересечений королевств, выхода границ за контур суши, непокрытых территорий и принадлежности пяти поселений.

- `30-trade-route-political-jurisdiction-audit.md` — трассировка трёх проектных маршрутов по политическим полигонам и подсчёт переходов между территориями.

- `31-natural-region-overlap-and-biome-assignment-audit.md` — аудит пробелов/перекрытий природных полигонов, hard/soft region assignment, settlement membership и biome quart majority.

- `32-natural-region-index-contract-audit.md` — аудит скрытой зависимости annotations от порядка natural_region features в atlas и region_id mapping producer.

- `33-exploration-and-dungeon-candidate-audit.md` — аудит score подземелий и зон исследования, fail-open anchor при пустом score, единиц радиуса и отсутствия геологических данных.

- `34-natural-resources-and-vegetation-export-audit.md` — аудит отсутствующих ore/deposit layers, региональной вероятности деревьев, species mapping, пересечений крон и biome quart export.

- `35-resource-stock-and-harvesting-contract.md` — будущий контракт ResourceOccurrence/Stock/HarvestOperation/ResourceLot, единиц запасов, атомарности добычи и regeneration.

- `36-world-export-target-compatibility-audit.md` — проверка Java 26.3 exporter против production target Paper 1.21.11/Java 21, горизонтальной и вертикальной адресации и требований к readback.

- `37-heightmap-input-integrity-and-encoding-audit.md` — проверка формул uint16 heightmap, fingerprint источников и валидации GeoJSON между producer, natural layers и exporter.

- `38-surface-first-ci-run-and-route-gates-audit.md` — разбор успешного Actions run 49020727929, route sample metrics, ограничений readback и отсутствующих route acceptance gates.

- `39-astar-route-corner-cutting-audit.md` — аудит 8-neighbour A*: диагональное срезание углов водных клеток, отсутствие hard slope cap и неполный отчёт derived route.

- `40-atlas-route-river-bridge-geometry-audit.md` — точные пересечения ROUTE-01..03 с RIVER-01..04 и сверка route_id/river_id четырёх bridge markers по геометрии.

- `41-settlement-road-network-topology-audit.md` — шесть endpoint-to-settlement совпадений, внутренние junctions и связность пяти proposed-поселений через три маршрута.

- `42-bridge-reference-integrity-fix.md` — исправление сопоставления переправ: ближайший мост теперь обязан соответствовать route_id и river_id пересечения.

- `43-route-segmentation-and-junction-contract.md` — стабильные RouteDefinition/RouteJunction/RouteSegment IDs, разрезание линий в подтверждённых поселениях и граница с TradeNetwork.

- `44-trade-edge-vs-physical-route-resilience.md` — уточнение: edge-disjoint paths считаются по TradeEdge IDs и не доказывают независимость физических дорог/сегментов.

- `45-route-segment-failure-diagnostic.md` — draft validator for single RouteSegment failures, shared dependencies and directed reachability.

- `46-route-segment-junction-continuity.md` — проверка упорядоченной цепочки RouteSegment по from_junction_id/to_junction_id и отказ от активного ребра при разрыве.

- `46-route-segment-junction-continuity.md` — ordered RouteSegment chain и сопоставление её крайних junction с `TradeNode.junction_id`.

- `45-route-segment-failure-diagnostic.md` — отказоустойчивость RouteSegment, junction chain и координатная сверка геометрии сегментов с junction registry.

- `47-route-segment-geometry-integrity.md` — самопересечения, нулевые отрезки и endpoint geometry checks для RouteSegment.

- `47-route-segment-geometry-integrity.md` — самопересечения, нулевые отрезки, межсегментные пересечения и наложения.

- `48-route-hydrology-crossing-audit.md` — геометрические пересечения RouteSegment с реками и поиск близких bridge/ford features без автоматического подтверждения проходимости.

- `49-atlas-trade-hydrology-crosscheck.md` — фактическая координатная сверка ROUTE-01..03 с atlas rivers и семью hydrology candidates v0.1.

- `48-route-hydrology-crossing-audit.md` — запуск непосредственно на GeoJSON atlas, пересечения маршрутов с реками и кандидаты переправ.


- `50-hydrology-candidate-geometry-audit.md` — геометрия и граф связности семи hydrology candidates; см. `validate_hydrology_connectivity.py`.

- `51-hydrology-region-endpoint-crosscheck.md` — принадлежность 14 концов гидрологических кандидатов природным и политическим регионам atlas v0.2.

- `52-hydrology-land-boundary-audit.md` — проверка семи гидрологических кандидатов и atlas rivers относительно draft continent outline v0.3.

- `52-hydrology-coastline-crosscheck.md` — положение семи hydrology candidates относительно чернового coastline outline v0.3.

- `53-continent-outline-geometry-integrity.md` — замыкание, нулевые рёбра, самопересечения и площадь draft outline v0.3.

- `53-coastline-representation-version-audit.md` — точная сверка геометрии SVG/GeoJSON v0.3 и несогласованность имён v0.1/v0.2.

- `54-region-polygons-land-containment-audit.md` — проверка природных и политических регионов atlas v0.2 относительно draft outline.

- `55-region-polygon-ring-integrity.md` — замыкание, самопересечения и нулевые рёбра восьми региональных полигонов atlas v0.2.

- `55-terrain-manifest-generator-consistency-audit.md` — сверка высотных диапазонов, выходных имён, горных осей и версии контура между terrain manifest и генераторами.

- `55-terrain-manifest-generator-consistency-audit.md` — сверка высотных диапазонов, выходных имён, горных осей и версии контура между terrain manifest и генераторами.
- `56-natural-layers-ci-coverage-audit.md` — алгоритмы natural layers, пробелы тестирования и включение worldgen suite в CI.

- `57-drainage-and-river-tracing-regression-tests.md` — новые синтетические регрессионные тесты накопления стока и трассировки рек.

- `58-lake-candidate-extraction-and-tests.md` — выделение depression-based lake candidates и пять регрессионных сценариев.

- `59-region-weight-normalization-and-fallback.md` — нормализация региональных весов, nearest-region fallback и проверки входных массивов.

- `60-tree-candidate-layer-extraction-and-tests.md` — детерминированная маска деревьев, ограничения по высоте/склону/воде и тесты.

- `61-settlement-site-terrain-candidates.md` — исследовательская маска площадок поселений по высоте, уклону, воде и площади пятна.

- `62-settlement-site-access-connectivity.md` — land-only A* доступность площадок-кандидатов до существующих поселений; draft мосты не считаются готовыми.

- `63-water-aware-settlement-and-route-connectivity.md` — land-only доступность площадок и запрет маршрутам пересекать реки/озёра без модели переправ.

- `64-atlas-bridge-crossing-alignment-audit.md` — проверка трёх реальных пересечений trade routes/rivers относительно draft bridge markers.

- `65-bridge-span-geometry-contract.md` — контракт геометрии пролёта, legacy Point и LineString span diagnostics.

- `66-bridge-bank-endpoint-validation.md` — проверка береговых концов LineString bridge span по raster land mask.

- `67-bridge-approach-connectivity-contract.md` — контракт двух береговых подходов и проверки их связи с дорогами по walkable mask; повторная проверка выявила и исправила пропущенную инициализацию bridge ID, добавлены проверки дублирующихся ID и некорректных координат.

- `68-raster-grid-contract.md` — общий контракт индексации LOCAL_XZ_1200 для растров и пространственных валидаторов.

- `69-natural-layer-raster-contract-integration.md` — подключение raster metadata и shape validation к writer/readers природных слоёв.

- `70-natural-layer-reader-audit.md` — аудит NPZ readers, исправление CI consumer и проверка source heightmap.

- `71-natural-layer-source-fingerprint.md` — SHA-256 provenance исходной heightmap и проверки writer/readers/CI.

- `72-natural-layer-generation-manifest.md` — generation manifest исходников и параметров natural layers с проверками в readers/CI.

- `73-natural-layer-runtime-reproducibility.md` — версии Python/NumPy/SciPy/Pillow, runtime validation и ограничения воспроизводимости.
