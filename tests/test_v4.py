from datetime import datetime,timezone,timedelta
from copy import deepcopy
import pytest
from scout.models import Posting, Judgment, Skill, Brief
from scout.enrichment import extract_evidence, within_window
from scout.memory import Preferences,memory_command
from scout.refinement import FollowUp,filter_report,rewrite_report,parse_followup,explain_report
from scout.analysis import make_brief
from scout.export import pdf_bytes
from scout.conversation import normalize_approval

def p(**overrides):
    return Posting.model_validate({**dict(id='1',title='AI Engineer',description='Python required. PostgreSQL preferred. Hybrid role. Bachelor degree. Build models.',company='Firm',location='Bengaluru',currency='INR',salary_min=100,salary_max=200,salary_predicted=False,salary_period='annual'),**overrides})

def test_evidence_and_must_have():
    row=p(); j=Judgment(id='1',relevant=True,work_mode='hybrid',work_quote='Hybrid role.',skills=[Skill(name='Python',quote='Python required',kind='required'),Skill(name='Postgres',quote='PostgreSQL preferred',kind='preferred'),Skill(name='Java',quote='Python required',kind='required')],qualifications=[Skill(name='degree',quote='Bachelor degree')],responsibilities=[Skill(name='build',quote='Build models')])
    e=extract_evidence(row,j,{'must_have':['Python'],'arrangement':'hybrid'}); assert e['relevant'] and e['required']==['Python'] and e['preferred']==['PostgreSQL']; assert e['work_mode']=='hybrid'; assert e['qualifications']==['Bachelor degree']
    assert not extract_evidence(row,j,{'must_have':['Java']})['relevant']; assert not extract_evidence(row,j,{'arrangement':'remote'})['relevant']

def test_unknown_work_mode_and_quote():
    j=Judgment(id='1',relevant=True,work_mode='remote',work_quote='Remote available')
    assert extract_evidence(p(),j,{})['work_mode']=='unknown'
    j.work_quote='No remote'; assert extract_evidence(p(description='No remote'),j,{})['work_mode']=='unknown'

def test_expired_dates():
    now=datetime.now(timezone.utc); row=p(); row.created=(now-timedelta(days=91)).isoformat(); assert not within_window(row,now.isoformat(),90)
    row.created=(now+timedelta(minutes=5)).isoformat(); assert within_window(row,now.isoformat(),30)
    row.created=''; assert within_window(row,now.isoformat(),30)

def test_normalized_quote_matching():
    row=p(description='Requires Python & SQL. Hybrid work mode.')
    j=Judgment(id='1',relevant=True,work_mode='hybrid',work_quote='Hybrid work mode',skills=[Skill(name='Python',quote='Python, SQL'),Skill(name='SQL',quote='Python, SQL')])
    e=extract_evidence(row,j,{})
    assert e['skills']==['Python','SQL'] and e['work_mode']=='hybrid'

def state():
    a=p(); b=a.model_copy(update={'id':'2','company':'Other','salary_min':300,'salary_max':500}); s={'request':{'role':'AI Engineer','location':'Bengaluru','country':'in','currency':'INR'},'plan':{'target':2,'days':30},'postings':[a.model_dump(),b.model_dump()],'judgments':{'1':{'relevant':True,'skills':['Python'],'work_mode':'hybrid'},'2':{'relevant':True,'skills':['SQL'],'work_mode':'remote'}},'as_of':datetime.now(timezone.utc).isoformat(),'source':'SYNTHETIC'}; s['brief']=make_brief(s).model_dump(); return s

def test_refinement_recalculates_and_preserves_original():
    s=state(); original=deepcopy(s); revised=filter_report(s,FollowUp(action='filter',work_mode='remote'))
    assert s==original and revised['brief']['run_notes']['postings_analysed']==1; assert revised['brief']['recommendations']['salary']['median']==400
    assert [e['id'] for e in revised['brief']['evidence']]==['2']; assert all(i['postings']==len(i['evidence_ids']) for i in revised['brief']['insights'])
    empty=filter_report(revised,FollowUp(action='filter',work_mode='hybrid')); assert empty['brief']['recommendations']['salary']['median'] is None

def test_rewrite_no_numeric_changes():
    s=state(); r=rewrite_report(s,'consultative'); assert r['brief']['insights']==s['brief']['insights']; assert r['brief']['recommendations']==s['brief']['recommendations']; assert r['brief']['evidence']==s['brief']['evidence']; assert r['brief']['summary']!=s['brief']['summary']
    assert 'median' in explain_report(s,'salary')

def test_followup_and_plan_edits():
    assert parse_followup('Only show remote roles').work_mode=='remote'
    assert parse_followup('Exclude startups').action=='unsupported'
    assert normalize_approval('Edit days: 60')=='days:60'
    assert normalize_approval('Edit target: 300')=='target:300'
    with pytest.raises(ValueError): normalize_approval('Edit target: 999')

class Store:
    def __init__(self): self.data={}
    def get(self,ns,key):
        from types import SimpleNamespace
        return SimpleNamespace(value=self.data[(ns,key)]) if (ns,key) in self.data else None
    def put(self,ns,key,value): self.data[(ns,key)]=value
    def delete(self,ns,key): self.data.pop((ns,key),None)

def test_memory_preference_isolation_and_reset():
    store=Store(); a=Preferences(store,'a'); b=Preferences(store,'b'); assert memory_command('Always show salaries in INR and annual LPA')==('save','INR')
    a.apply(memory_command('Remember currency INR')); assert Preferences(store,'a').get()=={'currency':'INR'} and b.get()=={}
    a.apply(memory_command('Remember work mode remote')); a.apply(memory_command('Remember seniority senior'))
    assert Preferences(store,'a').get()=={'currency':'INR','arrangement':'remote','seniority':'senior'}
    a.apply(('delete','currency')); assert Preferences(store,'a').get()=={'arrangement':'remote','seniority':'senior'}
    a.apply(memory_command('Reset preferences')); assert a.get()=={}
    assert memory_command('Remember password abc') is None

def test_pdf_export():
    b=Brief.model_validate(state()['brief']); raw=pdf_bytes(b); assert raw.startswith(b'%PDF') and len(raw)>1000
