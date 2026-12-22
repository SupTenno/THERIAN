# Эксплуатация THERIAN

Этот каталог содержит инструменты и процедуры обслуживания отдельного экземпляра сервера. Он не заменяет существующие инструкции по разработке и CI.

## Текущая реализация

### Резервные копии

Требования:
- Python 3.10+ (используется только стандартная библиотека);
- сервер должен быть полностью остановлен;
- архив хранится вне каталога исходного сервера;
- резервная копия может содержать пароли и токены из конфигураций плагинов — не загружайте её в Git или публичные хранилища.

Примеры:

```bash
python ops/backup/therian_backup.py backup --source /srv/therian --output /srv/backups/therian-2026-12-22.zip --server-stopped
python ops/backup/therian_backup.py verify --archive /srv/backups/therian-2026-12-22.zip
python ops/backup/therian_backup.py restore --archive /srv/backups/therian-2026-12-22.zip --destination /srv/restore-test/therian
python ops/backup/therian_backup.py prune --directory /srv/backups --keep 7
python ops/backup/therian_backup.py prune --directory /srv/backups --keep 7 --apply
```

Windows PowerShell:

```powershell
py -3 ops/backup/therian_backup.py backup --source "D:\THERIAN-SERVER" --output "E:\THERIAN-BACKUPS\therian.zip" --server-stopped
py -3 ops/backup/therian_backup.py verify --archive "E:\THERIAN-BACKUPS\therian.zip"
py -3 ops/backup/therian_backup.py restore --archive "E:\THERIAN-BACKUPS\therian.zip" --destination "D:\RESTORE-TEST\therian"
py -3 ops/backup/therian_backup.py prune --directory "E:\THERIAN-BACKUPS" --keep 7
py -3 ops/backup/therian_backup.py prune --directory "E:\THERIAN-BACKUPS" --keep 7 --apply
```

Выходной путь архива не может быть символической ссылкой; существующий файл также не перезаписывается.

Флаг `--server-stopped` — явное подтверждение оператора, а не автоматическое обнаружение процесса. Утилита не умеет безопасно снимать snapshot работающего мира. Для работающего Paper-сервера потребуется отдельный согласованный механизм snapshot с корректным сохранением миров и данных плагинов. На Windows дополнительно ограничьте доступ к каталогу резервных копий через NTFS ACL: `os.chmod` не заменяет настройку ACL и не гарантирует приватность архива.

В архив включаются файлы сервера, включая миры, плагины, конфигурации и пользовательские данные. По умолчанию исключаются только каталоги с именами `.git`, `cache`, `logs`, `crash-reports` и `backups`; список можно расширить через `--exclude`. Проверьте exclusions перед первым использованием.

Ротация архивов:
- `prune --directory ... --keep 7` сначала показывает план удаления без изменений;
- `prune --directory ... --keep 7 --apply` удаляет только старые архивы, прошедшие повторную проверку manifest, ZIP CRC и SHA-256;
- повреждённые архивы, каталоги и symlink не удаляются автоматически, а попадают в `skipped`;
- хранится не менее одного проверенного архива.

Восстановление:
- сначала проверяет структуру архива, ZIP CRC и SHA-256 каждого файла;
- сохраняет возможность восстановления старых архивов manifest schema v1; для них восстанавливаются файлы и необходимые родительские каталоги, но метаданные, отсутствовавшие в старом формате, восстановить нельзя;
- сохраняет пустые каталоги, права доступа POSIX и временные метки файлов и каталогов (в manifest);
- извлекает файлы во временный staging-каталог рядом с назначением;
- отказывается перезаписывать существующее назначение;
- отклоняет архивы с путями и компонентами каталогов, конфликтующими без учёта регистра (например, `Plugins/data` и `plugins/config.yml`), чтобы не допустить коллизий при восстановлении на Windows;
- переименовывает staging в итоговый каталог только после успешной проверки.

## Ротация резервных копий

Команда работает в режиме предварительного просмотра, если не указан `--apply`:

```bash
python ops/backup/therian_backup.py prune --directory /srv/backups --keep 7
python ops/backup/therian_backup.py prune --directory /srv/backups --keep 7 --apply
```

Она учитывает только ZIP-архивы с корректным manifest, ZIP CRC и SHA-256. Повреждённые архивы и symlink пропускаются. `--keep` не может быть меньше 1. Перед использованием `--apply` проверьте список `would_remove` в dry-run.

## Тесты

```bash
python -m unittest discover -s ops/backup/tests -v
python -m unittest discover -s ops/diagnostics/tests -v
```

## Что пока не реализовано

- автоматический backup работающего сервера;
- расписание резервных копий;
- автоматическая ротация по расписанию и удалённое хранилище;
- автоматическое управление процессом Paper;
- сбор live TPS/MSPT и интеграция с панелью мониторинга.

Эти функции нельзя корректно выбрать без сведений о целевой ОС, хостинге, способе запуска Paper и разрешённом механизме RCON/консоли.

 
## Диагностика хоста

Скрипт собирает короткий JSON-отчёт об ОС, архитектуре, версии Python, доступности Java и (если указан каталог сервера) доступном месте на диске и правах доступа.

Он **не читает** переменные окружения, конфиги плагинов, пароли, IP-адреса, имена пользователей, логи или содержимое миров. Путь сервера также не записывается в отчёт.

```bash
python ops/diagnostics/therian_diagnostics.py
python ops/diagnostics/therian_diagnostics.py --server-dir /srv/therian
python ops/diagnostics/therian_diagnostics.py --server-dir /srv/therian --output therian-diagnostics.json
```

Существующий файл отчёта не перезаписывается. Перед отправкой отчёта всё равно проверьте его содержимое.


Порядок полной проверки восстановления на отдельном Paper 1.21.11: [RESTORE_DRILL.md](RESTORE_DRILL.md).  
Инструкция по созданию изолированного staging: [TEST_ENVIRONMENT.md](TEST_ENVIRONMENT.md).  
Процедура измерения производительности и шаблон базовой линии: [PERFORMANCE_BASELINE.md](PERFORMANCE_BASELINE.md).

**Ограничение:** символические ссылки намеренно запрещены. На Windows POSIX-права не применяются, поскольку модель ACL отличается; защищайте каталог архивов средствами NTFS ACL. Это не образ диска и не сохраняет ACL, владельцев, alternate data streams или hard links.
