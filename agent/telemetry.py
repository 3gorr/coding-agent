from collections import Counter


def statistics(store, session_id=None, run_id=None):
    runs = [store.get_run(run_id)] if run_id else store.session_runs(session_id)
    events = [e for r in runs for e in store.export_events(r['run_id'])]
    skills, tools, executed, mcp = Counter(), Counter(), Counter(), Counter()
    usages, missing = [], 0
    inputs, outputs = [], []
    for e in events:
        d, kind = e['data'], e['type']
        if kind == 'skill_loaded': skills[d['name']] += 1
        if kind == 'tool_proposed': tools[d['name']] += 1
        if kind == 'tool_result' and d.get('status') == 'done': executed[d['name']] += 1
        if kind == 'mcp_call': mcp[d['server'] + '/' + d['name']] += 1
        if kind == 'model_usage':
            u = d.get('usage')
            if u and u.get('prompt_tokens') is not None:inputs.append(u['prompt_tokens'])
            if u and u.get('completion_tokens') is not None:outputs.append(u['completion_tokens'])
            if u and u.get('prompt_tokens') is not None and u.get('completion_tokens') is not None:
                usages.append(u)
            else: missing += 1
    missing = max(missing, sum(r['budget_used']['model_requests'] for r in runs) - len(usages))
    return {'run_ids': [r['run_id'] for r in runs], 'skill_activations': dict(skills),
            'tool_calls': dict(tools), 'tool_executions': dict(executed), 'mcp_calls': dict(mcp),
            'unique_skills': len(skills), 'unique_tools': len(tools),
            'model_requests': sum(r['budget_used']['model_requests'] for r in runs),
            'input_tokens': sum(inputs) if inputs else 'unknown',
            'output_tokens': sum(outputs) if outputs else 'unknown',
            'usage_status': 'partial' if missing and (inputs or outputs) else 'unknown' if not (inputs or outputs) else 'complete',
            'usage_missing_requests': missing,
            'cached_tokens_included_in_input': True, 'doctor_model_requests': 0}


def doctor(store, session_id):
    """Rules are predefined: >=2 identical errors; >=3 identical reads with no intervening write."""
    findings = []
    for run in store.session_runs(session_id):
        errors, reads = {}, {}
        for e in store.export_events(run['run_id']):
            if e['type'] != 'tool_result': continue
            d = e['data']; result = d.get('result') or {}; name = d.get('name')
            if not result.get('ok', False):
                key = (name, str(result.get('error', 'error')))
                errors.setdefault(key, []).append(e['id'])
            if (name in ('write_file', 'write_json', 'append_file', 'append_lines', 'delete_file', 'Bash')
                    or (name or '').startswith('mcp__')) and result.get('ok'):
                reads.clear()
            if name == 'read_file' and result.get('ok'):
                key = (result.get('path'), result.get('content'))
                reads.setdefault(key, []).append(e['id'])
        for (name, error), ids in errors.items():
            if len(ids) >= 2:
                findings.append({'run_id': run['run_id'], 'event_ids': ids, 'type': 'repeated_errors',
                                 'count': len(ids), 'interpretation': f'{name}: repeated error {error[:200]}',
                                 'suggestion': 'Inspect the first error; adjust arguments or stop retrying the same action.'})
        for (path, _), ids in reads.items():
            if len(ids) >= 3:
                findings.append({'run_id': run['run_id'], 'event_ids': ids, 'type': 'repeated_reads',
                                 'count': len(ids), 'interpretation': f'{path}: identical content read repeatedly; may be intentional.',
                                 'suggestion': 'Reuse the previous tool result if no new information is needed.'})
    return {'session_id': session_id, 'statistics': statistics(store, session_id),
            'runs': {r['run_id']: statistics(store, run_id=r['run_id']) for r in store.session_runs(session_id)},
            'rules': {'identical_errors': 2, 'identical_reads_without_write': 3}, 'findings': findings,
            'limitations': ['Repeated calls are only candidates for investigation.',
                            'No estimate of unnecessary tokens; usage does not attribute tokens to individual instructions.'],
            'doctor_usage': {'model_requests': 0, 'input_tokens': 0, 'output_tokens': 0}}
