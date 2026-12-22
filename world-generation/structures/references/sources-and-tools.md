# Открытые источники и инструменты

Дата первичного сбора: 2026-12-22.

Этот список — рабочий реестр инструментов и источников. Перед включением конкретной чужой схемы в дистрибутив THERIAN нужно проверить лицензию именно этой публикации и разрешение на распространение файла.

## Инструменты

| Название | Назначение | Роль в THERIAN | Источник |
|---|---|---|---|
| WorldEdit | Работа с выделениями и схемами | Основной ручной импорт/экспорт и тестовое размещение | https://worldedit.enginehub.org/en/latest/usage/clipboard/ |
| FastAsyncWorldEdit | Быстрые массовые операции | Кандидат для больших тестовых вставок после проверки Paper 1.21.11 | https://github.com/IntellectualSites/FastAsyncWorldEdit |
| Minecraft Schematic Editor | Локальный 3D просмотр и редактирование схем | Анализ габаритов, замена блоков, ручная адаптация | https://github.com/Faraway24/MinecraftSchematicEditor |
| VoxelArchitecture | Процедурная генерация воксельных зданий и замков | Изучение алгоритмов; Forge-модуль напрямую не использовать на Paper | https://github.com/Hunternif/VoxelArchitecture |
| BuilderGPT | Генерация схем из текстового описания | Экспериментальный прототип, требует аудита зависимостей и качества | https://github.com/mk-pmb/minecraft-buildergpt |
| Sponge Schematic Specification | Спецификация формата .schem | Основа для проверки формата и метаданных | https://github.com/SpongePowered/Schematic-Specification |

## Примеры архитектурных работ

| Работа | Что изучать | Источник | Статус |
|---|---|---|---|
| Medieval House Dark | Планировка и детализация жилого дома | https://abfielder.com/Products/ProductDetails.php?id=8035 | Референс; бинарный файл не включён |
| Castle Medieval Pale Garden | Композиция средневекового замка | https://www.schematics-plugins.org/content/build-6114-castle-medieval-pale-garden-litematica-world-edit | Референс; лицензия/разрешение проверяются перед включением |
| Viking Longhouse Village | Деревенская композиция, общий зал, ограда, док | https://www.planetminecraft.com/project/viking-longhouse-village-minecraft-build-free-schematic-download/ | Референс; условия публикации проверяются отдельно |
| Medieval Castle | Стены, башни, ворота и ров | https://theblockatlas.com/medieval-castle | Референс; бинарный файл не включён |
| Oakheart Medieval Survival Citadel | Функциональная крепость и интерьер | https://www.schemcraft.com/schematics/oakheart-medieval-survival-citadel | Указана CC BY-NC 4.0; не подходит для коммерческого использования без отдельного разрешения |

## Правила импорта

Для каждой схемы, которую планируется хранить в репозитории, записывать:
- точный URL страницы и URL файла, если доступен;
- автора и дату получения;
- лицензию и ссылку на её текст;
- разрешены ли модификация, коммерческое использование и повторное распространение;
- исходный формат, DataVersion, размеры и число блоков;
- список блоков и block entities;
- изменения, внесённые THERIAN;
- контрольную сумму исходного и адаптированного файла.

Если лицензия запрещает коммерческое использование, такую схему нельзя включать в коммерческий серверный пакет без отдельного разрешения. Её можно использовать как визуальный референс в рамках применимого права, а собственную постройку создавать независимо, не копируя уникальные детали и не распространяя исходный файл.
