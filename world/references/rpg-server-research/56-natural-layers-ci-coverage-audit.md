# Аудит алгоритма natural layers и покрытия CI

**Статус:** статическое чтение исходника и тестов. `build_natural_layers.py` не запускался; NPZ/GeoJSON/preview не создавались. Исходники worldgen не менялись.

## 1. Что делает текущая цепочка

`build_natural_layers.py`:
1. Декодирует входную uint16 heightmap жёстко в диапазон [-100,150].
2. Растеризует контур v0.3 и строит land mask.
3. Запускает D8 Priority-Flood от всех береговых клеток.
4. Строит parent pointers и flow accumulation.
5. Выбирает русла по порогам accumulation (по умолчанию 2600 и 18000 клеток).
6. Выделяет lake candidates из depression fill depth.
7. Накладывает пять региональных полигонов atlas v0.2, назначая непокрытые клетки ближайшему региону.
8. Формирует draft biome/tree layers и review outputs.

Положительная сторона: направление стока выводится из высотного поля, а не из ручных полилиний; генератор отдельно пишет, что существующие реки и low-confidence candidates — только справочные линии. Priority-Flood проверяет, что все land cells посещены, а downstream parent расположен раньше child в порядке обхода.

## 2. Что реально покрывают существующие тесты

`tools/worldgen/tests/test_terrain_algorithms.py` проверяет:
- coastal mask без wraparound на краю массива;
- полный обход land cells Priority-Flood;
- порядок parent/child и отсутствие снижения filled height;
- несколько сценариев A* и полноту route annotations.

`test_city_datapack.py` проверяет упаковку datapack.

При этом в доступном test suite не найдено прямых тестов на:
- drainage accumulation и сохранение суммы потока;
- `trace_rivers`: достижение берегового outlet, отсутствие циклов, корректность длины линий;
- классификацию major/tributary;
- lake candidate filtering и минимальную площадь;
- region map при пересекающихся/непокрывающих полигонах;
- tree mask: границы суши, исключение воды/крутых склонов, детерминированность;
- согласованность NPZ, derived-rivers GeoJSON и QA JSON.

Это не доказывает дефект алгоритма, но оставляет наиболее важные выходные слои без регрессионной проверки.

## 3. Найденный CI gap

Текущий `.github/workflows/repository-quality.yml`:
- path filters включают `tools/research/**/*.py`, но не `tools/worldgen/**/*.py` и `tools/worldgen/requirements.txt`;
- job устанавливает Python, но не устанавливает NumPy/Pillow/SciPy;
- запускает только `tools/research/tests`;
- существующий `tools/worldgen/tests` не запускается.

Следовательно, правки генераторов, валидатора surface-first и worldgen tests могут не запускать quality workflow; даже ручное добавление worldgen test discovery без установки requirements завершится ошибкой импорта зависимостей.

## 4. Исправление CI

В workflow добавлены:
- path filters для `tools/worldgen/**/*.py` и `tools/worldgen/requirements.txt` в push и pull_request;
- установка зависимостей из `tools/worldgen/requirements.txt`;
- отдельный запуск `python -m unittest discover -s tools/worldgen/tests -p "test_*.py"`.

Исходники генераторов, карты и существующие тесты не менялись. Workflow YAML повторно прочитан после изменения. Сам GitHub Actions run должен подтвердить фактическое исполнение на PR; локальное исполнение в этой среде не заявляется.

## 5. Следующий технический пробел

После включения текущих тестов следующий приоритет — добавить unit tests для drainage accumulation, river tracing, lake filtering и region/tree outputs. Не вводить новые пороги рек/озёр или slope acceptance без решения владельца дизайна. Отдельно требуется fingerprint контракт heightmap↔outline↔natural layers, описанный в отчёте 37.
