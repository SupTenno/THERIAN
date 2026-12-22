# Аудит интеграции поселений с дорожной и торговой сетью

**Статус:** статический анализ двух producer scripts и atlas v0.2; spatial annotations не генерировались.  
**Исходники:** build_spatial_annotations.py и world-atlas-v0.2.geojson в world/surface-first-rebuild.

## 1. Текущие независимые источники точек

В проекте одновременно существуют три класса пространственных точек:
1. Пять вручную заданных settlement features в atlas v0.2: SET-ADV, SET-CITY-WEST, SET-CITY-CENTRAL, SET-PORT-EAST, SET-VILLAGE-01. Все proposed.
2. Автоматические settlement opportunities: до двух точек на каждый natural region, status candidate_only.
3. Kingdom centre options: по одной потенциальной точке на политический полигон, также candidate_only.

Они не объединены в единый набор узлов и не имеют общего реестра identity/ownership.

## 2. Как строятся маршруты сейчас

Исходные торговые линии atlas v0.2 сохраняются как conceptual_trade_route. A* строит альтернативный land path между первой и последней координатами каждой исходной линии.

Алгоритм не использует:
- settlement_opportunity;
- future_kingdom_centre;
- settlement feature IDs как route endpoints;
- существующие TradeNode/Settlement registry;
- demand, supply, stock, contracts или permissions.

Следовательно, новый A* path может соединять координаты из старого маршрута, но не подтверждённые экономические узлы. Он не гарантирует, что путь ведёт к выбранным settlement candidates.

## 3. Найденные архитектурные разрывы

### 3.1. Нет единого Node identity

Точки описываются разными feature IDs, а A* получает только пары целых координат. После генерации невозможно надёжно ответить, какой settlement или порт обслуживает конкретный маршрут, если координаты сдвинутся.

**Контракт:** route candidate должен хранить from_node_id/to_node_id и snapshot координат/версии геометрии. Узел должен иметь стабильный ID, тип, status и source reference. Координаты не заменяют идентификатор.

### 3.2. Нет правила выбора settlement candidates для сети

Не определено, должны ли новые поселения:
- подключаться к ближайшему существующему узлу;
- соединяться друг с другом внутри региона;
- образовывать hub-and-spoke сеть;
- заменять старые концептуальные endpoint points;
- оставаться изолированными исследовательскими вариантами.

Автоматическое соединение ближайших точек сейчас было бы произвольным решением и может породить лишние дороги.

**Контракт:** сначала сеть получает утверждённый набор nodes и их роли; только затем строятся route candidates. До этого candidates остаются несвязанными.

### 3.3. Существующие route endpoints могут быть не пригодны

Исходные endpoints совпадают с координатами proposed settlements в atlas, но статусы не подтверждены и suitability terrain для них не проверяется в качестве обязательного условия. A* вернёт пустой путь, если endpoint не land; если он land, этого недостаточно для безопасной площади города или транспортного узла.

**Контракт:** узел должен отдельно иметь terrain_site_status, access_status и settlement_approval_status. A* path existence — только одна из проверок.

### 3.4. Не разделены локальные пути и экономические связи

Физическая дорога — геометрическая инфраструктура. Торговый маршрут — логическая связь между узлами и может использовать несколько дорог/водных переходов. Supply contract — отдельное обязательство по товару и направлению.

**Контракт:** Settlement/TradeNode → RouteCandidate/InfrastructureLink → TradeEdge → SupplyContract/Shipment. Ни один слой не должен автоматически повышать статус следующего.

### 3.5. Нет сетевой оценки покрытия и изолированных поселений

После выбора набора settlement candidates нет анализа connected components, узлов без дорог, узлов с одним путём, альтернативных путей и мостовых cut edges. Нельзя определить устойчивость сети и последствия потери одного перехода.

**Контракт:** после утверждения node set строить граф и отдельно считать isolated nodes, degree, bridges/articulation points, edge-disjoint alternatives и coverage. Для кандидатов эти метрики должны быть advisory, не основанием автоматического approval.

## 4. Рекомендуемая последовательность интеграции

1. Зафиксировать стабильный Node registry и правила identity.
2. Свести atlas settlements и generated opportunities в отдельный candidate register, не меняя исходные статусы.
3. Добавить global conflict report: candidate↔candidate и candidate↔existing node.
4. Получить решение по ролям узлов: city, village, port, outpost, hub.
5. Утвердить subset nodes для первой тестовой сети.
6. Построить land/river-aware route candidates между конкретными node IDs.
7. Провести графовый аудит покрытия и отказоустойчивости.
8. Лишь после отдельного согласования переводить route candidate в planned/approved infrastructure.

## 5. Приёмочные synthetic tests

1. Изменение координаты node не меняет его stable ID.
2. Route candidate с неизвестным from_node_id/to_node_id отклоняется.
3. Route endpoints сохраняют исходные node IDs и координатный snapshot.
4. Неутверждённый settlement opportunity не становится активным TradeNode.
5. Путь между двумя nodes не повышает status самих nodes.
6. Физическая связность не создаёт SupplyContract или Shipment.
7. Изолированный node и bridge/cut-edge отражаются в network QA.
8. Геометрические версии узлов/маршрутов несовместимы без явного migration/revalidation.

## 6. Ограничения

Ни один исходный файл не менялся. Генерация annotations, A* и графовые тесты не запускались. Все пять atlas settlements остаются proposed; generated opportunities остаются candidate_only. Этот документ задаёт архитектурный контракт, а не подтверждает готовую торговую сеть.
