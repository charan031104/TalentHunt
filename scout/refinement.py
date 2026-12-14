"""Constrained follow-ups: deterministic filtering, wording, or new research.
No unverified employer categories, invented FX conversions, or model-generated math.
"""
import re
from copy import deepcopy
from .analysis import make_brief, key, annual, ALIASES
from .models import Posting, Brief, Strict
from pydantic import Field
from typing import Literal

class FollowUp(Strict):
    action: Literal['filter','research','rewrite','explain','unsupported']
    work_mode: Literal['remote','hybrid','on-site','unknown','any'] = 'any'
    salary_only: bool = False
    employer: str = Field(default='',max_length=120)
    skill: str = Field(default='',max_length=70)
    tone: Literal['consultative','concise','standard'] = 'standard'
    research_request: str = Field(default='',max_length=1000)
    explain: Literal['salary','skills','outlook','demand','sources'] = 'sources'

def parse_followup(text, model=None, request=None):
    t=text.casefold().strip()
    # Explicitly refuse unsupported inference even if a model attempts to classify it.
    if re.search(r'\b(startups?|small companies|company size|fortune 500|candidate supply|applicant pool)\b',t):
        return FollowUp(action='unsupported')
    if model is not None:
        from .graph import structured
        parsed=structured(model,FollowUp,'Classify a follow-up about the completed report. Filter only when explicitly narrowing existing sampled ads by work mode, usable advertised salary, exact employer exclusion or one explicit skill. employer means exact company to exclude. New location, role, date window or expanded scope requires research; research_request is a complete plain-language request preserving prior constraints unless explicitly changed. Rewrite only presentation in requested tone. Explain only existing evidence. Never estimate supply, company size or new facts. Unknown action unsupported.',{'message':text,'prior_request':request or {}})
        if parsed is not None: return parsed
    if any(x in t for x in ('tone','consultative','professional','concise','shorter','rewrite')):
        return FollowUp(action='rewrite',tone='concise' if 'concise' in t or 'shorter' in t else 'consultative')
    if t in ('only remote','remote only','only show remote roles','only show remote positions','filter remote','only hybrid','hybrid only','only show hybrid roles','only on-site','on-site only'):
        return FollowUp(action='filter',work_mode='remote' if 'remote' in t else 'hybrid' if 'hybrid' in t else 'on-site')
    if t in ('exclude jobs without salaries','only jobs with salaries','only show jobs with salaries','salary only'):
        return FollowUp(action='filter',salary_only=True)
    if t.startswith('why') or t.startswith('show the sources'):
        return FollowUp(action='explain',explain='salary' if 'median' in t or 'salary' in t else 'skills' if 'skill' in t or 'python' in t else 'outlook' if 'outlook' in t else 'sources')
    return FollowUp(action='unsupported')

def filter_report(state, intent):
    # Start from the current relevant sample; never promote previously rejected ads.
    s=deepcopy(state); eligible=[]; judgments=s['judgments']; prior=s['brief']['run_notes']['postings_analysed']
    currency=(s.get('fx') or {}).get('native') or s['brief']['recommendations']['salary']['currency']
    if intent.work_mode=='any' and not (intent.salary_only or intent.employer or intent.skill): raise ValueError('Specify a supported filter.')
    for raw in s['postings']:
        p=Posting.model_validate(raw); j=judgments.get(p.id,{})
        if not j.get('relevant'): continue
        keep=(intent.work_mode=='any' or j.get('work_mode','unknown')==intent.work_mode)
        if intent.salary_only: keep=keep and p.currency==currency and annual(p) is not None
        if intent.employer: keep=keep and key(p.company)!=key(intent.employer)
        if intent.skill: keep=keep and any(key(x)==key(ALIASES.get(intent.skill.casefold(),intent.skill)) for x in j.get('skills',[]))
        if not keep: j['relevant']=False
        else: eligible.append(p.id)
    s['warnings']=s.get('warnings',[])+[f'Filtered within the previous {prior} relevant ads; not a new API search. Filters: {intent.model_dump(exclude_defaults=True)}.']
    b=make_brief(s); b.run_notes['revision']={'kind':'filter','prior_relevant':prior,'filters':intent.model_dump(exclude_defaults=True)}
    for k in ('llm_provider','llm_model'):
        if k in state['brief']['run_notes']: b.run_notes[k]=state['brief']['run_notes'][k]
    s['brief']=b.model_dump(mode='json'); return s

def rewrite_report(state,tone):
    s=deepcopy(state); b=Brief.model_validate(s['brief']); n=b.run_notes['postings_analysed']; r=b.run_notes['request']; count=b.recommendations.salary.count
    if tone=='consultative': b.summary=[f'For your planned {r["role"]} hire in {r["location"]}, we identified {n} relevant sampled ads.',f'Use the {count} usable salary records and supported skills as a starting point for the client discussion; the hiring outlook remains provisional because candidate supply is unmeasured.']
    elif tone=='concise': b.summary=[f'{n} relevant sampled ads for {r["role"]} in {r["location"]}.',f'{count} usable salary records; demand-only outlook, not a measure of talent supply.']
    else: b.summary=[f'{n} relevant unique job ads were identified for {r["role"]} in {r["location"]}.',f'{count} ads support annual salary analysis; candidate supply is not measured.']
    b.run_notes['revision']={'kind':'rewrite','tone':tone}; s['brief']=b.model_dump(mode='json'); return s

def explain_report(state,topic):
    b=Brief.model_validate(state['brief']); dim={'salary':'Compensation','skills':'Skills','demand':'Demand & volume'}.get(topic)
    if topic=='outlook': return b.hiring_outlook.label+': '+b.hiring_outlook.reason
    if dim:
        return '\n\n'.join(f'{i.finding}\nConfidence: {i.confidence}; supporting ads: {i.postings}. Posting IDs: '+(', '.join(i.evidence_ids[:12]) or 'None')+(' (full list in Source evidence)' if len(i.evidence_ids)>12 else '') for i in b.insights if i.dimension==dim)
    return 'The Source evidence tab links each insight to its supporting job ads. The JSON export contains the full evidence IDs, dates and links.'
