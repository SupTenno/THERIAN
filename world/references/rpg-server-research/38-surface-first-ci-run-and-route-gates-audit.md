# Аудит фактического CI-прогона surface-first world export

**Проверенный run:** GitHub Actions run `49020727929`, commit `f5289bc4d04dcd3250f98551c2509ceea9e8959b`, 2026-12-12. Оба job завершились success. Логи получены из GitHub Actions.

## 1. Что реально прошло

Job `terrain-data`:
- compile pipeline;
- Amulet API smoke checks;
- deterministic heightmap generation;
- heightmap QA;
- drainage/lakes/biomes;
- spatial annotations;
- invariants for drainage, lake, tree, five-region output.

Job `java-world-export`:
- загрузка официального Java 26.3 server jar с проверкой SHA-1;
- создание чистого Java 26.3 template;
- экспорт полного мира;
- установка spawn;
- повторное открытие мира Amulet;
- sample checks;
- упаковка артефакта.

Итоговый report из лога:
- 9 801 chunks;
- land sample (379,594), Y=75, grass_block;
- ocean sample — water;
- biome sample — taiga;
- river sample — water;
- lake sample — water;
- tree sample — spruce_log;
- `first_person_verified=false`.

Это реальный успешный pipeline для Java Edition 26.3, а не Paper 1.21.11. Он не снимает production compatibility blocker.

## 2. Маршрутные QA-данные показывают пропуск в gate

В логе spatial annotations опубликован route report:

| Route | Land sample share | Revised length | Revised max sampled slope |
|---|---:|---:|---:|
| ROUTE-01 | 100% | 554 | 0.139 |
| ROUTE-02 | 100% | 358 | 0.300 |
| ROUTE-03 | 76.47% | 405 | 0.138 |

У ROUTE-03 только 39 из 51 sampled points (76.47%) находятся на суше. При этом CI продолжил export и завершился success: workflow gate проверяет drainage totals, uphill violations, количество рек, деревьев, озёр и пять регионов, но не требует 100% land samples для маршрутов.

У ROUTE-02 revised max sampled slope 0.300 — более чем вдвое выше значений двух остальных маршрутов. Порог приемлемого уклона не закреплён в workflow, поэтому это сигнал для route review, а не доказанное нарушение формального лимита.

**Вывод:** зелёный CI не означает, что торговые маршруты географически пригодны. Необходимо добавить явные route acceptance thresholds: land share, max/percentile slope, water-crossing/bridge dependency и endpoint connectivity. Значения порогов должны быть утверждены проектом, не придуманы валидатором.

## 3. Ограниченность world readback

`validate_java_world.py` проверяет:
- количество chunks не меньше 9 000;
- один sample land block;
- один ocean block;
- biome одного sample;
- по одному sample river, lake и tree trunk.

Это полезный smoke test, но не полная проверка:
- не сверяет всю высотную карту с экспортированными поверхностями;
- не проверяет все 9 801 chunks и края карты;
- не проверяет вертикальные границы;
- не сравнивает biome raster с biome readback по всем quart cells;
- не проверяет целостность всех крон/стволов;
- не запускает Paper 1.21.11.

## 4. Исправление предыдущего аудита высот

Фактический producer найден: `generate_surface_first_heightmap.py`, диапазон [-100,150], consumer decoder использует тот же диапазон. Формулы совпадают.

Отдельный legacy `generate_heightmap.py` кодирует [-150,220] и пишет в другой путь. Это несовместимый отдельный профиль; не доказано, что он участвовал в surface-first workflow. Аудит 37 скорректирован, чтобы не представлять это как ошибку текущего producer.

## 5. Рекомендуемый следующий этап

1. Утвердить маршрутные критерии land share/slope/bridges.
2. Сделать route QA hard gate до world export.
3. Проверить, почему ROUTE-03 выходит за сушу; не подгонять линию без проверки исходного замысла и воды.
4. Добавить full-grid surface/biome readback или разумную систематическую выборку с краями и чанковыми швами.
5. Отдельно выполнить загрузку результата на Paper 1.21.11 / Java 21 после решения version/export compatibility.

## 6. Ограничения

CI run был успешен, но относится к Java Edition 26.3 и выполняет выборочные проверки. `first_person_verified=false`. Логи подтверждают маршрутные показатели, но не доказывают, что ROUTE-03 фактически проходит через океан: доля суши ниже 100% требует геометрического разбора, поскольку часть samples может попадать на rasterized coastline/неверную маску. Карты и исходники не менялись.
