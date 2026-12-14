from langgraph.types import Command
import pytest
from streamlit.testing.v1 import AppTest

from scout.conversation import agent_reply
from scout.graph import build_graph
from scout.plan_editor import revise
from test_graph import FakeJobs, FakeModel, config


PLAN = dict(titles=["Data Analyst"], country="in", location="Bangalore", days=30, target=50)
EDIT = dict(titles=["Software Engineer", "Software Developer"], country="us",
            location="Austin", days=45, target=2, seniority="senior",
            arrangement="remote", must_have=["Python", "SQL"], currency="USD")


def test_full_edit_reaches_search_and_report():
    jobs = FakeJobs(2)
    graph = build_graph(FakeModel(), jobs, target=50, source="SYNTHETIC")
    cfg = config()
    graph.invoke(dict(raw="Data Analyst, Bangalore", approve_plan=True,
                      preferences={"currency": "INR"}), cfg)
    edited = graph.invoke(Command(resume=EDIT), cfg)
    assert not jobs.calls
    message = agent_reply(edited)
    assert "Use the inline" not in message
    for item in ("Austin (US)", "Python, SQL", "remote", "senior", "USD", "45 days"):
        assert item in message
    result = graph.invoke(Command(resume="Approve"), cfg)
    assert jobs.calls[0][:4] == ("us", "Software Engineer", "Austin", 45)
    req = result["brief"]["run_notes"]["request"]
    assert req["role"] == "Software Engineer"
    for key in ("arrangement", "must_have", "currency", "seniority", "location", "country", "days"):
        assert req[key] == EDIT[key]
    assert result["preferences"] == {"currency": "INR"}


@pytest.mark.parametrize("edit", [dict(location=" "), dict(country="xx"), dict(currency="XYZ"),
                                 dict(titles=[]), dict(must_have=["x" * 71])])
def test_invalid_edits(edit):
    with pytest.raises(ValueError):
        revise({}, PLAN, edit)


def test_form_approval_captures_unsaved_changes():
    code = """
import streamlit as st
from scout.plan_editor import editor
editor(st.session_state.pause, 'preview')
"""
    app = AppTest.from_string(code, default_timeout=30)
    app.session_state.pause = dict(plan=PLAN, request={"currency":"INR", "must_have":["Python"]})
    app.run()
    assert not app.exception
    app.text_input[0].set_value("Software Engineer, Software Developer")
    app.text_input[1].set_value("Austin")
    app.number_input[0].set_value(45)
    app.number_input[1].set_value(2)
    for field, value in zip(app.selectbox, ["us", "senior", "remote", "USD"]):
        field.select(value)
    app.multiselect[0].set_value(["Python", "SQL"])
    app.button[1].click().run()
    assert not app.exception
    assert app.session_state.inline_edit == EDIT
    assert "example_request" not in app.session_state
