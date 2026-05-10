from app.runtime.custom_ui_workflow import validate_linear_custom_definition


def test_validate_linear_ok():
    d = {
        "nodes": [
            {"id": "start", "data": {"kind": "start"}},
            {"id": "a1", "data": {"kind": "agent", "agent_id": "x"}},
            {"id": "end", "data": {"kind": "end"}},
        ],
        "edges": [
            {"source": "start", "target": "a1"},
            {"source": "a1", "target": "end"},
        ],
    }
    seq, err = validate_linear_custom_definition(d)
    assert err is None
    assert seq == [("a1", "x")]


def test_validate_branch_rejected():
    d = {
        "nodes": [
            {"id": "start", "data": {"kind": "start"}},
            {"id": "a1", "data": {"kind": "agent", "agent_id": "x"}},
            {"id": "a2", "data": {"kind": "agent", "agent_id": "y"}},
            {"id": "end", "data": {"kind": "end"}},
        ],
        "edges": [
            {"source": "start", "target": "a1"},
            {"source": "start", "target": "a2"},
            {"source": "a1", "target": "end"},
            {"source": "a2", "target": "end"},
        ],
    }
    _, err = validate_linear_custom_definition(d)
    assert err is not None
