"""Offline integration: real graph, real @tool, mocked LLM and data transport."""
import json
import pytest
pytest.importorskip('langgraph')
pytest.importorskip('langchain_core')
from langgraph.types import Command
from langchain_core.messages import AIMessage
from scout.graph import build_graph
from scout.models import Request, Plan, BatchResult, Judgment, Skill, Posting
from scout.jobs import JobsError

class FakeModel:
    def __init__(self): self.batches=[]; self.tool_calls=0
    def with_structured_output(self,schema,**kwargs):
        outer=self
        class Structured:
            def invoke(self,messages):
                data=json.loads(messages[-1].content)
                if schema is Request:
                    if data['request']=='Engineer, Texas' and (not data['answers'] or data['answers'][-1]['answer']=='any'):
                        return Request(role='Engineer',location='Texas',country='us',questions=['Which engineering discipline?','Which city?'])
                    if data['request']=='Engineer, Texas': return Request(role='Software Engineer',location='Austin',country='us')
                    return Request(role='Data Analyst',location='Bangalore',country='in')
                if schema is Plan:
                    r=data['request']; return Plan(titles=[r['role']],location=r['location'],country=r['country'],days=30,target=data['target'])
                if schema is BatchResult:
                    outer.batches.append(len(data['postings']))
                    return BatchResult(items=[Judgment(id=p['id'],relevant=True,skills=[Skill(name='Python',quote='Python')]) for p in data['postings']])
                raise AssertionError(schema)
        return Structured()
    def bind_tools(self,tools):
        outer=self
        class Bound:
            def invoke(self,messages):
                if messages[-1].type=='tool': return AIMessage(content='Done')
                outer.tool_calls+=1
                return AIMessage(content='',tool_calls=[{'name':'search_jobs','args':{'title_index':0,'pages':6},'id':'call-1'}])
        return Bound()

class FakeJobs:
    def __init__(self,count=225,fail=False): self.count=count; self.fail=fail; self.calls=[]
    def search(self,country,title,location,days,page):
        self.calls.append((country,title,location,days,page))
        if self.fail: raise JobsError('Simulated rate limit')
        rows=[Posting(id=f'{country}:{i}',title=title,location=location,company=f'Fixture employer {i}',description='Python required',currency='INR' if country=='in' else 'USD',salary_min=100000,salary_max=120000,salary_predicted=False,salary_period='annual') for i in range((page-1)*50,min(page*50,self.count))]
        return rows,self.count

def config(thread='test'): return {'configurable':{'thread_id':thread},'recursion_limit':100}

def test_clear_and_batching():
    model=FakeModel(); jobs=FakeJobs(); graph=build_graph(model,jobs,target=225,source='SYNTHETIC')
    result=graph.invoke({'raw':'Data Analyst, Bangalore'},config()); assert not result.get('__interrupt__')
    assert result['brief']['run_notes']['postings_analysed']==225
    assert max(model.batches)<=20 and sum(model.batches)==225 and model.tool_calls>=1
    assert result['retries']==0

def test_pause_resume_vague_answer_and_thread_isolation():
    model=FakeModel(); jobs=FakeJobs(2); graph=build_graph(model,jobs,target=20,source='SYNTHETIC'); c=config()
    first=graph.invoke({'raw':'Engineer, Texas'},c); assert first['__interrupt__']; assert not jobs.calls
    second=graph.invoke(Command(resume='any'),c); assert second['__interrupt__']; assert not jobs.calls
    result=graph.invoke(Command(resume='Software Engineer, Austin'),c)
    assert result['brief']['run_notes']['postings_analysed']==2 and result['retries']==2
    assert len(result['qa'])==2
    assert graph.get_state(config('other')).values=={}

def test_api_failure_and_approval():
    graph=build_graph(FakeModel(),FakeJobs(fail=True),target=20,source='SYNTHETIC'); c=config()
    first=graph.invoke({'raw':'Data Analyst, Bangalore','approve_plan':True},c); assert first['__interrupt__'][0].value['kind']=='approval'
    result=graph.invoke(Command(resume='approve'),c); assert result['retries']==2
    assert result['brief']['run_notes']['postings_analysed']==0 and result['warnings']

def test_approval_edit_requires_confirmation():
    jobs=FakeJobs(2); graph=build_graph(FakeModel(),jobs,target=20,source='SYNTHETIC'); c=config('edit')
    first=graph.invoke({'raw':'Data Analyst, Bangalore','approve_plan':True},c); assert first['__interrupt__'] and not jobs.calls
    edited=graph.invoke(Command(resume='days:60'),c); assert edited['__interrupt__'][0].value['plan']['days']==60 and not jobs.calls
    edited2=graph.invoke(Command(resume={'titles':['BI Analyst'],'days':45,'target':30}),c)
    plan2=edited2['__interrupt__'][0].value['plan']
    assert plan2['days']==45 and plan2['target']==30 and 'BI Analyst' in plan2['titles'] and not jobs.calls
    result=graph.invoke(Command(resume='approve'),c); assert result['brief'] and jobs.calls

def test_saved_currency_and_concurrency():
    graph=build_graph(FakeModel(),FakeJobs(225),target=225,source='SYNTHETIC'); c=config('parallel'); c['max_concurrency']=2
    result=graph.invoke({'raw':'Data Analyst, Bangalore','preferences':{'currency':'USD'}},c)
    assert result['brief']['run_notes']['request']['currency']=='USD'
    assert result['brief']['recommendations']['salary']['currency']=='INR'
    assert result['analysed_batches']==12

def test_intake_provider_error_surfaces_sanitized():
    from scout.graph import LLMCallError
    class BrokenModel(FakeModel):
        def with_structured_output(self,schema,**kwargs):
            class Broken:
                def invoke(self,messages): raise ConnectionError('secret-api-key-leak')
            return Broken()
    graph=build_graph(BrokenModel(),FakeJobs(2),target=20,source='SYNTHETIC')
    with pytest.raises(LLMCallError) as exc:
        graph.invoke({'raw':'Data Analyst, Bangalore'},config('err'))
    assert 'secret-api-key-leak' not in str(exc.value)

def test_batch_bisection_and_blocked_short_circuit():
    class PartialFailModel(FakeModel):
        def with_structured_output(self,schema,**kwargs):
            base=super().with_structured_output(schema,**kwargs)
            if schema is not BatchResult: return base
            class Split:
                def invoke(self,messages):
                    data=json.loads(messages[-1].content)
                    if len(data['postings'])==10 and any(x['id']=='in:9' for x in data['postings']):
                        raise ValueError('Simulated bad item in batch')
                    return base.invoke(messages)
            return Split()
    jobs=FakeJobs(10); jobs.blocked=False
    graph=build_graph(PartialFailModel(),jobs,target=20,source='SYNTHETIC')
    # When first chunk of 10 fails, bisection into 5+5 saves the non-failing half (or all if smaller chunks succeed).
    result=graph.invoke({'raw':'Data Analyst, Bangalore'},config('bisect'))
    assert result['brief']['run_notes']['postings_analysed']==10
    blocked_jobs=FakeJobs(fail=True); blocked_jobs.blocked=True
    graph2=build_graph(FakeModel(),blocked_jobs,target=20,source='SYNTHETIC')
    result2=graph2.invoke({'raw':'Data Analyst, Bangalore'},config('blocked'))
    assert result2['retries']==0 and result2['warnings']

def test_countrywide_any_and_no_duplicate_location_question():
    class NationwideModel(FakeModel):
        def with_structured_output(self,schema,**kwargs):
            base=super().with_structured_output(schema,**kwargs)
            if schema is not Request: return base
            class ReqOnly:
                def invoke(self,messages):
                    data=json.loads(messages[-1].content)
                    ans=[x['answer'].lower() for x in data['answers']]
                    if not ans:
                        return Request(role='Software Engineer',location='',country='',questions=['Which city or region and country for this software engineer role?'])
                    if ans[-1]=='india':
                        return Request(role='Software Engineer',location='',country='in',questions=['Which city in India?'])
                    return Request(role='Software Engineer',location='',country='',questions=['Which city in India?'])
            return ReqOnly()
    graph=build_graph(NationwideModel(),FakeJobs(5),target=5,source='SYNTHETIC'); c=config('nationwide')
    first=graph.invoke({'raw':'software enginner'},c)
    assert len(first['__interrupt__'][0].value['questions'])==1
    second=graph.invoke(Command(resume='India'),c)
    assert second['__interrupt__'][0].value['questions']==['Which city in India?']
    done=graph.invoke(Command(resume='any'),c)
    assert not done.get('__interrupt__') and done['brief']['run_notes']['request']['location']=='India'
