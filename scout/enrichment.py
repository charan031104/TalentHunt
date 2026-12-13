"""Evidence validation for qualitative fields; no model-generated arithmetic."""
import re
from datetime import datetime, timezone
from .analysis import skill_names, quote_in_text, ALIASES
from .models import Judgment

def within_window(posting, as_of, days):
    # Missing date is unknown, not proof of expiry. Known out-of-window ads excluded (1h clock-skew tolerance).
    try:
        d=datetime.fromisoformat(posting.created.replace('Z','+00:00'))
        now=datetime.fromisoformat(as_of)
        if d.tzinfo is None: d=d.replace(tzinfo=timezone.utc)
        return -3600 <= (now-d).total_seconds() <= days*86400
    except (ValueError,TypeError): return True

def extract_evidence(p,j,request):
    text=f'{p.title} {p.description}'.casefold()
    def supported(q): return quote_in_text(q, text)
    mode=j.work_mode
    terms={'remote':r'\b(remote|work from home|wfh)\b','hybrid':r'\bhybrid\b','on-site':r'\b(on[ -]?site|in[ -]office)\b'}
    if mode not in terms or not supported(j.work_quote) or not re.search(terms[mode],j.work_quote,re.I): mode='unknown'
    if mode=='remote' and re.search(r'\b(no remote|not remote|non.remote)\b',j.work_quote,re.I): mode='unknown'
    skills=skill_names(p,j)
    kinds={k:skill_names(p,Judgment(id=j.id,relevant=True,skills=[x for x in j.skills if x.kind==k and re.search(r'\b(required|must|essential|minimum)\b' if k=='required' else r'\b(preferred|desirable|nice.to.have|bonus)\b',x.quote,re.I)])) for k in ('required','preferred')}
    must={ALIASES.get(x.casefold(),x.casefold()) for x in request.get('must_have',[])}
    arrangement=request.get('arrangement','any')
    relevant=j.relevant and must.issubset(skills) and (arrangement=='any' or arrangement==mode)
    return dict(relevant=relevant,skills=skills,required=kinds['required'],preferred=kinds['preferred'],work_mode=mode,work_quote=j.work_quote if mode!='unknown' else '',qualifications=sorted({x.quote for x in j.qualifications if supported(x.quote)}),responsibilities=sorted({x.quote for x in j.responsibilities if supported(x.quote)}),skill_quotes={x.name:x.quote for x in j.skills if supported(x.quote)})
