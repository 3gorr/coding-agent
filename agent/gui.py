"""Local Qt workbench. All agent execution uses the original Agent runtime."""
import json
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, QTimer, Qt
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QLineEdit, QPushButton, QPlainTextEdit, QTabWidget, QComboBox, QCheckBox,
    QLabel, QSplitter)

from .evals import run_suite
from .llm import configured_client
from .market import Market
from .sessions import Conversation
from .skills import Skills
from .store import Store
from .telemetry import doctor, statistics


class Signals(QObject):
    line=Signal(str)
    done=Signal(object)
    failed=Signal(str)


class Worker(QRunnable):
    def __init__(self, fn):
        super().__init__();self.fn=fn;self.signals=Signals()
    def run(self):
        try:self.signals.done.emit(self.fn(self.signals.line.emit))
        except Exception as exc:
            from .redact import redact
            self.signals.failed.emit(redact(type(exc).__name__+': '+str(exc)))


class Window(QMainWindow):
    def __init__(self,args):
        super().__init__();self.args=args;self.sid=args.session;self.busy=False;self.workers=[]
        self.setWindowTitle('Agent Lab · Skills / MCP / Evals');self.resize(1180,800)
        self.pool=QThreadPool();self.pool.setMaxThreadCount(1)
        central=QWidget();self.setCentralWidget(central);layout=QVBoxLayout(central)
        title=QLabel('AGENT LAB');title.setObjectName('brand');layout.addWidget(title)
        subtitle=QLabel('Диалог · Скиллы · MCP · Evals');layout.addWidget(subtitle)
        header=QHBoxLayout();layout.addLayout(header)
        self.session_label=QLabel('Новая сессия');header.addWidget(self.session_label,1)
        self.sessions=QComboBox();self.sessions.setMinimumWidth(220);header.addWidget(self.sessions)
        self.button(header,'Открыть',self.open_session);self.button(header,'Новая сессия',self.new_session)
        self.state_label=QLabel('Готов к работе');header.addWidget(self.state_label)
        self.tabs=QTabWidget();layout.addWidget(self.tabs,1)
        self.chat=self.page('Диалог');self.transcript=QPlainTextEdit();self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText('Опишите задачу. Агент сам выберет скилл и инструменты.\nПодтверждения появятся в журнале; решения принимаются кнопками ниже.')
        self.chat.addWidget(self.transcript,1)
        row=QHBoxLayout();self.chat.addLayout(row)
        self.message=QLineEdit();self.message.setPlaceholderText('Задача или уточнение по результату…');self.message.returnPressed.connect(self.send)
        row.addWidget(self.message,1);self.button(row,'Отправить',self.send)
        actions=QHBoxLayout();self.chat.addLayout(actions)
        for label,action in [('Разрешить','approve'),('Отказать','deny'),('Утвердить план','plan-approve'),('Отклонить план','plan-deny'),('Продолжить','resume')]:
            self.button(actions,label,lambda checked=False,a=action:self.agent_action(a))
        recovery=QHBoxLayout();self.chat.addLayout(recovery)
        self.reason=QLineEdit();self.reason.setPlaceholderText('Причина отказа / комментарий');recovery.addWidget(self.reason,1)
        for label,action in [('Повтор после сбоя','retry'),('Считать ошибкой','fail'),('Остановить','abort')]:
            self.button(recovery,label,lambda checked=False,a=action:self.agent_action(a))
        settings=self.page('Настройки');form=QFormLayout();settings.addLayout(form)
        self.fields={}
        for key,label,value in [('workspace','Рабочая папка',args.workspace),('policy','Policy',args.policy),
             ('skills','Папка скиллов',args.skills),('mcp','Конфигурация MCP',args.mcp),
             ('model','Модель',args.model or 'qwen2.5:7b'),('base_url','Адрес модели',args.base_url or 'http://localhost:11434/v1'),
             ('market','Источник маркета','market/catalog.json')]:
            field=QLineEdit(value);self.fields[key]=field;form.addRow(label,field)
        self.mode=QComboBox();self.mode.addItems(['safe','auto']);self.mode.setCurrentText(args.mode);form.addRow('Режим',self.mode)
        self.skills_enabled=QCheckBox('Подключать скиллы');self.skills_enabled.setChecked(not args.no_skills);form.addRow(self.skills_enabled)
        self.plan_enabled=QCheckBox('Начинать с утверждения плана');self.plan_enabled.setChecked(args.plan);form.addRow(self.plan_enabled)
        row=QHBoxLayout();settings.addLayout(row);self.button(row,'Сохранить настройки',self.save_settings);self.button(row,'Загрузить настройки',self.load_settings)
        settings.addWidget(QLabel('Ключ модели берётся из OPENAI_API_KEY и не сохраняется в настройках.\nИзменения применяются к новым задачам; ожидающий запуск сохраняет свою конфигурацию.'))
        settings.addStretch()
        self.skill_page=self.page('Скиллы');self.skill_view=self.viewer(self.skill_page)
        skill_controls=QHBoxLayout();self.skill_page.addLayout(skill_controls)
        self.skill_choice=QComboBox();skill_controls.addWidget(self.skill_choice)
        self.button(skill_controls,'Обновить каталог',self.refresh_skills)
        self.button(skill_controls,'Включить',lambda:self.toggle_skill(True))
        self.button(skill_controls,'Отключить',lambda:self.toggle_skill(False))
        mcp_page=self.page('MCP')
        mcp_page.addWidget(QLabel('Конфигурация stdio MCP: command, args, timeout и tools с kind/path_args. Policy настраивается отдельно.'))
        self.mcp_editor=QPlainTextEdit();mcp_page.addWidget(self.mcp_editor,1)
        mcp_actions=QHBoxLayout();mcp_page.addLayout(mcp_actions)
        self.button(mcp_actions,'Загрузить конфигурацию',self.load_mcp)
        self.button(mcp_actions,'Сохранить конфигурацию',self.save_mcp)
        self.button(mcp_actions,'Подключить и показать инструменты',self.inspect_mcp)
        self.mcp_view=self.viewer(mcp_page);self.load_mcp()
        market=self.page('Маркет');row=QHBoxLayout();market.addLayout(row)
        self.query=QLineEdit();self.query.setPlaceholderText('Название скилла или поисковый запрос');row.addWidget(self.query,1)
        for label,action in [('Поиск','search'),('Новинки','refresh'),('Установить','install'),('Принять встроенные','adopt'),('Обновить через eval','update'),('Откатить','rollback')]:
            self.button(row,label,lambda checked=False,a=action:self.market_action(a))
        self.market_check=QCheckBox('Проверять маркет при старте и каждую минуту');self.market_check.setChecked(True)
        self.auto_update=QCheckBox('Автоматически применять обновления, прошедшие eval')
        market.addWidget(self.market_check);market.addWidget(self.auto_update)
        self.button(market,'Сохранить настройки источника',self.save_market_settings)
        self.report_path=QLineEdit();self.report_path.setPlaceholderText('Папка сравнения обновления / eval: manifest, summary, update-decision')
        market.addWidget(self.report_path);self.button(market,'Показать кандидата и результаты проверки',self.show_update_report)
        self.market_view=self.viewer(market)
        self.timer=QTimer(self);self.timer.setInterval(60000);self.timer.timeout.connect(self.poll_market);self.timer.start()
        evaluation=self.page('Evals');evaluation.addWidget(QLabel('7 сценариев × 3 попытки × A/B = 42 реальных запусков. Данные и скиллы замораживаются.'))
        row=QHBoxLayout();evaluation.addLayout(row)
        self.eval_output=QLineEdit('artifacts/eval-'+str(time.time_ns()));row.addWidget(self.eval_output,1)
        self.eval_resume=QCheckBox('Возобновить');row.addWidget(self.eval_resume)
        self.button(row,'Запустить полный A/B eval',self.evaluate);self.eval_view=self.viewer(evaluation)
        diagnosis=self.page('Доктор');self.button(diagnosis,'Разобрать текущую сессию',self.diagnose);self.doctor_view=self.viewer(diagnosis)
        stats=self.page('Статистика');self.button(stats,'Обновить',self.refresh_stats);self.stats_view=self.viewer(stats)
        events=self.page('События');self.button(events,'Прочитать журнал',self.refresh_events);self.events_view=self.viewer(events)
        self.setStyleSheet('''QMainWindow,QWidget {background:#111823;color:#e4eaf2;font-size:13px;}
            QLabel#brand {font-size:26px;font-weight:700;color:#72dfbd;padding:8px 0;}
            QTabWidget::pane {border:1px solid #334156;border-radius:8px;}
            QTabBar::tab {padding:12px 17px;background:#192536;color:#adbbce;}
            QTabBar::tab:selected {background:#284256;color:#91f0d1;}
            QPlainTextEdit,QLineEdit,QComboBox {background:#0c121c;border:1px solid #334156;border-radius:5px;padding:9px;selection-background-color:#36536d;}
            QPlainTextEdit {font-family:Menlo,monospace;font-size:12px;}
            QPushButton {background:#25394d;border:1px solid #3d5870;border-radius:5px;padding:9px 11px;}
            QPushButton:hover {background:#34536a;} QPushButton:disabled {color:#637087;}
            QCheckBox {padding:10px;}''')
        self.live_timer=QTimer(self);self.live_timer.setInterval(700);self.live_timer.timeout.connect(self.refresh_live_events);self.live_timer.start()
        self.refresh_sessions();self.refresh_skills()
        if Path('.agent/gui-settings.json').exists():self.load_settings()
        QTimer.singleShot(200,self.poll_market)

    def page(self,name):
        widget=QWidget();layout=QVBoxLayout(widget);layout.setContentsMargins(16,16,16,16);self.tabs.addTab(widget,name);return layout
    def viewer(self,layout):
        view=QPlainTextEdit();view.setReadOnly(True);layout.addWidget(view,1);return view
    def button(self,layout,label,callback):
        button=QPushButton(label);button.clicked.connect(callback);layout.addWidget(button);return button
    def values(self):return {k:v.text().strip() for k,v in self.fields.items()}
    def config(self):
        v=self.values();return dict(workspace=v['workspace'],policy_path=v['policy'],mode=self.mode.currentText(),
            use_plan=self.plan_enabled.isChecked(),skills_path=v['skills'] if self.skills_enabled.isChecked() else None,
            mcp_config=v['mcp'] if Path(v['mcp']).exists() else None, market_source=v['market'])
    def task(self,fn,view,done=None):
        if self.busy:self.state_label.setText('Дождитесь текущей операции');return
        self.busy=True;self.state_label.setText('Выполняется…')
        worker=Worker(fn);self.workers.append(worker)
        worker.signals.line.connect(view.appendPlainText)
        def finish(result):
            self.busy=False;self.state_label.setText('Готово')
            if done:done(result)
            elif result is not None:view.appendPlainText(json.dumps(result,ensure_ascii=False,indent=2))
            self.refresh_sessions();self.workers.remove(worker)
        def fail(error):
            self.busy=False;self.state_label.setText('Ошибка');view.appendPlainText(error);self.workers.remove(worker)
        worker.signals.done.connect(finish);worker.signals.failed.connect(fail);self.pool.start(worker)
    def conversation_job(self,operation):
        cfg=self.config();v=self.values();db=self.args.db
        if self.sid is None:
            store=Store(db)
            try:self.sid=store.create_session()
            finally:store.close()
            self.session_label.setText('Сессия '+self.sid)
        sid=self.sid
        def job(out):
            store=Store(db)
            try:
                conv=Conversation(store,configured_client(v['model'],v['base_url']),session_id=sid,out=out,**cfg)
                operation(conv);return conv.session_id
            finally:store.close()
        def done(sid):self.sid=sid;self.session_label.setText('Сессия '+sid)
        self.task(job,self.transcript,done)
    def send(self):
        text=self.message.text().strip()
        if not text or self.busy:return
        self.transcript.appendPlainText('\nВы: '+text);self.message.clear();self.conversation_job(lambda conv:conv.send(text))
    def agent_action(self,action):
        reason=self.reason.text() or 'user decision';self.conversation_job(lambda conv:conv.action(action,reason))
    def new_session(self):
        if self.busy:return
        self.sid=None;self.transcript.clear();self.session_label.setText('Новая сессия')
    def refresh_sessions(self):
        store=Store(self.args.db)
        try:
            ids=list(dict.fromkeys(r['session_id'] for r in store.list_runs()))
            self.sessions.clear();self.sessions.addItems(list(reversed(ids)))
            if self.sid:self.sessions.setCurrentText(self.sid)
        finally:store.close()
    def open_session(self):
        if self.busy:return
        sid=self.sessions.currentText()
        if not sid:return
        self.sid=sid;self.session_label.setText('Сессия '+sid);store=Store(self.args.db)
        try:
            self.transcript.clear()
            for run in store.session_runs(sid):
                self.transcript.appendPlainText('Вы: '+run['task']+'\nСтатус: '+run['status'])
                if run['final_answer']:self.transcript.appendPlainText('Агент: '+run['final_answer'])
        finally:store.close()
    def refresh_skills(self):
        root=Path(self.values()['skills']);skills=Skills(root)
        self.skill_view.setPlainText(json.dumps({'skills':skills.catalog(),'disabled':sorted(skills.disabled),'errors':skills.errors},ensure_ascii=False,indent=2))
        self.skill_choice.clear()
        if root.is_dir():self.skill_choice.addItems(sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith('.')))
    def toggle_skill(self,enabled):
        if self.busy:return
        try:
            Skills.set_enabled(self.values()['skills'],self.skill_choice.currentText(),enabled)
            self.refresh_skills()
        except Exception as exc:self.skill_view.appendPlainText(str(exc))
    def load_mcp(self):
        path=Path(self.values()['mcp'])
        self.mcp_editor.setPlainText(path.read_text() if path.is_file() else '{"servers": {}}')
    def save_mcp(self):
        if self.busy:return
        from .market import atomic_json
        try:
            data=json.loads(self.mcp_editor.toPlainText())
            if not isinstance(data.get('servers'),dict):raise ValueError('servers must be an object')
            atomic_json(self.values()['mcp'],data);self.mcp_view.setPlainText('Конфигурация сохранена. Проверьте policy mcp.allow перед задачей.')
        except Exception as exc:self.mcp_view.setPlainText(str(exc))
    def inspect_mcp(self):
        import asyncio
        from .mcp_client import request
        from .redact import redact
        data=json.loads(self.mcp_editor.toPlainText())
        def job(out):
            schemas={}
            for name,entry in data.get('servers',{}).items():
                try:schemas[name]=asyncio.run(request(entry,'list'))
                except Exception as exc:schemas[name]={'error':redact(str(exc))}
            return schemas
        self.task(job,self.mcp_view)
    def save_market_settings(self):
        v=self.values()
        Market(v['market'],v['skills']).configure(check_enabled=self.market_check.isChecked(),auto_update=self.auto_update.isChecked())
        self.save_settings()
    def show_update_report(self):
        try:
            root=Path(self.report_path.text())
            data={}
            for name in ('manifest.json','summary.json','update-decision.json'):
                if (root/name).is_file():data[name]=json.loads((root/name).read_text())
            import difflib
            before={p.parent.name:p.read_text() for p in (root/'skills_A').glob('*/SKILL.md')}
            after={p.parent.name:p.read_text() for p in (root/'skills_B').glob('*/SKILL.md')}
            data['candidates']={name:{'old':before.get(name),'candidate':after.get(name),
                                     'diff':''.join(difflib.unified_diff(before.get(name,'').splitlines(True),after.get(name,'').splitlines(True),fromfile='old/'+name,tofile='candidate/'+name))}
                                for name in set(before)|set(after) if before.get(name)!=after.get(name)}
            self.market_view.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        except Exception as exc:self.market_view.setPlainText(str(exc))
    def market_action(self,action):
        v=self.values();query=self.query.text().strip()
        def job(out):
            market=Market(v['market'],v['skills'])
            if action=='search':return market.search(query)
            if action=='refresh':return market.refresh()
            if action=='install':return market.install(query)
            if action=='adopt':return market.adopt()
            if action=='rollback':return market.rollback(query)
            return market.update(query,'artifacts/update-'+str(time.time_ns()),evaluator=lambda *a,**kw:run_suite(*a,**kw,out=out,llm_factory=lambda:configured_client(v['model'],v['base_url'])))
        self.task(job,self.market_view)
    def poll_market(self):
        if self.market_check.isChecked() and not self.busy:
            v=self.values()
            enabled=self.auto_update.isChecked()
            def job(out):
                market=Market(v['market'],v['skills'])
                market.configure(check_enabled=True,auto_update=enabled)
                return market.tick('artifacts/auto-updates',evaluator=lambda *a,**kw:run_suite(*a,**kw,out=out,llm_factory=lambda:configured_client(v['model'],v['base_url'])))
            self.task(job,self.market_view)
    def evaluate(self):
        v=self.values();output=self.eval_output.text();resume=self.eval_resume.isChecked()
        self.task(lambda out:run_suite(output,skills_b=v['skills'],resume=resume,out=out,llm_factory=lambda:configured_client(v['model'],v['base_url'])) ,self.eval_view)
    def read_session(self,fn,view):
        if not self.sid:view.setPlainText('Сначала создайте или откройте сессию.');return
        store=Store(self.args.db)
        try:view.setPlainText(json.dumps(fn(store,self.sid),ensure_ascii=False,indent=2))
        finally:store.close()
    def diagnose(self):self.read_session(doctor,self.doctor_view)
    def refresh_stats(self):self.read_session(statistics,self.stats_view)
    def refresh_live_events(self):
        if self.busy and self.sid:self.refresh_events()
    def refresh_events(self):self.read_session(lambda store,sid:[e for r in store.session_runs(sid) for e in store.export_events(r['run_id'])],self.events_view)
    def save_settings(self):
        from .market import atomic_json
        atomic_json('.agent/gui-settings.json',{**self.values(),'mode':self.mode.currentText(),'skills_enabled':self.skills_enabled.isChecked(),'plan_enabled':self.plan_enabled.isChecked(),'market_check_enabled':self.market_check.isChecked(),'market_auto_update':self.auto_update.isChecked()})
        self.state_label.setText('Настройки сохранены')
    def load_settings(self):
        try:
            data=json.loads(Path('.agent/gui-settings.json').read_text())
            for k,field in self.fields.items():field.setText(data.get(k,field.text()))
            self.mode.setCurrentText(data.get('mode','safe'));self.skills_enabled.setChecked(data.get('skills_enabled',True));self.plan_enabled.setChecked(data.get('plan_enabled',False))
            self.market_check.setChecked(data.get('market_check_enabled',True));self.auto_update.setChecked(data.get('market_auto_update',False));self.refresh_skills();self.load_mcp()
        except Exception as exc:self.state_label.setText(str(exc))
    def closeEvent(self,event):
        if self.busy:self.state_label.setText('Дождитесь завершения операции перед выходом');event.ignore()
        else:event.accept()


def launch(args):
    app=QApplication.instance() or QApplication(sys.argv[:1]);window=Window(args);window.show()
    if getattr(args,'screenshot',None):
        def capture():window.grab().save(args.screenshot);app.quit()
        QTimer.singleShot(200,capture)
    return app.exec()
