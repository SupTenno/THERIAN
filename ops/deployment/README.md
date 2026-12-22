# Инструменты подготовки релиза

Перед развёртыванием используйте [DEPLOYMENT_RUNBOOK.md](DEPLOYMENT_RUNBOOK.md) и [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).

## Проверка release manifest

Проверка структуры и реальных файлов:

```powershell
python tools/deployment/validate_release_manifest.py ops/deployment/release-manifest.json --artifact-root dist
```

Команда проверяет:

- обязательные поля и типы manifest schema v1;
- точную целевую платформу Minecraft 1.21.11 / Java 21;
- корректность release ID, UTC timestamp и commit SHA;
- отсутствие незаполненных шаблонных значений;
- уникальность относительных путей артефактов;
- отсутствие абсолютных путей, traversal, Windows drive/stream paths, недопустимых символов и зарезервированных имён устройств, завершающих точек/пробелов, symlink-компонентов, конфликтов регистра/Unicode-нормализации и ситуации, когда один путь объявлен одновременно файлом и родительским каталогом;
- существование каждого артефакта и совпадение SHA-256; стабильность идентичности и метаданных файла до и после хэширования.

Режим проверки только структуры:

```powershell
python tools/deployment/validate_release_manifest.py ops/deployment/release-manifest.json --structure-only
```

Этот режим не проверяет целостность JAR/ZIP и не должен быть единственной проверкой перед публикацией.

Поле artifacts[].name, plugins[].name и resource_pack.name — относительный путь к файлу внутри каталога, переданного через --artifact-root. SHA-256 вычисляется по содержимому файла. Инструмент ничего не распаковывает и не изменяет.

Пример release-manifest.example.json намеренно содержит нулевые/шаблонные значения и не пройдёт production-проверку. Перед использованием скопируйте его в release-manifest.json, заполните реальные данные и вычислите хеши после окончательной сборки.

## Тесты

```powershell
python -m unittest discover -s ops/deployment/tests -v
```

Тесты используют только стандартную библиотеку Python. Проверка manifest не заменяет staging acceptance, Paper runtime или restore drill.

## Связь с резервным копированием

Процедура offline backup и restore развивается отдельно в [PR #28](https://github.com/SupTenno/THERIAN/pull/28). Пока этот PR не интегрирован в базовую ветку, его инструкции доступны непосредственно в отдельном PR. Не считать резервное копирование частью этого deployment PR автоматически.
