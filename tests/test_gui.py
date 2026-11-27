"""Functional Qt smoke: a UI message reaches the actual Agent runtime in a worker."""
import argparse
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import time
from pathlib import Path
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from agent.llm import ScriptedLLM
from agent.store import Store
from conftest import reply, call, final


def test_gui_chat_settings_and_diagnostics(project,monkeypatch):
    from agent import gui
    app=QApplication.instance() or QApplication([])
    model=ScriptedLLM([reply(call('skip','skip_skill',is_applicable=False)),reply(call('w','write_file',path='note.txt',content='alpha')),reply(call('r','read_file',path='note.txt')),final('Saved alpha')])
    monkeypatch.setattr(gui,'configured_client',lambda *a:model)
    args=argparse.Namespace(db=str(project.db),session=None,workspace=str(project.ws),policy=str(project.policy),
        skills=str(Path(__file__).resolve().parents[1]/'skills'),mcp=str(project.root/'missing.json'),
        model='test',base_url='http://localhost:11434/v1',mode='auto',no_skills=False,plan=False)
    window=gui.Window(args)
    window.message.setText('Write alpha to note.txt');window.send()
    deadline=time.monotonic()+10
    while window.busy and time.monotonic()<deadline:
        app.processEvents();time.sleep(.01)
    assert not window.busy and window.sid
    assert (project.ws/'note.txt').read_text()=='alpha'
    assert 'Saved alpha' in window.transcript.toPlainText()
    window.refresh_stats();assert 'tool_calls' in window.stats_view.toPlainText()
    window.diagnose();assert 'findings' in window.doctor_view.toPlainText()
    window.refresh_events();assert 'tool_result' in window.events_view.toPlainText()
    window.close()


def test_gui_individual_skills_market_settings_mcp_and_saved_history(project,monkeypatch):
    import json,shutil
    from agent import gui
    monkeypatch.chdir(project.root)
    repo=Path(__file__).resolve().parents[1]
    root=project.root/'skills';shutil.copytree(repo/'skills',root,ignore=shutil.ignore_patterns('.market'))
    source=project.root/'catalog.json';shutil.copyfile(repo/'market/catalog.json',source)
    args=argparse.Namespace(db=str(project.db),session=None,workspace=str(project.ws),policy=str(project.policy),
        skills=str(root),mcp=str(project.root/'mcp.json'),model='test',base_url='http://localhost:11434/v1',
        mode='safe',no_skills=False,plan=False)
    app=QApplication.instance() or QApplication([])
    window=gui.Window(args);window.timer.stop()
    window.fields['market'].setText(str(source))
    window.skill_choice.setCurrentText('project-report');window.toggle_skill(False)
    assert 'project-report' in __import__('agent.skills',fromlist=['Skills']).Skills(root).disabled
    window.market_check.setChecked(False);window.auto_update.setChecked(True);window.save_market_settings()
    window.mcp_editor.setPlainText('{"servers":{}}');window.save_mcp()
    assert json.loads(Path(args.mcp).read_text())=={'servers':{}}
    window.skill_choice.setCurrentText('project-report');window.toggle_skill(True)
    restored=gui.Window(args);restored.timer.stop()
    assert not restored.market_check.isChecked() and restored.auto_update.isChecked()
    assert restored.fields['market'].text()==str(source)
    assert 'project-report' in __import__('agent.skills',fromlist=['Skills']).Skills(root).items
    window.close();restored.close()


def test_gui_checks_market_automatically_on_timer(project,monkeypatch):
    import json,shutil
    from agent import gui
    monkeypatch.chdir(project.root)
    repo=Path(__file__).resolve().parents[1]
    source=project.root/'market/catalog.json';source.parent.mkdir()
    shutil.copyfile(repo/'market/catalog.json',source)
    args=argparse.Namespace(db=str(project.db),session=None,workspace=str(project.ws),policy=str(project.policy),
        skills=str(project.root/'skills'),mcp=str(project.root/'mcp.json'),model='test',
        base_url='http://localhost:11434/v1',mode='safe',no_skills=False,plan=False)
    app=QApplication.instance() or QApplication([])
    window=gui.Window(args);window.timer.setInterval(50)
    deadline=time.monotonic()+.5
    while time.monotonic()<deadline:
        app.processEvents();time.sleep(.005)
    window.timer.stop()
    while window.busy:
        app.processEvents();time.sleep(.005)
    events=[json.loads(line) for line in (project.root/'skills/.market/events.jsonl').read_text().splitlines()]
    refresh=[e for e in events if e['type']=='catalog_refreshed']
    assert len(refresh)>=2 and len(refresh[0]['new'])==4 and all(not e['new'] for e in refresh[1:])
    assert not (project.root/'skills/project-report').exists()  # news is not bulk installation
    window.close()
