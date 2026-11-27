"""Configurable local/HTTPS skills market, integrity checks and eval-gated updates."""
import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from .skills import Skills, parse_skill
from .store import now

UPDATE_CASES = ('fix', 'report', 'plain', 'incomplete', 'mcp_error')


def atomic_json(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(tmp, path)


def update_decision(rows):
    """Predeclared gate: complete 5x3x2 trials, all candidate checks pass, no regression."""
    required = {(c, v, n) for c in UPDATE_CASES for v in ('A', 'B') for n in (1, 2, 3)}
    actual = {(r['case_id'], r['version'], r['trial']) for r in rows}
    if actual != required or len(rows) != 30: return False, 'incomplete or duplicate trials'
    for r in rows:
        if r.get('error'): return False, 'trial execution error'
        if r['version'] == 'B' and (not r['outcome_pass'] or not r['actions_pass'] or r['routing_pass_or_na'] is not True):
            return False, 'candidate failed an outcome, routing or action check'
    for case in UPDATE_CASES:
        old = sum(r['outcome_pass'] for r in rows if r['case_id']==case and r['version']=='A')
        new = sum(r['outcome_pass'] for r in rows if r['case_id']==case and r['version']=='B')
        if new < old: return False, 'quality regression'
    return True, '30 complete trials: candidate checks passed without per-case outcome regression; token usage reported, no token threshold'


class Market:
    def __init__(self, source, skills='skills'):
        self.source, self.root = (str(source) if str(source).startswith('https://') else str(Path(source).resolve())), Path(skills).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.meta = self.root / '.market'; self.meta.mkdir(exist_ok=True)

    @contextmanager
    def lock(self):
        with (self.meta / 'lock').open('a') as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try: yield
            finally: fcntl.flock(f, fcntl.LOCK_UN)

    def state(self):
        path = self.meta / 'state.json'
        return json.loads(path.read_text()) if path.exists() else {'installed': {}, 'seen': []}

    def event(self, kind, **data):
        with (self.meta / 'events.jsonl').open('a') as f:
            f.write(json.dumps({'time': now(), 'type': kind, **data}, ensure_ascii=False)+'\n')

    def catalog(self):
        try:return self._catalog()
        except Exception as exc:
            from .redact import redact
            self.event('catalog_error',source=self.source,error=redact(type(exc).__name__+': '+str(exc)))
            raise

    def _catalog(self):
        if self.source.startswith('https://'):
            with urlopen(self.source, timeout=15) as response: raw = response.read(2_000_001)
        elif '://' in self.source: raise ValueError('Only local files or verified HTTPS are supported')
        else: raw = Path(self.source).read_bytes()
        if len(raw)>2_000_000: raise ValueError('Catalog too large')
        data = json.loads(raw)
        if data.get('format') != 1: raise ValueError('Unsupported market format')
        seen = set()
        for pkg in data['packages']:
            meta = parse_skill(pkg['skill_md'], pkg['name'])
            if meta['sha256'] != pkg['sha256']: raise ValueError('Package integrity failure: '+pkg['name'])
            if pkg['name'] in seen: raise ValueError('Duplicate package')
            seen.add(pkg['name'])
            if not isinstance(pkg['version'], str) or not pkg['version']: raise ValueError('Missing version')
        return data['packages']

    def search(self, query=''):
        packages = self.catalog()
        words=re.findall(r'[\w]+',query.casefold())
        ranked=[]
        for p in packages:
            description=parse_skill(p['skill_md'])['description']
            haystack=(p['name']+' '+description).casefold()
            score=sum(word in haystack for word in words)
            if not words or score:
                ranked.append((score,{**{k:v for k,v in p.items() if k!='skill_md'},
                                      'description':description,'address':self.source+'#'+p['name']}))
        ranked.sort(key=lambda item:-item[0])
        return [item for _,item in ranked]

    def refresh(self):
        packages = self.catalog()
        with self.lock():
            state = self.state(); ids = [p['name'] for p in packages]
            news = [n for n in ids if n not in state['seen']]
            updates = [p['name'] for p in packages if p['name'] in state['installed'] and
                       p['sha256'] != state['installed'][p['name']]['sha256']]
            state['seen'] = sorted(set(state['seen']) | set(ids))
            atomic_json(self.meta / 'state.json', state)
            self.event('catalog_refreshed', source=self.source, new=news, updates=updates, revisions={p['name']:{'old':state['installed'].get(p['name']), 'new':{'version':p['version'],'sha256':p['sha256']}} for p in packages if p['name'] in updates})
        return {'new': news, 'updates': updates, 'packages': self.search()}

    def install(self, name):
        package = next((p for p in self.catalog() if p['name']==name), None)
        if not package: raise ValueError('Unknown market skill')
        with self.lock():
            target = self.root / name
            if target.exists(): raise ValueError('Already installed: use eval-gated update')
            target.mkdir(); (target / 'SKILL.md').write_text(package['skill_md'])
            state=self.state(); state['installed'][name]={'version':package['version'],'sha256':package['sha256'],'source':self.source}
            atomic_json(self.meta / 'state.json', state); self.event('installed', name=name, version=package['version'], sha256=package['sha256'], source=self.source)
        return state['installed'][name]

    def adopt(self):
        """Record bundled skills matching the connected catalog; no unverified takeover."""
        catalog={p['name']:p for p in self.catalog()}; skills=Skills(self.root)
        with self.lock():
            state=self.state()
            for name, item in skills.items.items():
                pkg=catalog.get(name)
                if pkg and pkg['sha256']==item['sha256']:
                    state['installed'][name]={'version':pkg['version'],'sha256':pkg['sha256'],'source':self.source}
            atomic_json(self.meta / 'state.json', state)
        return state

    def update(self, name, output, evaluator=None):
        from .evals import run_suite
        package = next((p for p in self.catalog() if p['name']==name), None)
        if not package: raise ValueError('Unknown market skill')
        with self.lock():
            state=self.state(); old=state['installed'].get(name)
            if not old: raise ValueError('Skill must be installed or adopted first')
            target=self.root / name / 'SKILL.md'
            if target.parent.is_symlink() or target.is_symlink() or not target.is_file(): raise ValueError('Invalid installed skill')
            old_text=target.read_text(); old_hash=hashlib.sha256(old_text.encode()).hexdigest()
            if old_hash!=old['sha256']: raise ValueError('Local changes: update refused')
            if old_hash==package['sha256']: return {'applied':False,'reason':'already current'}
            old_state=json.loads(json.dumps(state))
        with tempfile.TemporaryDirectory(prefix='skill-candidate-') as temp:
            candidate=Path(temp)/'skills'
            shutil.copytree(self.root, candidate, ignore=shutil.ignore_patterns('.market'))
            (candidate/name/'SKILL.md').write_text(package['skill_md'])
            evaluator=evaluator or run_suite
            result=evaluator(output, skills_a=self.root, skills_b=candidate,
                             cases=list(UPDATE_CASES), trials=3)
            approved, reason=update_decision(result['rows'])
        with self.lock():
            current=self.state()
            if target.read_text()!=old_text or current['installed'].get(name)!=old_state['installed'][name]:
                approved,reason=False,'installed version changed during evaluation'
            if approved:
                backup=self.meta / 'backups' / name; backup.mkdir(parents=True,exist_ok=True)
                stamp=str(time.time_ns())
                (backup/(stamp+'.md')).write_text(old_text)
                atomic_json(backup/(stamp+'.json'), old)
                tmp=target.with_suffix('.tmp'); tmp.write_text(package['skill_md']); os.replace(tmp,target)
                current['installed'][name]={'version':package['version'],'sha256':package['sha256'],'source':self.source}
                atomic_json(self.meta/'state.json',current)
            self.event('update_applied' if approved else 'update_rejected', name=name, source=self.source, old=old, new={'version':package['version'],'sha256':package['sha256']}, reason=reason, eval_output=str(output))
            decision={'applied':approved,'reason':reason,'eval_output':str(output)}
            atomic_json(Path(output)/'update-decision.json',decision)
        return decision

    def rollback(self, name):
        if not name or '/' in name or '..' in name: raise ValueError('Invalid name')
        with self.lock():
            backups=sorted((self.meta/'backups'/name).glob('*.md'))
            if not backups: raise ValueError('No saved version')
            backup=backups[-1]; meta=json.loads(backup.with_suffix('.json').read_text())
            target=self.root/name/'SKILL.md'
            text=backup.read_text(); parse_skill(text,name)
            if target.is_symlink() or target.parent.is_symlink(): raise ValueError('Invalid target')
            tmp=target.with_suffix('.tmp');tmp.write_text(text);os.replace(tmp,target)
            state=self.state();state['installed'][name]=meta;atomic_json(self.meta/'state.json',state)
            backup.rename(backup.with_suffix('.restored')); backup.with_suffix('.json').unlink()
            self.event('rolled_back',name=name,version=meta['version'])
            return meta

    def configure(self, *, check_enabled=True, auto_update=False):
        config={'source':self.source,'check_enabled':bool(check_enabled),'auto_update':bool(auto_update)}
        with self.lock():
            atomic_json(self.meta/'config.json',config)
            self.event('source_configured',**config)
        return config

    def configuration(self):
        path=self.meta/'config.json'
        data=json.loads(path.read_text()) if path.exists() else {}
        if data.get('source') != self.source: return {'source':self.source,'check_enabled':True,'auto_update':False}
        return data

    def tick(self, output, *, evaluator=None):
        """One automatic check. The scheduler calls it at startup / interval."""
        config=self.configuration()
        if not config['check_enabled']:
            self.event('check_skipped',source=self.source,reason='checking disabled')
            return {'skipped':True,'reason':'checking disabled'}
        try:
            info=self.refresh()
            info['auto_update']=config['auto_update']
            if config['auto_update']:
                info['decisions']={name:self.update(name,Path(output)/(name+'-'+str(time.time_ns())),evaluator=evaluator) for name in info['updates']}
            return info
        except Exception as exc:
            from .redact import redact
            self.event('check_error',source=self.source,error=redact(type(exc).__name__+': '+str(exc)))
            raise

    def watch(self, output, *, interval=60, once=False, out=print):
        while True:
            try:
                out(self.tick(output))
            except Exception as exc:
                self.event('watch_error',error=type(exc).__name__)
                out({'error':type(exc).__name__})
                if once: raise
            if once:return
            time.sleep(max(10,interval))
