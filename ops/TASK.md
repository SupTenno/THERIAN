# Техническое задание: эксплуатационная основа THERIAN

**Интеграционная ветка:** `integration/repository-stabilization`  
**Исходная operations-основа:** `ops/server-operations-foundation`  
**Целевая платформа:** Minecraft Java 1.21.11, Paper 1.21.11, Java 21.

## Цель

Создать воспроизводимый operations слой: backup работающего Paper, проверка целостности, удалённое хранение, автоматическая ротация, реальное восстановление на изолированном staging, мониторинг TPS/MSPT/RSS/plugin errors и уведомления.

## Границы

- Operations отвечает за backup, restore, scheduling, remote copy, monitoring и alert delivery.
- THERIAN Core предоставляет узкий profile backup barrier; он не передаёт Bukkit/Paper объекты в storage worker.
- WorldGen/Structures не должны содержать собственные backup-механизмы.
- Секреты хранятся только в переменных окружения и защищённых конфигурациях хоста.
- Не запускать команды против production до проверки на staging.
- Не объявлять snapshot безопасным, пока выбранный filesystem provider не проверен на целевой ОС.

## OPS-1. Offline backup

- [x] Создание архива остановленного сервера.
- [x] Manifest, SHA-256, ZIP verification и restore через staging.
- [x] Защита от traversal, symlink/special files и повреждённых архивов.
- [x] Ротация проверенных локальных архивов, dry-run по умолчанию.

## OPS-2. Live Paper backup

- [x] RCON helper и последовательность `save-off` / `save-all flush`.
- [x] Core profile barrier: сериализованный flush cache и запрет новых profile operations на время snapshot.
- [x] Команды `/therian backup begin|status|end`.
- [x] Orchestrator для snapshot command без shell interpolation.
- [x] ZIP verification после архивирования snapshot.
- [x] Remote upload через rclone.
- [x] Локальная и удалённая ротация по retention count.
- [x] Пример Btrfs snapshot provider.
- [x] Ежедневный systemd timer.
- [ ] Выбрать и проверить snapshot provider на целевом сервере.
- [ ] Проверить фактический RCON response на Paper 1.21.11.
- [ ] Выполнить backup на работающем тестовом сервере и доказать, что после snapshot Paper возобновил autosave.
- [ ] Проверить загрузку, скачивание и повторную SHA-256 проверку remote archive.

## OPS-3. Restore acceptance

- [x] Скрипт restore drill восстанавливает последний проверенный архив в новый каталог.
- [x] Staging server.properties принудительно использует loopback, отдельный порт и отключённый RCON.
- [x] EULA не принимается автоматически.
- [x] Требуется явное подтверждение network isolation.
- [x] Startup marker Paper и обязательные plugin enable markers проверяются.
- [x] Ежемесячный systemd timer.
- [ ] Выполнить drill на отдельном Paper 1.21.11 / Java 21 staging.
- [ ] Проверить миры, профили, плагины и повторное сохранение после перезапуска.
- [ ] Сохранить отчёт с версиями, временем восстановления и списком плагинов.

## OPS-4. Monitoring and alerts

- [x] TPS через Paper RCON.
- [x] MSPT через Paper RCON.
- [x] RSS процесса по PID file.
- [x] Инкрементальный поиск новых ERROR/SEVERE/FATAL/Exception строк.
- [x] Пороговые alerts через webhook.
- [x] systemd timer с минутным интервалом.
- [x] systemd OnFailure webhook notifier.
- [ ] Проверить команды `tps` и `mspt` на конкретной сборке Paper 1.21.11.
- [ ] Проверить PID/log paths на целевом сервере.
- [ ] Выполнить тестовое превышение порога и доказать доставку уведомления.
- [ ] Добавить внешнюю проверку доступности сервера и health status плагинов.
- [ ] Получить базовую линию CPU/heap/GC на целевом хосте.

## OPS-5. CI and portability

- [x] Добавить unit tests для новых Python components.
- [x] Подключить их к operations и integration workflows.
- [ ] Получить фактическое выполнение GitHub Actions на Linux.
- [ ] Получить фактическое выполнение на Windows.
- [ ] Подготовить Windows Task Scheduler templates после выбора ОС сервера.
- [ ] Проверить end-to-end сценарий на целевом хосте.

## Общие критерии готовности

- Все тесты реально выполнены; есть логи и SHA коммита.
- Live backup создан во время работающего Paper без повреждения world/profile data.
- Remote archive скачан обратно и проходит SHA-256 verification.
- Restore drill запускает реальный Paper 1.21.11 и требуемые плагины в изолированной сети.
- Monitor получает достоверные TPS/MSPT/RSS и отправляет тестовый alert.
- Не используются production secrets в GitHub Actions artifacts/logs.
