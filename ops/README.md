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

Если ZIP уже опубликован и проверен, но удалить временную hard-link не удалось, утилита явно сообщает, что резервная копия создана, и указывает оставшийся временный файл. Проверьте конечный архив через `verify` и удалите временный файл вручную после проверки.

Во время резервного копирования не изменяйте исходное дерево файлов и каталогов другими процессами. Каждый файл открывается отдельным дескриптором без следования конечной symlink, его содержимое один раз записывается в ZIP и одновременно хешируется; изменение размера, inode или временных меток во время чтения приводит к отмене backup. Это обнаруживает изменение обычного файла, но не заменяет snapshot файловой системы и не защищает от произвольной подмены родительских каталогов.

В архив включаются файлы сервера, включая миры, плагины, конфигурации и пользовательские данные. По умолчанию исключаются только каталоги верхнего уровня с именами `.git`, `cache`, `logs`, `crash-reports` и `backups`. Вложенные каталоги с такими именами сохраняются: например, `plugins/cache` может содержать постоянные данные плагина. Список исключений можно расширить через `--exclude`; проверьте его перед первым использованием.

Восстановление:
- сначала проверяет структуру архива, ZIP CRC и SHA-256 каждого файла;
- сверяет размер каждого ZIP-member с manifest до распаковки, ограничивает поток ожидаемым размером и отклоняет непустые directory entries;
- проверка и извлечение выполняются через один открытый файловый дескриптор, чтобы замена ZIP по тому же пути после проверки не подменила восстанавливаемые данные;
- при создании backup каждый исходный файл открывается без следования конечной символической ссылке, читается один раз в ZIP с одновременным расчётом SHA-256; изменения файла во время чтения приводят к отказу; большие файлы сохраняют поддержку ZIP64;
- JSON manifest ограничен 64 МиБ, отклоняет повторяющиеся ключи и чрезмерную вложенность; ошибки повреждённого ZIP/manifest возвращаются как контролируемые сообщения утилиты; manifest entry обязан быть обычным ZIP-файлом, а временные метки поддерживают signed 64-bit наносекунды, включая даты до 1970 года;
- Новые manifest записывают `created_utc` с суффиксом `Z`; для совместимости принимаются и старые UTC-метки `+00:00` из ранее созданных архивов schema v1/v2. Другие часовые смещения отклоняются;
- сохраняет возможность восстановления старых архивов manifest schema v1; для них восстанавливаются файлы и необходимые родительские каталоги, но метаданные, отсутствовавшие в старом формате, восстановить нельзя;
- отклоняет legacy-архивы, в которых путь файла одновременно требуется как родительский каталог другого файла;
- сохраняет пустые каталоги, обычные права доступа POSIX (rwx, без setuid/setgid/sticky) и временные метки файлов и каталогов (в manifest);
- извлекает файлы во временный staging-каталог рядом с назначением;
- при ошибке восстановления пытается очистить staging; сбой возврата прав через `chmod` не маскирует первоначальную ошибку, а удаление остаётся best-effort;
- отказывается перезаписывать существующее назначение;
- отклоняет архивы с путями и компонентами каталогов, конфликтующими без учёта регистра или Unicode NFC-нормализации;
- отклоняет имена, запрещённые Windows: управляющие символы, `< > : " | ? *`, зарезервированные имена устройств и варианты `COM`/`LPT` с надстрочными цифрами;
- переименовывает staging в итоговый каталог только после успешной проверки.

Каталог-родитель назначения должен находиться под контролем оператора и не изменяться параллельно посторонними процессами. Проверка отсутствия назначения и публикация каталога не образуют переносимую атомарную операцию no-replace на всех поддерживаемых ОС. Не запускайте два восстановления в один путь и не используйте общий каталог, доступный недоверенным пользователям. То же требование доверенной, контролируемой директории относится к ротации архивов: не изменяйте и не заменяйте ZIP-файлы параллельно с `prune --apply`.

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

В backup-набор входит сквозной acceptance fixture: он создаёт тестовую структуру Paper-сервера с данными мира, playerdata, профилем плагина, конфигурациями и пустыми каталогами, выполняет backup → verify → restore и сравнивает SHA-256 восстановленных файлов. Fixture не запускает Paper и не заменяет реальный restore drill.

## Что пока не реализовано

- автоматический backup работающего сервера;
- расписание резервных копий;
- автоматическая ротация по расписанию и удалённое хранилище;
- автоматическое управление процессом Paper;
- сбор live TPS/MSPT и интеграция с панелью мониторинга.

Эти функции нельзя корректно выбрать без сведений о целевой ОС, хостинге, способе запуска Paper и разрешённом механизме RCON/консоли.

## Диагностика хоста

Скрипт собирает короткий JSON-отчёт об ОС, архитектуре, версии Python, доступности Java, свободном месте и правах доступа к каталогу сервера. Дополнительно он перечисляет имена и размеры JAR-файлов из `plugins/`, не открывая их содержимое.

Без явного `--probe-host`/`--probe-port` сборщик не опрашивает сетевые интерфейсы и не определяет адреса хоста. Он не читает переменные окружения, конфиги плагинов, пароли, имена пользователей, логи или содержимое миров. Путь сервера также не записывается в отчёт. Если оператор включил TCP probe, указанные им host и port попадут в JSON. Имена JAR-файлов могут раскрывать используемые плагины — проверьте отчёт перед отправкой.

```bash
python ops/diagnostics/therian_diagnostics.py
python ops/diagnostics/therian_diagnostics.py --server-dir /srv/therian
python ops/diagnostics/therian_diagnostics.py --server-dir /srv/therian --output therian-diagnostics.json
```

Существующий файл отчёта не перезаписывается. Перед отправкой отчёта всё равно проверьте его содержимое.

Порядок изолированной подготовки тестового экземпляра: [STAGING_RUNBOOK.md](STAGING_RUNBOOK.md).  
Порядок полной проверки восстановления на отдельном Paper 1.21.11: [RESTORE_DRILL.md](RESTORE_DRILL.md).  
Процедура измерения производительности и шаблон базовой линии: [PERFORMANCE_BASELINE.md](PERFORMANCE_BASELINE.md).  
Шаблон отчёта об инциденте: [INCIDENT_REPORT_TEMPLATE.md](INCIDENT_REPORT_TEMPLATE.md).

**Ограничение:** символические ссылки намеренно запрещены. На Windows POSIX-права не применяются, поскольку модель ACL отличается; защищайте каталог архивов средствами NTFS ACL. Это не образ диска и не сохраняет ACL, владельцев, alternate data streams или hard links.

## Изолированное тестовое окружение

Для staging используйте отдельный каталог, Paper jar, миры, настройки, `plugins/`, plugin data, порты и логи. Не запускайте две копии Paper из одного рабочего каталога и не подключайте тестовый экземпляр к production-БД, Redis, очередям, webhook или API.

1. Проверить Java 21 и зафиксировать точный Paper 1.21.11 build и SHA-256 server jar.
2. Развернуть staging в отдельном каталоге; не подменять production jar.
3. Для локальной проверки привязать `server-ip=127.0.0.1`, назначить отдельный порт (например, 25566), оставить `online-mode=true`, отключить RCON, если он не нужен.
4. Для удалённого тестирования использовать VPN/контролируемую сеть и firewall allowlist; не открывать staging публично и не отключать аутентификацию.
5. Использовать отдельные тестовые БД/Redis и отдельные credentials с минимальными правами. Отключить платежи, рассылки, webhook и другие реальные side effects.
6. Не копировать production-секреты или реальные данные игроков без отдельного разрешения и обезличивания.
7. Перед обновлением сделать offline backup staging и проверить его. После обновления проверить запуск, вход тестового игрока, загрузку миров, профиль, сохранение и перезапуск.
8. Если проверка не пройдена, остановить staging и восстановить backup в новый каталог. Не переносить обновление в production до отдельного решения.

Staging считается готовым только после реального запуска на Java 21/Paper 1.21.11 и проверки, что он не использует production-миры и внешние сервисы.

### Проверка TCP-порта

Можно выполнить одну попытку подключения к буквальному IPv4- или IPv6-адресу и порту, указанным оператором. DNS-имена намеренно не принимаются: разрешение имени может занять больше заданного сетевого timeout и не должно блокировать диагностический сборщик:

```bash
python ops/diagnostics/therian_diagnostics.py --probe-host 127.0.0.1 --probe-port 25565
python ops/diagnostics/therian_diagnostics.py --probe-host 127.0.0.1 --probe-port 25565 --output therian-diagnostics.json
```

Результат: `reachable`, `timeout` или `unreachable`. Проверка не сканирует диапазоны, не отправляет Minecraft-пакеты и не использует RCON. Она подтверждает только установление TCP-соединения. Это не проверка Minecraft status, входа игрока, готовности мира, TPS/MSPT или здоровья Paper. Указывайте только адрес, который вы контролируете или имеете право проверять. Указанные host и port попадут в JSON-отчёт.


## Автоматический мониторинг Paper

В `ops/monitor/therian_monitor.py` добавлен one-shot monitor:
- TPS и MSPT читаются через локальный RCON;
- RSS процесса Paper читается через PID file;
- новые ERROR/SEVERE/FATAL/Exception строки считаются инкрементально, содержимое логов не отправляется;
- при превышении порогов отправляется webhook alert;
- отчёт JSON выводится в stdout.

Скрипт рассчитан на Paper, где доступны команды `tps` и `mspt`. RCON должен слушать только localhost или защищённый приватный интерфейс. Пароль и webhook URL задаются только через переменные окружения `THERIAN_RCON_PASSWORD` и `THERIAN_ALERT_WEBHOOK`; не храните их в Git.

Linux systemd:
1. Установите скрипт в `/opt/therian/ops/monitor/`.
2. Создайте PID file Paper в `/run/therian/paper.pid`.
3. Создайте `/etc/therian/monitor.env` с двумя переменными; установите владельца root и права `0600`.
4. Установите service/timer из `ops/monitor/systemd/`.
5. Выполните `systemctl enable --now therian-monitor.timer` и проверьте `systemctl list-timers therian-monitor.timer`.

Пороговые значения по умолчанию: TPS ниже 18, MSPT выше 50, RSS выше 8192 MiB. Параметры можно переопределить аргументами. При первом запуске текущий лог используется как baseline, чтобы не отправлять старые ошибки повторно.

**Ограничение:** это мониторинг на основе RCON и log tail, а не метрики Prometheus. Он не проверяет здоровье БД/Redis и не заменяет отдельную проверку доступности сервера из внешней сети. RCON-ответы и формат команд должны быть подтверждены на целевом Paper build до включения в production.


## Live backup работающего Paper

Добавлен `ops/backup/therian_live_backup.py`. Он не копирует изменяющийся каталог сервера напрямую. Последовательность:

1. RCON `save-off` и `save-all flush`.
2. `/therian backup begin`: Core ставит барьер на новые операции профиля, ждёт сериализованную очередь и сохраняет все cached profiles.
3. Скрипт ждёт `BACKUP_BARRIER_READY`.
4. Snapshot provider создаёт неизменяемый filesystem snapshot и отдельной verify-командой подтверждает read-only статус (Btrfs пример проверяет `ro=true`).
5. Барьер профилей снимается, Paper autosave включается.
6. Offline backup utility архивирует snapshot, проверяет ZIP/manifest/SHA-256.
7. `rclone copyto` отправляет архив в удалённое хранилище.
8. Проверенные локальные и удалённые архивы ротируются по retention count.
9. Snapshot удаляется.

Пример конфигурации: [live-backup.example.json](backup/live-backup.example.json). В нём используется Btrfs read-only subvolume snapshot и remote `rclone` destination. Для S3-compatible storage настройте отдельный rclone remote и, желательно, rclone crypt remote. Credentials остаются в `rclone.conf`/environment вне Git.

Подготовка Linux:
- серверный каталог должен быть Btrfs subvolume для приведённого примера; для ZFS/LVM нужен свой snapshot adapter;
- Paper RCON включить только на localhost, задать сильный пароль и не открывать порт наружу;
- собрать Core с backup barrier и установить этот JAR в тестовый сервер;
- проверить `/therian backup begin`, `status`, `end` вручную;
- положить JSON config в `/etc/therian/live-backup.json`, RCON password — в `/etc/therian/backup.env` с правами `0600`;
- настроить rclone remote и `RCLONE_CONFIG=/etc/therian/rclone.conf`;
- установить systemd service/timer из `ops/backup/systemd/`.

Запуск вручную:

```bash
python ops/backup/therian_live_backup.py --config /etc/therian/live-backup.json
```

**Ограничение:** Btrfs — только пример snapshot backend. Скрипт не объявляется production-ready, пока он не выполнен на целевом хосте, удалённая копия не проверена скачиванием и реальный restore drill не прошёл. Если filesystem не Btrfs, не используйте примерные команды без адаптера. Ошибка освобождения барьера/возврата autosave приводит к аварийному завершению backup; проверьте Paper log и статус сервера.

## Настоящий Paper restore drill

`ops/backup/therian_restore_drill.py` выбирает последнюю проверенную ZIP-копию, восстанавливает её в новый staging-каталог, переписывает только staging `server.properties` (loopback, отдельный порт, online-mode=true, RCON off), запускает Paper jar и ждёт startup marker `Done (`. Можно потребовать загрузку конкретных плагинов через повторяющийся `--require-plugin`.

Пример ручного запуска:

```bash
python ops/backup/therian_restore_drill.py \
  --backup-dir /srv/therian-backups \
  --destination-root /srv/therian-restore-tests \
  --paper-jar /opt/paper/paper-1.21.11.jar \
  --report-dir /var/log/therian-restore-drill \
  --network-isolated \
  --require-plugin THERIAN
```

Флаг `--network-isolated` обязателен: восстановленные plugin configs могут содержать production endpoints/secrets. До запуска staging настройте firewall так, чтобы копия не могла обращаться к production DB, Redis, платежам, webhook и внешним API. Скрипт сам по себе не создаёт network namespace/firewall и не может доказать изоляцию. EULA автоматически не принимается: в архиве уже должен быть `eula=true`.

Для периодической проверки установите `therian-restore-drill.service` и `therian-restore-drill.timer`. Timer запускается раз в месяц. Для реальной приёмки используйте тот же Paper 1.21.11 build, что и production, и перечислите обязательные плагины через `--require-plugin`.

## Текущий статус автоматизации

Реализованы кодовые компоненты и шаблоны расписания. Не выполнены в этой среде: подключение к реальному RCON, создание snapshot на целевой файловой системе, загрузка в реальное remote-хранилище и запуск Paper restore drill на выделенном staging. До выполнения этих операций не отмечайте live backup/restore как принятые.
