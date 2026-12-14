from pathlib import Path

from langgraph.types import Command
from streamlit.testing.v1 import AppTest

from scout.graph import build_graph
from scout.memory import Preferences
from scout.refinement import FollowUp, filter_report
from test_graph import FakeJobs, FakeModel, config


def test_local_reload_and_clear(monkeypatch, tmp_path):
    monkeypatch.setenv("SCOUT_PERSIST_PREFERENCES", "true")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    path = str(Path(__file__).resolve().parents[1] / "app.py")

    def fresh():
        app = AppTest.from_file(path, default_timeout=30).run()
        assert not app.exception
        return app

    a = fresh()
    for text in ["Remember currency INR", "Remember work mode remote", "Remember seniority senior"]:
        a.chat_input[0].set_value(text).run()
        assert not a.exception
    a.session_state.memory_stack.close()
    b = fresh()
    assert Preferences(b.session_state.memory_store, "local-owner").get() == {
        "currency": "INR", "arrangement": "remote", "seniority": "senior"}
    b.button(key="clear_all_prefs").click().run()
    b.session_state.memory_stack.close()
    c = fresh()
    assert not Preferences(c.session_state.memory_store, "local-owner").get()
    c.session_state.memory_stack.close()


def test_conversion_after_clarification_and_filter(monkeypatch):
    fx = dict(native="USD", target="INR", rate=80, date="2026-12-11")
    monkeypatch.setattr("scout.fx.quote", lambda native, target: fx)
    graph = build_graph(FakeModel(), FakeJobs(2), target=2)
    cfg = config()
    graph.invoke({"raw": "Engineer, Texas", "preferences": {"currency": "INR"}}, cfg)
    result = graph.invoke(Command(resume="Software Engineer in Austin, USA"), cfg)
    assert result["request"]["currency"] == "INR"
    filtered = filter_report(result, FollowUp(action="filter", salary_only=True))
    for state in (result, filtered):
        salary = state["brief"]["recommendations"]["salary"]
        assert salary["currency"] == "INR" and salary["median"] == 8800000
        assert state["brief"]["evidence"][0]["salary_annual_midpoint"] == 8800000


def test_explicit_currency_and_other_defaults():
    prefs = dict(currency="INR", arrangement="remote", seniority="senior")
    graph = build_graph(FakeModel(), FakeJobs(2), target=2)
    result = graph.invoke({"raw": "Data Analyst, Bangalore in USD",
                           "preferences": prefs, "approve_plan": True}, config())
    req = result["request"]
    assert (req["currency"], req["arrangement"], req["seniority"]) == ("USD", "remote", "senior")
    assert prefs["currency"] == "INR"


def test_browser_data_validation():
    assert Preferences.validated({"currency": "INR", "extra": 3, "seniority": []}) == {"currency": "INR"}
