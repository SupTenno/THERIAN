# Статус эксплуатационного направления THERIAN

**Дата:** 22.12.2026  
**Интеграционная ветка:** `integration/repository-stabilization`  
**Базовая реализация offline operations:** PR #28 / `ops/server-operations-foundation`  
**Целевая платформа:** Paper 1.21.11 / Java 21.

## Реализовано в коде

### Backup / restore
- Offline backup с manifest, SHA-256, ZIP verification и безопасным восстановлением в новый staging-каталог.
- Проверенная файловая ротация локальных архивов с dry-run по умолчанию.
- Live backup orchestrator `ops/backup/therian_live_backup.py`:
  - RCON `save-off` и `save-all flush`;
  - ожидание Core profile barrier;
  - snapshot через настроенную команду filesystem provider;
  - архивирование неизменяемого snapshot;
  - обязательная проверка read-only filesystem snapshot (в Btrfs example — `btrfs property get -ts SNAPSHOT ro`);
  - ZIP/manifest verification и SHA-256;
  - remote upload через `rclone`;
  - обратное скачивание загруженного архива во временный каталог, повторная ZIP verification и сравнение SHA-256;
  - локальная и удалённая ротация по количеству архивов.
- Core `ProfileService.beginBackupBarrier()`: блокирует новые profile operations, ждёт сериализованную очередь, сохраняет cache и возвращает AutoCloseable token.
- Команды `/therian backup begin|status|end` для RCON-управления profile barrier.
- Пример Btrfs + rclone конфигурации и ежедневный systemd timer.
- Restore drill `ops/backup/therian_restore_drill.py`: выбирает последний проверенный архив, восстанавливает staging, принудительно переводит server.properties на loopback, отключает RCON, запускает Paper jar, проверяет startup и загрузку THERIAN, THERIANWorldGen и THERIANStructures, штатно останавливает сервер.
- Ежемесячный systemd restore-drill timer.

### Monitoring / alerts
- `ops/monitor/therian_monitor.py`: TPS через `/tps`, MSPT через фактический avg/min/max ответ Paper `/mspt` (используется среднее 1m окно), RSS процесса Paper, новые ERROR/SEVERE/FATAL/Exception строки в latest.log.
- Первый запуск фиксирует baseline offset и не отправляет исторические ошибки.
- Пороговые оповещения отправляются через webhook; содержимое логов не передаётся.
- Ежеминутный systemd timer.
- `therian_alert.py` и systemd OnFailure template для уведомлений об отказе scheduled units.

### Тесты и документация
- Добавлены unit tests для profile backup barrier, snapshot command rendering, barrier polling, Paper-native MSPT parsing, threshold alerts, error log offsets/corrupt cursor state и restore drill staging settings.
- Добавлены Linux systemd templates и примеры конфигурации; пример live backup рассчитан на Btrfs + rclone remote, другие filesystem требуют отдельного snapshot adapter.
- Все секреты вынесены в environment/rclone config вне репозитория.

## Что не подтверждено

- Live backup не запускался на целевом Paper server.
- Btrfs snapshot не проверен на реальной файловой системе; Btrfs — только пример backend.
- RCON-команды и ответ Paper 1.21.11 не проверены на целевой сборке.
- Remote rclone destination не настроен; реальная загрузка, обратное скачивание, SHA-256 сравнение и удалённая ротация не выполнены.
- Не проведён restore drill на отдельном реальном Paper 1.21.11 staging.
- Monitor не подключался к реальному RCON/Paper PID/log.
- Webhook endpoint не настроен и не проверен.
- TPS/MSPT parser тестируется фиктивными строками; реальный формат ответа целевой Paper сборки ещё требуется подтвердить.
- Systemd timers — Linux implementation. Windows Task Scheduler implementation пока отсутствует.

## CI

Последние Actions runs для интеграционной ветки завершились failure до выполнения шагов: Jobs API возвращает `runner_id: 0`, пустой `runner_name` и `steps: []`. Это не доказательство ошибки тестов и не доказательство их успешного прохождения. Причина отсутствия runner не установлена. Локальный прогон в этой среде также не выполнялся.

## Безопасность и эксплуатационные ограничения

- Не открывать RCON наружу; слушать localhost или защищённую приватную сеть.
- RCON password, webhook URL и rclone credentials не коммитить.
- Восстановленную production-копию запускать только в network-isolated staging: конфиги плагинов могут содержать production endpoints/secrets.
- Для Btrfs example server root должен быть Btrfs subvolume. Для ZFS/LVM/Windows нужен отдельный snapshot adapter.
- Если release profile barrier или `save-on` не сработал, backup прерывается; проверить Paper console и вручную вернуть autosave/profile service в нормальное состояние.
- Не считать live backup/restore принятым до фактического staging drill.

## Следующие действия

1. Уточнить ОС, filesystem и snapshot backend целевого Paper host.
2. Уточнить remote storage (S3-compatible/SFTP/другое) и настроить rclone remote вне Git.
3. Устранить неназначение GitHub Actions runners и получить реальное выполнение всех тестов.
4. На тестовом Paper 1.21.11 проверить RCON + profile barrier + filesystem snapshot + remote upload.
5. Провести месячный/ручной restore drill с сетевой изоляцией и подтвердить загрузку Core/WorldGen/Structures.
6. Подтвердить мониторинг и webhook alert на контролируемом тестовом событии.

До этих шагов операции готовы как кодовая основа, но не как подтверждённая production-система.
