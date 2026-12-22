# Защита веток THERIAN

**Целевая настройка:** GitHub repository ruleset для `main` и `integration/repository-stabilization`.

## Что должно быть включено

Для обеих веток:

- запрет прямого push;
- запрет force-push и удаления ветки;
- изменения только через Pull Request;
- обязательное обновление ветки относительно base перед merge;
- обязательные успешные проверки;
- запрет merge при unresolved review threads;
- минимум один approving review для `main`;
- для интеграционной ветки — минимум один review либо назначенный maintainer approval.

Обязательные проверки интеграционной ветки:

- `THERIAN integration / repository-quality`;
- `THERIAN integration / gradle-build`;
- `THERIAN integration / worldgen-python`;
- `THERIAN integration / operations-tests`;
- `THERIAN operations checks / ops-tests (ubuntu-latest)`;
- `THERIAN operations checks / ops-tests (windows-latest)`;
- `THERIAN terrain bundle and Paper runtime verification / generate-and-run`.

Для `main` дополнительно требуются проверки релизной сборки, Paper 1.21.11 smoke test и проверка восстановления staging backup.

## Как применить

Настройка защиты выполняется в GitHub с административными правами репозитория:

1. Откройте Settings → Rules → Rulesets.
2. Создайте active branch ruleset для `main`.
3. Добавьте запрет удаления, force-push и прямых обновлений; разрешите изменения только через PR.
4. Включите required status checks и выберите перечисленные проверки после первого успешного запуска workflow.
5. Создайте отдельный ruleset для `integration/repository-stabilization` с теми же запретами прямой записи и force-push.
6. Сохраните правила и проверьте их тестовым PR; убедитесь, что прямой push блокируется.

## Ограничение текущей автоматизации

GitHub branches API показывает `protected: false` для целевых веток; подробный endpoint защиты недоступен (403), а инструмента записи rulesets/branch protection в этой сессии нет. Этот файл фиксирует точные настройки, но не доказывает, что GitHub уже применил защиту. После применения правил повторно проверьте API `branches/{branch}/protection` или страницу Rulesets.
