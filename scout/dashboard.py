"""Pure dashboard data helpers; no provider calls or synthetic augmentation."""
from collections import Counter
from urllib.parse import urlsplit
from datetime import datetime
from .analysis import key

def safe_url(value):
    try:
        if not isinstance(value,str) or any(c.isspace() or ord(c)<32 for c in value) or '\\' in value: return None
        url = urlsplit(value)
        if url.scheme == 'https' and url.hostname and not url.username and not url.password:
            return str(value)
    except ValueError:
        pass
    return None

def dashboard_data(brief):
    evidence = brief.evidence
    skills = Counter(s for e in evidence for s in set(e.get('skills', [])))
    employers = Counter(key(e['company']) for e in evidence if e.get('company'))
    labels = {key(e['company']): e['company'] for e in evidence if e.get('company')}
    dates = Counter()
    for e in evidence:
        try:
            dates[datetime.fromisoformat(e.get('created','').replace('Z','+00:00')).date().isoformat()] += 1
        except (ValueError, TypeError):
            pass
    return {'skills': sorted(skills.items(),key=lambda x:(-x[1],x[0].casefold())),
            'employers': [(labels[k],v) for k,v in employers.most_common()],
            'dates': sorted(dates.items()),
            'salaries': [e['salary_annual_midpoint'] for e in evidence if e.get('salary_annual_midpoint') is not None],
            'disclosed': sum(bool(e.get('disclosed')) for e in evidence)}
