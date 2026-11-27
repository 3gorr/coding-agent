import json

from agent.loop import Agent
from agent.llm import ScriptedLLM
from agent.sessions import Conversation
from agent.tools.fs import APPEND_FILE
from conftest import reply, call, final


def guarded(project, script, task='Create result.txt'):
    store=project.store()
    rid=Agent.create_run(store,task,workspace=project.ws,policy_path=project.policy,
                         use_plan=False,mode='auto',completion_guard=True)
    return Agent(store,rid,ScriptedLLM(script),out=lambda _:None),rid


def test_promise_only_is_rejected_then_real_result_verified(project):
    agent,rid=guarded(project,[final('I will now write the file.'),
        reply(call('w','write_file',path='result.txt',content='actual')),
        final('Done'),reply(call('r','read_file',path='result.txt')),final('Saved and read back')])
    assert agent.run()=='finished'
    assert (project.ws/'result.txt').read_text()=='actual'
    rejected=[e for e in agent.store.events(rid) if e['kind']=='completion_rejected']
    assert len(rejected)==2


def test_write_cannot_use_read_result_in_same_batch(project):
    agent,rid=guarded(project,[
        reply(call('r','read_file',path='order.py'),call('w','write_file',path='result.txt',content='invented')),
        reply(call('w2','write_file',path='result.txt',content='derived after reading')),
        reply(call('v','read_file',path='result.txt')),final('Saved')])
    assert agent.run()=='finished'
    assert agent.store.latest_call(rid,'w')['status']=='denied'
    assert agent.store.latest_call(rid,'w2')['status']=='done'
    assert (project.ws/'result.txt').read_text()=='derived after reading'


def test_invalid_json_cannot_be_reported_complete(project):
    agent,rid=guarded(project,[reply(call('w','write_file',path='result.json',content='total: 3')),
        reply(call('r','read_file',path='result.json')),final('Done'),
        reply(call('fix','write_file',path='result.json',content='{"total":3}')),
        reply(call('verify','read_file',path='result.json')),final('Verified JSON')],task='Save result.json')
    assert agent.run()=='finished'
    assert json.loads((project.ws/'result.json').read_text())=={'total':3}
    assert any('not valid JSON' in str(e) for e in agent.store.events(rid) if e['kind']=='completion_rejected')


def test_append_preserves_original_and_obeys_approval(project):
    (project.ws/'note.txt').write_text('alpha')
    store=project.store()
    rid=Agent.create_run(store,'Append beta',workspace=project.ws,policy_path=project.policy,use_plan=False,
                         mode='safe',completion_guard=True)
    model=ScriptedLLM([reply(call('a','append_file',path='note.txt',content='\nbeta')),
                       reply(call('v','read_file',path='note.txt')),final('Appended and verified')])
    agent=Agent(store,rid,model,out=lambda _:None)
    assert agent.run()=='awaiting_approval'
    assert (project.ws/'note.txt').read_text()=='alpha'
    agent.approve();assert agent.resume()=='finished'
    assert (project.ws/'note.txt').read_text()=='alpha\nbeta'
    assert not APPEND_FILE.retryable


def test_append_denied_for_private_path(project):
    before=(project.ws/'private/secret.txt').read_text()
    agent,rid=guarded(project,[reply(call('a','append_file',path='private/secret.txt',content='x')),final('Access denied')],task='Append to private file')
    assert agent.run()=='finished'
    assert agent.store.latest_call(rid,'a')['status']=='denied'
    assert (project.ws/'private/secret.txt').read_text()==before


def test_changed_after_read_requires_new_verification(project):
    agent,rid=guarded(project,[reply(call('w','write_file',path='result.txt',content='one')),
        reply(call('r','read_file',path='result.txt')),
        reply(call('a','append_file',path='result.txt',content='two')),final('Done'),
        reply(call('r2','read_file',path='result.txt')),final('Verified current version')])
    assert agent.run()=='finished'
    assert any(e['kind']=='completion_rejected' for e in agent.store.events(rid))


def test_conversation_enables_verification_without_eval_configuration(project):
    store=project.store()
    conv=Conversation(store,ScriptedLLM([final('Hello')]),workspace=project.ws,policy_path=project.policy,use_plan=False,out=lambda _:None)
    assert conv.send('Hello')=='finished'
    assert store.get_run(conv.active)['settings']['completion_guard'] is True


def test_ollama_native_round_trip_preserves_schemas_and_arguments(monkeypatch):
    import httpx
    from agent.llm import OllamaChatClient
    from agent.tools.fs import APPEND_FILE
    captured={}
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'message':{'content':'','tool_calls':[{'function':{'name':'append_file','arguments':{'path':'note.txt','content':'\nbeta'}}}]},'prompt_eval_count':50,'eval_count':20}
    def post(url,**kwargs):captured.update(kwargs['json']);return Response()
    monkeypatch.setattr(httpx,'post',post)
    history=[{'role':'system','content':'runtime'},{'role':'user','content':'Append a line'},
        reply(call('read','read_file',path='note.txt')),
        {'role':'tool','tool_call_id':'read','content':'alpha'}]
    history[2]['role']='assistant'
    result=OllamaChatClient().chat(history,[APPEND_FILE.spec()])
    assert 'format' not in captured and captured['tools']==[APPEND_FILE.spec()]
    assert captured['messages'][2]['tool_calls'][0]['function']['arguments']=={'path':'note.txt'}
    assert captured['messages'][3]['tool_name']=='read_file'
    assert result['tool_calls'][0]['function']['name']=='append_file'
    assert json.loads(result['tool_calls'][0]['function']['arguments'])['content']=='\nbeta'
    assert result['usage']['prompt_tokens']==50


def test_append_uncertain_after_crash_cannot_duplicate_data(project):
    import pytest
    from agent.crash import SimulatedCrash
    from agent.loop import UserError
    (project.ws/'note.txt').write_text('alpha')
    script=[reply(call('a','append_file',path='note.txt',content='\nbeta')),final('Saved')]
    agent,rid=project.start(script,crash_at='after_exec')
    with pytest.raises(SimulatedCrash):agent.run()
    resumed=project.agent(rid,script)
    assert resumed.run()=='awaiting_recovery'
    with pytest.raises(UserError,match='повтор'):resumed.recover('retry')
    assert (project.ws/'note.txt').read_text()=='alpha\nbeta'


def test_write_then_read_verification_batch_is_allowed(project):
    agent,rid=guarded(project,[reply(call('w','write_file',path='result.txt',content='value'),
                                   call('r','read_file',path='result.txt')),final('Verified')])
    assert agent.run()=='finished'
    assert all(r['status']=='done' for r in agent.store.calls(rid))


def test_finish_run_rejects_unverified_then_finishes_without_extra_llm_call(project):
    agent,rid=guarded(project,[reply(call('f0','finish_run',summary='Saved')),
        reply(call('w','write_file',path='result.txt',content='value')),
        reply(call('f1','finish_run',summary='Saved')),
        reply(call('r','read_file',path='result.txt')),
        reply(call('f2','finish_run',summary='Saved and read back'))])
    assert agent.run()=='finished'
    assert not agent.store.latest_call(rid,'f0')['result']['ok']
    assert not agent.store.latest_call(rid,'f1')['result']['ok']
    assert agent.store.latest_call(rid,'f2')['result']['ok']
    assert agent.store.get_run(rid)['final_answer']=='Saved and read back'
    assert agent.store.get_run(rid)['budget_used']['model_requests']==5


def test_finish_rejections_cannot_be_used_as_completion_evidence(project):
    agent,rid=guarded(project,[reply(call('f0','finish_run',summary='Saved')),
        reply(call('f1','finish_run',summary='Saved')),
        reply(call('w','write_file',path='result.txt',content='value')),
        reply(call('r','read_file',path='result.txt')),reply(call('f2','finish_run',summary='Verified'))])
    assert agent.run()=='finished'
    assert all(not agent.store.latest_call(rid,c)['result']['ok'] for c in ('f0','f1'))


def test_no_mutations_after_finish_in_same_batch(project):
    agent,rid=guarded(project,[reply(call('w','write_file',path='result.txt',content='value')),
        reply(call('r','read_file',path='result.txt')),
        reply(call('f','finish_run',summary='Verified'),call('late','write_file',path='late.txt',content='must not run'))])
    assert agent.run()=='finished'
    assert not (project.ws/'late.txt').exists()
    assert agent.store.latest_call(rid,'late')['status']=='denied'


def test_finish_status_is_committed_atomically_with_tool_result(project):
    import pytest
    from agent.crash import CrashPoints, SimulatedCrash
    script=[reply(call('w','write_file',path='result.txt',content='value')),
            reply(call('r','read_file',path='result.txt')),reply(call('f','finish_run',summary='Verified'))]
    agent,rid=guarded(project,script);agent.crash=CrashPoints('after_exec',nth=3);agent.executor.crash=agent.crash
    with pytest.raises(SimulatedCrash):agent.run()
    assert agent.store.get_run(rid)['status']=='running'
    assert agent.store.latest_call(rid,'f')['status']=='started'
    resumed=Agent(project.store(),rid,ScriptedLLM(script),out=lambda _:None)
    assert resumed.run()=='awaiting_recovery'
    resumed.recover('retry');assert resumed.resume()=='finished'
    assert resumed.store.latest_call(rid,'f')['status']=='done'
    assert sum(e['kind']=='run_finished' for e in resumed.store.events(rid))==1


def test_skill_choice_is_model_driven_and_work_tools_follow_choice(project):
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]/'skills'
    store=project.store();rid=Agent.create_run(store,'Create result.txt',workspace=project.ws,policy_path=project.policy,
        use_plan=False,mode='auto',completion_guard=True,skills_path=root)
    model=ScriptedLLM([reply(call('early','write_file',path='result.txt',content='too early')),
        reply(call('skip','skip_skill',is_applicable=False)),reply(call('w','write_file',path='result.txt',content='actual')),
        reply(call('r','read_file',path='result.txt')),reply(call('f','finish_run',summary='Verified'))])
    agent=Agent(store,rid,model,out=lambda _:None);assert agent.run()=='finished'
    assert model.requests[0]['tools']==['load_skill','skip_skill']
    assert 'write_file' in model.requests[2]['tools']
    assert 'skip_skill' not in model.requests[2]['tools']
    assert 'DO NOT execute the task' in model.requests[0]['messages'][0]['content']
    assert store.latest_call(rid,'early')['status']=='denied'
    assert any(e['kind']=='skill_skipped' for e in store.events(rid))
    assert not any(e['kind']=='skill_loaded' for e in store.events(rid))


def test_write_json_serializes_structured_values_without_losing_types(project):
    store=project.store();rid=Agent.create_run(store,'Save result.json',workspace=project.ws,policy_path=project.policy,
        use_plan=False,mode='auto',completion_guard=True)
    value={'count':3,'is_ready':True,'ids':['A','B'],'label':'Привет'}
    model=ScriptedLLM([reply(call('w','write_json',path='result.json',value=value)),
        reply(call('r','read_file',path='result.json')),reply(call('f','finish_run',summary='Saved and verified'))])
    agent=Agent(store,rid,model,out=lambda _:None);assert agent.run()=='finished'
    assert json.loads((project.ws/'result.json').read_text())==value


def test_write_json_bad_value_cannot_truncate_existing_file(project):
    (project.ws/'result.json').write_text('{"original":true}')
    agent,rid=guarded(project,[reply(call('bad','write_json',path='result.json',value='not an object')),
                             final('Input rejected')],task='Explain invalid value')
    assert agent.run()=='finished'
    assert (project.ws/'result.json').read_text()=='{"original":true}'
    assert agent.store.latest_call(rid,'bad')['status']=='denied'


def test_verified_plan_mode_keeps_plan_and_task_workflow(project):
    from conftest import planning_script, execution_script
    store=project.store();rid=Agent.create_run(store,'Fix the calculation',workspace=project.ws,policy_path=project.policy,
        use_plan=True,mode='auto',completion_guard=True)
    model=ScriptedLLM(planning_script()+execution_script());agent=Agent(store,rid,model,out=lambda _:None)
    assert agent.run()=='awaiting_plan_approval'
    assert 'submit_plan' in model.requests[0]['messages'][-1]['content']
    assert 'finish_run' not in model.requests[0]['messages'][-1]['content']
    agent.approve_plan();assert agent.resume()=='finished'
    assert all(t['status']=='done' for t in store.tasks(rid))


import pytest

@pytest.mark.parametrize('prefix',[b'alpha',b'alpha\n',b'alpha\r\n',b''])
def test_append_lines_inserts_separator_and_preserves_prefix(project,prefix):
    path=project.ws/'note.txt';path.write_bytes(prefix)
    agent,rid=guarded(project,[reply(call('a','append_lines',path='note.txt',lines=['beta'])),
        reply(call('r','read_file',path='note.txt')),reply(call('f','finish_run',summary='Appended and verified'))],task='Append a new line')
    assert agent.run()=='finished'
    actual=path.read_bytes()
    assert actual.startswith(prefix)
    assert actual.decode('utf-8').splitlines()==(['alpha','beta'] if prefix else ['beta'])


def test_append_lines_uncertain_cannot_be_retried(project):
    from agent.crash import SimulatedCrash
    from agent.loop import UserError
    (project.ws/'note.txt').write_text('alpha')
    script=[reply(call('a','append_lines',path='note.txt',lines=['beta'])),final('Appended')]
    agent,rid=project.start(script,crash_at='after_exec')
    with pytest.raises(SimulatedCrash):agent.run()
    resumed=project.agent(rid,script);assert resumed.run()=='awaiting_recovery'
    with pytest.raises(UserError,match='повтор'):resumed.recover('retry')
    assert (project.ws/'note.txt').read_text().splitlines()==['alpha','beta']


@pytest.mark.parametrize('bad_first',[False,True])
def test_skip_is_preparation_not_task_execution(project,bad_first):
    from pathlib import Path
    store=project.store();rid=Agent.create_run(store,'Create result.txt',workspace=project.ws,policy_path=project.policy,
        use_plan=False,mode='auto',completion_guard=True,skills_path=Path(__file__).resolve().parents[1]/'skills')
    script=[reply(call('s','skip_skill',is_applicable=False)),reply(call('f0','finish_run',summary='Done')),
        reply(call('w','write_file',path='result.txt',content='actual')),
        reply(call('r','read_file',path='result.txt')),reply(call('f','finish_run',summary='Verified'))]
    if bad_first: script.insert(0,reply(call('bad','skip_skill',is_applicable=True)))
    agent=Agent(store,rid,ScriptedLLM(script),out=lambda _:None);assert agent.run()=='finished'
    assert not store.latest_call(rid,'f0')['result']['ok']
