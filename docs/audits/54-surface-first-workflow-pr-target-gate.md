# 54 — Surface-first workflow PR target gate

## Найденный блокер

Workflow `.github/workflows/surface-first-validation.yml` запускался только для PR, направленных в `world/surface-first-rebuild`. PR #9 направлен в `docs/project-start-readiness`, поэтому изменения worldgen/CI из этой ветки не попадали под фильтр запуска. Это согласуется с отсутствием workflow runs для проверяемого HEAD, но само по себе не доказывает единственную причину отсутствия runs.

## Исправление

В фильтры `push` и `pull_request` добавлена целевая ветка `docs/project-start-readiness`; существующая ветка `world/surface-first-rebuild` сохранена. Path filters и шаги workflow не менялись.

## Проверка

Workflow повторно прочитан после записи. Проверено наличие обеих целевых веток в обоих событиях. Запуск Actions после изменения не был доступен в момент аудита; результат должен быть проверен по новому HEAD.
