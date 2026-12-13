"""Streamlit AppTest, exercising live UI without paid APIs."""
from pathlib import Path
import pytest
pytest.importorskip('streamlit')
pytest.importorskip('langgraph')
from streamlit.testing.v1 import AppTest
ROOT=Path(__file__).resolve().parents[1]

def test_minimal_workspace():
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30).run()
    assert not app.exception
    assert not app.radio and not app.slider
    assert any('New research' in b.label for b in app.button)
    assert len(app.chat_input)==1
    assert not any('provider' in x.label.lower() for x in app.selectbox)

def test_live_chat_resumes_same_run(monkeypatch):
    import sys,json
    from types import SimpleNamespace, ModuleType
    from scout.models import Posting
    from scout.analysis import make_brief
    from scout.refinement import FollowUp
    from datetime import datetime, timezone
    monkeypatch.setenv('SCOUT_PERSIST_PREFERENCES','false')
    module=ModuleType('scout.runtime'); instances=[]
    class FakeRun:
        def __init__(self,target,**kwargs):
            self.answers=[]; instances.append(self); self.model=None
        def start(self,text,approve):
            assert text=='Engineer, Texas' and approve
            return {'__interrupt__':[SimpleNamespace(value={'kind':'clarification','questions':['Which engineering discipline?']})]}
        def resume(self,answer):
            self.answers.append(answer)
            if len(self.answers)==1:
                return {'__interrupt__':[SimpleNamespace(value={'kind':'approval','questions':['Approve?'],'plan':{'titles':['Software Engineer'],'location':'Austin','country':'us','days':30,'target':50}})]}
            assert answer=='Approve'
            p=Posting(id='fixture:1',title='Software Engineer',company='Fixture employer',currency='USD',salary_min=100,salary_max=200,salary_predicted=False,salary_period='annual')
            s=dict(request={'role':'Software Engineer','location':'Austin','country':'us'},plan={'days':30,'target':50},postings=[p.model_dump()],judgments={p.id:{'relevant':True,'skills':['Python'],'work_mode':'remote'}},as_of=datetime.now(timezone.utc).isoformat(),source='SYNTHETIC TEST DATA')
            s['brief']=make_brief(s).model_dump(); return s
        def close(self): pass
    module.Run=FakeRun; monkeypatch.setitem(sys.modules,'scout.runtime',module)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30).run()
    assert not app.exception
    app.chat_input[0].set_value('Engineer, Texas').run(); assert not app.exception and len(instances)==1
    assert any('Which engineering discipline?' in t.value for t in app.text)
    app.chat_input[0].set_value('Software Engineer in Austin').run(); assert not app.exception and instances[0].answers==['Software Engineer in Austin']
    app.chat_input[0].set_value('No').run(); assert not app.exception and len(instances[0].answers)==1
    app.chat_input[0].set_value('Yes, proceed.').run(); assert not app.exception and instances[0].answers[-1]=='Approve'
    assert any('Research complete.' in t.value for t in app.text)
    app.chat_input[0].set_value('Only show remote roles').run(); assert not app.exception
    assert any('recalculated all statistics' in t.value for t in app.text)

def test_inline_bubble_clarification_and_plan_edits(monkeypatch):
    import sys
    from types import SimpleNamespace, ModuleType
    from scout.models import Posting
    from scout.analysis import make_brief
    from datetime import datetime, timezone
    monkeypatch.setenv('SCOUT_PERSIST_PREFERENCES','false')
    module=ModuleType('scout.runtime'); instances=[]
    class FakeRun:
        def __init__(self,target,**kwargs):
            self.answers=[]; instances.append(self); self.model=None
        def start(self,text,approve):
            return {'__interrupt__':[SimpleNamespace(value={'kind':'clarification','questions':['Which engineering discipline?']})]}
        def resume(self,answer):
            self.answers.append(answer)
            if len(self.answers)==1:
                return {'__interrupt__':[SimpleNamespace(value={'kind':'approval','questions':['Approve?'],'plan':{'titles':['Software Engineer'],'location':'Austin','country':'us','days':30,'target':50}})]}
            if isinstance(answer,dict):
                return {'__interrupt__':[SimpleNamespace(value={'kind':'approval','questions':['Approve?'],'plan':{'titles':['Software Engineer']+answer['titles'],'location':'Austin','country':'us','days':answer['days'],'target':answer['target']}})]}
            assert answer=='Approve'
            p=Posting(id='fixture:1',title='Software Engineer',company='Fixture employer',currency='USD',salary_min=100,salary_max=200,salary_predicted=False,salary_period='annual')
            s=dict(request={'role':'Software Engineer','location':'Austin','country':'us'},plan={'days':60,'target':100},postings=[p.model_dump()],judgments={p.id:{'relevant':True,'skills':['Python'],'work_mode':'remote'}},as_of=datetime.now(timezone.utc).isoformat(),source='SYNTHETIC TEST DATA')
            s['brief']=make_brief(s).model_dump(); return s
        def close(self): pass
    module.Run=FakeRun; monkeypatch.setitem(sys.modules,'scout.runtime',module)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30).run()
    app.chat_input[0].set_value('Engineer, Texas').run(); assert not app.exception
    app.text_input[0].set_value('Software Engineer in Austin')
    next(b for b in app.button if b.label=='Send answer').click().run()
    assert not app.exception and instances[0].answers==['Software Engineer in Austin']
    app.text_input[0].set_value('Backend Engineer')
    app.number_input[0].set_value(60)
    app.number_input[1].set_value(100)
    next(b for b in app.button if b.label=='Apply edits').click().run()
    assert not app.exception and isinstance(instances[0].answers[-1],dict) and instances[0].answers[-1]['days']==60
    next(b for b in app.button if b.label=='Approve & run search').click().run()
    assert not app.exception and instances[0].answers[-1]=='Approve'
    assert any('Research complete.' in t.value for t in app.text)

def test_sidebar_preferences_table_and_clear_controls(monkeypatch):
    monkeypatch.setenv('SCOUT_PERSIST_PREFERENCES','false')
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30).run()
    assert not app.exception
    assert not any('Your AI research partner' in m.value for m in app.markdown)
    app.chat_input[0].set_value('Remember currency INR').run()
    app.chat_input[0].set_value('Remember work mode remote').run()
    assert not app.exception and len(app.sidebar.dataframe)==1
    next(b for b in app.sidebar.button if b.label=='Clear Currency').click().run()
    assert not app.exception and len(app.sidebar.dataframe)==1
    assert not any(b.label=='Clear Currency' for b in app.sidebar.button)
    next(b for b in app.sidebar.button if b.label=='Clear all preferences').click().run()
    assert not app.exception and len(app.sidebar.dataframe)==0
