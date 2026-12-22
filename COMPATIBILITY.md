# Матрица совместимости THERIAN

## Зафиксированная платформа

| Компонент | Целевое значение | Статус |
|---|---|---|
| Minecraft Java Edition | 1.21.11 | Зафиксировано |
| Серверное ядро | Paper 1.21.11 | Зафиксировано |
| Java Runtime | 21 | Зафиксировано для плагина |
| Клиент | Обычный Java-клиент | Зафиксировано |
| Обязательный клиентский модлоадер | Нет | Зафиксировано |

## Правила добавления зависимостей
До включения библиотеки или плагина фиксировать точное имя и версию, официальный источник и лицензию, поддержку Paper 1.21.11 и Java 21, необходимость и альтернативы, транзитивные зависимости, влияние на обычного клиента, известные конфликты, обновление/удаление и runtime-проверку.

Не помечать зависимость совместимой только потому, что она компилируется или заявляет Bukkit-поддержку. Нужна проверка на целевой версии.

## Проверенные зависимости

| Зависимость | Версия | Назначение | Paper 1.21.11 | Runtime-тест | Решение |
|---|---|---|---|---|---|
| Paper API | 1.21.11-R0.1-SNAPSHOT | Compile-only API THERIAN Core, WorldGen и Structures | Используется в сборке | Исторические smoke tests: Core run 50869235072, WorldGen run 51010122016; текущая объединённая ветка ещё не проверена | Базовая зависимость; snapshot остаётся изменяемым |
| WorldEdit Bukkit | 7.3.19 | Загрузка и контролируемая вставка Sponge .schem через публичный API | В релизе заявлена поддержка 1.21.11 | Сборка THERIANStructures включена в CI; runtime paste test ещё не выполнен | Необязателен для базового сервера; обязателен при включении THERIANStructures; GPL-3.0; клиенту не нужен |

## Запрещённые предположения
Не использовать API другой версии без проверки; не считать NMS стабильным публичным API; не предполагать, что resource pack добавляет исполняемую логику; не считать Bukkit-совместимость гарантией Paper 1.21.11; не включать зависимость без подтверждённой лицензии и источника.

## Источники совместимости WorldEdit

- WorldEdit Bukkit 7.3.19: поддержка Minecraft 1.21.4–1.21.11: https://modrinth.com/plugin/worldedit/version/7.3.19
- WorldEdit 7.4.6 исключён: Gradle CI подтвердил, что его bytecode требует Java 25, несовместимую с целевым Java 21.
- Публичный API и Maven repository EngineHub: https://worldedit.enginehub.org/en/latest/api/
- Публичный пример загрузки Sponge schematic и вставки через ClipboardHolder / EditSession: https://worldedit.enginehub.org/en/latest/api/examples/clipboard/

Перед production-развёртыванием требуется runtime-проверка на чистом Paper 1.21.11, включая импорт всех 15 схем и проверку block states.


## API, используемые THERIAN Core

| API | Версия / источник | Назначение | Решение |
|---|---|---|---|
| Adventure | Нативная поддержка Paper: https://docs.papermc.io/adventure/platform/native/ | Компоненты сообщений и форматирование | Использовать через Paper API; отдельную платформенную прослойку не добавлять |
| MiniMessage | Paper component API: https://docs.papermc.io/paper/dev/component-api/introduction/ | Форматирование игровых сообщений | Подключать только при появлении реальных шаблонов; не добавлять лишнюю зависимость |
| LuckPerms API | 5.5, MIT: https://github.com/LuckPerms/LuckPerms/blob/master/LICENSE.txt | Необязательная интеграция с внешними группами и разрешениями | Не делать обязательной зависимостью THERIAN Core; API пока не добавлять в classpath |

### Практические выводы для Core

- Команды и сообщения THERIAN опираются на Paper API и Adventure; legacy chat API и Bukkit-адаптеры не добавлять.
- Проверка прав остаётся через permission nodes Paper. Внешний permission manager может управлять этими узлами, но не должен быть обязательным для запуска THERIAN.
- LuckPerms API не включается в compile/runtime classpath до появления конкретной функции, которая требует интеграции.
- Любая необязательная интеграция должна проверяться при отсутствии внешнего плагина и на Paper 1.21.11.

### Текущий статус runtime-проверок

Исторический Core smoke test прошёл на Paper 1.21.11 в run `50869235072` (commit `e48e5d38`); отдельный Core build + smoke test также прошёл в run `51015812785` (commit `fe2ead95`). Историческая WorldGen runtime acceptance прошла в run `51010122016` (commit `ffdc7a7b`). Эти результаты подтверждают соответствующие базовые состояния, но не последующие изменения Core skills, WorldGen pin/path и объединённую staging-ветку.

Полная воспроизводимость зависимостей пока не достигнута: Paper API разрешается через mutable `1.21.11-R0.1-SNAPSHOT`; Gradle dependency lockfiles и verification metadata ещё не созданы. См. [BUILD_REPRODUCIBILITY.md](BUILD_REPRODUCIBILITY.md).
