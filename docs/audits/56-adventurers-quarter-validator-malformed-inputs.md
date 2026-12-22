# 56 — Adventurers Quarter validator malformed-input handling

## Найденная проблема

`validate_adventurers_quarter.py` напрямую индексировал поля документа и footprint без проверки типов. Повреждённый JSON со строкой вместо массива, отсутствующим bounds, некорректной точкой или неверным footprint мог завершить валидатор необработанным `KeyError`/`TypeError`, а не диагностикой QA.

## Исправление

- Добавлена проверка корневого объекта и массивов buildings/routes/interaction_points.
- Проверяются конечные числовые координаты; bool не принимается как число.
- Некорректные footprint и waypoints дают диагностические ошибки и исключаются из геометрических проверок.
- CLI теперь перехватывает ошибки чтения, декодирования и JSON parsing.

## Тесты

Добавлено пять synthetic tests на некорректный root, отсутствующие bounds, неправильный footprint, malformed route/POI и boolean/non-finite координаты.

## Ограничения проверки

Исходный документ Adventurers Quarter не менялся. Полный unittest suite и workflow не объявляются пройденными до фактического выполнения тестов на runner.
