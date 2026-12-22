# Статус эксплуатационного направления THERIAN

**Дата:** 2026-12-22  
**Ветка:** `ops/server-operations-foundation`  
**PR:** [#28 — server operations and offline backup foundation](https://github.com/SupTenno/THERIAN/pull/28)  
**Базовая ветка:** `server/paper-rpg-1.21.11`

## Текущий результат

- [x] Подготовлено отдельное техническое задание и границы изменений.
- [x] Реализованы offline backup, manifest schema v2, потоковые verify/restore, SHA-256 и ZIP CRC.
- [x] Реализовано восстановление в новый staging-каталог с отказом от перезаписи существующего назначения.
- [x] Добавлены проверки путей, symlink, специальных файлов, Windows-имён, case/Unicode collisions, malformed ZIP/manifest и несоответствия размера.
- [x] POSIX metadata сохраняет только rwx-биты; setuid/setgid/sticky не попадают в manifest и не применяются при restore. Добавлены тесты отклонения и очистки special bits.
- [x] Windows path validation additionally rejects control characters, `< > : " | ? *`, CONIN$/CONOUT$ and COM/LPT aliases with superscript digits; dedicated regression cases added.
- [x] Добавлена совместимость с legacy manifest schema v1.
- [x] Добавлены сохранение пустых каталогов, POSIX mode и mtime_ns.
- [x] Добавлена ротация проверенных архивов: dry-run по умолчанию, явный `--apply`, минимум одна копия.
- [x] Добавлена предварительная проверка свободного места перед restore staging (best-effort, не гарантия при параллельном заполнении диска).
- [x] Default exclusions применяются только к корневым временным каталогам; вложенные plugin cache сохраняются.
- [x] Добавлен безопасный диагностический сборщик без чтения конфигов, секретов, логов и содержимого миров.
- [x] Добавлена одиночная TCP-проверка явно указанного host/port; она подтверждает только TCP-соединение.
- [x] Подготовлены staging runbook, restore drill, performance baseline и incident report template.
- [x] Добавлен отдельный workflow Linux/Windows для backup и diagnostics tests.
- [x] Добавлен сквозной acceptance fixture `test_restore_acceptance.py`: создаёт представительную структуру мира/игрока/плагинов/конфигурации, выполняет backup → verify → restore и сравнивает SHA-256 каждого ожидаемого файла; отдельно проверяет пустые каталоги и исключение корневых логов.
- [ ] Unit и acceptance tests фактически не подтверждены запуском. Последний run `51075574819` завершился failure на Ubuntu и Windows без доступных steps/logs (`steps: null`, `404 BlobNotFound`). Повторные запуски предыдущих runs также не дали проверяемых шагов. Это не доказывает ни успех, ни провал тестового кода.
- [ ] Не выполнен реальный runtime restore drill на отдельном Paper 1.21.11 / Java 21.
- [ ] Не выполнены реальные измерения производительности и проверка на целевых Windows/Linux хостах.

## Границы и ограничения

- Только offline backup после остановки Paper; `--server-stopped` — подтверждение оператора, а не обнаружение процесса.
- Нет live snapshot, расписания и удалённого хранилища.
- Архив может содержать конфигурационные секреты; его нельзя коммитить или публиковать.
- Диагностика не доказывает здоровье Paper, Minecraft status ping или корректность плагинов.
- Acceptance fixture проверяет целостность и сохранность файловой структуры на синтетических данных. Он не запускает Paper, не проверяет загрузку чанков и не заменяет runtime restore drill.

## Следующий этап

Получить достоверный запуск тестов на доступном окружении, затем выполнить restore drill на отдельном Paper 1.21.11. До этого не включать расписание и live snapshot, не переводить PR в Ready for review и не объединять его.
