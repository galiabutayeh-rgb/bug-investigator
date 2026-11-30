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


# ---------- separate conversations ----------

from src.state import ThreadStore


def test_two_conversations_do_not_mix():
    store = ThreadStore()
    a = store.create("t-dana", "dana", "Address of order 104 went back")
    b = store.create("t-yossi", "yossi", "Cannot save order 108")

    a = apply_event(a, "user", "It is order 104.")
    store.save(a)

    assert len(store.get("t-dana", "dana").messages) == 1
    assert len(store.get("t-yossi", "yossi").messages) == 0     # Yossi's thread is untouched
    assert store.get("t-yossi", "yossi").complaint == "Cannot save order 108"


def test_other_users_thread_is_refused():
    store = ThreadStore()
    store.create("t-dana", "dana")
    with pytest.raises(PermissionError):
        store.get("t-dana", "yossi")
