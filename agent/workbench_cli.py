import argparse
import json
import sys
import time
from pathlib import Path

from .evals import run_suite, write_mcp
from .llm import configured_client
from .market import Market
from .sessions import Conversation
from .store import Store
from .telemetry import doctor, statistics

COMMANDS = {'chat', 'gui', 'eval', 'doctor', 'stats', 'events', 'market', 'setup'}


def parser():
    p=argparse.ArgumentParser(prog='python -m agent');sub=p.add_subparsers(dest='command',required=True)
    for command in ('chat','gui'):
        c=sub.add_parser(command)
        c.add_argument('--db',default='.agent/runs.db');c.add_argument('--session')
        c.add_argument('--workspace',default='workspace');c.add_argument('--policy',default='config/policy.json')
        c.add_argument('--skills',default='skills');c.add_argument('--no-skills',action='store_true')
        c.add_argument('--mcp',default='config/mcp.json');c.add_argument('--mode',choices=['safe','auto'],default='safe')
        c.add_argument('--market',default='market/catalog.json');c.add_argument('--plan',action='store_true');c.add_argument('--model');c.add_argument('--base-url')
        if command=='gui': c.add_argument('--screenshot',help=argparse.SUPPRESS)
    e=sub.add_parser('eval');e.add_argument('--output',default=None);e.add_argument('--skills',default='skills')
    e.add_argument('--resume',action='store_true');e.add_argument('--cases',nargs='+');e.add_argument('--trials',type=int,default=3)
    for command in ('doctor','stats','events'):
        c=sub.add_parser(command);c.add_argument('session_id');c.add_argument('--db',default='.agent/runs.db')
    m=sub.add_parser('market');m.add_argument('action',choices=['search','refresh','install','adopt','update','rollback','watch','configure'])
    m.add_argument('name',nargs='?',default='');m.add_argument('--source',default='market/catalog.json')
    m.add_argument('--skills',default='skills');m.add_argument('--output',default='artifacts/updates')
    m.add_argument('--check-enabled',action=argparse.BooleanOptionalAction,default=True);m.add_argument('--auto-update',action=argparse.BooleanOptionalAction,default=False)
    m.add_argument('--interval',type=int,default=60);m.add_argument('--once',action='store_true')
    s=sub.add_parser('setup');s.add_argument('--workspace',default='workspace');s.add_argument('--mcp',default='config/mcp.json')
    return p


def main(argv):
    args=parser().parse_args(argv)
    try:
        if args.command=='setup':
            write_mcp(Path(args.mcp),Path(args.workspace));print('MCP configuration saved:',args.mcp);return 0
        if args.command=='gui':
            from .gui import launch
            return launch(args)
        if args.command=='eval':
            result=run_suite(args.output or 'artifacts/eval-'+str(time.time_ns()),skills_b=args.skills,cases=args.cases,trials=args.trials,resume=args.resume)
            print('Saved:',result['output']);return 0
        if args.command=='market':
            market=Market(args.source,args.skills)
            if args.action=='configure':result=market.configure(check_enabled=args.check_enabled,auto_update=args.auto_update)
            elif args.action=='search':result=market.search(args.name)
            elif args.action=='refresh':result=market.refresh()
            elif args.action=='install':result=market.install(args.name)
            elif args.action=='adopt':result=market.adopt()
            elif args.action=='rollback':result=market.rollback(args.name)
            elif args.action=='update':result=market.update(args.name,Path(args.output)/(args.name+'-'+str(time.time_ns())))
            else:result=market.watch(args.output,interval=args.interval,once=args.once)
            print(json.dumps(result,ensure_ascii=False,indent=2));return 0
        store=Store(args.db)
        try:
            if args.command=='doctor':print(json.dumps(doctor(store,args.session_id),ensure_ascii=False,indent=2));return 0
            if args.command=='stats':print(json.dumps(statistics(store,args.session_id),ensure_ascii=False,indent=2));return 0
            if args.command=='events':
                for r in store.session_runs(args.session_id):
                    for e in store.export_events(r['run_id']):print(json.dumps(e,ensure_ascii=False))
                return 0
            conv=Conversation(store,configured_client(args.model,args.base_url),session_id=args.session,
                workspace=args.workspace,policy_path=args.policy,mode=args.mode,use_plan=args.plan,
                skills_path=None if args.no_skills else args.skills,market_source=args.market,mcp_config=args.mcp if Path(args.mcp).exists() else None)
            print('session_id:',conv.session_id)
            print('/exit /stats /doctor /events /approve /deny reason /plan-approve /plan-deny reason /resume /retry /fail /abort')
            while True:
                try:text=input('you> ').strip()
                except (EOFError,KeyboardInterrupt):break
                if not text:continue
                if text=='/exit':break
                try:
                    if text in ('/stats','/doctor'):
                        print(json.dumps(conv.stats() if text=='/stats' else conv.diagnose(),ensure_ascii=False,indent=2))
                    elif text=='/events':
                        for r in store.session_runs(conv.session_id):
                            for e in store.export_events(r['run_id']):print(json.dumps(e,ensure_ascii=False))
                    elif text.startswith('/'):
                        action,_,reason=text[1:].partition(' ');conv.action(action,reason or 'user decision')
                    else:conv.send(text)
                except Exception as exc:print('Error:',type(exc).__name__,str(exc))
        finally:store.close()
        return 0
    except Exception as exc:
        from .redact import redact
        print(redact(f'Error: {type(exc).__name__}: {exc}'),file=sys.stderr);return 1
