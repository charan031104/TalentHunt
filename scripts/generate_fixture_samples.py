"""Offline illustrative report outputs; NOT live data or a recorded graph execution."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from scout.models import Posting, Request, Plan
from scout.analysis import make_brief
from scout.cli import save

BASE=Path(__file__).resolve().parents[1]/'samples'
AS_OF=datetime(2026,12,12,tzinfo=timezone.utc)

def sample(folder,role,location,country,currency,count,qa,retries):
    req=Request(role=role,location=location,country=country,currency=currency)
    plan=Plan(titles=[role],location=location,country=country,days=90 if retries else 30,target=25)
    rows=[]; judged={}
    for i in range(count):
        skills=['Python','SQL'] if country=='in' else ['Python','AWS']
        if i%3==0: skills.append('PostgreSQL')
        amount=(500000+i*25000) if country=='in' else (85000+i*5000)
        p=Posting(id=f'fixture:{country}:{i+1:03}',title=role,company=f'Fictional Employer {i%7+1}',location=location,description='Synthetic skills: '+', '.join(skills),created=(AS_OF-timedelta(days=i%40)).isoformat(),currency=currency,salary_min=amount if i%4!=0 else None,salary_max=amount*1.2 if i%4!=0 else None,salary_predicted=False if i%4!=0 else None,salary_period='annual')
        rows.append(p.model_dump()); judged[p.id]={'relevant':True,'skills':skills}
    state=dict(request=req.model_dump(),plan=plan.model_dump(),postings=rows,judgments=judged,as_of=AS_OF.isoformat(),qa=qa,retries=retries,source='SYNTHETIC FIXTURE — NOT REAL JOB POSTINGS OR A LIVE GRAPH RUN',warnings=['Illustrative numbers only; not suitable for hiring decisions. Clarifications and retrieval were simulated.'],searches=[])
    save({'brief':make_brief(state).model_dump()},BASE/folder)

if __name__=='__main__':
    sample('clear_fixture','Data Analyst','Bangalore','in','INR',25,[],0)
    sample('ambiguous_fixture','Software Engineer','Austin, Texas','us','USD',8,[{'questions':['Which engineering discipline?','Which Texas city, or statewide Texas?'],'answer':'Software Engineer in Austin, Texas, USA.'}],2)
