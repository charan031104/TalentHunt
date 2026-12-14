"""Deterministic calculations, conservative evidence and safe Markdown."""
from collections import Counter
from datetime import datetime, timezone
from statistics import median
import re, math
from .models import Brief, Insight, Recommendation, Salary, Outlook, COUNTRIES, Posting

ALIASES = {'postgres':'PostgreSQL','postgresql':'PostgreSQL','python':'Python','sql':'SQL','excel':'Excel','ms excel':'Excel','microsoft excel':'Excel','power bi':'Power BI','powerbi':'Power BI','tableau':'Tableau','javascript':'JavaScript','js':'JavaScript','typescript':'TypeScript','node.js':'Node.js','nodejs':'Node.js','aws':'AWS','amazon web services':'AWS','k8s':'Kubernetes','kubernetes':'Kubernetes','c++':'C++','c#':'C#','machine learning':'Machine learning','ml':'Machine learning','react.js':'React','reactjs':'React','react':'React','langchain':'LangChain','pytorch':'PyTorch','tensorflow':'TensorFlow','docker':'Docker','fastapi':'FastAPI','llm':'LLM','llms':'LLM','generative ai':'Generative AI','genai':'Generative AI'}

def key(s):
    return re.sub(r'\W+',' ',s.casefold()).strip()

def dedupe(postings):
    seen_id, seen_content, result = set(), set(), []
    for p in postings:
        fingerprint = (key(p.title),key(p.company),key(p.location),key(p.description))
        if p.id in seen_id or (p.company and p.description and fingerprint in seen_content):
            continue
        seen_id.add(p.id); seen_content.add(fingerprint); result.append(p)
    return result

def quote_in_text(quote, text):
    q = quote.casefold().strip()
    if not q:
        return False
    if q in text:
        return True
    nq = re.sub(r'\s+', ' ', re.sub(r'[^\w+#.-]+', ' ', q)).strip()
    nt = re.sub(r'\s+', ' ', re.sub(r'[^\w+#.-]+', ' ', text)).strip()
    return bool(nq and nq in nt)

def skill_names(p, judgment):
    text = f'{p.title} {p.description}'.casefold()
    result = set()
    for skill in judgment.skills:
        name, quote = skill.name.casefold().strip(), skill.quote.casefold().strip()
        if not quote_in_text(quote, text):
            continue
        # The label (or a recognized alias) must occur in the exact supporting excerpt.
        canonical = ALIASES.get(name, name)
        candidates = [name] + [k for k,v in ALIASES.items() if v==canonical]
        if any(re.search(r'(?<!\w)'+re.escape(c)+r'(?!\w)',quote) for c in candidates):
            result.add(canonical)
    return sorted(result)

def annual(p):
    if p.salary_predicted is not False or not p.salary_min or not p.salary_max or p.salary_min>p.salary_max:
        return None
    factor = {'annual':1,'monthly':12,'weekly':52,'hourly':2080 if p.full_time else None}.get(p.salary_period)
    if factor is None:
        return None
    n = ((p.salary_min+p.salary_max)/2)*factor
    return n if math.isfinite(n) and n>0 else None

def percentile(vals,q):
    vals=sorted(vals); i=(len(vals)-1)*q; a=int(i); b=min(a+1,len(vals)-1)
    return round(vals[a]+(vals[b]-vals[a])*(i-a),2)

def confidence(n, coverage=1, mixed=False):
    if n>=50 and coverage>=.7 and not mixed: return 'High'
    if n>=15 and coverage>=.3: return 'Medium'
    return 'Low'

def recent(p, now, days=30):
    try:
        d=datetime.fromisoformat(p.created.replace('Z','+00:00'))
        if d.tzinfo is None: return False
        return 0 <= (now-d).total_seconds() <= days*86400
    except (ValueError,TypeError): return False

def make_brief(state):
    req=state['request']; plan=state['plan']; now=datetime.fromisoformat(state['as_of']); all_p=[Posting.model_validate(p) for p in state.get('postings',[])]
    judgments=state.get('judgments',{}); p=[x for x in all_p if judgments.get(x.id,{}).get('relevant')]; n=len(p); ids=[x.id for x in p]
    assessed=len(judgments); coverage=assessed/max(1,len(all_p)); notes=list(state.get('warnings',[])); mixed=bool(notes) or n<plan['target']
    currency=COUNTRIES.get(req['country'],''); requested=req.get('currency') or currency
    native = currency
    fx = state.get('fx')
    factor = 1.0
    if requested != native:
        if fx and fx['native'] == native and fx['target'] == requested:
            currency, factor = requested, fx['rate']
            notes.append(f"ECB conversion on {fx['date']}: 1 {native} = {factor:.8g} {currency}. Annual midpoints are converted estimates.")
        else:
            notes.append(f'Requested {requested} but no FX rate was available. Reporting native {native} only.')
    midpoints = {x.id: round(v * factor, 2) for x in p
                 if x.currency == native and (v := annual(x)) is not None}
    salaries = list(midpoints.items())
    nums = list(midpoints.values())
    count = len(nums)
    pay=Salary(currency=currency,count=count,**(dict(p25=percentile(nums,.25),median=round(median(nums),2),p75=percentile(nums,.75)) if nums else {}))
    disclosed=[x.id for x in p if x.salary_predicted is False and (x.salary_min or x.salary_max)]
    employers=Counter(key(x.company) for x in p if x.company); names={key(x.company):x.company for x in p if x.company}; top=', '.join(f'{names[k]} ({v})' for k,v in employers.most_common(5)) or 'unavailable'
    rec=[x.id for x in p if recent(x,now)]
    skills=Counter(s for x in p for s in set(judgments[x.id].get('skills',[]))); top_skills=sorted(skills,key=lambda s:(-skills[s],s.casefold()))[:10]; skilled=[x.id for x in p if judgments[x.id].get('skills')]
    def insight(dim,finding,ev,cov=1):
        return Insight(dimension=dim,finding=finding,confidence=confidence(len(ev),cov,mixed),postings=len(ev),evidence_ids=ev)
    insights=[insight('Demand & volume',f'{n} relevant unique sampled ads in a {plan["days"]}-day search window; {len(rec)} dated within the last 30 days. This is not the total number of open jobs.',ids,coverage),
              insight('Demand & volume',f'Top named employers: {top}.', [x.id for x in p if x.company],len([x for x in p if x.company])/max(n,1)),
              insight('Compensation',f'{len(disclosed)} of {n} postings ({100*len(disclosed)/max(n,1):.1f}%) have at least one non-predicted salary bound.' if n else 'Pay disclosure cannot be calculated without relevant postings.',ids,coverage),
              insight('Compensation',f'Annual {currency} median {pay.median:,.2f}; middle 50% {pay.p25:,.2f}–{pay.p75:,.2f}; based on {count} usable advertised salary midpoints.' if nums else 'No usable advertised salary ranges; no salary band estimated.',[i for i,v in salaries],count/max(n,1)),
              insight('Skills', 'Most requested supported skills: '+', '.join(f'{s} ({skills[s]})' for s in top_skills)+'.' if top_skills else 'No skills could be reliably extracted.',skilled,len(skilled)/max(n,1))]
    # Evidence denominators and explicit unknowns matter more than apparent precision.
    def breakdown(field):
        counter=Counter(v for x in p for v in set(judgments[x.id].get(field,[])))
        return sorted(counter.items(),key=lambda z:(-z[1],z[0].casefold()))[:10]
    modes=Counter(judgments[x.id].get('work_mode','unknown') for x in p)
    known=[x.id for x in p if judgments[x.id].get('work_mode','unknown')!='unknown']
    insights.append(insight('Work arrangements', '; '.join(f'{k}: {modes[k]}/{n} ({100*modes[k]/max(n,1):.1f}%)' for k in ('remote','hybrid','on-site','unknown')) if n else 'No relevant ads.',ids,len(known)/max(n,1)))
    for field,dim,label in [('required','Skills','Explicitly required skills'),('preferred','Skills','Explicitly preferred skills'),('qualifications','Qualifications','Recurring qualification excerpts'),('responsibilities','Responsibilities','Recurring responsibility excerpts')]:
        items=breakdown(field); ev=[x.id for x in p if judgments[x.id].get(field)]
        insights.append(insight(dim,label+': '+('; '.join(f'{k} ({v}/{n})' for k,v in items[:5]) if items else 'not established in available snippets.'),ev,len(ev)/max(n,1)))
    insights.append(insight('Skills','Skill frequency across all relevant ads: '+('; '.join(f'{k}: {skills[k]}/{n} ({100*skills[k]/max(n,1):.1f}%)' for k in top_skills) if top_skills else 'not available.'),ids,len(skilled)/max(n,1)))
    # No candidate supply data: never assert favourable conditions from a small sample.
    if n>=100 and len(employers)>=30 and len(rec)>=60 and coverage>=.7 and not mixed:
        outlook=Outlook(label='Hard to fill',reason='Provisional demand-only risk flag: at least 100 sampled ads, 30 named employers and 60 recent ads; candidate supply and actual time-to-hire are unknown.')
    else:
        outlook=Outlook(label='Competitive',reason='Provisional planning baseline: sampled ads alone cannot establish candidate supply or time-to-hire; low volume does not establish favourable conditions.')
    if n<plan['target']: notes.append(f'Target {plan["target"]} not reached; {n} relevant ads after {state.get("retries",0)} broadening retries.')
    notes += ['Salary: advertised bounds only, both required; midpoint per posting, linear quartiles. Hourly full-time rates use 2,080 hours/year; weekly ×52; monthly ×12.', 'Ad snippets can omit skills and pay. Search counts are sampled, not census totals. Hiring outlook is a provisional demand-only proxy; no candidate supply or time-to-hire data.', 'Unknown work mode and unclassified skills remain unknown. Job ad activity/expiry is not independently verified. Required/preferred extraction requires explicit wording in the same quote.', 'Duplicate IDs and identical normalized title/company/location/snippet are collapsed; reposts with changed content may remain.']
    title=Counter(x.title for x in p).most_common(1)[0][0] if p else req['role']
    evidence=[dict(id=x.id,title=x.title,company=x.company,location=x.location,created=x.created,url=x.url,skills=judgments[x.id].get('skills',[]),required=judgments[x.id].get('required',[]),preferred=judgments[x.id].get('preferred',[]),work_mode=judgments[x.id].get('work_mode','unknown'),work_quote=judgments[x.id].get('work_quote',''),qualifications=judgments[x.id].get('qualifications',[]),responsibilities=judgments[x.id].get('responsibilities',[]),skill_quotes=judgments[x.id].get('skill_quotes',{}),salary_annual_midpoint=midpoints.get(x.id),disclosed=x.id in disclosed) for x in p]
    return Brief(summary=[f'{n} relevant unique job ads were identified for {req["role"]} in {req["location"]}.',f'{count} ads support an annual salary calculation; the {outlook.label.lower()} outlook is provisional because candidate supply is unmeasured.'],insights=insights,recommendations=Recommendation(title=title,salary=pay,top_skills=top_skills[:5]),hiring_outlook=outlook,run_notes=dict(source=state.get('source','The Adzuna API'),as_of=state['as_of'],request=req,questions_and_answers=state.get('qa',[]),plan=plan,searches=state.get('searches',[]),postings_retrieved=len(all_p),postings_assessed=assessed,postings_analysed=n,retries=state.get('retries',0),assumptions=notes),evidence=evidence)

def markdown(brief):
    # Render all external strings as text, not active Markdown or HTML.
    def esc(s):
        s=str(s).replace('\n',' ').replace('\r',' ')
        return re.sub(r'([\\`*_\[\]<>|~])',r'\\\1',s)
    from urllib.parse import quote
    from .dashboard import safe_url

    b=brief; r=b.recommendations; out=['# Talent market brief','',*[esc(x) for x in b.summary],'','## Insights','']
    for i in b.insights: out.append(f'- **{i.dimension} · {i.confidence} · n={i.postings}** — {esc(i.finding)}')
    out+=['','## Recommendations',f'- Suggested title: {esc(r.title)}',f'- Annual salary band: {r.salary.currency} {r.salary.p25:,.2f}–{r.salary.p75:,.2f}' if r.salary.p25 is not None else '- Salary band: insufficient evidence',f'- Lead skills: {esc(", ".join(r.top_skills) or "Insufficient evidence")}','','## Hiring outlook',f'**{b.hiring_outlook.label}** — {esc(b.hiring_outlook.reason)}','','## Run notes',f'- Source: {esc(b.run_notes["source"])}',f'- As of: {esc(b.run_notes["as_of"])}',f'- Postings assessed: {b.run_notes["postings_assessed"]}; relevant: {b.run_notes["postings_analysed"]}; broadening retries: {b.run_notes["retries"]}']
    plan = b.run_notes['plan']
    if plan.get('titles'):
        out.append('- Search titles: ' + esc(', '.join(plan['titles'])))
    if plan.get('location'):
        location = plan['location']
        if plan.get('country'):
            location += ', ' + plan['country'].upper()
        out.append('- Search location: ' + esc(location))
    if 'days' in plan:
        out.append(f"- Search window: {plan['days']} days")
    if 'target' in plan:
        out.append(f"- Target: {plan['target']} postings")
    if b.run_notes.get('llm_provider'): out.append('- Model: '+esc(b.run_notes['llm_provider']+' / '+b.run_notes.get('llm_model','')))
    if b.run_notes.get('revision'): out.append('- Revision: '+esc(b.run_notes['revision']))
    for q in b.run_notes['questions_and_answers']:
        out.append('- Clarification questions')
        out.extend('  - ' + esc(question) for question in q['questions'])
        out.append('- Answer: ' + esc(q['answer']))
    for a in b.run_notes['assumptions']: out.append('- '+esc(a))
    out+=['','## Evidence index','', 'Insight-to-posting IDs and per-ad metadata are in the JSON companion.','']
    for e in b.evidence:
        url=safe_url(e.get('url'))
        link = ''
        if url:
            dest = quote(url, safe=":/?#[]@!$&'()*+,;=%")
            link = f' — [View posting](<{dest}>)'
        out.append(f'- {esc(e["id"])} — {esc(e["title"])} / {esc(e["company"])} / {esc(e["location"])}'+link)
    if b.run_notes['source']=='The Adzuna API': out+=['','Source attribution: [The Adzuna API](https://www.adzuna.co.uk/).']
    return '\n'.join(out)+'\n'
