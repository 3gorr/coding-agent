"""Generate a report from saved trials."""
import json
from pathlib import Path

from audit_evals import audit


def read_json(path):
    return json.loads(Path(path).read_text())


def read_rows(root):
    return [json.loads(line) for line in (root/'results.jsonl').read_text().splitlines()]


def rate(rows, version):
    selected=[row for row in rows if row['version']==version]
    return f"{sum(row['outcome_pass'] for row in selected)}/{len(selected)}"


def main():
    root=Path('artifacts/full-requirements-eval')
    data=read_rows(root)
    manifest=read_json(root/'manifest.json')
    main_audit=audit(root)
    market=Path('artifacts/full-market-demo')
    decision=read_json(market/'auto-update-result.json')['decisions']['project-report']
    update_root=Path(decision['eval_output'])
    updated=read_rows(update_root)
    update_audit=audit(update_root)
    assert len(data)==42 and len(updated)==30
    assert read_json(market/'before.json')['installed']==read_json(market/'after.json')['installed']
    assert set(main_audit['changed_since_eval'])<={'agent/gui.py','agent/market.py'}

    lines=['# Результаты проверок','',
        f"Модель: `{manifest['model']}`. Temperature 0, seed 42, контекст 8192, лимит ответа 1400 токенов.",
        '', '## A/B со скиллами','',
        'Гипотеза: инструкции скиллов уменьшают пропуски проверок и повышают устойчивость результата, возможно ценой токенов.',
        '',
        'A работает без каталога, инструкций и загрузчика скиллов; B — со скиллами. Внутри пары одинаковы модель, параметры, инструменты, исходные данные, лимиты и policy.',
        'Каждая попытка начинается в новой сессии с восстановленными данными. Проверки результата выполняются вне workspace агента.',
        '',
        f"Семь сценариев, по три попытки A/B: 42 trials. Успехи A — **{rate(data,'A')}**, B — **{rate(data,'B')}**.",
        '',
        (root/'summary.md').read_text().split('## Trials')[0].replace('# Eval results','').strip(),
        '',
        '[Все попытки, события и статистика](artifacts/full-requirements-eval/summary.md).',
        '',
        '## Разбор действий','']
    for case in ('fix','plain'):
        lines += [f'### {case}, попытка 1','']
        for version in ('A','B'):
            row=next(r for r in data if r['case_id']==case and r['version']==version and r['trial']==1)
            folder=f'{case}-{version}1'
            events=[json.loads(line) for line in (root/folder/'events.jsonl').read_text().splitlines()]
            lines.append(f"- {version}: run `{row['run_id']}`, outcome={row['outcome_pass']}, input/output={row['input_tokens']}/{row['output_tokens']}. [События](artifacts/full-requirements-eval/{folder}/events.jsonl)")
            actions=[]
            for event in events:
                d=event['data']
                if event['type']=='tool_result':
                    actions.append(f"{d['name']} (event {event['id']}, {d.get('status')}, ok={d.get('result',{}).get('ok')})")
            lines.append('  '+ ' → '.join(actions))
        lines.append('')
    lines += [
        'В plain версия A предложила чтение и запись в одной пачке, затем запись без content. Обе записи были отклонены, но модель заявила о завершении. Внешняя проверка обнаружила отсутствие файла.',
        'B вызвала skip_skill, затем отдельно прочитала, записала и проверила файл.',
        '',
        '## Вывод','',
        'B выполнила больше попыток, но прирост пришёлся на plain, где подходящего скилла нет. Разница связана с дополнительным шагом маршрутизации; её нельзя приписать загруженным инструкциям.',
        'В fix и report обе версии справились одинаково. На этих сценариях улучшение качества от скиллов не подтверждено. Расход токенов приведён в таблице.',
        'Три попытки с фиксированным seed не позволяют обобщать результат на другие задачи и модели.',
        '',
        '## Обновление скилла','',
        'Сравнивались project-report 1.0.0 и 1.1.0. В обеих конфигурациях скиллы включены; изменился один скилл.',
        'Пять сценариев, по три попытки A/B — 30 trials.',
        '',
        'Правило решения: полная серия без ошибок исполнения; кандидат проходит все проверки результата, выбора скилла и действий; число успехов не снижается ни в одном сценарии. Порог по токенам не задан.',
        '',
        f"Старая версия — **{rate(updated,'A')}**, кандидат — **{rate(updated,'B')}**.",
        f"Решение: {'применить' if decision['applied'] else 'отклонить'}. Причина: {decision['reason']}.",
        'После применения выполнен откат; версия и SHA-256 совпали с исходными.' if decision['applied'] else 'Установленная версия сохранена.',
        '',
        f'[Сводка сравнения]({update_root.as_posix()}/summary.md).',
        '[Каталог до обновления](artifacts/full-market-demo/catalog-v1.json), [после обновления](artifacts/full-market-demo/catalog-v2.json), [события](artifacts/full-market-demo/installed/.market/events.jsonl).',
        '',
        'Проверены обнаружение новинки, выключенное автообновление, повторная проверка без дубликатов и некорректный пакет с сохранением рабочей копии.',
        '',
        '## Сессии и GUI','',
        '[Разбор текущей сессии](artifacts/doctor-full-session.json): находок нет.',
        '[Разбор сессии предыдущей версии](artifacts/doctor-real-problem-session.json): найдена повторяющаяся ошибка; указаны run_id, события и предложение.',
        'Доктор работает правилами без LLM. Оба правила проверены на проблемных и похожих нормальных случаях.',
        '',
        '[GUI-сессия и скриншоты](artifacts/ui-full-demo-v2): установка скилла, подключение MCP, запись отчёта с подтверждением, уточнение с отдельным JSON-файлом и открытие сохранённой истории.',
        '',
        '## Аудит и ограничения','',
        f"Аудит: [A/B](artifacts/full-requirements-eval/audit.json), [обновление]({update_root.as_posix()}/audit.json). Проверены сессии, исходные данные, скиллы, проверки и usage API.",
        'После начала основной серии изменились поиск маркета и просмотр кандидата в GUI. В сценариях они не используются; точный исходник серии сохранён в runtime-source.zip.',
        '',
        'Runtime проверяет исполнение и целостность файлов, но не всю семантику запроса.',
        'В первой GUI-сессии вопрос исчерпал бюджет на пустых ответах модели при выборе скилла; сессия сохранена в artifacts/ui-full-demo.',
        'Повтор демонстрации маркета был прерван из-за ошибки вспомогательного скрипта; данные сохранены в artifacts/full-market-demo/interrupted-repeat-demo. Повторная проверка исправленного каталога прошла.',
        'Неудачные и прерванные попытки сохранены вместе с успешными.',
        '',
        '## Тесты','',
        '```text',Path('artifacts/tests-full-requirements.txt').read_text().strip(),'```','']
    Path('EVALUATION.md').write_text('\n'.join(lines))
    print('EVALUATION.md:',len(data),'A/B trials,',len(updated),'update trials')


if __name__=='__main__':
    main()
