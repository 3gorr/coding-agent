import json
import shutil
from pathlib import Path

import pytest

from agent.evals import run_suite
from agent.llm import ScriptedLLM
from agent.loop import Agent
from agent.market import Market
from agent.skills import Skills
from conftest import call as make_call, final, reply

def call(cid, tool_name, **args):
    return {'id':cid,'type':'function','function':{'name':tool_name,'arguments':json.dumps(args)}}

REPO=Path(__file__).resolve().parents[1]


def test_eval_resume_keeps_completed_trials_and_rejects_changed_config(tmp_path):
    factory=lambda:ScriptedLLM([reply(call('r','read_file',path='measurements.json')),
        reply(call('w','write_file',path='mean.txt',content='MISSING_DATA')),
        reply(call('v','read_file',path='mean.txt')),final('Missing data reported')])
    root=tmp_path/'eval'
    initial=run_suite(root,skills_b=None,cases=['incomplete'],trials=1,llm_factory=factory,out=lambda _:None)
    original=(root/'results.jsonl').read_bytes()
    resumed=run_suite(root,skills_b=None,cases=['incomplete'],trials=1,llm_factory=factory,out=lambda _:None,resume=True)
    assert len(resumed['rows'])==2 and (root/'results.jsonl').read_bytes()==original
    assert all(r['outcome_pass'] for r in initial['rows'])
    assert '[events]' in (root/'summary.md').read_text()
    with pytest.raises(ValueError,match='trials_per_version'):
        run_suite(root,skills_b=None,cases=['incomplete'],trials=2,llm_factory=factory,resume=True)


def test_eval_resume_preserves_interrupted_trial(tmp_path):
    root=tmp_path/'eval'
    factory=lambda:ScriptedLLM([final('No changes')])
    run_suite(root,skills_b=None,cases=['plain'],trials=1,llm_factory=factory,out=lambda _:None)
    rows=(root/'results.jsonl').read_text().splitlines()
    (root/'results.jsonl').write_text(rows[0]+'\n')
    run_suite(root,skills_b=None,cases=['plain'],trials=1,llm_factory=factory,out=lambda _:None,resume=True)
    assert len(list((root/'interrupted-attempts').iterdir()))==1
    assert len((root/'results.jsonl').read_text().splitlines())==2


def test_disabled_skills_and_active_run_versions_are_frozen(project,tmp_path):
    root=tmp_path/'skills';shutil.copytree(REPO/'skills',root,ignore=shutil.ignore_patterns('.market'))
    store=project.store()
    rid=Agent.create_run(store,'Report',workspace=project.ws,policy_path=project.policy,skills_path=root,use_plan=False)
    old=Skills(root).items['project-report']['text']
    (root/'project-report/SKILL.md').write_text(old+'\nNEW VERSION\n')
    Skills.set_enabled(root,'project-report',False)
    assert 'project-report' not in Skills(root).items
    agent=Agent(store,rid,ScriptedLLM([]))
    assert agent.skills.items['project-report']['text']==old
    new=Agent.create_run(store,'Report again',workspace=project.ws,policy_path=project.policy,skills_path=root,use_plan=False)
    assert 'project-report' not in Agent(store,new,ScriptedLLM([])).skills.items
    Skills.set_enabled(root,'project-report',True)
    assert 'NEW VERSION' in Skills(root).items['project-report']['text']


def test_market_auto_check_switches_and_bad_package_keeps_working_copy(tmp_path):
    source=tmp_path/'catalog.json';shutil.copyfile(REPO/'market/catalog.json',source)
    market=Market(source,tmp_path/'skills');market.install('project-report')
    before=(market.root/'project-report/SKILL.md').read_bytes()
    market.configure(check_enabled=False,auto_update=True)
    assert market.tick(tmp_path/'eval')['skipped']
    market.configure(check_enabled=True,auto_update=False)
    first=market.tick(tmp_path/'eval')
    assert first['new'] and not market.tick(tmp_path/'eval')['new']
    catalog=json.loads(source.read_text())
    package=next(p for p in catalog['packages'] if p['name']=='project-report')
    package['sha256']='broken';source.write_text(json.dumps(catalog))
    with pytest.raises(ValueError,match='integrity'):market.tick(tmp_path/'eval')
    assert (market.root/'project-report/SKILL.md').read_bytes()==before
    events=[json.loads(line) for line in (market.meta/'events.jsonl').read_text().splitlines()]
    assert any(e['type']=='check_error' for e in events)
    assert market.state()['installed']['project-report']['source']==str(source)


def test_model_market_install_obeys_policy_and_safe_confirmation(project,tmp_path):
    skills=tmp_path/'skills';skills.mkdir()
    config=json.loads(project.policy.read_text());config['market']={'allow':['market_search','market_install']}
    project.policy.write_text(json.dumps(config))
    store=project.store()
    rid=Agent.create_run(store,'Install a report skill',workspace=project.ws,policy_path=project.policy,
        use_plan=False,mode='safe',skills_path=skills,market_source=REPO/'market/catalog.json')
    model=ScriptedLLM([reply(call('search','market_search',query='report')),
        reply(call('install','market_install',name='project-report')),final('Installed')])
    agent=Agent(store,rid,model,out=lambda _:None)
    assert agent.run()=='awaiting_approval'
    assert not (skills/'project-report').exists()
    agent.approve();assert agent.resume()=='finished'
    assert 'project-report' in Skills(skills).items
    assert not agent.skills.items  # current run remains frozen
    # A model-supplied arbitrary package path cannot pass the schema.
    tool=agent.registry.get('market_install')
    assert agent.registry.validate(tool,{'name':'../escape'})
    config['market']['allow']=[];project.policy.write_text(json.dumps(config))
    rid2=Agent.create_run(store,'search',workspace=project.ws,policy_path=project.policy,
        use_plan=False,mode='auto',skills_path=skills,market_source=REPO/'market/catalog.json')
    denied=Agent(store,rid2,ScriptedLLM([reply(call('x','market_search',query='report')),final()]),out=lambda _:None)
    denied.run()
    assert store.latest_call(rid2,'x')['status']=='denied'


def test_partial_usage_preserves_known_input_tokens(project):
    from agent.telemetry import statistics
    store=project.store()
    rid=Agent.create_run(store,'hello',workspace=project.ws,policy_path=project.policy,use_plan=False)
    store.add_event(rid,'model_usage',usage={'prompt_tokens':42})
    stats=statistics(store,run_id=rid)
    assert stats['input_tokens']==42 and stats['output_tokens']=='unknown' and stats['usage_status']=='partial'


def test_doctor_read_chain_resets_after_structured_write(project):
    from agent.telemetry import doctor
    store=project.store()
    rid=Agent.create_run(store,'hello',workspace=project.ws,policy_path=project.policy,use_plan=False)
    sid=store.get_run(rid)['session_id']
    for name in ('read_file','read_file','write_json','read_file'):
        store.add_event(rid,'tool_result',name=name,result={'ok':True,'path':'a.json','content':'{}'},status='done')
    assert doctor(store,sid)['findings']==[]


def test_market_task_query_finds_uninstalled_package(tmp_path):
    market=Market(REPO/'market/catalog.json',tmp_path/'skills')
    result=market.search('release notes summary')
    assert result and result[0]['name']=='summarize-changelog'
    assert result[0]['description'] and result[0]['address'].endswith('#summarize-changelog')
    assert market.search('zxq_nonexistent')==[]
