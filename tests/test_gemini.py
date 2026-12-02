from src.gemini import MODEL_TOOLS, action_from_call, to_prompt
from src.state import AgentState, apply_event


def test_model_calls_become_our_actions():
    assert action_from_call("ask_user", {"question": "Which order?"})["kind"] == "clarify"
    assert action_from_call("refuse", {"reason": "Not allowed"})["kind"] == "refuse"
    final = action_from_call("finish", {"conclusion": "finding", "summary": "s", "evidence_ids": ["H-104-1"]})
    assert final["kind"] == "final" and final["evidence_ids"] == ["H-104-1"]
    tool = action_from_call("get_order_history", {"order_id": "104"})
    assert tool == {"kind": "tool", "name": "get_order_history", "args": {"order_id": "104"}}


def test_model_is_not_given_the_write_tool():
    assert "save_report" not in MODEL_TOOLS


def test_prompt_contains_the_complaint_and_the_history():
    s = AgentState(thread_id="t", user_id="dana", complaint="Address of order 104 went back")
    s = apply_event(s, "assistant", '{"kind": "tool", "name": "get_order_history"}')
    prompt = to_prompt(s)
    assert "Address of order 104 went back" in prompt
    assert "get_order_history" in prompt
