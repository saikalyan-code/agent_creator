import pytest

from app.runtime.workflow_routing import parse_workflow_route


def test_route_by_node_id():
    assert parse_workflow_route('Answer.\n{"workflow_route": "agent_b"}', ["agent_b", "end"], "end") == "agent_b"


def test_route_end_alias():
    assert parse_workflow_route('Done.\n{"workflow_route": "end"}', ["worker", "end"], "end") == "end"


def test_route_fenced_json():
    body = """Here is routing:
```json
{"workflow_route": "next_node"}
```
"""
    assert parse_workflow_route(body, ["next_node"], "end") == "next_node"


def test_route_missing_raises():
    with pytest.raises(ValueError, match="routing"):
        parse_workflow_route("No JSON here", ["a", "end"], "end")
