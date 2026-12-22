# THERIAN — технические контракты интеграции

**Статус:** рабочий контракт для согласования; не заменяет код и не объявляет все PR принятыми.  
**Срез исходников:** 22.12.2026.  
**Связанный аудит:** TECHNICAL_AUDIT_2026-12-22.md.

## 1. Правила контрактов

1. У каждого формата есть один владелец и один канонический producer.
2. Потребители не переопределяют семантику входных полей локально.
3. Несовместимое изменение формата получает новую версию; старый формат не меняется на месте.
4. Все идентификаторы сущностей стабильны и namespaced.
5. Отсутствующие/неизвестные значения не считаются безопасными значениями по умолчанию.
6. Асинхронные операции возвращают immutable DTO; Bukkit/Paper объекты не передаются в storage/domain worker.
7. Кодовая интеграция не принимается только по факту mergeable=true или компиляции: нужны unit, integration, Paper runtime и соответствующая визуальная/игровая проверка.

## 2. THERIAN Core

### 2.1. Владение

Core владеет:
- жизненным циклом плагина и командами верхнего уровня;
- профилем игрока и его схемой хранения;
- общими сервисами доступа к профилю;
- будущими общими реестрами ID и конфигурацией.

Текущие основные типы:
- PlayerProfile — immutable record;
- ProfileRepository — контракт persistence;
- ProfileStorage — файловая реализация;
- ProfileService — последовательная асинхронная обработка профилей;
- ProfileState — NOT_LOADED / LOADING / READY / FAILED.

### 2.2. Контракт профиля

Ключ профиля — UUID игрока. Имя игрока является изменяемым отображаемым атрибутом, не ключом хранения.

На ветке PR #6 присутствуют:
- level, experience;
- strength, vitality, agility, intelligence.

В интеграционной ветке PR #11 добавлены:
- learnedSkills: множество namespaced skill IDs;
- weaponMastery: карта namespaced weapon-family IDs к целочисленному значению 0..100.

Формат хранения:
- файлы по UUID в каталоге профилей;
- schema v1 — базовые поля профиля;
- schema v2 — дополнительно skills и weapon_mastery;
- чтение schema v1 и миграция в памяти; следующая успешная запись сохраняет schema v2;
- неподдерживаемая будущая схема не должна перезаписываться;
- повреждённый primary может восстанавливаться из проверенного backup.

### 2.3. Потоки и операции

- Все чтение/запись профилей и операции с cache выполняются через один сериализованный storage executor ProfileService.
- ProfileService не принимает Player, Inventory, World или другие Bukkit/Paper объекты.
- Bukkit/Paper callbacks, сообщения, GUI и инвентарь выполняются в основном серверном потоке.
- Асинхронный callback обязан повторно проверить, что игрок онлайн и относится к исходной сессии, до изменения игрового состояния.
- Игровые системы должны ожидать READY/snapshot, а не читать профиль из отдельной копии.
- Операции обучения/списания предмета должны иметь определённый порядок: резервирование предмета → запись изменения профиля → подтверждение; при ошибке требуется безопасный возврат/компенсация. Текущая реализация — прототип и требует crash-safe проверки.

### 2.4. Навыки и UI

Skill domain принадлежит Core, не отдельному плагину:
- SkillDefinition имеет стабильный namespaced ID;
- SkillRegistry — единственный источник определения навыка;
- SkillLearningRules — проверка требований и prerequisites;
- источники обучения (наставник, свиток, иные механики) не должны самостоятельно менять сериализованный профиль;
- SkillCombatService получает профиль через ProfileService и повторно проверяет learnedSkills перед эффектом.

Реестр навыков сейчас зашит в Java. Перед большим контентным наполнением его следует перевести на versioned data files с валидацией ID, prerequisites, источника, требований и эффекта.

UI — presentation layer поверх Core:
- GUI не владеет копией профиля;
- экран строится по snapshot;
- действия меню должны повторно валидировать состояние и условия на сервере;
- блокировка кликов/drag не заменяет серверную проверку прав и стоимости;
- общий MenuService/MenuRouter ещё не реализован; PR #15 — только экран персонажа.

## 3. WorldGen — природные данные и Paper runtime

### 3.1. Владение

WorldGen Core владеет:
- исходными слоями NPZ и их семантикой;
- генераторами природных слоёв;
- экспортёром tools/worldgen/export_terrain_bundle.py;
- бинарным runtime bundle;
- Paper WorldGenData, ChunkGenerator и BiomeProvider.

Settlement planner не должен генерировать альтернативную карту высот, биомы, гидрологию или второй terrain bundle.

### 3.2. NPZ и координаты

Текущая договорённость:
- двумерные массивы индексируются как [z, x];
- столбец растра увеличивает local X;
- строка растра увеличивает local Z;
- world_x = origin_x + local_x;
- world_z = origin_z + local_z;
- прямоугольные окна используют min_x, min_z, max_x_exclusive, max_z_exclusive;
- bounds за пределами растра отклоняются, а не молча обрезаются.

Для settlement adapter разрешено читать NPZ/строить bounded TerrainCell window через Core exporter/build_cells. Нельзя повторно интерпретировать сырые массивы собственным набором формул.

### 3.3. Бинарный terrain bundle THERIAN1 v1

Подтверждённая раскладка экспортёра и Java reader:

**Заголовок, big-endian:**
1. 8 байт ASCII signature THERIAN1;
2. width: uint32;
3. height: uint32;
4. sea_level_y: int32;
5. min_y: int32;
6. max_y: int32;
7. origin_x: int32;
8. origin_z: int32;
9. spawn_local_x: int32;
10. spawn_local_z: int32.

Размер заголовка — 44 байта.

**Запись ячейки, 8 байт:**
1. ground: int16;
2. water: int16;
3. biome_code: uint8;
4. flags: uint8;
5. tree_species: uint8;
6. reserved: uint8.

Порядок ячеек — построчно по Z, внутри строки по X. ground и water хранят высоту относительно sea_level_y; абсолютная высота Minecraft вычисляется как sea_level_y + relative_height. Отсутствие водной поверхности кодируется NO_WATER = -32768.

Flags:
- 1 — LAND;
- 2 — WATER;
- 4 — RIVER;
- 8 — LAKE;
- 16 — TREE.

Biome code в текущем runtime mapping — 0..8. Tree species — 0..3, где 0 означает отсутствие вида/кандидата. Конкретное соответствие biome code реальному Paper Biome должно оставаться в одном проверяемом mapping, а не дублироваться в Settlement и Structures.

Reader обязан отклонять неизвестные bits, некорректные сочетания land/water/river/lake/tree, невалидные высоты, границы spawn, неправильные размеры и trailing bytes. Exporter и reader должны иметь совместные тестовые fixtures.

**Правило версионирования:** не менять семантику или раскладку THERIAN1 v1 на месте. Любое несовместимое изменение получает новую сигнатуру/версию, обновление exporter и reader, migration note и тесты обеих сторон.

### 3.4. Важные ограничения v1

- В bundle v1 нет самостоятельного гидрологического flood-risk поля.
- Неизвестный flood risk нельзя сериализовать как false/safe.
- Settlement PR #14 добавляет эвристический screening по высоте/воде/депрессиям; он не является полной гидрологической симуляцией.
- Bundle не является Minecraft save. Он задаёт вход для Paper ChunkGenerator.
- JSON manifest и SHA-256 полезны для проверки артефакта, но runtime reader должен иметь согласованный способ проверить manifest/hash, если целостность требуется на стороне сервера.

## 4. Settlements

### 4.1. Вход

Settlement planner принимает:
- canonical natural layers от WorldGen Core;
- координатный контракт Core;
- заданный site bounds/radius;
- archetype и footprint metadata;
- ограничения по воде, уклону, buildability и маршрутам.

Adapter строит bounded window TerrainCell. Неполные окна и выход за границы карты должны отклоняться, а не clipping-оваться без явного решения.

### 4.2. Выход

Текущий выход — settlement plan JSON с размещением зданий, маршрутами и QA. Это план, не изменение Minecraft мира.

Выход должен содержать:
- schema_version;
- стабильные settlement/site/building/route IDs;
- координатную систему и origin;
- footprint, rotation и elevation;
- ссылки на archetype/building IDs;
- QA findings и явно неизвестные параметры;
- bridge markers отдельно от готовых мостовых схем.

### 4.3. Запреты и ограничения

- Planner не меняет Paper ChunkGenerator.
- Planner не создаёт новый terrain bundle.
- Planner не должен считать неизвестный flood risk безопасным.
- A* не должен проходить через непроходимые клетки, footprints и выходить за site radius.
- Мостовой маршрут не является готовой конструкцией: нужны deck elevation, опоры, входы/выходы и схемы.
- Средняя высота footprint не заменяет расчёт фундамента, террасирования и земляных работ.
- Не выдавать планировщик за генератор готового города.

### 4.4. Дублирующиеся обязанности

В репозитории есть tools/worldgen/structures/plan_settlement.py и tools/worldgen/settlements/planner.py. Они принадлежат разным этапам и используют разные входы/цели, но область ответственности пересекается. До общей интеграции необходимо явно определить:
- structures planner — генерация/проверка размещения каталоговых зданий или полный settlement layout;
- settlements planner — выбор площадки, функциональная планировка и маршрутизация;
- кто является каноническим producer итогового settlement plan;
- какие общие archetypes/footprints/building IDs используются обеими системами.

Не поддерживать два конкурирующих канонических settlement planner.

## 5. Structures и WorldEdit

Structures владеет:
- каталогом зданий и metadata;
- генерацией/валидацией .schem;
- контролируемой вставкой утверждённых схем.

Текущий Paper plugin THERIANStructures использует публичный WorldEdit API. В Gradle WorldEdit 7.3.19 объявлен compileOnly; plugin.yml указывает hard dependency WorldEdit. Это означает, что плагин Structures не включится без установленного WorldEdit.

На интеграционной ветке есть проверки canonical path, лимит файла 32 MiB и лимит объёма 40 000 блоков. Перед общей эксплуатацией нужны:
- проверка схем на допустимые размеры/материалы и ожидаемый origin;
- подтверждение совместимости WorldEdit 7.3.19 на Paper 1.21.11 / Java 21;
- проверка вставки на копии мира;
- измерение tick impact и ограничение крупных вставок;
- журналирование, dry-run и возможность отмены/восстановления.

План поселения JSON пока не преобразуется в placement jobs для Structures. Для этого нужен отдельный versioned adapter, который валидирует ID, координаты, ориентацию, высоту и доступность schematic до вызова WorldEdit.

## 6. Общие Gradle/CI контракты

Текущие сборки независимы:
- Core: gradle --no-daemon -p plugins/therian-core clean test build
- WorldGen: gradle --no-daemon -p plugins/therian-worldgen clean test build
- Structures: gradle --no-daemon -p plugins/therian-structures clean test build

Целевая среда:
- Java 21;
- Gradle 8.14.3 в CI;
- Paper API 1.21.11-R0.1-SNAPSHOT;
- JUnit Jupiter 5.11.4.

Пока нет корневого Gradle multi-project build и wrapper. Не добавлять искусственную межмодульную compile dependency только ради общей сборки. Сначала определить реальные API границы и plugin load/depend relationships.

Обязательные проверки:
1. каждый Gradle project clean test build;
2. Python compileall и unit tests WorldGen/Structures/Settlements;
3. единый CI на одном commit;
4. Paper 1.21.11 runtime с фактическим набором плагинов;
5. WorldEdit runtime и paste smoke;
6. проверка данных профиля и миграции schema;
7. отдельная визуальная/игровая приёмка.

## 7. Межмодульные зависимости

Текущая наблюдаемая схема:
- Core не требует WorldGen.
- WorldGen читает terrain.bundle и не требует Structures.
- Structures требует WorldEdit.
- Settlements offline-пакет потребляет natural layers Core и выдаёт JSON.
- Связь Settlement plan → Structures placement пока не завершена.
- Между Core и другими плагинами не зафиксирован общий Java API-модуль; не создавать зависимости на внутренние классы без отдельного публичного контракта.

Если будущий модуль вызывает другой плагин, необходимо определить:
- plugin.yml depend/softdepend;
- поведение при отсутствии/отключении зависимости;
- публичный сервис/API и его lifecycle;
- версию контракта;
- thread contract;
- тест запуска в обоих случаях.

## 8. Критерии изменения контракта

Любое изменение должно включать:
- описание владельца и потребителей;
- старую и новую версию;
- migration/compatibility note;
- producer tests;
- consumer tests;
- fixture с известными данными;
- проверку backward/forward behavior;
- обновление docs/TECHNICAL_AUDIT_2026-12-22.md и соответствующего README/STATUS.

Нельзя менять контракт одновременно в нескольких ветках без одной интеграционной ветки, выбранной владельцем проекта.
