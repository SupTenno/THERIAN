# 55 — Surface-first heightmap validator edge cases

## Найденные дефекты

`validate_surface_first_heightmap.py` продолжал декодирование после обнаружения неверного dtype/bit depth. При пустой rasterized land mask или отсутствии ocean pixels статистические операции `min/max` могли завершиться исключением вместо понятного QA failure.

## Исправления

- Неверный dtype теперь немедленно возвращает диагностическую ошибку.
- Пустая маска суши и маска без океана обнаруживаются до вычисления высот и статистик.
- Добавлены три synthetic tests: 8-bit input, пустая суша и отсутствие океана.

## Границы

Тесты добавлены в общий worldgen unittest suite, но в текущем Actions run job не получил runner и ни один step не исполнился. Поэтому результаты тестов пока не объявляются PASS.
