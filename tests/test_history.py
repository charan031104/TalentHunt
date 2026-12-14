from types import SimpleNamespace
import json
from scout.history import snapshot, validate_chat
from scout.runtime import Run
from scout.graph import build_graph
from scout.refinement import filter_report, FollowUp
from test_graph import FakeModel, FakeJobs, config


def fresh(jobs):
    run = Run.__new__(Run)
    run.started = run.paused = False
    run.graph = build_graph(FakeModel(), jobs, target=2, source="SYNTHETIC")
    run.config = config()
    run.provider = run.model_name = "test"
    return run


def reload_chat(result):
    state = SimpleNamespace(result=result, chat_id="a" * 32, revisions=[],
                            history=[dict(role="user", text="Engineer, Texas")])
    record = json.loads(json.dumps(snapshot(state)))
    assert "__interrupt__" not in record["result"]
    return validate_chat(record)


def test_reopen_each_pause_and_completed_report():
    jobs = FakeJobs(2)
    r = fresh(jobs)
    chat = reload_chat(r.graph.invoke(dict(raw="Engineer, Texas", approve_plan=True,
                                            preferences={"currency": "USD"}), r.config))
    assert chat.pause == "clarification"
    second = fresh(jobs)
    second.restore_pause(chat.pause, chat.result)
    chat = reload_chat(second.resume("Software Engineer, Austin, USA"))
    assert chat.pause == "approval"
    third = fresh(jobs)
    out = third.restore_pause(chat.pause, chat.result)
    assert out["request"]["currency"] == "USD"
    assert not jobs.calls
    chat = reload_chat(third.resume("Approve"))
    assert jobs.calls and not chat.pause
    filtered = filter_report(chat.result, FollowUp(action="filter", salary_only=True))
    assert filtered["brief"]["run_notes"]["postings_analysed"] == 2
