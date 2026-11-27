"""Shared controller for terminal and graphical clients. No replacement runtime."""
from .loop import Agent, UserError
from .telemetry import statistics, doctor


class Conversation:
    def __init__(self, store, llm, *, session_id=None, out=print, **config):
        self.store, self.llm, self.out = store, llm, out
        self.session_id = session_id or store.create_session()
        config.setdefault("completion_guard", True)
        self.config = config
        self.active = None

    def send(self, text):
        runs = self.store.session_runs(self.session_id)
        if runs and runs[-1]['status'] not in ('finished', 'failed', 'budget_exhausted'):
            raise UserError('Resolve the pending run before sending a new task.')
        history = []
        for run in runs:
            history.extend(m for _, m in self.store.messages(run['run_id']) if m['role'] != 'system')
        rid = Agent.create_run(self.store, text, session_id=self.session_id, history=history, **self.config)
        self.active = rid
        return self._agent(rid).run()

    def _agent(self, rid=None):
        if not rid:
            runs = self.store.session_runs(self.session_id)
            if not runs: raise UserError('No active run')
            rid = runs[-1]['run_id']
        self.active = rid
        return Agent(self.store, rid, self.llm, out=self.out)

    def action(self, action, reason='user decision'):
        agent = self._agent()
        if action == 'approve': agent.approve()
        elif action == 'deny': agent.deny(reason=reason)
        elif action == 'plan-approve': agent.approve_plan()
        elif action == 'plan-deny': agent.reject_plan(reason)
        elif action in ('retry', 'fail', 'abort'): agent.recover(action)
        elif action != 'resume': raise UserError('Unknown action')
        return agent.resume()

    def stats(self): return statistics(self.store, self.session_id)
    def diagnose(self): return doctor(self.store, self.session_id)
