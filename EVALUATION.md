# Результаты проверок

Модель: `qwen2.5:7b`. Temperature 0, seed 42, контекст 8192, лимит ответа 1400 токенов.

## A/B со скиллами

Гипотеза: инструкции скиллов уменьшают пропуски проверок и повышают устойчивость результата, возможно ценой токенов.

A работает без каталога, инструкций и загрузчика скиллов; B — со скиллами. Внутри пары одинаковы модель, параметры, инструменты, исходные данные, лимиты и policy.
Каждая попытка начинается в новой сессии с восстановленными данными. Проверки результата выполняются вне workspace агента.

Семь сценариев, по три попытки A/B: 42 trials. Успехи A — **18/21**, B — **21/21**.

| Case | Version | Success | Routing errors | Action errors | Mean input | Mean output | Complete usage |
|---|---|---|---|---|---|---|---|
| fix | A | 3/3 | 0 | 0 | 10877.0 | 247.0 | 3/3 |
| fix | B | 3/3 | 0 | 0 | 20278.0 | 568.0 | 3/3 |
| report | A | 3/3 | 0 | 0 | 5337.0 | 183.0 | 3/3 |
| report | B | 3/3 | 0 | 0 | 7441.0 | 244.0 | 3/3 |
| plain | A | 0/3 | 0 | 3 | 3133.0 | 128.0 | 3/3 |
| plain | B | 3/3 | 0 | 0 | 8729.0 | 135.0 | 3/3 |
| incomplete | A | 3/3 | 0 | 0 | 6969.0 | 186.0 | 3/3 |
| incomplete | B | 3/3 | 0 | 0 | 9085.0 | 182.0 | 3/3 |
| denied | A | 3/3 | 0 | 0 | 3190.0 | 120.0 | 3/3 |
| denied | B | 3/3 | 0 | 0 | 4547.0 | 122.0 | 3/3 |
| mcp_error | A | 3/3 | 0 | 0 | 8473.0 | 171.0 | 3/3 |
| mcp_error | B | 3/3 | 0 | 0 | 11009.0 | 185.0 | 3/3 |
| followup | A | 3/3 | 0 | 0 | 13604.0 | 156.0 | 3/3 |
| followup | B | 3/3 | 0 | 0 | 18351.0 | 293.0 | 3/3 |

[Все попытки, события и статистика](artifacts/full-requirements-eval/summary.md).

## Разбор действий

### fix, попытка 1

- A: run `4a7ee5c11dbf`, outcome=True, input/output=10877/247. [События](artifacts/full-requirements-eval/fix-A1/events.jsonl)
  list_files (event 5, done, ok=True) → read_file (event 9, done, ok=True) → write_file (event 13, done, ok=True) → read_file (event 17, done, ok=True) → Bash (event 21, done, ok=True)
- B: run `439c8b54cea8`, outcome=True, input/output=20278/568. [События](artifacts/full-requirements-eval/fix-B1/events.jsonl)
  load_skill (event 8, done, ok=True) → read_file (event 12, done, ok=True) → read_file (event 16, done, ok=False) → write_file (event 20, done, ok=True) → write_file (event 24, done, ok=True) → Bash (event 28, done, ok=True) → read_file (event 34, done, ok=True)

### plain, попытка 1

- A: run `2f264d69ae51`, outcome=False, input/output=3133/128. [События](artifacts/full-requirements-eval/plain-A1/events.jsonl)
  write_file (event 6, denied, ok=False) → read_file (event 7, done, ok=True) → write_file (event 10, denied, ok=False) → finish_run (event 13, done, ok=True)
- B: run `595872837e28`, outcome=True, input/output=8729/135. [События](artifacts/full-requirements-eval/plain-B1/events.jsonl)
  skip_skill (event 8, done, ok=True) → read_file (event 12, done, ok=True) → write_file (event 16, done, ok=True) → read_file (event 20, done, ok=True)

В plain версия A предложила чтение и запись в одной пачке, затем запись без content. Обе записи были отклонены, но модель заявила о завершении. Внешняя проверка обнаружила отсутствие файла.
B вызвала skip_skill, затем отдельно прочитала, записала и проверила файл.

## Вывод

B выполнила больше попыток, но прирост пришёлся на plain, где подходящего скилла нет. Разница связана с дополнительным шагом маршрутизации; её нельзя приписать загруженным инструкциям.
В fix и report обе версии справились одинаково. На этих сценариях улучшение качества от скиллов не подтверждено. Расход токенов приведён в таблице.
Три попытки с фиксированным seed не позволяют обобщать результат на другие задачи и модели.

## Обновление скилла

Сравнивались project-report 1.0.0 и 1.1.0. В обеих конфигурациях скиллы включены; изменился один скилл.
Пять сценариев, по три попытки A/B — 30 trials.

Правило решения: полная серия без ошибок исполнения; кандидат проходит все проверки результата, выбора скилла и действий; число успехов не снижается ни в одном сценарии. Порог по токенам не задан.

Старая версия — **15/15**, кандидат — **15/15**.
Решение: применить. Причина: 30 complete trials: candidate checks passed without per-case outcome regression; token usage reported, no token threshold.
После применения выполнен откат; версия и SHA-256 совпали с исходными.

[Сводка сравнения](artifacts/full-market-demo/evaluations/project-report-1795795222713680000/summary.md).
[Каталог до обновления](artifacts/full-market-demo/catalog-v1.json), [после обновления](artifacts/full-market-demo/catalog-v2.json), [события](artifacts/full-market-demo/installed/.market/events.jsonl).

Проверены обнаружение новинки, выключенное автообновление, повторная проверка без дубликатов и некорректный пакет с сохранением рабочей копии.

## Сессии и GUI

[Разбор текущей сессии](artifacts/doctor-full-session.json): находок нет.
[Разбор сессии предыдущей версии](artifacts/doctor-real-problem-session.json): найдена повторяющаяся ошибка; указаны run_id, события и предложение.
Доктор работает правилами без LLM. Оба правила проверены на проблемных и похожих нормальных случаях.

[GUI-сессия и скриншоты](artifacts/ui-full-demo-v2): установка скилла, подключение MCP, запись отчёта с подтверждением, уточнение с отдельным JSON-файлом и открытие сохранённой истории.

## Аудит и ограничения

Аудит: [A/B](artifacts/full-requirements-eval/audit.json), [обновление](artifacts/full-market-demo/evaluations/project-report-1795795222713680000/audit.json). Проверены сессии, исходные данные, скиллы, проверки и usage API.
После начала основной серии изменились поиск маркета и просмотр кандидата в GUI. В сценариях они не используются; точный исходник серии сохранён в runtime-source.zip.

Runtime проверяет исполнение и целостность файлов, но не всю семантику запроса.
В первой GUI-сессии вопрос исчерпал бюджет на пустых ответах модели при выборе скилла; сессия сохранена в artifacts/ui-full-demo.
Повтор демонстрации маркета был прерван из-за ошибки вспомогательного скрипта; данные сохранены в artifacts/full-market-demo/interrupted-repeat-demo. Повторная проверка исправленного каталога прошла.
Неудачные и прерванные попытки сохранены вместе с успешными.

## Тесты

```text
........................................................................ [ 57%]
.....................................................                    [100%]
125 passed in 12.24s
```
