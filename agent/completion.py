"""Evidence checks for interactive runs. Never reads eval checkers or expected answers."""
import hashlib
import json
import re

from .policy import PolicyViolation
from .snapshot import file_sha

ACTION_START = re.compile(r'^\s*(?:please\s+)?(?:fix|create|save|append|read|write|convert|исправь|создай|сохрани|добавь|прочитай|запиши|преобразуй)\b', re.I)
FUTURE_WORK = re.compile(r"\b(?:I will (?:now )?(?:read|write|run|fix|save|proceed|use)|I am going to|let['’]s (?:start|begin)|сейчас (?:прочитаю|запишу|исправлю|запущу))\b", re.I)
CODE_SUFFIXES = {'.py', '.js', '.ts', '.tsx', '.jsx', '.go', '.java', '.cpp', '.rs'}


def completion_problems(store, run, policy, text):
    calls = store.calls(run['run_id'])
    done = [r for r in calls if r['status']=='done' and (r.get('result') or {}).get('ok')]
    problems = []
    action_task = bool(ACTION_START.search(run['task']))
    useful = [r for r in done if r['name'] not in ('load_skill', 'skip_skill', 'finish_run', 'list_files')]
    if action_task and not useful and not any(r['name'] not in ('finish_run','load_skill','skip_skill') and (r.get('result') or {}).get('error') for r in calls):
        problems.append('No task action has executed. Loading a skill or describing future work is not task completion.')
    if action_task and FUTURE_WORK.search(text):
        problems.append('The proposed final answer describes future actions. Perform those actions with tools before finishing.')
    writes = [r for r in done if r['kind'] in ('write', 'delete')]
    latest = {}
    for row in writes:
        path = (row.get('args') or {}).get('path')
        if path: latest[path] = row
    code_writes = []
    for path, written in latest.items():
        try: target = policy.check_path(path)
        except PolicyViolation:
            problems.append(f'Cannot verify {path}: policy denied the path.');continue
        if written['kind']=='delete':
            if target.exists():problems.append(f'Deleted file still exists: {path}')
            continue
        digest = file_sha(target)
        if digest is None:
            problems.append(f'Written file is missing or not a regular file: {path}');continue
        reads = [r for r in done if r['kind']=='read' and (r.get('args') or {}).get('path')==path
                 and r.get('done_seq',0)>written['done_seq']]
        verified = any(not r.get('truncated') and not r['result'].get('truncated')
                       and isinstance(r['result'].get('content'), str)
                       and hashlib.sha256(r['result']['content'].encode()).hexdigest()==digest for r in reads)
        if not verified: problems.append(f'Read back {path} with read_file after the last write and inspect the actual content.')
        if target.suffix=='.json':
            try: json.loads(target.read_text(encoding='utf-8'))
            except (ValueError,OSError) as exc:problems.append(f'{path} is not valid JSON: {exc}. Write actual JSON, not prose or code.')
        if target.suffix in CODE_SUFFIXES: code_writes.append(written)
    if code_writes:
        last_change = max(r['done_seq'] for r in writes)
        checks = [r for r in done if r['name']=='Bash' and r['done_seq']>last_change
                  and r['result'].get('exit_code')==0 and not r['result'].get('timed_out')
                  and ('unittest' in r['args'].get('command','') or 'pytest' in r['args'].get('command','')
                       or 'test' in r['args'].get('command','').split())]
        if not checks:problems.append('Code changed: run an allowed test command successfully after the last file change.')
    return problems
