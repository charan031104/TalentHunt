from datetime import datetime, timezone
import httpx
from scout.models import Posting, Judgment, Skill, Brief
from scout.analysis import annual, dedupe, skill_names, confidence, percentile, make_brief, markdown
from scout.jobs import normalize, Adzuna, JobsError
import pytest

def posting(**kwargs):
    return Posting.model_validate({'id':'in:1','title':'Data Analyst','company':'Example','location':'Bangalore','description':'Requires Python, Postgres, PostgreSQL and SQL.', 'currency':'INR','salary_min':100,'salary_max':200,'salary_predicted':False,'salary_period':'annual',**kwargs})

def test_salary_normalization():
    assert annual(posting())==150
    assert annual(posting(salary_period='monthly'))==1800
    assert annual(posting(salary_period='hourly',full_time=True))==312000
    assert annual(posting(salary_period='weekly'))==7800
    for p in [posting(salary_period='hourly'),posting(salary_predicted=True),posting(salary_predicted=None),posting(salary_min=None),posting(salary_min=300),posting(salary_period='unknown')]: assert annual(p) is None

def test_dedupe_and_skills():
    p=posting(); assert len(dedupe([p,p,posting(id='in:2')]))==1
    j=Judgment(id=p.id,relevant=True,skills=[Skill(name=x,quote=x) for x in ['Postgres','PostgreSQL','Python','SQL','Java']])
    assert skill_names(p,j)==['PostgreSQL','Python','SQL']
    assert skill_names(p,Judgment(id=p.id,relevant=True,skills=[Skill(name='Java',quote='Python')]))==[]

def test_confidence_and_quartiles():
    assert confidence(50,.7)=='High'; assert confidence(50,.7,True)=='Medium'; assert confidence(14)=='Low'; assert confidence(60,.2)=='Low'
    assert percentile([1,2,3,4],.25)==1.75

def test_normalizer_bad_data():
    assert normalize(None,'in') is None
    assert normalize({'id':'x'},'in') is None
    p=normalize({'id':1,'title':'<b>Analyst</b>','salary_min':'NaN','salary_max':True,'redirect_url':'javascript:alert(1)'},'in')
    assert p.title=='Analyst' and p.salary_min is None and p.salary_max is None and p.url==''

def test_api_retries_and_credentials_redacted():
    calls=[]
    def handler(request):
        calls.append(request); return httpx.Response(429 if len(calls)<3 else 200,json={'results':[],'count':0})
    client=httpx.Client(transport=httpx.MockTransport(handler)); api=Adzuna('secret-id','secret-key',client,sleep=lambda _:None)
    assert api.search('in','Data Analyst','Bangalore',30,1)==([],0); assert len(calls)==3
    assert calls[0].url.host=='api.adzuna.com'
    api.close()
    client=httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(401)))
    api=Adzuna('secret-id','secret-key',client,sleep=lambda _:None)
    with pytest.raises(JobsError) as exc: api.search('in','Data Analyst','Bangalore',30,1)
    assert 'secret' not in str(exc.value); api.close()

def test_long_rate_limit_and_malformed():
    for response in [httpx.Response(429,headers={'Retry-After':'999'}),httpx.Response(200,json={'results':'bad'})]:
        api=Adzuna('id','key',httpx.Client(transport=httpx.MockTransport(lambda _:response)),sleep=lambda _:pytest.fail('must not sleep'))
        with pytest.raises(JobsError): api.search('us','Engineer','Texas',30,1)
        api.close()

def state(postings=None):
    return {'request':{'role':'Data Analyst','location':'Bangalore','country':'in','currency':'INR'},'plan':{'target':100,'days':90},'postings':postings or [],'judgments':{},'as_of':datetime.now(timezone.utc).isoformat(),'retries':2,'source':'SYNTHETIC TEST DATA'}

def test_empty_report():
    b=make_brief(state()); assert b.recommendations.salary.median is None; assert all(x.confidence=='Low' for x in b.insights); assert b.run_notes['postings_analysed']==0
    assert 'insufficient evidence' in markdown(b)

def test_large_report_and_evidence():
    rows=[posting(id=f'in:{i}',company=f'C{i}',description='Python required.',salary_min=i+1,salary_max=i+2).model_dump() for i in range(225)]
    s=state(rows); s['judgments']={p['id']:{'relevant':True,'skills':['Python','Python']} for p in rows}
    b=make_brief(s); assert b.run_notes['postings_analysed']==225; assert b.recommendations.salary.count==225
    assert 'Python: 225/225 (100.0%)' in b.insights[-1].finding
    assert all(i.postings==len(i.evidence_ids) for i in b.insights)
    assert len(b.evidence)==225; assert Brief.model_validate_json(b.model_dump_json())==b

def test_currency_mismatch_and_safe_render():
    p=posting(title='<script>alert(1)</script>'); s=state([p.model_dump()]); s['request']['currency']='USD'; s['judgments']={p.id:{'relevant':True,'skills':[]}}
    b=make_brief(s); assert b.recommendations.salary.currency=='INR'; assert any('no FX' in a for a in b.run_notes['assumptions']); assert '<script>' not in markdown(b)
