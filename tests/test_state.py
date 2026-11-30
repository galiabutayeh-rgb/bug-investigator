import pytest

from src.state import MAX_STEPS, AgentState, apply_event
from src.tools import run_tool


def new_state():
    return AgentState(thread_id="t-1", user_id="dana")


def test_apply_event_returns_new_state_and_keeps_old():
    s0 = new_state()
    s1 = apply_event(s0, "user", "The address of order 104 went back.")
    assert len(s0.messages) == 0          # the old state did not change
    assert len(s1.messages) == 1


def test_tool_result_adds_evidence_and_counts_attempts():
    result = run_tool("get_order_history", {"order_id": "104"})
    s = apply_event(new_state(), "tool", "get_order_history result", result)
    assert s.evidence_ids == ["H-104-1", "H-104-2"]
    assert s.tool_calls == 1


def test_step_budget_stops_the_model():
    s = new_state().model_copy(update={"step": MAX_STEPS})
    with pytest.raises(RuntimeError):
        apply_event(s, "assistant", "one more decision")
