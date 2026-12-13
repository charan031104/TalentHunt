"""Validated boundaries and final report schema; checkpoint values are JSON primitives."""
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field

COUNTRIES = {'in':'INR','us':'USD','gb':'GBP','ca':'CAD','au':'AUD','de':'EUR','fr':'EUR','nl':'EUR','nz':'NZD','sg':'SGD','za':'ZAR','br':'BRL','it':'EUR','pl':'PLN','at':'EUR','be':'EUR','ch':'CHF','es':'EUR','mx':'MXN'}

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, allow_inf_nan=False)

class Request(Strict):
    role: str = Field(default='', max_length=120)
    location: str = Field(default='', max_length=120)
    country: str = Field(default='', max_length=2)
    seniority: str = Field(default='', max_length=80)
    arrangement: Literal['any','remote','hybrid','on-site'] = 'any'
    currency: str = Field(default='', max_length=3)
    days: int = Field(default=30, ge=1, le=90)
    must_have: list[Annotated[str, Field(min_length=1,max_length=70)]] = Field(default_factory=list, max_length=12)
    questions: list[str] = Field(default_factory=list, max_length=3)

class Plan(Strict):
    titles: list[str] = Field(min_length=1, max_length=5)
    location: str
    country: str
    days: int = Field(ge=1, le=90)
    target: int = Field(ge=1, le=300)

class Posting(Strict):
    id: str
    title: str
    company: str = ''
    location: str = ''
    description: str = ''
    created: str = ''
    url: str = ''
    salary_min: float | None = None
    salary_max: float | None = None
    salary_predicted: bool | None = None
    salary_period: Literal['annual','monthly','weekly','hourly','unknown'] = 'unknown'
    currency: str = ''
    full_time: bool = False

class Skill(Strict):
    name: str = Field(min_length=1, max_length=70)
    quote: str = Field(min_length=1, max_length=200)
    kind: Literal['required','preferred','unspecified'] = 'unspecified'

class Judgment(Strict):
    id: str
    relevant: bool
    work_mode: Literal['remote','hybrid','on-site','unknown'] = 'unknown'
    work_quote: str = Field(default='', max_length=200)
    qualifications: list[Skill] = Field(default_factory=list, max_length=8)
    responsibilities: list[Skill] = Field(default_factory=list, max_length=8)
    skills: list[Skill] = Field(default_factory=list, max_length=25)

class BatchResult(Strict):
    items: list[Judgment] = Field(max_length=20)

class Insight(Strict):
    dimension: Literal['Demand & volume','Compensation','Skills','Work arrangements','Qualifications','Responsibilities']
    finding: str
    confidence: Literal['High','Medium','Low']
    postings: int = Field(ge=0)
    evidence_ids: list[str]

class Salary(Strict):
    currency: str
    period: Literal['annual'] = 'annual'
    p25: float | None = None
    median: float | None = None
    p75: float | None = None
    count: int = 0

class Recommendation(Strict):
    title: str
    salary: Salary
    top_skills: list[str]

class Outlook(Strict):
    label: Literal['Favourable','Competitive','Hard to fill']
    reason: str

class Brief(Strict):
    summary: list[str] = Field(min_length=2, max_length=3)
    insights: list[Insight]
    recommendations: Recommendation
    hiring_outlook: Outlook
    run_notes: dict
    evidence: list[dict]
