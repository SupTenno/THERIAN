# 60 — Priority-Flood and drainage accumulation contracts

## Найденные риски

`priority_flood` до этого предполагал совпадающие 2D-растры, bool land mask и конечную elevation. Некорректная форма, NaN/Infinity или пустая маска могли привести к исключению внутри обхода либо некорректному порядку в heap.

`drainage_accumulation` без проверки доверял parent pointers и order. Дублированные/пропущенные индексы, ссылка на воду или parent после child могли тихо исказить накопление или вызвать неверный результат.

## Исправления

- Priority-Flood проверяет типы, размерность, одинаковую форму, непустой raster, конечность elevation, bool dtype и наличие суши.
- Drainage accumulation проверяет форму parent/land, целочисленный одномерный order, полное уникальное покрытие land cells, допустимые parent references и topological order (parent раньше child).

## Тесты

Добавлено 10 synthetic tests: пять для входного контракта Priority-Flood и пять для графа стока/порядка обхода, включая контрольный расчёт накопления на линейном русле.

## Ограничения

Полный pipeline, крупный 1200×1200 raster и геоморфологическое качество результата не запускались и не подтверждены этими unit-level изменениями.
