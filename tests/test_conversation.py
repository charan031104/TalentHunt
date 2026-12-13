from types import SimpleNamespace
import pytest
from scout.conversation import initial_history, agent_reply, normalize_approval


def test_transcript_is_independent():
    a,b=initial_history(),initial_history()
    a.append({'role':'user','text':'Engineer, Texas'})
    assert len(b)==1 and b[0]['role']=='assistant'


def test_clarification_uses_actual_interrupt_questions():
    result={'__interrupt__':[SimpleNamespace(value={'kind':'clarification','questions':['Which engineer?','Which city?']})]}
    assert '1. Which engineer?' in agent_reply(result)
    assert '2. Which city?' in agent_reply(result)


def test_approval_displays_actual_scope():
    p={'titles':['Software Engineer'],'location':'Austin','country':'us','days':30,'target':50}
    result={'__interrupt__':[SimpleNamespace(value={'kind':'approval','plan':p,'questions':['Approve?']})]}
    assert 'Austin (US)' in agent_reply(result) and 'Target: 50' in agent_reply(result)


@pytest.mark.parametrize('message',['Approve','Yes, proceed.','Go ahead','Looks good!'])
def test_approval_normalization(message):
    assert normalize_approval(message)=='Approve'


def test_edit_requires_explicit_prefix():
    assert normalize_approval('Edit titles: Backend Engineer, Python Developer')=='Backend Engineer, Python Developer'
    for message in ['No','Change location to Dallas','Python Developer','Edit titles:','Edit titles: a,b,c,d,e']:
        with pytest.raises(ValueError): normalize_approval(message)


def test_completion_only_reports_actual_count():
    assert 'analysed 0 relevant' in agent_reply({'brief':{'run_notes':{'postings_analysed':0}}})
    assert 'without a completed brief' in agent_reply({})
