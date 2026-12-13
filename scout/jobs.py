"""Read-only Adzuna adapter. No arbitrary URLs, no credentials in exceptions."""
import html
import math
import re
import time
from urllib.parse import urlsplit
import httpx
from .models import COUNTRIES, Posting

class JobsError(Exception):
    pass

def clean(value, limit=300):
    text = html.unescape(str(value or ''))
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', ' ', text)).strip()[:limit]

def number(value):
    if isinstance(value,bool):
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) and n > 0 else None
    except (ValueError, TypeError, OverflowError):
        return None

def normalize(row, country):
    if not isinstance(row, dict):
        return None
    def obj(key):
        return row[key] if isinstance(row.get(key), dict) else {}
    ident, title = clean(row.get('id'), 100), clean(row.get('title'))
    if not ident or not title:
        return None
    raw_flag = str(row.get('salary_is_predicted', '')).lower()
    predicted = {'0':False,'false':False,'1':True,'true':True}.get(raw_flag)
    url = clean(row.get('redirect_url'), 1500)
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ('https','http') or not parsed.hostname or parsed.username or parsed.password:
            url = ''
    except ValueError:
        url = ''
    # Adzuna search salary fields are annualized. Explicit period overrides only for adapters/fixtures.
    period = str(row.get('salary_period','annual')).lower()
    if period not in ('annual','monthly','weekly','hourly'):
        period = 'unknown'
    return Posting(id=f'{country}:{ident}', title=title, company=clean(obj('company').get('display_name')),
                   location=clean(obj('location').get('display_name')), description=clean(row.get('description'), 1800),
                   created=clean(row.get('created'), 60), url=url, salary_min=number(row.get('salary_min')),
                   salary_max=number(row.get('salary_max')), salary_predicted=predicted, salary_period=period,
                   currency=COUNTRIES[country], full_time=row.get('contract_time')=='full_time')

class Adzuna:
    def __init__(self, app_id, app_key, client=None, sleep=time.sleep):
        if not app_id or not app_key:
            raise JobsError('Missing Adzuna credentials; see .env.example.')
        self.id, self.key = app_id, app_key
        self.client = client or httpx.Client(timeout=httpx.Timeout(12, connect=5), follow_redirects=False, trust_env=False)
        self.sleep = sleep
        self.blocked = False

    def close(self):
        self.client.close()

    def search(self, country, title, location, days, page):
        if country not in COUNTRIES or not 1 <= page <= 6 or not 1 <= days <= 90 or not 1 <= len(title) <= 120 or len(location)>120:
            raise JobsError('Invalid search parameters.')
        if self.blocked: raise JobsError('Jobs API paused after an authentication or rate-limit failure.')
        params = dict(app_id=self.id, app_key=self.key, results_per_page=50, what=title, where=location,
                      max_days_old=days, sort_by='date', **{'content-type':'application/json'})
        for attempt in range(3):
            try:
                response = self.client.get(f'https://api.adzuna.com/v1/api/jobs/{country}/search/{page}', params=params)
                code = response.status_code
                if code == 200:
                    data = response.json()
                    if not isinstance(data,dict) or not isinstance(data.get('results'),list):
                        raise JobsError('Unexpected jobs response.')
                    total=data.get('count')
                    return [p for row in data['results'][:50] if (p:=normalize(row,country))], total if type(total) is int and total>=0 else None
                if code not in (429,500,502,503,504):
                    if code in (401,403): self.blocked=True
                    raise JobsError(f'Jobs API HTTP {code}; check credentials, country and quota.')
                wait = min(10, max(1, int(response.headers.get('Retry-After', 2**attempt)))) if response.headers.get('Retry-After','').isdigit() else 2**attempt
                # Do not violate a long Retry-After; abort this fetch instead.
                retry_after=response.headers.get('Retry-After','')
                if code==429 and retry_after and (not retry_after.isdigit() or int(retry_after)>10):
                    self.blocked=True
                    raise JobsError('Jobs API rate limited; retry after provider cooldown.')
                if code==429 and attempt==2: self.blocked=True
            except httpx.RequestError:
                wait = 2**attempt
            except (ValueError, TypeError):
                raise JobsError('Jobs API returned malformed data.') from None
            if attempt < 2:
                self.sleep(wait)
        raise JobsError('Jobs API unavailable or rate limited after three attempts.')
