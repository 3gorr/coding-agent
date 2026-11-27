"""Audit independent trials, frozen sources and API usage without invoking the model."""
import argparse
import hashlib
import json
import sqlite3
from zipfile import ZipFile
from datetime import datetime
from pathlib import Path


def audit(root):
    root=Path(root).resolve();manifest=json.loads((root/'manifest.json').read_text())
    rows=[json.loads(line) for line in (root/'results.jsonl').read_text().splitlines()]
    cases={c['id'] for c in manifest['cases']};count=manifest['trials_per_version']
    expected={(case,version,n) for case in cases for version in ('A','B') for n in range(1,count+1)}
    actual={(r['case_id'],r['version'],r['trial']) for r in rows}
    assert actual==expected and len(rows)==len(expected),'Missing or duplicate trials'
    assert len({r['session_id'] for r in rows})==len(rows),'Trials reused a session'
    run_ids=[rid for r in rows for rid in r['run_ids']]
    assert len(set(run_ids))==len(run_ids),'Trials reused a run'
    repo=Path(__file__).resolve().parents[1]
    changed=[]
    for name,digest in manifest['runtime_sha256'].items():
        if hashlib.sha256((repo/name).read_bytes()).hexdigest()!=digest:
            changed.append(name)
            # An exact archived runtime permits auditing older series without rewriting history.
            with ZipFile(root/'runtime-source.zip') as saved:
                assert hashlib.sha256(saved.read(name)).hexdigest()==digest,('Runtime snapshot mismatch',name)
    for case,digest in manifest['checker_sha256'].items():
        assert hashlib.sha256((repo/'evals/checks'/(case+'.py')).read_bytes()).hexdigest()==digest,('Checker changed',case)
    for version,files in manifest['skill_sha256'].items():
        path=root/('skills_'+version)
        for name,digest in files.items():
            assert hashlib.sha256((path/name).read_bytes()).hexdigest()==digest,('Skill changed',version,name)
    if manifest['comparison']=='skill_update':
        left,right=manifest['skill_sha256']['A'],manifest['skill_sha256']['B']
        assert set(left)==set(right),'Update changed the set of installed skills'
        assert sum(left[k]!=right[k] for k in left)==1,'Update must change exactly one skill'
    initial=None
    for row in rows:
        folder=root/f"{row['case_id']}-{row['version']}{row['trial']}"
        con=sqlite3.connect(f'file:{(folder/"runs.db").as_posix()}?mode=ro',uri=True)
        con.row_factory=sqlite3.Row
        runs=[dict(r) for r in con.execute('SELECT * FROM runs ORDER BY rowid')];con.close()
        assert [r['run_id'] for r in runs]==row['run_ids']
        assert all(r['session_id']==row['session_id'] for r in runs)
        current=json.loads(runs[0]['start_hashes'])
        if initial is None:initial=current
        assert current==initial,('Unequal initial data',folder.name)
        events=[json.loads(line) for line in (folder/'events.jsonl').read_text().splitlines()]
        assert len({e['id'] for e in events})==len(events),'Event IDs repeated within a trial'
        for e in events:
            assert e['session_id']==row['session_id'] and e['run_id'] in row['run_ids']
            assert datetime.fromisoformat(e['time']).utcoffset() is not None
        if manifest['comparison']=='skills_ab' and row['version']=='A':
            assert all(not json.loads(r['settings']).get('skills_path') for r in runs)
            assert not any(e['type'] in ('skills_discovered','skill_loaded') for e in events)
        usages=[e['data']['usage'] for e in events if e['type']=='model_usage']
        if row['usage_status']=='complete':
            assert all(u is not None and u.get('prompt_tokens') is not None and u.get('completion_tokens') is not None for u in usages)
            assert sum(u['prompt_tokens'] for u in usages)==row['input_tokens']
            assert sum(u['completion_tokens'] for u in usages)==row['output_tokens']
            assert len(usages)==sum(json.loads(r['budget_used'])['model_requests'] for r in runs)
        assert all(e['data']['model']==manifest['model'] for e in events if e['type']=='model_usage')
    result={'trials':len(rows),'sessions':len(rows),'runs':len(run_ids),'initial_states_identical':True,
            'runtime_hashes_match':not changed,'runtime_snapshot_verified':True,'changed_since_eval':changed,'checker_hashes_match':True,'skills_frozen':True,
            'api_usage_verified':True,'a_has_no_skills':manifest['comparison']=='skills_ab',
            'outcome_passes':{v:sum(r['outcome_pass'] for r in rows if r['version']==v) for v in ('A','B')}}
    (root/'audit.json').write_text(json.dumps(result,indent=2));return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('path');args=parser.parse_args()
    print(json.dumps(audit(args.path),indent=2))
