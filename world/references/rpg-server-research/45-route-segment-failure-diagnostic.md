# Диагностика отказов физических RouteSegment

**Статус:** новый draft-валидатор отказоустойчивости; не runtime travel и не подтверждённая география.

## Назначение

Предыдущий directed-flow validator считал независимость на уровне TradeEdge IDs. Новый инструмент добавляет слой диагностики: каждый active TradeEdge обязан ссылаться на физические `route_segment_refs`, а закрытие одного сегмента временно исключает все торговые рёбра, которые от него зависят.

Файл: `tools/research/validate_trade_segment_dependencies.py`.

## Контракт входа

- `nodes[]`: `id`, `status`;
- `route_segments[]`: `id`, `status`;
- `edges[]`: `id`, `from_node_id`, `to_node_id`, `status`, `route_segment_refs[]`.

В анализ попадают только active edges, у которых endpoints approved, каждый segment существует и имеет status approved. Некорректные статусы, повторные edge IDs, self-loops, неизвестные segment refs, дубли в списке segment refs и неподтверждённые segments отклоняются.

## Что вычисляется

Для пары source/target:
- directed reachability и один найденный путь;
- какие single-segment failures разрывают достижимость target;
- сохраняется ли достижимость при отказе каждого отдельного segment;
- какие физические сегменты используются несколькими TradeEdges.

Если registry отсутствует, инструмент возвращает warning и `segment_level_evaluated=false`; отсутствие данных не трактуется как успешная устойчивость.

## Граница модели

`route_segment_refs` — множество зависимостей конкретного TradeEdge. В этой версии проверяются порядок сегментов, непрерывность junction ID между соседними сегментами и совпадение крайних junction с `nodes[].junction_id`, если эти данные заданы. Геометрическая смежность координат, направление движения на местности и физическая проходимость не проверяются. Поэтому инструмент выявляет shared dependencies и single-segment cut, но не подтверждает, что последовательность сегментов образует физически непрерывный путь.

Сегментный registry не добавлен в существующую trade-network schema и не подставлен в atlas v0.2: реальные segment IDs пока не утверждены. Старые TradeEdge с `route_refs` не мигрируются автоматически.

## Тесты

Добавлен `tools/research/tests/test_validate_trade_segment_dependencies.py` с синтетическими сценариями:
1. цепочка, где отказ каждого сегмента разрывает путь;
2. две альтернативные ветви, устойчивые к одиночному отказу;
3. общий сегмент в нескольких торговых рёбрах;
4. suspended edge;
5. отсутствие segment refs;
6. неизвестный segment;
7. segment не approved;
8. duplicate edge ID даже при невалидном первом ребре;
9. неизвестный статус;
10. duplicate segment refs;
11. отсутствие registry;
12. target без source.

Файл содержит 20 уникальных test methods после устранения двух дублирующихся определений. Набор описывает только синтетический draft-контракт; фактический запуск и CI для этой ветки отдельно не подтверждены.
