from app.runtime.dag_workflow import plan_workflow, validate_dag_definition


def _node(nid: str, kind: str, agent_id: str | None = None) -> dict:
    data: dict = {"kind": kind}
    if agent_id is not None:
        data["agent_id"] = agent_id
    return {"id": nid, "data": data}


UID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def test_plan_accepts_cycle_when_start_single_exit():
    # Start → orch ↔ agent2 → … plus orch → End when satisfied
    d = {
        "nodes": [
            _node("start", "start"),
            _node("orch", "orchestrator", UID),
            _node("worker", "agent", UID),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "orch"},
            {"source": "orch", "target": "worker"},
            {"source": "worker", "target": "orch"},
            {"source": "orch", "target": "end"},
        ],
    }
    plan, err = plan_workflow(d)
    assert err is None
    assert plan is not None
    assert plan.mode == "reactive"


def test_validate_dag_still_rejects_cycle_string():
    d = {
        "nodes": [
            _node("start", "start"),
            _node("orch", "orchestrator", UID),
            _node("worker", "agent", UID),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "orch"},
            {"source": "orch", "target": "worker"},
            {"source": "worker", "target": "orch"},
            {"source": "orch", "target": "end"},
        ],
    }
    layers, err = validate_dag_definition(d)
    assert layers == []
    assert err is not None


def test_reactive_rejects_parallel_start_with_cycle():
    d = {
        "nodes": [
            _node("start", "start"),
            _node("a", "agent", UID),
            _node("b", "agent", UID),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "a"},
            {"source": "start", "target": "b"},
            {"source": "a", "target": "b"},
            {"source": "b", "target": "a"},
            {"source": "a", "target": "end"},
        ],
    }
    _, err = plan_workflow(d)
    assert err is not None
    assert "exactly one outgoing" in err


def test_reactive_rejects_agent_fanout_in_cycle():
    """Worker sits on a loop but may not pick multiple successors — only orchestrators branch."""
    d = {
        "nodes": [
            _node("start", "start"),
            _node("orch", "orchestrator", UID),
            _node("worker", "agent", UID),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "orch"},
            {"source": "orch", "target": "worker"},
            {"source": "worker", "target": "orch"},
            {"source": "worker", "target": "end"},
        ],
    }
    _, err = plan_workflow(d)
    assert err is not None
    assert "Orchestrator" in err
