from app.runtime.dag_workflow import validate_dag_definition


def _node(nid: str, kind: str, agent_id: str | None = None) -> dict:
    data: dict = {"kind": kind}
    if agent_id is not None:
        data["agent_id"] = agent_id
    return {"id": nid, "data": data}


def test_dag_linear_ok():
    d = {
        "nodes": [
            _node("start", "start"),
            _node("a1", "agent", "11111111-1111-1111-1111-111111111111"),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "a1"},
            {"source": "a1", "target": "end"},
        ],
    }
    layers, err = validate_dag_definition(d)
    assert err is None
    assert layers == [["start"], ["a1"], ["end"]]


def test_dag_branch_merge_ok():
    uid = "22222222-2222-2222-2222-222222222222"
    d = {
        "nodes": [
            _node("start", "start"),
            _node("a1", "agent", uid),
            _node("a2", "agent", uid),
            _node("merge", "orchestrator", uid),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "a1"},
            {"source": "start", "target": "a2"},
            {"source": "a1", "target": "merge"},
            {"source": "a2", "target": "merge"},
            {"source": "merge", "target": "end"},
        ],
    }
    layers, err = validate_dag_definition(d)
    assert err is None
    assert layers[0] == ["start"]
    assert sorted(layers[1]) == ["a1", "a2"]
    assert layers[2] == ["merge"]
    assert layers[3] == ["end"]


def test_dag_cycle_rejected():
    uid = "33333333-3333-3333-3333-333333333333"
    d = {
        "nodes": [
            _node("start", "start"),
            _node("a", "agent", uid),
            _node("b", "agent", uid),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "a"},
            {"source": "a", "target": "b"},
            {"source": "b", "target": "a"},
            {"source": "b", "target": "end"},
        ],
    }
    layers, err = validate_dag_definition(d)
    assert layers == []
    assert err is not None and "cycle" in err.lower()


def test_dag_unreachable_rejected():
    uid = "44444444-4444-4444-4444-444444444444"
    d = {
        "nodes": [
            _node("start", "start"),
            _node("a1", "agent", uid),
            _node("lonely", "agent", uid),
            _node("end", "end"),
        ],
        "edges": [
            {"source": "start", "target": "a1"},
            {"source": "a1", "target": "end"},
        ],
    }
    layers, err = validate_dag_definition(d)
    assert layers == []
    assert err is not None and "reachable" in err.lower()
