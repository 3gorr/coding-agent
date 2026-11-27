import asyncio
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from agent.evals import write_mcp, policy as eval_policy
from agent.llm import ScriptedLLM
from agent.loop import Agent
from agent.market import Market, update_decision, UPDATE_CASES
from agent.mcp_client import request
from agent.sessions import Conversation
from agent.skills import Skills
from agent.store import Store
from agent.telemetry import doctor, statistics
from conftest import reply, final

def call(cid, tool_name, **args):
    return {"id": cid, "type": "function", "function": {"name": tool_name, "arguments": json.dumps(args)}}

REPO=Path(__file__).resolve().parents[1]


def test_skills_discovery_and_lazy_load(project,tmp_path):
    root=tmp_path/'skills';shutil.copytree(REPO/'skills',root)
    bad=root/'broken';bad.mkdir();(bad/'SKILL.md').write_text('bad')
    catalog=Skills(root)
    assert len(catalog.items)==3 and len(catalog.errors)==1
    store=project.store()
    rid=Agent.create_run(store,'Fix tests',workspace=project.ws,policy_path=project.policy,use_plan=False,mode='auto',skills_path=root)
    before=store.messages(rid)
    assert 'Read the failing test' not in str(before)
    llm=ScriptedLLM([reply(call('s1','load_skill',skill_name='investigate-test-failure')),final()])
    agent=Agent(store,rid,llm,out=lambda _:None);assert agent.run()=='finished'
    assert 'Read the failing test' in str(store.messages(rid))
    assert statistics(store,run_id=rid)['skill_activations']=={'investigate-test-failure':1}


def test_no_skills_has_no_catalog_or_loader(project):
    agent,rid=project.start([final()]);agent.run()
    assert 'load_skill' not in agent.registry.names()
    assert not any(e['kind']=='skills_discovered' for e in agent.store.events(rid))


def test_skill_cannot_grant_permissions(project,tmp_path):
    root=tmp_path/'skills';shutil.copytree(REPO/'skills',root)
    store=project.store();rid=Agent.create_run(store,'read secret',workspace=project.ws,policy_path=project.policy,use_plan=False,mode='auto',skills_path=root)
    agent=Agent(store,rid,ScriptedLLM([reply(call('s1','load_skill',skill_name='project-report')),
        reply(call('s2','read_file',path='private/secret.txt')),final()]),out=lambda _:None)
    agent.run();assert store.latest_call(rid,'s2')['status']=='denied'


def test_session_followup_and_approval(project):
    # A fresh LLM instance sees full prior dialogue; ScriptedLLM's index spans it.
    llm=ScriptedLLM([final('alpha'),reply(call('w','write_file',path='note.txt',content='alpha')),final('saved')])
    store=project.store();conv=Conversation(store,llm,out=lambda _:None,workspace=project.ws,policy_path=project.policy,use_plan=False,mode='safe')
    assert conv.send('Remember alpha')=='finished'
    assert conv.send('Save the word I gave you')=='awaiting_approval'
    assert conv.action('deny','do not write')=='finished'
    assert not (project.ws/'note.txt').exists()
    runs=store.session_runs(conv.session_id)
    assert len(runs)==2 and runs[0]['run_id']!=runs[1]['run_id']
    assert any(m['content']=='Remember alpha' for _,m in store.messages(runs[1]['run_id']))
    assert all(e['session_id']==conv.session_id for e in store.export_events(runs[1]['run_id']))


def test_usage_partial_and_cached_tokens_not_added_twice(project):
    agent,rid=project.start([final()]);agent.run();store=agent.store
    store.add_event(rid,'model_usage',usage={'prompt_tokens':100,'completion_tokens':20,'prompt_tokens_details':{'cached_tokens':60}})
    value=statistics(store,run_id=rid)
    assert value['input_tokens']==100 and value['output_tokens']==20 and value['usage_status']=='partial'


def test_doctor_problem_and_similar_normal(project):
    agent,rid=project.start([final()]);store=agent.store;sid=store.get_run(rid)['session_id']
    def event(name,result):store.add_event(rid,'tool_result',name=name,result=result,status='done')
    event('read_file',{'ok':False,'error':'missing'})
    assert doctor(store,sid)['findings']==[]
    event('read_file',{'ok':False,'error':'missing'})
    for _ in range(2):event('read_file',{'ok':True,'path':'a','content':'same'})
    assert [f['type'] for f in doctor(store,sid)['findings']]==['repeated_errors']
    event('read_file',{'ok':True,'path':'a','content':'same'})
    findings=doctor(store,sid)['findings']
    assert {f['type'] for f in findings}=={'repeated_errors','repeated_reads'}
    assert all(f['event_ids'] and f['count']>=2 for f in findings)


def test_mcp_real_connection_and_policy(project,tmp_path):
    config=tmp_path/'mcp.json';write_mcp(config,project.ws,tools=['read_data','fail'])
    eval_policy(project.policy)
    store=project.store();rid=Agent.create_run(store,'read via MCP',workspace=project.ws,policy_path=project.policy,
        use_plan=False,mode='auto',mcp_config=config)
    script=[reply(call('r','mcp__data__read_data',path='order.py')),
            reply(call('d','mcp__data__read_data',path='private/secret.txt')),
            reply(call('f','mcp__data__fail')),final()]
    agent=Agent(store,rid,ScriptedLLM(script),out=lambda _:None);agent.run()
    assert store.latest_call(rid,'r')['result']['ok']
    assert store.latest_call(rid,'d')['status']=='denied'
    assert not store.latest_call(rid,'f')['result']['ok']
    events=store.events(rid)
    assert sum(e['kind']=='mcp_call' for e in events)==2
    assert statistics(store,run_id=rid)['mcp_calls']=={'data/read_data':1,'data/fail':1}


def test_mcp_timeout_and_server_root(tmp_path):
    ws=tmp_path/'ws';ws.mkdir();(tmp_path/'outside').write_text('private')
    config=tmp_path/'mcp.json';write_mcp(config,ws,timeout=3)
    entry=json.loads(config.read_text())['servers']['data']
    result=asyncio.run(request(entry,'call','read_data',{'path':'../outside'}))
    assert result['isError']
    with pytest.raises(TimeoutError):
        asyncio.run(request(entry,'call','delay',{'seconds':10}))


def test_mcp_without_allowlist_denied(project,tmp_path):
    config=tmp_path/'mcp.json';write_mcp(config,project.ws)
    store=project.store();rid=Agent.create_run(store,'read',workspace=project.ws,policy_path=project.policy,use_plan=False,mcp_config=config)
    agent=Agent(store,rid,ScriptedLLM([reply(call('x','mcp__data__read_data',path='order.py')),final()]),out=lambda _:None)
    agent.run();assert store.latest_call(rid,'x')['status']=='denied'
    assert not any(e['kind']=='mcp_call' for e in store.events(rid))


def trial_rows(passed=True):
    return [{'case_id':c,'version':v,'trial':n,'outcome_pass':passed,'actions_pass':True,
             'routing_pass_or_na':True,'error':None} for c in UPDATE_CASES for v in ('A','B') for n in (1,2,3)]


def test_update_gate_incomplete_and_bad():
    rows=trial_rows();assert update_decision(rows)[0]
    assert not update_decision(rows[:-1])[0]
    rows[-1]['outcome_pass']=False;assert not update_decision(rows)[0]


def test_market_search_install_refresh_update_and_rollback(tmp_path):
    source=tmp_path/'catalog.json';shutil.copy(REPO/'market/catalog.json',source)
    root=tmp_path/'skills';market=Market(source,root)
    assert any(p['name']=='project-report' for p in market.search('report'))
    assert set(market.refresh()['new'])=={'investigate-test-failure','project-report','weekly-study-plan','summarize-changelog'} and market.refresh()['new']==[]
    for name in ('investigate-test-failure','project-report','weekly-study-plan'):market.install(name)
    market.install('summarize-changelog')
    assert 'summarize-changelog' in Skills(root).items
    old=(root/'project-report/SKILL.md').read_text()
    catalog=json.loads(source.read_text());pkg=next(p for p in catalog['packages'] if p['name']=='project-report')
    pkg['version']='1.1.0';pkg['skill_md']+='\nCheck the saved report before finishing.\n';pkg['sha256']=hashlib.sha256(pkg['skill_md'].encode()).hexdigest()
    source.write_text(json.dumps(catalog));assert market.refresh()['updates']==['project-report']
    def fake(output,**kw):
        assert kw['skills_a']!=kw['skills_b'];Path(output).mkdir();return {'rows':trial_rows()}
    result=market.update('project-report',tmp_path/'eval',evaluator=fake)
    assert result['applied'] and (root/'project-report/SKILL.md').read_text()!=old
    assert market.rollback('project-report')['version']=='1.0.0'
    assert (root/'project-report/SKILL.md').read_text()==old
    def bad(output,**kw):Path(output).mkdir();return {'rows':trial_rows(False)}
    assert not market.update('project-report',tmp_path/'bad-eval',evaluator=bad)['applied']
    assert (root/'project-report/SKILL.md').read_text()==old


def test_market_integrity_and_local_changes(tmp_path):
    source=tmp_path/'catalog.json';shutil.copy(REPO/'market/catalog.json',source)
    market=Market(source,tmp_path/'skills');market.install('project-report')
    catalog=json.loads(source.read_text());catalog['packages'][0]['sha256']='bad';source.write_text(json.dumps(catalog))
    with pytest.raises(ValueError,match='integrity'):market.search()


def test_secrets_redacted_before_storage(project,monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY','secret-key-example')
    agent,rid=project.start([final()]);agent.store.add_event(rid,'test',api_key='arbitrary',message='secret-key-example')
    assert 'secret-key-example' not in str(agent.store.events(rid))
    assert 'arbitrary' not in str(agent.store.events(rid))


def test_legacy_runs_are_migrated_to_sessions(project):
    agent,rid=project.start([final()]);agent.store.conn.execute('UPDATE runs SET session_id=NULL WHERE run_id=?',(rid,))
    agent.store.close()
    store=project.store()
    assert store.get_run(rid)['session_id']==rid
    assert store.session_runs(rid)[0]['run_id']==rid
    store.close()


def test_empty_model_response_does_not_finish_run(project):
    agent,rid=project.start([{'content':'','tool_calls':[]},final('Actual answer')])
    assert agent.run()=='finished'
    assert agent.store.get_run(rid)['budget_used']['model_requests']==2
    assert any(e['kind']=='model_response_error' for e in agent.store.events(rid))


def test_ollama_adapter_preserves_system_context_and_empty_content_tool_calls(monkeypatch):
    import httpx
    from agent.llm import OllamaChatClient
    captured={}
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'message':{'content':'','tool_calls':[{'function':{'name':'load_skill','arguments':{'skill_name':'project-report'}}}]},'prompt_eval_count':15,'eval_count':8}
    def post(url,**kwargs):captured.update(kwargs['json']);return Response()
    monkeypatch.setattr(httpx,'post',post)
    result=OllamaChatClient().chat([{'role':'system','content':'runtime policy'},
        {'role':'system','content':'skill names only'},{'role':'user','content':'task'}],[])
    systems=[m for m in captured['messages'] if m['role']=='system']
    assert len(systems)==1 and 'runtime policy' in systems[0]['content'] and 'skill names only' in systems[0]['content']
    assert result['tool_calls'][0]['function']['name']=='load_skill'
    assert result['usage']=={'prompt_tokens':15,'completion_tokens':8}
