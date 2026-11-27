"""Reproduce both market revisions and one real 30-trial update comparison."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent.market import Market
REPO=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',required=True,help='New output directory; never overwrite saved runs')
    args=parser.parse_args()
    root=Path(args.output).resolve();root.mkdir(parents=True,exist_ok=False)
    catalog=json.loads((REPO/'market/catalog.json').read_text())
    v1=json.loads(json.dumps({**catalog,'packages':[p for p in catalog['packages'] if p['name']!='summarize-changelog']}))
    source=root/'catalog.json'
    old_bytes=json.dumps(v1,ensure_ascii=False,indent=2).encode()
    (root/'catalog-v1.json').write_bytes(old_bytes);source.write_bytes(old_bytes)
    market=Market(source,root/'installed')
    for package in v1['packages']:market.install(package['name'])
    market.configure(check_enabled=True,auto_update=False)
    market.tick(root/'initial-check')
    before=market.state();(root/'before.json').write_text(json.dumps(before,indent=2))
    package=next(p for p in catalog['packages'] if p['name']=='project-report')
    package['version']='1.1.0';package['skill_md']+='\nWhen verification fails, report the mismatch explicitly.\n'
    package['sha256']=hashlib.sha256(package['skill_md'].encode()).hexdigest()
    new_bytes=json.dumps(catalog,ensure_ascii=False,indent=2).encode()
    (root/'catalog-v2.json').write_bytes(new_bytes);source.write_bytes(new_bytes)
    discovered=market.tick(root/'disabled')
    assert discovered['new']==['summarize-changelog'] and discovered['updates']==['project-report']
    assert market.state()['installed']==before['installed']
    (root/'auto-update-disabled.json').write_text(json.dumps(discovered,indent=2))
    market.configure(check_enabled=True,auto_update=True)
    result=market.tick(root/'evaluations')
    (root/'auto-update-result.json').write_text(json.dumps(result,indent=2))
    if result['decisions']['project-report']['applied']:
        rollback=market.rollback('project-report')
        (root/'rollback-result.json').write_text(json.dumps(rollback,indent=2))
    assert market.state()['installed']==before['installed']
    (root/'after.json').write_text(json.dumps(market.state(),indent=2))
    source.write_bytes(old_bytes)
    repeated=market.tick(root/'repeat')
    assert not repeated['new'] and not repeated['updates']
    (root/'repeat.json').write_text(json.dumps(repeated,indent=2))
    market.configure(check_enabled=False,auto_update=True)
    assert market.tick(root/'disabled-check')['skipped']
    market.configure(check_enabled=True,auto_update=True)
    bad=json.loads(new_bytes);bad['packages'][0]['sha256']='invalid';source.write_text(json.dumps(bad))
    try:market.tick(root/'bad')
    except ValueError:pass
    else:raise AssertionError('Invalid package accepted')
    assert market.state()['installed']==before['installed']
    source.write_bytes(new_bytes);market.configure(check_enabled=True,auto_update=False)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
